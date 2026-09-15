"""Tests for `evaluation.aggregate` — M15, T-064."""

from __future__ import annotations

import pandas as pd
import pytest

from pact.core.exceptions import PactError
from pact.evaluation.aggregate import Result, aggregate_seeds, pool_paired_decisions


def _preds(bag_ids: list[str], y_true: list[int], y_pred: list[int], block: str) -> pd.DataFrame:
    return pd.DataFrame(
        {"bag_id": bag_ids, "y_true": y_true, "y_pred": y_pred, "block_id": [block] * len(bag_ids)}
    )


def _result(
    seed: int, metrics: dict[str, float], fold_id: int = 0, bag_prefix: str = "f0"
) -> Result:
    return Result(
        model="b1_ndvi",
        regime="r2_spatial",
        fold_id=fold_id,
        seed=seed,
        metrics=metrics,
        predictions=_preds(
            [f"{bag_prefix}_bag{i}" for i in range(2)], [1, 0], [1, 0], f"block_{fold_id}"
        ),
    )


class TestAggregateSeeds:
    def test_raises_on_empty_input(self) -> None:
        with pytest.raises(PactError, match="empty_results"):
            aggregate_seeds([])

    def test_raises_below_5_seeds(self) -> None:
        results = [_result(seed, {"balanced_accuracy": 0.8}) for seed in range(4)]
        with pytest.raises(PactError, match="too_few_seeds"):
            aggregate_seeds(results)

    def test_raises_on_inconsistent_metric_keys(self) -> None:
        results = [_result(seed, {"balanced_accuracy": 0.8}) for seed in range(5)]
        results[0] = _result(0, {"balanced_accuracy": 0.8, "macro_f1": 0.5})
        with pytest.raises(PactError, match="inconsistent_metrics"):
            aggregate_seeds(results)

    def test_mean_and_sd_hand_computed(self) -> None:
        values = [0.6, 0.7, 0.8, 0.9, 1.0]
        results = [_result(seed, {"balanced_accuracy": v}) for seed, v in enumerate(values)]
        out = aggregate_seeds(results)
        assert len(out) == 1
        row = out.iloc[0]
        assert row["n_seeds"] == 5
        assert row["balanced_accuracy_mean"] == pytest.approx(0.8)
        assert row["balanced_accuracy_sd"] == pytest.approx(pd.Series(values).std(ddof=1))

    def test_groups_separately_by_model_regime_fold(self) -> None:
        group_a = [_result(seed, {"balanced_accuracy": 0.5}, fold_id=0) for seed in range(5)]
        group_b = [_result(seed, {"balanced_accuracy": 1.0}, fold_id=1) for seed in range(5)]
        out = aggregate_seeds(group_a + group_b)
        assert len(out) == 2
        assert set(out["fold_id"]) == {0, 1}
        fold0 = out[out["fold_id"] == 0].iloc[0]
        fold1 = out[out["fold_id"] == 1].iloc[0]
        assert fold0["balanced_accuracy_mean"] == pytest.approx(0.5)
        assert fold1["balanced_accuracy_mean"] == pytest.approx(1.0)

    def test_deterministic_model_reports_zero_sd(self) -> None:
        """A deterministic classifier's identical-across-seeds metric is a
        real sd=0 report, not an error — falsifiability: a non-deterministic
        fixture (varying values) above asserts a nonzero sd instead."""
        results = [_result(seed, {"balanced_accuracy": 0.75}) for seed in range(5)]
        out = aggregate_seeds(results)
        assert out.iloc[0]["balanced_accuracy_sd"] == 0.0


class TestPoolPairedDecisions:
    def test_raises_on_empty_input(self) -> None:
        with pytest.raises(PactError, match="empty_results"):
            pool_paired_decisions([])

    def test_raises_on_mixed_model_or_regime(self) -> None:
        r1 = _result(0, {"balanced_accuracy": 0.8}, fold_id=0)
        r2 = Result(
            model="b2_redsi",
            regime="r2_spatial",
            fold_id=1,
            seed=0,
            metrics={"balanced_accuracy": 0.8},
            predictions=_preds(["f1_bag0"], [1], [1], "block_1"),
        )
        with pytest.raises(PactError, match="mixed_model_or_regime"):
            pool_paired_decisions([r1, r2])

    def test_pools_disjoint_folds_correctly(self) -> None:
        fold0 = _result(0, {"balanced_accuracy": 0.8}, fold_id=0, bag_prefix="f0")
        fold1 = _result(0, {"balanced_accuracy": 0.6}, fold_id=1, bag_prefix="f1")
        pooled = pool_paired_decisions([fold0, fold1])
        assert len(pooled) == 4
        assert set(pooled["fold_id"]) == {0, 1}
        assert pooled.loc["f0_bag0", "y_true"] == 1

    def test_ignores_duplicate_seed_rows_of_the_same_fold(self) -> None:
        same_fold = [_result(seed, {"balanced_accuracy": 0.8}, fold_id=0) for seed in range(5)]
        pooled = pool_paired_decisions(same_fold)
        assert len(pooled) == 2  # not 2*5 -- one fold's predictions, not one per seed

    def test_raises_on_duplicate_bag_id_across_folds(self) -> None:
        fold0 = _result(0, {"balanced_accuracy": 0.8}, fold_id=0, bag_prefix="shared")
        fold1 = _result(0, {"balanced_accuracy": 0.6}, fold_id=1, bag_prefix="shared")
        with pytest.raises(PactError, match="duplicate_bag_id"):
            pool_paired_decisions([fold0, fold1])
