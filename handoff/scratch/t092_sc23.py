# ruff: noqa  (scratch script, not linted)
"""T-092: run SC2/SC3 on the real Karnataka folds. Scratch runner (R2)."""

import pandas as pd
import torch  # noqa: F401  (must precede pandas/geopandas on Windows)

from pact.core.config import load_config
from pact.core.paths import get_paths
from pact.core.types import SplitRegime
from pact.evaluation.aggregate import aggregate_seeds, pool_paired_decisions
from pact.models.shortcut import evaluate_sc2_geography_only, evaluate_sc3_date_only
from pact.splits.regimes import load_folds

cfg = load_config(overrides=["region=slice1_karnataka"])
paths = get_paths(cfg)
bags = pd.read_parquet("data/processed/parcels/slice1_karnataka_bags.parquet").set_index(
    "bag_id", drop=False
)
res = []
for reg in ["r1_random", "r2_spatial", "r3_temporal", "r4_spatiotemporal"]:
    folds = load_folds(SplitRegime(reg), paths)
    for fn in (evaluate_sc2_geography_only, evaluate_sc3_date_only):
        try:
            res += fn(bags, folds)
        except Exception as e:  # report, never swallow
            print("FAILED", reg, fn.__name__, type(e).__name__, e)
from collections import defaultdict

from pact.evaluation.metrics import balanced_accuracy

g = defaultdict(list)
for r in res:
    g[(r.model, r.regime)].append(r)
rows = []
for (m, reg), rs in sorted(g.items()):
    p = pool_paired_decisions(rs)
    y, yh = p.y_true.to_numpy(), p.y_pred.to_numpy()
    n_pos = int((y == 1).sum())
    rows.append(
        dict(
            model=m,
            regime=reg,
            n_folds=len({r.fold_id for r in rs}),
            n_test_bags=len(p),
            n_test_pos=n_pos,
            n_test_neg=len(p) - n_pos,
            pooled_bal_acc=balanced_accuracy(y, yh) if 0 < n_pos < len(p) else float("nan"),
        )
    )
out = pd.DataFrame(rows)
print(out.to_string())
out.to_csv("scratch/t092_sc23_pooled.csv", index=False)
aggregate_seeds(res).to_csv("scratch/t092_sc23_per_fold.csv", index=False)
