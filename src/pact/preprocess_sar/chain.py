"""SAR batch runner — M04, ADR-0004, ADR-0026, ADR-0028, T-030.

`process_scene` wires the fixed chain (ADR-0004) end to end for one real
Sentinel-1 GRD product: `apply_orbit` → `border_noise_mask` (crops the
zero-DN margin — see below, not a caller-later concern) → `thermal_noise_
removal` → `calibrate_beta0` → DEM resampled onto the SAR grid →
`terrain_flatten` → `local_incidence_angle_deg` → `angle_norm.
normalize_incidence_angle` → `geocode`, writing one multi-band interim
GeoTIFF per scene. `process_batch` runs it over a `SceneInventory` (C-04),
resumably, quarantining per-scene failures, with process-pool parallelism.

**Real xarray_sentinel API, confirmed by reading the installed package's
source directly** (`sentinel1.open_sentinel1_dataset`/`open_pol_dataset`/
`open_gcp_dataset`, `esa_safe.parse_manifest_sentinel1`) — same practice
`calibrate.py`/`terrain.py` already used, not guessed. All of it lives behind
`_open_scene_meta`/`_open_scene_pol`, the sole real I/O boundary, monkeypatched
in tests (same convention as `calibrate.py`'s `_query_orbit_products`).
`ponytail:` **not independently verified against a real product** — none is
available offline (ADR-0024). Same honest ceiling as T-028's GCP-based scope
decision. Upgrade path: verify field-by-field against one real scene at the
first live batch run.

**DEM-on-SAR-grid resampling.** Every one of `terrain.py`'s functions
documents "`dem` must already be resampled onto `beta0`'s `(line, pixel)`
grid — caller's job." This module is that caller: `_dem_on_sar_grid`
interpolates the GCP tie points' lat/lon onto the full-resolution grid (same
`.interp` idiom `terrain._local_incidence_geometry` already uses for the
sparse incidence-angle grid), then bilinearly samples the acquired DEM
(Copernicus DEM, EPSG:4326 — same CRS as GCP lat/lon, confirmed by
`test_dem.py`'s own fixture, so no reprojection needed) via the DEM's affine
inverse + `scipy.ndimage.map_coordinates` (`scipy` is already an installed
transitive dependency of `rasterio`, not a new one).

**Border noise is cropped, not NaN-masked in place.** `terrain_flatten`
raises on any non-finite/implausible pixel *anywhere* in its input (T-028, by
design — "a broken chain, not a real land-cover reading"). A real GRD
product's zero-DN border margin produces exactly that (`log10(0) == -inf`) if
fed through uncropped, whether or not it's explicitly NaN'd first. Cropping
the margin's bounding box out before calibration — not after — is what
actually satisfies both T-027's border-removal step and T-028's plausibility
gate at once; this is what "border noise removal" as a chain step must mean.
Layover/shadow, by contrast, is deliberately *not* excluded here — it's a
retained band, per `terrain.py`'s own docstring ("excluding those pixels
first is the caller's job" — M08's aggregation, not this one).
"""

from __future__ import annotations

import json
import os
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import rioxarray  # noqa: F401 — registers the `.rio` accessor
import xarray as xr
from omegaconf import DictConfig
from scipy.ndimage import map_coordinates

from pact.core.caching import write_stage_manifest
from pact.core.constants import INCIDENCE_ANGLE_EXPONENT, REF_INCIDENCE_ANGLE_DEG
from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.preprocess_sar import angle_norm, calibrate, terrain

_STAGE = "preprocess_sar"


# --- real product I/O boundary (see module docstring) ----------------------


@dataclass(frozen=True)
class _SceneMeta:
    platform: str  # C-04's "S1A"/"S1C"/"S1D"
    acquisition_time: datetime  # UTC
    mode: str  # e.g. "IW" — GRD has no sub-swath split
    polarizations: tuple[str, ...]


@dataclass(frozen=True)
class _ScenePolData:
    digital_number: xr.DataArray  # (line, pixel)
    noise_range_lut: xr.DataArray  # (line, pixel), sparse
    beta_nought_lut: xr.DataArray  # (line, pixel), sparse
    geom: terrain.SarGeometry


def _ensure_extracted(scene: Path) -> Path:
    """Extract `scene` (a `.zip` SAFE product) to a sibling `.SAFE` directory, once.

    Live-verified T-030: opening a SAFE product straight from its `.zip` —
    whether passed raw (read as if the zip bytes *were* the manifest XML) or
    via fsspec's `zip://` chaining — hits a genuine Windows bug in the
    installed `xarray_sentinel`/fsspec stack: `find_available_groups`'s
    internal `os.path.join` builds a backslash-separated path for *every*
    annotation/calibration/noise/gcp file lookup, and a zip archive's
    internal index is always forward-slash-only, so each one raises
    `KeyError`. Not this module's bug to fix (or safely monkeypatch — that
    would reach into third-party internals for every future zip open, not
    just this scene). Extracting once, to a real directory, sidesteps the
    whole class of it — a real filesystem accepts both separators.

    Idempotent (skips if the target directory already exists) and named to
    match `download_scenes`' own `dest/sensor/{scene_id}.zip` convention, so
    the extraction target is always derivable, never guessed. An
    already-extracted directory (no `.zip` suffix) passes through unchanged.
    """
    if scene.suffix != ".zip":
        return scene
    dest = scene.parent / f"{scene.stem}.SAFE"
    if not dest.exists():
        try:
            with zipfile.ZipFile(scene) as zf:
                zf.extractall(scene.parent)
        except zipfile.BadZipFile as exc:
            raise PactError(
                f"{scene} is not a valid zip archive (corrupt/truncated download).",
                stage=_STAGE,
                record_id=scene.stem,
                reason_code="corrupt_product",
            ) from exc
    return dest


def _open_scene_meta(scene: Path) -> _SceneMeta:
    """Product-level metadata from a Sentinel-1 SAFE product's root group."""
    root = xr.open_dataset(str(_ensure_extracted(scene)), engine="sentinel-1")
    attrs = root.attrs
    return _SceneMeta(
        platform=f"S1{attrs['number']}",
        # Manifest timestamps are UTC instants written without a tz suffix
        # (live-verified T-030) -- localized, not just parsed naive, to match
        # C-04's "acquisition_time: UTC" contract and apply_orbit's own
        # "must be UTC-aware" requirement.
        acquisition_time=pd.Timestamp(attrs["start_time"], tz="UTC").to_pydatetime(),
        mode=attrs["mode"],
        polarizations=tuple(attrs["transmitter_receiver_polarisations"]),
    )


def _open_scene_pol(scene: Path, mode: str, pol: str) -> _ScenePolData:
    """One polarization's measurement + calibration + noise + geometry.

    Raises:
        ValueError: `{mode}/{pol}` isn't a group in this product
            (`open_sentinel1_dataset`'s own error for an unknown group).
    """
    url = str(_ensure_extracted(scene))
    group = f"{mode}/{pol}"
    measurement = xr.open_dataset(url, engine="sentinel-1", group=group)
    dn = measurement["measurement"]
    if "azimuth_time" in dn.dims:  # GRD "Ground Range" products: restore (line, pixel)
        dn = dn.swap_dims({"azimuth_time": "line", "ground_range": "pixel"})

    cal = xr.open_dataset(url, engine="sentinel-1", group=f"{group}/calibration")
    noise = xr.open_dataset(url, engine="sentinel-1", group=f"{group}/noise_range")
    gcp = xr.open_dataset(url, engine="sentinel-1", group=f"{group}/gcp")
    if "azimuth_time" in gcp.dims:
        gcp = gcp.swap_dims({"azimuth_time": "line", "slant_range_time": "pixel"})

    geom = terrain.SarGeometry(
        incidence_angle_deg=gcp["incidenceAngle"],
        azimuth_spacing_m=float(dn.attrs["azimuth_pixel_spacing"]),
        range_spacing_m=float(dn.attrs["range_pixel_spacing"]),
        gcp=gcp,
    )
    return _ScenePolData(
        digital_number=dn,
        noise_range_lut=noise["noiseRangeLut"],
        beta_nought_lut=cal["betaNought"],
        geom=geom,
    )


# --- per-scene chain ---------------------------------------------------------


def _crop_to_valid(dn: xr.DataArray, border_invalid: xr.DataArray) -> xr.DataArray:
    """Crop `dn` to the bounding box of pixels `border_invalid` doesn't flag.

    See module docstring — this, not in-place NaN-masking, is what lets
    `terrain_flatten` run on a real scene without tripping its plausibility
    gate on the zero-DN margin.

    Raises:
        PactError (`reason_code="all_border_noise"`): every pixel flagged —
            degenerate, nothing to process.
    """
    valid = ~border_invalid.to_numpy()
    valid_lines = np.where(valid.any(axis=1))[0]
    valid_pixels = np.where(valid.any(axis=0))[0]
    if valid_lines.size == 0 or valid_pixels.size == 0:
        raise PactError(
            "No valid (non-border) pixels in this polarization's digital number.",
            stage=_STAGE,
            reason_code="all_border_noise",
        )
    lines = dn["line"].to_numpy()[[valid_lines.min(), valid_lines.max()]]
    pixels = dn["pixel"].to_numpy()[[valid_pixels.min(), valid_pixels.max()]]
    return dn.sel(line=slice(lines[0], lines[1]), pixel=slice(pixels[0], pixels[1]))


def _dem_on_sar_grid(
    dem_path: Path, gcp: xr.Dataset, line: xr.DataArray, pixel: xr.DataArray
) -> xr.DataArray:
    """Resample the acquired DEM onto the SAR's full-resolution `(line, pixel)` grid.

    See module docstring. `dem_path` is `acquire_dem`'s (T-026) output —
    Copernicus DEM, EPSG:4326, same CRS as `gcp`'s lat/lon.

    Args:
        dem_path: Void-filled DEM GeoTIFF (band 1 = `elevation_m`).
        gcp: `SarGeometry.gcp`, already `(line, pixel)`-indexed.
        line, pixel: The target grid's coordinates (e.g. `beta0["line"]`).

    Returns:
        Elevation, metres, dims `(line, pixel)`, `dem_path`'s nodata pixels
        sampled through like any other (never fabricated — a DEM void that
        reached this point was already filled or flagged by `acquire_dem`).
    """
    lat = gcp["latitude"].interp(line=line, pixel=pixel).to_numpy()
    lon = gcp["longitude"].interp(line=line, pixel=pixel).to_numpy()
    with rasterio.open(dem_path) as ds:
        elevation = ds.read(1)
        inv_transform = ~ds.transform
    cols, rows = inv_transform * (lon, lat)
    sampled = map_coordinates(elevation, [rows, cols], order=1, mode="nearest")
    return xr.DataArray(
        sampled.astype(np.float32), dims=("line", "pixel"), coords={"line": line, "pixel": pixel}
    )


def _write_interim_geotiff(path: Path, bands: dict[str, xr.DataArray], dst_crs: str) -> None:
    """Write `bands` (all sharing one geocoded grid) as one multi-band GeoTIFF."""
    names = list(bands.keys())
    shape = bands[names[0]].shape
    for name in names[1:]:
        if bands[name].shape != shape:
            raise PactError(
                f"Band {name!r} shape {bands[name].shape} != {names[0]!r} shape {shape} "
                "-- geocoded bands must share one grid.",
                stage=_STAGE,
                reason_code="band_shape_mismatch",
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    # Match preprocess_optical.chain's writer exactly: deflate+predictor-3
    # (float32 γ⁰/angle rasters compress ~3x, and an uncompressed geocoded
    # GRD footprint at 10 m is ~10 GB), BigTIFF (a full GRD scene exceeds the
    # 4 GB classic-TIFF cap), and a .tmp-then-rename so a killed process never
    # leaves a corrupt file where `process_batch`'s existence-check trusts it.
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")  # see optical chain.py
    with rasterio.open(
        tmp_path,
        "w",
        driver="GTiff",
        height=shape[0],
        width=shape[1],
        count=len(names),
        dtype="float32",
        crs=dst_crs,
        transform=bands[names[0]].rio.transform(),
        nodata=np.nan,
        compress="deflate",
        predictor=3,
        interleave="band",
        bigtiff="YES",
    ) as out:
        for i, name in enumerate(names, start=1):
            out.write(bands[name].to_numpy().astype(np.float32), i)
            out.set_band_description(i, name)
    tmp_path.replace(path)


def process_scene(scene: Path, dem: Path, cfg: DictConfig) -> Path:
    """Run the fixed SAR chain (ADR-0004) on one scene, writing an interim GeoTIFF.

    Args:
        scene: Path to a Sentinel-1 GRD SAFE product (`.zip` or extracted dir).
        dem: Void-filled DEM GeoTIFF covering `scene`'s footprint
            (`acquire_dem`'s output, T-026).
        cfg: Composed config; reads `cfg.features.dst_crs`/`resolution_m`.

    Returns:
        Path to the written interim GeoTIFF (`gamma0_{pol}_db` and
        `gamma0_{pol}_range_flag` per available polarization,
        `local_incidence_angle_deg`, `layover_shadow_mask`), at
        `get_paths(cfg).interim / "sentinel1" / f"{scene.stem}.tif"`.

    Raises:
        PactError: orbit file unavailable, a polarization's border noise
            leaves no valid pixels, γ⁰ implausible anywhere, geocoded bands
            misaligned, or no declared polarization could be opened at all —
            every case a caller should quarantine, not retry in-process.
    """
    logger = get_logger(__name__)
    meta = _open_scene_meta(scene)
    dst_crs = str(cfg.features.dst_crs)
    resolution_m = float(cfg.features.resolution_m)

    # Fetched/cached for the record (T-027's own DoD); not consumed by the
    # GCP-based geocoding path below — same as today, see terrain.py's scope
    # decision docstring.
    orbit_cache = get_paths(cfg).interim / "orbit_files"
    calibrate.apply_orbit(meta.platform, meta.acquisition_time, orbit_cache, cfg)

    geocoded: dict[str, xr.DataArray] = {}
    shared_geom: terrain.SarGeometry | None = None
    shared_dem_grid: xr.DataArray | None = None
    lia_deg: xr.DataArray | None = None

    for pol in meta.polarizations:
        try:
            pol_data = _open_scene_pol(scene, meta.mode, pol)
        except (KeyError, ValueError, OSError):
            logger.info("process_scene: %s not available in %s, skipping.", pol, scene)
            continue

        border_invalid = calibrate.border_noise_mask(pol_data.digital_number)
        dn = _crop_to_valid(pol_data.digital_number, border_invalid)
        denoised = calibrate.thermal_noise_removal(dn, pol_data.noise_range_lut)
        beta0 = calibrate.calibrate_beta0(denoised, pol_data.beta_nought_lut)

        if shared_geom is None:
            shared_geom = pol_data.geom
            shared_dem_grid = _dem_on_sar_grid(dem, shared_geom.gcp, beta0["line"], beta0["pixel"])
            lia_deg = terrain.local_incidence_angle_deg(shared_dem_grid, shared_geom)
            layover_shadow = terrain.layover_shadow_mask(shared_dem_grid, shared_geom)
            geocoded["local_incidence_angle_deg"] = terrain.geocode(
                lia_deg, shared_geom, dst_crs, resolution_m
            )
            geocoded["layover_shadow_mask"] = terrain.geocode(
                layover_shadow.astype(np.float32), shared_geom, dst_crs, resolution_m
            )

        assert shared_dem_grid is not None and lia_deg is not None  # set above; mypy narrowing
        gamma0_db = terrain.terrain_flatten(beta0, shared_dem_grid, shared_geom)
        # Flags the same finite-but-outside-[-30,5]dB pixels terrain_flatten's
        # own bounded-fraction check tolerated (T-030 amendment) -- computed
        # pre-angle-norm, on the exact values that check validated.
        range_flag = terrain.gamma0_range_flag(gamma0_db)
        gamma0_norm_db = angle_norm.normalize_incidence_angle(
            gamma0_db, lia_deg, REF_INCIDENCE_ANGLE_DEG, INCIDENCE_ANGLE_EXPONENT
        )
        geocoded[f"gamma0_{pol.lower()}_db"] = terrain.geocode(
            gamma0_norm_db, shared_geom, dst_crs, resolution_m
        )
        geocoded[f"gamma0_{pol.lower()}_range_flag"] = terrain.geocode(
            range_flag.astype(np.float32), shared_geom, dst_crs, resolution_m
        )

    if shared_geom is None:
        raise PactError(
            f"No declared polarization {meta.polarizations} of {scene} could be opened.",
            stage=_STAGE,
            record_id=scene.stem,
            reason_code="no_polarization_available",
        )

    out_path = get_paths(cfg).interim / "sentinel1" / f"{scene.stem}.tif"
    _write_interim_geotiff(out_path, geocoded, dst_crs)
    return out_path


# --- batch runner -------------------------------------------------------------


@dataclass(frozen=True)
class _RowResult:
    index: int
    status: str  # "done" | "quarantined"
    output_path: str | None
    reason: str | None


def _process_row(
    index: int, scene_id: str, sensor_dir: Path, dem: Path, cfg: DictConfig
) -> _RowResult:
    """Process one inventory row; never raises (mirrors `download_scenes`' `_download_one`)."""
    scene_path = sensor_dir / f"{scene_id}.zip"
    try:
        out = process_scene(scene_path, dem, cfg)
        return _RowResult(index, "done", str(out), None)
    except PactError as exc:
        return _RowResult(index, "quarantined", None, exc.reason_code or "sar_process_failed")


def _manifest_path(cfg: DictConfig) -> Path:
    return get_paths(cfg).raw.parent / _STAGE / ".manifest.json"


def process_batch(inv: pd.DataFrame, cfg: DictConfig) -> pd.DataFrame:
    """Run `process_scene` over every not-yet-`"done"` SAR row in `inv`.

    Resumable and idempotent: rows already `sar_status == "done"` are
    skipped (same convention as `download_scenes`' `download_status` check).
    Any single scene's `PactError` is caught and quarantined
    (`sar_status="quarantined"`, `sar_quarantine_reason`); the batch never
    aborts on one bad scene (ADR-0028 rule 3). Optical rows pass through
    untouched. Writes a `StageManifest` (C-14) after running — the first
    real use of `core.caching` anywhere in the pipeline.

    Args:
        inv: C-04-shaped `DataFrame` (e.g. `filter_inventory`'s output).
        cfg: Composed config. `cfg.features.n_workers`: `None`/falsy runs
            sequentially in-process (also the only path exercised by tests —
            `ProcessPoolExecutor` workers are separate re-imported processes
            under Windows' `spawn` start method, invisible to a monkeypatched
            I/O boundary); an int `>1` dispatches through a real
            `ProcessPoolExecutor` (DoD: "process-pool parallelism").

    Returns:
        `inv` with `sar_status`, `sar_output_path`, `sar_quarantine_reason`
        updated per SAR row. Column set, row order, row count unchanged.

    Raises:
        PactError (`reason_code="dem_missing"`): no DEM at the expected path
            — a stage-level failure, nothing is processable without one.
    """
    logger = get_logger(__name__)
    if not len(inv):
        return inv

    paths = get_paths(cfg)
    # Region-qualified filename -- found live, 2026-09-13 (03_preprocess.py's
    # own stage_dem/stage_sar): a bare "dem.tif" means two regions built in
    # the same tree silently overwrite each other's DEM.
    #
    # Still assumes ONE dem covers the whole `inv` batch -- correct for a
    # geographically contiguous region (this function's original design
    # intent), NOT for a scattered multi-district one. The scattered case
    # (`primary.yaml`: 19 districts, Himachal Pradesh to Karnataka) needs a
    # DEM per district instead of one region-wide mosaic (same incident,
    # 2026-09-13: a single mosaic over that footprint is tens of GB of
    # mostly-empty space, built as an in-memory array first -- a memory
    # risk, not just disk). `03_preprocess.py`'s `stage_dem`/`_process_sensor`
    # do this correctly, per-scene, using each row's own `district` --
    # a script-local inventory column, not part of C-04's declared contract,
    # so it isn't something this M04 function can depend on. This function
    # (unused by the real pipeline -- `03_preprocess.py` never calls it,
    # see its own `ponytail:` note) is left on its original single-DEM
    # contract; a caller with a scattered AOI must not use it as-is.
    dem_path = paths.interim / f"{cfg.region.name}_dem.tif"
    if not dem_path.exists():
        raise PactError(
            f"No DEM at {dem_path} -- run acquire_dem (T-026) first.",
            stage=_STAGE,
            reason_code="dem_missing",
        )
    # Matches download_scenes' own convention exactly: dest/sensor/{scene_id}.zip,
    # sensor="sar" (C-04's literal value) -- live-verified T-030, this used to
    # say "sentinel1" and never matched what download_scenes actually writes.
    sensor_dir = paths.raw / "sar"

    is_sar = inv["sensor"] == "sar"
    todo = [i for i in inv.index[is_sar] if inv.at[i, "sar_status"] != "done"]

    statuses = list(inv["sar_status"])
    outputs = list(inv["sar_output_path"])
    reasons = list(inv["sar_quarantine_reason"])

    def _apply(result: _RowResult) -> None:
        statuses[result.index] = result.status
        outputs[result.index] = result.output_path
        reasons[result.index] = result.reason
        if result.status == "quarantined":
            logger.info(
                "process_batch: quarantined %s (%s)",
                inv.at[result.index, "scene_id"],
                result.reason,
            )

    configured_workers = cfg.features.n_workers
    n_workers = int(configured_workers) if configured_workers else (os.cpu_count() or 1)
    start = time.monotonic()

    if todo:
        if n_workers > 1:
            with ProcessPoolExecutor(max_workers=n_workers) as pool:
                futures = {
                    pool.submit(
                        _process_row, i, str(inv.at[i, "scene_id"]), sensor_dir, dem_path, cfg
                    ): i
                    for i in todo
                }
                for future in as_completed(futures):
                    _apply(future.result())
        else:
            for i in todo:
                _apply(_process_row(i, str(inv.at[i, "scene_id"]), sensor_dir, dem_path, cfg))

    elapsed = time.monotonic() - start
    if todo:
        throughput = len(todo) / elapsed if elapsed > 0 else float("inf")
        logger.info(
            "process_batch: %d scene(s) in %.1fs (%.2f scenes/s).", len(todo), elapsed, throughput
        )

    out = inv.copy()
    out["sar_status"] = statuses
    out["sar_output_path"] = outputs
    out["sar_quarantine_reason"] = reasons

    sar_rows = out[is_sar]
    n_done = int((sar_rows["sar_status"] == "done").sum())
    n_quarantined = int((sar_rows["sar_status"] == "quarantined").sum())
    manifest_outputs = [Path(p) for p in sar_rows["sar_output_path"] if p]

    write_stage_manifest(_STAGE, inputs=[dem_path], outputs=manifest_outputs, cfg=cfg)
    manifest_path = _manifest_path(cfg)
    manifest = json.loads(manifest_path.read_text())
    manifest["n_records"] = n_done
    manifest["n_quarantined"] = n_quarantined
    manifest_path.write_text(json.dumps(manifest, indent=2))

    return out
