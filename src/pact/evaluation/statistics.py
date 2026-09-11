"""Statistics — M15, T-021 (partial) / T-063 (remainder).

`minimum_detectable_effect` was pulled forward out of T-063's full declared
scope for this file (see the git history / `PROGRESS.md`'s T-021 entry for
why) because Gate G1 (P1, CRITICAL) needed an MDE number before T-063 (P5)
existed to build the rest of this module. T-063 now adds the rest:
`TestResult`, `mcnemar`, `paired_bootstrap_blocks`, `delong`,
`holm_bonferroni` — all per ADR-0021.

MDE is the minimum `|accuracy_A - accuracy_B|` detectable by the
continuity-corrected McNemar test at significance `alpha`, given `n_test`
paired test bags and an assumed fraction `discordant_rate` of pairs where
the two models disagree (`06-EXPERIMENT-PROTOCOL.md` §6: "McNemar reaches
p<0.05 when (|b-c|-1)^2/(b+c) > 3.84"). Inverting for `|b-c|` at the
detection boundary:

    |b-c| = sqrt(chi2_critical(alpha, df=1) * n_discordant) + 1
    mde    = |b-c| / n_test

`chi2_critical(alpha, df=1)` is `NormalDist().inv_cdf(1 - alpha/2) ** 2` (a
chi-square distribution with 1 degree of freedom is a squared standard
normal) — stdlib `statistics`, no new dependency for one well-known
identity. Verified against all 4 rows of ADR-0021's power table (see
`tests/unit/evaluation/test_statistics.py`), not just asserted.

`mcnemar`/`paired_bootstrap_blocks`/`delong` below use `scipy.stats`
instead (scipy is already pinned, and is a more direct source of the
chi-square/normal CDFs than re-deriving them from `NormalDist` a second
time). Every `TestResult.mde` is the minimum effect distinguishable from
zero at that specific test's own precision: McNemar reuses
`minimum_detectable_effect` with the *observed* discordant rate (the
formula it was built for); the bootstrap and DeLong tests instead report
`z_(1-alpha/2) * standard_error` using their own estimator's variance,
because McNemar's binary-discordance formula doesn't apply to an arbitrary
metric difference or an AUC difference.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import NormalDist
from typing import TypeAlias

import numpy as np
from scipy import stats

from pact.core.exceptions import PactError

IntArray: TypeAlias = "Sequence[int] | np.ndarray"
FloatArray: TypeAlias = "Sequence[float] | np.ndarray"


@dataclass(frozen=True)
class TestResult:
    """Result of one statistical test. `mde` is always populated (ADR-0021:
    "MUST be reported alongside every significance test") — never optional."""

    statistic: float
    p_value: float
    mde: float
    method: str
    n: int
    ci: tuple[float, float] | None = None


def minimum_detectable_effect(n_test: int, discordant_rate: float, alpha: float = 0.05) -> float:
    """Minimum detectable net accuracy gain for a paired McNemar test.

    Args:
        n_test: Total paired test bags (n). Must be positive.
        discordant_rate: Expected fraction of pairs where the two models'
            predictions disagree, `(b+c)/n`, in `(0, 1]`. There is no
            observed rate before any model is trained; ADR-0021's own power
            table implies 0.25 throughout (25/100, 50/200, 100/400,
            200/800) — see the T-021 `PROGRESS.md` entry for why that value
            is used as the planning assumption until T-063 has real
            predictions to compute an observed rate from.
        alpha: Two-sided significance level. Must be in `(0, 1)`.

    Returns:
        Minimum `|accuracy_A - accuracy_B|`, as a fraction of 1 (multiply
        by 100 for percentage points), detectable at `alpha` given
        `n_test` and `discordant_rate`.

    Raises:
        ValueError: `n_test <= 0`, `discordant_rate` outside `(0, 1]`, or
            `alpha` outside `(0, 1)` — an MDE is undefined for a test with
            no discordant pairs to begin with, or a nonsensical sample size.
    """
    if n_test <= 0:
        raise ValueError(f"n_test must be positive, got {n_test}")
    if not (0 < discordant_rate <= 1):
        raise ValueError(f"discordant_rate must be in (0, 1], got {discordant_rate}")
    if not (0 < alpha < 1):
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")

    n_discordant = discordant_rate * n_test
    chi2_critical = NormalDist().inv_cdf(1 - alpha / 2) ** 2
    return ((chi2_critical * n_discordant) ** 0.5 + 1) / n_test


def mcnemar(y: IntArray, pred_a: IntArray, pred_b: IntArray, correction: bool = True) -> TestResult:
    """Continuity-corrected McNemar test on paired correctness (ADR-0021).

    `b` = A right, B wrong; `c` = A wrong, B right — the discordant pairs.
    Zero discordant pairs (`b + c == 0`, the two models always agree) is
    reported as `statistic=0, p_value=1.0` — "no evidence of a difference,"
    not a division-by-zero error — and `mde=nan` (undefined: a test with no
    discordant pairs carries no information about detectable effect size).
    """
    y_arr = np.asarray(y)
    correct_a = np.asarray(pred_a) == y_arr
    correct_b = np.asarray(pred_b) == y_arr
    b = int(np.sum(correct_a & ~correct_b))
    c = int(np.sum(~correct_a & correct_b))
    n = int(len(y_arr))

    if b + c == 0:
        return TestResult(statistic=0.0, p_value=1.0, mde=float("nan"), method="mcnemar", n=n)

    delta = max(abs(b - c) - 1, 0) if correction else abs(b - c)
    statistic = delta**2 / (b + c)
    p_value = float(stats.chi2.sf(statistic, df=1))
    mde = minimum_detectable_effect(n, (b + c) / n)
    return TestResult(statistic=float(statistic), p_value=p_value, mde=mde, method="mcnemar", n=n)


def paired_bootstrap_blocks(
    y: IntArray,
    pred_a: IntArray,
    pred_b: IntArray,
    blocks: Sequence[str] | np.ndarray,
    metric: Callable[[IntArray, IntArray], float],
    n: int = 10_000,
    seed: int = 0,
    alpha: float = 0.05,
) -> TestResult:
    """Two-sided paired bootstrap on `metric(y, pred_a) - metric(y, pred_b)`.

    Resamples **spatial blocks**, not bags — bag-level resampling inflates
    significance under spatial autocorrelation (ADR-0021 item 2). There is
    no bag-level fallback: `blocks` is a required argument.
    """
    y_arr, pred_a_arr, pred_b_arr = np.asarray(y), np.asarray(pred_a), np.asarray(pred_b)
    blocks_arr = np.asarray(blocks)
    unique_blocks = np.unique(blocks_arr)
    if len(unique_blocks) == 0:
        raise PactError(
            "blocks must be non-empty", stage="evaluation.statistics", reason_code="empty_blocks"
        )
    block_idx = {b: np.where(blocks_arr == b)[0] for b in unique_blocks}

    observed = float(metric(y_arr, pred_a_arr) - metric(y_arr, pred_b_arr))
    rng = np.random.default_rng(seed)
    n_blocks = len(unique_blocks)
    diffs = np.empty(n)
    for i in range(n):
        sampled = rng.choice(unique_blocks, size=n_blocks, replace=True)
        idx = np.concatenate([block_idx[b] for b in sampled])
        diffs[i] = metric(y_arr[idx], pred_a_arr[idx]) - metric(y_arr[idx], pred_b_arr[idx])

    ci_low, ci_high = np.percentile(diffs, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    tail = min(float(np.mean(diffs <= 0)), float(np.mean(diffs >= 0)))
    p_value = min(1.0, 2 * tail)
    z_crit = NormalDist().inv_cdf(1 - alpha / 2)
    mde = float(z_crit * diffs.std(ddof=1))
    return TestResult(
        statistic=observed,
        p_value=p_value,
        mde=mde,
        method="paired_bootstrap_blocks",
        n=int(len(y_arr)),
        ci=(float(ci_low), float(ci_high)),
    )


def delong(y: IntArray, score_a: FloatArray, score_b: FloatArray) -> TestResult:
    """DeLong test for a difference between two correlated AUCs.

    Direct O(m*n) structural-components form (Sun & Xu 2014) — not the
    O(n log n) midrank shortcut. Bag counts here are hundreds, not millions;
    the simple form is cheap enough and easier to get right.
    """
    y_arr = np.asarray(y)
    pos, neg = y_arr == 1, y_arr == 0
    m, n_neg = int(pos.sum()), int(neg.sum())
    if m == 0 or n_neg == 0:
        raise PactError(
            "delong requires at least one positive and one negative sample",
            stage="evaluation.statistics",
            reason_code="degenerate_class_split",
        )

    scores = np.stack([np.asarray(score_a, dtype=float), np.asarray(score_b, dtype=float)], axis=1)
    pos_scores, neg_scores = scores[pos], scores[neg]  # [m,2], [n_neg,2]

    # psi(x, y): 1 if x>y, 0.5 if x==y, 0 if x<y -- placement of each
    # positive score against every negative score, per classifier.
    diff = pos_scores[:, None, :] - neg_scores[None, :, :]  # [m, n_neg, 2]
    psi = np.where(diff > 0, 1.0, np.where(diff == 0, 0.5, 0.0))
    v10 = psi.mean(axis=1)  # [m, 2] -- per-positive placement
    v01 = psi.mean(axis=0)  # [n_neg, 2] -- per-negative placement
    auc = v10.mean(axis=0)  # [2], == v01.mean(axis=0)

    s10 = np.cov(v10, rowvar=False, ddof=1) if m > 1 else np.zeros((2, 2))
    s01 = np.cov(v01, rowvar=False, ddof=1) if n_neg > 1 else np.zeros((2, 2))
    s = s10 / m + s01 / n_neg
    var_diff = float(s[0, 0] + s[1, 1] - 2 * s[0, 1])
    auc_diff = float(auc[0] - auc[1])

    if var_diff <= 0:
        statistic, p_value, mde = 0.0, 1.0, 0.0
    else:
        se = var_diff**0.5
        statistic = auc_diff / se
        p_value = float(2 * stats.norm.sf(abs(statistic)))
        mde = float(NormalDist().inv_cdf(0.975) * se)
    return TestResult(statistic=statistic, p_value=p_value, mde=mde, method="delong", n=m + n_neg)


def holm_bonferroni(pvals: dict[str, float], alpha: float = 0.05) -> dict[str, bool]:
    """Holm step-down correction across a pre-declared family (ADR-0021):
    the fixed set `{A1-A11, SC1-SC4, H8}`. Controls the family-wise error
    rate — running 11 ablations and reporting the significant ones is
    p-hacking without this.

    Returns whether each hypothesis is rejected at `alpha`. Once one
    hypothesis in ascending-p order fails to clear its threshold, every
    hypothesis after it (by construction, equal or larger p) is also not
    rejected.
    """
    if not pvals:
        raise PactError(
            "pvals must be non-empty", stage="evaluation.statistics", reason_code="empty_pvals"
        )
    ordered = sorted(pvals, key=lambda name: pvals[name])
    m = len(ordered)
    reject: dict[str, bool] = {}
    stopped = False
    for i, name in enumerate(ordered):
        threshold = alpha / (m - i)
        if not stopped and pvals[name] <= threshold:
            reject[name] = True
        else:
            stopped = True
            reject[name] = False
    return reject
