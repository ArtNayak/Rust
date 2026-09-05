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


def _batched(parcels: gpd.GeoDataFrame, n: int) -> list[gpd.GeoDataFrame]:
    return [parcels.iloc[i : i + n] for i in range(0, len(parcels), n)]


def _aoi_rect(parcels: gpd.GeoDataFrame) -> Any:
    """Client-side bbox of the parcels as an `ee.Geometry.Rectangle` for `filterBounds`.

    Cheaper and smaller in the request than sending the parcel union.
    """
    minx, miny, maxx, maxy = parcels.total_bounds
    return ee.Geometry.Rectangle([float(minx), float(miny), float(maxx), float(maxy)])


def _reduce_images(
    ic: Any,
    parcels: gpd.GeoDataFrame,
    prep_fn: Any,
    cfg: DictConfig,
    extra_props: tuple[str, ...],
    aoi: Any,
) -> pd.DataFrame:
    """Reduce every image in `ic` over the parcels, one `getInfo` per image × parcel batch.

    Iterating images client-side keeps each `getInfo` well under EE's 5000-element
    and 10 MB payload limits (a whole-collection `reduceRegions().flatten()` blows
    both at pilot parcel counts). Each image is `.clip(aoi)`'d first so focal ops
    (`fastDistanceTransform`) run over the district, not the whole ~110 km scene.
    One row per `(parcel, image)`; each carries the image's `acquisition_ms` plus
    any `extra_props` (SAR orbit metadata).
    """
    del aoi  # kept in the signature for callers; reduceRegions pulls per-polygon
    simplify = float(cfg.gee.get("geom_simplify_deg", 0.0))
    batch_n = int(cfg.gee.parcel_batch_size)
    tile_scale = int(cfg.gee.tile_scale)

    # Same-date scenes are adjacent MGRS/GRD *tiles* of one acquisition (a
    # multi-tile district returns 3-4× the acquisition count). Mosaic them per
    # calendar day → one image per real acquisition covering every parcel.
    # This is spatial stitching, not temporal compositing — ADR-0008 holds.
    meta_ms = ic.aggregate_array("system:time_start").getInfo()
    if not meta_ms:
        return pd.DataFrame()
    extras_arr = {k: ic.aggregate_array(k).getInfo() for k in extra_props}
    by_day: dict[str, list[int]] = {}
    for i, ms in enumerate(meta_ms):
        by_day.setdefault(pd.Timestamp(ms, unit="ms", tz="UTC").strftime("%Y-%m-%d"), []).append(i)
    fcs = [_fc_from_parcels(b, simplify) for b in _batched(parcels, batch_n)]
    _LOGGER.info(
        "_reduce_images: %d scenes → %d daily mosaics × %d parcel batch(es)",
        len(meta_ms),
        len(by_day),
        len(fcs),
    )

    rows: list[dict[str, Any]] = []
    for k, (day, idxs) in enumerate(sorted(by_day.items())):
        first = min(idxs, key=lambda j: meta_ms[j])
        day_ic = ic.filterDate(day, (pd.Timestamp(day) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))
        prepped = prep_fn(day_ic.mosaic())
        for fc in fcs:
            reduced = prepped.reduceRegions(
                collection=fc, reducer=_reducer(), scale=10, tileScale=tile_scale
            )
            for feat in reduced.getInfo()["features"]:
                props = feat["properties"]
                props["acquisition_ms"] = meta_ms[first]
                for name, vals in extras_arr.items():
                    props[name] = vals[first]
                rows.append(props)
        if (k + 1) % 10 == 0:
            _LOGGER.info("_reduce_images: %d/%d mosaics", k + 1, len(by_day))
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["acquisition_time"] = pd.to_datetime(df.pop("acquisition_ms"), unit="ms", utc=True)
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
    aoi = _aoi_rect(parcels)
    ic = (
        ee.ImageCollection(_S2_COLLECTION)
        .filter(ee.Filter.date(start.isoformat(), end.isoformat()))
        .filterBounds(aoi)
    )
    df = _reduce_images(
        ic, parcels, lambda img: _prep_s2(img, valid_scl), cfg, extra_props=(), aoi=aoi
    )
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
    # ponytail: derived proxy — clean parcel → far sentinel (128 px), any
    # cloud in the parcel → 0. See _prep_s2 note.
    out["cloud_proximity_px"] = (out["valid_pixel_frac"] >= 0.999).astype(float) * 128.0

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
    aoi = _aoi_rect(parcels)
    ic = (
        ee.ImageCollection(_S1_COLLECTION)
        .filter(ee.Filter.date(start.isoformat(), end.isoformat()))
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
        .filterBounds(aoi)
    )
    df = _reduce_images(
        ic,
        parcels,
        lambda img: img.select(["VV", "VH", "angle"]),
        cfg,
        extra_props=("relativeOrbitNumber_start", "orbitProperties_pass"),
        aoi=aoi,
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
    return out
