"""Unit tests for `pact.evaluation.statistics` — T-021 (MDE) / T-063 (rest)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from pact.core.exceptions import PactError
from pact.evaluation.statistics import (
    delong,
    holm_bonferroni,
    mcnemar,
    minimum_detectable_effect,
    paired_bootstrap_blocks,
)

# (n_test, discordant_rate, expected_mde_fraction) — ADR-0021 / T-021's
# derivation reproducing the frozen power table in
# `06-EXPERIMENT-PROTOCOL.md` §6 (Test bags / discordant pairs / MDE).
_POWER_TABLE = [
    (100, 0.25, 0.11),
    (200, 0.25, 0.08),
    (400, 0.25, 0.05),
    (800, 0.25, 0.035),
]


@pytest.mark.parametrize("n_test,discordant_rate,expected", _POWER_TABLE)
def test_minimum_detectable_effect_matches_power_table(
    n_test: int, discordant_rate: float, expected: float
) -> None:
    mde = minimum_detectable_effect(n_test, discordant_rate)
    # Table values are rounded to 1-2 sig figs ("~11 pts") — 1 point of
    # absolute tolerance on the percentage-point scale.
    assert abs(mde * 100 - expected * 100) <= 1.0


def test_minimum_detectable_effect_decreases_with_more_test_bags() -> None:
    mde_small = minimum_detectable_effect(100, 0.25)
    mde_large = minimum_detectable_effect(800, 0.25)
    assert mde_large < mde_small


def test_minimum_detectable_effect_raises_on_nonpositive_n_test() -> None:
    with pytest.raises(ValueError, match="n_test"):
        minimum_detectable_effect(0, 0.25)
    with pytest.raises(ValueError, match="n_test"):
        minimum_detectable_effect(-5, 0.25)


def test_minimum_detectable_effect_raises_on_invalid_discordant_rate() -> None:
    with pytest.raises(ValueError, match="discordant_rate"):
        minimum_detectable_effect(100, 0.0)
    with pytest.raises(ValueError, match="discordant_rate"):
        minimum_detectable_effect(100, 1.5)


def test_minimum_detectable_effect_raises_on_invalid_alpha() -> None:
    with pytest.raises(ValueError, match="alpha"):
        minimum_detectable_effect(100, 0.25, alpha=0.0)
    with pytest.raises(ValueError, match="alpha"):
        minimum_detectable_effect(100, 0.25, alpha=1.0)


# --------------------------------------------------------------------------
# holm_bonferroni
# --------------------------------------------------------------------------


def test_holm_bonferroni_hand_computed_step_down() -> None:
    # Ascending: A=0.005, B=0.01, C=0.03, D=0.04. alpha=0.05, m=4.
    # i=0: 0.005 <= 0.05/4=0.0125 -> reject.
    # i=1: 0.01  <= 0.05/3=0.0167 -> reject.
    # i=2: 0.03  <= 0.05/2=0.025  -> FAIL, stop.
    # i=3: D also not rejected regardless of its own threshold.
    pvals = {"A": 0.005, "B": 0.01, "C": 0.03, "D": 0.04}
    result = holm_bonferroni(pvals, alpha=0.05)
    assert result == {"A": True, "B": True, "C": False, "D": False}


def test_holm_bonferroni_raises_on_empty() -> None:
    with pytest.raises(PactError, match="non-empty"):
        holm_bonferroni({})


# --------------------------------------------------------------------------
# mcnemar
# --------------------------------------------------------------------------


def test_mcnemar_matches_independently_derived_formula() -> None:
    # b=21 (A right, B wrong), c=9 (A wrong, B right), n=40.
    y = [1] * 30 + [0] * 10
    pred_a = [1] * 21 + [0] * 9 + [0] * 10  # correct on the 21 + the 10 negs
    pred_b = [0] * 21 + [1] * 9 + [0] * 10  # correct on the 9 + the 10 negs
    result = mcnemar(y, pred_a, pred_b, correction=True)

    b, c = 21, 9
    expected_stat = (abs(b - c) - 1) ** 2 / (b + c)
    expected_p = float(stats.chi2.sf(expected_stat, df=1))
    assert result.statistic == pytest.approx(expected_stat)
    assert result.p_value == pytest.approx(expected_p)
    assert result.n == 40
    assert not np.isnan(result.mde)


def test_mcnemar_zero_discordant_pairs_is_not_an_error() -> None:
    y = [1, 0, 1, 0]
    result = mcnemar(y, y, y)  # A and B always agree (both equal y)
    assert result.statistic == 0.0
    assert result.p_value == 1.0
    assert np.isnan(result.mde)


# --------------------------------------------------------------------------
# delong
# --------------------------------------------------------------------------


def _brute_force_delong(
    y: list[int], score_a: list[float], score_b: list[float]
) -> tuple[float, float]:
    """Independent, unvectorized reference: literal double loops over the
    DeLong structural-components definition. Used only to check the
    production (vectorized) implementation against a from-scratch
    reimplementation, not to test the production code against itself."""
    pos = [i for i, yi in enumerate(y) if yi == 1]
    neg = [i for i, yi in enumerate(y) if yi == 0]
    m, n = len(pos), len(neg)

    def psi(x: float, yv: float) -> float:
        if x > yv:
            return 1.0
        if x == yv:
            return 0.5
        return 0.0

    aucs = []
    v10s, v01s = [], []
    for scores in (score_a, score_b):
        v10 = [sum(psi(scores[i], scores[j]) for j in neg) / n for i in pos]
        v01 = [sum(psi(scores[i], scores[j]) for i in pos) / m for j in neg]
        v10s.append(v10)
        v01s.append(v01)
        aucs.append(sum(v10) / m)

    def cov(a: list[float], b: list[float]) -> float:
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        return sum((ai - ma) * (bi - mb) for ai, bi in zip(a, b, strict=True)) / (len(a) - 1)

    s10 = [[cov(v10s[i], v10s[j]) for j in range(2)] for i in range(2)]
    s01 = [[cov(v01s[i], v01s[j]) for j in range(2)] for i in range(2)]
    s = [[s10[i][j] / m + s01[i][j] / n for j in range(2)] for i in range(2)]
    var_diff = s[0][0] + s[1][1] - 2 * s[0][1]
    auc_diff = aucs[0] - aucs[1]
    z = auc_diff / var_diff**0.5
    p = 2 * (1 - stats.norm.cdf(abs(z)))
    return z, p


def test_delong_matches_brute_force_reference() -> None:
    rng = np.random.default_rng(42)
    y = [1, 1, 1, 1, 1, 0, 0, 0, 0, 0]
    score_a = rng.random(10).tolist()
    score_b = rng.random(10).tolist()

    result = delong(y, score_a, score_b)
    expected_z, expected_p = _brute_force_delong(y, score_a, score_b)
    assert result.statistic == pytest.approx(expected_z, abs=1e-9)
    assert result.p_value == pytest.approx(expected_p, abs=1e-9)


def test_delong_identical_scores_gives_p_one() -> None:
    y = [1, 1, 1, 0, 0, 0]
    scores = [0.9, 0.6, 0.3, 0.7, 0.4, 0.1]
    result = delong(y, scores, scores)
    assert result.statistic == pytest.approx(0.0)
    assert result.p_value == pytest.approx(1.0)


def test_delong_raises_on_degenerate_class_split() -> None:
    with pytest.raises(PactError, match="positive and one negative"):
        delong([1, 1, 1], [0.1, 0.2, 0.3], [0.4, 0.5, 0.6])


# --------------------------------------------------------------------------
# paired_bootstrap_blocks
# --------------------------------------------------------------------------


def _accuracy(y: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.asarray(y) == np.asarray(pred)))


def test_paired_bootstrap_blocks_deterministic_under_fixed_seed() -> None:
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, size=100)
    pred_a = np.where(rng.random(100) < 0.7, y, 1 - y)
    pred_b = np.where(rng.random(100) < 0.6, y, 1 - y)
    blocks = np.array([f"block{i % 10}" for i in range(100)])

    r1 = paired_bootstrap_blocks(y, pred_a, pred_b, blocks, _accuracy, n=500, seed=7)
    r2 = paired_bootstrap_blocks(y, pred_a, pred_b, blocks, _accuracy, n=500, seed=7)
    assert r1 == r2


def test_paired_bootstrap_blocks_raises_on_empty_blocks() -> None:
    with pytest.raises(PactError, match="non-empty"):
        paired_bootstrap_blocks([1], [1], [1], np.array([]), _accuracy)


def test_paired_bootstrap_blocks_ci_achieves_nominal_coverage() -> None:
    """DoD: 'Bootstrap CI achieves nominal coverage on synthetic data.'

    Monte Carlo check: repeat the whole experiment many times with a known
    true accuracy gap of 0.1 (model A correct 70% of the time, model B 60%,
    independently per sample) and count how often the 95% CI contains the
    true gap. A loose band around 0.95 avoids flaking on an unlucky draw
    while still asserting real coverage behaviour, not just "did not crash".
    """
    n_blocks, samples_per_block = 20, 10
    true_gap = 0.1
    n_replicates = 200
    rng = np.random.default_rng(123)
    blocks = np.array([f"b{i}" for i in range(n_blocks) for _ in range(samples_per_block)])

    covered = 0
    for _ in range(n_replicates):
        y = rng.integers(0, 2, size=n_blocks * samples_per_block)
        pred_a = np.where(rng.random(len(y)) < 0.7, y, 1 - y)
        pred_b = np.where(rng.random(len(y)) < 0.6, y, 1 - y)
        result = paired_bootstrap_blocks(
            y, pred_a, pred_b, blocks, _accuracy, n=500, seed=int(rng.integers(0, 1_000_000))
        )
        assert result.ci is not None
        if result.ci[0] <= true_gap <= result.ci[1]:
            covered += 1

    coverage = covered / n_replicates
    assert 0.85 <= coverage <= 1.0
