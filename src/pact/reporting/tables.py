"""Result tables and paired comparisons — M18 (T-094/T-095/T-099), ADR-0020 / ADR-0021.

Reads the JSON-lines results written by `scripts/08_run_experiment.py` and by the B6 / SC
runners (`scratch/run_karnataka_b6.py`): one row per (model, regime, fold, seed) with
`predictions` carrying `bag_id`, `y_true`, `y_pred`, `block_id`. Headline balanced accuracy is
POOLED per (model, regime, seed) and then summarised over seeds (protocol section 5); paired
differences resample spatial blocks (section 6), never bags, and carry the MDE.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from pact.core.exceptions import PactError
from pact.evaluation.metrics import balanced_accuracy
from pact.evaluation.statistics import TestResult, mcnemar, paired_bootstrap_blocks

Rows = list[dict]


def load_rows(paths: Iterable[Path], *, label_fraction: float | None = None) -> Rows:
    """Result rows (those with metrics) from JSONL files; optionally one label fraction only.

    B6 / SC rows have no `label_fraction` and count as 1.0.
    """
    rows: Rows = []
    for p in paths:
        for line in Path(p).read_text().splitlines():
            r = json.loads(line)
            if "metrics" not in r:
                continue
            r.setdefault("label_fraction", 1.0)
            if label_fraction is None or abs(float(r["label_fraction"]) - label_fraction) < 1e-9:
                rows.append(r)
    return rows


def _frame(rows: Rows, model: str, regime: str, seed: int, col: str) -> pd.DataFrame:
    parts = [
        pd.DataFrame(r["predictions"]).assign(fold_id=r["fold_id"])
        for r in rows
        if r["model"] == model and r["regime"] == regime and r["seed"] == seed
    ]
    if not parts:
        raise PactError(
            f"no rows for {model}/{regime}/seed {seed}", stage="reporting", reason_code="no_rows"
        )
    df = pd.concat(parts, ignore_index=True)
    if df["bag_id"].duplicated().any():
        raise PactError(
            f"{model}/{regime}: a bag appears in two folds",
            stage="reporting",
            reason_code="duplicate_bag_id",
        )
    return df.rename(columns={col: "pred"}).set_index("bag_id")


def pooled_ba_by_seed(rows: Rows, model: str, regime: str, col: str = "y_pred") -> dict[int, float]:
    """Pooled balanced accuracy per seed: concatenate every fold's test predictions, score once."""
    seeds = sorted({r["seed"] for r in rows if r["model"] == model and r["regime"] == regime})
    out = {}
    for s in seeds:
        df = _frame(rows, model, regime, s, col)
        out[s] = balanced_accuracy(
            df["y_true"].astype(int).to_numpy(), df["pred"].astype(int).to_numpy()
        )
    return out


def headline_table(rows: Rows, col: str = "y_pred") -> pd.DataFrame:
    """One row per (model, regime): mean +/- sd over seeds of the pooled balanced accuracy."""
    out = []
    for model in sorted({r["model"] for r in rows}):
        for regime in sorted({r["regime"] for r in rows if r["model"] == model}):
            per = pooled_ba_by_seed(rows, model, regime, col)
            v = np.array(list(per.values()))
            seed0 = min(per)
            n = len(_frame(rows, model, regime, seed0, col))
            out.append(
                {
                    "model": model,
                    "regime": regime,
                    "ba_mean": float(v.mean()),
                    "ba_sd": float(v.std(ddof=1)) if len(v) > 1 else 0.0,
                    "n_seeds": len(v),
                    "n_bags": n,
                    "n_folds": len(
                        {
                            r["fold_id"]
                            for r in rows
                            if r["model"] == model and r["regime"] == regime
                        }
                    ),
                }
            )
    return pd.DataFrame(out)


def paired_vs(
    rows_a: Rows,
    rows_b: Rows,
    model_a: str,
    model_b: str,
    regime: str,
    *,
    col_a: str = "y_pred",
    col_b: str = "y_pred",
    seed: int = 1,
    n_boot: int = 10_000,
    alpha: float = 0.05,
) -> tuple[TestResult, TestResult]:
    """`(paired block bootstrap, McNemar)` of A - B on the same pooled test bags (seed-matched).

    Both models' predictions for `seed` are aligned by `bag_id`; the bootstrap resamples spatial
    blocks (`block_id`). Every returned `TestResult` carries its MDE (ADR-0021).
    """
    a = _frame(rows_a, model_a, regime, seed, col_a)
    b = _frame(rows_b, model_b, regime, seed, col_b)
    common = a.index.intersection(b.index)
    if len(common) == 0:
        raise PactError("no common bags", stage="reporting", reason_code="no_common_bags")
    a, b = a.loc[common], b.loc[common]
    y = a["y_true"].astype(int).to_numpy()
    boot = paired_bootstrap_blocks(
        y,
        a["pred"].astype(int).to_numpy(),
        b["pred"].astype(int).to_numpy(),
        a["block_id"].to_numpy(),
        balanced_accuracy,
        n=n_boot,
        seed=seed,
        alpha=alpha,
    )
    mc = mcnemar(y, a["pred"].astype(int).to_numpy(), b["pred"].astype(int).to_numpy())
    return boot, mc


def non_inferior(
    rows_a: Rows,
    rows_b: Rows,
    model_a: str,
    model_b: str,
    regime: str,
    *,
    margin: float = 0.02,
    col_a: str = "y_pred",
    col_b: str = "y_pred",
    seed: int = 1,
    n_boot: int = 10_000,
) -> dict[str, float | bool]:
    """One-sided non-inferiority of A to B (H1): lower 90% bootstrap bound of A - B > -margin."""
    res, _ = paired_vs(
        rows_a,
        rows_b,
        model_a,
        model_b,
        regime,
        col_a=col_a,
        col_b=col_b,
        seed=seed,
        n_boot=n_boot,
        alpha=0.10,
    )
    assert res.ci is not None
    return {
        "diff": res.statistic,
        "lower90": res.ci[0],
        "margin": -margin,
        "non_inferior": bool(res.ci[0] > -margin),
        "mde": res.mde,
        "n_bags": res.n,
    }


def label_efficiency_curve(
    pact_rows: Rows,
    b6_rows: Rows,
    regime: str,
    *,
    pact_stem: str = "pact",
    b6_model: str = "b6_benchmark",
) -> pd.DataFrame:
    """PACT BA at each tested label fraction beside B6's 100%-label BA (H1)."""
    fracs = sorted(
        {float(r["label_fraction"]) for r in pact_rows if r["regime"] == regime}, reverse=True
    )
    b6 = float(np.mean(list(pooled_ba_by_seed(b6_rows, b6_model, regime).values())))
    out = []
    for f in fracs:
        sub = [r for r in pact_rows if abs(float(r["label_fraction"]) - f) < 1e-9]
        model = sorted({r["model"] for r in sub if r["regime"] == regime})[0]
        per = pooled_ba_by_seed(sub, model, regime)
        out.append(
            {
                "regime": regime,
                "label_fraction": f,
                "pact_ba": float(np.mean(list(per.values()))),
                "b6_100pct_ba": b6,
                "model": model,
            }
        )
    return pd.DataFrame(out)


def shortcut_frame(sc_rows: Rows, regime: str) -> pd.DataFrame:
    """`audit_verdict` input: pooled BA of SC1..SC4 for one regime (mean over seeds)."""
    ids = {"sc1_weather": "SC1", "sc2_geography": "SC2", "sc3_date": "SC3", "sc4_metadata": "SC4"}
    out = []
    for model, sc in ids.items():
        if any(r["model"] == model and r["regime"] == regime for r in sc_rows):
            out.append(
                {
                    "shortcut": sc,
                    "ba": float(np.mean(list(pooled_ba_by_seed(sc_rows, model, regime).values()))),
                }
            )
    return pd.DataFrame(out)


def stratified_ba(
    rows: Rows, model: str, regime: str, strata: pd.Series, seed: int = 1
) -> pd.DataFrame:
    """Balanced accuracy per stratum of the pooled bags (`strata` is indexed by bag_id).

    A stratum with one class has an undefined balanced accuracy and is reported as NaN with its
    size, never dropped and never pooled into another stratum.
    """
    df = _frame(rows, model, regime, seed, "y_pred")
    df["stratum"] = strata.reindex(df.index).astype(object).fillna("unlabelled")
    out = []
    for name, g in df.groupby("stratum"):
        y = g["y_true"].astype(int).to_numpy()
        has_both = len(set(y.tolist())) == 2
        ba = balanced_accuracy(y, g["pred"].astype(int).to_numpy()) if has_both else float("nan")
        out.append({"stratum": name, "n_bags": len(g), "n_pos": int(y.sum()), "ba": ba})
    return pd.DataFrame(out)


def to_markdown(df: pd.DataFrame, floatfmt: str = ".3f") -> str:
    """A GitHub-flavoured markdown table (no extra dependency)."""
    cols: Sequence[str] = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        cells = [format(v, floatfmt) if isinstance(v, float) else str(v) for v in r.tolist()]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)
