"""GEE Sentinel-1/2 fetch — M03, ADR-0003 amendments (T-112, T-119).

**PROVISIONAL.** This module exists solely for the GEE exceptions recorded in
the ADR-0003 amendments: the Gate G3 pilot (2026-09-05, T-112 — Ambala/Sirsa ×
Rabi 2023-24 / 2024-25) and the fallback-B slice-1 build (2026-09-08, T-119 —
Dharwad/Bagalkot/Gadag × Rabi 2018-19 … 2024-25). Both **sunset at the
CDSE/SNAP production build (Gate G5)**; production acquisition and preprocessing
stay on the CDSE/SNAP chain (`acquisition/stac.py`, M04, M05). The only
`scripts/03_preprocess.py` path that reaches this module is the opt-in
`--stage composite_gee` (T-119), which produces an M07 masking artifact, never
a modelling input.

**No compositing — for modelling inputs.** Each `ee.Image` in a filtered
collection is one real acquisition — `reduceRegions` aggregates it per parcel
polygon and every row carries that image's own `acquisition_time`. Nothing
that reaches the feature store is mosaicked, gap-filled or temporally reduced
(ADR-0008 holds). The one exception is `gee_seasonal_composite` (ADR-0003
second amendment, T-119): an SCL-masked median seasonal composite built
**only** as the wheat-mask / parcel-segmentation surface for M07 — the same
role `preprocess_optical.composites` fills from CDSE. It is never a modelling
input and `tests/unit/test_import_rules.py` keeps it out of the M11/M13/M14
path.

**Provisional deviations from ADR-0004 (recorded in the ADR-0003 amendment):**
`COPERNICUS/S1_GRD` is GEE's own σ⁰ product (≈ γ⁰ on the flat pilot terrain),
its border/thermal-noise handling is GEE's, and there is no DEM-based
layover/shadow mask (the pilot districts are flat alluvial plain).

Outputs are tidy DataFrames — one row per `(parcel_id, acquisition_time)`.
`scripts/05_build_featurestore.py` assembles C-05 rows from them; this module
does not write the feature store (same "supplies the function, not the
artifact" precedent as T-043–T-052).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import ee
import geopandas as gpd
import pandas as pd
from omegaconf import DictConfig
from shapely.geometry import mapping

from pact.core.exceptions import PactError
from pact.core.logging import get_logger

_LOGGER = get_logger(__name__)

_S2_COLLECTION = "COPERNICUS/S2_SR_HARMONIZED"
_S1_COLLECTION = "COPERNICUS/S1_GRD"

# Sentinel-2 L2A surface-reflectance bands, C-05 order. GEE names on the left,
# C-05 column names on the right.
_S2_BANDS: dict[str, str] = {
    "B2": "b02",
    "B3": "b03",
    "B4": "b04",
    "B5": "b05",
    "B6": "b06",
    "B7": "b07",
    "B8": "b08",
    "B8A": "b8a",
    "B11": "b11",
    "B12": "b12",
}
_S2_SCALE = 10_000.0  # S2_SR_HARMONIZED DN → reflectance 0-1

# gee_seasonal_composite band set (masking surface only, T-119). 10 reflectance
# bands in C-05 names + the 3 red-edge/NIR indices _prep_s2 already computes.
_S2_COMPOSITE_BANDS: tuple[str, ...] = (*_S2_BANDS.values(), "ndvi", "ndre1", "ndre2")

_initialized = False


def init_ee(cfg: DictConfig) -> None:
    """Initialise the Earth Engine client from `cfg.gee`.

    Uses a service-account key if `cfg.gee.service_account_key` is set,
    otherwise the stored user credentials from `earthengine authenticate`.
    Idempotent — safe to call per stage.

    Raises:
        PactError: `cfg.gee.project` is unset (EE now requires a Cloud
            project on every call and the stored credentials carry none).
    """
    global _initialized
    if _initialized:
        return
    project = cfg.gee.get("project")
    if not project:
        raise PactError(
            "cfg.gee.project is unset. Earth Engine requires a Cloud project id "
            "on every call. Set it (CLI: `+gee.project=<your-ee-project>`), or "
            "run `earthengine authenticate` and use that project. This path is "
            "the provisional Gate G3 pilot exception only (ADR-0003 amendment).",
            stage="acquisition",
            reason_code="missing_gee_project",
        )
    key = cfg.gee.get("service_account_key")
    if key:
        creds = ee.ServiceAccountCredentials(None, key_file=str(key))
        ee.Initialize(creds, project=str(project))
    else:
        ee.Initialize(project=str(project))
    _initialized = True


def _fc_from_parcels(parcels: gpd.GeoDataFrame, simplify_deg: float = 0.0) -> Any:
    """`ee.FeatureCollection` of parcel polygons, each carrying `parcel_id`.

    `parcels.geometry` must be EPSG:4326 (C-06). Built client-side and sent in
    the request, which has a 10 MB payload cap — keep batches to
    `cfg.gee.parcel_batch_size` and pass `simplify_deg` (`cfg.gee.geom_simplify_deg`)
    to thin raster-derived staircase boundaries.
    """
    if parcels.crs is not None and parcels.crs.to_epsg() != 4326:
        parcels = parcels.to_crs(4326)
    geoms = parcels.geometry
    if simplify_deg > 0:
        geoms = geoms.simplify(simplify_deg, preserve_topology=True)
    feats = [
        ee.Feature(ee.Geometry(mapping(geom)), {"parcel_id": str(pid)})
        for pid, geom in zip(parcels["parcel_id"], geoms, strict=True)
    ]
    return ee.FeatureCollection(feats)


def _reducer() -> Any:
    """mean + stdDev + p10 + p90 over each band, shared inputs (one pass)."""
    return (
        ee.Reducer.mean()
        .combine(ee.Reducer.stdDev(), sharedInputs=True)
        .combine(ee.Reducer.percentile([10, 90]), sharedInputs=True)
    )


def _aoi_rect(parcels: gpd.GeoDataFrame) -> Any:
    """Client-side bbox of the parcels as an `ee.Geometry.Rectangle` for `filterBounds`."""
    minx, miny, maxx, maxy = parcels.total_bounds
    return ee.Geometry.Rectangle([float(minx), float(miny), float(maxx), float(maxy)])


def _drive_service(cfg: DictConfig) -> Any:
    """A Drive v3 client on the same OAuth creds EE uses (the `drive` scope is present)."""
    import json

    import google.auth.transport.requests as gtr
    import google.oauth2.credentials as goc
    from ee import oauth
    from googleapiclient.discovery import build

    key = cfg.gee.get("service_account_key")
    if key:
        from google.oauth2 import service_account

        creds = service_account.Credentials.from_service_account_file(
            str(key), scopes=["https://www.googleapis.com/auth/drive"]
        )
    else:
        d = json.loads((Path.home() / ".config" / "earthengine" / "credentials").read_text())
        # Use the client_id/secret the refresh_token was actually issued under
        # (e.g. a per-project "notebook" authenticator client, T-121), not the
        # library's shared default (`oauth.CLIENT_ID`) — a token refresh must
        # be requested as the same OAuth client that issued it, or Google
        # rejects it with "unauthorized_client" regardless of scope/account
        # validity. Older credential files without these fields (issued under
        # the default shared client) fall back to it.
        creds = goc.Credentials(
            None,
            refresh_token=d["refresh_token"],
            token_uri="https://oauth2.googleapis.com/token",
            client_id=d.get("client_id", oauth.CLIENT_ID),
            client_secret=d.get("client_secret", oauth.CLIENT_SECRET),
            scopes=d["scopes"],
        )
        creds.refresh(gtr.Request())
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _download_drive_csv(cfg: DictConfig, name: str) -> pd.DataFrame:
    """Download `<name>.csv` from Drive root into a DataFrame, then delete it."""
    import io

    from googleapiclient.http import MediaIoBaseDownload

    drive = _drive_service(cfg)
    hits = (
        drive.files()
        .list(q=f"name = '{name}.csv' and trashed = false", fields="files(id,name)")
        .execute()
        .get("files", [])
    )
    if not hits:
        raise FileNotFoundError(f"Drive has no '{name}.csv' after the export task completed.")
    fid = hits[0]["id"]
    buf = io.BytesIO()
    dl = MediaIoBaseDownload(buf, drive.files().get_media(fileId=fid))
    done = False
    while not done:
        _, done = dl.next_chunk()
    drive.files().delete(fileId=fid).execute()
    buf.seek(0)
    return pd.read_csv(buf)


def _await_task(task: Any, desc: str) -> None:
    """Start an EE batch task and block until it finishes; raise on non-COMPLETED."""
    import time

    task.start()
    _LOGGER.info("_await_task: task %s (%s) started", task.id, desc)
    waited = 0
    while task.active():
        time.sleep(20)
        waited += 20
        if waited % 120 == 0:
            _LOGGER.info("_await_task: %s still %s (%ds)", desc, task.status().get("state"), waited)
    state = task.status().get("state")
    if state != "COMPLETED":
        raise PactError(
            f"GEE export {desc!r} ended {state}: {task.status().get('error_message', '')}",
            stage="acquisition",
            reason_code="gee_export_failed",
        )


def _export_reduce(
    ic: Any,
    fc: Any,
    prep_fn: Any,
    selectors: list[str],
    extra_props: tuple[str, ...],
    desc: str,
    cfg: DictConfig,
) -> pd.DataFrame:
    """Reduce every image in `ic` over `fc` via an Earth Engine batch export task.

    A per-image `reduceRegions` over a flattened whole-collection FeatureCollection
    is far past `getInfo`'s 5000-element cap, and looping images client-side is
    ~1 min/scene at pilot parcel counts. An `Export.table.toDrive` task runs the
    whole thing server-side in minutes regardless of size; we poll it, then pull
    the CSV from Drive with the same OAuth creds. One row per `(parcel, image)`.
    """

    def _per_image(img: Any) -> Any:
        img = ee.Image(img)
        reduced = prep_fn(img).reduceRegions(collection=fc, reducer=_reducer(), scale=10)
        props: dict[str, Any] = {"acq_ms": img.get("system:time_start")}
        for k in extra_props:
            props[k] = img.get(k)
        return reduced.map(lambda f: f.set(props))

    res = ic.map(_per_image).flatten()
    task = ee.batch.Export.table.toDrive(
        collection=res, description=desc, fileNamePrefix=desc, fileFormat="CSV", selectors=selectors
    )
    _await_task(task, desc)
    df = _download_drive_csv(cfg, desc)
    if df.empty:
        return df
    df["acquisition_time"] = pd.to_datetime(df.pop("acq_ms"), unit="ms", utc=True)
    return df


# --------------------------------------------------------------------------- optical


def _prep_s2(img: Any, valid_scl: list[int]) -> Any:
    """Scale reflectance to 0-1, mask to valid SCL, add ndvi/ndre1/ndre2/valid bands."""
    scl = img.select("SCL")
    valid = scl.eq(valid_scl[0])
    for c in valid_scl[1:]:
        valid = valid.Or(scl.eq(c))
    sr = img.select(list(_S2_BANDS)).divide(_S2_SCALE).updateMask(valid)
    ndvi = sr.normalizedDifference(["B8", "B4"]).rename("ndvi")
    ndre1 = sr.normalizedDifference(["B8A", "B5"]).rename("ndre1")
    ndre2 = sr.normalizedDifference(["B8A", "B6"]).rename("ndre2")
    # ponytail: `cloud_proximity_px` (C-05) is derived post-hoc in
    # fetch_optical_obs from valid_pixel_frac — a clean parcel (frac≈1) gets
    # the far sentinel, a cloud-touched one gets ~0. A true per-pixel
    # fastDistanceTransform is server-side O(scene) and made the pilot run
    # untenably slow (>20 s/scene); upgrade to it if the exact distance ever
    # matters more than "is cloud in/near this parcel".
    stacked = sr.addBands([ndvi, ndre1, ndre2, valid.rename("valid").unmask(0)])
    # copyProperties returns an Element; cast back so .reduceRegions is available.
    return ee.Image(stacked.copyProperties(img, ["system:time_start"]))


def fetch_optical_obs(
    parcels: gpd.GeoDataFrame, start: date, end: date, cfg: DictConfig, desc: str = "pact_opt"
) -> pd.DataFrame:
    """Per-parcel, per-acquisition Sentinel-2 optical values from GEE.

    One row per `(parcel_id, acquisition_time)` for every S2_SR_HARMONIZED
    scene intersecting the parcels between `start` and `end`. No compositing.
    `desc` names the batch-export task and its transient Drive CSV.

    Returns:
        Columns: `parcel_id`, `acquisition_time` (UTC); the 10 reflectance
        bands `b02`…`b12` (mean, 0-1) and `<band>_std`; `ndvi`, `ndvi_std`,
        `ndvi_p90_p10`, `ndre_std` (within-parcel heterogeneity of the
        server-side indices); `valid_pixel_frac` (0-1); `cloud_proximity_px`.
        Rows with no valid coverage (all bands masked) are dropped and the
        count logged — that is "absence of a row", not a row of nulls (C-05).
    """
    init_ee(cfg)
    valid_scl = list(cfg.gee.s2_valid_scl_classes)
    simplify = float(cfg.gee.get("geom_simplify_deg", 0.0))
    fc = _fc_from_parcels(parcels, simplify)
    ic = (
        ee.ImageCollection(_S2_COLLECTION)
        .filter(ee.Filter.date(start.isoformat(), end.isoformat()))
        .filterBounds(_aoi_rect(parcels))
    )
    selectors = (
        ["parcel_id", "acq_ms", "valid_mean", "ndvi_mean", "ndvi_stdDev", "ndvi_p10", "ndvi_p90"]
        + [f"{g}_mean" for g in _S2_BANDS]
        + ["ndre1_stdDev"]
    )
    df = _export_reduce(ic, fc, lambda img: _prep_s2(img, valid_scl), selectors, (), desc, cfg)
    if df.empty:
        _LOGGER.warning("fetch_optical_obs: no S2 scenes for %s..%s", start, end)
        return df

    out = pd.DataFrame({"parcel_id": df["parcel_id"], "acquisition_time": df["acquisition_time"]})
    for gee_name, col in _S2_BANDS.items():
        out[col] = df[f"{gee_name}_mean"]
    out["ndvi"] = df["ndvi_mean"]
    out["ndvi_std"] = df["ndvi_stdDev"]
    out["ndvi_p90_p10"] = df["ndvi_p90"] - df["ndvi_p10"]
    out["ndre_std"] = df["ndre1_stdDev"]
    out["valid_pixel_frac"] = df["valid_mean"]
    # ponytail: derived proxy — clean parcel → far sentinel (128 px), any
    # cloud in the parcel → 0. See _prep_s2 note.
    out["cloud_proximity_px"] = (out["valid_pixel_frac"] >= 0.999).astype(float) * 128.0

    n_before = len(out)
    out = out.dropna(subset=["b08"]).reset_index(drop=True)
    if n_before - len(out):
        _LOGGER.info(
            "fetch_optical_obs: dropped %d/%d no-coverage rows", n_before - len(out), n_before
        )
    # overlapping-tile duplicates for one (parcel, date) — keep the most complete.
    out["_d"] = out["acquisition_time"].dt.date
    out = (
        out.sort_values("valid_pixel_frac")
        .drop_duplicates(["parcel_id", "_d"], keep="last")
        .drop(columns="_d")
        .sort_values(["parcel_id", "acquisition_time"])
        .reset_index(drop=True)
    )
    return out


# --------------------------------------------------------------------------- SAR


def fetch_sar_obs(
    parcels: gpd.GeoDataFrame, start: date, end: date, cfg: DictConfig, desc: str = "pact_sar"
) -> pd.DataFrame:
    """Per-parcel, per-acquisition Sentinel-1 backscatter from GEE (provisional).

    One row per `(parcel_id, acquisition_time)` for every S1_GRD IW scene
    (VV+VH) intersecting the parcels between `start` and `end`. GEE's S1_GRD
    is σ⁰ dB (≈ γ⁰ on flat terrain — a recorded provisional deviation from
    ADR-0004). No compositing. `desc` names the export task / Drive CSV.

    Returns:
        Columns: `parcel_id`, `acquisition_time` (UTC); `gamma0_vv_db`,
        `gamma0_vh_db` (parcel mean, dB) and `_std_db`; `gamma0_vv_p90_p10_db`,
        `gamma0_vh_p90_p10_db`; `local_incidence_angle_deg`; `pass_direction`
        (`asc`/`desc`); `relative_orbit`.
    """
    init_ee(cfg)
    simplify = float(cfg.gee.get("geom_simplify_deg", 0.0))
    fc = _fc_from_parcels(parcels, simplify)
    ic = (
        ee.ImageCollection(_S1_COLLECTION)
        .filter(ee.Filter.date(start.isoformat(), end.isoformat()))
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
        .filterBounds(_aoi_rect(parcels))
    )
    selectors = [
        "parcel_id",
        "acq_ms",
        "relativeOrbitNumber_start",
        "orbitProperties_pass",
        *[f"{b}_{s}" for b in ("VV", "VH") for s in ("mean", "stdDev", "p10", "p90")],
        "angle_mean",
    ]
    df = _export_reduce(
        ic,
        fc,
        lambda img: ee.Image(img).select(["VV", "VH", "angle"]),
        selectors,
        ("relativeOrbitNumber_start", "orbitProperties_pass"),
        desc,
        cfg,
    )
    if df.empty:
        _LOGGER.warning("fetch_sar_obs: no S1 scenes for %s..%s", start, end)
        return df

    df = df.rename(
        columns={
            "relativeOrbitNumber_start": "relative_orbit",
            "orbitProperties_pass": "orbit_pass",
        }
    )
    out = pd.DataFrame({"parcel_id": df["parcel_id"], "acquisition_time": df["acquisition_time"]})
    out["gamma0_vv_db"] = df["VV_mean"]
    out["gamma0_vh_db"] = df["VH_mean"]
    out["gamma0_vv_std_db"] = df["VV_stdDev"]
    out["gamma0_vh_std_db"] = df["VH_stdDev"]
    out["gamma0_vv_p90_p10_db"] = df["VV_p90"] - df["VV_p10"]
    out["gamma0_vh_p90_p10_db"] = df["VH_p90"] - df["VH_p10"]
    out["local_incidence_angle_deg"] = df["angle_mean"]
    out["pass_direction"] = (
        df["orbit_pass"].str.lower().map({"ascending": "asc", "descending": "desc"})
    )
    out["relative_orbit"] = df["relative_orbit"]
    out = out.dropna(subset=["gamma0_vv_db"]).reset_index(drop=True)
    # GEE's uncleaned σ⁰ occasionally has corner-reflector / layover-edge pixels
    # that push a parcel mean outside C-05's physical [-35, 5] dB — quarantine
    # those rows rather than clip (ADR-0028), a provisional-pilot artifact of
    # GEE's noise handling (recorded in the ADR-0003 amendment).
    n0 = len(out)
    ok = out["gamma0_vv_db"].between(-35.0, 5.0) & out["gamma0_vh_db"].between(-35.0, 5.0)
    out = out[ok].reset_index(drop=True)
    if n0 - len(out):
        _LOGGER.info(
            "fetch_sar_obs: dropped %d/%d rows with γ⁰ outside [-35, 5] dB", n0 - len(out), n0
        )
    # adjacent same-date GRD frames → one row per (parcel, date, orbit)
    out["_d"] = out["acquisition_time"].dt.date
    out = (
        out.drop_duplicates(["parcel_id", "_d", "relative_orbit"], keep="first")
        .drop(columns="_d")
        .sort_values(["parcel_id", "acquisition_time"])
        .reset_index(drop=True)
    )
    return out


# ------------------------------------------------ seasonal composite (masking only)


def _download_drive_tif(
    cfg: DictConfig, name: str, dest: Path, band_names: tuple[str, ...]
) -> None:
    """Download every `<name>*.tif` GEE wrote to Drive, merge tiles, write `dest`.

    `Export.image.toDrive` shards a large export into
    `<name>-0000000000-0000000000.tif` tiles; small ones land as `<name>.tif`.
    We pull them all, `rasterio.merge` if >1, stamp `band_names` as band
    descriptions (M07 `_composite_bands` requires every band named), delete the
    Drive copies.
    """
    import rasterio
    from googleapiclient.http import MediaIoBaseDownload
    from rasterio.merge import merge as rio_merge

    drive = _drive_service(cfg)
    hits = [
        f
        for f in drive.files()
        .list(
            q=f"name contains '{name}' and trashed = false",
            fields="files(id,name)",
        )
        .execute()
        .get("files", [])
        if f["name"].endswith(".tif")
    ]
    if not hits:
        raise FileNotFoundError(f"Drive has no '{name}*.tif' after the export task completed.")
    hits.sort(key=lambda f: f["name"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    parts: list[Path] = []
    for i, f in enumerate(hits):
        part = dest.with_suffix(f".part{i}.tif")
        with part.open("wb") as fh:
            dl = MediaIoBaseDownload(fh, drive.files().get_media(fileId=f["id"]))
            done = False
            while not done:
                _, done = dl.next_chunk()
        parts.append(part)
        drive.files().delete(fileId=f["id"]).execute()

    srcs = [rasterio.open(p) for p in parts]
    try:
        if len(srcs) == 1:
            data, transform = srcs[0].read(), srcs[0].transform
        else:
            data, transform = rio_merge(srcs)
        profile = srcs[0].profile
    finally:
        for s in srcs:
            s.close()
    profile.update(
        driver="GTiff",
        height=data.shape[1],
        width=data.shape[2],
        count=data.shape[0],
        transform=transform,
        bigtiff="YES",  # OBS-026: classic TIFF's 32-bit offsets cap ~4GB; a
        # large district's merged composite can exceed that (real hit,
        # Pune/2021, T-122) and GDAL's auto-BigTIFF heuristic isn't reliable
        # once compression/merging is involved -- force it unconditionally,
        # same fix already applied to chain.py/composites.py's writers.
    )
    if data.shape[0] != len(band_names):
        raise PactError(
            f"gee_seasonal_composite: exported {data.shape[0]} bands, expected {len(band_names)}",
            stage="acquisition",
            reason_code="gee_export_failed",
        )
    # OBS-027: write to a sibling .tmp path and atomically replace, so a
    # crash mid-write (e.g. the BigTIFF overflow this same fix addresses)
    # never leaves a corrupt file at `dest` for a resume check to trust.
    tmp_dest = dest.with_suffix(".tmp.tif")
    with rasterio.open(tmp_dest, "w", **profile) as dst:
        dst.write(data)
        for idx, bn in enumerate(band_names, 1):
            dst.set_band_description(idx, bn)
    tmp_dest.replace(dest)
    for p in parts:
        p.unlink(missing_ok=True)


def gee_seasonal_composite(
    bbox: tuple[float, float, float, float],
    start: date,
    end: date,
    cfg: DictConfig,
    dest: Path,
    scale: int = 20,
) -> Path:
    """SCL-masked median Sentinel-2 seasonal composite over `bbox` — M07 masking only.

    ADR-0003 second amendment (T-119). This is the wheat-mask / parcel-
    segmentation surface, the same role `preprocess_optical.composites` fills
    from CDSE — **not** a modelling input (ADR-0008). One GeoTIFF at `dest`,
    EPSG:4326, `scale` m, 13 named bands (`_S2_COMPOSITE_BANDS`): 10 reflectance
    (`b02`…`b12`, 0-1) + `ndvi` + `ndre1` + `ndre2`, per-pixel median over every
    S2_SR_HARMONIZED scene in `[start, end)` after SCL masking.

    Args:
        bbox: `(minx, miny, maxx, maxy)` in EPSG:4326 — the district AOI.
        start, end: season window (half-open, `end` exclusive).
        cfg: reads `cfg.gee` (`project`, `s2_valid_scl_classes`).
        dest: output path; parent is created. Skips the export if it exists.
        scale: export resolution in metres (20 keeps a district composite to a
            few hundred MB and a couple of Drive tiles; the mask classifier
            samples at label points, sub-10 m detail is not needed).

    Returns:
        `dest`.
    """
    if dest.exists():
        _LOGGER.info("gee_seasonal_composite: %s exists, skipping", dest.name)
        return dest
    init_ee(cfg)
    valid_scl = list(cfg.gee.s2_valid_scl_classes)
    region = ee.Geometry.Rectangle([float(x) for x in bbox])
    gee_src = [*_S2_BANDS.keys(), "ndvi", "ndre1", "ndre2"]
    ic = (
        ee.ImageCollection(_S2_COLLECTION)
        .filter(ee.Filter.date(start.isoformat(), end.isoformat()))
        .filterBounds(region)
    )
    composite = (
        ic.map(lambda img: _prep_s2(img, valid_scl))
        .select(gee_src)
        .median()
        .rename(list(_S2_COMPOSITE_BANDS))
        .clip(region)
    )
    desc = f"pact_comp_{dest.stem}".replace("-", "_")
    task = ee.batch.Export.image.toDrive(
        image=composite,
        description=desc,
        fileNamePrefix=desc,
        region=region,
        scale=int(scale),
        crs="EPSG:4326",
        maxPixels=int(1e13),
        fileFormat="GeoTIFF",
    )
    _await_task(task, desc)
    _download_drive_tif(cfg, desc, dest, _S2_COMPOSITE_BANDS)
    _LOGGER.info("gee_seasonal_composite: %s", dest)
    return dest
