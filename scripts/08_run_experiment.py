"""Run PACT on real folds, resumably — M16, T-087/T-088. Thin CLI; logic is in `pact.experiments`.

    uv run python scripts/08_run_experiment.py --out outputs/pact_val --split val
    uv run python scripts/08_run_experiment.py --out outputs/pact_test --split test --allow-test \
        --regimes r2_spatial,r3_temporal --fractions 1.0,0.5,0.25 --device cuda

For each (regime, fold) the 100%-label run searches once (validation bags only) and saves the
search; smaller label fractions reuse it. A (regime, fold, fraction, split) with a stored result is
skipped on re-run. Results are JSON lines, one per seed, in the B6 runner's shape.
"""

# ruff: noqa: E402, I001
from __future__ import annotations

import torch  # noqa: F401  (must precede pandas/geopandas on Windows)

import argparse
import json
import time
from pathlib import Path

import pandas as pd
from omegaconf import OmegaConf

from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.core.types import SplitRegime
from pact.experiments.runner import evaluate_pact_fold
from pact.featurestore.reader import read_parcel_obs
from pact.splits.regimes import load_folds

_LOGGER = get_logger(__name__)


def _init_for(a: argparse.Namespace, regime: str, fold_id: int) -> Path | None:
    """Pretrained start: the per-fold checkpoint under --init-dir (never another fold's)."""
    if a.init_dir:
        p = Path(a.init_dir) / f"{regime}_fold{fold_id}" / "last.pt"
        if not p.exists():
            raise SystemExit(f"no pretrained checkpoint for {regime} fold {fold_id}: {p}")
        return p
    return Path(a.init) if a.init else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--region", default="slice1_karnataka")
    ap.add_argument("--out", required=True)
    ap.add_argument("--split", choices=["val", "test"], default="val")
    ap.add_argument("--allow-test", action="store_true", help="required for --split test")
    ap.add_argument("--regimes", default="r1_random,r2_spatial,r3_temporal,r4_spatiotemporal")
    ap.add_argument("--fractions", default="1.0")
    ap.add_argument("--folds", default="", help="comma list of fold ids to run (default: all)")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--init", default="", help="pretraining checkpoint (last.pt) to start from")
    ap.add_argument(
        "--init-dir", default="", help="per-fold checkpoints: <dir>/<regime>_fold<k>/last.pt"
    )
    ap.add_argument("--tag", default="", help="model name stem written into the results")
    ap.add_argument("--ablation", default="", help="A1..A12: merge configs/ablation/<id>.yaml")
    ap.add_argument("--set", action="append", default=[], help="config override, key=value")
    a = ap.parse_args()

    cfg = load_config(
        overrides=[
            f"region={a.region}",
            "+splits.normalize.allow_degenerate_passthrough=true",
            "datasets.bag_window=calendar",
            "datasets.include_met=true",
            *a.set,
        ]
    )
    if a.ablation:
        OmegaConf.set_struct(cfg, False)
        cfg = OmegaConf.merge(cfg, OmegaConf.load(Path("configs/ablation") / f"{a.ablation}.yaml"))
    tag = a.tag or (f"pact_{a.ablation}" if a.ablation else "pact")
    paths = get_paths(cfg)
    bags = pd.read_parquet(paths.processed / "parcels" / f"{a.region}_bags.parquet").set_index(
        "bag_id"
    )
    obs = read_parcel_obs(paths, districts=sorted(bags.district.unique()))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    jl = out / f"results_{a.split}.jsonl"
    done: set[tuple[str, int, float]] = set()
    if jl.exists():
        for line in jl.read_text().splitlines():
            r = json.loads(line)
            done.add((r["regime"], r["fold_id"], round(float(r["label_fraction"]), 4)))
    fractions = [float(f) for f in a.fractions.split(",")]
    only = {int(f) for f in a.folds.split(",") if f != ""}
    t0 = time.time()
    for regime in a.regimes.split(","):
        for fold in load_folds(SplitRegime(regime), paths):
            if only and fold.fold_id not in only:
                continue
            sfile = out / f"search_{regime}_{fold.fold_id}.json"
            best = json.loads(sfile.read_text()) if sfile.exists() else None
            for frac in sorted(fractions, reverse=True):
                if (regime, fold.fold_id, round(frac, 4)) in done:
                    print("skip", regime, fold.fold_id, frac, flush=True)
                    continue
                t = time.time()
                res, meta = evaluate_pact_fold(
                    bags, obs, fold, cfg, paths,
                    label_fraction=frac, device=a.device, eval_split=a.split,
                    allow_test=a.allow_test, best_params=best,
                    init=_init_for(a, regime, fold.fold_id), model_name=tag,
                )  # fmt: skip
                if best is None:  # the 100%-label run searched; persist it for the other fractions
                    best = meta["best_params"]
                    sfile.write_text(json.dumps(best))
                with jl.open("a") as f:
                    for r in res:
                        f.write(
                            json.dumps(
                                {
                                    "model": r.model, "regime": r.regime, "fold_id": r.fold_id,
                                    "seed": r.seed, "label_fraction": frac, "eval_split": a.split,
                                    "metrics": r.metrics, "best_params": meta["best_params"],
                                    "predictions": r.predictions.to_dict("records"),
                                }
                            )
                            + "\n"
                        )  # fmt: skip
                ba = [round(r.metrics["balanced_accuracy"], 3) for r in res]
                print(
                    f"done {regime} fold {fold.fold_id} f={frac}: BA={ba} {time.time() - t:.0f}s",
                    flush=True,
                )
    print(f"ALL DONE {(time.time() - t0) / 3600:.2f}h", flush=True)


if __name__ == "__main__":
    main()
