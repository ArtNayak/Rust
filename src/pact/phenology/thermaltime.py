"""Thermal-time axis construction and re-indexing — M09, T-048.

ADR-0007: every observation is re-indexed onto tau(t), cumulative GDD since
sowing. `meteo.gdd.accumulate_gdd` already knows how to accumulate from a
day-of-year anchor (T-036); this module supplies the M09-side pieces that
formula needs once a sowing *date* exists (T-047): a per-parcel tau(t)
series anchored at that date, re-indexing observations onto it, and the
analysis window's tau bounds (Q15).
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import xarray as xr
from omegaconf import DictConfig

from pact.core.exceptions import MissingDataError
from pact.meteo.gdd import accumulate_gdd

_STAGE = "phenology"


def thermal_time_axis(sowing: date, daily_gdd: xr.DataArray) -> pd.Series:
    """tau(t): cumulative GDD since `sowing`, per ADR-0007's tau(t) formula.

    Args:
        sowing: Estimated sowing date (`phenology.sowing.estimate_sowing_date`
            or a fallback anchor, T-049).
        daily_gdd: Daily GDD (`meteo.gdd.daily_gdd`'s output), indexed by a
            `time` dim with datetime coordinates spanning `sowing` onward.

    Returns:
        `tau_gdd`, indexed by date. Monotonic non-decreasing: zero on every
        date before `sowing`, a running sum from `sowing` onward, since
        daily GDD is never negative (`accumulate_gdd`'s own invariant).

    Raises:
        MissingDataError: `sowing`'s day-of-year matches no date anywhere in
            `daily_gdd`'s time index (propagated from `accumulate_gdd`).
    """
    tau = accumulate_gdd(daily_gdd, float(sowing.timetuple().tm_yday))
    series = tau.to_series()
    series.index = pd.DatetimeIndex(series.index).normalize()
    series.name = "tau_gdd"
    return series


def reindex_to_tau(obs: pd.DataFrame, tau: pd.Series) -> pd.DataFrame:
    """Attach `tau_gdd` to each observation by matching acquisition date.

    Args:
        obs: Observations with an `acquisition_time` column (datetime,
            C-05's convention). Not mutated.
        tau: `thermal_time_axis`'s output — `tau_gdd` indexed by date.

    Returns:
        `obs` with a `tau_gdd` column added (or overwritten), same row
        count and order as `obs` — **no observation created or lost**
        (this task's DoD; ADR-0007's own verification requirement).

    Raises:
        MissingDataError: an observation's acquisition date has no match in
            `tau`'s index — never silently dropped, never left as an
            un-anchored NaN mid-pipeline (R7). The caller anchors first.
    """
    # tz-naive throughout: acquisition_time is UTC (C-05) but tau's index
    # (from a daily xr.DataArray) never carries a tz -- stripping it here is
    # what makes the date match rather than every row spuriously "missing".
    acq_dates = pd.DatetimeIndex(obs["acquisition_time"]).tz_localize(None).normalize()
    tau_by_date = tau.copy()
    tau_by_date.index = pd.DatetimeIndex(tau_by_date.index).tz_localize(None).normalize()

    missing = acq_dates.difference(tau_by_date.index)
    if len(missing) > 0:
        raise MissingDataError(
            f"reindex_to_tau: {len(missing)} observation date(s) have no match in tau's "
            f"index, e.g. {missing[0].date()}.",
            stage=_STAGE,
            reason_code="acquisition_date_not_in_tau_index",
        )

    result = obs.copy()
    result["tau_gdd"] = tau_by_date.reindex(acq_dates).to_numpy()
    return result


def analysis_window_tau(cfg: DictConfig) -> tuple[float, float]:
    """Analysis window bounds in tau (GDD since sowing) — ADR-0007 / Q15.

    Defined in tau rather than calendar time so it covers the same
    physiological interval (first node to late grain fill) for every
    district and season, regardless of how sowing dates vary across them.

    Args:
        cfg: Composed config; reads `cfg.phenology.analysis_window_start_gdd`
            / `..._end_gdd` (Q15 default: `core.constants.
            ANALYSIS_WINDOW_START_GDD_C` / `..._END_GDD_C`, source cited
            there).

    Returns:
        `(tau_start, tau_end)` in GDD.
    """
    return (
        float(cfg.phenology.analysis_window_start_gdd),
        float(cfg.phenology.analysis_window_end_gdd),
    )
