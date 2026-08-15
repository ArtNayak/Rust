#!/usr/bin/env python
"""CLI entry point: collect ICAR-IIWBR newsletters and report coverage — T-011.

Thin wrapper only — all logic lives in `pact.groundtruth.collect`
(`01-ARCHITECTURE.md`: "scripts/ — thin CLI entry points only, no logic").
Touches the network; not run by pytest (ADR-0024).
"""

from __future__ import annotations

import logging

from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.groundtruth.collect import collect_newsletters, coverage_report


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


if __name__ == "__main__":
    main()
