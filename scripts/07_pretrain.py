"""Fold-restricted structured MAE pretraining + linear probe — M14, T-074/T-075. Thin CLI.

    uv run python scripts/07_pretrain.py --out outputs/pretrain --regimes r2_spatial --epochs 30 \
      --device cuda

For each (regime, fold): build the fold's unlabelled corpus (T-071; train domain only, val/test
bag parcels excluded), pretrain a fresh PACT (checkpoint `last.pt`, MLflow, wall-clock), then
measure (a) held-out cross-modal translation r on the fold's VALIDATION bag parcels and (b) the
frozen-encoder linear probe on validation bags. Nothing here opens a test bag.
"""

# ruff: noqa: E402, I001
from __future__ import annotations

import torch  # noqa: F401  (must precede pandas/geopandas on Windows)

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.core.types import SplitRegime
from pact.datasets.bagset import BagDataset
from pact.datasets.tokenize import tokenize_parcel
from pact.featurestore.reader import read_parcel_obs
from pact.models.pact.model import PACT
from pact.splits.build import load_fold_overlay, merge_fold_overlay
from pact.splits.normalize import load_normalizer
from pact.splits.regimes import load_folds
from pact.training.finetune import bag_embedder
from pact.training.pretrain import (
    build_pretrain_corpus,
    linear_probe,
    pretrain,
    translation_report,
)

_LOGGER = get_logger(__name__)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--region", default="slice1_karnataka")
    ap.add_argument("--out", required=True)
    ap.add_argument("--regimes", default="r2_spatial,r3_temporal")
    ap.add_argument("--folds", default="")
    ap.add_argument("--epochs", type=int, default=0, help="override pretrain.epochs (0 = config)")
    ap.add_argument("--batch-size", type=int, default=0)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()

    ov = [
        f"region={a.region}",
        "+splits.normalize.allow_degenerate_passthrough=true",
        "datasets.bag_window=calendar",
        "datasets.include_met=true",
        # the corpus floor of ADR-0017 (1e5) is far above this store; the run reports its size
        "datasets.min_pretrain_parcel_seasons=1",
        *a.set,
    ]
    if a.epochs:
        ov.append(f"pretrain.epochs={a.epochs}")
    if a.batch_size:
        ov.append(f"pretrain.batch_size={a.batch_size}")
    cfg = load_config(overrides=ov)
    paths = get_paths(cfg)
    bags = pd.read_parquet(paths.processed / "parcels" / f"{a.region}_bags.parquet").set_index(
        "bag_id"
    )
    base_obs = read_parcel_obs(paths, districts=sorted(bags.district.unique()))
    out = Path(a.out)
    only = {int(f) for f in a.folds.split(",") if f != ""}
    for regime in a.regimes.split(","):
        for fold in load_folds(SplitRegime(regime), paths):
            if only and fold.fold_id not in only:
                continue
            res_file = out / f"{regime}_fold{fold.fold_id}" / "report.json"
            if res_file.exists():
                print("skip", regime, fold.fold_id, flush=True)
                continue
            t0 = time.time()
            norm = load_normalizer(regime, fold.fold_id, paths)
            obs = merge_fold_overlay(base_obs, load_fold_overlay(regime, fold.fold_id, paths))
            corpus = build_pretrain_corpus(
                obs.loc[obs["modality"] != "met"], bags.reset_index(), fold, norm, cfg
            )
            torch.manual_seed(int(cfg.seed))
            model = PACT(cfg.model).to(a.device)
            run_dir = out / f"{regime}_fold{fold.fold_id}"
            res = pretrain(cfg, fold, corpus, model, run_dir, tracking_uri=f"file:{out / 'mlruns'}")
            # held-out translation on the fold's VALIDATION bag parcels (never in the corpus)
            ds = BagDataset(bags.reset_index(), obs, fold, "val", norm, cfg)
            val_parcels = sorted({p for b in range(len(ds)) for p in ds[b].parcel_ids})
            grp = {str(k): g for k, g in obs[obs["modality"] != "met"].groupby("parcel_id")}
            seqs = [tokenize_parcel(grp[p], cfg, norm) for p in val_parcels if p in grp]
            tr = translation_report(model, seqs, cfg, a.device)
            probe = linear_probe(
                bag_embedder(model, a.device), fold, bags.reset_index(), obs, norm, cfg
            )
            rep = {
                "regime": regime, "fold_id": fold.fold_id, "corpus_parcel_seasons": len(corpus),
                "n_unanchored": corpus.n_unanchored, "epochs": res.epochs_run,
                "final_losses": res.history[-1], "first_losses": res.history[0],
                "wall_clock_s": res.wall_clock_s, "translation": tr, "probe": probe,
                "n_val_parcels": len(seqs),
            }  # fmt: skip
            res_file.write_text(json.dumps(rep, default=float, indent=1))
            elapsed = time.time() - t0
            print(
                f"done {regime} fold {fold.fold_id}: {tr} probe={probe} {elapsed:.0f}s", flush=True
            )


if __name__ == "__main__":
    main()
