# ruff: noqa  (scratch provenance copy, not linted)
"""Resumable real-data runner: B6 / SC1 / SC4 on the Karnataka corpus (T-069 rerun, T-092).

Scratch (R2). Writes to a NEW dir -- never touches scratch/t069_real_results (pre-jitter).
Resume: a (model, regime, fold_id) is done only if its rows carry "metrics" (not failures).
Usage: python scratch/run_karnataka_b6.py --model b6|sc1|sc4 --out DIR [--device cuda]
       [--regimes r1_random,...] [--smoke]   (--smoke: 1 trial, 2-3 epochs, 1 fold, 5 seeds)
"""

import torch  # noqa: F401  (must precede pandas/geopandas on Windows)
import argparse, json, time
from pathlib import Path
import pandas as pd
from pact.core.config import load_config
from pact.core.paths import get_paths
from pact.core.types import SplitRegime
from pact.featurestore.reader import read_parcel_obs
from pact.models.benchmark_b6 import DEFAULT_B3_FEATURE_COLS, evaluate_b6
from pact.models.shortcut import (
    SC1_WEATHER_ONLY_FEATURES,
    SC4_METADATA_ONLY_FEATURES,
    evaluate_sc1_weather_only,
    evaluate_sc4_metadata_only,
)
from pact.splits.regimes import load_folds

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True, choices=["b6", "sc1", "sc4"])
ap.add_argument("--out", required=True)
ap.add_argument("--device", default="cpu")
ap.add_argument("--regimes", default="r1_random,r2_spatial,r3_temporal,r4_spatiotemporal")
ap.add_argument("--smoke", action="store_true")
a = ap.parse_args()

from omegaconf import OmegaConf

cfg = load_config(
    overrides=["region=slice1_karnataka", "+splits.normalize.allow_degenerate_passthrough=true"]
)  # same as 06_build_splits.py for provisional (GEE) regions
OmegaConf.set_struct(cfg, False)
cfg.model.b6_benchmark = OmegaConf.load(
    "configs/model/b6_benchmark.yaml"
)  # code reads cfg.model.b6_benchmark
if a.smoke:
    cfg.model.b6_benchmark.n_trials = 1
    cfg.model.b6_benchmark.search_space.epochs = [2, 3]
paths = get_paths(cfg)
bags = pd.read_parquet("data/processed/parcels/slice1_karnataka_bags.parquet").set_index("bag_id")
obs = read_parcel_obs(paths, districts=sorted(bags.district.unique()))
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
jl = out / f"results_{a.model}.jsonl"
done = set()
if jl.exists():
    for line in jl.read_text().splitlines():
        r = json.loads(line)
        if "metrics" in r:
            done.add((r["regime"], r["fold_id"]))
fn = {
    "b6": lambda f: evaluate_b6(
        bags, obs, [f], cfg, feature_cols=DEFAULT_B3_FEATURE_COLS, device=a.device
    ),
    "sc1": lambda f: evaluate_sc1_weather_only(bags, obs, [f], cfg, device=a.device),
    "sc4": lambda f: evaluate_sc4_metadata_only(bags, obs, [f], cfg, device=a.device),
}[a.model]
t0 = time.time()
for reg in a.regimes.split(","):
    for fold in load_folds(SplitRegime(reg), paths)[: 1 if a.smoke else None]:
        if (reg, fold.fold_id) in done:
            print("skip", reg, fold.fold_id, flush=True)
            continue
        t = time.time()
        try:
            rs = fn(fold)
        except Exception as e:  # recorded as a failure row (never counts as done), then continue
            with jl.open("a") as f:
                f.write(
                    json.dumps(
                        {
                            "model": a.model,
                            "regime": reg,
                            "fold_id": fold.fold_id,
                            "error": f"{type(e).__name__}: {e}",
                        }
                    )
                    + "\n"
                )
            print("FAIL", reg, fold.fold_id, e, flush=True)
            continue
        with jl.open("a") as f:
            for r in rs:
                f.write(
                    json.dumps(
                        {
                            "model": r.model,
                            "regime": r.regime,
                            "fold_id": r.fold_id,
                            "seed": r.seed,
                            "metrics": r.metrics,
                            "predictions": r.predictions.to_dict("records"),
                        }
                    )
                    + "\n"
                )
        print(
            f"done {a.model} {reg} fold {fold.fold_id}: bal_acc={[round(r.metrics['balanced_accuracy'], 3) for r in rs]} {time.time() - t:.0f}s",
            flush=True,
        )
print(f"ALL DONE {a.model} {(time.time() - t0) / 3600:.2f}h", flush=True)
