"""GEE Sentinel-1/2 per-parcel per-acquisition fetch — M03, ADR-0003 amendment (T-112).

**PROVISIONAL — Gate G3 pilot only** (Ambala/Sirsa × Rabi 2023-24 / 2024-25).
This module exists solely for the one-time GEE exception recorded in the
ADR-0003 amendment (2026-09-05). It **sunsets at Gate G3 re-evaluation**;
production acquisition and preprocessing stay on the CDSE/SNAP chain
(`acquisition/stac.py`, M04, M05). No code path here is reachable from
`scripts/03_preprocess.py`.

**No compositing.** Each `ee.Image` in a filtered collection is one real
acquisition — `reduceRegions` aggregates it per parcel polygon and every row
carries that image's own `acquisition_time`. Nothing is mosaicked, gap-filled
or temporally reduced (ADR-0008 holds).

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
from typing import Any

import ee
import geopandas as gpd
import pandas as pd
from omegaconf import DictConfig
from shapely.geometry import mapping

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
    from pact.core.exceptions import PactError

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


def _fc_from_parcels(parcels: gpd.GeoDataFrame) -> Any:
    """`ee.FeatureCollection` of parcel polygons, each carrying `parcel_id`.

    `parcels.geometry` must be EPSG:4326 (C-06). Client-side construction —
    keep batches to `cfg.gee.parcel_batch_size`.
    """
    if parcels.crs is not None and parcels.crs.to_epsg() != 4326:
        parcels = parcels.to_crs(4326)
    feats = [
        ee.Feature(ee.Geometry(mapping(geom)), {"parcel_id": str(pid)})
        for pid, geom in zip(parcels["parcel_id"], parcels.geometry, strict=True)
    ]
    return ee.FeatureCollection(feats)


def _reducer() -> Any:
    """mean + stdDev + p10 + p90 over each band, shared inputs (one pass)."""
    return (
        ee.Reducer.mean()
        .combine(ee.Reducer.stdDev(), sharedInputs=True)
        .combine(ee.Reducer.percentile([10, 90]), sharedInputs=True)
    )


def _batched(parcels: gpd.GeoDataFrame, n: int) -> list[gpd.GeoDataFrame]:
    return [parcels.iloc[i : i + n] for i in range(0, len(parcels), n)]


def _collection_to_frame(result_fc: Any) -> pd.DataFrame:
    """`getInfo()` a reduced FeatureCollection → DataFrame of its properties.

    Each feature's `acquisition_ms` (epoch ms, set per source image) becomes
    a UTC `acquisition_time`.
    """
    feats = result_fc.getInfo()["features"]
    rows = [f["properties"] for f in feats]
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["acquisition_time"] = pd.to_datetime(df.pop("acquisition_ms"), unit="ms", utc=True)
    return df


# --------------------------------------------------------------------------- optical


def _prep_s2(img: Any, valid_scl: list[int]) -> Any:
    """Scale reflectance to 0-1, mask to valid SCL, add ndvi/ndre/valid/cloud-distance."""
    scl = img.select("SCL")
    valid = scl.eq(valid_scl[0])
    for c in valid_scl[1:]:
        valid = valid.Or(scl.eq(c))
    sr = img.select(list(_S2_BANDS)).divide(_S2_SCALE).updateMask(valid)
    ndvi = sr.normalizedDifference(["B8", "B4"]).rename("ndvi")
    ndre1 = sr.normalizedDifference(["B8A", "B5"]).rename("ndre1")
    ndre2 = sr.normalizedDifference(["B8A", "B6"]).rename("ndre2")
    # distance (pixels) from each pixel to the nearest cloud/shadow pixel.
    # fastDistanceTransform returns squared distance in pixels; sqrt → pixels,
    # clamped to the 256-px search window (a scene with no invalid pixels
    # otherwise returns EE's large "unreachable" sentinel, not a real distance).
    # ponytail: 256-px ceiling — fine as a "cloud is far" signal; widen the
    # window if the exact number past 256 px ever matters.
    cloud_dist = valid.Not().fastDistanceTransform(256).sqrt().min(256).rename("cloud_proximity_px")
    stacked = sr.addBands([ndvi, ndre1, ndre2, valid.rename("valid").unmask(0), cloud_dist])
    # copyProperties returns an Element; cast back so .reduceRegions is available.
    return ee.Image(stacked.copyProperties(img, ["system:time_start"]))


def fetch_optical_obs(
    parcels: gpd.GeoDataFrame, start: date, end: date, cfg: DictConfig
) -> pd.DataFrame:
    """Per-parcel, per-acquisition Sentinel-2 optical values from GEE.

    One row per `(parcel_id, acquisition_time)` for every S2_SR_HARMONIZED
    scene intersecting the parcels between `start` and `end`. No compositing.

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
    batch_n = int(cfg.gee.parcel_batch_size)
    tile_scale = int(cfg.gee.tile_scale)
    date_filter = ee.Filter.date(start.isoformat(), end.isoformat())

    frames: list[pd.DataFrame] = []
    for batch in _batched(parcels, batch_n):
        fc = _fc_from_parcels(batch)
        ic = ee.ImageCollection(_S2_COLLECTION).filter(date_filter).filterBounds(fc.geometry())

        def _reduce_one(img: Any, _fc: Any = fc, _tile: int = tile_scale) -> Any:
            img = ee.Image(img)
            prepped = _prep_s2(img, valid_scl)
            reduced = prepped.reduceRegions(
                collection=_fc, reducer=_reducer(), scale=10, tileScale=_tile
            )
            t = img.get("system:time_start")
            return reduced.map(lambda f: f.set("acquisition_ms", t))

        frames.append(_collection_to_frame(ic.map(_reduce_one).flatten()))

    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if df.empty:
        _LOGGER.warning("fetch_optical_obs: no S2 scenes for %s..%s", start, end)
        return df

    out = pd.DataFrame({"parcel_id": df["parcel_id"], "acquisition_time": df["acquisition_time"]})
    for gee_name, col in _S2_BANDS.items():
        out[col] = df[f"{gee_name}_mean"]
        out[f"{col}_std"] = df[f"{gee_name}_stdDev"]
    out["ndvi"] = df["ndvi_mean"]
    out["ndvi_std"] = df["ndvi_stdDev"]
    out["ndvi_p90_p10"] = df["ndvi_p90"] - df["ndvi_p10"]
    out["ndre_std"] = df["ndre1_stdDev"]
    out["valid_pixel_frac"] = df["valid_mean"]
    out["cloud_proximity_px"] = df["cloud_proximity_px_mean"]

    n_before = len(out)
    out = out.dropna(subset=["b08"]).reset_index(drop=True)
    dropped = n_before - len(out)
    if dropped:
        _LOGGER.info(
            "fetch_optical_obs: dropped %d/%d parcel-scene rows with no valid coverage "
            "(no valid pixels in the parcel for that acquisition)",
            dropped,
            n_before,
        )
    return out


# --------------------------------------------------------------------------- SAR


def fetch_sar_obs(
    parcels: gpd.GeoDataFrame, start: date, end: date, cfg: DictConfig
) -> pd.DataFrame:
    """Per-parcel, per-acquisition Sentinel-1 backscatter from GEE (provisional).

    One row per `(parcel_id, acquisition_time)` for every S1_GRD IW scene
    (VV+VH) intersecting the parcels between `start` and `end`. GEE's S1_GRD
    is σ⁰ dB (≈ γ⁰ on flat terrain — a recorded provisional deviation from
    ADR-0004). No compositing.

    Returns:
        Columns: `parcel_id`, `acquisition_time` (UTC); `gamma0_vv_db`,
        `gamma0_vh_db` (parcel mean, dB) and `_std_db`; `gamma0_vv_p90_p10_db`,
        `gamma0_vh_p90_p10_db`; `local_incidence_angle_deg`; `pass_direction`
        (`asc`/`desc`); `relative_orbit`.
    """
    init_ee(cfg)
    batch_n = int(cfg.gee.parcel_batch_size)
    tile_scale = int(cfg.gee.tile_scale)
    base = (
        ee.ImageCollection(_S1_COLLECTION)
        .filter(ee.Filter.date(start.isoformat(), end.isoformat()))
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
    )

    frames: list[pd.DataFrame] = []
    for batch in _batched(parcels, batch_n):
        fc = _fc_from_parcels(batch)
        ic = base.filterBounds(fc.geometry())

        def _reduce_one(img: Any, _fc: Any = fc, _tile: int = tile_scale) -> Any:
            img = ee.Image(img)
            reduced = img.select(["VV", "VH", "angle"]).reduceRegions(
                collection=_fc, reducer=_reducer(), scale=10, tileScale=_tile
            )
            props = {
                "acquisition_ms": img.get("system:time_start"),
                "relative_orbit": img.get("relativeOrbitNumber_start"),
                "orbit_pass": img.get("orbitProperties_pass"),
            }
            return reduced.map(lambda f: f.set(props))

        frames.append(_collection_to_frame(ic.map(_reduce_one).flatten()))

    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if df.empty:
        _LOGGER.warning("fetch_sar_obs: no S1 scenes for %s..%s", start, end)
        return df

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
    return out
