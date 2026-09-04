"""Self reference — M10, T-052, ADR-0013.

The second of ADR-0013's two residual views. A parcel's own early,
pre-symptomatic observations describe its healthy growth trajectory; later
observations that deviate from the extrapolated trajectory are the residual.
Purely within-parcel — no cross-parcel read, so unlike `peer.py` this
carries no leakage risk of its own by construction.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from pact.core.exceptions import MissingDataError

_STAGE = "references"
_KEY_COLS = {"parcel_id", "tau_gdd"}


@dataclass
class TrajectoryFit:
    """A parcel's early-window linear trajectory, one line per feature column.

    Attributes:
        tau_cutoff: The `tau_gdd` cutoff defining the early window this was
            fit on.
        slopes: `feature_col -> slope` (value per GDD).
        intercepts: `feature_col -> intercept` (value at `tau_gdd=0`).
        feature_cols: Columns this fit covers.
    """

    tau_cutoff: float
    slopes: dict[str, float]
    intercepts: dict[str, float]
    feature_cols: list[str]


def fit_early_trajectory(obs: pd.DataFrame, tau_cutoff: float) -> TrajectoryFit:
    """Fit a straight line per feature column over the early window.

    ADR-0013: "fit the parcel's own trajectory over the early,
    pre-symptomatic part of the window" — an ordinary least-squares line
    (`np.polyfit`, degree 1) against `tau_gdd`, no ADR-pinned curve form
    beyond "early window is roughly linear growth, not yet plateaued."

    Args:
        obs: One parcel's own C-05-shaped, single-modality observations —
            `tau_gdd` plus feature columns.
        tau_cutoff: Rows with `tau_gdd <= tau_cutoff` define the early
            window (`cfg.references.self_ref_tau_cutoff_gdd`).

    Returns:
        `TrajectoryFit` covering every feature column in `obs`.

    Raises:
        MissingDataError: fewer than 2 rows fall in the early window — a
            line can't be fit, and one is never fabricated (R7).
    """
    early = obs[obs["tau_gdd"] <= tau_cutoff]
    if len(early) < 2:
        raise MissingDataError(
            f"fit_early_trajectory: only {len(early)} row(s) with tau_gdd <= "
            f"{tau_cutoff}, need at least 2 to fit a line.",
            stage=_STAGE,
            reason_code="insufficient_early_window_rows",
        )

    feature_cols = [c for c in obs.columns if c not in _KEY_COLS]
    tau = early["tau_gdd"].to_numpy(dtype=np.float64)
    slopes: dict[str, float] = {}
    intercepts: dict[str, float] = {}
    for col in feature_cols:
        vals = early[col].to_numpy(dtype=np.float64)
        finite = np.isfinite(vals)
        if finite.sum() < 2:
            slopes[col], intercepts[col] = np.nan, np.nan
            continue
        slope, intercept = np.polyfit(tau[finite], vals[finite], 1)
        slopes[col], intercepts[col] = float(slope), float(intercept)

    return TrajectoryFit(tau_cutoff, slopes, intercepts, feature_cols)


def self_residual(obs: pd.DataFrame, fit: TrajectoryFit) -> pd.DataFrame:
    """Deviation of every observation from its own extrapolated trajectory.

    Args:
        obs: Same parcel `fit` was built from (or a compatible one — any
            `tau_gdd` + `fit.feature_cols` shape). Not mutated.
        fit: `fit_early_trajectory`'s output.

    Returns:
        `obs[fit.feature_cols] - predicted`, same index as `obs`. Zero for
        a row exactly on the fitted line (incl. early-window rows, by
        construction).
    """
    tau = obs["tau_gdd"]
    predicted = pd.DataFrame(
        {col: fit.slopes[col] * tau + fit.intercepts[col] for col in fit.feature_cols},
        index=obs.index,
    )
    return obs[fit.feature_cols] - predicted
