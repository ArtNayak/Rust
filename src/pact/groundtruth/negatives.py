"""Matched negative sampling — M02, T-018.

Implements ADR-0012's strict-matching rule for negative controls: an
unmatched negative pool (e.g. "every unreported field-date") is the easiest
way this kind of study manufactures an inflated accuracy number, because the
model then learns geography or acquisition geometry instead of disease. A
"no rust observed" record only becomes a usable strict negative once it's
matched to a specific positive on season, district (same or adjacent),
reporting-window proximity, and Sentinel-1 relative orbit where that's
knowable — never merely because rust wasn't mentioned (ADR-0028, M02
failure modes: "absence of a report treated as absence of disease" is
forbidden).

Two things ADR-0012 asks for aren't derivable yet at this point in the
pipeline, and both are recorded honestly rather than faked:

- **Relative orbit.** `SurveillanceRecord` (C-01) carries no orbit field —
  that lives on `SceneInventory` (C-04), an M03 artifact not built until
  T-023+, after parcel/scene intersection. ADR-0012's own text is already
  conditional here ("...where possible; where not possible... orbit is
  recorded as a covariate") — treated as "not possible" for the whole
  corpus today. `matching_report` reports orbit/pass-direction balance as
  `None`, the honest current state, same precedent as T-017's zero
  RustTracker coverage — never silently omitted.
- **Sowing window.** A real per-record sowing-date estimate doesn't exist
  either (ADR-0007's fit is T-047, downstream of parcel/phenology data).
  The proxy used here is each record's own `valid_from` anchor (T-016),
  expressed as an offset from its Rabi season's own Nov-1 start
  (`_reporting_offset_days` — deliberately not raw day-of-year, which wraps
  incorrectly across the Dec-31/Jan-1 boundary a Rabi season straddles).
  ADR-0012's literal "±10 days" is applied to this proxy. Whichever task
  first joins a real per-parcel sowing estimate can swap the proxy inside
  `_reporting_offset_days` without touching the matching logic around it.

"Adjacent district with similar agroclimatic classification" also has no
agroclimatic-zone dataset in this project's declared architecture —
geometric adjacency (`.touches()` on T-014's district boundary layer) is
the operational proxy used instead.

See `PROGRESS.md` T-018 for the full decision trail.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any, cast

import geopandas as gpd
import pandas as pd
from omegaconf import DictConfig

from pact.groundtruth.boundaries import acquire_boundaries
from pact.groundtruth.extract import _as_date
from pact.groundtruth.geocode import _is_present, _normalize_name

# ADR-0012's own figure, applied to the reporting-offset proxy (see module
# docstring) pending a real per-parcel sowing-date estimate (T-047).
_DEFAULT_SOWING_WINDOW_TOLERANCE_DAYS = 10


def _season_start(season: int) -> date:
    """Rabi season `season` (start year, C-01 convention) begins ~Nov 1."""
    return date(season, 11, 1)


def _reporting_offset_days(row: pd.Series) -> int | None:
    """Days from the record's own Rabi season start (Nov 1) to its
    `valid_from` anchor (T-016) — the sowing-window proxy (module
    docstring). `None` if `season` or `valid_from` is missing.
    """
    season = row.get("season")
    valid_from = _as_date(row.get("valid_from"))
    if season is None or pd.isna(season) or valid_from is None:
        return None
    return (valid_from - _season_start(int(season))).days


def _district_adjacency(district_layer: gpd.GeoDataFrame) -> dict[str, set[str]]:
    """Normalized district name -> set of normalized names of districts
    sharing a border, from T-014's district boundary layer.

    ponytail: O(n^2) `.touches()` over ~700 India districts (a few hundred
    thousand geometry checks) — a one-time build, not a hot path. Swap to
    `gpd.sjoin(..., predicate="touches")` if this ever needs to scale to a
    much larger admin layer.
    """
    names = district_layer["shapeName"].map(_normalize_name).tolist()
    geoms = district_layer.geometry.tolist()
    adjacency: dict[str, set[str]] = defaultdict(set)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if geoms[i].touches(geoms[j]):
                adjacency[names[i]].add(names[j])
                adjacency[names[j]].add(names[i])
    return dict(adjacency)


def _district_match_type(
    pos_district: str | None, cand_district: str | None, adjacency: dict[str, set[str]]
) -> str | None:
    """`"exact"`, `"adjacent"`, or `None` — never a fuzzy guess (same rule
    `geocode.py`/ADR-0010 already apply to name matching elsewhere)."""
    if not _is_present(pos_district) or not _is_present(cand_district):
        return None
    assert pos_district is not None and cand_district is not None  # narrowed by _is_present
    pos_norm, cand_norm = _normalize_name(pos_district), _normalize_name(cand_district)
    if pos_norm == cand_norm:
        return "exact"
    if cand_norm in adjacency.get(pos_norm, set()):
        return "adjacent"
    return None


def build_matched_negatives(
    positives: gpd.GeoDataFrame, all_records: gpd.GeoDataFrame, cfg: DictConfig
) -> gpd.GeoDataFrame:
    """Strict negative pool per ADR-0012: every returned row is an
    explicitly `rust_type == "none"` record from `all_records`, matched to
    at least one row of `positives` on season, district (same or adjacent),
    and reporting-window proximity (module docstring's sowing-window
    proxy). Relative orbit is never checked — not knowable yet (module
    docstring).

    Args:
        positives: Disease-positive records (`rust_type` in `{"yellow",
            "brown", "black", "mixed"}`), C-01 shape.
        all_records: The full record table `positives` was drawn from —
            candidate negatives are `all_records` rows with
            `rust_type == "none"`.
        cfg: Composed config with `data.matching.
            sowing_window_tolerance_days` (`configs/data/groundtruth.yaml`)
            and `data.boundaries.*` (for `acquire_boundaries`).

    Returns:
        `all_records` rows that matched, plus `negative_pool` (always
        `"matched"`), `match_district_type` (`"exact"`/`"adjacent"`), and
        `matched_positive_ids` (list[str], every positive `record_id` this
        negative satisfied criteria against — bookkeeping, not part of
        C-01, same precedent as T-015/T-016/T-017's own review columns).
    """
    matching_cfg = cfg.data.get("matching", {})
    tolerance_days = int(
        matching_cfg.get("sowing_window_tolerance_days", _DEFAULT_SOWING_WINDOW_TOLERANCE_DAYS)
    )
    candidates = all_records[all_records["rust_type"] == "none"]
    district_layer = acquire_boundaries(cfg)["district"]
    adjacency = _district_adjacency(district_layer)

    matched: dict[Any, dict[str, Any]] = {}
    for _, pos in positives.iterrows():
        pos_offset = _reporting_offset_days(pos)
        if pos_offset is None:
            continue
        for idx, cand in candidates.iterrows():
            if pos["season"] != cand["season"]:
                continue
            district_type = _district_match_type(
                pos.get("district"), cand.get("district"), adjacency
            )
            if district_type is None:
                continue
            cand_offset = _reporting_offset_days(cand)
            if cand_offset is None or abs(pos_offset - cand_offset) > tolerance_days:
                continue
            info = matched.setdefault(idx, {"district_type": district_type, "positive_ids": []})
            if district_type == "exact":
                info["district_type"] = "exact"
            info["positive_ids"].append(pos.get("record_id"))

    cols = [*all_records.columns, "negative_pool", "match_district_type", "matched_positive_ids"]
    if not matched:
        return gpd.GeoDataFrame(columns=cols, geometry="geometry", crs=all_records.crs)

    result = candidates.loc[list(matched)].copy()
    result["negative_pool"] = "matched"
    result["match_district_type"] = [matched[i]["district_type"] for i in result.index]
    result["matched_positive_ids"] = [matched[i]["positive_ids"] for i in result.index]
    return gpd.GeoDataFrame(result, geometry="geometry", crs=all_records.crs)


def build_relaxed_negatives(
    positives: gpd.GeoDataFrame,
    all_records: gpd.GeoDataFrame,
    cfg: DictConfig,  # noqa: ARG001 - kept for API symmetry with build_matched_negatives
    matched: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    """Relaxed negative pool per ADR-0012: same season only — district
    adjacency, reporting-window proximity, and orbit are dropped. Still
    requires an explicitly `rust_type == "none"` record: "absence of a
    report is not evidence of absence" is unconditional for every pool, not
    just the strict one.

    Excludes every `record_id` already in `matched`, so the strict and
    relaxed pools are disjoint — no single observation is ever counted as
    evidence in both reported pools (DoD: "kept separate").

    Args:
        positives: Disease-positive records, C-01 shape.
        all_records: The full record table.
        cfg: Unused — accepted for signature symmetry with
            `build_matched_negatives` (no relaxed-pool config exists).
        matched: `build_matched_negatives`'s output, for exclusion.

    Returns:
        `all_records` rows matched under the relaxed rule, plus
        `negative_pool` (always `"relaxed"`).
    """
    candidates = all_records[all_records["rust_type"] == "none"]
    if len(matched):
        candidates = candidates[~candidates["record_id"].isin(matched["record_id"])]
    positive_seasons = set(positives["season"])
    result = candidates[candidates["season"].isin(positive_seasons)].copy()
    result["negative_pool"] = "relaxed"
    return gpd.GeoDataFrame(result, geometry="geometry", crs=all_records.crs)


def _smd(a: pd.Series, b: pd.Series) -> float | None:
    """Standardized mean difference between two continuous samples. `None`
    if either sample has fewer than 2 non-null values or the pooled sd is
    zero — undefined, never fabricated as a spuriously perfect balance.
    """
    a, b = a.dropna().astype(float), b.dropna().astype(float)
    if len(a) < 2 or len(b) < 2:
        return None
    pooled_sd = ((a.std(ddof=1) ** 2 + b.std(ddof=1) ** 2) / 2) ** 0.5
    if not pooled_sd:
        return None
    return float((a.mean() - b.mean()) / pooled_sd)


def _distribution(series: pd.Series) -> dict[Any, int]:
    return {k: int(v) for k, v in series.value_counts(dropna=True).items()}


def _offsets(df: gpd.GeoDataFrame | pd.DataFrame) -> pd.Series:
    """`_reporting_offset_days` applied row-wise. `.apply(..., axis=1)` is
    typed `DataFrame | Series` by pandas-stubs (it can't know a
    scalar-returning func always collapses to a `Series`) — narrowed here
    once rather than `cast()` at every call site.
    """
    if not len(df):
        return pd.Series(dtype=float)
    return cast(pd.Series, df.apply(cast(Any, _reporting_offset_days), axis=1))


def matching_report(pos: gpd.GeoDataFrame, neg: gpd.GeoDataFrame) -> dict[str, Any]:
    """Covariate balance report — contract C-03.

    Args:
        pos: Positive records (the ones negatives were matched against).
        neg: Negative records, tagged with `negative_pool` (`build_
            matched_negatives`'s and/or `build_relaxed_negatives`'s
            output, concatenated — one or both pools may be present).

    Returns:
        Per-pool (`"matched"`, `"relaxed"`, whichever are present in
        `neg`): counts, sowing-proxy-DOY balance (mean/sd/SMD, `|SMD| >
        0.25` flagged per ADR-0012's verification clause), district/season
        distributions, `matched_positive_ids`-derived observation-count
        distribution (how many negatives each positive has), and the
        strict-matching criteria actually achieved
        (`match_district_type` counts, when present). `relative_orbit`/
        `pass_direction` distributions are always `None` — not knowable
        yet (module docstring), never fabricated.
    """
    pos_offsets = _offsets(pos)
    pools = sorted(neg["negative_pool"].dropna().unique()) if len(neg) else []

    by_pool: dict[str, Any] = {}
    for pool in pools:
        pool_neg = neg[neg["negative_pool"] == pool]
        neg_offsets = _offsets(pool_neg)
        smd = _smd(pos_offsets, neg_offsets)

        observation_counts: dict[str, int] = defaultdict(int)
        if "matched_positive_ids" in pool_neg.columns:
            for ids in pool_neg["matched_positive_ids"]:
                # NaN (a bare float), not an empty list, is what a relaxed-
                # pool row actually holds here once matched+relaxed pools
                # are concatenated for one report call (relaxed rows never
                # set this column) -- skip, don't assume list-shaped.
                if not isinstance(ids, list):
                    continue
                for pid in ids:
                    observation_counts[pid] += 1

        by_pool[pool] = {
            "n": int(len(pool_neg)),
            "sowing_proxy_doy": {
                "positive_mean": _mean_or_none(pos_offsets),
                "positive_sd": _sd_or_none(pos_offsets),
                "negative_mean": _mean_or_none(neg_offsets),
                "negative_sd": _sd_or_none(neg_offsets),
                "smd": smd,
                "flagged": smd is not None and abs(smd) > 0.25,
            },
            "district_distribution": _distribution(pool_neg["district"]),
            "season_distribution": _distribution(pool_neg["season"]),
            "relative_orbit_distribution": None,
            "pass_direction_distribution": None,
            "observation_count_distribution": dict(observation_counts),
            "criteria_achieved": (
                _distribution(pool_neg["match_district_type"])
                if "match_district_type" in pool_neg.columns
                else {}
            ),
        }

    return {
        "n_positive": int(len(pos)),
        "counts_by_pool": {pool: int(len(neg[neg["negative_pool"] == pool])) for pool in pools},
        "orbit_matchable": False,
        "positive_district_distribution": _distribution(pos["district"]) if len(pos) else {},
        "positive_season_distribution": _distribution(pos["season"]) if len(pos) else {},
        "by_pool": by_pool,
    }


def _mean_or_none(s: pd.Series) -> float | None:
    s = s.dropna()
    return float(s.astype(float).mean()) if len(s) else None


def _sd_or_none(s: pd.Series) -> float | None:
    s = s.dropna()
    return float(s.astype(float).std(ddof=1)) if len(s) > 1 else None
