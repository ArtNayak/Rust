"""Tests for the B3 XGBoost baseline (`models.baselines`) — M13, T-066."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError, PactError
from pact.models.baselines import (
    bag_temporal_aggregate_features,
    evaluate_b3_xgboost,
    fit_b3_xgboost,
)
from pact.splits.regimes import Fold

_CFG = OmegaConf.create(
    {
        "seed": 42,
        "model": {
            "b3_xgboost": {
                "n_trials": 3,
                "search_space": {
                    "max_depth": [2, 3],
                    "learning_rate": [0.05, 0.3],
                    "n_estimators": [10, 30],
                    "subsample": [0.8, 1.0],
                    "colsample_bytree": [0.8, 1.0],
                    "min_child_weight": [1, 2],
                },
            }
        },
    }
)


def _bags(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows).set_index("bag_id")


def _obs_row(
    parcel_id: str, tau_gdd: float, ndvi: float, gamma0_vv_db: float, t_mean_c: float
) -> dict:
    return {
        "parcel_id": parcel_id,
        "district": "D",
        "season": 2020,
        "modality": "opt",
        "tau_gdd": tau_gdd,
        "ndvi": ndvi,
        "gamma0_vv_db": np.nan,
        "t_mean_c": np.nan,
    }


def _sar_row(parcel_id: str, tau_gdd: float, gamma0_vv_db: float) -> dict:
    return {
        "parcel_id": parcel_id,
        "district": "D",
        "season": 2020,
        "modality": "sar",
        "tau_gdd": tau_gdd,
        "ndvi": np.nan,
        "gamma0_vv_db": gamma0_vv_db,
        "t_mean_c": np.nan,
    }


def _fold(train_ids: list[str], test_ids: list[str], val_ids: list[str] | None = None) -> Fold:
    return Fold(
        regime="r2_spatial",
        fold_id=0,
        seed=42,
        train_bag_ids=train_ids,
        val_bag_ids=val_ids if val_ids is not None else [],
        test_bag_ids=test_ids,
        train_districts=["D"],
        test_districts=["D"],
        train_seasons=[2020],
        test_seasons=[2020],
        train_parcel_ids=[],
        group_assignment={},
        created_at="2026-01-01T00:00:00Z",
        config_hash="x",
        data_hash="x",
    )


_TINY_FEATURE_COLS = ("ndvi", "gamma0_vv_db", "t_mean_c")

_SEP_BAGS = _bags(
    [
        {
            "bag_id": f"b{i}",
            "parcel_ids": [f"p{i}"],
            "tau_start": 0.0,
            "tau_end": 100.0,
            "label_binary": label,
            "district": "D",
            "season": 2020,
            "state": "S",
        }
        for i, label in enumerate([True, False, True, False, True, False, True, False])
    ]
)
_SEP_OBS = pd.DataFrame(
    [
        _obs_row(f"p{i}", 50.0, ndvi, 0.0, 0.0)
        for i, ndvi in enumerate([0.2, 0.8, 0.15, 0.85, 0.25, 0.75, 0.1, 0.9])
    ]
    + [_sar_row(f"p{i}", 50.0, -12.0) for i in range(8)]
)


class TestBagTemporalAggregateFeatures:
    def test_known_input_output(self) -> None:
        bags = _bags(
            [
                {
                    "bag_id": "b0",
                    "parcel_ids": ["p0"],
                    "tau_start": 0.0,
                    "tau_end": 100.0,
                    "label_binary": True,
                    "district": "D",
                    "season": 2020,
                    "state": "S",
                }
            ]
        )
        obs = pd.DataFrame(
            [_obs_row("p0", 10.0, 0.2, 0.0, 0.0), _obs_row("p0", 20.0, 0.4, 0.0, 0.0)]
        )
        feats = bag_temporal_aggregate_features(bags, obs, feature_cols=_TINY_FEATURE_COLS)
        assert feats.loc["b0", "ndvi_mean"] == pytest.approx(0.3)
        assert feats.loc["b0", "ndvi_min"] == pytest.approx(0.2)
        assert feats.loc["b0", "ndvi_max"] == pytest.approx(0.4)
        assert feats.loc["b0", "n_obs_opt"] == 2.0
        assert feats.loc["b0", "n_obs_sar"] == 0.0

    def test_modality_absent_column_is_nan_not_fabricated(self) -> None:
        bags = _bags(
            [
                {
                    "bag_id": "b0",
                    "parcel_ids": ["p0"],
                    "tau_start": 0.0,
                    "tau_end": 100.0,
                    "label_binary": True,
                    "district": "D",
                    "season": 2020,
                    "state": "S",
                }
            ]
        )
        obs = pd.DataFrame([_sar_row("p0", 50.0, -10.0)])  # no optical row at all
        feats = bag_temporal_aggregate_features(bags, obs, feature_cols=_TINY_FEATURE_COLS)
        assert np.isnan(feats.loc["b0", "ndvi_mean"])
        assert feats.loc["b0", "gamma0_vv_db_mean"] == pytest.approx(-10.0)

    def test_raises_on_no_in_window_observation(self) -> None:
        bags = _bags(
            [
                {
                    "bag_id": "b0",
                    "parcel_ids": ["p0"],
                    "tau_start": 0.0,
                    "tau_end": 10.0,
                    "label_binary": True,
                    "district": "D",
                    "season": 2020,
                    "state": "S",
                }
            ]
        )
        obs = pd.DataFrame([_sar_row("p0", 500.0, -10.0)])
        with pytest.raises(MissingDataError, match="no_observations_in_window"):
            bag_temporal_aggregate_features(bags, obs, feature_cols=_TINY_FEATURE_COLS)

    def test_met_matched_by_district_season_not_parcel_id(self) -> None:
        """OBS-039 follow-up: `met` is stored under a synthetic district-scale
        `parcel_id` that never appears in any bag's real `parcel_ids` -- it
        must still be picked up by (district, season) + tau window, not
        excluded just because its parcel_id doesn't match."""
        bags = _bags(
            [
                {
                    "bag_id": "b0",
                    "parcel_ids": ["p0"],
                    "tau_start": 0.0,
                    "tau_end": 100.0,
                    "label_binary": True,
                    "district": "D",
                    "season": 2020,
                    "state": "S",
                }
            ]
        )
        obs = pd.DataFrame(
            [
                {
                    "parcel_id": "p0",
                    "district": "D",
                    "season": 2020,
                    "modality": "opt",
                    "tau_gdd": 50.0,
                    "t_mean_c": np.nan,
                },
                {
                    "parcel_id": "D__district_met",  # synthetic id, not in bag's parcel_ids
                    "district": "D",
                    "season": 2020,
                    "modality": "met",
                    "tau_gdd": 50.0,
                    "t_mean_c": 22.5,
                },
            ]
        )
        feats = bag_temporal_aggregate_features(bags, obs, feature_cols=("t_mean_c",))
        assert feats.loc["b0", "n_obs_met"] == 1.0
        assert feats.loc["b0", "t_mean_c_mean"] == pytest.approx(22.5)


class TestFitB3Xgboost:
    def test_raises_on_degenerate_train_labels(self) -> None:
        fold = _fold(train_ids=["b1", "b3"], test_ids=["b0"], val_ids=["b2"])  # both False
        with pytest.raises(PactError, match="degenerate_train_labels"):
            fit_b3_xgboost(_SEP_BAGS, _SEP_OBS, fold, _CFG, raw_feature_cols=_TINY_FEATURE_COLS)

    def test_raises_on_empty_val_split(self) -> None:
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=["b4"], val_ids=[])
        with pytest.raises(PactError, match="empty_val_split"):
            fit_b3_xgboost(_SEP_BAGS, _SEP_OBS, fold, _CFG, raw_feature_cols=_TINY_FEATURE_COLS)

    def test_restricted_to_train_and_val_bags_only(self) -> None:
        """LEAKAGE regression: a test-only bag with no obs at all must never
        be touched by fitting -- if it were, this would raise
        MissingDataError instead of returning cleanly."""
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=["b7"], val_ids=["b4", "b5"])
        obs_missing_b7_parcel = _SEP_OBS[_SEP_OBS["parcel_id"] != "p7"]
        fit_b3_xgboost(
            _SEP_BAGS, obs_missing_b7_parcel, fold, _CFG, raw_feature_cols=_TINY_FEATURE_COLS
        )  # must not raise


class TestEvaluateB3Xgboost:
    def test_end_to_end_emits_five_seed_rows_per_fold(self) -> None:
        fold = _fold(
            train_ids=["b0", "b1", "b2", "b3"], test_ids=["b6", "b7"], val_ids=["b4", "b5"]
        )
        results = evaluate_b3_xgboost(
            _SEP_BAGS, _SEP_OBS, [fold], _CFG, raw_feature_cols=_TINY_FEATURE_COLS
        )
        assert len(results) == 5
        assert {r.seed for r in results} == {1, 2, 3, 4, 5}
        for r in results:
            assert set(r.predictions["bag_id"]) == {"b6", "b7"}

    def test_exclude_features_and_model_name(self) -> None:
        fold = _fold(
            train_ids=["b0", "b1", "b2", "b3"], test_ids=["b6", "b7"], val_ids=["b4", "b5"]
        )
        drop = ("n_obs_sar", "n_obs_opt", "n_obs_met")
        fitted = fit_b3_xgboost(
            _SEP_BAGS, _SEP_OBS, fold, _CFG, raw_feature_cols=_TINY_FEATURE_COLS,
            exclude_features=drop,
        )  # fmt: skip
        assert not set(drop) & set(fitted.feature_cols) and fitted.feature_cols
        results = evaluate_b3_xgboost(
            _SEP_BAGS, _SEP_OBS, [fold], _CFG, raw_feature_cols=_TINY_FEATURE_COLS,
            exclude_features=drop, model_name="sc_x",
        )  # fmt: skip
        assert {r.model for r in results} == {"sc_x"}

    def test_predictions_carry_c12_columns(self) -> None:
        fold = _fold(
            train_ids=["b0", "b1", "b2", "b3"], test_ids=["b6", "b7"], val_ids=["b4", "b5"]
        )
        results = evaluate_b3_xgboost(
            _SEP_BAGS, _SEP_OBS, [fold], _CFG, raw_feature_cols=_TINY_FEATURE_COLS
        )
        assert set(results[0].predictions.columns) == {"bag_id", "y_true", "y_pred", "block_id"}
