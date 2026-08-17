"""Sentinel-1 revisit statistics — M03, T-024 (`constellation_regime` partial from T-023).

`constellation_regime` classifies an acquisition date into one of C-04's
four regime values. `revisit_statistics` reports per-group scene counts and
inter-acquisition gap statistics. `revisit_report` is Gate G2's input and
feeds the H8 revisit-decimation study (`docs/06-EXPERIMENT-PROTOCOL.md` §9).

Boundary dates are real, sourced (ESA/Copernicus Data Space Ecosystem, see
each constant below) day-level dates for the transitions this repo already
documents at month granularity (`docs/04-TASKS.md` T-024 DoD,
`docs/00-PROJECT-BRIEF.md` §8, `docs/adr/03-model.md`) — each sourced date
falls inside its repo-documented month, so this never contradicts or
extends past what's already recorded here (`CLAUDE.md` R8: the protocol's
own boundary language isn't this task's to rewrite).
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd

from pact.core.exceptions import PactError

# Sentinel-1B suffered an unrecoverable power-supply anomaly on 2021-12-23
# (ESA, "Mission ends for Copernicus Sentinel-1B satellite"), ending the
# 2-satellite 6-day regime. Falls inside the repo's documented "Dec 2021".
_ONE_SAT_START = date(2021, 12, 23)

# Sentinel-1C's commissioning phase ended "early May 2025", restoring the
# 2-satellite 6-day regime with S1A (Copernicus Data Space Ecosystem, "From
# launch to images: the roadmap to Sentinel-1C operations"). No more precise
# day is sourced, so this keeps the first-of-month convention rather than
# invent one — falls inside the repo's documented "May 2025".
_TWO_SAT_RESTORED = date(2025, 5, 1)

# Sentinel-1D's user data opened 2026-04-17, starting the interim 3-satellite
# phase (Copernicus Data Space Ecosystem, "Sentinel-1D User Data Opening
# from 17/04/2026"). Falls inside the repo's documented "Apr 2026".
_THREE_SAT_TRANSITION_START = date(2026, 4, 17)

# Sentinel-1A operations terminated 2026-06-29, leaving the final S1C/S1D-only
# configuration (Copernicus Data Space Ecosystem, "S1C/D Final Orbital
# Configuration Achieved"). Falls inside the repo's documented "Jun 2026".
_CD_FINAL_START = date(2026, 6, 29)

_STATS_COLUMNS = ["n_obs", "gap_mean_days", "gap_median_days", "gap_min_days", "gap_max_days"]


def constellation_regime(d: date) -> str:
    """Sentinel-1 constellation regime active on date `d`.

    Args:
        d: UTC acquisition date.

    Returns:
        One of C-04's four values: `"2sat_6day"` (pre-2021-12-23, and again
        2025-05-01 to 2026-04-16 once S1C restored the 2-satellite pairing),
        `"1sat_12day"` (2021-12-23 to 2025-04-30, S1B down), `"3sat_transition"`
        (2026-04-17 to 2026-06-28), or `"cd_6day"` (2026-06-29 on, C/D final
        pairing).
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


def revisit_statistics(inv: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Per-group scene counts and inter-acquisition gap statistics.

    Groups `inv` by `by` (any inventory columns — e.g. `["constellation_regime"]`,
    `["relative_orbit"]`, or `["district", "season"]` once a caller has
    joined those columns in; C-04 itself carries neither — that join lives
    in `groundtruth.boundaries`, a different module, and isn't fabricated
    here) and reports, per group, the observation count and the distribution
    of gaps between consecutive `acquisition_time`s.

    Args:
        inv: C-04-shaped (or C-04 plus caller-added grouping columns)
            `DataFrame`.
        by: Column name(s) to group by. Must all exist in `inv`.

    Returns:
        One row per group: `by` columns, then `n_obs` (int), `gap_mean_days`,
        `gap_median_days`, `gap_min_days`, `gap_max_days` (float, days;
        `NaN` when `n_obs < 2` — a single observation has no gap to report,
        never fabricated as `0`).

    Raises:
        PactError: any `by` column is missing from `inv`.
    """
    missing = [c for c in by if c not in inv.columns]
    if missing:
        raise PactError(
            f"revisit_statistics: column(s) {missing} not in inventory. "
            "M03's SceneInventory (C-04) has no district/season join — the "
            "caller must add those columns before grouping by them.",
            stage="acquisition",
            reason_code="revisit_missing_group_column",
        )

    columns = [*by, *_STATS_COLUMNS]
    if not len(inv):
        return pd.DataFrame(columns=columns)

    rows: list[dict[str, Any]] = []
    for key, group in inv.groupby(by, sort=True):
        keys = key if isinstance(key, tuple) else (key,)
        times = pd.to_datetime(group["acquisition_time"]).sort_values()
        gaps = times.diff().dropna().dt.total_seconds() / 86400.0
        rows.append(
            {
                **dict(zip(by, keys, strict=True)),
                "n_obs": len(group),
                "gap_mean_days": gaps.mean() if len(gaps) else float("nan"),
                "gap_median_days": gaps.median() if len(gaps) else float("nan"),
                "gap_min_days": gaps.min() if len(gaps) else float("nan"),
                "gap_max_days": gaps.max() if len(gaps) else float("nan"),
            }
        )
    return pd.DataFrame(rows, columns=columns)


def revisit_report(inv: pd.DataFrame) -> dict[str, Any]:
    """Summarize an inventory's revisit characteristics.

    Gate G2 input; feeds the revisit-decimation study (H8,
    `docs/06-EXPERIMENT-PROTOCOL.md` §9). Reports are grouped only by
    columns C-04 actually carries (`sensor`, `constellation_regime`,
    `relative_orbit`) — per-district-season distributions are
    `revisit_statistics`'s job once a caller joins those columns in (see
    its docstring); this report never fabricates that join.

    Args:
        inv: C-04-shaped `DataFrame`.

    Returns:
        `{"n_scenes": int, "date_range": (date, date) | (None, None),
        "by_sensor": list[dict], "by_constellation_regime": list[dict],
        "by_relative_orbit": list[dict]}` — the three `by_*` values are
        `revisit_statistics`'s output as records.
    """
    if not len(inv):
        date_range: tuple[date | None, date | None] = (None, None)
    else:
        times = pd.to_datetime(inv["acquisition_time"])
        date_range = (times.min().date(), times.max().date())

    return {
        "n_scenes": len(inv),
        "date_range": date_range,
        "by_sensor": revisit_statistics(inv, ["sensor"]).to_dict("records"),
        "by_constellation_regime": revisit_statistics(inv, ["constellation_regime"]).to_dict(
            "records"
        ),
        "by_relative_orbit": revisit_statistics(inv, ["relative_orbit"]).to_dict("records"),
    }
