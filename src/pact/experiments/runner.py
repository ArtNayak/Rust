"""Experiment runner — M16. T-087: PACT evaluation on real folds (ADR-0019 / ADR-0021).

`evaluate_pact_fold` runs ONE fold the way B6's `evaluate_b6` does, so the two are
comparable: the same bags, folds, parcel cap, seeds and search budget, predictions
shaped as the same `Result`. Per fold: frozen C-16 normalizer and C-17 overlay from
disk, a calendar bag window, one validation-scored search (T-086), then one
fine-tune per seed. The evaluation split is `val` by default; the fold's TEST bags are
only ever built when `eval_split='test'` AND `allow_test=True` is passed explicitly
(T-087: 'test folds remain unopened', asserted on this path).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import torch

from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.datasets.bagset import BagDataset, BagSample
from pact.evaluation.aggregate import Result
from pact.evaluation.metrics import balanced_accuracy
from pact.models.baselines import DEFAULT_SEEDS
from pact.models.pact.model import PACT
from pact.splits.blocks import spatial_blocks
from pact.splits.build import load_fold_overlay, merge_fold_overlay
from pact.splits.normalize import load_normalizer
from pact.training.finetune import finetune, predict_bags, search_pact

if TYPE_CHECKING:
    from pathlib import Path

    from omegaconf import DictConfig

    from pact.core.paths import Paths
    from pact.splits.normalize import Normalizer
    from pact.splits.regimes import Fold

_STAGE = "experiments"
_LOGGER = get_logger(__name__)


def subsample_train_bags(
    train_ids: Sequence[str], bags: pd.DataFrame, fraction: float, seed: int
) -> list[str]:
    """Deterministic label-fraction subset of a fold's training bags (protocol section 1).

    Stratified by (binary label, district): each stratum keeps `ceil(fraction * n)` bags
    (at least one), picked by a seeded shuffle of the sorted ids, so both classes and every
    district survive. `fraction >= 1` returns all bags. `bags` is indexed by `bag_id`.
    """
    if fraction >= 1.0:
        return list(train_ids)
    frame = bags.loc[list(train_ids), ["label_binary", "district"]]
    rng = np.random.default_rng(seed)
    kept: list[str] = []
    for _, grp in frame.groupby(["label_binary", "district"], sort=True):
        ids = sorted(grp.index.astype(str))
        k = max(1, math.ceil(fraction * len(ids)))
        kept += [ids[i] for i in rng.permutation(len(ids))[:k]]
    return sorted(kept)


def select_threshold(p: np.ndarray, y: np.ndarray) -> float:
    """ADR-0011: the threshold on P(severity >= 3) maximising validation balanced accuracy.

    Candidates are 0.5 and the midpoints between consecutive distinct scores; ties go to the
    candidate nearest 0.5. A single-class validation set carries no signal: returns 0.5.
    """
    if len(set(y.tolist())) < 2:
        return 0.5
    s = np.unique(p)
    cands = np.unique(np.concatenate([[0.5], (s[:-1] + s[1:]) / 2.0]))
    scored = [(balanced_accuracy(y, (p >= t).astype(int)), -abs(t - 0.5), t) for t in cands]
    return float(max(scored)[2])


def _samples(
    bags: pd.DataFrame, obs: pd.DataFrame, fold: Fold, split: str, norm: Normalizer, cfg: DictConfig
) -> list[BagSample]:
    ds = BagDataset(bags.reset_index(), obs, fold, split, norm, cfg)
    return [ds[i] for i in range(len(ds))]


def evaluate_pact_fold(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    fold: Fold,
    cfg: DictConfig,
    paths: Paths,
    *,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    label_fraction: float = 1.0,
    device: str = "cpu",
    eval_split: str = "val",
    allow_test: bool = False,
    best_params: dict[str, float | int] | None = None,
    init: Path | None = None,
    model_name: str = "pact",
) -> tuple[list[Result], dict[str, object]]:
    """One fold: search (validation only), then one fine-tune per seed, scored on `eval_split`.

    Args:
        bags: C-02 frame indexed by `bag_id`.
        obs: base C-05 frame; the fold's C-17 overlay is merged in here (total or it raises).
        eval_split: `"val"` (default) or `"test"`; `"test"` also needs `allow_test=True`.
        best_params: reuse a previous search (e.g. when scoring a smaller label fraction).
        init: optional pretraining checkpoint path (`last.pt`) for every seed's model.

    Returns:
        `(results, meta)`: one `Result` per seed, and `meta` with the search outcome.
    """
    if eval_split not in ("val", "test"):
        raise PactError(
            f"evaluate_pact_fold: eval_split={eval_split!r} not in ('val', 'test').",
            stage=_STAGE,
            reason_code="unknown_eval_split",
        )
    if eval_split == "test" and not allow_test:
        raise PactError(
            "evaluate_pact_fold: the fold's test bags are closed; pass allow_test=True "
            "only for the final evaluation (T-087: test folds stay unopened until then).",
            stage=_STAGE,
            reason_code="test_fold_closed",
        )
    level = int(cfg.finetune.moderate_level)
    norm = load_normalizer(fold.regime, fold.fold_id, paths)
    fold_obs = merge_fold_overlay(obs, load_fold_overlay(fold.regime, fold.fold_id, paths))

    train_ids = subsample_train_bags(fold.train_bag_ids, bags, label_fraction, int(cfg.seed))
    sub = fold if len(train_ids) == len(fold.train_bag_ids) else _with_train(fold, train_ids)
    train = _samples(bags, fold_obs, sub, "train", norm, cfg)
    val = _samples(bags, fold_obs, sub, "val", norm, cfg)
    eval_samples = val if eval_split == "val" else _samples(bags, fold_obs, sub, "test", norm, cfg)

    def make_model() -> PACT:
        return PACT(cfg.model)

    if best_params is None:
        best_params = search_pact(cfg, sub, make_model, train, val, device)
    block_id = spatial_blocks(bags.reset_index())
    results: list[Result] = []
    for seed in seeds:
        torch.manual_seed(seed)
        model = make_model()
        ft = finetune(
            cfg, sub, model, train, val,
            lr=float(best_params["lr"]), weight_decay=float(best_params["weight_decay"]),
            epochs=int(best_params["epochs"]), seed=int(seed), device=device, init=init,
        )  # fmt: skip
        pv = predict_bags(model, val, level, device)
        thr = select_threshold(pv["p_ge"].to_numpy(), (pv["label"].to_numpy() >= level).astype(int))
        pe = predict_bags(model, eval_samples, level, device, with_attention=True)
        y = (pe["label"].to_numpy() >= level).astype(int)
        pred = pd.DataFrame(
            {
                "bag_id": pe["bag_id"].astype(str).to_numpy(),
                "y_true": y,
                "y_pred": (pe["p_ge"].to_numpy() >= thr).astype(int),  # ADR-0011 threshold rule
                "y_pred_t05": (pe["p_ge"].to_numpy() >= 0.5).astype(int),
                "p_ge": pe["p_ge"].to_numpy(),
                "block_id": block_id.loc[pe["bag_id"].astype(str).to_numpy()].to_numpy(),
                "parcel_ids": pe["parcel_ids"].to_numpy(),  # with the MIL attention: the risk map
                "attention": pe["attention"].to_numpy(),
            }
        )
        results.append(
            Result(
                model=model_name
                if label_fraction >= 1.0
                else f"{model_name}_f{round(100 * label_fraction)}",
                regime=fold.regime,
                fold_id=fold.fold_id,
                seed=int(seed),
                metrics={
                    "balanced_accuracy": balanced_accuracy(y, pred["y_pred"].to_numpy()),
                    "balanced_accuracy_t05": balanced_accuracy(y, pred["y_pred_t05"].to_numpy()),
                    "threshold": thr,
                    "best_epoch": float(ft.best_epoch),
                    "val_macro_f1": float(ft.best_val_f1),
                    "n_train_bags": float(len(train)),
                    "wall_clock_s": float(ft.wall_clock_s),
                },
                predictions=pred,
            )
        )
    meta = {
        "regime": fold.regime,
        "fold_id": fold.fold_id,
        "eval_split": eval_split,
        "label_fraction": label_fraction,
        "n_train_bags": len(train),
        "n_val_bags": len(val),
        "n_eval_bags": len(eval_samples),
        "best_params": dict(best_params),
    }
    return results, meta


def _with_train(fold: Fold, train_ids: list[str]) -> Fold:
    """The same fold restricted to a label fraction of its training bags (val/test unchanged)."""
    import dataclasses

    return dataclasses.replace(fold, train_bag_ids=list(train_ids))


def evaluate_pact(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    paths: Paths,
    **kw: object,
) -> list[Result]:
    """`evaluate_pact_fold` over several folds (the unit B6's `evaluate_b6` is called with)."""
    out: list[Result] = []
    for fold in folds:
        res, _ = evaluate_pact_fold(bags, obs, fold, cfg, paths, **kw)  # type: ignore[arg-type]
        out += res
    return out
