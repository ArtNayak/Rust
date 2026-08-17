"""Sentinel-1 constellation regime — M03, T-023 (partial) / T-024.

Only `constellation_regime` lives here so far. It's built now, ahead of
T-024, because C-04 (`SceneInventory`)'s `constellation_regime` column is
non-nullable and its invariant requires it be "derived... via
`constellation_regime()`, never hand-set" — `build_inventory` (T-023)
cannot produce a valid C-04 row without it. `revisit_statistics` and
`revisit_report` (T-024's other two deliverables) are not built here.

Boundaries below are **month-granularity**, taken directly from
`docs/04-TASKS.md` T-024's own DoD text and `docs/adr/03-model.md` — no
date beyond what's already recorded in this repo. Exact day-level mission
dates, and the "correct at every documented boundary date" test T-024's
DoD names, are T-024's job, not done here (see `PROGRESS.md` T-023 Risks).
"""

from __future__ import annotations

from datetime import date

# Source: docs/04-TASKS.md T-024 DoD / docs/adr/03-model.md — first-of-month
# approximation of each documented transition.
_ONE_SAT_START = date(2021, 12, 1)  # S1B lost; pre-Dec 2021 was 2-sat 6-day
_TWO_SAT_RESTORED = date(2025, 5, 1)  # S1C reaches full operations
_THREE_SAT_TRANSITION_START = date(2026, 4, 1)
_CD_FINAL_START = date(2026, 7, 1)  # after the Apr-Jun 2026 transition window


def constellation_regime(d: date) -> str:
    """Sentinel-1 constellation regime active on date `d`.

    Args:
        d: UTC acquisition date.

    Returns:
        One of C-04's four values: `"2sat_6day"` (pre-Dec-2021, and again
        May-2025 to Mar-2026 once S1C restored the 2-satellite pairing),
        `"1sat_12day"` (Dec-2021 to Apr-2025, S1B down), `"3sat_transition"`
        (Apr-Jun 2026), or `"cd_6day"` (Jul-2026 on, C/D final pairing).
    """
    if d < _ONE_SAT_START:
        return "2sat_6day"
    if d < _TWO_SAT_RESTORED:
        return "1sat_12day"
    if d < _THREE_SAT_TRANSITION_START:
        return "2sat_6day"
    if d < _CD_FINAL_START:
        return "3sat_transition"
    return "cd_6day"
