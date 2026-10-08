"""Risk map: reliability mask, build, and export — M17, T-098.

"A risk map that does not say where it is unreliable is a liability, not a deliverable": `export_*`
RAISE if the map lacks per-parcel uncertainty or the explicit reliability mask, and assert the
CRS. The mask removes fallback-anchored parcels (their thermal-time axis rests on a district-modal
sowing date, not on the parcel's own curve) and parcels with too few valid observations.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from pact.core.exceptions import PactError

_STAGE = "inference"
REQUIRED = ("risk", "uncertainty", "reliable")


def reliability_mask(parcels: pd.DataFrame, min_valid_obs: int) -> pd.Series:
    """True where a parcel's score may be shown: clean/partial anchoring and enough observations.

    Excludes `anchor_quality == 2` (fallback, equivalently `anchor_method == 'district_modal'`)
    and parcels with `n_obs_opt + n_obs_sar < min_valid_obs`.
    """
    need = {"anchor_quality", "n_obs_opt", "n_obs_sar"}
    if need - set(parcels.columns):
        raise PactError(
            f"reliability_mask: parcels lack {sorted(need - set(parcels.columns))}.",
            stage=_STAGE,
            reason_code="missing_reliability_columns",
        )
    enough = (parcels["n_obs_opt"] + parcels["n_obs_sar"]) >= min_valid_obs
    return (parcels["anchor_quality"] != 2) & enough


def build_risk_map(
    scores: pd.DataFrame, parcels: gpd.GeoDataFrame, min_valid_obs: int
) -> gpd.GeoDataFrame:
    """Join per-parcel scores to geometries and attach the reliability mask.

    `scores` needs `parcel_id`, `risk`, `uncertainty`; every scored parcel must have a geometry
    (a missing one raises: a silent drop would hide where the map has no data).
    """
    missing = set(scores["parcel_id"]) - set(parcels["parcel_id"])
    if missing:
        raise PactError(
            f"build_risk_map: {len(missing)} scored parcel(s) lack a geometry "
            f"(e.g. {sorted(missing)[:3]}).",
            stage=_STAGE,
            reason_code="parcel_without_geometry",
        )
    p = parcels.set_index("parcel_id")
    rel = reliability_mask(p, min_valid_obs)
    rm = gpd.GeoDataFrame(
        scores.assign(reliable=scores["parcel_id"].map(rel).astype(bool)),
        geometry=scores["parcel_id"].map(p.geometry).values,
        crs=parcels.crs,
    )
    return rm


def _check_exportable(rm: gpd.GeoDataFrame, crs: str) -> None:
    absent = [c for c in REQUIRED if c not in rm.columns]
    if absent:
        raise PactError(
            f"export refused: the risk map lacks {absent} (uncertainty and the reliability mask "
            "are mandatory).",
            stage=_STAGE,
            reason_code="export_without_uncertainty_or_mask",
        )
    if rm.crs is None or rm.crs.to_string() != crs:
        raise PactError(
            f"export refused: CRS is {rm.crs}, expected {crs}.",
            stage=_STAGE,
            reason_code="crs_mismatch",
        )
    if rm["uncertainty"].isna().any() or rm["reliable"].isna().any():
        raise PactError(
            "export refused: NaN uncertainty / reliability.",
            stage=_STAGE,
            reason_code="nan_in_mask",
        )


def export_geopackage(rm: gpd.GeoDataFrame, path: Path, crs: str = "EPSG:4326") -> None:
    """Write the risk map (every parcel, with its `reliable` flag) as a GeoPackage layer."""
    _check_exportable(rm, crs)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    rm.to_file(path, layer="risk", driver="GPKG")


def export_geotiff(
    rm: gpd.GeoDataFrame, path: Path, resolution: float = 0.0005, crs: str = "EPSG:4326"
) -> None:
    """Rasterise `risk` for RELIABLE parcels only (nodata -9999 elsewhere); band 2 = uncertainty."""
    import rasterio
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    _check_exportable(rm, crs)
    ok = rm[rm["reliable"]]
    if ok.empty:
        raise PactError(
            "export refused: no reliable parcel to rasterise.",
            stage=_STAGE,
            reason_code="no_reliable_parcels",
        )
    x0, y0, x1, y1 = ok.total_bounds
    w = max(1, int(np.ceil((x1 - x0) / resolution)))
    h = max(1, int(np.ceil((y1 - y0) / resolution)))
    transform = from_origin(x0, y1, resolution, resolution)
    nodata = -9999.0
    bands = [
        rasterize(
            zip(ok.geometry, ok[c].astype(float), strict=True),
            out_shape=(h, w),
            transform=transform,
            fill=nodata,
            dtype="float32",
        )
        for c in ("risk", "uncertainty")
    ]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path, "w", driver="GTiff", height=h, width=w, count=2, dtype="float32", crs=crs,
        transform=transform, nodata=nodata,
    ) as dst:  # fmt: skip
        for i, b in enumerate(bands, start=1):
            dst.write(b, i)
