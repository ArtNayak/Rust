"""Tests for the pooled result tables and paired comparisons (T-094 / T-095 / T-099)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pact.core.exceptions import PactError
from pact.reporting.tables import (
    headline_table,
    label_efficiency_curve,
    load_rows,
    non_inferior,
    paired_vs,
    pooled_ba_by_seed,
    shortcut_frame,
    stratified_ba,
    to_markdown,
)

BLOCKS = ["S:A", "S:B", "S:C", "S:D"]


def _rows(model, regime, seeds, pred_fn, n_folds=2, per_fold=8, frac=None):  # noqa: ANN001, ANN202
    rows = []
    for s in seeds:
        for f in range(n_folds):
            ids = [f"{regime}_f{f}_b{i}" for i in range(per_fold)]
            y = np.array(
                [(i // 4) % 2 for i in range(per_fold)]
            )  # every block (i % 4) holds both classes
            preds = pred_fn(y, s, f)
            r = {
                "model": model,
                "regime": regime,
                "fold_id": f,
                "seed": s,
                "metrics": {"balanced_accuracy": 0.5},
                "predictions": [
                    {"bag_id": b, "y_true": int(yy), "y_pred": int(p), "block_id": BLOCKS[i % 4]}
                    for i, (b, yy, p) in enumerate(zip(ids, y, preds, strict=True))
                ],
            }
            if frac is not None:
                r["label_fraction"] = frac
            rows.append(r)
    return rows


def perfect(y, s, f):  # noqa: ANN001, ANN201
    return y


def inverted(y, s, f):  # noqa: ANN001, ANN201
    return 1 - y


def always_zero(y, s, f):  # noqa: ANN001, ANN201
    return np.zeros_like(y)


def test_pooled_ba_is_scored_once_over_all_folds_not_averaged() -> None:
    # fold 0 perfect (BA 1.0), fold 1 inverted (BA 0.0): pooled over the 16 bags it is 0.5
    rows = _rows("m", "r2", [1], lambda y, s, f: y if f == 0 else 1 - y)
    assert pooled_ba_by_seed(rows, "m", "r2") == {1: pytest.approx(0.5)}
    # a fold that predicts one class only: per-fold BA is 0.5 but pooling still sees both classes
    assert pooled_ba_by_seed(_rows("m", "r2", [1, 2], always_zero), "m", "r2") == {1: 0.5, 2: 0.5}


def test_headline_table_mean_sd_and_counts() -> None:
    rows = _rows("good", "r2", [1, 2, 3], perfect) + _rows("bad", "r2", [1, 2, 3], inverted)
    t = headline_table(rows).set_index("model")
    assert t.loc["good", "ba_mean"] == 1.0 and t.loc["bad", "ba_mean"] == 0.0
    assert t.loc["good", "n_seeds"] == 3 and t.loc["good", "n_bags"] == 16
    assert t.loc["good", "n_folds"] == 2 and t.loc["good", "ba_sd"] == 0.0


def test_duplicate_bag_across_folds_raises() -> None:
    rows = _rows("m", "r2", [1], perfect)
    rows[1]["predictions"][0]["bag_id"] = rows[0]["predictions"][0]["bag_id"]
    with pytest.raises(PactError) as e:
        pooled_ba_by_seed(rows, "m", "r2")
    assert e.value.reason_code == "duplicate_bag_id"


def test_paired_difference_has_ci_mde_and_mcnemar() -> None:
    a = _rows("good", "r2", [1], perfect, per_fold=16)
    b = _rows("bad", "r2", [1], always_zero, per_fold=16)
    boot, mc = paired_vs(a, b, "good", "bad", "r2", n_boot=500)
    assert boot.statistic == pytest.approx(0.5) and boot.ci is not None and boot.ci[0] > 0
    assert boot.mde >= 0 and mc.mde > 0 and mc.p_value < 0.05
    same, _ = paired_vs(a, a, "good", "good", "r2", n_boot=200)
    assert same.statistic == 0.0 and same.ci == (0.0, 0.0)


def test_non_inferiority_one_sided_margin() -> None:
    a = _rows("good", "r2", [1], perfect, per_fold=16)
    ni = non_inferior(a, a, "good", "good", "r2", n_boot=200)
    assert ni["non_inferior"] is True and ni["diff"] == 0.0
    worse = _rows("bad", "r2", [1], always_zero, per_fold=16)
    assert non_inferior(worse, a, "bad", "good", "r2", n_boot=300)["non_inferior"] is False
    assert (
        non_inferior(worse, a, "bad", "good", "r2", margin=0.6, n_boot=300)["non_inferior"] is True
    )


def test_label_efficiency_curve_orders_fractions_beside_b6() -> None:
    pact = _rows("pact", "r2", [1], perfect, frac=1.0) + _rows(
        "pact_f50", "r2", [1], inverted, frac=0.5
    )
    b6 = _rows("b6_benchmark", "r2", [1], always_zero)
    c = label_efficiency_curve(pact, b6, "r2")
    assert c["label_fraction"].tolist() == [1.0, 0.5]
    assert c["pact_ba"].tolist() == [1.0, 0.0] and (c["b6_100pct_ba"] == 0.5).all()


def test_shortcut_frame_maps_model_names_to_ids() -> None:
    sc = _rows("sc3_date", "r2", [1], perfect) + _rows("sc1_weather", "r2", [1], always_zero)
    f = shortcut_frame(sc, "r2").set_index("shortcut")["ba"]
    assert f["SC3"] == 1.0 and f["SC1"] == 0.5 and "SC2" not in f.index


def test_stratified_ba_keeps_single_class_strata_visible() -> None:
    rows = _rows("m", "r2", [1], perfect, n_folds=1)
    ids = [p["bag_id"] for p in rows[0]["predictions"]]  # classes: 0,0,0,0,1,1,1,1
    by_class = pd.Series(["neg"] * 4 + ["pos"] * 4, index=ids)
    sp = stratified_ba(rows, "m", "r2", by_class).set_index("stratum")
    assert sp["ba"].isna().all() and sp["n_bags"].tolist() == [
        4,
        4,
    ]  # one class each: NaN, not dropped
    mixed = pd.Series(["a" if i % 2 else "b" for i in range(8)], index=ids)
    ok = stratified_ba(rows, "m", "r2", mixed).set_index("stratum")
    assert ok["n_bags"].sum() == 8 and (ok["ba"] == 1.0).all()


def test_load_rows_filters_label_fraction_and_skips_failures(tmp_path: Path) -> None:
    a = _rows("pact", "r2", [1], perfect, n_folds=1, frac=1.0)[0]
    b = _rows("pact_f50", "r2", [1], perfect, n_folds=1, frac=0.5)[0]
    failed = {"model": "pact", "regime": "r2", "error": "boom"}
    f = tmp_path / "r.jsonl"
    f.write_text("\n".join(json.dumps(x) for x in [a, b, failed]))
    assert len(load_rows([f])) == 2
    assert [r["model"] for r in load_rows([f], label_fraction=0.5)] == ["pact_f50"]
    old = {k: v for k, v in a.items() if k != "label_fraction"}
    g = tmp_path / "b6.jsonl"
    g.write_text(json.dumps(old))
    assert load_rows([g])[0]["label_fraction"] == 1.0  # B6 / SC rows count as 100%


def test_to_markdown() -> None:
    md = to_markdown(pd.DataFrame({"a": ["x"], "b": [0.12345]}))
    assert md.splitlines()[0] == "| a | b |" and "0.123" in md.splitlines()[2]


def _custom(model, folds, regime="r2", seed=1):  # noqa: ANN001, ANN202
    """folds: list of (y, pred, blocks) with unequal sizes."""
    rows = []
    for f, (y, pred, blocks) in enumerate(folds):
        rows.append(
            {
                "model": model,
                "regime": regime,
                "fold_id": f,
                "seed": seed,
                "metrics": {"balanced_accuracy": 0.0},
                "predictions": [
                    {
                        "bag_id": f"{regime}{f}_{i}",
                        "y_true": int(a),
                        "y_pred": int(b),
                        "block_id": blk,
                    }
                    for i, (a, b, blk) in enumerate(zip(y, pred, blocks, strict=True))
                ],
            }
        )
    return rows


def test_pooled_ba_differs_from_the_mean_of_per_fold_ba() -> None:
    # fold 0: 2 bags, perfect (BA 1.0); fold 1: 6 bags, always 0 (BA 0.5). Mean of folds = 0.75.
    rows = _custom(
        "m", [([0, 1], [0, 1], ["A", "B"]), ([0, 0, 0, 1, 1, 1], [0] * 6, list("ABCDAB"))]
    )
    # pooled: 4 positives, 1 caught -> recall 0.25; 4 negatives all right -> BA = 0.625
    assert pooled_ba_by_seed(rows, "m", "r2")[1] == pytest.approx(0.625)


def _clustered():  # noqa: ANN202
    """A beats B on blocks A-C and loses badly on block D: the effect is clustered by block."""
    blocks, y = [], []
    for b in "ABCD":
        for k in range(8):
            blocks.append(b)
            y.append(k % 2)
    y = np.array(y)
    pa = np.where(np.array(blocks) == "D", 1 - y, y)  # A: perfect, except inverted on D
    pb = np.where(np.array(blocks) == "D", y, 1 - y)  # B: inverted, except perfect on D
    return _custom("A", [(y, pa, blocks)]), _custom("B", [(y, pb, blocks)])


def test_bootstrap_resamples_spatial_blocks_so_a_clustered_effect_is_not_overconfident() -> None:
    a, b = _clustered()
    boot, _ = paired_vs(a, b, "A", "B", "r2", n_boot=2000)
    assert boot.statistic == pytest.approx(0.5)  # A is 0.75 pooled, B 0.25
    assert boot.ci is not None and boot.ci[0] < 0  # resamples dominated by block D flip the sign
    # Resampling the 32 bags independently would give a lower bound far above 0 (~0.3):
    # that over-confidence is exactly what block resampling prevents.


def _graded():  # noqa: ANN202
    """12 blocks; B flips (k % 5) of block k's predictions, A is perfect: a smooth effect."""
    y, blocks, pb = [], [], []
    for k in range(12):
        for j in range(8):
            y.append(j % 2)
            blocks.append(f"B{k:02d}")
            pb.append((j % 2) ^ int(j < k % 5))
    y_arr = np.array(y)
    return _custom("A", [(y_arr, y_arr, blocks)]), _custom("B", [(y_arr, np.array(pb), blocks)])


def test_non_inferiority_uses_the_one_sided_90_percent_bound() -> None:
    a, b = _graded()
    ni = non_inferior(a, b, "A", "B", "r2", n_boot=3000)
    lo95 = paired_vs(a, b, "A", "B", "r2", n_boot=3000, alpha=0.05)[0].ci
    lo90 = paired_vs(a, b, "A", "B", "r2", n_boot=3000, alpha=0.10)[0].ci
    assert lo95 is not None and lo90 is not None
    assert ni["lower90"] == pytest.approx(lo90[0])
    assert ni["lower90"] > lo95[0]  # the 90% bound is tighter than the 95% one
