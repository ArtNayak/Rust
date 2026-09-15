"""Tests for `models.baselines` (B1/B2 index-threshold baselines) — M13, T-065."""

from __future__ import annotations

import pandas as pd
import pytest

from pact.core.exceptions import MissingDataError, PactError
from pact.models.baselines import (
    bag_index_values,
    evaluate_index_baseline,
    fit_index_threshold,
    predict_index_threshold,
)
from pact.splits.regimes import Fold


def _bags(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows).set_index("bag_id")


def _obs_row(parcel_id: str, tau_gdd: float, ndvi: float) -> dict:
    return {"parcel_id": parcel_id, "modality": "opt", "tau_gdd": tau_gdd, "ndvi": ndvi}


def _fold(
    train_ids: list[str], test_ids: list[str], fold_id: int = 0, regime: str = "r2_spatial"
) -> Fold:
    return Fold(
        regime=regime,
        fold_id=fold_id,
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


# A perfectly separable synthetic fixture: 4 bags, 1 parcel each, healthy
# bags have ndvi ~0.8, stressed (label_binary=True) bags have ndvi ~0.2.
_SEP_BAGS = _bags(
    [
        {
            "bag_id": "b0",
            "parcel_ids": ["p0"],
            "tau_start": 0.0,
            "tau_end": 100.0,
            "label_binary": True,
            "district": "D",
            "state": "S",
        },
        {
            "bag_id": "b1",
            "parcel_ids": ["p1"],
            "tau_start": 0.0,
            "tau_end": 100.0,
            "label_binary": False,
            "district": "D",
            "state": "S",
        },
        {
            "bag_id": "b2",
            "parcel_ids": ["p2"],
            "tau_start": 0.0,
            "tau_end": 100.0,
            "label_binary": True,
            "district": "D",
            "state": "S",
        },
        {
            "bag_id": "b3",
            "parcel_ids": ["p3"],
            "tau_start": 0.0,
            "tau_end": 100.0,
            "label_binary": False,
            "district": "D",
            "state": "S",
        },
    ]
)
_SEP_OBS = pd.DataFrame(
    [
        _obs_row("p0", 50.0, 0.2),
        _obs_row("p1", 50.0, 0.8),
        _obs_row("p2", 50.0, 0.15),
        _obs_row("p3", 50.0, 0.85),
    ]
)


class TestBagIndexValues:
    def test_known_input_output(self) -> None:
        values = bag_index_values(_SEP_BAGS, _SEP_OBS, "ndvi")
        assert values["b0"] == pytest.approx(0.2)
        assert values["b1"] == pytest.approx(0.8)

    def test_median_across_multiple_observations(self) -> None:
        bags = _bags(
            [
                {
                    "bag_id": "b0",
                    "parcel_ids": ["p0"],
                    "tau_start": 0.0,
                    "tau_end": 100.0,
                    "label_binary": True,
                    "district": "D",
                }
            ]
        )
        obs = pd.DataFrame(
            [_obs_row("p0", 10.0, 0.1), _obs_row("p0", 20.0, 0.3), _obs_row("p0", 30.0, 0.5)]
        )
        values = bag_index_values(bags, obs, "ndvi")
        assert values["b0"] == pytest.approx(0.3)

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
                }
            ]
        )
        obs = pd.DataFrame([_obs_row("p0", 500.0, 0.5)])  # outside the window
        with pytest.raises(MissingDataError, match="no_observations_in_window"):
            bag_index_values(bags, obs, "ndvi")

    def test_ignores_non_optical_modality(self) -> None:
        bags = _bags(
            [
                {
                    "bag_id": "b0",
                    "parcel_ids": ["p0"],
                    "tau_start": 0.0,
                    "tau_end": 100.0,
                    "label_binary": True,
                    "district": "D",
                }
            ]
        )
        obs = pd.DataFrame(
            [
                {"parcel_id": "p0", "modality": "sar", "tau_gdd": 50.0, "ndvi": 0.99},
                _obs_row("p0", 50.0, 0.4),
            ]
        )
        values = bag_index_values(bags, obs, "ndvi")
        assert values["b0"] == pytest.approx(0.4)  # the sar row's ndvi is not used


class TestFitIndexThreshold:
    def test_finds_separating_threshold(self) -> None:
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=[])
        clf = fit_index_threshold(_SEP_BAGS, _SEP_OBS, fold, "ndvi")
        assert clf.below_is_positive is True
        assert 0.2 <= clf.threshold <= 0.8

    def test_restricted_to_train_bags_only(self) -> None:
        """LEAKAGE regression: fitting must never touch a non-train bag's
        observations. `b2` (test-only) is given a parcel with *no* rows in
        `obs` at all, so touching it raises `MissingDataError` — if the fit
        were not restricted to `fold.train_bag_ids`, this call would raise."""
        fold = _fold(train_ids=["b0", "b1"], test_ids=["b2", "b3"])
        obs_missing_b2_parcel = _SEP_OBS[_SEP_OBS["parcel_id"] != "p2"]
        fit_index_threshold(_SEP_BAGS, obs_missing_b2_parcel, fold, "ndvi")  # must not raise

    def test_raises_on_single_class_train_fold(self) -> None:
        fold = _fold(train_ids=["b1", "b3"], test_ids=["b0", "b2"])  # both label_binary=False
        with pytest.raises(PactError, match="degenerate_train_labels"):
            fit_index_threshold(_SEP_BAGS, _SEP_OBS, fold, "ndvi")


class TestPredictIndexThreshold:
    def test_reproduces_train_labels_on_separable_fixture(self) -> None:
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=[])
        clf = fit_index_threshold(_SEP_BAGS, _SEP_OBS, fold, "ndvi")
        pred = predict_index_threshold(clf, _SEP_BAGS, _SEP_OBS)
        expected = _SEP_BAGS["label_binary"].astype(int)
        assert (pred.reindex(expected.index) == expected).all()


class TestEvaluateIndexBaseline:
    def test_end_to_end_emits_five_identical_seed_rows_per_fold(self) -> None:
        fold = _fold(train_ids=["b0", "b1"], test_ids=["b2", "b3"])
        results = evaluate_index_baseline("b1_ndvi", "ndvi", _SEP_BAGS, _SEP_OBS, [fold])
        assert len(results) == 5
        assert {r.seed for r in results} == {1, 2, 3, 4, 5}
        metrics = {r.metrics["balanced_accuracy"] for r in results}
        assert len(metrics) == 1  # deterministic classifier -> identical across seeds
        assert metrics.pop() == pytest.approx(1.0)  # separable fixture, perfect test-set recovery

    def test_predictions_carry_c12_columns(self) -> None:
        fold = _fold(train_ids=["b0", "b1"], test_ids=["b2", "b3"])
        results = evaluate_index_baseline("b1_ndvi", "ndvi", _SEP_BAGS, _SEP_OBS, [fold])
        preds = results[0].predictions
        assert set(preds.columns) == {"bag_id", "y_true", "y_pred", "block_id"}
        assert set(preds["bag_id"]) == {"b2", "b3"}
