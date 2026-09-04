"""Peer neighbourhood construction — M10, T-050, ADR-0013/ADR-0018.

The single most dangerous leak in this project (ADR-0013): a test parcel's
features computed from training-fold parcels is real leakage that no metric
would reveal. `build_neighbourhoods` restricts every candidate neighbour to
`train_mask` **before** ranking/truncating to `k` — the leakage invariant
holds by construction, not by a post-hoc filter.
"""

from __future__ import annotations

from typing import NamedTuple

import geopandas as gpd
import numpy as np
import pandas as pd
import pyproj

from pact.core.exceptions import PactError

_STAGE = "references"
_GEOD = pyproj.Geod(ellps="WGS84")


class Neighbourhood(NamedTuple):
    """One parcel's peer neighbourhood — maps directly onto C-08's row shape.

    Attributes:
        fold_id: Which fold's `train_mask` produced this neighbourhood.
        neighbour_ids: Up to `k` train-fold parcel ids, nearest first.
        n_neighbours: `len(neighbour_ids)`.
        max_distance_km: Distance to the farthest included neighbour, 0.0
            if none were found.
        insufficient: True when `n_neighbours < k` — the ladder never
            silently shrinks k without recording that it happened.
    """

    fold_id: int
    neighbour_ids: list[str]
    n_neighbours: int
    max_distance_km: float
    insufficient: bool


def build_neighbourhoods(
    parcels: gpd.GeoDataFrame,
    sowing: pd.Series,
    fold_id: int,
    train_mask: np.ndarray,
    k: int = 30,
    max_km: float = 10.0,
    sow_tol_days: int = 10,
) -> dict[str, Neighbourhood]:
    """Build each parcel's peer neighbourhood, restricted to train-fold peers.

    Args:
        parcels: C-06-shaped, at least `parcel_id` (str), `centroid_lon`,
            `centroid_lat` (float, EPSG:4326) columns.
        sowing: Estimated sowing dates (`datetime`-like), indexed by
            `parcel_id`. A missing/NaT entry excludes that parcel from
            being a query *or* a candidate (the ±`sow_tol_days` criterion
            is not evaluable without one).
        fold_id: Recorded on every returned `Neighbourhood` for provenance.
        train_mask: Boolean array **aligned to `parcels`' row order**
            (`train_mask[i]` says whether `parcels.iloc[i]` is a train-fold
            parcel). LEAKAGE CRITICAL: only `True` rows are ever eligible
            as a neighbour, checked before ranking, never after.
        k: Target neighbourhood size.
        max_km: Maximum geodesic centroid distance.
        sow_tol_days: Maximum |sowing date difference| in days.

    Returns:
        `parcel_id -> Neighbourhood`. No entry for a parcel with a missing
        sowing date.

    Raises:
        PactError: `train_mask`'s length doesn't match `parcels`.
    """
    if len(train_mask) != len(parcels):
        raise PactError(
            f"build_neighbourhoods: train_mask has {len(train_mask)} entries, "
            f"parcels has {len(parcels)}.",
            stage=_STAGE,
            reason_code="train_mask_length_mismatch",
        )

    parcels = parcels.reset_index(drop=True)
    parcel_ids = parcels["parcel_id"].to_numpy()
    lons = parcels["centroid_lon"].to_numpy(dtype=np.float64)
    lats = parcels["centroid_lat"].to_numpy(dtype=np.float64)
    train_mask = np.asarray(train_mask, dtype=bool)
    sow_days = (
        sowing.reindex(parcel_ids)
        .apply(lambda d: np.nan if pd.isna(d) else pd.Timestamp(d).toordinal())
        .to_numpy(dtype=np.float64)
    )

    result: dict[str, Neighbourhood] = {}
    for i, pid in enumerate(parcel_ids):
        if np.isnan(sow_days[i]):
            continue

        # ponytail: O(n_train) per query parcel (O(n^2) total) via vectorized
        # pyproj calls -- fine at per-fold parcel counts (thousands); switch to
        # a projected-CRS KD-tree prefilter if a fold ever grows past that.
        eligible = train_mask & (parcel_ids != pid) & ~np.isnan(sow_days)
        eligible &= np.abs(sow_days - sow_days[i]) <= sow_tol_days
        if not eligible.any():
            result[pid] = Neighbourhood(fold_id, [], 0, 0.0, True)
            continue

        cand_idx = np.nonzero(eligible)[0]
        _, _, dist_m = _GEOD.inv(
            np.full(cand_idx.shape, lons[i]),
            np.full(cand_idx.shape, lats[i]),
            lons[cand_idx],
            lats[cand_idx],
        )
        dist_km = dist_m / 1000.0
        within_range = dist_km <= max_km
        cand_idx, dist_km = cand_idx[within_range], dist_km[within_range]

        order = np.argsort(dist_km)[:k]
        chosen = cand_idx[order]
        chosen_km = dist_km[order]
        neighbour_ids = [str(x) for x in parcel_ids[chosen]]
        result[pid] = Neighbourhood(
            fold_id,
            neighbour_ids,
            len(neighbour_ids),
            float(chosen_km.max()) if len(chosen_km) else 0.0,
            len(neighbour_ids) < k,
        )

    return result
