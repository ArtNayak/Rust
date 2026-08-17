"""Thin CLI entry point for M03 acquisition — no logic (01-ARCHITECTURE.md §6).

Verifies CDSE credentials/connectivity per T-009's DoD, then live-verifies
`search_s1`/`search_s2` (T-022) against the same test AOI. Requires
`CDSE_USERNAME`/`CDSE_PASSWORD` set as OS environment variables — never
committed, never passed as arguments.

Usage: uv run python scripts/02_acquire.py
"""

from __future__ import annotations

import logging
from datetime import date

from shapely.geometry import box

from pact.acquisition.stac import check_connectivity, search_s1, search_s2
from pact.core.config import load_config
from pact.core.logging import get_logger

logger = get_logger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    n_scenes = check_connectivity(cfg)
    logger.info("CDSE connectivity verified: %d scene(s) found for test AOI.", n_scenes)

    aoi = box(*cfg.data.test_aoi.bbox)
    start = date.fromisoformat(str(cfg.data.test_aoi.start))
    end = date.fromisoformat(str(cfg.data.test_aoi.end))
    s1_scenes = search_s1(aoi, start, end, cfg)
    logger.info("search_s1: %d scene(s) for test AOI.", len(s1_scenes))
    s2_scenes = search_s2(aoi, start, end, cfg)
    logger.info("search_s2: %d scene(s) for test AOI.", len(s2_scenes))


if __name__ == "__main__":
    main()
