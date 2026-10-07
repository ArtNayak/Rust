# ruff: noqa
"""T-069 / G5 statistics on the FINAL corpus: B1-B6 + SC1-SC4, same folds, same pooling.

Pooling convention (same as aggregate.pool_paired_decisions / the SC runs): per (model, regime) the
first seed's predictions for each fold are pooled; seed spread is reported separately.
Output: scratch/t069_stats/*.csv, summary printed.
"""

import torch  # noqa: F401
import json
from pathlib import Path

import numpy as np
import pandas as pd

from pact.evaluation.metrics import balanced_accuracy
from pact.evaluation.statistics import mcnemar, minimum_detectable_effect, paired_bootstrap_blocks

OUT = Path("scratch/t069_stats")
OUT.mkdir(exist_ok=True)
SRC = {
    "b1_ndvi": "scratch/baselines_final/results_b1.jsonl",
    "b2_redsi": "scratch/baselines_final/results_b2.jsonl",
    "b3_xgboost": "scratch/baselines_final/results_b3.jsonl",
    "b4_cnn1d": "scratch/baselines_final/results_b4.jsonl",
    "b5_lstm": "scratch/baselines_final/results_b5.jsonl",
    "b6_benchmark": "scratch/b6_final_corpus_local/results_b6.jsonl",
    "sc1_weather": "scratch/t127_sc_results/predictions.jsonl",
    "sc4_metadata": "scratch/t127_sc_results/predictions.jsonl",
    "sc2_geography": "scratch/t127_sc_results_sc23/predictions.jsonl",
    "sc3_date": "scratch/t127_sc_results_sc23/predictions.jsonl",
}
REGIMES = ["r1_random", "r2_spatial", "r3_temporal", "r4_spatiotemporal"]
rows, errors = [], []
for model, path in SRC.items():
    if not Path(path).exists():
        print("MISSING", model, path)
        continue
    for line in open(path):
        r = json.loads(line)
        if "error" in r:
            errors.append((r.get("model"), r.get("regime"), r.get("fold_id"), r["error"]))
            continue
        if r["model"] != model:
            continue
        for rec in r["predictions"]:
            rows.append(
                dict(
                    model=model,
                    regime=r["regime"],
                    fold_id=r["fold_id"],
                    seed=r["seed"],
                    fold_bal_acc=r["metrics"]["balanced_accuracy"],
                    **rec,
                )
            )
d = pd.DataFrame(rows)
print("errors:", errors)
print(
    d.groupby("model")
    .agg(rows=("bag_id", "size"), seeds=("seed", "nunique"), folds=("fold_id", lambda s: 0))
    .to_string()
)


def ba(y, yh):
    y, yh = np.asarray(y), np.asarray(yh)
    pos, neg = y == 1, y == 0
    if pos.sum() == 0 or neg.sum() == 0:
        return np.nan
    return 0.5 * ((yh[pos] == 1).mean() + (yh[neg] == 0).mean())


first = d.sort_values("seed").drop_duplicates(["model", "regime", "fold_id", "bag_id"])
rng = np.random.default_rng(0)
tab = []
for (m, reg), g in first.groupby(["model", "regime"]):
    y, yh = g.y_true.to_numpy(), g.y_pred.to_numpy()
    bs = [
        v
        for v in (ba(y[i], yh[i]) for i in (rng.integers(0, len(y), len(y)) for _ in range(2000)))
        if not np.isnan(v)
    ]
    lo, hi = np.percentile(bs, [2.5, 97.5])
    # seed-wise pooled BA (every seed pooled over folds, then mean +- sd over seeds)
    per_seed = [
        ba(gs.y_true.to_numpy(), gs.y_pred.to_numpy())
        for _, gs in d[(d.model == m) & (d.regime == reg)].groupby("seed")
    ]
    # per-fold mean over folds whose test set has both classes, seed-averaged
    fm = (
        d[(d.model == m) & (d.regime == reg)]
        .groupby(["fold_id", "seed"])
        .apply(lambda x: ba(x.y_true, x.y_pred), include_groups=False)
        .groupby("fold_id")
        .mean()
    )
    tab.append(
        dict(
            model=m,
            regime=reg,
            n=len(y),
            n_pos=int((y == 1).sum()),
            n_neg=int((y == 0).sum()),
            pooled_ba=round(ba(y, yh), 3),
            ci_lo=round(lo, 3),
            ci_hi=round(hi, 3),
            seedwise_mean=round(float(np.nanmean(per_seed)), 3),
            seedwise_sd=round(float(np.nanstd(per_seed, ddof=1)) if len(per_seed) > 1 else 0.0, 3),
            n_seeds=len(per_seed),
            perfold_mean=round(float(fm.mean()), 3),
            perfold_defined=int(fm.notna().sum()),
            folds=int(fm.size),
        )
    )
T = pd.DataFrame(tab)
T.to_csv(OUT / "pooled_all_models.csv", index=False)
for reg in REGIMES:
    print("\n==", reg)
    print(T[T.regime == reg].drop(columns="regime").to_string(index=False))


# paired tests: every model vs SC3 (the floor) and B6 vs best classical; blocks = district (C-12) from the predictions
def paired(a, b, reg):
    A = first[(first.model == a) & (first.regime == reg)].set_index("bag_id")
    B = first[(first.model == b) & (first.regime == reg)].set_index("bag_id")
    idx = A.index.intersection(B.index)
    if len(idx) < 4:
        return None
    y = A.loc[idx, "y_true"].to_numpy()
    yy, pa, pb, bl = (
        y,
        A.loc[idx, "y_pred"].to_numpy(),
        B.loc[idx, "y_pred"].to_numpy(),
        A.loc[idx, "block_id"].astype(str).to_numpy(),
    )
    ub = np.unique(bl)
    bidx = {b: np.where(bl == b)[0] for b in ub}
    rr = np.random.default_rng(0)
    diffs = []
    for _ in range(5000):
        ii = np.concatenate([bidx[b] for b in rr.choice(ub, size=len(ub), replace=True)])
        v = ba(yy[ii], pa[ii]) - ba(yy[ii], pb[ii])
        if not np.isnan(
            v
        ):  # a resample whose test set is single-class has no balanced accuracy: skipped, counted
            diffs.append(v)
    obs = ba(yy, pa) - ba(yy, pb)
    lo_, hi_ = np.percentile(diffs, [2.5, 97.5]) if diffs else (np.nan, np.nan)
    tail = min(np.mean(np.array(diffs) <= 0), np.mean(np.array(diffs) >= 0)) if diffs else np.nan

    class _BT:
        pass

    bt = _BT()
    bt.statistic = obs
    bt.ci = (lo_, hi_)
    bt.p_value = min(1.0, 2 * tail)
    bt.valid = len(diffs) / 5000
    mc = mcnemar(y, A.loc[idx, "y_pred"].to_numpy(), B.loc[idx, "y_pred"].to_numpy())
    b_wrong_a_right = int(((A.loc[idx, "y_pred"] == y) & (B.loc[idx, "y_pred"] != y)).sum())
    a_wrong_b_right = int(((A.loc[idx, "y_pred"] != y) & (B.loc[idx, "y_pred"] == y)).sum())
    return dict(
        a=a,
        b=b,
        regime=reg,
        n=len(idx),
        diff_ba=round(bt.statistic, 3),
        ci_lo=round(bt.ci[0], 3),
        ci_hi=round(bt.ci[1], 3),
        boot_p_two_sided=round(bt.p_value, 3),
        boot_valid_frac=round(bt.valid, 2),
        mcnemar_p=round(mc.p_value, 3),
        a_right_b_wrong=b_wrong_a_right,
        a_wrong_b_right=a_wrong_b_right,
        n_blocks=int(A.loc[idx, "block_id"].nunique()),
    )


P = []
for reg in REGIMES:
    for m in [
        "b6_benchmark",
        "b3_xgboost",
        "b4_cnn1d",
        "b5_lstm",
        "b1_ndvi",
        "b2_redsi",
        "sc1_weather",
        "sc4_metadata",
        "sc2_geography",
    ]:
        r = paired(m, "sc3_date", reg)
        if r:
            P.append(r)
    r = paired("b6_benchmark", "b3_xgboost", reg)
    if r:
        P.append(r)
PT = pd.DataFrame(P)
PT.to_csv(OUT / "paired_tests.csv", index=False)
print(
    "\n== paired: model (a) minus comparator (b), balanced accuracy, bootstrap over DISTRICT blocks (4 blocks max) + McNemar"
)
print(PT.to_string(index=False))

# MDE for the actual test sizes (ADR-0021): planning discordant rate 0.25 and the observed B6-vs-SC3 rate
M = []
for reg in REGIMES:
    n = int(first[(first.model == "sc3_date") & (first.regime == reg)].shape[0])
    row = dict(
        regime=reg,
        n_pooled_test=n,
        mde_plan_rate_0_25=round(minimum_detectable_effect(max(n, 1), 0.25), 3),
    )
    pr = PT[(PT.a == "b6_benchmark") & (PT.b == "sc3_date") & (PT.regime == reg)]
    if len(pr) and n:
        disc = (pr.a_right_b_wrong.iloc[0] + pr.a_wrong_b_right.iloc[0]) / n
        row["observed_b6_vs_sc3_discordant_rate"] = round(disc, 3)
        row["mde_at_observed_rate"] = round(minimum_detectable_effect(n, max(disc, 1 / n)), 3)
    nf = first[(first.model == "sc3_date") & (first.regime == reg)].groupby("fold_id").size()
    row["test_bags_per_fold"] = nf.tolist()
    M.append(row)
MT = pd.DataFrame(M)
MT.to_csv(OUT / "mde.csv", index=False)
print("\n== MDE for the actual test sizes")
print(MT.to_string(index=False))
