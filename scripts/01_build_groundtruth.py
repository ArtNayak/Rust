#!/usr/bin/env python
"""CLI entry point: build the M02 groundtruth corpus — T-011, T-012, T-014, T-015, T-016, T-017.

Thin wrapper only — all logic lives in `pact.groundtruth.collect`,
`pact.groundtruth.extract`, `pact.groundtruth.boundaries`,
`pact.groundtruth.geocode`, and `pact.groundtruth.crosscheck`
(`01-ARCHITECTURE.md`: "scripts/ — thin CLI entry points only, no logic").
Collection and boundary acquisition touch the network; extraction,
geocoding, temporal-window assignment, and RustTracker cross-check do not.
Not run by pytest (ADR-0024).
"""

from __future__ import annotations

import logging
from typing import cast

import geopandas as gpd
import pandas as pd

from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.groundtruth.boundaries import acquire_boundaries, flag_reorganized_districts
from pact.groundtruth.collect import collect_newsletters, coverage_report
from pact.groundtruth.crosscheck import agreement_report, crosscheck_rusttracker
from pact.groundtruth.extract import assign_validity_window, extract_all
from pact.groundtruth.geocode import combine_boundary_levels, geocode_table
from pact.groundtruth.negatives import (
    build_matched_negatives,
    build_relaxed_negatives,
    matching_report,
)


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

    positives = crosschecked[crosschecked["rust_type"] != "none"]
    matched_negatives = build_matched_negatives(positives, crosschecked, cfg)
    relaxed_negatives = build_relaxed_negatives(positives, crosschecked, cfg, matched_negatives)
    neg_report = matching_report(
        positives, pd.concat([matched_negatives, relaxed_negatives], ignore_index=True)
    )
    logger.info(
        "Matched negatives: %d strict, %d relaxed (of %d positives).",
        neg_report["counts_by_pool"].get("matched", 0),
        neg_report["counts_by_pool"].get("relaxed", 0),
        neg_report["n_positive"],
    )


if __name__ == "__main__":
    main()
