"""Unit tests for `pact.evaluation.statistics` — T-021.

Only `minimum_detectable_effect` exists yet (see module docstring); these
tests cover that function only.
"""

from __future__ import annotations

import pytest

from pact.evaluation.statistics import minimum_detectable_effect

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
