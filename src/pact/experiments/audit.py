"""Shortcut audit — M16, T-092 (ADR-0027, protocol section 10): gates the headline result.

`audit_verdict` applies the section 10 table to pooled balanced accuracies on the SAME
folds. The comparison is one-sided on purpose: a shortcut that does BETTER than the model is
the worst case for the model's claim, so `shortcut >= model - margin` fails.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from pact.core.exceptions import PactError

_CHANCE = 0.5
_CONSEQUENCE = {
    "SC1": "remote-sensing contribution unsupported (weather alone explains the model)",
    "SC2": "split design inadequate (geography alone explains the model)",
    "SC3": "model may have learned 'late season => rust' (date alone explains the model)",
    "SC4": "sampling design broken (acquisition metadata alone beats chance)",
}


@dataclass
class AuditVerdict:
    """`failed` lists the shortcuts that fail the audit; `passed` is True iff none does."""

    model_ba: float
    margin: float
    shortcut_ba: dict[str, float]
    failed: list[str] = field(default_factory=list)
    reasons: dict[str, str] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return not self.failed


def audit_verdict(shortcut: pd.DataFrame, pact: float, margin: float = 0.03) -> AuditVerdict:
    """Apply the protocol section 10 audit.

    Args:
        shortcut: frame with columns `shortcut` (`SC1`..`SC4`) and `ba` (pooled balanced accuracy,
            0-1, same folds as `pact`).
        pact: the model's pooled balanced accuracy on those folds.
        margin: 0.03 = the protocol's 3 points. SC1 fails at `SC1 >= pact - margin`; the
            protocol does not define 'close to PACT' for SC2/SC3, so the same margin is used
            (a recorded default); SC4 fails if it is `margin` or more above chance.

    Raises:
        PactError: an unknown shortcut id, or no rows.
    """
    if shortcut.empty:
        raise PactError(
            "audit_verdict: no shortcut results.", stage="experiments", reason_code="empty_results"
        )
    unknown = set(shortcut["shortcut"]) - set(_CONSEQUENCE)
    if unknown:
        raise PactError(
            f"audit_verdict: unknown shortcut id(s) {sorted(unknown)}.",
            stage="experiments",
            reason_code="unknown_shortcut",
        )
    ba = dict(zip(shortcut["shortcut"].astype(str), shortcut["ba"].astype(float), strict=True))
    v = AuditVerdict(model_ba=float(pact), margin=margin, shortcut_ba=ba)
    for sc, val in sorted(ba.items()):
        if sc == "SC4":
            bad = val >= _CHANCE + margin
            why = f"SC4 {val:.3f} is {margin:.2f} or more above chance"
        else:
            bad = val >= pact - margin
            why = f"{sc} {val:.3f} >= model {pact:.3f} - {margin:.2f}"
        if bad:
            v.failed.append(sc)
            v.reasons[sc] = f"{why}: {_CONSEQUENCE[sc]}"
    return v
