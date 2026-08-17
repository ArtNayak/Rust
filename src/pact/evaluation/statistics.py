"""Statistics — M15, T-021 (partial) / T-063 (remainder).

Only `minimum_detectable_effect` is implemented here. It is pulled forward
out of T-063's full declared scope for this file (`mcnemar`,
`paired_bootstrap_blocks`, `delong`, `holm_bonferroni`, `TestResult` — none
of those are built here) because Gate G1 (P1, CRITICAL) needs an MDE number
before T-063 (P5) exists to build the rest of this module — a real ordering
conflict in the task graph, resolved with the operator; see `PROGRESS.md`'s
T-021 entry and `## Blocked` table. T-063 extends this file; it should
reuse this function, not reimplement it.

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
"""

from __future__ import annotations

from statistics import NormalDist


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
