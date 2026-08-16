"""RustTracker cross-check — M02, T-017.

Compares the primary IIWBR-derived `records` table against a RustTracker.org
export (`rt`), recording the secondary source's values **alongside** the
primary label (`rusttracker_*` columns) — never overwriting `rust_type` or
`severity_level` (DoD).

No RustTracker export exists to build or test against: live
`rusttracker.cimmyt.org` (homepage, India page, Survey Mapper, Survey Data
Overview — every page checked) redirects to a CIMMYT WordPress signup screen
(verified 2026-08-16). The Wayback Machine shows it was still live as
recently as 2026-01-22, but even that capture's "Latest Survey Data" section
was only a 300x190 iframe onto `wheatatlas.org/rusttracker/production/IND` (a
production-stats widget, not survey records) — and `wheatatlas.org` itself no
longer resolves. `globalrust.org`'s data page 403s. `rt`'s schema below is
therefore this module's own design, not derived from a real export; see
`PROGRESS.md` T-017 for the full trail. Every function here is real and
tested against synthetic fixtures — it runs against zero matches until an
export surfaces, which `agreement_report` reports honestly (`None`, not a
fabricated rate), never as a silently-skipped step.
"""

from __future__ import annotations

from typing import Any

import geopandas as gpd
import pandas as pd

from pact.core.exceptions import PactError
from pact.core.types import SeverityLevel
from pact.groundtruth.extract import _as_date
from pact.groundtruth.geocode import _is_present, _normalize_name

_RT_REQUIRED_COLUMNS = ["state", "district", "survey_date", "rust_type", "severity_level"]

# C-01's rust_type enum (05-DATA-CONTRACTS.md) — the vocabulary a RustTracker
# export's rust_type must already be normalized to; unmapped values raise
# (R7), the same rule severity.py applies to severity_raw.
_VALID_RUST_TYPES = {"yellow", "brown", "black", "mixed", "none"}

_NEW_COLUMNS = [
    "rusttracker_matched",
    "rusttracker_rust_type",
    "rusttracker_severity_level",
    "rusttracker_survey_date",
    "rusttracker_agrees",
]


def crosscheck_rusttracker(records: gpd.GeoDataFrame, rt: pd.DataFrame) -> gpd.GeoDataFrame:
    """Match RustTracker observations to `records`, recording them alongside.

    A `rt` row matches a `records` row iff `state` and `district` both match
    (case/diacritic/whitespace-normalized, `geocode.py._normalize_name` —
    exact only, never fuzzy, same rule geocoding already applies) **and**
    `rt`'s `survey_date` falls inside the record's own `[valid_from,
    valid_to]` window (T-016) — this makes season agreement implicit, so
    `rt` carries no separate season column. When more than one `rt`
    observation matches the same record, the one whose `survey_date` is
    closest to the record's own anchor (`valid_from`) wins; ties broken by
    table order.

    Args:
        records: Primary surveillance table, C-01 shape, already geocoded
            (T-015) and windowed (T-016) — needs `state`, `district`,
            `rust_type`, `severity_level`, `valid_from`, `valid_to`.
        rt: RustTracker export, one row per survey observation: `state`,
            `district`, `survey_date` (date-like), `rust_type` (C-01
            vocabulary), `severity_level` (0-4). Pass an empty DataFrame
            when no export is available (the real current state — see
            module docstring) — every record is then correctly reported as
            unmatched, not silently skipped.

    Returns:
        `records` plus five columns, all describing the matched RustTracker
        observation: `rusttracker_matched` (bool), `rusttracker_rust_type`
        (str | None), `rusttracker_severity_level` (int | None, pandas
        nullable `Int64`), `rusttracker_survey_date` (date | None),
        `rusttracker_agrees` (bool | None — `None` iff unmatched).

    Raises:
        PactError: `rt` is non-empty but missing a required column, or
            contains a `rust_type`/`severity_level` outside the known
            vocabulary — never silently coerced or dropped (R7).
    """
    if not rt.empty:
        missing = [c for c in _RT_REQUIRED_COLUMNS if c not in rt.columns]
        if missing:
            raise PactError(
                f"RustTracker export missing required column(s): {missing}",
                stage="groundtruth_crosscheck",
                reason_code="rt_schema_invalid",
            )
        for rust_type in rt["rust_type"].unique():
            if rust_type not in _VALID_RUST_TYPES:
                raise PactError(
                    f"RustTracker export has unmapped rust_type {rust_type!r}",
                    stage="groundtruth_crosscheck",
                    reason_code="rt_unmapped_rust_type",
                )
        for level in rt["severity_level"].unique():
            try:
                SeverityLevel(int(level))
            except (ValueError, TypeError) as e:
                raise PactError(
                    f"RustTracker export has invalid severity_level {level!r}",
                    stage="groundtruth_crosscheck",
                    reason_code="rt_invalid_severity_level",
                ) from e

    rt = rt.copy()
    rt["_state_norm"] = rt["state"].map(_normalize_name)
    rt["_district_norm"] = rt["district"].map(_normalize_name)
    rt["_survey_date"] = rt["survey_date"].map(_as_date)

    rows: list[dict[Any, Any]] = []
    for _, row in records.iterrows():
        # A record geocoded only to state precision (T-015: district didn't
        # resolve) has no district to match on — unmatchable, not an error.
        state, district = row.get("state"), row.get("district")
        if _is_present(state) and _is_present(district):
            assert state is not None and district is not None  # narrowed by _is_present, for mypy
            candidates = rt[
                (rt["_state_norm"] == _normalize_name(state))
                & (rt["_district_norm"] == _normalize_name(district))
                & (rt["_survey_date"] >= row["valid_from"])
                & (rt["_survey_date"] <= row["valid_to"])
            ]
        else:
            candidates = rt.iloc[0:0]
        new: dict[str, Any] = {
            "rusttracker_matched": False,
            "rusttracker_rust_type": None,
            "rusttracker_severity_level": None,
            "rusttracker_survey_date": None,
            "rusttracker_agrees": None,
        }
        if not candidates.empty:
            best_idx = min(
                candidates.index,
                key=lambda idx: abs((candidates.loc[idx, "_survey_date"] - row["valid_from"]).days),
            )
            best = candidates.loc[best_idx]
            best_severity = int(best["severity_level"])
            new = {
                "rusttracker_matched": True,
                "rusttracker_rust_type": best["rust_type"],
                "rusttracker_severity_level": best_severity,
                "rusttracker_survey_date": best["_survey_date"],
                "rusttracker_agrees": (
                    best["rust_type"] == row["rust_type"] and best_severity == row["severity_level"]
                ),
            }
        rows.append({**row.to_dict(), **new})

    if not rows:
        return gpd.GeoDataFrame(
            columns=[*records.columns, *_NEW_COLUMNS], geometry="geometry", crs=records.crs
        )
    result_df = pd.DataFrame(rows)
    result_df["rusttracker_severity_level"] = result_df["rusttracker_severity_level"].astype(
        "Int64"
    )
    return gpd.GeoDataFrame(result_df, geometry="geometry", crs=records.crs)


def agreement_report(records: gpd.GeoDataFrame) -> dict[str, Any]:
    """Summarize RustTracker agreement over `crosscheck_rusttracker`'s output.

    Args:
        records: `crosscheck_rusttracker`'s output.

    Returns:
        `{"n_primary_records", "n_matched", "coverage_fraction",
        "overall_agreement_rate" (`None`, never a fabricated rate, when
        `n_matched == 0`), "by_season", "by_district"}` — the latter two
        `{key: {"n_matched", "agreement_rate"}}` — and `"disagreements"`, a
        list with both sources' `rust_type`/`severity_level` per record
        (DoD: cross-check is recorded alongside, never overwrites).

    Raises:
        PactError: `records` was not produced by `crosscheck_rusttracker`
            (missing `rusttracker_matched`).
    """
    if "rusttracker_matched" not in records.columns:
        raise PactError(
            "agreement_report requires crosscheck_rusttracker's output "
            "(missing rusttracker_matched column).",
            stage="groundtruth_crosscheck",
            reason_code="crosscheck_not_run",
        )

    matched = records[records["rusttracker_matched"]]
    n_total = len(records)
    n_matched = len(matched)

    disagreements = [
        {
            "record_id": r["record_id"],
            "season": r["season"],
            "district": r["district"],
            "primary_rust_type": r["rust_type"],
            "primary_severity_level": r["severity_level"],
            "rusttracker_rust_type": r["rusttracker_rust_type"],
            "rusttracker_severity_level": r["rusttracker_severity_level"],
        }
        for _, r in matched.iterrows()
        if not r["rusttracker_agrees"]
    ]

    def _rate_by(key: str) -> dict[Any, dict[str, Any]]:
        return {
            value: {
                "n_matched": len(group),
                "agreement_rate": float(group["rusttracker_agrees"].astype(bool).mean()),
            }
            for value, group in matched.groupby(key)
        }

    return {
        "n_primary_records": n_total,
        "n_matched": n_matched,
        "coverage_fraction": n_matched / n_total if n_total else 0.0,
        "overall_agreement_rate": (
            float(matched["rusttracker_agrees"].astype(bool).mean()) if n_matched else None
        ),
        "by_season": _rate_by("season"),
        "by_district": _rate_by("district"),
        "disagreements": disagreements,
    }
