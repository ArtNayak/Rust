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

    Returns:
        Same index and feature columns as `obs`. A row is `NaN` where the
        parcel has no `neigh` entry or none of its neighbours have any
        observation in `obs` — permitted by C-05's "residual columns,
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

    by_parcel = {pid: g for pid, g in obs.groupby("parcel_id")}
    ref_rows = []
    for _, row in obs.iterrows():
        tau = row["tau_gdd"]
        neighbour_ids = neigh[row["parcel_id"]].neighbour_ids if row["parcel_id"] in neigh else []

        # ponytail: O(k) nearest-tau lookup per obs row (no interpolation, no
        # new model) -- fine at per-fold observation counts; index by tau_gdd
        # with searchsorted if this becomes a hot path at scale.
        matched = []
        for nb in neighbour_ids:
            g = by_parcel.get(nb)
            if g is None or g.empty:
                continue
            nearest = (g["tau_gdd"] - tau).abs().idxmin()
            matched.append(g.loc[nearest, feature_cols])

        if matched:
            ref_rows.append(pd.DataFrame(matched).quantile(quantile))
        else:
            ref_rows.append(pd.Series(np.nan, index=feature_cols))

    return pd.DataFrame(ref_rows, index=obs.index, columns=feature_cols)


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
