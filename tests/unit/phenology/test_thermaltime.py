"""Unit tests for `pact.phenology.thermaltime` — T-048 (M09, ADR-0007)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError
from pact.meteo.gdd import accumulate_gdd
from pact.phenology.thermaltime import (
    analysis_window_tau,
    reindex_to_tau,
    thermal_time_axis,
)

_CFG = OmegaConf.create(
    {"phenology": {"analysis_window_start_gdd": 450.0, "analysis_window_end_gdd": 1200.0}}
)


def _gdd_series(start: str, end: str, value: float) -> xr.DataArray:
    times = pd.date_range(start, end, freq="D")
    return xr.DataArray(np.full(len(times), value), dims="time", coords={"time": times})


def test_thermal_time_axis_monotonic_and_zero_before_sowing() -> None:
    daily = _gdd_series("2021-01-01", "2021-03-01", value=10.0)
    tau = thermal_time_axis(date(2021, 1, 15), daily)

    assert (tau.diff().dropna() >= 0).all()
    assert (tau.loc[:"2021-01-14"] == 0.0).all()
    assert tau.loc["2021-01-15"] == 10.0
    assert tau.loc["2021-01-16"] == 20.0


def test_thermal_time_axis_matches_accumulate_gdd() -> None:
    daily = _gdd_series("2022-11-01", "2022-12-01", value=7.5)
    sowing = date(2022, 11, 10)
    tau = thermal_time_axis(sowing, daily)

    expected = accumulate_gdd(daily, float(sowing.timetuple().tm_yday)).to_series()
    np.testing.assert_allclose(tau.to_numpy(), expected.to_numpy())


def test_reindex_to_tau_preserves_row_count_and_order() -> None:
    daily = _gdd_series("2021-11-01", "2021-12-15", value=12.0)
    tau = thermal_time_axis(date(2021, 11, 5), daily)

    obs = pd.DataFrame(
        {
            "obs_id": ["a", "b", "c"],
            "acquisition_time": pd.to_datetime(
                ["2021-11-20T03:15:00Z", "2021-11-10T00:00:00Z", "2021-12-01T18:00:00Z"]
            ),
        }
    )
    out = reindex_to_tau(obs, tau)

    assert len(out) == len(obs)
    assert list(out["obs_id"]) == list(obs["obs_id"])
    assert "tau_gdd" in out.columns
    # sowing=Nov 5, 12 GDD/day: Nov 10 is the 6th accumulated day -> 6*12=72.
    assert out.loc[out["obs_id"] == "b", "tau_gdd"].item() == 72.0


def test_reindex_to_tau_raises_on_unmatched_date() -> None:
    daily = _gdd_series("2021-11-01", "2021-11-30", value=12.0)
    tau = thermal_time_axis(date(2021, 11, 5), daily)
    obs = pd.DataFrame(
        {"obs_id": ["x"], "acquisition_time": pd.to_datetime(["2022-01-05T00:00:00Z"])}
    )
    with pytest.raises(MissingDataError):
        reindex_to_tau(obs, tau)


def test_reindex_to_tau_empty_input() -> None:
    daily = _gdd_series("2021-11-01", "2021-11-30", value=12.0)
    tau = thermal_time_axis(date(2021, 11, 5), daily)
    obs = pd.DataFrame({"obs_id": [], "acquisition_time": pd.to_datetime([])})
    out = reindex_to_tau(obs, tau)
    assert len(out) == 0
    assert "tau_gdd" in out.columns


def test_analysis_window_tau_reads_config() -> None:
    assert analysis_window_tau(_CFG) == (450.0, 1200.0)


def test_analysis_window_same_physiological_interval_across_districts() -> None:
    """DoD: 'Analysis window covers the same physiological interval across
    districts -- verified by comparing calendar spans.' Two districts with
    different GDD accumulation rates (different calendar-day counts to reach
    the same tau bounds) must still return identical tau bounds -- the whole
    point of defining the window in tau rather than calendar time.
    """
    cool_district = OmegaConf.create(
        {"phenology": {"analysis_window_start_gdd": 450.0, "analysis_window_end_gdd": 1200.0}}
    )
    warm_district = OmegaConf.create(
        {"phenology": {"analysis_window_start_gdd": 450.0, "analysis_window_end_gdd": 1200.0}}
    )
    window_a = analysis_window_tau(cool_district)
    window_b = analysis_window_tau(warm_district)
    assert window_a == window_b

    # A cooler district needs more calendar days than a warmer one to reach
    # the same tau bound -- the calendar spans genuinely differ even though
    # the physiological (tau) window is identical.
    cool_daily = _gdd_series("2021-11-01", "2022-04-01", value=8.0)
    warm_daily = _gdd_series("2021-11-01", "2022-04-01", value=16.0)
    cool_tau = thermal_time_axis(date(2021, 11, 1), cool_daily)
    warm_tau = thermal_time_axis(date(2021, 11, 1), warm_daily)
    cool_reach = cool_tau[cool_tau >= window_a[1]].index[0]
    warm_reach = warm_tau[warm_tau >= window_b[1]].index[0]
    assert cool_reach > warm_reach
