"""Thin CLI entry point for M03 acquisition — no logic (01-ARCHITECTURE.md §6).

Verifies CDSE credentials/connectivity per T-009's DoD. Requires
`CDSE_USERNAME`/`CDSE_PASSWORD` set as OS environment variables — never
committed, never passed as arguments.

Usage: uv run python scripts/02_acquire.py
"""

from __future__ import annotations

import logging

from pact.acquisition.stac import check_connectivity
from pact.core.config import load_config
from pact.core.logging import get_logger

logger = get_logger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    n_scenes = check_connectivity(cfg)
    logger.info("CDSE connectivity verified: %d scene(s) found for test AOI.", n_scenes)


if __name__ == "__main__":
    main()
