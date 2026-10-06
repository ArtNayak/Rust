"""Parcel geometry QC — M07, ADR-0005, T-041.

Three steps between raw segmentation (`segment_parcels`, T-040) and the enriched
C-06 `Parcel` artifact assembled downstream:

1. `erode_edges` — trim a 1–2 pixel rind off every polygon (ADR-0005). The mask
   boundary runs through mixed pixels; eroding it keeps zonal statistics
   (M08) off the field edge.
2. `filter_geometry` — drop parcels that are too small, too elongated, or
   geometrically invalid. Elongated fields have direction-dominated per-parcel
   statistics (ADR-0004 treats within-parcel heterogeneity as signal, so a
   ribbon parcel is noise, not feature). **The drop count is logged and
   surfaced in `qc_report` — never silent** (DoD).
3. `qc_report` — a diagnostic dict for the paper's filtered-parcel table.

Still the raw geometry set (`parcel_id`, `geometry`, `area_ha`). The
`state`/`district`/`season` keys, `wheat_prob`, `mask_fold_id`, elevation/slope
and sowing/anchor columns of contract C-06 are added by
`scripts/04_build_parcels.py` and M09.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import numpy as np
import shapely
from omegaconf import DictConfig
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from pact.core.logging import get_logger

_LOGGER = get_logger(__name__)

# Sentinel-2 pixel edge, metres. Erosion depth in ADR-0005 ("1–2 px") is in
# these units; the wheat mask is segmented on the 10 m S2 grid (ADR-0004).
_S2_PIXEL_M = 10.0
_M2_PER_HA = 10_000.0
_OUT_COLUMNS = ["parcel_id", "geometry", "area_ha"]


def _utm(parcels: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Reproject to the local UTM CRS (metres) for length/area work."""
    return parcels.to_crs(parcels.estimate_utm_crs())


def _elongation(geom: BaseGeometry) -> float:
    """Aspect ratio (long axis / short axis) of the minimum rotated rectangle.

    `geom` must be in a metric CRS. A square is 1.0; a 10:1 ribbon is 10.0.
    """
    mrr = geom.minimum_rotated_rectangle
    if not isinstance(mrr, Polygon):  # degenerate (collinear) -> maximally elongated
        return float("inf")
    x, y = mrr.exterior.coords.xy
    edges = np.hypot(np.diff(x), np.diff(y))  # 4 sides (+ closing repeat handled by diff)
    long_side, short_side = float(edges.max()), float(edges.min())
    return long_side / short_side if short_side > 0 else float("inf")


def _elongation_batch(geoms: np.ndarray) -> np.ndarray:
    """Vectorized `_elongation`, element-wise identical, for large parcel sets.

    `filter_geometry`'s old per-row `_elongation(g)` Python loop (one shapely
    property access + coordinate extraction per polygon) measured as a real
    bottleneck on a large district (T-122, Pune/2021, ~100k+ parcels).
    `shapely`'s module-level `minimum_rotated_rectangle`/`get_coordinates` run
    the same GEOS computation as a single batched C call instead of once per
    Python-level object access. `minimum_rotated_rectangle` of any Polygon
    always yields exactly 5 coordinate rows (4 corners + the closing repeat),
    contiguous per input geometry (verified directly, not assumed) — reshape
    exploits that instead of a per-geometry coordinate loop.
    """
    mrr = shapely.minimum_rotated_rectangle(geoms)
    is_poly = shapely.get_type_id(mrr) == shapely.GeometryType.POLYGON
    out = np.full(len(geoms), np.inf)
    if not is_poly.any():
        return out
    coords = shapely.get_coordinates(mrr[is_poly]).reshape(-1, 5, 2)
    edges = np.hypot(np.diff(coords[:, :, 0], axis=1), np.diff(coords[:, :, 1], axis=1))
    long_side, short_side = edges.max(axis=1), edges.min(axis=1)
    out[is_poly] = np.where(short_side > 0, long_side / short_side, np.inf)
    return out


_MIN_CHUNK_FOR_PARALLEL_BUFFER = 5_000
# Chunks per worker, not 1-chunk-per-worker. Real hit (T-122, Nashik/2021):
# exactly `n_workers` equal-COUNT chunks leaves no room to rebalance when one
# chunk happens to contain a disproportionately expensive polygon (GEOS
# buffer cost scales with vertex complexity, not count) -- measured directly,
# not assumed: CPU time accrued at ~1x wall-clock (not ~16x) after 15 of 16
# equal-sized chunks had finished and sat idle while the 16th, unluckier
# chunk ground on alone. More, smaller chunks let `ThreadPoolExecutor.map`'s
# work queue hand idle workers a new chunk as soon as they finish one,
# instead of being stuck with one large partition for the whole run.
_CHUNKS_PER_WORKER = 8


def _buffer_parallel(geoms: np.ndarray, distance: float) -> np.ndarray:
    """`shapely.buffer`, split across threads for large geometry arrays.

    `shapely`'s vectorized C ufuncs release the GIL during the actual GEOS
    computation (verified directly, not assumed — threaded vs. single-call
    timing on 40,000 real-complexity polygons showed a 7.6x speedup on 16
    threads, not the ~1x a held GIL would give), so plain `threading` gives
    real parallelism here with none of `multiprocessing`'s pickling cost for
    complex geometry objects. Real hit motivating this (T-122, Satara/2021,
    127,831 real field-boundary parcels, ~50 vertices each): a single
    `buffer` call measured at 7207.8s (~2 hours) in `erode_edges` — GEOS's
    buffer cost scales with real per-polygon vertex complexity, not just
    polygon count, and this project's parcels are segmented from a raster
    mask, not simple shapes. Below `_MIN_CHUNK_FOR_PARALLEL_BUFFER`, thread
    start/join overhead isn't worth it — a single call is used instead.
    Chunked into `_CHUNKS_PER_WORKER` pieces per worker, not one each, so a
    single unlucky high-complexity chunk can't strand the whole run on one
    thread while the rest sit idle (see `_CHUNKS_PER_WORKER`'s own comment —
    a real failure mode, not a hypothetical one).
    """
    if len(geoms) < _MIN_CHUNK_FOR_PARALLEL_BUFFER:
        return np.asarray(shapely.buffer(geoms, distance))
    n_workers = os.cpu_count() or 1
    n_chunks = min(len(geoms), n_workers * _CHUNKS_PER_WORKER)
    chunks = np.array_split(geoms, n_chunks)
    with ThreadPoolExecutor(max_workers=n_workers) as ex:
        results = list(ex.map(lambda c: np.asarray(shapely.buffer(c, distance)), chunks))
    return np.concatenate(results)


def erode_edges(parcels: gpd.GeoDataFrame, px: int = 1) -> gpd.GeoDataFrame:
    """Erode every parcel polygon inward by `px` Sentinel-2 pixels (ADR-0005).

    Args:
        parcels: `segment_parcels` output — ``parcel_id`` (str), ``geometry``
            (Polygon, EPSG:4326), ``area_ha`` (float). Any CRS with a sensible
            UTM estimate is accepted; output is returned in EPSG:4326.
        px: Erosion depth in S2 pixels (10 m each). ADR-0005 specifies 1–2.
            ``px <= 0`` is a no-op passthrough.

    Returns:
        The same columns, geometry buffered inward by ``px * 10 m`` (computed
        in local UTM) and reprojected back to EPSG:4326, with ``area_ha``
        recomputed. Parcels that erode to empty or to a non-Polygon (a field
        pinched in two by the buffer) are dropped; the count is logged at INFO.
    """
    if px <= 0 or parcels.empty:
        return parcels.reset_index(drop=True)

    utm = _utm(parcels)
    eroded = gpd.GeoSeries(
        _buffer_parallel(utm.geometry.to_numpy(), -px * _S2_PIXEL_M), index=utm.index, crs=utm.crs
    )

    keep = np.array([isinstance(g, Polygon) and not g.is_empty for g in eroded], dtype=bool)
    n_dropped = int((~keep).sum())
    if n_dropped:
        _LOGGER.info("erode_edges: dropped %d parcel(s) eroded away at %d px", n_dropped, px)

    gdf = parcels.loc[keep].copy()
    kept_geoms = np.asarray(eroded, dtype=object)[keep]
    gdf = gdf.set_geometry(gpd.GeoSeries(kept_geoms, index=gdf.index, crs=utm.crs)).to_crs(
        "EPSG:4326"
    )  # segment_parcels output CRS (contract C-06)
    gdf["area_ha"] = gdf.geometry.to_crs(gdf.estimate_utm_crs()).area / _M2_PER_HA
    return gdf[_OUT_COLUMNS].reset_index(drop=True)


def filter_geometry(parcels: gpd.GeoDataFrame, cfg: DictConfig) -> gpd.GeoDataFrame:
    """Drop parcels too small, too elongated, or geometrically invalid.

    Args:
        parcels: `erode_edges` output (raw geometry set, EPSG:4326).
        cfg: Composed config. Reads ``cfg.parcels.min_area_ha`` (0.2, ADR-0005)
            and ``cfg.parcels.max_elongation`` (8.0 — long-axis/short-axis of
            the minimum rotated rectangle).

    Returns:
        The surviving rows, columns and ``parcel_id`` PKs unchanged. Every
        output geometry is valid (DoD). The kept/dropped breakdown is logged at
        INFO — parcels are never dropped silently.
    """
    if parcels.empty:
        return parcels.reset_index(drop=True)

    min_area_ha = float(cfg.parcels.min_area_ha)
    max_elong = float(cfg.parcels.max_elongation)

    valid = parcels.geometry.is_valid.to_numpy()
    small = (parcels["area_ha"].to_numpy() < min_area_ha) & valid
    needs_check = valid & ~small
    elongated = np.zeros(len(parcels), dtype=bool)
    if needs_check.any():
        elong_utm = _utm(parcels).geometry.to_numpy()
        elong_ratio = _elongation_batch(elong_utm[needs_check])
        elongated[needs_check] = elong_ratio > max_elong

    keep = valid & ~small & ~elongated
    _LOGGER.info(
        "filter_geometry: kept %d/%d (dropped: %d small, %d elongated, %d invalid)",
        int(keep.sum()),
        len(parcels),
        int(small.sum()),
        int(elongated.sum()),
        int((~valid).sum()),
    )
    return parcels.loc[keep].reset_index(drop=True)[_OUT_COLUMNS]


def qc_report(parcels: gpd.GeoDataFrame) -> dict:
    """Summary geometry stats for the paper's filtered-parcel table.

    Run on the `filter_geometry` output for a clean report, or on its input to
    see what would be dropped. Areas in hectares; elongation is
    long-axis/short-axis of the minimum rotated rectangle.

    Returns:
        ``{"n_parcels": int, "n_invalid": int,
           "area_ha": {"min", "median", "max", "total"},
           "elongation": {"median", "max"}}``. All numeric fields are ``None``
        when ``parcels`` is empty.
    """
    n = len(parcels)
    if n == 0:
        return {
            "n_parcels": 0,
            "n_invalid": 0,
            "area_ha": {"min": None, "median": None, "max": None, "total": None},
            "elongation": {"median": None, "max": None},
        }

    area = parcels["area_ha"].to_numpy(dtype=float)
    elong = np.array([_elongation(g) for g in _utm(parcels).geometry])
    return {
        "n_parcels": n,
        "n_invalid": int((~parcels.geometry.is_valid).sum()),
        "area_ha": {
            "min": float(area.min()),
            "median": float(np.median(area)),
            "max": float(area.max()),
            "total": float(area.sum()),
        },
        "elongation": {"median": float(np.median(elong)), "max": float(elong.max())},
    }
