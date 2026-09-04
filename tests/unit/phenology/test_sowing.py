"""Unit tests for `pact.phenology.sowing` — T-047 (M09, ADR-0007)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError, PactError
from pact.phenology.curvefit import CurveFit, DoubleLogisticParams, fit_double_logistic
from pact.phenology.sowing import estimate_sowing_date

_CFG = OmegaConf.create({"phenology": {"min_r2": 0.7, "emergence_gdd_requirement": 130.0}})


def _sig(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _dl(
    t: np.ndarray, vb: float, va: float, s: float, m_s: float, a: float, m_a: float
) -> np.ndarray:
    return vb + va * (_sig(m_s * (t - s)) - _sig(m_a * (t - a)))


def _gdd_series(start: str, end: str, value: float) -> xr.DataArray:
    times = pd.date_range(start, end, freq="D")
    return xr.DataArray(np.full(len(times), value), dims="time", coords={"time": times})


def _fit_at_greenup(true_s: float, true_a: float, *, noise_std: float, seed: int) -> CurveFit:
    t = np.linspace(true_s - 45, true_a + 15, 40)
    rng = np.random.default_rng(seed)
    ndvi = _dl(t, 0.15, 0.55, true_s, 0.12, true_a, 0.12) + rng.normal(0, noise_std, t.shape)
    return fit_double_logistic(t, ndvi, _CFG)


def test_estimate_sowing_date_recovers_known_offset() -> None:
    """Constant 15 GDD/day: reaching the 130-GDD requirement takes exactly
    ceil(130/15) = 9 days (9*15=135 >= 130, 8*15=120 < 130) -- hand-computable.
    """
    true_s = float(pd.Timestamp("2021-03-01").dayofyear)  # 60, non-leap year
    fit = _fit_at_greenup(true_s, true_s + 60, noise_std=0.0, seed=0)
    assert fit.quality_ok is True

    gdd = _gdd_series("2021-01-01", "2021-06-01", value=15.0)
    sowing_date, uncertainty_days = estimate_sowing_date(fit, gdd, _CFG)

    greenup_date = pd.Timestamp("2021-01-01") + pd.Timedelta(days=round(fit.params.s) - 1)
    assert (greenup_date.date() - sowing_date).days == 9
    assert uncertainty_days >= 0.0
    assert np.isfinite(uncertainty_days)


def test_estimate_sowing_date_within_literature_window() -> None:
    """No real per-parcel sowing records exist in this repo yet (T-047 plan) --
    validated against the literature Rabi wheat sowing window instead
    (~Nov 1-30, matching `groundtruth.negatives._season_start`'s own
    "Rabi season begins ~Nov 1" convention).
    """
    true_s = float(pd.Timestamp("2019-11-20").dayofyear)
    fit = _fit_at_greenup(true_s, true_s + 40, noise_std=0.002, seed=1)
    assert fit.quality_ok is True

    gdd = _gdd_series("2019-09-01", "2019-11-20", value=10.0)
    sowing_date, _ = estimate_sowing_date(fit, gdd, _CFG)

    assert sowing_date.month == 11
    assert 1 <= sowing_date.day <= 30


def test_uncertainty_is_nontrivial_and_varies_with_fit_noise() -> None:
    clean = _fit_at_greenup(35.0, 115.0, noise_std=0.002, seed=2)
    noisy = _fit_at_greenup(35.0, 115.0, noise_std=0.05, seed=2)
    assert clean.quality_ok is True
    assert noisy.quality_ok is True
    assert noisy.s_stderr > clean.s_stderr > 0.0


def test_rejected_fit_raises() -> None:
    bad_fit = CurveFit(
        params=DoubleLogisticParams(vb=0.1, va=0.1, s=35.0, m_s=0.1, a=115.0, m_a=0.1),
        t=np.array([1.0, 2.0]),
        ndvi=np.array([0.1, 0.1]),
        r2=0.1,
        quality_ok=False,
        quality_reason="r2 below threshold",
        s_stderr=1.0,  # finite -- isolates the quality-gate raise from the s_stderr guard
    )
    gdd = _gdd_series("2023-01-01", "2023-03-01", value=10.0)
    with pytest.raises(PactError):
        estimate_sowing_date(bad_fit, gdd, _CFG)


def test_greenup_not_in_gdd_index_raises() -> None:
    fit = _fit_at_greenup(35.0, 115.0, noise_std=0.0, seed=0)
    assert fit.quality_ok is True
    gdd = _gdd_series("2023-07-01", "2023-07-10", value=10.0)  # doy ~182-191, no overlap
    with pytest.raises(MissingDataError):
        estimate_sowing_date(fit, gdd, _CFG)


def test_insufficient_gdd_lead_time_raises() -> None:
    fit = _fit_at_greenup(35.0, 115.0, noise_std=0.0, seed=0)
    assert fit.quality_ok is True
    greenup_date = pd.Timestamp("2021-01-01") + pd.Timedelta(days=round(fit.params.s) - 1)
    gdd = _gdd_series(
        (greenup_date - pd.Timedelta(days=2)).date().isoformat(),
        greenup_date.date().isoformat(),
        value=1.0,
    )
    with pytest.raises(MissingDataError):
        estimate_sowing_date(fit, gdd, _CFG)
