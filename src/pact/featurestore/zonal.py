"""Per-parcel zonal statistics from a single-band raster — M08, T-043.

`zonal_stats` feeds C-05's std / p90−p10 heterogeneity columns, which are
retained as features (patchiness), never diagnostics. Each stat is computed
with **exact area-weighted partial-pixel intersection**: a parcel's own
geometry is intersected pixel-by-pixel (shapely, within its bounding-box
window only) rather than an approximate rasterized/supersampled mask — the
more conservative of the two per `CLAUDE.md` section 6, and the only way a
hand-computed-on-a-5x5-raster test (the DoD's own words) is actually exact.
`nodata` pixels get weight 0 (excluded from the statistic, never zero-filled
— R7); a parcel whose polygon covers no valid pixel raises rather than
returning a fabricated stat for it.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely.geometry.base
from omegaconf import DictConfig
from rasterio.windows import from_bounds

from pact.core.exceptions import MissingDataError, PactError

_STAGE = "featurestore"
_STAT_FUNCS = {"mean", "median", "std", "p10", "p90"}


def _weighted_percentile(values: np.ndarray, weights: np.ndarray, pct: float) -> float:
    """Standard weighted-percentile: sort by value, interpolate on cumulative weight."""
    order = np.argsort(values)
    v, w = values[order], weights[order]
    cw = (np.cumsum(w) - 0.5 * w) / w.sum()
    return float(np.interp(pct / 100.0, cw, v))


def _weighted_stats(values: np.ndarray, weights: np.ndarray, stats: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    total_w = weights.sum()
    mean = float(np.sum(values * weights) / total_w)
    for stat in stats:
        if stat == "mean":
            out[stat] = mean
        elif stat == "median":
            out[stat] = _weighted_percentile(values, weights, 50)
        elif stat == "std":
            out[stat] = float(np.sqrt(np.sum(weights * (values - mean) ** 2) / total_w))
        elif stat == "p10":
            out[stat] = _weighted_percentile(values, weights, 10)
        elif stat == "p90":
            out[stat] = _weighted_percentile(values, weights, 90)
        else:
            raise PactError(
                f"zonal_stats: unknown stat {stat!r}, must be one of {sorted(_STAT_FUNCS)}.",
                stage=_STAGE,
                reason_code="unknown_stat",
            )
    return out


def _pixel_weights(
    arr: np.ndarray,
    window_transform: rasterio.Affine,
    geom: shapely.geometry.base.BaseGeometry,
    nodata: float | None,
) -> tuple[np.ndarray, np.ndarray]:
    """Exact area-weighted overlap between `geom` and each pixel of `arr`.

    `window_transform` (`src.window_transform(window)`) already maps `arr`'s
    local (row, col) origin to world coordinates — no extra window offset.
    """
    px_w, px_h = window_transform.a, -window_transform.e
    px_area = px_w * px_h
    values: list[float] = []
    weights: list[float] = []
    for r in range(arr.shape[0]):
        for c in range(arr.shape[1]):
            val = arr[r, c]
            if nodata is not None and val == nodata:
                continue
            if np.isnan(val):
                continue
            x0, y0 = window_transform * (c, r)
            x1, y1 = window_transform * (c + 1, r + 1)
            pixel_box = gpd.GeoSeries.from_wkt(
                [f"POLYGON(({x0} {y0}, {x1} {y0}, {x1} {y1}, {x0} {y1}, {x0} {y0}))"]
            ).iloc[0]
            overlap = pixel_box.intersection(geom).area / px_area
            if overlap <= 0:
                continue
            values.append(float(val))
            weights.append(overlap)
    return np.asarray(values, dtype=np.float64), np.asarray(weights, dtype=np.float64)


def zonal_stats(
    raster: Path, parcels: gpd.GeoDataFrame, stats: list[str], cfg: DictConfig
) -> pd.DataFrame:
    """Per-parcel weighted statistics over a single-band raster.

    Args:
        raster: Single-band GeoTIFF.
        parcels: `parcel_id` + `geometry` columns (C-06 shape), any CRS —
            reprojected onto `raster`'s CRS before intersecting.
        stats: Subset of `{"mean", "median", "std", "p10", "p90"}`.
        cfg: Composed config; unused (declared-signature convention, matches
            other M07/M08 functions, e.g. `parcels.labels.assemble_worldcereal_labels`).

    Returns:
        One row per parcel: `parcel_id` + one column per requested stat.

    Raises:
        PactError: an unknown stat name is requested (`reason_code="unknown_stat"`).
        MissingDataError: a parcel's geometry overlaps zero valid (non-nodata,
            non-NaN) pixels (`reason_code="no_valid_pixels"`) — never silently
            reports a fabricated stat for it (R7).
    """
    with rasterio.open(raster) as src:
        if parcels.crs is not None and parcels.crs != src.crs:
            parcels = parcels.to_crs(src.crs)
        rows = []
        for _, parcel in parcels.iterrows():
            geom = parcel.geometry
            window = (
                from_bounds(*geom.bounds, transform=src.transform)
                .round_lengths(op="ceil")
                .round_offsets(op="floor")
            )
            arr = src.read(1, window=window)
            win_transform = src.window_transform(window)
            values, weights = _pixel_weights(arr, win_transform, geom, src.nodata)
            if weights.sum() <= 0:
                raise MissingDataError(
                    f"zonal_stats: parcel {parcel['parcel_id']} overlaps zero valid pixels "
                    f"in {raster}.",
                    stage=_STAGE,
                    record_id=str(parcel["parcel_id"]),
                    reason_code="no_valid_pixels",
                )
            row = {"parcel_id": parcel["parcel_id"]}
            row.update(_weighted_stats(values, weights, stats))
            rows.append(row)
    return pd.DataFrame(rows)
