"""Unit tests for `pact.phenology.fallback` — T-049 (M09, ADR-0025)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError
from pact.core.types import QualityFlag
from pact.phenology.fallback import (
    anchor_with_fallback,
    district_modal_sowing,
    sar_phenology,
)

_CFG = OmegaConf.create(
    {
        "phenology": {"min_r2": 0.7, "emergence_gdd_requirement": 130.0},
        "paths": {"root": "."},
    }
)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _double_logistic(
    t: np.ndarray, vb: float, va: float, s: float, m_s: float, a: float, m_a: float
) -> np.ndarray:
    return vb + va * (_sigmoid(m_s * (t - s)) - _sigmoid(m_a * (t - a)))


def _good_curve(t: np.ndarray) -> np.ndarray:
    # greenup day-of-year=40, senescence=250 -- clean, high-r2 shape.
    return _double_logistic(t, 0.1, 0.6, 40.0, 0.3, 250.0, 0.3)


def _gdd_series(start: str, end: str, value: float) -> xr.DataArray:
    times = pd.date_range(start, end, freq="D")
    return xr.DataArray(np.full(len(times), value), dims="time", coords={"time": times})


def _vh_series(t: np.ndarray, values: np.ndarray, year: int = 2021) -> pd.DataFrame:
    origin = pd.Timestamp(f"{year}-01-01")
    times = origin + pd.to_timedelta(t - 1, unit="D")
    return pd.DataFrame({"acquisition_time": times, "gamma0_vh_db": values})


# --- sar_phenology --------------------------------------------------------


def test_sar_phenology_returns_fit_on_good_curve() -> None:
    t = np.linspace(1, 300, 60)
    vh = _good_curve(t)
    fit = sar_phenology(_vh_series(t, vh), _CFG)
    assert fit is not None
    assert fit.quality_ok


def test_sar_phenology_none_on_insufficient_points() -> None:
    t = np.array([10.0])
    vh = np.array([-12.0])
    assert sar_phenology(_vh_series(t, vh), _CFG) is None


def test_sar_phenology_none_on_bad_fit() -> None:
    rng = np.random.default_rng(0)
    t = np.linspace(1, 300, 60)
    vh = rng.normal(0, 1, size=t.shape)  # pure noise, no phenological shape
    assert sar_phenology(_vh_series(t, vh), _CFG) is None


# --- district_modal_sowing -------------------------------------------------


def test_district_modal_sowing_returns_mode(tmp_path) -> None:
    cfg = OmegaConf.create({"paths": {"root": str(tmp_path)}})
    parcels_dir = tmp_path / "data" / "processed" / "parcels"
    parcels_dir.mkdir(parents=True)
    df = pd.DataFrame(
        {
            "district": ["Ambala", "Ambala", "Ambala", "Sirsa"],
            "season": [2021, 2021, 2021, 2021],
            "sowing_date_est": [
                date(2021, 11, 5),
                date(2021, 11, 5),
                date(2021, 11, 10),
                date(2021, 11, 1),
            ],
            "anchor_method": ["optical_fit", "sar_fit", "optical_fit", "optical_fit"],
        }
    )
    df.to_parquet(parcels_dir / "parcels.parquet")

    assert district_modal_sowing("Ambala", 2021, cfg) == date(2021, 11, 5)


def test_district_modal_sowing_raises_when_missing(tmp_path) -> None:
    cfg = OmegaConf.create({"paths": {"root": str(tmp_path)}})
    with pytest.raises(MissingDataError):
        district_modal_sowing("Ambala", 2021, cfg)


def test_district_modal_sowing_raises_when_no_match(tmp_path) -> None:
    cfg = OmegaConf.create({"paths": {"root": str(tmp_path)}})
    parcels_dir = tmp_path / "data" / "processed" / "parcels"
    parcels_dir.mkdir(parents=True)
    df = pd.DataFrame(
        {
            "district": ["Ambala"],
            "season": [2021],
            "sowing_date_est": [date(2021, 11, 5)],
            "anchor_method": ["district_modal"],  # excluded: modal-of-modal
        }
    )
    df.to_parquet(parcels_dir / "parcels.parquet")
    with pytest.raises(MissingDataError):
        district_modal_sowing("Ambala", 2021, cfg)


# --- anchor_with_fallback --------------------------------------------------


def test_anchor_with_fallback_uses_optical_when_good(tmp_path) -> None:
    cfg = OmegaConf.create(
        {
            "phenology": {"min_r2": 0.7, "emergence_gdd_requirement": 130.0},
            "paths": {"root": str(tmp_path)},
        }
    )
    t_ndvi = np.linspace(1, 300, 60)
    ndvi = _good_curve(t_ndvi)
    gdd = _gdd_series("2021-01-01", "2021-12-01", value=10.0)  # >=130 GDD well before doy=40
    sowing_date, uncertainty, flag = anchor_with_fallback(
        t_ndvi, ndvi, gdd, _vh_series(t_ndvi, ndvi), "Ambala", 2021, cfg
    )
    assert flag == QualityFlag.CLEAN
    assert isinstance(sowing_date, date)
    assert np.isfinite(uncertainty)


def test_anchor_with_fallback_falls_to_sar_when_optical_bad(tmp_path) -> None:
    cfg = OmegaConf.create(
        {
            "phenology": {"min_r2": 0.7, "emergence_gdd_requirement": 130.0},
            "paths": {"root": str(tmp_path)},
        }
    )
    rng = np.random.default_rng(1)
    t = np.linspace(1, 300, 60)
    bad_ndvi = rng.normal(0, 1, size=t.shape)  # optical: pure noise, gate rejects
    good_vh = _good_curve(t)  # SAR: clean curve
    gdd = _gdd_series("2021-01-01", "2021-12-01", value=10.0)
    sowing_date, uncertainty, flag = anchor_with_fallback(
        t, bad_ndvi, gdd, _vh_series(t, good_vh), "Ambala", 2021, cfg
    )
    assert flag == QualityFlag.PARTIAL
    assert isinstance(sowing_date, date)
    assert np.isfinite(uncertainty)


def test_anchor_with_fallback_falls_to_district_modal_when_both_bad(tmp_path) -> None:
    cfg = OmegaConf.create(
        {
            "phenology": {"min_r2": 0.7, "emergence_gdd_requirement": 130.0},
            "paths": {"root": str(tmp_path)},
        }
    )
    parcels_dir = tmp_path / "data" / "processed" / "parcels"
    parcels_dir.mkdir(parents=True)
    df = pd.DataFrame(
        {
            "district": ["Ambala"],
            "season": [2021],
            "sowing_date_est": [date(2021, 11, 5)],
            "anchor_method": ["optical_fit"],
        }
    )
    df.to_parquet(parcels_dir / "parcels.parquet")

    rng = np.random.default_rng(2)
    t = np.linspace(1, 300, 60)
    bad_ndvi = rng.normal(0, 1, size=t.shape)
    bad_vh = rng.normal(0, 1, size=t.shape)
    gdd = _gdd_series("2021-01-01", "2021-12-01", value=10.0)
    sowing_date, uncertainty, flag = anchor_with_fallback(
        t, bad_ndvi, gdd, _vh_series(t, bad_vh), "Ambala", 2021, cfg
    )
    assert flag == QualityFlag.FALLBACK
    assert sowing_date == date(2021, 11, 5)
    assert np.isnan(uncertainty)


def test_quality_flag_values_match_contract_encoding() -> None:
    # C-05 quality_flag / C-06 anchor_quality: 0 clean, 1 partial, 2 fallback.
    assert int(QualityFlag.CLEAN) == 0
    assert int(QualityFlag.PARTIAL) == 1
    assert int(QualityFlag.FALLBACK) == 2
