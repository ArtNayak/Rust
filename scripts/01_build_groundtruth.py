#!/usr/bin/env python
"""CLI entry point: build the M02 groundtruth corpus — T-011, T-012, T-014,
T-015, T-016, T-017, T-018, T-021.

Thin wrapper only — all logic lives in `pact.groundtruth.collect`,
`pact.groundtruth.extract`, `pact.groundtruth.boundaries`,
`pact.groundtruth.geocode`, `pact.groundtruth.crosscheck`,
`pact.groundtruth.severity`, `pact.groundtruth.negatives`, and
`pact.evaluation.statistics`
(`01-ARCHITECTURE.md`: "scripts/ — thin CLI entry points only, no logic").
Collection and boundary acquisition touch the network; everything else does
not. Not run by pytest (ADR-0024).

**No real `Bag` (C-02) is built here.** `build_bags` needs real parcel
geometry, and none exists anywhere in this repo yet (T-041, Geometry QC,
is not done; `data/processed/parcels/` is empty). The only parcel table
that exists — `tests/fixtures`' synthetic 5-square unit-test fixture — is
nowhere near real record locations, and running `build_bags` against it
would fabricate a bag count, not compute one (`CLAUDE.md` R7). Gate G1's
bag-count criteria are therefore reported against an explicit **upper-bound
proxy**: every record that would pass `build_bags`'s own `usable` filter
(`rust_type != "none"` or a tagged `negative_pool`) — real bags can only be
fewer than this, never more, since some records may intersect zero
parcels. See `PROGRESS.md`'s T-021 entry.
"""

from __future__ import annotations

import argparse
import logging
import shutil
from pathlib import Path
from typing import cast

import geopandas as gpd
import pandas as pd

from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.evaluation.statistics import minimum_detectable_effect
from pact.groundtruth.boundaries import (
    acquire_boundaries,
    flag_reorganized_districts,
    rank_districts,
)
from pact.groundtruth.collect import collect_newsletters, coverage_report
from pact.groundtruth.corrections import apply_corrections, load_corrections
from pact.groundtruth.crosscheck import agreement_report, crosscheck_rusttracker
from pact.groundtruth.extract import assign_validity_window, extract_all
from pact.groundtruth.geocode import combine_boundary_levels, geocode_table
from pact.groundtruth.negatives import (
    build_matched_negatives,
    build_relaxed_negatives,
    matching_report,
)
from pact.groundtruth.severity import normalize_severity_table

# ADR-0021's power table implies this rate throughout (25/100, 50/200,
# 100/400, 200/800) — there is no *observed* discordant rate before any
# model is trained, so this planning assumption is used until T-063 has
# real B6/PACT predictions to compute one from. See PROGRESS.md T-021.
_ASSUMED_DISCORDANT_RATE = 0.25
# 06-EXPERIMENT-PROTOCOL.md §4: "Folds: 5 per regime" — frozen, not a guess.
_N_FOLDS = 5


_CORRECTIONS_YAML = (
    Path(__file__).resolve().parent.parent / "configs/data/groundtruth_corrections.yaml"
)


def _write_quarantine(cfg, quarantined: gpd.GeoDataFrame) -> None:
    if len(quarantined):
        dest = get_paths(cfg).quarantine / "groundtruth" / "corrections_quarantined.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        quarantined.to_parquet(dest)


def corrections_only() -> None:
    """Re-apply `groundtruth_corrections.yaml` to the persisted records (T-127).

    Always starts from `records_geocoded_uncorrected.parquet` (copied from the
    current artifact the first time), so it is idempotent. No network, no
    re-extraction. Re-run `04_build_parcels.py --stage bags` afterwards.
    """
    cfg = load_config(["data=groundtruth"])
    gt_dir = get_paths(cfg).interim / "groundtruth"
    pristine, current = (
        gt_dir / "records_geocoded_uncorrected.parquet",
        gt_dir / "records_geocoded.parquet",
    )
    if not pristine.exists():
        shutil.copy2(current, pristine)
    boundaries = combine_boundary_levels(acquire_boundaries(cfg))
    records = gpd.read_parquet(pristine)
    corrected, quarantined = apply_corrections(
        records, load_corrections(_CORRECTIONS_YAML), boundaries
    )
    corrected.to_parquet(current)
    _write_quarantine(cfg, quarantined)
    print(f"records {len(records)} -> {len(corrected)} (quarantined {len(quarantined)})")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logger = get_logger(__name__)

    cfg = load_config(["data=groundtruth"])
    manifest = collect_newsletters(cfg)
    logger.info("Collected %d newsletter issues.", len(manifest))

    # coverage_report measures Wheat Crop Health Newsletter coverage
    # specifically (Q3) — exclude supplementary sources added by hand
    # (e.g. "mehtaensis", a different six-monthly series; see PROGRESS.md
    # T-011 addendum) so they don't distort the season counts.
    newsletter_rows = manifest[manifest["source"] != "mehtaensis"]
    report = coverage_report(
        newsletter_rows,
        season_start=cfg.data.seasons.start,
        season_end=cfg.data.seasons.end,
        min_fraction=cfg.data.min_coverage_fraction,
        expected_per_season=cfg.data.expected_issues_per_season,
    )
    for season, stats in report["by_season"].items():
        logger.info(
            "Season %d-%d: %d issues (%.0f%% of expected)%s",
            season,
            season + 1,
            stats["issue_count"],
            stats["coverage_fraction"] * 100,
            " — DROP (below coverage threshold)" if stats["drop"] else "",
        )
    if report["seasons_dropped"]:
        logger.warning("Seasons dropped for insufficient coverage: %s", report["seasons_dropped"])

    newsletter_dir = get_paths(cfg).raw / "groundtruth" / "newsletters"
    observations = extract_all(newsletter_dir, cfg)
    n_review = int(observations["needs_review"].sum())
    logger.info(
        "Extracted %d raw observations from %d issues (%d flagged for manual review).",
        len(observations),
        observations["issue_id"].nunique(),
        n_review,
    )

    boundaries = acquire_boundaries(cfg)
    for level, gdf in boundaries.items():
        logger.info("Loaded %d %s boundary features.", len(gdf), level)
    reorganized = flag_reorganized_districts(cfg)
    if not reorganized.empty:
        logger.warning(
            "Reorganization-affected districts in the study period: %s",
            reorganized["district"].tolist(),
        )

    combined_boundaries = combine_boundary_levels(boundaries)
    review_path = get_paths(cfg).interim / "groundtruth" / "geocode_review.csv"
    geocoded = geocode_table(observations, combined_boundaries, review_path=review_path)
    n_needs_review = int(geocoded["geocode_needs_review"].sum()) if len(geocoded) else 0
    logger.info(
        "Geocoded %d/%d observations (%d partial matches flagged for review).",
        len(geocoded),
        len(observations),
        n_needs_review,
    )

    windowed = assign_validity_window(geocoded, manifest, cfg)
    n_temporal_review = int(windowed["temporal_needs_review"].sum()) if len(windowed) else 0
    logger.info(
        "Assigned temporal validity windows to %d records (%d implausible "
        "survey dates flagged for review).",
        len(windowed),
        n_temporal_review,
    )

    rt_path = get_paths(cfg).raw / "groundtruth" / "rusttracker" / "export.csv"
    if rt_path.exists():
        rt = pd.read_csv(rt_path, parse_dates=["survey_date"])
        rt["survey_date"] = rt["survey_date"].dt.date
    else:
        # T-017: no live or archived RustTracker export has been obtainable
        # as of 2026-08-16 (see crosscheck.py module docstring / PROGRESS.md).
        # An empty export still runs the real cross-check, correctly
        # reporting zero secondary-source coverage rather than skipping it.
        logger.warning(
            "No RustTracker export at %s; cross-check will report zero secondary-source coverage.",
            rt_path,
        )
        rt = pd.DataFrame(
            columns=["state", "district", "survey_date", "rust_type", "severity_level"]
        )
    # assign_validity_window is typed pd.DataFrame -> pd.DataFrame (T-016),
    # but the real object flowing through since geocode_table is a
    # GeoDataFrame — cast, not a runtime conversion.
    crosschecked = crosscheck_rusttracker(cast(gpd.GeoDataFrame, windowed), rt)
    report = agreement_report(crosschecked)
    agreement_str = (
        f"{report['overall_agreement_rate']:.2f}"
        if report["overall_agreement_rate"] is not None
        else "n/a"
    )
    logger.info(
        "RustTracker cross-check: %d/%d records matched (%.0f%% coverage); "
        "overall agreement rate: %s.",
        report["n_matched"],
        report["n_primary_records"],
        report["coverage_fraction"] * 100,
        agreement_str,
    )

    # T-021 (closes OBS-004): every C-01 record needs severity_level before
    # bags or the label budget can be evaluated — normalize_severity_table
    # quarantines (not raises on) any unmapped severity string, so one bad
    # record from a real corpus run doesn't abort the whole script.
    # normalize_severity_table is typed pd.DataFrame -> pd.DataFrame (it
    # only adds columns, per-row), but the real object is a GeoDataFrame,
    # same cast precedent as `windowed` above.
    severity_normalized, severity_quarantined = normalize_severity_table(crosschecked)
    severity_normalized = cast(gpd.GeoDataFrame, severity_normalized)
    if len(severity_quarantined):
        logger.warning(
            "Quarantined %d/%d records: unmapped or missing severity text (reason codes: %s).",
            len(severity_quarantined),
            len(crosschecked),
            severity_quarantined["reason_code"].value_counts().to_dict(),
        )

    # T-127: dated, source-evidenced corrections (header attribution, spurious
    # negations) — before negatives are built, so the pools see corrected labels.
    corrected, quarantined = apply_corrections(
        severity_normalized, load_corrections(_CORRECTIONS_YAML), combined_boundaries
    )
    severity_normalized = cast(gpd.GeoDataFrame, corrected)
    _write_quarantine(cfg, quarantined)
    logger.info("Applied corrections; quarantined %d record(s).", len(quarantined))

    # T-105 (fallback A, Gate G1 FAIL): Q2's data-driven district ranking
    # over the full geocoded corpus. Criterion (a) only — (b) S1 acquisition
    # density and (c) wheat area fraction have no data source yet (M03/
    # wheat-mask tasks not started); rank_districts records them as None,
    # never fabricated. configs/region/primary.yaml is populated from this
    # ranking's full district list — see PROGRESS.md T-105 for why "widen
    # until the strict pool reaches target" is already exhausted at this
    # (maximal, unrestricted) extent.
    ranking = rank_districts(severity_normalized)
    logger.info(
        "Q2 district ranking (criterion (a) only, %d districts): %s",
        len(ranking),
        ranking[["state", "district", "n_rust_observations"]].to_dict("records"),
    )

    positives = severity_normalized[severity_normalized["rust_type"] != "none"]
    matched_negatives = build_matched_negatives(positives, severity_normalized, cfg)
    relaxed_negatives = build_relaxed_negatives(
        positives, severity_normalized, cfg, matched_negatives
    )
    neg_report = matching_report(
        positives,
        cast(
            gpd.GeoDataFrame, pd.concat([matched_negatives, relaxed_negatives], ignore_index=True)
        ),
    )
    logger.info(
        "Matched negatives: %d strict, %d relaxed (of %d positives).",
        neg_report["counts_by_pool"].get("matched", 0),
        neg_report["counts_by_pool"].get("relaxed", 0),
        neg_report["n_positive"],
    )

    # Persist the geocoded + windowed + severity-normalized C-01 records
    # (positives + negative-pool-tagged negatives) so `04_build_parcels.py`'s
    # `stage_bags` can call `build_bags` against a real parcel set. This is
    # the artifact OBS-004 flagged as computed-then-thrown-away.
    records = cast(
        "gpd.GeoDataFrame",
        pd.concat([positives, matched_negatives, relaxed_negatives], ignore_index=True),
    )
    records_path = get_paths(cfg).interim / "groundtruth" / "records_geocoded.parquet"
    records_path.parent.mkdir(parents=True, exist_ok=True)
    records.to_parquet(records_path)
    logger.info(
        "Wrote %d geocoded records (%d positive, %d negative) → %s",
        len(records),
        len(positives),
        len(matched_negatives) + len(relaxed_negatives),
        records_path,
    )

    # --- T-021: Gate G1 (label budget) evaluated with real numbers where
    # possible. Bag-count criteria use an upper-bound proxy, not a real bag
    # count — see the module docstring for why build_bags isn't called here.
    n_positive = int(neg_report["n_positive"])
    n_matched = int(neg_report["counts_by_pool"].get("matched", 0))
    n_relaxed = int(neg_report["counts_by_pool"].get("relaxed", 0))
    n_usable_proxy = n_positive + n_matched + n_relaxed
    n_moderate_or_severe_proxy = int((positives["severity_level"] >= 3).sum())
    n_geocode_recorded = (
        int(severity_normalized["geocode_precision"].notna().sum())
        if "geocode_precision" in severity_normalized.columns
        else 0
    )

    pooled_mde = minimum_detectable_effect(n_usable_proxy, _ASSUMED_DISCORDANT_RATE)
    per_fold_mde = minimum_detectable_effect(
        max(n_usable_proxy // _N_FOLDS, 1), _ASSUMED_DISCORDANT_RATE
    )

    logger.info("=== Gate G1 — Label budget (proxy: real numbers except bag count) ===")
    logger.info("Usable records (proxy upper bound on bags): %d (target >=300)", n_usable_proxy)
    logger.info(
        "Moderate-or-severe positives (proxy upper bound): %d (target >=80)",
        n_moderate_or_severe_proxy,
    )
    logger.info(
        "Matched (strict) negative pool: %d vs %d positives (target: pool >= positives)",
        n_matched,
        n_positive,
    )
    logger.info(
        "Records with geocode precision recorded: %d/%d",
        n_geocode_recorded,
        len(severity_normalized),
    )
    logger.info(
        "MDE (assumed %.0f%% discordant rate): pooled n=%d -> %.1f pts; per-fold n=%d -> %.1f pts",
        _ASSUMED_DISCORDANT_RATE * 100,
        n_usable_proxy,
        pooled_mde * 100,
        max(n_usable_proxy // _N_FOLDS, 1),
        per_fold_mde * 100,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corrections-only", action="store_true", help="re-apply corrections only")
    if ap.parse_args().corrections_only:
        corrections_only()
    else:
        main()
