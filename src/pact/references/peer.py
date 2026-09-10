"""Peer reference and residuals — M10, T-051, ADR-0013.

Absolute backscatter/reflectance vary with atmosphere, calibration drift,
weather, and phenological stage — none of which is disease. Comparing a
parcel against its train-fold peers (`neighbours.build_neighbourhoods`, T-050)
at the same thermal time cancels all of these at once.

**The contamination problem.** If rust is widespread across a neighbourhood,
the peer *median* is itself diseased and the residual collapses toward zero
exactly during a regional epidemic. `method="healthy_quantile"` (q=0.75,
ADR-0013's default) tolerates up to ~75% diseased neighbours before the
reference itself is pulled down — `median` (q=0.5) is contaminated past 50%.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pact.core.exceptions import MissingDataError, PactError
from pact.references.neighbours import Neighbourhood

_STAGE = "references"
_KEY_COLS = {"parcel_id", "tau_gdd"}


def peer_reference(
    obs: pd.DataFrame,
    neigh: dict[str, Neighbourhood],
    method: str = "healthy_quantile",
    q: float = 0.75,
    query_parcels: set[str] | None = None,
) -> pd.DataFrame:
    """Per-row peer reference: the qth quantile of matched neighbours' values.

    Args:
        obs: C-05-shaped, pre-filtered to **one modality** by the caller —
            `parcel_id`, `tau_gdd` (thermal time), plus feature columns.
        neigh: `parcel_id -> Neighbourhood` (`neighbours.build_neighbourhoods`,
            T-050) — already train-fold-restricted (LEAKAGE CRITICAL, ADR-0013).
        method: `"median"` (q fixed at 0.5) or `"healthy_quantile"` (uses
            `q`) — ADR-0013's mitigation for peer contamination.
        q: Quantile for `"healthy_quantile"`. Ignored for `"median"`.
        query_parcels: if given, only compute a reference for rows whose
            `parcel_id` is in this set — every other row is left `NaN`. The
            neighbour *pool* is still the full `obs`. Use when only a subset
            of parcels' residuals is ever consumed (the per-fold overlay only
            needs bag parcels); the maths for a computed row is identical.

    Returns:
        Same index and feature columns as `obs`. A row is `NaN` where the
        parcel has no `neigh` entry, none of its neighbours have any
        observation in `obs`, or (with `query_parcels`) the parcel is not a
        query parcel — all permitted by C-05's "residual columns,
        insufficient neighbours" NaN rule, never fabricated (R7).

    Raises:
        PactError: `method` is neither `"median"` nor `"healthy_quantile"`.
    """
    if method not in ("median", "healthy_quantile"):
        raise PactError(
            f"peer_reference: unknown method {method!r}, expected 'median' or 'healthy_quantile'.",
            stage=_STAGE,
            reason_code="unknown_peer_reference_method",
        )
    quantile = 0.5 if method == "median" else q
    feature_cols = [c for c in obs.columns if c not in _KEY_COLS]

    # Per parcel: its obs sorted by thermal time, as (tau[], features[m, f]).
    # nearest-tau matching is order-independent, so sorting is safe and lets
    # the lookup be a vectorised searchsorted rather than an idxmin per row.
    tau_all = obs["tau_gdd"].to_numpy(dtype=float)
    feat_all = obs[feature_cols].to_numpy(dtype=float)
    pos_by_parcel: dict[str, np.ndarray] = {}
    arr_by_parcel: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for pid, g in obs.groupby("parcel_id", sort=False):
        pos = obs.index.get_indexer(g.index)
        spos = pos[np.argsort(tau_all[pos], kind="stable")]
        pos_by_parcel[str(pid)] = spos
        arr_by_parcel[str(pid)] = (tau_all[spos], feat_all[spos])

    ref = np.full((len(obs), len(feature_cols)), np.nan, dtype=float)
    for pid, spos in pos_by_parcel.items():
        if query_parcels is not None and pid not in query_parcels:
            continue
        nb_ids = neigh[pid].neighbour_ids if pid in neigh else []
        nb_arrs = [arr_by_parcel[nb] for nb in nb_ids if nb in arr_by_parcel]
        nb_arrs = [a for a in nb_arrs if a[0].size]
        if not nb_arrs:
            continue
        taus = tau_all[spos]  # [m], already tau-sorted
        stacked = np.empty((len(nb_arrs), taus.size, len(feature_cols)), dtype=float)
        for j, (nt, nf) in enumerate(nb_arrs):
            if nt.size == 1:
                pick = np.zeros(taus.size, dtype=int)
            else:
                hi = np.clip(np.searchsorted(nt, taus), 1, nt.size - 1)
                lo = hi - 1
                pick = np.where(np.abs(nt[lo] - taus) <= np.abs(nt[hi] - taus), lo, hi)
            stacked[j] = nf[pick]
        with np.errstate(all="ignore"):  # all-NaN neighbour column → NaN, as before
            ref[spos] = np.nanquantile(stacked, quantile, axis=0)

    return pd.DataFrame(ref, index=obs.index, columns=feature_cols)


def peer_residual(obs: pd.DataFrame, ref: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """`obs[cols] - ref[cols]`, index-aligned. Zero where `ref == obs`.

    Args:
        obs: Absolute feature values (C-05 columns) — **retained by the
            caller alongside this residual**, never replaced by it
            (ADR-0013: absolute features are always kept).
        ref: `peer_reference`'s output, same index as `obs`.
        cols: Feature columns to compute a residual for.

    Returns:
        Residual values for `cols`, same index as `obs`.
    """
    return obs[cols] - ref[cols]


def prevalence_stratum(bag_id: str, records: pd.DataFrame) -> str:
    """`"high"` / `"low"` — a median split on `bag_id`'s (district, season)
    rust-positive rate within `records`.

    The real owner of the placeholder logic `groundtruth/bags.py`'s
    `_prevalence_strata` already implements (that function's own docstring:
    "superseded once T-051 lands"), now queryable per bag rather than
    computed in bulk during bag construction.

    Args:
        bag_id: A `records["bag_id"]` value to look up.
        records: C-02 `Bag`-shaped — at least `bag_id`, `district`, `season`,
            `is_positive` columns.

    Returns:
        `"high"` if `bag_id`'s (district, season) group's `is_positive` rate
        is `>=` the median rate across all groups in `records`, else `"low"`.

    Raises:
        MissingDataError: `records` is empty, or `bag_id` isn't in it.
    """
    if records.empty:
        raise MissingDataError(
            "prevalence_stratum: records is empty.",
            stage=_STAGE,
            reason_code="empty_records",
        )
    match = records.loc[records["bag_id"] == bag_id]
    if match.empty:
        raise MissingDataError(
            f"prevalence_stratum: bag_id={bag_id!r} not found in records.",
            stage=_STAGE,
            reason_code="bag_id_not_found",
        )

    rates = records.groupby(["district", "season"])["is_positive"].mean()
    median_rate = rates.median()
    key = (match.iloc[0]["district"], match.iloc[0]["season"])
    return "high" if rates.loc[key] >= median_rate else "low"
