"""Tests for the shortcut audit verdict (T-092, protocol section 10)."""

from __future__ import annotations

import pandas as pd
import pytest

from pact.core.exceptions import PactError
from pact.experiments.audit import audit_verdict


def _sc(**ba: float) -> pd.DataFrame:
    return pd.DataFrame({"shortcut": list(ba), "ba": list(ba.values())})


def test_clean_model_passes() -> None:
    v = audit_verdict(_sc(SC1=0.55, SC2=0.50, SC3=0.60, SC4=0.50), pact=0.85)
    assert v.passed and v.failed == [] and v.reasons == {}


@pytest.mark.parametrize("sc", ["SC1", "SC2", "SC3"])
def test_a_shortcut_within_margin_of_the_model_fails(sc: str) -> None:
    others = {k: 0.5 for k in ("SC1", "SC2", "SC3", "SC4") if k != sc}
    v = audit_verdict(_sc(**{sc: 0.83}, **others), pact=0.85)  # 0.83 >= 0.85 - 0.03
    assert v.failed == [sc] and not v.passed and sc in v.reasons[sc]


def test_a_shortcut_that_beats_the_model_fails_too() -> None:
    """SC3 above the model is the worst case for the claim, not a pass."""
    v = audit_verdict(_sc(SC3=0.83), pact=0.47)
    assert v.failed == ["SC3"]


def test_boundary_is_inclusive_and_margin_is_respected() -> None:
    assert audit_verdict(_sc(SC1=0.82), pact=0.85).failed == ["SC1"]  # exactly pact - margin
    assert audit_verdict(_sc(SC1=0.8199), pact=0.85).passed
    assert audit_verdict(_sc(SC1=0.75), pact=0.85, margin=0.10).failed == ["SC1"]


def test_sc4_fails_above_chance_not_against_the_model() -> None:
    assert audit_verdict(_sc(SC4=0.53), pact=0.99).failed == ["SC4"]  # chance + margin
    assert audit_verdict(_sc(SC4=0.52), pact=0.51).passed  # below chance + margin: fine


def test_multiple_failures_and_bad_input() -> None:
    v = audit_verdict(_sc(SC1=0.9, SC3=0.9, SC4=0.7), pact=0.8)
    assert v.failed == ["SC1", "SC3", "SC4"]
    with pytest.raises(PactError) as e:
        audit_verdict(_sc(SC9=0.5), pact=0.8)
    assert e.value.reason_code == "unknown_shortcut"
    with pytest.raises(PactError):
        audit_verdict(pd.DataFrame({"shortcut": [], "ba": []}), pact=0.8)
