"""Unit tests for `pact.phenology.sowing` — T-047 (M09, ADR-0007).

Convention (T-113): `fit.t` is **days since `gdd`'s first date** — a monotonic
within-season axis, so `fit.params.s` is a direct integer offset into `gdd`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError, PactError
from pact.phenology.curvefit import CurveFit, DoubleLogisticParams, fit_double_logistic
from pact.phenology.sowing import estimate_sowing_date

_CFG = OmegaConf.create({"phenology": {"min_r2": 0.5, "emergence_gdd_requirement": 130.0}})
_ORIGIN = pd.Timestamp("2021-11-01")  # gdd time origin for every fixture here


def _sig(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _dl(
    t: np.ndarray, vb: float, va: float, s: float, m_s: float, a: float, m_a: float
) -> np.ndarray:
    return vb + va * (_sig(m_s * (t - s)) - _sig(m_a * (t - a)))


def _gdd_from_origin(n_days: int, value: float) -> xr.DataArray:
    times = pd.date_range(_ORIGIN, periods=n_days, freq="D")
    return xr.DataArray(np.full(n_days, value), dims="time", coords={"time": times})


def _fit_at_greenup(
    greenup_offset: float, senescence_offset: float, *, noise_std: float, seed: int
) -> CurveFit:
    """Fit a synthetic double-logistic whose green-up is `greenup_offset` days
    after `_ORIGIN` — i.e. `fit.params.s ≈ greenup_offset`."""
    t = np.linspace(greenup_offset - 45, senescence_offset + 15, 40)
    rng = np.random.default_rng(seed)
    ndvi = _dl(t, 0.15, 0.55, greenup_offset, 0.12, senescence_offset, 0.12) + rng.normal(
        0, noise_std, t.shape
    )
    return fit_double_logistic(t, ndvi, _CFG)


def test_estimate_sowing_date_recovers_known_offset() -> None:
    """Constant 15 GDD/day: reaching 130 GDD takes exactly ceil(130/15) = 9 days."""
    fit = _fit_at_greenup(70.0, 130.0, noise_std=0.0, seed=0)
    assert fit.quality_ok is True

    gdd = _gdd_from_origin(200, value=15.0)
    sowing_date, uncertainty_days = estimate_sowing_date(fit, gdd, _CFG)

    greenup_date = _ORIGIN + pd.Timedelta(days=round(fit.params.s))
    assert (greenup_date.date() - sowing_date).days == 9
    assert np.isfinite(uncertainty_days) and uncertainty_days >= 0.0


def test_estimate_sowing_date_within_literature_window() -> None:
    """No real per-parcel sowing records exist yet (T-047 plan) — validated against
    the literature Rabi wheat sowing window (~Nov 1-30) with a green-up ~25 days
    after a Nov-1 origin and realistic winter GDD.
    """
    fit = _fit_at_greenup(25.0, 90.0, noise_std=0.002, seed=1)
    assert fit.quality_ok is True

    gdd = _gdd_from_origin(120, value=6.0)  # ~6 GDD/day → ~22 d back to reach 130
    sowing_date, _ = estimate_sowing_date(fit, gdd, _CFG)

    assert sowing_date.month == 11
    assert 1 <= sowing_date.day <= 30


def test_uncertainty_is_nontrivial_and_varies_with_fit_noise() -> None:
    clean = _fit_at_greenup(50.0, 130.0, noise_std=0.002, seed=2)
    noisy = _fit_at_greenup(50.0, 130.0, noise_std=0.05, seed=2)
    assert clean.quality_ok is True
    assert noisy.quality_ok is True
    assert noisy.s_stderr > clean.s_stderr > 0.0


def test_rejected_fit_raises() -> None:
    bad_fit = CurveFit(
        params=DoubleLogisticParams(vb=0.1, va=0.1, s=50.0, m_s=0.1, a=120.0, m_a=0.1),
        t=np.array([1.0, 2.0]),
        ndvi=np.array([0.1, 0.1]),
        r2=0.1,
        quality_ok=False,
        quality_reason="r2 below threshold",
        s_stderr=1.0,  # finite — isolates the quality-gate raise from the s_stderr guard
    )
    with pytest.raises(PactError):
        estimate_sowing_date(bad_fit, _gdd_from_origin(120, value=10.0), _CFG)


def test_greenup_offset_out_of_gdd_range_raises() -> None:
    fit = _fit_at_greenup(50.0, 130.0, noise_std=0.0, seed=0)
    assert fit.quality_ok is True
    with pytest.raises(MissingDataError):
        estimate_sowing_date(fit, _gdd_from_origin(20, value=10.0), _CFG)  # green-up ~day 50 > 19


def test_insufficient_gdd_lead_time_raises() -> None:
    fit = _fit_at_greenup(3.0, 90.0, noise_std=0.0, seed=0)  # green-up ~day 3, ~3 d of history
    assert fit.quality_ok is True
    with pytest.raises(MissingDataError):
        estimate_sowing_date(fit, _gdd_from_origin(120, value=1.0), _CFG)
