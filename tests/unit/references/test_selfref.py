"""Unit tests for `pact.references.selfref` — T-052 (M10, ADR-0013)."""

from __future__ import annotations

import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError
from pact.references.selfref import fit_early_trajectory, self_residual


def _obs(tau: list[float], ndvi: list[float]) -> pd.DataFrame:
    return pd.DataFrame({"tau_gdd": tau, "ndvi": ndvi})


def test_self_residual_zero_when_parcel_follows_own_trajectory() -> None:
    # perfectly linear from sowing through late-window -- fit on the early
    # part, residual checked over the WHOLE series (early + late).
    tau = list(range(0, 700, 50))
    ndvi = [0.2 + 0.001 * t for t in tau]
    obs = _obs(tau, ndvi)

    fit = fit_early_trajectory(obs, tau_cutoff=150.0)
    resid = self_residual(obs, fit)

    assert resid["ndvi"].abs().max() == pytest.approx(0.0, abs=1e-9)


def test_self_residual_nonzero_on_deviation() -> None:
    tau = list(range(0, 700, 50))
    ndvi = [0.2 + 0.001 * t for t in tau]
    ndvi[-1] = 0.05  # late-window symptom drop, well off the healthy line
    obs = _obs(tau, ndvi)

    fit = fit_early_trajectory(obs, tau_cutoff=150.0)
    resid = self_residual(obs, fit)

    assert resid["ndvi"].iloc[-1] < -0.1


def test_fit_early_trajectory_uses_only_early_window_rows() -> None:
    # early window is a flat line; a late-window outlier would drag a
    # whole-series fit's slope away from 0 if it were (wrongly) included.
    tau = [0.0, 50.0, 100.0, 150.0, 600.0]
    ndvi = [0.3, 0.3, 0.3, 0.3, 0.9]
    obs = _obs(tau, ndvi)

    fit = fit_early_trajectory(obs, tau_cutoff=150.0)

    assert fit.slopes["ndvi"] == pytest.approx(0.0, abs=1e-9)
    assert fit.intercepts["ndvi"] == pytest.approx(0.3, abs=1e-9)


def test_fit_early_trajectory_raises_on_insufficient_early_rows() -> None:
    obs = _obs([0.0, 600.0], [0.3, 0.9])  # only 1 row with tau_gdd <= 150

    with pytest.raises(MissingDataError):
        fit_early_trajectory(obs, tau_cutoff=150.0)


def test_tau_cutoff_is_config_driven() -> None:
    cfg = OmegaConf.create({"references": {"self_ref_tau_cutoff_gdd": 50.0}})
    tau = [0.0, 50.0, 100.0, 150.0]
    ndvi = [0.3, 0.3, 0.4, 0.5]
    obs = _obs(tau, ndvi)

    fit_default = fit_early_trajectory(obs, tau_cutoff=150.0)
    fit_from_cfg = fit_early_trajectory(obs, tau_cutoff=cfg.references.self_ref_tau_cutoff_gdd)

    # a smaller config-driven cutoff includes fewer rows, changing the fit --
    # proves tau_cutoff isn't a hardcoded literal ignored by the caller.
    assert fit_from_cfg.slopes["ndvi"] != fit_default.slopes["ndvi"]
    assert fit_from_cfg.tau_cutoff == 50.0
