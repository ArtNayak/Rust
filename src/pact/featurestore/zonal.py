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

from datetime import datetime
from pathlib import Path
from typing import Literal

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely.geometry.base
from omegaconf import DictConfig
from rasterio.windows import from_bounds

from pact.core.exceptions import MissingDataError, PactError
from pact.featurestore.schema import OPT_FEATURES

_STAGE = "featurestore"
_STAT_FUNCS = {"mean", "median", "std", "p10", "p90"}

# preprocess_optical.chain.process_scene's named output bands that map
# 1:1 onto an OPT_FEATURES column via a plain zonal mean -- everything
# except the 3 heterogeneity columns (computed from ndvi/ndre1's own
# distribution, not a single band mean) and the 3 fold-aware residual
# columns (never computed at ingestion -- see optical_obs_from_scene).
_OPT_DIRECT_BANDS = [
    "b02",
    "b03",
    "b04",
    "b05",
    "b06",
    "b07",
    "b08",
    "b8a",
    "b11",
    "b12",
    "ndvi",
    "evi2",
    "cire",
    "ndre1",
    "ndre2",
    "redsi",
    "psri",
    "ari",
    "ndwi",
    "ndmi",
    "cloud_proximity_px",
]


def _resolve_band(src: rasterio.DatasetReader, band: int | str) -> int:
    """A 1-based band index, as-is, or resolved from a band description name."""
    if isinstance(band, int):
        return band
    try:
        return src.descriptions.index(band) + 1
    except ValueError:
        raise PactError(
            f"zonal_stats: no band named {band!r} in {src.name} (bands: {src.descriptions}).",
            stage=_STAGE,
            reason_code="unknown_band",
        ) from None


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
    raster: Path,
    parcels: gpd.GeoDataFrame,
    stats: list[str],
    cfg: DictConfig,
    *,
    band: int | str = 1,
    on_missing: Literal["raise", "skip"] = "raise",
) -> pd.DataFrame:
    """Per-parcel weighted statistics over one band of a raster.

    Args:
        raster: GeoTIFF, single- or multi-band.
        parcels: `parcel_id` + `geometry` columns (C-06 shape), any CRS —
            reprojected onto `raster`'s CRS before intersecting.
        stats: Subset of `{"mean", "median", "std", "p10", "p90"}`.
        cfg: Composed config; unused (declared-signature convention, matches
            other M07/M08 functions, e.g. `parcels.labels.assemble_worldcereal_labels`).
        band: 1-based band index (default: 1, the original single-band
            behaviour), or a band description name to resolve against the
            raster's own `descriptions` (e.g. `preprocess_optical.chain`'s
            named output bands: `"ndvi"`, `"b04"`, ...). Added live,
            2026-09-13, for per-scene C-05 ingestion — see `PROGRESS.md`
            "CDSE-native optical C-05 ingestion".
        on_missing: `"raise"` (default, unchanged from the original
            contract) — a parcel with zero valid pixels aborts the whole
            call. `"skip"` — that parcel is silently excluded from the
            *returned* rows instead (not a fabricated stat: the row simply
            doesn't exist for it, same "absence of a row" doctrine
            `fetch_optical_obs`'s docstring already states for the GEE
            path) — for ingestion callers where a real, partially
            cloud-masked scene ordinarily leaves some parcels with no valid
            pixels in some bands, which is expected per-scene, not a
            pipeline failure.

    Returns:
        One row per parcel with valid coverage: `parcel_id` + one column
        per requested stat. Fewer rows than `parcels` iff `on_missing="skip"`
        excluded some.

    Raises:
        PactError: an unknown stat name is requested (`reason_code="unknown_stat"`),
            or `band` names a description not present on `raster`
            (`reason_code="unknown_band"`).
        MissingDataError: `on_missing="raise"` (default) and a parcel's
            geometry overlaps zero valid (non-nodata, non-NaN) pixels
            (`reason_code="no_valid_pixels"`) — never silently reports a
            fabricated stat for it (R7).
    """
    with rasterio.open(raster) as src:
        band_idx = _resolve_band(src, band)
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
            arr = src.read(band_idx, window=window)
            win_transform = src.window_transform(window)
            values, weights = _pixel_weights(arr, win_transform, geom, src.nodata)
            if weights.sum() <= 0:
                if on_missing == "skip":
                    continue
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
    # An all-skipped batch (on_missing="skip", e.g. a fully clouded scene)
    # must still come back with the expected columns, not a columnless
    # empty frame -- a caller doing `.set_index("parcel_id")` on the result
    # (as `optical_obs_from_scene` does) would otherwise raise KeyError
    # instead of getting the empty-but-well-shaped result it asked for.
    return pd.DataFrame(rows, columns=["parcel_id", *stats])


def _valid_pixel_frac(raster: Path, parcels: gpd.GeoDataFrame, band: int | str) -> pd.Series:
    """Fraction of each parcel's own area covered by valid (non-nodata,
    non-NaN) pixels in `band` — C-05's `valid_pixel_frac` quality column.
    A parcel entirely outside the raster's valid data (weight sum 0) gets
    `0.0`, not a missing entry — "zero coverage" is itself the real answer
    here, unlike `zonal_stats`'s stat columns, which have nothing sensible
    to report for zero pixels.
    """
    with rasterio.open(raster) as src:
        band_idx = _resolve_band(src, band)
        if parcels.crs is not None and parcels.crs != src.crs:
            parcels = parcels.to_crs(src.crs)
        out: dict[object, float] = {}
        for _, parcel in parcels.iterrows():
            geom = parcel.geometry
            window = (
                from_bounds(*geom.bounds, transform=src.transform)
                .round_lengths(op="ceil")
                .round_offsets(op="floor")
            )
            arr = src.read(band_idx, window=window)
            win_transform = src.window_transform(window)
            _, weights = _pixel_weights(arr, win_transform, geom, src.nodata)
            px_area = win_transform.a * -win_transform.e
            # Real fully-covered parcels round to a hair over 1.0 here (float
            # noise in the per-pixel polygon-intersection sum, live-verified
            # against real Ambala parcels, 2026-09-15: max observed
            # 1.0000000000025702) -- clip to C-05's [0, 1] bound rather than
            # let a scientifically-meaningless 3e-12 overshoot fail validation.
            frac = weights.sum() * px_area / geom.area
            out[parcel["parcel_id"]] = min(1.0, float(frac))
    return pd.Series(out, name="valid_pixel_frac")


def optical_obs_from_scene(
    scene_path: Path,
    parcels: gpd.GeoDataFrame,
    cfg: DictConfig,
    *,
    state: str,
    district: str,
    season: int,
    acquisition_time: datetime,
) -> pd.DataFrame:
    """Assemble C-05 `modality="opt"` rows for one calibrated, multi-band
    optical scene (`preprocess_optical.chain.process_scene`'s output —
    named bands `b02..b12` + 10 precomputed indices + `cloud_proximity_px`).

    One row per parcel with valid coverage in every required band —
    `on_missing="skip"` at each step (ADR-0008/R7: absence of a row, never
    a fabricated stat, for a parcel a cloud happened to cover in this one
    acquisition — same doctrine `acquisition.gee.fetch_optical_obs`'s own
    docstring states for the GEE path). `tau_gdd` and the 3 fold-aware
    residual columns (`peer_resid_ndvi`, `peer_resid_ndre`, `self_resid_ndvi`)
    are left null — computed later by M09/M10, never at ingestion, same
    rule and reason as `tau_gdd`'s own pre-anchoring null.

    Returns:
        C-05-shaped rows (`SAR_FEATURES`/`MET_FEATURES` columns absent —
        `schema.py`'s own nullability note: a `modality="opt"` row
        structurally doesn't have them) for whichever parcels had usable
        coverage. Empty (not raising) if none did — e.g. a fully clouded
        scene is a real, valid outcome, not a pipeline failure.
    """
    means: pd.DataFrame | None = None
    for col in _OPT_DIRECT_BANDS:
        col_means = (
            zonal_stats(scene_path, parcels, ["mean"], cfg, band=col, on_missing="skip")
            .set_index("parcel_id")["mean"]
            .rename(col)
        )
        means = col_means.to_frame() if means is None else means.join(col_means, how="inner")
    assert means is not None  # _OPT_DIRECT_BANDS is never empty

    if means.empty:
        return pd.DataFrame(columns=["obs_id", "parcel_id", *OPT_FEATURES])

    ndvi_extra = zonal_stats(
        scene_path, parcels, ["std", "p90", "p10"], cfg, band="ndvi", on_missing="skip"
    ).set_index("parcel_id")
    ndre_std = (
        zonal_stats(scene_path, parcels, ["std"], cfg, band="ndre1", on_missing="skip")
        .set_index("parcel_id")["std"]
        .rename("ndre_std")
    )
    valid_frac = _valid_pixel_frac(scene_path, parcels, band="ndvi")

    combined = means.join([ndvi_extra, ndre_std, valid_frac], how="inner")
    if combined.empty:
        return pd.DataFrame(columns=["obs_id", "parcel_id", *OPT_FEATURES])

    combined["ndvi_std"] = combined["std"]
    combined["ndvi_p90_p10"] = combined["p90"] - combined["p10"]
    combined = combined.drop(columns=["std", "p90", "p10"])
    for col in ("peer_resid_ndvi", "peer_resid_ndre", "self_resid_ndvi"):
        combined[col] = np.nan

    # A multi-DataFrame `.join([...])` can drop the index name even when
    # every piece being joined had it — pin it explicitly rather than trust
    # that; `reset_index()` on a nameless index produces a generic "index"
    # column instead of "parcel_id" (a real bug this exact line caught).
    combined = combined.rename_axis("parcel_id").reset_index()
    combined["obs_id"] = combined["parcel_id"] + f"_opt_{acquisition_time.isoformat()}"
    combined["state"] = state
    combined["district"] = district
    combined["season"] = season
    combined["modality"] = "opt"
    combined["acquisition_time"] = acquisition_time
    combined["tau_gdd"] = np.nan
    combined["days_since_sowing"] = pd.NA
    # 1 ("partial"), not 0 -- the 3 peer/self residual columns just above are
    # unconditionally null here (fold-aware, computed later by M09/M10, never
    # at ingestion). `validate.py`'s `unflagged_nan` check requires
    # quality_flag > 0 wherever a permitted-NaN feature is actually NaN, same
    # rule `05_build_featurestore.py`'s GEE path already applies (its own
    # `nan_any` -> `quality_flag = max(quality_flag, nan_any)`) -- live-
    # verified, 2026-09-15: every real row this function returns failed
    # `assert_valid` with a hardcoded 0 here.
    combined["quality_flag"] = 1
    combined["is_available"] = True
    return combined
