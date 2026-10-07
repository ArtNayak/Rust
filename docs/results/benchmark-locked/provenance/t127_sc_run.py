# ruff: noqa
"""T-127: run SC1/SC4 (B3-family CPU XGBoost) + SC2/SC3 (logistic) + B3 reference on the FINAL corpus.

Reads the regenerated folds. Scratch (R2). Output: scratch/t127_sc_results/*.csv + .jsonl
"""

import torch  # noqa: F401  (must precede pandas/geopandas on Windows)
import json, sys, time
from collections import defaultdict
from pathlib import Path

import pandas as pd
from omegaconf import OmegaConf

from pact.core.config import load_config
from pact.core.paths import get_paths
from pact.core.types import SplitRegime
from pact.evaluation.aggregate import aggregate_seeds, pool_paired_decisions
from pact.evaluation.metrics import balanced_accuracy
from pact.featurestore.reader import read_parcel_obs
from pact.models.baselines import evaluate_b3_xgboost
from pact.models.shortcut import (
    evaluate_sc1_weather_only,
    evaluate_sc2_geography_only,
    evaluate_sc3_date_only,
    evaluate_sc4_metadata_only,
)
from pact.splits.regimes import load_folds

out = Path("scratch/t127_sc_results")
out.mkdir(exist_ok=True)
cfg = load_config(
    overrides=["region=slice1_karnataka", "+splits.normalize.allow_degenerate_passthrough=true"]
)
OmegaConf.set_struct(cfg, False)
cfg.model.b3_xgboost = OmegaConf.load("configs/model/b3_xgboost.yaml")
paths = get_paths(cfg)
bags = pd.read_parquet("data/processed/parcels/slice1_karnataka_bags.parquet").set_index("bag_id")
obs = read_parcel_obs(paths, districts=sorted(bags.district.unique()))
print("bags", len(bags), "label_binary", bags.label_binary.value_counts().to_dict(), flush=True)

runners = {
    "sc1_weather": lambda f: evaluate_sc1_weather_only(bags, obs, f, cfg),
    "sc2_geography": lambda f: evaluate_sc2_geography_only(bags, f),
    "sc3_date": lambda f: evaluate_sc3_date_only(bags, f),
    "sc4_metadata": lambda f: evaluate_sc4_metadata_only(bags, obs, f, cfg),
    "b3_xgboost_ref": lambda f: evaluate_b3_xgboost(bags, obs, f, cfg),
}
res, failures = [], []
for reg in ["r1_random", "r2_spatial", "r3_temporal", "r4_spatiotemporal"]:
    folds = load_folds(SplitRegime(reg), paths)
    print(
        reg,
        "folds",
        len(folds),
        "| test bags per fold",
        [len(f.test_bag_ids) for f in folds],
        flush=True,
    )
    for name, fn in runners.items():
        for fold in folds:  # one fold at a time so one failed fold never hides the rest
            t = time.time()
            try:
                res += fn([fold])
            except Exception as e:
                failures.append((name, reg, fold.fold_id, f"{type(e).__name__}: {str(e)[:140]}"))
                print("FAIL", name, reg, fold.fold_id, type(e).__name__, str(e)[:140], flush=True)
        print("  done", name, reg, flush=True)

g = defaultdict(list)
for r in res:
    g[(r.model, r.regime)].append(r)
rows = []
for (m, reg), rs in sorted(g.items()):
    p = pool_paired_decisions(rs)
    y, yh = p.y_true.to_numpy(), p.y_pred.to_numpy()
    npos = int((y == 1).sum())
    rows.append(
        dict(
            model=m,
            regime=reg,
            n_folds=len({r.fold_id for r in rs}),
            n_test=len(p),
            n_pos=npos,
            n_neg=len(p) - npos,
            pooled_bal_acc=balanced_accuracy(y, yh) if 0 < npos < len(p) else float("nan"),
        )
    )
tab = pd.DataFrame(rows)
print(tab.pivot(index="model", columns="regime", values="pooled_bal_acc").round(3).to_string())
tab.to_csv(out / "pooled.csv", index=False)
aggregate_seeds(res).to_csv(out / "per_fold.csv", index=False)
with (out / "predictions.jsonl").open("w") as f:
    for r in res:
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
print("failures:", failures)
(out / "failures.json").write_text(json.dumps(failures))
