"""Rebuild scratch/dashboard/index.html from the result files. Read-only on the repo (writes only here).

  python scratch/dashboard/build_dashboard.py            # one build from local files
  python scratch/dashboard/build_dashboard.py --pull     # first scp the GPU nodes' results_*.jsonl, then build
  python scratch/dashboard/build_dashboard.py --watch    # --pull + rebuild every 120 s; index.html also auto-reloads

Inputs: docs/results/benchmark-locked (B1-B6, SC1-SC4), scratch/pact_val + scratch/pact_test (local copies),
scratch/dashboard/live/<node>/<run>/ (pulled). Newer rows (live) win over local copies for the same key.
"""
import csv, json, math, random, subprocess, sys, time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
HERE = Path(__file__).absolute().parent
if not (ROOT / "docs").exists():  # scratch/ is a junction to E:, so a cwd inside it resolves there
    ROOT = Path("C:/Users/arnay/OneDrive/Desktop/Rust")
LOCK = ROOT / "docs/results/benchmark-locked"
NODES = {"node1": "164.52.208.239", "node2": "164.52.216.16"}
EXPECTED = {"r1_random": 5, "r2_spatial": 4, "r3_temporal": 6, "r4_spatiotemporal": 3}
REG = list(EXPECTED)
SEEDS = 5


def pull():
    for n, ip in NODES.items():
        dst = HERE / "live" / n
        dst.mkdir(parents=True, exist_ok=True)
        # ponytail: read-only scp of result jsonl only; a node that is down is skipped, not fatal
        cmd = ["scp", "-q", "-r", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
               f"root@{ip}:/root/pact/outputs/pact_*", str(dst)]
        try:
            subprocess.run(cmd, timeout=180, check=False)
        except Exception as e:  # noqa: BLE001
            print(f"pull {n} failed: {e}")


def jl(p):
    out = []
    for line in Path(p).read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass  # a row being written by a running job
    return out


def ba(yt, yp):
    pos = [p for t, p in zip(yt, yp) if t == 1]
    neg = [p for t, p in zip(yt, yp) if t == 0]
    if not pos or not neg:
        return None
    return (sum(pos) / len(pos) + sum(1 - p for p in neg) / len(neg)) / 2


def boot_ci(yt, yp, n=2000, seed=0):
    rng = random.Random(seed)
    k = len(yt)
    vals = []
    for _ in range(n):
        idx = [rng.randrange(k) for _ in range(k)]
        b = ba([yt[i] for i in idx], [yp[i] for i in idx])
        if b is not None:
            vals.append(b)
    if not vals:
        return None, None
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def mean_sd(v):
    v = [x for x in v if x is not None]
    if not v:
        return None, None
    m = sum(v) / len(v)
    return m, (math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else 0.0)


def load_pact():
    """-> {(model,regime,split,frac,fold,seed): row}; live wins over local; stale r2 fold-0 dropped."""
    srcs = []
    for split, base in (("val", "scratch/pact_val"), ("test", "scratch/pact_test")):
        for f in sorted((ROOT / base).glob(f"*/results_{split}.jsonl")):
            srcs.append((0, f.parent.name, f))
    for f in sorted((HERE / "live").glob("*/pact_*/results_*.jsonl")):
        srcs.append((1, f.parent.name, f))
    rows = {}
    for prio, run, f in sorted(srcs, key=lambda s: s[0]):
        for r in jl(f):
            fold = int(r["fold_id"])
            if run == "pact_r2_spatial" and fold == 0:
                continue  # PROGRESS.md incident 2: pre-fix contaminated rows
            k = (r["model"], r["regime"], r["eval_split"], float(r["label_fraction"]), fold, int(r["seed"]))
            rows[k] = r
    return rows


def load_locked():
    out = {}
    for f in sorted((LOCK / "predictions").glob("*.jsonl")):
        for r in jl(f):
            out[(r["model"], r["regime"], int(r["fold_id"]), int(r["seed"]))] = r
    return out


def pooled(rows_by_fold):
    """rows_by_fold: {fold: row} -> (ba, yt, yp, n_folds)"""
    yt, yp = [], []
    for fold in sorted(rows_by_fold):
        for p in rows_by_fold[fold]["predictions"]:
            yt.append(p["y_true"]); yp.append(p["y_pred"])
    return ba(yt, yp), yt, yp, len(rows_by_fold)


def build():
    P = load_pact()
    L = load_locked()
    D = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "expected": EXPECTED}

    # ---- locked benchmark table (read from the frozen csv: pooled BA + bag-bootstrap CI) ----
    with open(LOCK / "tables/pooled_all_models.csv", encoding="utf-8") as fh:
        D["locked"] = [dict(r) for r in csv.DictReader(fh)]
    with open(LOCK / "tables/paired_tests.csv", encoding="utf-8") as fh:
        D["paired"] = [dict(r) for r in csv.DictReader(fh)]
    with open(LOCK / "tables/mde.csv", encoding="utf-8") as fh:
        D["mde"] = [dict(r) for r in csv.DictReader(fh)]
    with open(LOCK / "tables/contingency_bags.csv", encoding="utf-8") as fh:
        D["bags"] = [{k: r[k] for k in ("bag_id", "district", "season", "tau_start", "tau_end", "date_start",
                                        "label_severity", "label_binary", "n_instances", "has_fallback_anchor",
                                        "n_valid_obs", "negative_pool")} for r in csv.DictReader(fh)]

    # ---- locked per-fold BA (first seed) for B6 / SC3 / B3 ----
    D["folds_locked"] = {}
    for m in ("b6_benchmark", "sc3_date", "b3_xgboost"):
        for (mm, reg, fold, seed), r in L.items():
            if mm == m and seed == 1:
                D["folds_locked"].setdefault(m, {}).setdefault(reg, {})[fold] = {
                    "ba": r["metrics"].get("balanced_accuracy"), "n": len(r["predictions"])}

    # ---- PACT pooled results ----
    models = sorted({k[0] for k in P})
    res = []   # one row per (model, split, regime, frac)
    prog = {}  # (split, regime) -> {fold: n_seeds}  for full-model frac 1.0
    for model in models:
        for split in ("test", "val"):
            for reg in REG:
                fracs = sorted({k[3] for k in P if k[0] == model and k[1] == reg and k[2] == split})
                for fr in fracs:
                    per_seed = {}
                    for s in range(1, SEEDS + 1):
                        byf = {k[4]: r for k, r in P.items()
                               if k[:4] == (model, reg, split, fr) and k[5] == s}
                        if byf:
                            per_seed[s] = byf
                    if not per_seed:
                        continue
                    first = per_seed[min(per_seed)]
                    b1, yt, yp, nf = pooled(first)
                    lo, hi = boot_ci(yt, yp) if b1 is not None else (None, None)
                    seed_bas = [pooled(v)[0] for v in per_seed.values() if len(v) == len(first)]
                    m, sd = mean_sd(seed_bas)
                    # fixed-0.5-threshold variant
                    yp5 = [p["y_pred_t05"] for f in sorted(first) for p in first[f]["predictions"]]
                    res.append({"model": model, "split": split, "regime": reg, "frac": fr,
                                "ba": b1, "lo": lo, "hi": hi, "seed_mean": m, "seed_sd": sd,
                                "ba_t05": ba(yt, yp5), "n_bags": len(yt), "n_folds": nf,
                                "n_seeds": len(per_seed),
                                "folds_done": sorted(first), "seeds_by_fold":
                                {f: sum(1 for v in per_seed.values() if f in v) for f in sorted(first)}})
    D["pact"] = res

    # ---- per-fold PACT test BA (full label, first seed) + bag-level p ----
    pf, strips = [], []
    for (model, reg, split, fr, fold, seed), r in P.items():
        if model != "pact" or split != "test" or fr != 1.0:
            continue
        if seed == 1:
            pf.append({"regime": reg, "fold": fold, "ba": r["metrics"].get("balanced_accuracy"),
                       "n": len(r["predictions"]), "wall_s": r["metrics"].get("wall_clock_s"),
                       "epoch": r["metrics"].get("best_epoch"), "n_train": r["metrics"].get("n_train_bags"),
                       "params": r.get("best_params")})
            for p in r["predictions"]:
                strips.append({"regime": reg, "fold": fold, "bag": p["bag_id"], "y": p["y_true"],
                               "p": p["p_ge"], "pred": p["y_pred"]})
    D["pact_folds"] = sorted(pf, key=lambda x: (x["regime"], x["fold"]))
    D["strips"] = strips

    # ---- SC3 vs PACT per fold counts + audit ----
    audit = []
    for reg in REG:
        pa = next((x for x in res if x["model"] == "pact" and x["split"] == "test" and x["regime"] == reg
                   and x["frac"] == 1.0), None)
        sc3 = next((r for r in D["locked"] if r["model"] == "sc3_date" and r["regime"] == reg), None)
        b6 = next((r for r in D["locked"] if r["model"] == "b6_benchmark" and r["regime"] == reg), None)
        if pa and pa["ba"] is not None and sc3:
            s3 = float(sc3["pooled_ba"])
            audit.append({"regime": reg, "pact": pa["ba"], "sc3": s3, "b6": float(b6["pooled_ba"]),
                          "n_folds": pa["n_folds"], "pass": s3 < pa["ba"] - 0.03})
    D["audit"] = audit

    # ---- progress grid ----
    grid = []
    for reg, nf in EXPECTED.items():
        for fold in range(nf):
            row = {"regime": reg, "fold": fold}
            for split in ("val", "test"):
                row[split] = sum(1 for s in range(1, SEEDS + 1) if ("pact", reg, split, 1.0, fold, s) in P)
            row["fr"] = {str(fr): sum(1 for s in range(1, SEEDS + 1) if ("pact", reg, "test", fr, fold, s) in P)
                         for fr in (0.5, 0.25)} if reg in ("r2_spatial", "r3_temporal") else {}
            grid.append(row)
    D["grid"] = grid
    D["n_rows"] = len(P)
    ab = defaultdict(int)
    for k in P:
        if k[0] != "pact":
            ab[k[0]] += 1
    D["ablation_rows"] = dict(ab)

    # ---- same-fold, seed-mean comparison: every model scored on exactly the folds PACT has finished ----
    matched = {}
    lm = ["b1_ndvi", "b2_redsi", "b3_xgboost", "b4_cnn1d", "b5_lstm", "b6_benchmark",
          "sc1_weather", "sc2_geography", "sc3_date", "sc4_metadata"]
    for reg in REG:
        folds = sorted(f for f in {k[4] for k in P if k[:4] == ("pact", reg, "test", 1.0)}
                       if all(("pact", reg, "test", 1.0, f, s) in P for s in range(1, SEEDS + 1)))
        if not folds:
            continue
        out = {}
        for m in ["pact", "pact_t05"] + lm:
            bas = []
            for s in range(1, SEEDS + 1):
                if m.startswith("pact"):
                    rows = {f: P[("pact", reg, "test", 1.0, f, s)] for f in folds}
                else:
                    rows = {f: L.get((m, reg, f, s)) for f in folds}
                    if any(v is None for v in rows.values()):
                        continue
                if m == "pact_t05":
                    yt = [p["y_true"] for f in folds for p in rows[f]["predictions"]]
                    yp = [p["y_pred_t05"] for f in folds for p in rows[f]["predictions"]]
                    bas.append(ba(yt, yp))
                else:
                    bas.append(pooled(rows)[0])
            mu, sd = mean_sd(bas)
            out[m] = {"mean": mu, "sd": sd}
        matched[reg] = {"folds": folds, "models": out}
    D["matched"] = matched
    return D


def render(D):
    tpl = (HERE / "template.html").read_text(encoding="utf-8")
    (HERE / "index.html").write_text(tpl.replace("__DATA__", json.dumps(D, default=float)), encoding="utf-8")


def main():
    watch = "--watch" in sys.argv
    while True:
        if watch or "--pull" in sys.argv:
            pull()
        D = build()
        render(D)
        print(f"[{D['generated']}] {D['n_rows']} PACT rows -> {HERE / 'index.html'}", flush=True)
        if not watch:
            break
        time.sleep(120)


if __name__ == "__main__":
    main()
