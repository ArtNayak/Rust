#!/usr/bin/env python
"""CLI entry point: build the M02 groundtruth corpus — T-011, T-012, T-014.

Thin wrapper only — all logic lives in `pact.groundtruth.collect`,
`pact.groundtruth.extract`, and `pact.groundtruth.boundaries`
(`01-ARCHITECTURE.md`: "scripts/ — thin CLI entry points only, no logic").
Collection and boundary acquisition touch the network; extraction does
not. Not run by pytest (ADR-0024).
"""

from __future__ import annotations

import logging

from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.groundtruth.boundaries import acquire_boundaries, flag_reorganized_districts
from pact.groundtruth.collect import collect_newsletters, coverage_report
from pact.groundtruth.extract import extract_all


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


if __name__ == "__main__":
    main()
