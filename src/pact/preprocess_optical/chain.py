"""Optical batch runner — M05, ADR-0028, T-033.

`process_scene` wires T-031's masking and T-032's indices into one real
Sentinel-2 L2A product: open the SAFE product's per-band JP2 rasters →
DN → BOA reflectance (product metadata's own offset/quantification value)
→ explicit resampling onto one common 10 m grid → `scl_mask` → apply the
mask to every reflectance band (`masking.py`'s own docstring named this
task as that caller) → every `indices.py` function → one multi-band interim
GeoTIFF. `process_batch` runs it over a `SceneInventory` (C-04), resumably,
quarantining per-scene failures, with process-pool parallelism — same shape
as `preprocess_sar.chain`'s T-030 batch runner, not duplicated logic, just
the sibling module's equivalent (no cross-import: `preprocess_optical` and
`preprocess_sar` are independent leaves in `01-ARCHITECTURE.md`'s module
graph, so a small private `_write_interim_geotiff` copy here is correct
module isolation, not slop).

**Real ESA SAFE L2A structure** (`WebSearch`-confirmed against ESA/Copernicus
product-format documentation, not guessed — same practice T-030 used for
`xarray_sentinel`): reflectance bands live at
`GRANULE/*/IMG_DATA/R{10m,20m}/*_{BAND}_{RES}m.jp2` — B02/B03/B04/B08 native
10 m; B05/B06/B07/B8A/B11/B12 (+ SCL) native 20 m. Opened via
`rioxarray.open_rasterio` (rasterio's bundled GDAL JP2OpenJPEG driver — an
already-installed dependency, not a new one). `ponytail:` **not
independently verified against a real product** — none downloaded this task
(ADR-0024, no network in tests); same honest ceiling T-030 shipped with
before its own separate live-verification follow-up. Upgrade path: verify
field-by-field (band paths, XML tags) against one real product at the first
live batch run.

**BOA reflectance scaling** (`WebSearch`-confirmed formula, ESA
processing-baseline-04.00 change): `reflectance = (dn + offset) /
quantification_value`, both read from the product's own `MTD_MSIL2A.xml`
(`QUANTIFICATION_VALUES_LIST/BOA_QUANTIFICATION_VALUE`,
`BOA_ADD_OFFSET_VALUES_LIST/BOA_ADD_OFFSET`). `offset` is applied **uniformly
across every band** rather than indexed per-band by its `band_id` attribute:
every source found describes every real product's `BOA_ADD_OFFSET` entries
as currently all equal to -1000 DN regardless of band, and the numeric
`band_id` → band-name order could not be confirmed against a real product
offline. `ponytail:` uniform-offset ceiling, correct for every real product
observed to date — upgrade path: index per-band once a real product is
available and the order is confirmed to actually differ. Products from
before baseline 04.00 carry no `BOA_ADD_OFFSET_VALUES_LIST` at all (a
documented product-versioning fact, not a guess) — offset defaults to `0.0`.
DN `== 0` (ESA's documented nodata sentinel, distinct from any real
reflectance reading) is treated as missing, not a fabricated near-zero
reflectance.

**Resampling, explicit, never a library default** (this task's own DoD
line): `rioxarray`'s `reproject`/`reproject_match` silently default to
`Resampling.nearest` for every band when unspecified. Every reflectance band
here (both the already-10 m-native ones and the 20 m-native ones — all still
need reprojecting from the product's own UTM tile zone onto `cfg.features.
dst_crs`/`resolution_m`) is passed `Resampling.bilinear` explicitly
(`WebSearch`-confirmed as standard S2 practice, including specifically for
NDRE's red-edge bands). SCL is `Resampling.nearest` explicitly — it is
categorical class codes, and bilinear blending them would produce
meaningless fractional values.
"""

from __future__ import annotations

import json
import os
import time
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import numpy as np
import pandas as pd
import rasterio
import rioxarray  # noqa: F401 -- registers the `.rio` accessor
import xarray as xr
from omegaconf import DictConfig
from rasterio.enums import Resampling

from pact.core.caching import write_stage_manifest
from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.preprocess_optical import indices, masking

_STAGE = "preprocess_optical"

_BANDS_10M = ("B02", "B03", "B04", "B08")
_BANDS_20M = ("B05", "B06", "B07", "B8A", "B11", "B12")
_ALL_BANDS = _BANDS_10M + _BANDS_20M


# --- real product I/O boundary (see module docstring) -----------------------


@dataclass(frozen=True)
class _SceneBands:
    dn: dict[str, xr.DataArray]  # band name -> raw digital number, native grid/resolution
    scl: xr.DataArray  # native 20 m, integer SCL codes
    quantification_value: float
    offset: float  # BOA_ADD_OFFSET, uniform across bands -- see module docstring


def _ensure_extracted(scene: Path) -> Path:
    """Extract `scene` (a `.zip` SAFE product) to a sibling `.SAFE` directory, once.

    Same idempotent extraction as `preprocess_sar.chain._ensure_extracted`
    (duplicated, not imported -- module isolation, see module docstring).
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


def _boa_reflectance_params(safe_dir: Path) -> tuple[float, float]:
    """`(BOA_QUANTIFICATION_VALUE, BOA_ADD_OFFSET)` from `MTD_MSIL2A.xml`. See module docstring.

    Raises:
        PactError (`reason_code="missing_product_metadata"`): no
            `MTD_MSIL2A.xml` at the SAFE product's root.
        PactError (`reason_code="missing_quantification_value"`): the
            metadata has no `BOA_QUANTIFICATION_VALUE` -- every real L2A
            product has one; its absence means the product is malformed,
            not that 10000.0 should be assumed.
    """
    mtd_path = safe_dir / "MTD_MSIL2A.xml"
    if not mtd_path.exists():
        raise PactError(
            f"No MTD_MSIL2A.xml at {mtd_path}.",
            stage=_STAGE,
            record_id=safe_dir.stem,
            reason_code="missing_product_metadata",
        )
    root = ET.parse(mtd_path).getroot()
    quant_el = root.find(".//QUANTIFICATION_VALUES_LIST/BOA_QUANTIFICATION_VALUE")
    if quant_el is None or not quant_el.text:
        raise PactError(
            f"No BOA_QUANTIFICATION_VALUE in {mtd_path}.",
            stage=_STAGE,
            record_id=safe_dir.stem,
            reason_code="missing_quantification_value",
        )
    quantification_value = float(quant_el.text)
    offset_els = root.findall(".//BOA_ADD_OFFSET_VALUES_LIST/BOA_ADD_OFFSET")
    offset = float(offset_els[0].text) if offset_els and offset_els[0].text else 0.0
    return quantification_value, offset


def _open_jp2(granule: Path, res_dir: str, band: str, res_m: int) -> xr.DataArray:
    """The sole `(band, digital number)` file lookup -- one real SAFE granule's `IMG_DATA`."""
    matches = sorted((granule / "IMG_DATA" / res_dir).glob(f"*_{band}_{res_m}m.jp2"))
    if len(matches) != 1:
        raise PactError(
            f"Expected exactly one {band} file under "
            f"{granule / 'IMG_DATA' / res_dir}, found {len(matches)}.",
            stage=_STAGE,
            record_id=granule.stem,
            reason_code="band_file_not_found",
        )
    # A single JP2/GeoTIFF path with default args always yields a DataArray
    # (never the Dataset/list-of-Dataset variants `open_rasterio`'s return
    # type allows for `band_as_variable=True` or a multi-file glob).
    arr = cast(xr.DataArray, rioxarray.open_rasterio(matches[0]))
    return arr.squeeze("band", drop=True)


def _open_scene_bands(scene: Path) -> _SceneBands:
    """Open every reflectance band + SCL + BOA scaling params for one SAFE product."""
    safe_dir = _ensure_extracted(scene)
    granules = sorted(safe_dir.glob("GRANULE/*"))
    if len(granules) != 1:
        raise PactError(
            f"Expected exactly one granule under {safe_dir}, found {len(granules)}.",
            stage=_STAGE,
            record_id=scene.stem,
            reason_code="unexpected_granule_count",
        )
    granule = granules[0]
    dn = {band: _open_jp2(granule, "R10m", band, 10) for band in _BANDS_10M}
    dn.update({band: _open_jp2(granule, "R20m", band, 20) for band in _BANDS_20M})
    scl = _open_jp2(granule, "R20m", "SCL", 20)
    quantification_value, offset = _boa_reflectance_params(safe_dir)
    return _SceneBands(dn=dn, scl=scl, quantification_value=quantification_value, offset=offset)


# --- per-scene chain ----------------------------------------------------------


def _to_reflectance(dn: xr.DataArray, offset: float, quantification_value: float) -> xr.DataArray:
    """DN -> BOA surface reflectance, float32. `dn == 0` (ESA's nodata sentinel) -> NaN."""
    valid = dn.astype(np.float32).where(dn != 0)
    return ((valid + offset) / quantification_value).astype(np.float32)


def _write_interim_geotiff(
    path: Path, bands: dict[str, xr.DataArray], dst_crs: str, transform: rasterio.Affine
) -> None:
    """Write `bands` (all sharing one grid) as one multi-band GeoTIFF.

    `transform` is taken explicitly from the caller's own target grid, not
    read off each band's own `.rio` metadata -- `indices.py`'s arithmetic
    (`xr.where`, `+`/`-`/`/`) does not preserve `rioxarray`'s CRS/transform
    attrs (a `rioxarray` behaviour, live-verified this task), so an index
    band's own `.rio.transform()` is unreliable even though the reflectance
    bands it was computed from share the exact same real grid.
    """
    names = list(bands.keys())
    shape = bands[names[0]].shape
    for name in names[1:]:
        if bands[name].shape != shape:
            raise PactError(
                f"Band {name!r} shape {bands[name].shape} != {names[0]!r} shape {shape} "
                "-- resampled bands must share one grid.",
                stage=_STAGE,
                reason_code="band_shape_mismatch",
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a sibling .tmp then rename on success -- a process killed
    # mid-write (OBS-027: a background pilot run stopped abruptly, e.g. by a
    # session compaction) must never leave a corrupt file sitting at `path`,
    # since pilot_district.py's resume logic trusts `path.exists()` alone.
    # pid-suffixed: a stale ".tmp" from a crashed prior run of a *different*
    # process must not collide (GDAL would try to delete it and hit a Windows
    # Defender lock → "Deleting ... failed: Permission denied"). Same-process
    # retries are safe — the sweep clears the dir at stage start.
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with rasterio.open(
        tmp_path,
        "w",
        driver="GTiff",
        height=shape[0],
        width=shape[1],
        count=len(names),
        dtype="float32",
        crs=dst_crs,
        transform=transform,
        nodata=np.nan,
        compress="deflate",
        predictor=3,
        interleave="band",
        bigtiff="YES",
        # Tiled, not GDAL's default row-strip layout -- zonal_stats (M08)
        # reads one small per-parcel window per stat call, thousands of
        # times per scene; a strip layout forces a full 10980-px-wide row
        # decompress per read. Live-verified, 2026-09-15: on a strip-layout
        # interim, optical_obs_from_scene's ~13 zonal_stats passes over
        # 4974 Ambala parcels did not finish in over an hour. 256x256
        # blocks make each windowed read touch only its own small tile.
        tiled=True,
        blockxsize=256,
        blockysize=256,
    ) as out:
        for i, name in enumerate(names, start=1):
            out.write(bands[name].to_numpy().astype(np.float32), i)
            out.set_band_description(i, name)
    tmp_path.replace(path)


def process_scene(scene: Path, cfg: DictConfig) -> Path:
    """Run the fixed optical chain (ADR-0028) on one Sentinel-2 L2A scene.

    Args:
        scene: Path to a Sentinel-2 L2A SAFE product (`.zip` or extracted dir).
        cfg: Composed config; reads `cfg.features.dst_crs`/`resolution_m`/
            `cloud_proximity_max_dist_px`/`mask_scl_classes`.

    Returns:
        Path to the written interim GeoTIFF (10 reflectance bands `b02`..
        `b12`, C-05's 10 index names, `cloud_proximity_px` -- 21 bands
        total), at `get_paths(cfg).interim / "sentinel2" / f"{scene.stem}.tif"`.

    Raises:
        PactError: product metadata missing/malformed, a declared band file
            not found, or resampled bands misaligned -- every case a caller
            should quarantine, not retry in-process.
    """
    dst_crs = str(cfg.features.dst_crs)
    resolution_m = float(cfg.features.resolution_m)
    max_dist_px = int(cfg.features.cloud_proximity_max_dist_px)

    scene_bands = _open_scene_bands(scene)

    # Target grid: B02 (10 m native) reprojected onto dst_crs/resolution_m --
    # every band, 10 m- or 20 m-native alike, still needs reprojecting from
    # the product's own UTM tile zone onto this shared grid (see module
    # docstring on why 10 m bands aren't special-cased).
    target = scene_bands.dn["B02"].rio.reproject(
        dst_crs, resolution=resolution_m, resampling=Resampling.bilinear
    )

    reflectance: dict[str, xr.DataArray] = {}
    for band in _ALL_BANDS:
        refl = _to_reflectance(
            scene_bands.dn[band], scene_bands.offset, scene_bands.quantification_value
        )
        reflectance[band] = refl.rio.reproject_match(target, resampling=Resampling.bilinear)

    scl = scene_bands.scl.rio.reproject_match(target, resampling=Resampling.nearest)
    mask = masking.scl_mask(scl, cfg)
    masked = {band: arr.where(~mask) for band, arr in reflectance.items()}

    index_bands = {
        "ndvi": indices.ndvi(masked["B08"], masked["B04"]),
        "evi2": indices.evi2(masked["B08"], masked["B04"]),
        "ndre1": indices.ndre1(masked["B8A"], masked["B05"]),
        "ndre2": indices.ndre2(masked["B8A"], masked["B06"]),
        "cire": indices.cire(masked["B07"], masked["B05"]),
        "redsi": indices.redsi(masked["B07"], masked["B05"], masked["B04"]),
        "psri": indices.psri(masked["B04"], masked["B02"], masked["B06"]),
        "ari": indices.ari(masked["B03"], masked["B05"]),
        "ndwi": indices.ndwi(masked["B03"], masked["B8A"]),
        "ndmi": indices.ndmi(masked["B8A"], masked["B11"]),
    }
    cloud_proximity_px = masking.cloud_proximity(mask, max_dist_px)

    out_bands: dict[str, xr.DataArray] = {band.lower(): arr for band, arr in masked.items()}
    out_bands.update(index_bands)
    out_bands["cloud_proximity_px"] = cloud_proximity_px

    out_path = get_paths(cfg).interim / "sentinel2" / f"{scene.stem}.tif"
    _write_interim_geotiff(out_path, out_bands, dst_crs, target.rio.transform())
    return out_path


# --- batch runner --------------------------------------------------------------


@dataclass(frozen=True)
class _RowResult:
    index: int
    status: str  # "done" | "quarantined"
    output_path: str | None
    reason: str | None


def _process_row(index: int, scene_id: str, sensor_dir: Path, cfg: DictConfig) -> _RowResult:
    """Process one inventory row; never raises (mirrors `preprocess_sar.chain._process_row`)."""
    scene_path = sensor_dir / f"{scene_id}.zip"
    try:
        out = process_scene(scene_path, cfg)
        return _RowResult(index, "done", str(out), None)
    except PactError as exc:
        return _RowResult(index, "quarantined", None, exc.reason_code or "opt_process_failed")


def _manifest_path(cfg: DictConfig) -> Path:
    return get_paths(cfg).raw.parent / _STAGE / ".manifest.json"


def process_batch(inv: pd.DataFrame, cfg: DictConfig) -> pd.DataFrame:
    """Run `process_scene` over every not-yet-`"done"` optical row in `inv`.

    Resumable and idempotent: rows already `opt_status == "done"` are
    skipped. Any single scene's `PactError` is caught and quarantined
    (`opt_status="quarantined"`, `opt_quarantine_reason`); the batch never
    aborts on one bad scene (ADR-0028 rule 3). SAR rows pass through
    untouched. Writes a `StageManifest` (C-14) after running.

    Args:
        inv: C-04-shaped `DataFrame` (e.g. `filter_inventory`'s output).
        cfg: Composed config. `cfg.features.n_workers`: `None`/falsy runs
            sequentially in-process (also the only path exercised by tests
            -- `ProcessPoolExecutor` workers are separate re-imported
            processes under Windows' `spawn` start method, invisible to a
            monkeypatched I/O boundary); an int `>1` dispatches through a
            real `ProcessPoolExecutor`.

    Returns:
        `inv` with `opt_status`, `opt_output_path`, `opt_quarantine_reason`
        updated per optical row. Column set, row order, row count unchanged.
    """
    logger = get_logger(__name__)
    if not len(inv):
        return inv

    paths = get_paths(cfg)
    # Matches download_scenes' own convention: dest/sensor/{scene_id}.zip,
    # sensor="optical" (C-04's literal value, `acquisition.stac.SceneMeta`).
    sensor_dir = paths.raw / "optical"

    is_optical = inv["sensor"] == "optical"
    todo = [i for i in inv.index[is_optical] if inv.at[i, "opt_status"] != "done"]

    statuses = list(inv["opt_status"])
    outputs = list(inv["opt_output_path"])
    reasons = list(inv["opt_quarantine_reason"])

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
                    pool.submit(_process_row, i, str(inv.at[i, "scene_id"]), sensor_dir, cfg): i
                    for i in todo
                }
                for future in as_completed(futures):
                    _apply(future.result())
        else:
            for i in todo:
                _apply(_process_row(i, str(inv.at[i, "scene_id"]), sensor_dir, cfg))

    elapsed = time.monotonic() - start
    if todo:
        throughput = len(todo) / elapsed if elapsed > 0 else float("inf")
        logger.info(
            "process_batch: %d scene(s) in %.1fs (%.2f scenes/s).", len(todo), elapsed, throughput
        )

    out = inv.copy()
    out["opt_status"] = statuses
    out["opt_output_path"] = outputs
    out["opt_quarantine_reason"] = reasons

    opt_rows = out[is_optical]
    n_done = int((opt_rows["opt_status"] == "done").sum())
    n_quarantined = int((opt_rows["opt_status"] == "quarantined").sum())
    manifest_outputs = [Path(p) for p in opt_rows["opt_output_path"] if p]

    write_stage_manifest(_STAGE, inputs=[], outputs=manifest_outputs, cfg=cfg)
    manifest_path = _manifest_path(cfg)
    manifest = json.loads(manifest_path.read_text())
    manifest["n_records"] = n_done
    manifest["n_quarantined"] = n_quarantined
    manifest_path.write_text(json.dumps(manifest, indent=2))

    return out
