"""Fine-tuning — M14, T-084 (ADR-0011 / ADR-0017 / ADR-0019).

Bag-level supervised training of `PACT`: balanced bag sampler, `total_loss`,
AdamW with layer-wise learning-rate decay and a warm-up + cosine schedule, EMA
weights (the weights used for every evaluation), early stopping on validation
macro-F1, and train-split-only augmentation. Validation data is the only data
that steers training; the fold's test bags are never an argument.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import f1_score

from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.core.manifest import require_benchmark_locked
from pact.datasets.augment import augment_sequence
from pact.datasets.bagset import BagSample
from pact.datasets.collate import BagBatch, collate_bags
from pact.datasets.tokenize import TokenSequence
from pact.featurestore.schema import (
    OPT_FEATURES,
    OPT_RADIOMETRIC_FEATURES,
    SAR_FEATURES,
    SAR_RADIOMETRIC_FEATURES,
)
from pact.models.pact.heads import CORNHead
from pact.training.losses import total_loss
from pact.training.pretrain import _waiver
from pact.training.schedulers import warmup_cosine

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from omegaconf import DictConfig

    from pact.models.pact.model import PACT
    from pact.splits.regimes import Fold

_STAGE = "training"
_LOGGER = get_logger(__name__)
_SAR_SLOTS = [SAR_FEATURES.index(c) for c in SAR_RADIOMETRIC_FEATURES]
_OPT_SLOTS = [OPT_FEATURES.index(c) for c in OPT_RADIOMETRIC_FEATURES]
_SAR_CODE, _OPT_CODE = 0, 1  # Modality enum order


# --- layer-wise learning rates --------------------------------------------------


def _level(name: str, n_intra: int, n_cross: int) -> int:
    """Depth level of a parameter: 0 embeddings, 1..n_intra stage A, then stage B, top = head."""
    parts = name.split(".")
    if parts[0] == "hidden_proj" or (
        parts[0] == "encoder" and parts[1] in ("proj", "tau_enc", "quality")
    ):
        return 0
    if parts[0] == "encoder" and parts[1] == "branches":
        return 1 + int(parts[3])
    if parts[0] == "encoder" and parts[1] == "cross":
        return 1 + n_intra + int(parts[2])
    return n_intra + n_cross + 1  # encoder.norm, mil, heads, pretraining-only heads


def layerwise_lr_groups(
    model: PACT, head_lr: float, decay: float, weight_decay: float
) -> list[dict[str, object]]:
    """Optimizer groups covering EVERY parameter exactly once.

    `lr = head_lr * decay ** (levels below the head)`: embeddings learn slowest, the head
    fastest. Matrices decay with `weight_decay`; biases and norm parameters do not.
    """
    n_intra = len(cast(torch.nn.ModuleList, model.encoder.branches[0]))
    n_cross = len(model.encoder.cross)
    top = n_intra + n_cross + 1
    buckets: dict[tuple[int, bool], list[torch.nn.Parameter]] = {}
    for name, p in model.named_parameters():
        buckets.setdefault((_level(name, n_intra, n_cross), p.ndim >= 2), []).append(p)
    return [
        {
            "params": ps,
            "lr": head_lr * decay ** (top - level),
            "weight_decay": weight_decay if decays else 0.0,
            "level": level,
        }
        for (level, decays), ps in sorted(buckets.items())
    ]


# --- EMA ------------------------------------------------------------------------


class EMA:
    """Exponential moving average of the weights, with the standard warm-up.

    `d_t = min(decay, (1 + t) / (10 + t))`: a plain decay of 0.999 over the ~200 optimizer
    steps a 24-bag corpus gives would leave the average at ~80% initial weights.
    """

    def __init__(self, model: torch.nn.Module, decay: float) -> None:
        self.decay = decay
        self.step = 0
        self.shadow = {k: v.detach().clone() for k, v in model.state_dict().items()}

    @torch.no_grad()
    def update(self, model: torch.nn.Module) -> None:
        self.step += 1
        d = min(self.decay, (1 + self.step) / (10 + self.step))
        for k, v in model.state_dict().items():
            if v.dtype.is_floating_point:
                self.shadow[k].mul_(d).add_(v.detach(), alpha=1.0 - d)
            else:
                self.shadow[k].copy_(v)

    def snapshot(self) -> dict[str, torch.Tensor]:
        return {k: v.detach().cpu().clone() for k, v in self.shadow.items()}

    @torch.no_grad()
    def swap_in(self, model: torch.nn.Module) -> dict[str, torch.Tensor]:
        """Load the EMA weights into `model`; returns the raw weights to restore afterwards."""
        raw = {k: v.detach().clone() for k, v in model.state_dict().items()}
        model.load_state_dict(self.shadow)
        return raw


# --- sampling / augmentation -----------------------------------------------------


def balanced_bag_order(binary_labels: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """One epoch's bag indices, drawn with class-balanced probability (with replacement).

    Duplication happens only inside the TRAIN split's epoch; validation and test bags are
    never resampled.
    """
    n = len(binary_labels)
    counts = np.bincount(binary_labels.astype(int), minlength=2).astype(float)
    if (counts > 0).sum() < 2:
        return rng.permutation(n)
    w = 1.0 / counts[binary_labels.astype(int)]
    return rng.choice(n, size=n, replace=True, p=w / w.sum())


def _jitter(
    seq: TokenSequence, sigma_db: float, sigma_refl: float, rng: np.random.Generator
) -> TokenSequence:
    """B6's radiometric jitter on the SAR / optical radiometric slots (normalized units)."""
    f = seq.features.clone()
    for code, slots, sigma in (
        (_SAR_CODE, _SAR_SLOTS, sigma_db),
        (_OPT_CODE, _OPT_SLOTS, sigma_refl),
    ):
        if sigma <= 0.0:
            continue
        rows = torch.nonzero(seq.modality == code).flatten()
        if len(rows) == 0:
            continue
        noise = torch.from_numpy(rng.normal(0.0, sigma, size=(len(rows), len(slots)))).float()
        f[rows.unsqueeze(1), torch.tensor(slots).unsqueeze(0)] += noise
    return TokenSequence(f, seq.modality, seq.tau, seq.quality, seq.available, seq.parcel_id)


def _augment_bag(sample: BagSample, cfg: DictConfig, rng: np.random.Generator) -> BagSample:
    a = cfg.datasets.augment
    insts = []
    jitter_only = str(cfg.finetune.get("augment_mode", "full")) == "jitter_only"  # ablation A12
    for seq in sample.instances:
        s = seq if jitter_only else augment_sequence(seq, "train", cfg, rng)
        s = _jitter(
            s, float(a.radiometric_sigma_db), float(a.get("radiometric_sigma_refl", 0.0)), rng
        )
        insts.append(s)
    return BagSample(insts, sample.label, sample.bag_id, sample.parcel_ids, sample.meta)


def _to(batch: BagBatch, device: str) -> BagBatch:
    return BagBatch(
        features=batch.features.to(device),
        modality=batch.modality.to(device),
        tau=batch.tau.to(device),
        quality=batch.quality.to(device),
        token_mask=batch.token_mask.to(device),
        instance_mask=batch.instance_mask.to(device),
        label=batch.label.to(device),
        bag_id=batch.bag_id,
        parcel_ids=batch.parcel_ids,
    )


# --- prediction ------------------------------------------------------------------


@torch.no_grad()
def predict_bags(
    model: PACT,
    samples: list[BagSample],
    level: int,
    device: str = "cpu",
    batch_size: int = 8,
    with_attention: bool = False,
) -> pd.DataFrame:
    """Per-bag `p_ge` = P(severity >= level), the bag label, and the argmax severity (CORN).

    Eval mode (no dropout, no modality dropout, no augmentation); whichever weights are
    currently loaded in `model` are used, so call it with the EMA weights loaded.
    `with_attention=True` adds `parcel_ids` and the MIL `attention` over them (the risk map).
    """
    model.eval()
    rows: list[dict[str, object]] = []
    for k in range(0, len(samples), batch_size):
        batch = _to(collate_bags(samples[k : k + batch_size]), device)
        out = model(batch)
        p = model.head.prob_ge(out.bag_logits, level).cpu().numpy()
        head = model.head
        sev = (
            head.predict(out.bag_logits).cpu().numpy()
            if isinstance(head, CORNHead)
            else (p >= 0.5).astype(int) * level
        )
        for i, bid in enumerate(batch.bag_id):
            row: dict[str, object] = {
                "bag_id": bid,
                "label": int(batch.label[i]),
                "p_ge": float(p[i]),
                "pred_severity": int(sev[i]),
            }
            if with_attention:
                real = batch.instance_mask[i].cpu()
                row["parcel_ids"] = list(batch.parcel_ids[i])
                row["attention"] = out.instance_attention[i].cpu()[real].tolist()
            rows.append(row)
    cols = ["bag_id", "label", "p_ge", "pred_severity"]
    return pd.DataFrame(
        rows, columns=cols + (["parcel_ids", "attention"] if with_attention else [])
    )


def _val_macro_f1(pred: pd.DataFrame, level: int) -> float:
    y = (pred["label"].to_numpy() >= level).astype(int)
    yhat = (pred["p_ge"].to_numpy() >= 0.5).astype(int)
    return float(f1_score(y, yhat, average="macro", labels=[0, 1], zero_division=0))


# --- the loop --------------------------------------------------------------------


@dataclass
class FinetuneResult:
    state: dict[str, torch.Tensor]  # EMA weights at the best epoch
    history: list[dict[str, float]]
    best_epoch: int
    best_val_f1: float
    stopped_early: bool
    wall_clock_s: float


def finetune(
    cfg: DictConfig,
    fold: Fold,
    model: PACT,
    train: list[BagSample],
    val: list[BagSample],
    *,
    lr: float,
    weight_decay: float,
    epochs: int,
    seed: int,
    device: str = "cpu",
    init: Path | None = None,
) -> FinetuneResult:
    """Fine-tune `model` on `train`, steering only by `val`; leaves the best EMA weights loaded.

    Args:
        cfg: reads `finetune.*` and `datasets.augment.*`.
        fold: the fold the bags come from (checked by the benchmark guard).
        train / val: `BagSample` lists (the fold's train and val bags, tokenized once).
        lr: head learning rate; lower levels get `lr * lr_decay ** depth`.
        epochs: maximum epochs (early stopping may end sooner).
        init: a `pretrain()` checkpoint (`last.pt`) whose model weights initialise the model.

    Raises:
        PactError: no training bags (`no_train_bags`), or a benchmark-guard refusal.
    """
    require_benchmark_locked(fold.data_hash, _waiver(cfg))
    if not train:
        raise PactError("finetune: no training bags.", stage=_STAGE, reason_code="no_train_bags")
    ft = cfg.finetune
    level = int(ft.moderate_level)
    torch.manual_seed(seed)
    if init is not None:
        model.load_state_dict(torch.load(init, weights_only=True)["model"])
    model.to(device)

    bs = int(ft.batch_size)
    steps_per_epoch = math.ceil(len(train) / bs)
    total_steps = epochs * steps_per_epoch
    warm = min(int(ft.warmup_epochs) * steps_per_epoch, max(0, total_steps // 5))
    opt = torch.optim.AdamW(layerwise_lr_groups(model, lr, float(ft.lr_decay), weight_decay))
    sched = warmup_cosine(opt, warm, max(total_steps, warm + 1))
    ema = EMA(model, float(ft.ema_decay))
    labels_bin = np.array([int(s.label >= level) for s in train])

    history: list[dict[str, float]] = []
    best_f1, best_epoch, best_state, bad = -1.0, 0, ema.snapshot(), 0
    t0 = time.perf_counter()
    stopped = False
    for epoch in range(epochs):
        rng = np.random.default_rng([seed, epoch])
        order = balanced_bag_order(labels_bin, rng)
        model.train()
        sums: dict[str, float] = {}
        n_b = 0
        for k in range(0, len(order), bs):
            bags = [train[i] for i in order[k : k + bs]]
            if bool(ft.augment):
                bags = [_augment_bag(b, cfg, rng) for b in bags]
            batch = _to(collate_bags(bags), device)
            loss, bd = total_loss(model(batch), batch, cfg, epoch=epoch)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            ema.update(model)
            for name, v in bd.items():
                sums[name] = sums.get(name, 0.0) + v
            n_b += 1
        row = {name: v / n_b for name, v in sums.items()}

        if val:
            raw = ema.swap_in(model)  # evaluate with the EMA weights, then restore
            f1 = _val_macro_f1(predict_bags(model, val, level, device, bs), level)
            model.load_state_dict(raw)
        else:
            f1 = float("nan")
        row["val_macro_f1"] = f1
        history.append(row)
        if not val or f1 > best_f1:
            best_f1, best_epoch, best_state, bad = (f1 if val else 0.0), epoch, ema.snapshot(), 0
        else:
            bad += 1
            if bad >= int(ft.patience):
                stopped = True
                break

    model.load_state_dict({k: v.to(device) for k, v in best_state.items()})
    _LOGGER.info("finetune: %d epochs, best %d (val F1 %.3f)", len(history), best_epoch, best_f1)
    return FinetuneResult(
        best_state, history, best_epoch, best_f1, stopped, time.perf_counter() - t0
    )


# --- T-086: hyper-parameter search under B6's budget ---------------------------------


def search_pact(
    cfg: DictConfig,
    fold: Fold,
    make_model: Callable[[], PACT],
    train: list[BagSample],
    val: list[BagSample],
    device: str = "cpu",
) -> dict[str, float | int]:
    """Optuna TPE search of `{lr, weight_decay, epochs}`, scored on VALIDATION bags only.

    The budget is B6's verbatim (`cfg.finetune.search`: 30 trials, TPE seeded at `cfg.seed`,
    the same three parameters and bounds; ADR-0019 / ADR-0021). Each trial fine-tunes a fresh
    model and is scored by balanced accuracy at threshold 0.5 on `val`. No test bag is an
    argument of this function.

    Returns:
        The best parameters (`lr`, `weight_decay`, `epochs`), plus `best_value` and `n_trials`.

    Raises:
        PactError: empty `val` (`empty_val_split`) or a single-class `train`
            (`degenerate_train_labels`), as B6's `fit_b6`.
    """
    import optuna

    from pact.evaluation.metrics import balanced_accuracy

    level = int(cfg.finetune.moderate_level)
    if not val:
        raise PactError(
            "search_pact: no validation bags: cannot score a search.",
            stage=_STAGE,
            reason_code="empty_val_split",
        )
    if len({int(s.label >= level) for s in train}) < 2:
        raise PactError(
            "search_pact: the train split has a single class.",
            stage=_STAGE,
            reason_code="degenerate_train_labels",
        )
    sp = cfg.finetune.search
    seed = int(cfg.seed)
    y_val = np.array([int(s.label >= level) for s in val])

    def objective(trial: optuna.Trial) -> float:
        lr = trial.suggest_float("lr", float(sp.lr[0]), float(sp.lr[1]), log=True)
        wd = trial.suggest_float(
            "weight_decay", float(sp.weight_decay[0]), float(sp.weight_decay[1]), log=True
        )
        epochs = trial.suggest_int("epochs", int(sp.epochs[0]), int(sp.epochs[1]))
        torch.manual_seed(seed)
        model = make_model()
        finetune(
            cfg, fold, model, train, val,
            lr=lr, weight_decay=wd, epochs=epochs, seed=seed, device=device,
        )  # fmt: skip
        pred = predict_bags(model, val, level, device)
        return balanced_accuracy(y_val, (pred["p_ge"].to_numpy() >= 0.5).astype(int))

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=seed))
    study.optimize(objective, n_trials=int(sp.n_trials))
    return {
        **study.best_params,
        "best_value": float(study.best_value),
        "n_trials": len(study.trials),
    }


def bag_embedder(model: PACT, device: str = "cpu") -> Callable[[BagSample], np.ndarray]:
    """Frozen-encoder bag embedding for `linear_probe`: the mean of the bag's instance embeddings.

    Deliberately bypasses the (untrained) MIL pooling: the probe measures what the PRETRAINED
    encoder learned, not what a randomly initialised attention head does with it.
    """

    @torch.no_grad()
    def embed(sample: BagSample) -> np.ndarray:
        model.eval()
        batch = _to(collate_bags([sample]), device)
        z = model(batch).embeddings["instance"][0][batch.instance_mask[0]]
        return z.mean(dim=0).cpu().numpy()

    return embed
