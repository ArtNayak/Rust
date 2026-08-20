"""Unit tests for `pact.meteo.conducive` — T-037."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from pact.core.exceptions import MissingDataError
from pact.meteo.conducive import (
    conducive_hours,
    cumulative_conducive_since,
    rolling_conducive,
)


def _hourly(values: list[float], start: str) -> xr.DataArray:
    times = pd.date_range(start, periods=len(values), freq="h")
    return xr.DataArray(values, dims="time", coords={"time": times})


def _daily(values: list[float], start: str) -> xr.DataArray:
    times = pd.date_range(start, periods=len(values), freq="D")
    return xr.DataArray(values, dims="time", coords={"time": times})


def test_conducive_hours_synthetic_diurnal_cycle() -> None:
    """24h cycle: 6h cold, 6h in-range, 6h warm, 6h in-range (default 8-15C).
    RH>=90 only for 4 of each in-range block -> known answer: 8 conducive
    hours (module spec's own required test).
    """
    temp = [5] * 6 + [10] * 6 + [20] * 6 + [10] * 6
    rh = [50] * 6 + [95, 95, 95, 95, 50, 50] + [50] * 6 + [50, 50, 95, 95, 95, 95]
    result = conducive_hours(_hourly(temp, "2023-01-01"), _hourly(rh, "2023-01-01"))
    assert result.values.tolist() == [8]


def test_conducive_hours_requires_both_conditions() -> None:
    """Conducive temp with low RH, and high RH with non-conducive temp,
    each count zero -- proves AND, not OR.
    """
    temp = [10, 20]  # hour0 in-range, hour1 out of range
    rh = [50, 95]  # hour0 below threshold, hour1 above
    result = conducive_hours(_hourly(temp, "2023-01-01"), _hourly(rh, "2023-01-01"))
    assert result.values.tolist() == [0]


def test_conducive_hours_custom_thresholds() -> None:
    temp = [2, 2]
    rh = [60, 40]
    result = conducive_hours(
        _hourly(temp, "2023-01-01"),
        _hourly(rh, "2023-01-01"),
        t_lo=0.0,
        t_hi=5.0,
        rh_thresh=50.0,
    )
    assert result.values.tolist() == [1]


def test_rolling_conducive_windows() -> None:
    daily = _daily([1, 2, 3, 4, 5], start="2023-01-01")
    result = rolling_conducive(daily, windows_days=[2, 3])
    np.testing.assert_allclose(result["conducive_hours_roll2d"].values, [1, 3, 5, 7, 9])
    np.testing.assert_allclose(result["conducive_hours_roll3d"].values, [1, 3, 6, 9, 12])


def test_cumulative_conducive_since_simple() -> None:
    daily = _daily([1, 2, 3, 4, 5], start="2023-01-01")  # Jan 1..5
    anchor_doy = pd.Timestamp("2023-01-03").dayofyear
    result = cumulative_conducive_since(anchor_doy, daily)
    np.testing.assert_allclose(result.values, [0, 0, 3, 7, 12])


def test_cumulative_conducive_since_crosses_year_boundary() -> None:
    daily = _daily([1, 1, 1, 1, 1], start="2022-12-30")  # Dec30,31,Jan1,2,3
    anchor_doy = pd.Timestamp("2022-12-31").dayofyear  # 365
    result = cumulative_conducive_since(anchor_doy, daily)
    np.testing.assert_allclose(result.values, [0, 1, 2, 3, 4])


def test_cumulative_conducive_since_anchor_not_present_raises() -> None:
    daily = _daily([1, 2, 3], start="2023-01-01")
    never_present_doy = 200
    with pytest.raises(MissingDataError):
        cumulative_conducive_since(never_present_doy, daily)
