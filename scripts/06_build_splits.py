"""Build the five split regimes end to end — M12, T-118 (closes OBS-032).

Thin CLI (`01-ARCHITECTURE.md` §6). All sequencing lives in `splits.build`;
this file only loads the artifacts and calls `build_all_splits`.

    uv run python scripts/06_build_splits.py --region slice1_karnataka
    uv run python scripts/06_build_splits.py --region slice1_karnataka --regime R2
"""

from __future__ import annotations

import argparse
import logging

import geopandas as gpd
import pandas as pd

from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.core.types import SplitRegime
from pact.featurestore.reader import read_parcel_obs
from pact.splits.build import build_all_splits

_LOGGER = get_logger(__name__)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--region", default="slice1_karnataka")
    ap.add_argument("--regime", choices=[*(r.value for r in SplitRegime), "all"], default="all")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    overrides = [f"region={args.region}"]
    # A provisional slice store may leave a covered feature constant or absent
    # (e.g. the GEE pilot never computes `dpsvi`; `cloud_proximity_px` is a
    # thresholded proxy). Let fit_normalizer store an identity transform for
    # those rather than abort — never on a production build.
    if load_config(overrides=overrides).region.get("provisional"):
        overrides.append("+splits.normalize.allow_degenerate_passthrough=true")
    cfg = load_config(overrides=overrides)
    paths = get_paths(cfg)
    prefix = str(cfg.region.name)

    bags = pd.read_parquet(paths.processed / "parcels" / f"{prefix}_bags.parquet")
    parcels = gpd.read_parquet(paths.processed / "parcels" / f"{prefix}_parcels_anchored.parquet")
    obs = read_parcel_obs(
        paths,
        districts=list(cfg.region.districts),
        seasons=[int(s) for s in cfg.region.seasons],
    )
    _LOGGER.info("loaded %d bags, %d parcels, %d obs rows", len(bags), len(parcels), len(obs))

    regimes = None if args.regime == "all" else [SplitRegime(args.regime)]
    results = build_all_splits(bags, obs, parcels, cfg, paths, regimes=regimes)
    for regime, reports in results.items():
        n_pass = sum(r.passed for r in reports)
        _LOGGER.info(
            "%s: %d fold(s), %d/%d leakage-audit PASS", regime, len(reports), n_pass, len(reports)
        )


if __name__ == "__main__":
    main()
