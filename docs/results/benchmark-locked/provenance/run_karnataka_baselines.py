# ruff: noqa
"""B1-B5 on the FINAL Karnataka corpus (G5 / T-070). Scratch (R2). One fold at a time, jsonl per model.

Usage: python scratch/run_karnataka_baselines.py --models b1,b2,b3,b4,b5 --out scratch/baselines_final
Same conventions as the B6 run: allow_degenerate_passthrough, normalize=True for B4/B5, 5 seeds.
"""

import torch  # noqa: F401  (must precede pandas/geopandas on Windows)
import argparse, json, time
from pathlib import Path

import pandas as pd
from omegaconf import OmegaConf

from pact.core.config import load_config
from pact.core.paths import get_paths
from pact.core.types import SplitRegime
from pact.featurestore.reader import read_parcel_obs
from pact.models.baselines import (
    evaluate_b3_xgboost,
    evaluate_b4_cnn,
    evaluate_b5_lstm,
    evaluate_index_baseline,
)
from pact.splits.regimes import load_folds

ap = argparse.ArgumentParser()
ap.add_argument("--models", default="b1,b2,b3,b4,b5")
ap.add_argument("--out", required=True)
a = ap.parse_args()

cfg = load_config(
    overrides=["region=slice1_karnataka", "+splits.normalize.allow_degenerate_passthrough=true"]
)
OmegaConf.set_struct(cfg, False)
for k, f in (("b3_xgboost", "b3_xgboost"), ("b4_cnn1d", "b4_cnn1d"), ("b5_lstm", "b5_lstm")):
    cfg.model[k] = OmegaConf.load(f"configs/model/{f}.yaml")
paths = get_paths(cfg)
bags = pd.read_parquet("data/processed/parcels/slice1_karnataka_bags.parquet").set_index("bag_id")
obs = read_parcel_obs(paths, districts=sorted(bags.district.unique()))
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
fns = {
    "b1": lambda f: evaluate_index_baseline("b1_ndvi", "ndvi", bags, obs, f),
    "b2": lambda f: evaluate_index_baseline("b2_redsi", "redsi", bags, obs, f),
    "b3": lambda f: evaluate_b3_xgboost(bags, obs, f, cfg),
    "b4": lambda f: evaluate_b4_cnn(bags, obs, f, cfg, normalize=True),
    "b5": lambda f: evaluate_b5_lstm(bags, obs, f, cfg, normalize=True),
}
for m in a.models.split(","):
    jl = out / f"results_{m}.jsonl"
    done = set()
    if jl.exists():
        for line in jl.read_text().splitlines():
            r = json.loads(line)
            if "metrics" in r:
                done.add((r["regime"], r["fold_id"]))
    t0 = time.time()
    for reg in ["r1_random", "r2_spatial", "r3_temporal", "r4_spatiotemporal"]:
        for fold in load_folds(SplitRegime(reg), paths):
            if (reg, fold.fold_id) in done:
                continue
            t = time.time()
            try:
                rs = fns[m]([fold])
            except Exception as e:
                with jl.open("a") as f:
                    f.write(
                        json.dumps(
                            {
                                "model": m,
                                "regime": reg,
                                "fold_id": fold.fold_id,
                                "error": f"{type(e).__name__}: {str(e)[:300]}",
                            }
                        )
                        + "\n"
                    )
                print("FAIL", m, reg, fold.fold_id, type(e).__name__, str(e)[:200], flush=True)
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
            print(f"done {m} {reg} fold {fold.fold_id} {time.time() - t:.0f}s", flush=True)
    print(f"ALL DONE {m} {(time.time() - t0) / 60:.1f}min", flush=True)
