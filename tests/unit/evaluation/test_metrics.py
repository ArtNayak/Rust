"""Unit tests for `pact.evaluation.metrics` — T-061."""

from __future__ import annotations

import math

import numpy as np
import pytest

from pact.core.exceptions import PactError
from pact.evaluation.metrics import (
    METRIC_REGISTRY,
    balanced_accuracy,
    confusion,
    generalization_gap,
    get_metric,
    macro_f1,
    mcc,
    per_severity_recall,
    pr_auc,
    roc_auc,
)


def test_balanced_accuracy_hand_computed() -> None:
    # 2 classes, one wrong in each: recall_0 = 1/2, recall_1 = 1/2 -> 0.5.
    y = [0, 0, 1, 1]
    yhat = [0, 1, 0, 1]
    assert balanced_accuracy(y, yhat) == pytest.approx(0.5)


def test_balanced_accuracy_perfect() -> None:
    assert balanced_accuracy([0, 1, 2], [0, 1, 2]) == pytest.approx(1.0)


def test_balanced_accuracy_handles_fully_absent_class() -> None:
    # Severity 4 never occurs in this fold's y_true — must not raise, and
    # must not count as either a perfect or a zero term.
    y = [0, 0, 1, 2]
    yhat = [0, 1, 1, 2]
    result = balanced_accuracy(y, yhat)
    assert not math.isnan(result)
    assert 0.0 <= result <= 1.0


def test_macro_f1_hand_computed() -> None:
    # Perfect predictions -> F1 = 1 for every class -> macro = 1.
    assert macro_f1([0, 1, 2], [0, 1, 2]) == pytest.approx(1.0)


def test_mcc_perfect_and_random() -> None:
    assert mcc([0, 1, 0, 1], [0, 1, 0, 1]) == pytest.approx(1.0)
    # Every prediction wrong on a balanced binary set -> MCC = -1.
    assert mcc([0, 1, 0, 1], [1, 0, 1, 0]) == pytest.approx(-1.0)


def test_pr_auc_and_roc_auc_perfect_separation() -> None:
    y = [0, 1, 2, 3, 4]  # binarized at >=3: [F, F, F, T, T]
    p_binary = [0.0, 0.1, 0.2, 0.9, 0.95]
    assert pr_auc(y, p_binary) == pytest.approx(1.0)
    assert roc_auc(y, p_binary) == pytest.approx(1.0)


def test_per_severity_recall_hand_computed() -> None:
    y = [0, 0, 1, 1]
    yhat = [0, 1, 1, 1]
    recall = per_severity_recall(y, yhat, K=2)
    assert recall[0] == pytest.approx(0.5)  # 1/2 correct
    assert recall[1] == pytest.approx(1.0)  # 2/2 correct


def test_per_severity_recall_absent_class_is_nan() -> None:
    recall = per_severity_recall([0, 0, 1, 1], [0, 1, 1, 1], K=5)
    assert math.isnan(recall[2])
    assert math.isnan(recall[3])
    assert math.isnan(recall[4])


def test_confusion_shape_fixed_even_with_absent_classes() -> None:
    # Neither y nor yhat ever contains class 4, but K=5 -> shape stays 5x5.
    cm = confusion([0, 1, 2], [0, 1, 2], K=5)
    assert cm.shape == (5, 5)
    assert cm.sum() == 3


def test_confusion_hand_computed() -> None:
    cm = confusion([0, 0, 1], [0, 1, 1], K=2)
    assert np.array_equal(cm, np.array([[1, 1], [0, 1]]))


def test_generalization_gap() -> None:
    assert generalization_gap(0.7, 0.55) == pytest.approx(0.15)
    assert generalization_gap(0.5, 0.5) == pytest.approx(0.0)


def test_get_metric_returns_registered_callable() -> None:
    assert get_metric("balanced_accuracy") is balanced_accuracy


def test_get_metric_raises_on_unregistered_name() -> None:
    with pytest.raises(PactError, match="not a registered metric"):
        get_metric("bare_accuracy")


def test_metric_registry_entries_all_callable() -> None:
    assert set(METRIC_REGISTRY) == {
        "balanced_accuracy",
        "macro_f1",
        "mcc",
        "pr_auc",
        "roc_auc",
        "per_severity_recall",
        "confusion",
        "generalization_gap",
    }
    for fn in METRIC_REGISTRY.values():
        assert callable(fn)
