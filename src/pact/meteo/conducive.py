"""Epidemiological conducive-hours features — M06, T-037.

Stripe-rust (*Puccinia striiformis*) infection needs a cool temperature
window *and* free moisture together, not either alone — `conducive_hours`
counts, per day, the hours meeting both simultaneously (default 8–15 °C with
RH>90%, Q18's default; WebSearch-confirmed against Chen 2005's stripe-rust
epidemiology review and UC ANR extension guidance — see
`core.constants.CONDUCIVE_T_LO_C` et al.). Encoding this as a feature rather
than making the network rediscover it from scarce labels is a deliberate
inductive bias — ablated in A8 (Q18, `02-MODULES.md`).

`rolling_conducive` and `cumulative_conducive_since` turn the daily count
into windowed/cumulative-since-anchor features. `cumulative_conducive_since`
reuses `gdd._cumsum_since_doy` rather than re-implementing the same
Dec→Jan-boundary-correct "since sowing" accumulation T-036 already built
(CLAUDE.md R2).
"""

from __future__ import annotations

import xarray as xr

from pact.core.constants import (
    CONDUCIVE_RH_THRESHOLD_PCT,
    CONDUCIVE_T_HI_C,
    CONDUCIVE_T_LO_C,
)
from pact.meteo.gdd import _cumsum_since_doy


def conducive_hours(
    temp_hourly: xr.DataArray,
    rh_hourly: xr.DataArray,
    t_lo: float = CONDUCIVE_T_LO_C,
    t_hi: float = CONDUCIVE_T_HI_C,
    rh_thresh: float = CONDUCIVE_RH_THRESHOLD_PCT,
) -> xr.DataArray:
    """Per-day count of hours meeting stripe-rust conducive conditions.

    An hour is conducive when `t_lo <= temp_hourly <= t_hi` AND
    `rh_hourly >= rh_thresh` hold in that same hour — the temperature window
    and free-moisture requirement are simultaneous conditions for *Puccinia*
    infection, not independent (Q18).

    Args:
        temp_hourly: Hourly air temperature, degrees Celsius, `time` dim.
        rh_hourly: Hourly relative humidity, percent (0–100), same `time`
            dim/coords as `temp_hourly` (e.g. `ingest.dewpoint_to_rh`'s
            output on hourly data).
        t_lo, t_hi: Inclusive conducive temperature range, degrees Celsius.
            Default `core.constants.CONDUCIVE_T_LO_C`/`_T_HI_C` (Q18: 8–15°C).
        rh_thresh: Minimum conducive relative humidity, percent. Default
            `core.constants.CONDUCIVE_RH_THRESHOLD_PCT` (Q18: >90%).

    Returns:
        Daily count of conducive hours (0–24), one row per calendar day
        present in `temp_hourly.time`.
    """
    conducive = (temp_hourly >= t_lo) & (temp_hourly <= t_hi) & (rh_hourly >= rh_thresh)
    result: xr.DataArray = conducive.resample(time="1D").sum()
    return result


def rolling_conducive(daily: xr.DataArray, windows_days: list[int]) -> xr.Dataset:
    """Trailing rolling-sum conducive-hour counts, one variable per window.

    Args:
        daily: Daily conducive-hour counts, e.g. `conducive_hours`'s output.
        windows_days: Window lengths in days, e.g. `[3, 7, 14]`.

    Returns:
        `xr.Dataset` with one `conducive_hours_roll{w}d` variable per entry
        in `windows_days` — the trailing `w`-day rolling sum of `daily`
        (`min_periods=1`: the first `w-1` days use a real, shorter window
        rather than being NaN — a short window is not missing data, R7).
    """
    return xr.Dataset(
        {
            f"conducive_hours_roll{w}d": daily.rolling(time=w, min_periods=1).sum()
            for w in windows_days
        }
    )


def cumulative_conducive_since(
    anchor_doy: float | xr.DataArray, daily: xr.DataArray
) -> xr.DataArray:
    """Cumulative conducive-hour count since `anchor_doy` (e.g. sowing).

    Same "zero before the anchor date, running sum after" semantics as
    `gdd.accumulate_gdd` — delegates to the same `gdd._cumsum_since_doy`
    helper, including its calendar-day *identity* matching (not
    `dayofyear >= anchor_doy`), so it stays correct across a Dec→Jan Rabi
    season boundary.

    Args:
        anchor_doy: Day-of-year (1–366) to accumulate from, e.g.
            `sowing_doy`. Scalar for a single series, or an `xr.DataArray`
            broadcastable against `daily`'s non-`time` dims for multiple
            entities at once.
        daily: Daily conducive-hour counts, e.g. `conducive_hours`'s output,
            `time`-indexed.

    Returns:
        Cumulative conducive-hour count since `anchor_doy`, same shape as
        `daily`.

    Raises:
        MissingDataError: `anchor_doy` matches no date in `daily`'s `time`
            index — refuses to return a fabricated all-zero curve (R7).
    """
    return _cumsum_since_doy(daily, anchor_doy, quantity="conducive-hours")
