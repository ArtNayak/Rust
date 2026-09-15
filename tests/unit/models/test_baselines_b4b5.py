"""Tests for the B4/B5 deep baselines (`models.baselines`) — M13, T-067."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError, PactError
from pact.models.baselines import (
    evaluate_b4_cnn,
    evaluate_b5_lstm,
    fit_b4_cnn,
    fit_b5_lstm,
    resample_bag_series,
)
from pact.splits.regimes import Fold

_TINY_FEATURE_COLS = ("ndvi", "gamma0_vv_db")

_CFG = OmegaConf.create(
    {
        "seed": 42,
        "splits": {"normalize": {"method": "robust"}},
        "model": {
            "b4_cnn1d": {"hidden_channels": 4, "kernel_size": 3, "epochs": 5, "lr": 0.05},
            "b5_lstm": {"hidden_size": 4, "num_layers": 1, "epochs": 5, "lr": 0.05},
        },
    }
)


def _bags(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows).set_index("bag_id")


def _fold(train_ids: list[str], test_ids: list[str]) -> Fold:
    return Fold(
        regime="r2_spatial",
        fold_id=0,
        seed=42,
        train_bag_ids=train_ids,
        val_bag_ids=[],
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


def _bag_row(bag_id: str, parcel_id: str, label: bool) -> dict:
    return {
        "bag_id": bag_id,
        "parcel_ids": [parcel_id],
        "tau_start": 0.0,
        "tau_end": 20.0,
        "label_binary": label,
        "district": "D",
        "season": 2020,
        "state": "S",
    }


def _obs_rows(
    parcel_id: str, ndvi_at: dict[float, float], gamma_at: dict[float, float]
) -> list[dict]:
    rows = []
    for tau, ndvi in ndvi_at.items():
        rows.append(
            {
                "parcel_id": parcel_id,
                "district": "D",
                "season": 2020,
                "modality": "opt",
                "tau_gdd": tau,
                "ndvi": ndvi,
                "gamma0_vv_db": np.nan,
            }
        )
    for tau, gamma in gamma_at.items():
        rows.append(
            {
                "parcel_id": parcel_id,
                "district": "D",
                "season": 2020,
                "modality": "sar",
                "tau_gdd": tau,
                "ndvi": np.nan,
                "gamma0_vv_db": gamma,
            }
        )
    return rows


_SEP_BAGS = _bags(
    [
        _bag_row(f"b{i}", f"p{i}", label)
        for i, label in enumerate([True, False, True, False, True, False])
    ]
)
_SEP_OBS = pd.DataFrame(
    [
        row
        for i, ndvi in enumerate([0.1, 0.9, 0.15, 0.85, 0.2, 0.8])
        for row in _obs_rows(f"p{i}", {0.0: ndvi, 20.0: ndvi}, {0.0: -12.0, 20.0: -12.0})
    ]
)


class TestResampleBagSeries:
    def test_known_input_output_linear_interpolation(self) -> None:
        bags = _bags([_bag_row("b0", "p0", True)])
        obs = pd.DataFrame(_obs_rows("p0", {0.0: 0.0, 20.0: 2.0}, {0.0: -10.0, 20.0: -10.0}))
        series = resample_bag_series(bags, obs, feature_cols=_TINY_FEATURE_COLS, grid_step_gdd=5.0)
        arr = series["b0"]
        assert arr.shape == (5, 2)  # T = 20/5 + 1 = 5
        # ndvi column linearly interpolated from 0.0 at tau=0 to 2.0 at tau=20
        np.testing.assert_allclose(arr[:, 0], [0.0, 0.5, 1.0, 1.5, 2.0])

    def test_edge_constant_extrapolation(self) -> None:
        bags = _bags([_bag_row("b0", "p0", True)])
        # only one real observation, mid-window -- everything else must hold
        obs = pd.DataFrame(_obs_rows("p0", {10.0: 5.0}, {10.0: -10.0}))
        series = resample_bag_series(bags, obs, feature_cols=_TINY_FEATURE_COLS, grid_step_gdd=5.0)
        arr = series["b0"]
        assert np.all(arr[:, 0] == 5.0)  # held constant at the single real value everywhere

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
        obs = pd.DataFrame(_obs_rows("p0", {}, {500.0: -10.0}))
        with pytest.raises(MissingDataError, match="no_observations_in_window"):
            resample_bag_series(bags, obs, feature_cols=_TINY_FEATURE_COLS, grid_step_gdd=5.0)

    def test_raises_on_column_with_zero_real_values(self) -> None:
        bags = _bags([_bag_row("b0", "p0", True)])
        obs = pd.DataFrame(_obs_rows("p0", {}, {0.0: -10.0, 20.0: -10.0}))  # no ndvi at all
        with pytest.raises(MissingDataError, match="no_observations_for_column"):
            resample_bag_series(bags, obs, feature_cols=_TINY_FEATURE_COLS, grid_step_gdd=5.0)

    def test_nan_permitted_column_zero_filled_not_raised(self) -> None:
        """C-05 documents `dpsvi` (a zero-denominator index) as legitimately
        NaN. A bag with zero real `dpsvi` values must be zero-filled, not
        raised on -- unlike an ordinary column (test above)."""
        bags = _bags([_bag_row("b0", "p0", True)])
        obs = pd.DataFrame(
            [
                {
                    "parcel_id": "p0",
                    "district": "D",
                    "season": 2020,
                    "modality": "opt",
                    "tau_gdd": 0.0,
                    "ndvi": 0.5,
                    "dpsvi": np.nan,
                },
                {
                    "parcel_id": "p0",
                    "district": "D",
                    "season": 2020,
                    "modality": "opt",
                    "tau_gdd": 20.0,
                    "ndvi": 0.5,
                    "dpsvi": np.nan,
                },
            ]
        )
        series = resample_bag_series(bags, obs, feature_cols=("ndvi", "dpsvi"), grid_step_gdd=5.0)
        assert np.all(series["b0"][:, 1] == 0.0)  # dpsvi column zero-filled, no raise


class TestFitB4B5:
    def test_raises_on_degenerate_train_labels(self) -> None:
        fold = _fold(train_ids=["b1", "b3"], test_ids=["b0"])  # both False
        with pytest.raises(PactError, match="degenerate_train_labels"):
            fit_b4_cnn(_SEP_BAGS, _SEP_OBS, fold, _CFG, seed=1, feature_cols=_TINY_FEATURE_COLS)

    def test_restricted_to_train_bags_only(self) -> None:
        """LEAKAGE regression: a test-only bag with no obs at all must never
        be touched by fitting."""
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=["b5"])
        obs_missing_b5_parcel = _SEP_OBS[_SEP_OBS["parcel_id"] != "p5"]
        fit_b4_cnn(
            _SEP_BAGS, obs_missing_b5_parcel, fold, _CFG, seed=1, feature_cols=_TINY_FEATURE_COLS
        )  # must not raise
        fit_b5_lstm(
            _SEP_BAGS, obs_missing_b5_parcel, fold, _CFG, seed=1, feature_cols=_TINY_FEATURE_COLS
        )  # must not raise

    def test_b4_and_b5_return_eval_mode_modules(self) -> None:
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=["b4", "b5"])
        cnn = fit_b4_cnn(_SEP_BAGS, _SEP_OBS, fold, _CFG, seed=1, feature_cols=_TINY_FEATURE_COLS)
        lstm = fit_b5_lstm(_SEP_BAGS, _SEP_OBS, fold, _CFG, seed=1, feature_cols=_TINY_FEATURE_COLS)
        assert not cnn.training
        assert not lstm.training


class TestEvaluateB4B5:
    def test_end_to_end_emits_five_seed_rows_per_fold(self) -> None:
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=["b4", "b5"])
        results = evaluate_b4_cnn(
            _SEP_BAGS, _SEP_OBS, [fold], _CFG, normalize=False, feature_cols=_TINY_FEATURE_COLS
        )
        assert len(results) == 5
        assert {r.seed for r in results} == {1, 2, 3, 4, 5}
        for r in results:
            assert set(r.predictions["bag_id"]) == {"b4", "b5"}

    def test_predictions_carry_c12_columns(self) -> None:
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=["b4", "b5"])
        results = evaluate_b5_lstm(
            _SEP_BAGS, _SEP_OBS, [fold], _CFG, normalize=False, feature_cols=_TINY_FEATURE_COLS
        )
        assert set(results[0].predictions.columns) == {"bag_id", "y_true", "y_pred", "block_id"}
