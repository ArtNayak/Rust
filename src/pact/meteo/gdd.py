"""Growing degree-day (GDD) computation — M06, ADR-0007, T-036.

Implements ADR-0007's thermal-time formula:

    tau(t) = sum from sowing to t of max(0, min(T_mean, t_cap) - t_base)

`daily_gdd` is the per-day term; `accumulate_gdd` is the running sum since
sowing. Re-indexing observations onto `tau` itself (the actual thermal-time
axis) is M09's job (T-048) — this module only supplies the two building-block
functions, matching T-035's "contracts touched: none formally" precedent
(neither `gdd_daily` nor `tau_gdd`, `05-DATA-CONTRACTS.md`'s eventual columns
for this, is written here).
"""

from __future__ import annotations

import xarray as xr

from pact.core.constants import GDD_T_BASE_C, GDD_T_CAP_C
from pact.core.exceptions import MissingDataError

_STAGE = "meteo"


def daily_gdd(
    tmean: xr.DataArray, t_base: float = GDD_T_BASE_C, t_cap: float = GDD_T_CAP_C
) -> xr.DataArray:
    """One day's growing-degree contribution: `max(0, min(tmean, t_cap) - t_base)`.

    Args:
        tmean: Mean daily temperature, degrees Celsius (e.g. `ingest.to_daily`'s
            `t_mean_c`).
        t_base: Base temperature below which growth doesn't accumulate,
            degrees Celsius. Default `core.constants.GDD_T_BASE_C` (ADR-0007,
            wheat: 0 C).
        t_cap: Temperature above which additional heat doesn't accumulate
            faster growth, degrees Celsius. Default
            `core.constants.GDD_T_CAP_C` (ADR-0007, wheat: 30 C).

    Returns:
        Daily GDD, degrees Celsius, same shape as `tmean`. Never negative.
    """
    return (tmean.clip(max=t_cap) - t_base).clip(min=0.0)


def accumulate_gdd(daily: xr.DataArray, sowing_doy: float | xr.DataArray) -> xr.DataArray:
    """Cumulative GDD since sowing, per ADR-0007's `tau(t)`.

    Zero on every date before the first date whose `time.dt.dayofyear`
    equals `sowing_doy`, then the running sum of `daily` from that date
    onward. Matching by calendar-day *identity* along the (already
    chronologically sorted) `time` axis — not a `dayofyear >= sowing_doy`
    magnitude comparison — is what makes this correct across a Dec-to-Jan
    season boundary: a Rabi season sown in November (`dayofyear` ~305) and
    observed into April (`dayofyear` ~100) would have every January/February/
    March/April date wrongly excluded by a naive `>=` comparison, despite
    being chronologically after sowing.

    `ponytail:` the "was sowing observed at all" guard below is a single
    `.any()` over the whole match array, not a per-entity check when
    `sowing_doy` carries extra (e.g. per-parcel) dimensions — one parcel's
    valid sowing date can mask another's missing one. Full per-entity
    validation belongs to M09/T-048's fold-aware anchoring, which has the
    per-parcel context this generic utility doesn't.

    Args:
        daily: Daily GDD, e.g. `daily_gdd`'s output, indexed by a `time`
            dim with datetime coordinates.
        sowing_doy: Day-of-year (1-366) sowing is estimated to have started.
            Scalar for a single series, or an `xr.DataArray` broadcastable
            against `daily`'s non-`time` dims for multiple entities at once.

    Returns:
        Cumulative GDD since sowing, same shape as `daily`.

    Raises:
        MissingDataError: `sowing_doy` matches no date anywhere in `daily`'s
            `time` index — accumulating would otherwise silently return an
            all-zero curve rather than a real thermal-time series (R7).
    """
    doy = daily["time"].dt.dayofyear
    started = (doy == sowing_doy).cumsum("time") > 0
    if not bool(started.any()):
        raise MissingDataError(
            f"sowing_doy={sowing_doy} matches no date in daily's time index "
            f"({daily['time'].min().item()}..{daily['time'].max().item()}); "
            "refusing to return a fabricated all-zero GDD curve.",
            stage=_STAGE,
            reason_code="sowing_doy_not_found",
        )
    return daily.where(started, 0.0).cumsum("time")
