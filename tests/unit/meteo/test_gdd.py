"""Unit tests for `pact.meteo.gdd` — T-036."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from pact.core.exceptions import MissingDataError
from pact.meteo.gdd import accumulate_gdd, daily_gdd


def _series(values: list[float], start: str) -> xr.DataArray:
    times = pd.date_range(start, periods=len(values), freq="D")
    return xr.DataArray(values, dims="time", coords={"time": times})


def test_daily_gdd_hand_computed() -> None:
    """Default t_base=0/t_cap=30 (ADR-0007): floors below 0, caps above 30."""
    tmean = _series([-5, 0, 15, 29.999, 30, 35], start="2023-01-01")
    result = daily_gdd(tmean)
    np.testing.assert_allclose(result.values, [0, 0, 15, 29.999, 30, 30])


def test_daily_gdd_custom_base_cap() -> None:
    tmean = _series([0, 5, 10, 25, 30], start="2023-01-01")
    result = daily_gdd(tmean, t_base=5.0, t_cap=25.0)
    np.testing.assert_allclose(result.values, [0, 0, 5, 20, 20])


def test_daily_gdd_never_negative() -> None:
    tmean = _series([-50, -0.001], start="2023-01-01")
    result = daily_gdd(tmean)
    assert bool((result >= 0).all())


def test_accumulate_gdd_simple() -> None:
    daily = _series([1, 2, 3, 4, 5], start="2023-01-01")  # Jan 1..5
    sowing_doy = pd.Timestamp("2023-01-03").dayofyear
    result = accumulate_gdd(daily, sowing_doy)
    np.testing.assert_allclose(result.values, [0, 0, 3, 7, 12])


def test_accumulate_gdd_crosses_year_boundary() -> None:
    """A naive `dayofyear >= sowing_doy` comparison would wrongly zero out
    every January date after a December sowing (small dayofyear looks
    "before" a large one). Matching by date identity avoids that.
    """
    daily = _series([1, 1, 1, 1, 1], start="2022-12-30")  # Dec30,31,Jan1,2,3
    sowing_doy = pd.Timestamp("2022-12-31").dayofyear  # 365
    result = accumulate_gdd(daily, sowing_doy)
    np.testing.assert_allclose(result.values, [0, 1, 2, 3, 4])


def test_accumulate_gdd_sowing_not_present_raises() -> None:
    daily = _series([1, 2, 3], start="2023-01-01")
    never_present_doy = 200  # well outside Jan 1-3
    with pytest.raises(MissingDataError):
        accumulate_gdd(daily, never_present_doy)
