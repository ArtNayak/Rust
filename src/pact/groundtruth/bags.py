"""Bag construction — M02, T-020, ADR-0009.

Turns `SurveillanceRecord`s (C-01: positives, plus negatives already tagged
with a `negative_pool` by `negatives.py`'s `build_matched_negatives`/
`build_relaxed_negatives`) into `Bag`s (C-02) for multiple-instance learning:
"Bag = one survey unit x one reporting window" (ADR-0009). One bag per input
record here -- no task declares a rule for splitting one record's window
into several, so none is built (YAGNI); `window_idx` is always `0`.

An instance is one parcel whose geometry genuinely intersects the record's
geocoded survey-unit polygon -- a real spatial join against whatever
`parcels` the caller supplies, not a hardcoded broadcast. That is what lets
this same function satisfy the task's own note, "Parcel intersection
completes after T-041; build against a placeholder parcel set and re-run":
call it now with a placeholder/incomplete parcel table, call it again with
the real one once T-041 lands, no code fork either time. A record whose
polygon intersects zero available parcels is excluded (C-02 requires
`n_instances >= 1`) -- counted and logged, never silently dropped
(ADR-0028's record-level quarantine pattern).

Two C-02 columns have no real source yet at this point in the pipeline, and
both are documented placeholders rather than fabricated values, the same
honesty precedent `negatives.py` (T-018) set for its own proxies:

- **`tau_start`/`tau_end`.** C-02 defines these as "observation window in
  GDD", but accumulated thermal time doesn't exist until T-036 (GDD, P2)
  and T-048 (thermal-time axis, P3) -- both undone. The value stored here is
  a **calendar-day offset from the record's own Rabi-season start (Nov 1)**
  -- days, not GDD -- reusing `negatives.py`'s `_season_start`/`extract.py`'s
  `_as_date`. Recompute via T-048's `reindex_to_tau`/`thermal_time_axis`
  once they exist; this table is expected to be rebuilt then, same as after
  T-041.
- **`prevalence_stratum`.** Its real owner is `M10.peer.py`'s
  `prevalence_stratum(bag_id, records)` (T-051, DONE). The placeholder here
  is a median split on each (district, season)'s own rust-positive rate
  within the input `records` -- no arbitrary threshold constant, just
  "above or below the observed median" -- the same algorithm T-051's
  function applies, generalized to that module's `is_positive`/`bag_id`
  shape. **This is permanent, not a stopgap awaiting a call-site swap**:
  `groundtruth` (M02, Phase P1, fold-agnostic) importing `references` (M10,
  Phase P3, fold-aware) would go against `01-ARCHITECTURE.md` Sec.6's
  downward-only import direction, and `build_bags` runs before parcels/
  phenology/folds exist anyway -- M10's own dependencies aren't built yet
  at this point in the pipeline. Real fix is a future bag-rebuild pass once
  those exist (post-Gate-G2/G3, same "expected to be rebuilt then" as
  `tau_start`/`tau_end` below), calling the real function then. See
  PROGRESS.md OBS-030.

`has_fallback_anchor` is always `False` this pass: no phenology fit exists
yet (T-046-T-049, P3), so nothing could have used a fallback anchor.

The no-overlap invariant ("no parcel appears in two bags with overlapping
`[tau_start, tau_end]` for the same season", C-02) is enforced directly: a
claims table tracks which windows have already taken each (season,
parcel_id); a later, overlapping-window bag's claim on an already-claimed
parcel is dropped, not double-counted -- processing order is a sort by
`record_id`, so this is deterministic.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, cast

import geopandas as gpd
import pandas as pd
from omegaconf import DictConfig

from pact.core.logging import get_logger
from pact.groundtruth.extract import _as_date
from pact.groundtruth.negatives import _season_start

_BAG_COLUMNS = [
    "bag_id",
    "record_id",
    "state",
    "district",
    "season",
    "tau_start",
    "tau_end",
    "date_start",
    "date_end",
    "label_severity",
    "label_binary",  # label_severity >= 3 (MODERATE+): the model label
    "is_positive",  # rust_type != "none" (ANY severity incl. TRACE/LOW): NOT the model label
    "scope_inferred",  # True/False for audited explicit negations, None = not audited (C-02)
    "negative_pool",
    "n_instances",
    "parcel_ids",
    "group_id",
    "prevalence_stratum",
    "has_fallback_anchor",
]


def _tau_window(season: int, valid_from: Any, valid_to: Any) -> tuple[float, float]:
    """Calendar-day-offset placeholder for `[tau_start, tau_end]` (module
    docstring) -- **days since Rabi-season start, not accumulated GDD**.
    """
    start = _season_start(season)
    vf, vt = _as_date(valid_from), _as_date(valid_to)
    assert vf is not None and vt is not None  # C-01 invariant: both non-null
    return float((vf - start).days), float((vt - start).days)


def _intervals_overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
    return a_start <= b_end and b_start <= a_end


def _prevalence_strata(records: gpd.GeoDataFrame) -> dict[Any, str]:
    """(district, season) -> "high"/"low", a median split on that group's
    own rust-positive rate within `records` (module docstring's placeholder
    for T-051's real per-parcel computation).
    """
    if not len(records):
        return {}
    rates = records.groupby(["district", "season"])["rust_type"].apply(
        lambda s: (s != "none").mean()
    )
    if not len(rates):
        return {}
    median_rate = rates.median()
    return {key: ("high" if rate >= median_rate else "low") for key, rate in rates.items()}


def _opt_bool(value: Any) -> bool | None:
    return None if value is None or pd.isna(value) else bool(value)


def build_bags(
    records: gpd.GeoDataFrame,
    parcels: gpd.GeoDataFrame,
    cfg: DictConfig,  # noqa: ARG001 - kept for API symmetry; no bag-construction config exists yet
) -> pd.DataFrame:
    """Build `Bag`s (C-02) from `records` and `parcels`.

    Args:
        records: `SurveillanceRecord`s (C-01 shape) -- positives
            (`rust_type != "none"`) plus negatives already tagged with a
            `negative_pool` by `negatives.py`. Untagged "no rust observed"
            rows (never matched/relaxed) are excluded -- C-02 requires
            `negative_pool` non-null for every negative.
        parcels: `Parcel`s (C-06 shape) -- placeholder or real (module
            docstring); reprojected to `records.crs` if the CRS differs.
        cfg: Composed config. Unused -- no bag-construction-specific value
            is declared anywhere yet.

    Returns:
        C-02-shaped `DataFrame`, one row per record that intersected at
        least one still-available parcel.
    """
    logger = get_logger(__name__)
    if not len(records):
        return pd.DataFrame(columns=_BAG_COLUMNS)

    neg_pool = (
        records["negative_pool"]
        if "negative_pool" in records.columns
        else pd.Series([None] * len(records), index=records.index)
    )
    usable = records[(records["rust_type"] != "none") | neg_pool.notna()].copy()
    n_untagged = len(records) - len(usable)
    if n_untagged:
        logger.info(
            "Excluding %d unmatched 'no rust observed' record(s) with no negative_pool tag.",
            n_untagged,
        )

    strata = _prevalence_strata(records)

    if (
        len(parcels)
        and parcels.crs is not None
        and usable.crs is not None
        and parcels.crs != usable.crs
    ):
        parcels = parcels.to_crs(usable.crs)

    claims: dict[tuple[Any, Any], list[tuple[float, float]]] = defaultdict(list)
    rows: list[dict[str, Any]] = []
    n_no_parcels = 0
    n_claimed_out = 0

    for _, rec in usable.sort_values("record_id").iterrows():
        season = int(rec["season"])
        tau_start, tau_end = _tau_window(season, rec["valid_from"], rec["valid_to"])

        candidates = parcels
        for col in ("state", "district", "season"):
            if len(candidates) and col in candidates.columns:
                candidates = candidates[candidates[col] == rec[col]]
        if len(candidates):
            candidates = candidates[candidates.geometry.intersects(rec["geometry"])]

        chosen: list[str] = []
        for _, parcel in candidates.sort_values("parcel_id").iterrows():
            key = (season, parcel["parcel_id"])
            if any(_intervals_overlap(tau_start, tau_end, s, e) for s, e in claims[key]):
                n_claimed_out += 1
                continue
            claims[key].append((tau_start, tau_end))
            chosen.append(parcel["parcel_id"])

        if not chosen:
            n_no_parcels += 1
            continue

        chosen.sort()
        severity = int(rec["severity_level"])
        rows.append(
            {
                "bag_id": f"{rec['record_id']}_0",
                "record_id": rec["record_id"],
                "state": rec["state"],
                "district": rec["district"],
                "season": season,
                "tau_start": tau_start,
                "tau_end": tau_end,
                "date_start": _as_date(rec["valid_from"]),
                "date_end": _as_date(rec["valid_to"]),
                "label_severity": severity,
                "label_binary": severity >= 3,
                "is_positive": rec["rust_type"] != "none",
                "scope_inferred": _opt_bool(rec.get("scope_inferred")),
                "negative_pool": rec.get("negative_pool"),
                "n_instances": len(chosen),
                "parcel_ids": chosen,
                "group_id": rec["record_id"],
                "prevalence_stratum": strata.get((rec["district"], season), "low"),
                "has_fallback_anchor": False,
            }
        )

    logger.info(
        "Built %d bags from %d usable records (%d excluded: no intersecting parcels; "
        "%d candidate parcel(s) already claimed by an overlapping-window bag).",
        len(rows),
        len(usable),
        n_no_parcels,
        n_claimed_out,
    )
    return pd.DataFrame(rows, columns=_BAG_COLUMNS)


def label_budget_report(bags: pd.DataFrame) -> dict[str, Any]:
    """Bag-count summary for Gate G1 (`docs/03-PHASES.md`) -- counts by
    severity, season, district, and negative pool, per T-020's DoD.
    Minimum detectable effect is a separate report, T-021's
    `minimum_detectable_effect`, not built here.

    Two *different* positive definitions are reported, never one called
    "positive" (they diverge on severity 1-2 bags, e.g. all of slice 2):

    - `n_is_positive` / `n_is_negative`: `is_positive` = a rust record of
      any severity (`rust_type != "none"`, so TRACE and LOW count).
    - `n_label_binary_positive` / `n_label_binary_negative`: `label_binary`
      = `label_severity >= 3` (MODERATE+, ADR-0010). **This is the label
      every model (B1-B6) trains and is scored on.**
    """
    if not len(bags):
        return {
            "n_bags": 0,
            "n_is_positive": 0,
            "n_is_negative": 0,
            "n_label_binary_positive": 0,
            "n_label_binary_negative": 0,
            "by_severity": {},
            "by_season": {},
            "by_district": {},
            "by_negative_pool": {},
        }
    negatives = bags[~bags["is_positive"]]
    return {
        "n_bags": int(len(bags)),
        "n_is_positive": int(bags["is_positive"].sum()),
        "n_is_negative": int((~bags["is_positive"]).sum()),
        "n_label_binary_positive": int(bags["label_binary"].sum()),
        "n_label_binary_negative": int((~bags["label_binary"]).sum()),
        "by_severity": {
            int(cast(int, k)): int(v) for k, v in bags["label_severity"].value_counts().items()
        },
        "by_season": {int(cast(int, k)): int(v) for k, v in bags["season"].value_counts().items()},
        "by_district": {str(k): int(v) for k, v in bags["district"].value_counts().items()},
        "by_negative_pool": {
            str(k): int(v) for k, v in negatives["negative_pool"].value_counts(dropna=True).items()
        },
    }
