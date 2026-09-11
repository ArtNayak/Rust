"""Unit tests for `pact.evaluation.calibration` — T-062."""

from __future__ import annotations

import numpy as np
import pytest

from pact.evaluation.calibration import (
    expected_calibration_error,
    reliability_curve,
    threshold_sweep,
)
from pact.evaluation.metrics import balanced_accuracy


def test_ece_near_zero_on_perfectly_calibrated_set() -> None:
    # 10 buckets of predicted probability, each with an empirical frequency
    # of positives exactly matching its predicted probability.
    rng = np.random.default_rng(0)
    p, y = [], []
    for prob in np.linspace(0.05, 0.95, 10):
        n = 200
        labels = rng.random(n) < prob
        p.extend([prob] * n)
        y.extend(labels.astype(int).tolist())
    assert expected_calibration_error(p, y, bins=10) == pytest.approx(0.0, abs=0.03)


def test_ece_large_on_miscalibrated_set() -> None:
    # Predicts 0.9 for everything, but only 10% are actually positive.
    p = [0.9] * 100
    y = [1] * 10 + [0] * 90
    ece = expected_calibration_error(p, y, bins=15)
    assert ece == pytest.approx(0.8, abs=0.01)


def test_ece_is_count_weighted_not_bin_averaged() -> None:
    # Bin A: 90 points, gap 0.0 (perfectly calibrated). Bin B: 10 points, gap
    # 1.0 (predicts 1.0, actually 0). A plain mean-of-bins ECE would give
    # (0.0 + 1.0) / 2 = 0.5; the count-weighted ECE must give 0.1*1.0 = 0.1.
    p = [0.2] * 90 + [1.0] * 10
    y = [0] * 72 + [1] * 18 + [0] * 10  # bin A empirical freq = 18/90 = 0.2
    ece = expected_calibration_error(p, y, bins=10)
    assert ece == pytest.approx(0.1, abs=0.01)


def test_reliability_curve_hand_computed() -> None:
    # bins=2: [0, 0.5) and [0.5, 1.0]
    p = [0.1, 0.2, 0.9, 0.9]
    y = [0, 1, 1, 0]
    curve = reliability_curve(p, y, bins=2)
    assert len(curve) == 2
    low, high = curve.iloc[0], curve.iloc[1]
    assert low["count"] == 2
    assert low["mean_predicted"] == pytest.approx(0.15)
    assert low["empirical_freq"] == pytest.approx(0.5)
    assert high["count"] == 2
    assert high["mean_predicted"] == pytest.approx(0.9)
    assert high["empirical_freq"] == pytest.approx(0.5)


def test_reliability_curve_omits_empty_bins() -> None:
    # Every point in the top bin -> only 1 row, not `bins` rows of NaN.
    curve = reliability_curve([0.95, 0.99], [1, 1], bins=10)
    assert len(curve) == 1


def test_threshold_sweep_returns_full_curve_not_just_argmax() -> None:
    p = [0.1, 0.4, 0.6, 0.9]
    y = [0, 0, 1, 1]
    curve = threshold_sweep(p, y, balanced_accuracy, thresholds=[0.3, 0.5, 0.7])
    assert len(curve) == 3  # the full curve, not one row
    assert list(curve["threshold"]) == [0.3, 0.5, 0.7]
    # Threshold 0.5 perfectly separates the classes -> balanced accuracy 1.0.
    assert curve.loc[curve["threshold"] == 0.5, "metric"].iloc[0] == pytest.approx(1.0)


def test_threshold_sweep_default_thresholds_span_unit_interval() -> None:
    p = [0.2, 0.8]
    y = [0, 1]
    curve = threshold_sweep(p, y, balanced_accuracy)
    assert len(curve) == 99
    assert curve["threshold"].min() > 0
    assert curve["threshold"].max() < 1
