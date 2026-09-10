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
    sowing_date_plausible,
)

_CFG = OmegaConf.create(
    {
        "phenology": {"min_r2": 0.7, "emergence_gdd_requirement": 130.0},
        "paths": {"root": "."},
    }
)


# gdd origin below is 2021-01-01, so the anchor tests use season=2020 (Rabi
# 2020-21): a green-up in Jan/Feb 2021 back-projects to a sowing date in the
# [2020-10-01, 2021-01-31] window. `_anchor_cfg` carries phenology.sowing_window
# so the T-114 agronomic gate is exercised.
def _anchor_cfg(tmp_path, **phenology) -> OmegaConf:
    base = {"min_r2": 0.7, "emergence_gdd_requirement": 130.0}
    base.update(phenology)
    base["sowing_window"] = {"start": "10-01", "end": "01-31"}
    return OmegaConf.create({"phenology": base, "paths": {"root": str(tmp_path)}})


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _double_logistic(
    t: np.ndarray, vb: float, va: float, s: float, m_s: float, a: float, m_a: float
) -> np.ndarray:
    return vb + va * (_sigmoid(m_s * (t - s)) - _sigmoid(m_a * (t - a)))


def _good_curve(t: np.ndarray) -> np.ndarray:
    # greenup at t=25, senescence t=250 -- clean, high-r2 shape. With the
    # 2021-01-01 gdd origin this back-projects to a mid-Jan 2021 sowing date,
    # comfortably inside the Rabi 2020-21 window used by the anchor tests.
    return _double_logistic(t, 0.1, 0.6, 25.0, 0.3, 250.0, 0.3)


def _gdd_series(start: str, end: str, value: float) -> xr.DataArray:
    times = pd.date_range(start, end, freq="D")
    return xr.DataArray(np.full(len(times), value), dims="time", coords={"time": times})


def _vh_series(t: np.ndarray, values: np.ndarray, year: int = 2021) -> pd.DataFrame:
    origin = pd.Timestamp(f"{year}-01-01")
    times = origin + pd.to_timedelta(t - 1, unit="D")
    return pd.DataFrame({"acquisition_time": times, "gamma0_vh_db": values})


# gdd origin = 2021-01-01, so days-since-origin ≈ the abstract `t` fixtures use.
_GDD = _gdd_series("2021-01-01", "2021-12-01", value=10.0)


# --- sar_phenology --------------------------------------------------------


def test_sar_phenology_returns_fit_on_good_curve() -> None:
    t = np.linspace(1, 300, 60)
    vh = _good_curve(t)
    fit = sar_phenology(_vh_series(t, vh), _GDD, _CFG)
    assert fit is not None
    assert fit.quality_ok


def test_sar_phenology_none_on_insufficient_points() -> None:
    t = np.array([10.0])
    vh = np.array([-12.0])
    assert sar_phenology(_vh_series(t, vh), _GDD, _CFG) is None


def test_sar_phenology_none_on_bad_fit() -> None:
    rng = np.random.default_rng(0)
    t = np.linspace(1, 300, 60)
    vh = rng.normal(0, 1, size=t.shape)  # pure noise, no phenological shape
    assert sar_phenology(_vh_series(t, vh), _GDD, _CFG) is None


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


# --- ADR-0025 2nd amendment (T-120): per-fold train restriction --------------


def _anchored(rows: list[tuple[str, str, int, date, str]]) -> pd.DataFrame:
    """`(parcel_id, district, season, sowing_date_est, anchor_method)` rows."""
    return pd.DataFrame(
        rows, columns=["parcel_id", "district", "season", "sowing_date_est", "anchor_method"]
    )


def test_district_modal_sowing_train_restricted() -> None:
    # 2 train + 2 val/test parcels in the same cell, different sowing dates.
    parcels = _anchored(
        [
            ("p_tr0", "Dharwad", 2020, date(2020, 11, 5), "optical_fit"),
            ("p_tr1", "Dharwad", 2020, date(2020, 11, 5), "sar_fit"),
            ("p_te0", "Dharwad", 2020, date(2020, 12, 20), "optical_fit"),
            ("p_te1", "Dharwad", 2020, date(2020, 12, 20), "optical_fit"),
        ]
    )
    train = {"p_tr0", "p_tr1"}
    # modal uses train parcels only -> Nov 5, never the Dec 20 test date
    assert district_modal_sowing(
        "Dharwad", 2020, _CFG, parcels=parcels, train_parcel_ids=train
    ) == date(2020, 11, 5)
    # move a *test* parcel's fit: modal unchanged
    parcels.loc[parcels["parcel_id"] == "p_te0", "sowing_date_est"] = date(2020, 10, 1)
    assert district_modal_sowing(
        "Dharwad", 2020, _CFG, parcels=parcels, train_parcel_ids=train
    ) == date(2020, 11, 5)
    # move a *train* parcel's fit: modal follows
    tr = parcels["parcel_id"].isin(["p_tr0", "p_tr1"])
    parcels.loc[tr, "sowing_date_est"] = date(2020, 11, 20)
    assert district_modal_sowing(
        "Dharwad", 2020, _CFG, parcels=parcels, train_parcel_ids=train
    ) == date(2020, 11, 20)


def test_district_modal_sowing_region_bounded_fallback() -> None:
    # Dharwad held out entirely (no train parcel there). Same-season train
    # parcels exist in Gadag (same region) and Ambala (different region).
    parcels = _anchored(
        [
            ("p_te", "Dharwad", 2020, date(2020, 12, 1), "optical_fit"),  # held out
            ("p_gd0", "Gadag", 2020, date(2020, 11, 7), "optical_fit"),  # same region
            ("p_gd1", "Gadag", 2020, date(2020, 11, 7), "sar_fit"),
            ("p_am", "Ambala", 2020, date(2020, 12, 25), "optical_fit"),  # other region
        ]
    )
    train = {"p_gd0", "p_gd1", "p_am"}
    rg = {"Dharwad": "brown_rust_belt", "Gadag": "brown_rust_belt", "Ambala": "nw_plains"}
    # falls back to same-season same-region (Gadag) -> Nov 7, never Ambala's Dec 25
    assert district_modal_sowing(
        "Dharwad", 2020, _CFG, parcels=parcels, train_parcel_ids=train, region_groups=rg
    ) == date(2020, 11, 7)


def test_district_modal_sowing_empty_fallback_raises() -> None:
    # only train fit in season 2020 is Ambala (a different region)
    parcels = _anchored([("p_am", "Ambala", 2020, date(2020, 12, 25), "optical_fit")])
    rg = {"Dharwad": "brown_rust_belt", "Ambala": "nw_plains"}
    with pytest.raises(MissingDataError):
        district_modal_sowing(
            "Dharwad", 2020, _CFG, parcels=parcels, train_parcel_ids={"p_am"}, region_groups=rg
        )


# --- anchor_with_fallback --------------------------------------------------


def test_anchor_with_fallback_uses_optical_when_good(tmp_path) -> None:
    cfg = _anchor_cfg(tmp_path)
    t_ndvi = np.linspace(1, 300, 60)
    ndvi = _good_curve(t_ndvi)
    gdd = _gdd_series("2021-01-01", "2021-12-01", value=10.0)  # >=130 GDD well before t=25
    sowing_date, uncertainty, flag = anchor_with_fallback(
        t_ndvi, ndvi, gdd, _vh_series(t_ndvi, ndvi), "Ambala", 2020, cfg
    )
    assert flag == QualityFlag.CLEAN
    assert isinstance(sowing_date, date)
    assert np.isfinite(uncertainty)


def test_anchor_with_fallback_falls_to_sar_when_optical_bad(tmp_path) -> None:
    cfg = _anchor_cfg(tmp_path)
    rng = np.random.default_rng(1)
    t = np.linspace(1, 300, 60)
    bad_ndvi = rng.normal(0, 1, size=t.shape)  # optical: pure noise, gate rejects
    good_vh = _good_curve(t)  # SAR: clean curve
    gdd = _gdd_series("2021-01-01", "2021-12-01", value=10.0)
    sowing_date, uncertainty, flag = anchor_with_fallback(
        t, bad_ndvi, gdd, _vh_series(t, good_vh), "Ambala", 2020, cfg
    )
    assert flag == QualityFlag.PARTIAL
    assert isinstance(sowing_date, date)
    assert np.isfinite(uncertainty)


def test_anchor_with_fallback_falls_to_district_modal_when_both_bad(tmp_path) -> None:
    cfg = _anchor_cfg(tmp_path)
    parcels_dir = tmp_path / "data" / "processed" / "parcels"
    parcels_dir.mkdir(parents=True)
    df = pd.DataFrame(
        {
            "district": ["Ambala"],
            "season": [2020],
            "sowing_date_est": [date(2020, 11, 5)],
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
        t, bad_ndvi, gdd, _vh_series(t, bad_vh), "Ambala", 2020, cfg
    )
    assert flag == QualityFlag.FALLBACK
    assert sowing_date == date(2020, 11, 5)
    assert np.isnan(uncertainty)


def test_anchor_with_fallback_min_obs_guard_skips_optical(tmp_path) -> None:
    # A short but S-shaped NDVI series could pass the fit-quality gate on an
    # underdetermined fit; the min_optical_obs_for_fit floor must route it to
    # SAR instead (T-113 — Sirsa/2023 corrupt-tile parcels).
    cfg = _anchor_cfg(tmp_path, min_optical_obs_for_fit=5)
    t_few = np.linspace(1, 300, 4)  # 4 < 5 → optical rung skipped
    ndvi_few = _good_curve(t_few)
    t_full = np.linspace(1, 300, 60)
    gdd = _gdd_series("2021-01-01", "2021-12-01", value=10.0)
    _, _, flag = anchor_with_fallback(
        t_few, ndvi_few, gdd, _vh_series(t_full, _good_curve(t_full)), "Ambala", 2020, cfg
    )
    assert flag == QualityFlag.PARTIAL  # SAR, not a spurious CLEAN from 4 points


# --- sowing_date_plausible / agronomic window gate (T-114) ----------------


def test_sowing_date_plausible_window_bounds() -> None:
    cfg = OmegaConf.create({"phenology": {"sowing_window": {"start": "10-01", "end": "01-31"}}})
    # Rabi 2020-21: window is 2020-10-01 .. 2021-01-31 (straddles new year).
    assert sowing_date_plausible(date(2020, 11, 15), 2020, cfg)
    assert sowing_date_plausible(date(2021, 1, 31), 2020, cfg)  # inclusive end
    assert sowing_date_plausible(date(2020, 10, 1), 2020, cfg)  # inclusive start
    assert not sowing_date_plausible(date(2021, 3, 15), 2020, cfg)  # mis-fit plateau
    assert not sowing_date_plausible(date(2020, 9, 20), 2020, cfg)  # before window
    # gate disabled when unconfigured
    assert sowing_date_plausible(date(2021, 3, 15), 2020, OmegaConf.create({"phenology": {}}))


def test_anchor_with_fallback_rejects_agronomically_implausible_optical_fit(tmp_path) -> None:
    # A structurally-valid double-logistic (passes m_s/m_a/s<a/va/R² gate) whose
    # green-up is so late the back-projected sowing date lands in May must NOT
    # be recorded as CLEAN — it routes to the SAR rung (T-114). Without the
    # window check this returns CLEAN with a fabricated May sowing date.
    cfg = _anchor_cfg(tmp_path)
    t = np.linspace(1, 300, 60)
    implausible_ndvi = _double_logistic(t, 0.1, 0.6, 130.0, 0.3, 280.0, 0.3)  # green-up ~May
    good_vh = _good_curve(t)  # SAR: clean, plausible mid-Jan curve
    gdd = _gdd_series("2021-01-01", "2021-12-01", value=10.0)
    sowing_date, _, flag = anchor_with_fallback(
        t, implausible_ndvi, gdd, _vh_series(t, good_vh), "Ambala", 2020, cfg
    )
    assert flag == QualityFlag.PARTIAL
    assert sowing_date_plausible(sowing_date, 2020, cfg)


def test_district_modal_sowing_ignores_implausible_dates(tmp_path) -> None:
    # Two implausible-date rows would be the raw mode; the agronomic filter
    # must drop them so the modal comes from the single valid anchor (T-114).
    cfg = _anchor_cfg(tmp_path)
    parcels_dir = tmp_path / "data" / "processed" / "parcels"
    parcels_dir.mkdir(parents=True)
    df = pd.DataFrame(
        {
            "district": ["Ambala", "Ambala", "Ambala"],
            "season": [2020, 2020, 2020],
            "sowing_date_est": [date(2021, 3, 15), date(2021, 3, 15), date(2020, 11, 20)],
            "anchor_method": ["optical_fit", "optical_fit", "optical_fit"],
        }
    )
    df.to_parquet(parcels_dir / "parcels.parquet")
    assert district_modal_sowing("Ambala", 2020, cfg) == date(2020, 11, 20)


def test_quality_flag_values_match_contract_encoding() -> None:
    # C-05 quality_flag / C-06 anchor_quality: 0 clean, 1 partial, 2 fallback.
    assert int(QualityFlag.CLEAN) == 0
    assert int(QualityFlag.PARTIAL) == 1
    assert int(QualityFlag.FALLBACK) == 2
