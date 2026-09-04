"""Unit tests for `pact.phenology.curvefit` — T-046 (M09, ADR-0007/ADR-0025)."""

from __future__ import annotations

import numpy as np
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import PactError
from pact.phenology.curvefit import (
    CurveFit,
    DoubleLogisticParams,
    extract_phenophases,
    fit_double_logistic,
)

_CFG = OmegaConf.create({"phenology": {"min_r2": 0.7}})


def _dl(
    t: np.ndarray, vb: float, va: float, s: float, m_s: float, a: float, m_a: float
) -> np.ndarray:
    sig = lambda x: 1.0 / (1.0 + np.exp(-x))  # noqa: E731
    return vb + va * (sig(m_s * (t - s)) - sig(m_a * (t - a)))


_TRUE = dict(vb=0.15, va=0.55, s=35.0, m_s=0.12, a=115.0, m_a=0.12)


def test_recovers_known_params_with_noise() -> None:
    t = np.linspace(1, 150, 40)
    rng = np.random.default_rng(0)
    ndvi = _dl(t, **_TRUE) + rng.normal(0, 0.01, size=t.shape)

    fit = fit_double_logistic(t, ndvi, _CFG)

    assert fit.quality_ok is True
    assert fit.r2 > 0.95
    assert fit.params.vb == pytest.approx(_TRUE["vb"], abs=0.03)
    assert fit.params.va == pytest.approx(_TRUE["va"], abs=0.05)
    assert fit.params.s == pytest.approx(_TRUE["s"], abs=2.0)
    assert fit.params.a == pytest.approx(_TRUE["a"], abs=2.0)


def test_r2_one_for_noiseless_fit() -> None:
    t = np.linspace(1, 150, 40)
    ndvi = _dl(t, **_TRUE)

    fit = fit_double_logistic(t, ndvi, _CFG)

    assert fit.quality_ok is True
    assert fit.r2 == pytest.approx(1.0, abs=1e-4)


def test_bad_series_rejected_by_gate() -> None:
    t = np.linspace(1, 150, 40)
    rng = np.random.default_rng(1)
    # Pure noise around a constant -- no phenological shape to recover.
    ndvi = 0.3 + rng.normal(0, 0.2, size=t.shape)

    fit = fit_double_logistic(t, ndvi, _CFG)

    assert fit.quality_ok is False
    assert fit.quality_reason is not None


def test_insufficient_observations_raises() -> None:
    with pytest.raises(PactError):
        fit_double_logistic(np.array([1.0]), np.array([0.3]), _CFG)


def test_extract_phenophases_raises_on_rejected_fit() -> None:
    bad_fit = CurveFit(
        params=DoubleLogisticParams(vb=0.1, va=0.1, s=10.0, m_s=0.1, a=20.0, m_a=0.1),
        t=np.array([1.0, 2.0]),
        ndvi=np.array([0.1, 0.1]),
        r2=0.1,
        quality_ok=False,
        quality_reason="r2 below threshold",
    )
    with pytest.raises(PactError):
        extract_phenophases(bad_fit)


def test_extract_phenophases_recovers_known_dates() -> None:
    t = np.linspace(1, 150, 40)
    ndvi = _dl(t, **_TRUE)
    fit = fit_double_logistic(t, ndvi, _CFG)

    phen = extract_phenophases(fit)

    assert phen.greenup == pytest.approx(_TRUE["s"], abs=0.5)
    assert phen.senescence == pytest.approx(_TRUE["a"], abs=0.5)
    assert fit.params.s < phen.peak < fit.params.a


def test_peak_between_greenup_and_senescence() -> None:
    t = np.linspace(1, 150, 40)
    rng = np.random.default_rng(2)
    ndvi = _dl(t, **_TRUE) + rng.normal(0, 0.01, size=t.shape)
    fit = fit_double_logistic(t, ndvi, _CFG)

    phen = extract_phenophases(fit)

    assert phen.greenup < phen.peak < phen.senescence
