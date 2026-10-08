"""Pretraining — M14, ADR-0017. T-071: the unlabelled corpus. T-074: the loop. T-075: linear probe.

The corpus is every (parcel, season) whose observations lie in the fold's
**train domain** — `fold.train_districts` × `fold.train_seasons` — minus any
parcel that sits in a val/test bag. It is **input features only**: items are
`TokenSequence`s (C-09, no label field), and the builder refuses an `obs`
frame that carries a label-like column, so no label is reachable from the
pretraining path. Nothing is fitted here; the fold's `Normalizer` is applied
by `tokenize_parcel`. Pretraining sequences are the parcel's *whole season*
(no bag window), real acquisitions only (ADR-0008).

Parcel-seasons with an unanchored row (null `tau_gdd`) cannot be placed on
the thermal axis; they are excluded **and counted** (`n_unanchored`, logged),
never silently dropped or imputed (R7).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
import torch
from omegaconf import OmegaConf
from torch.utils.data import Dataset

from pact.core.exceptions import LeakageError, PactError
from pact.core.logging import get_logger
from pact.core.manifest import require_benchmark_locked
from pact.core.paths import get_paths
from pact.core.seeds import set_all_seeds
from pact.core.types import Modality
from pact.datasets.tokenize import _D_MAX, TokenSequence, pad_and_mask, tokenize_parcel
from pact.models.pact.model import PretrainOutput
from pact.training.losses import (
    contrastive_loss,
    cross_modal_pairs,
    cross_modal_translation_loss,
    reconstruction_loss,
    target_cell_mask,
)
from pact.training.masking import (
    compose_masks,
    date_block_mask,
    modality_mask,
    random_token_mask,
    spectral_group_mask,
)
from pact.training.schedulers import warmup_cosine

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pandas as pd
    from omegaconf import DictConfig

    from pact.datasets.bagset import BagSample
    from pact.splits.normalize import Normalizer
    from pact.splits.regimes import Fold

_STAGE = "training"
_LOGGER = get_logger(__name__)
_LABEL_COLS = frozenset(
    {"label", "label_severity", "label_source", "label_confidence", "is_positive", "severity"}
)
_KEY_COLS = ("parcel_id", "district", "season")


class PretrainCorpus(Dataset[TokenSequence]):
    """Unlabelled, fold-restricted parcel-season sequences for MAE pretraining.

    `keys` are the retained `(parcel_id, season)` pairs, sorted; `n_unanchored`
    counts parcel-seasons excluded for null `tau_gdd`.
    """

    def __init__(
        self,
        groups: dict[tuple[str, int], pd.DataFrame],
        normalizer: Normalizer,
        cfg: DictConfig,
        n_unanchored: int,
    ) -> None:
        self._groups = groups
        self.keys = sorted(groups)
        self._normalizer = normalizer
        self._cfg = cfg
        self.n_unanchored = n_unanchored
        # Pretraining sequences are static (no augmentation), so each is tokenized once, not per
        # epoch: re-tokenizing 12k parcel-seasons from pandas every epoch left the GPU idle.
        self._cache: dict[int, TokenSequence] = {}

    def __len__(self) -> int:
        return len(self.keys)

    def __getitem__(self, i: int) -> TokenSequence:
        seq = self._cache.get(i)
        if seq is None:
            seq = tokenize_parcel(self._groups[self.keys[i]], self._cfg, self._normalizer)
            self._cache[i] = seq
        return seq


def build_pretrain_corpus(
    obs: pd.DataFrame,
    bags: pd.DataFrame,
    fold: Fold,
    normalizer: Normalizer,
    cfg: DictConfig,
) -> PretrainCorpus:
    """Assemble the fold's unlabelled pretraining corpus (T-071).

    Args:
        obs: C-05 observation rows (with `district`, `season`) — may cover
            more than the train domain; it is restricted here.
        bags: C-02 bag frame — used **only** for `parcel_ids` of val/test bags,
            to exclude them. Its labels are never read.
        fold: C-07 `Fold`.
        normalizer: the fold's C-16 `Normalizer`.
        cfg: reads `cfg.datasets.min_pretrain_parcel_seasons`.

    Raises:
        PactError: `obs` has a label-like column (`label_in_pretrain_path`),
            lacks a key column (`missing_obs_columns`), or the corpus is below
            the size floor (`corpus_too_small`).
    """
    leaked = _LABEL_COLS & set(obs.columns)
    if leaked:
        raise PactError(
            f"build_pretrain_corpus: obs carries label column(s) {sorted(leaked)} — "
            "pretraining is input-features-only (ADR-0017).",
            stage=_STAGE,
            reason_code="label_in_pretrain_path",
        )
    missing = [c for c in _KEY_COLS if c not in obs.columns]
    if missing:
        raise PactError(
            f"build_pretrain_corpus: obs missing column(s) {missing}.",
            stage=_STAGE,
            reason_code="missing_obs_columns",
        )

    held_out = set(fold.val_bag_ids) | set(fold.test_bag_ids)
    held_parcels = {
        str(p) for ids in bags.loc[bags["bag_id"].isin(held_out), "parcel_ids"] for p in ids
    }
    in_domain = obs["district"].isin(fold.train_districts) & obs["season"].isin(fold.train_seasons)
    kept = obs[in_domain & ~obs["parcel_id"].astype(str).isin(held_parcels)]

    groups: dict[tuple[str, int], pd.DataFrame] = {}
    n_unanchored = 0
    for (pid, season), g in kept.groupby(["parcel_id", "season"]):
        if g["tau_gdd"].isna().any():
            n_unanchored += 1
            continue
        groups[(str(pid), int(str(season)))] = g

    floor = int(cfg.datasets.min_pretrain_parcel_seasons)
    if len(groups) < floor:
        raise PactError(
            f"build_pretrain_corpus: {len(groups)} parcel-seasons < floor {floor} "
            f"({n_unanchored} excluded as unanchored).",
            stage=_STAGE,
            reason_code="corpus_too_small",
        )
    _LOGGER.info(
        "pretrain corpus: %d parcel-seasons (%d unanchored excluded), fold %s/%d",
        len(groups),
        n_unanchored,
        fold.regime,
        fold.fold_id,
    )
    return PretrainCorpus(groups, normalizer, cfg, n_unanchored)


# --- T-074: the pretraining loop -------------------------------------------


@dataclass
class PretrainResult:
    history: list[dict[str, float]]  # one dict per epoch: total, reconstruction, translation, ...
    wall_clock_s: float  # cumulative across resumes
    epochs_run: int
    checkpoint: Path
    n_params: int
    skipped_contrastive_batches: int = 0
    config: dict[str, object] = field(default_factory=dict)


_DIRECTIONS = ((Modality.SAR, Modality.OPT), (Modality.OPT, Modality.SAR))


def _is_vanilla(cfg: DictConfig) -> bool:
    """Ablation A6: `pretrain.masking: vanilla` = random-token MAE, reconstruction only."""
    return str(cfg.pretrain.get("masking", "structured")) == "vanilla"


def _waiver(cfg: DictConfig | None) -> str:
    """`cfg.protocol.benchmark_lock_waiver`, or empty when absent."""
    if cfg is None:
        return ""
    return str(OmegaConf.select(cfg, "protocol.benchmark_lock_waiver", default="") or "")


def _pad_field(
    seqs: list[TokenSequence], name: str, max_len: int, dtype: torch.dtype
) -> torch.Tensor:
    out = torch.zeros(len(seqs), max_len, dtype=dtype)
    for i, s in enumerate(seqs):
        out[i, : len(s)] = getattr(s, name)
    return out


def _structured_mask(
    seq: TokenSequence, rng: np.random.Generator, vanilla: bool = False
) -> torch.Tensor:
    """The four ADR-0017 strategies at their default rates, OR-composed (A6: random tokens only)."""
    if vanilla:
        return random_token_mask(seq, rng)
    return compose_masks(
        random_token_mask(seq, rng),
        date_block_mask(seq, rng),
        modality_mask(seq, rng),
        spectral_group_mask(seq, rng),
    )


def _batch(corpus: PretrainCorpus, idxs: list[int], epoch: int, cfg: DictConfig) -> dict:
    """Pad, mask and pair one batch. A sample's mask depends only on (seed, epoch, corpus index)."""
    max_len = int(cfg.pretrain.max_len)
    seqs = [corpus[i] for i in idxs]
    feats, tmask = pad_and_mask(seqs, max_len)
    hidden = torch.zeros(len(seqs), max_len, _D_MAX, dtype=torch.bool)
    for b, (i, s) in enumerate(zip(idxs, seqs, strict=True)):
        rng = np.random.default_rng([int(cfg.seed), epoch, i])
        hidden[b, : len(s)] = _structured_mask(s, rng, vanilla=_is_vanilla(cfg))
    tol = float(cfg.pretrain.translation_tau_tol_gdd)
    pairs = {
        tgt: [cross_modal_pairs(s, src, tgt, tol)[1] for s in seqs] for src, tgt in _DIRECTIONS
    }
    missing = feats.isnan()  # NaN cells: flagged to the model, never a loss target
    feats = feats.nan_to_num(0.0)
    return {
        "features": feats * ~hidden,  # model input: hidden cells zeroed
        "target": feats,
        "score_hidden": hidden & ~missing,  # cells the loss may score
        "missing": missing,
        "modality": _pad_field(seqs, "modality", max_len, torch.int64),
        "quality": _pad_field(seqs, "quality", max_len, torch.int64),
        "tau": _pad_field(seqs, "tau", max_len, torch.float32),
        "token_mask": tmask,
        "hidden": hidden | missing,  # what the model is told is unavailable
        "pairs": pairs,
    }


_TENSOR_KEYS = (
    "features",
    "target",
    "modality",
    "tau",
    "quality",
    "token_mask",
    "hidden",
    "score_hidden",
    "missing",
)


def _move(b: dict, device: torch.device | str) -> dict:
    """Move a batch's tensors to `device` (pair index lists stay on CPU: indexing accepts them)."""
    return {k: (v.to(device) if k in _TENSOR_KEYS else v) for k, v in b.items()}


def _losses(out: PretrainOutput, b: dict, cfg: DictConfig) -> tuple[torch.Tensor, dict[str, float]]:
    w = cfg.pretrain.loss_weights
    target = b["target"]
    parts: dict[str, torch.Tensor] = {
        "reconstruction": reconstruction_loss(out.recon, target, b["score_hidden"], b["modality"])
    }
    per_dir = []
    for tgt, idx_list in b["pairs"].items() if not _is_vanilla(cfg) else ():
        rows = [(bi, idx) for bi, idx in enumerate(idx_list) if len(idx)]
        if not rows:
            continue
        pred = torch.cat([out.translation[bi, idx] for bi, idx in rows])
        true = torch.cat([target[bi, idx] for bi, idx in rows])
        ok = ~torch.cat([b["missing"][bi, idx] for bi, idx in rows])
        per_dir.append(
            cross_modal_translation_loss(
                pred,
                true,
                torch.ones(len(pred), dtype=torch.bool, device=pred.device),
                tgt,
                valid=ok,
            )
        )
    if per_dir:
        parts["translation"] = torch.stack(per_dir).mean()
    if out.z_abs.shape[0] >= 2 and not _is_vanilla(cfg):
        parts["contrastive"] = contrastive_loss(
            out.z_abs, out.z_res, float(cfg.pretrain.contrastive_temperature)
        )
    total = torch.stack([float(w[k]) * v for k, v in parts.items()]).sum()
    return total, {k: float(v.detach()) for k, v in parts.items()}


def _save(path: Path, state: dict) -> None:
    tmp = path.with_suffix(".tmp")
    torch.save(state, tmp)
    tmp.replace(path)  # atomic: a crash mid-write never leaves a torn last.pt


def pretrain(
    cfg: DictConfig,
    fold: Fold,
    corpus: PretrainCorpus,
    model: torch.nn.Module,
    out_dir: Path,
    *,
    resume: bool = True,
    tracking_uri: str | None = None,
) -> PretrainResult:
    """Structured cross-modal MAE pretraining (ADR-0017): AdamW, warmup + cosine.

    Args:
        cfg: reads `seed` and the `pretrain` block (lr, weight_decay, warmup_epochs,
            epochs, batch_size, max_len, loss_weights, translation/contrastive settings).
        fold: the fold the `corpus` was restricted to (T-071). Checked, not trusted:
            a corpus season outside `fold.train_seasons` raises `LeakageError`.
        corpus: from `build_pretrain_corpus`.
        model: `model.pretrain_forward(features, modality, tau, quality, token_mask, hidden)
            -> PretrainOutput` (or the module's own `forward` with that signature) on padded
            `[B,T,d]` batches; hidden cells arrive zeroed in `features`.
        out_dir: holds `last.pt` (model/optimizer/scheduler/history, written atomically
            each epoch).
        resume: continue from `out_dir/last.pt` if present. Per-epoch order and masks
            derive from `(seed, epoch)` alone, so a resumed run equals an uninterrupted one.
        tracking_uri: MLflow store; default `<outputs>/mlruns`.

    Returns:
        `PretrainResult` with per-epoch losses and cumulative wall-clock seconds.
    """
    require_benchmark_locked(fold.data_hash, _waiver(cfg))
    if not isinstance(corpus, PretrainCorpus):
        raise PactError(
            "pretrain: corpus must come from build_pretrain_corpus (fold-restricted, label-free).",
            stage=_STAGE,
            reason_code="corpus_not_fold_restricted",
        )
    stray = sorted({s for _, s in corpus.keys} - set(fold.train_seasons))
    if stray:
        raise LeakageError(
            f"pretrain: corpus has season(s) {stray} outside fold.train_seasons.",
            stage=_STAGE,
            reason_code="corpus_outside_train_domain",
        )

    p = cfg.pretrain
    epochs, bs = int(p.epochs), int(p.batch_size)
    set_all_seeds(int(cfg.seed))
    device = next(model.parameters()).device  # batches follow the model
    out_dir.mkdir(parents=True, exist_ok=True)
    opt = torch.optim.AdamW(model.parameters(), lr=float(p.lr), weight_decay=float(p.weight_decay))
    steps_per_epoch = -(-len(corpus) // bs)
    total_steps = epochs * steps_per_epoch
    # a run shorter than the configured warm-up (e.g. a pilot) warms up for at most a fifth of it
    warm = min(int(p.warmup_epochs) * steps_per_epoch, max(0, total_steps // 5))
    sched = warmup_cosine(opt, warm, max(total_steps, warm + 1))

    ckpt = out_dir / "last.pt"
    history: list[dict[str, float]] = []
    elapsed, start_epoch, skipped = 0.0, 0, 0
    if resume and ckpt.exists():
        st = torch.load(ckpt, weights_only=True)
        model.load_state_dict(st["model"])
        opt.load_state_dict(st["opt"])
        sched.load_state_dict(st["sched"])
        history, elapsed = st["history"], st["elapsed"]
        start_epoch, skipped = st["epoch"], st["skipped"]

    import mlflow  # lazy: slow import

    mlflow.set_tracking_uri(tracking_uri or f"file:{get_paths(cfg).outputs / 'mlruns'}")
    mlflow.set_experiment("pact-pretrain")
    t0 = time.perf_counter()
    n_params = sum(q.numel() for q in model.parameters())
    wall = elapsed
    with mlflow.start_run(run_name=f"{fold.regime}-fold{fold.fold_id}"):
        mlflow.log_params(
            {
                "regime": fold.regime,
                "fold_id": fold.fold_id,
                "seed": int(cfg.seed),
                "n_params": n_params,
                "n_corpus": len(corpus),
                "epochs": epochs,
                "batch_size": bs,
                "lr": float(p.lr),
                "start_epoch": start_epoch,
            }
        )
        model.train()
        fwd = getattr(model, "pretrain_forward", model)  # PACT exposes the contract as a method
        for epoch in range(start_epoch, epochs):
            torch.manual_seed(int(cfg.seed) * 100_003 + epoch)
            order = np.random.default_rng([int(cfg.seed), epoch]).permutation(len(corpus)).tolist()
            sums: dict[str, float] = {}
            n_batches = 0
            for k in range(0, len(order), bs):
                b = _move(_batch(corpus, order[k : k + bs], epoch, cfg), device)
                out = fwd(
                    b["features"],
                    b["modality"],
                    b["tau"],
                    b["quality"],
                    b["token_mask"],
                    b["hidden"],
                )
                total, parts = _losses(out, b, cfg)
                if "contrastive" not in parts:
                    skipped += 1
                opt.zero_grad()
                total.backward()
                opt.step()
                sched.step()
                parts["total"] = float(total.detach())
                for name, v in parts.items():
                    sums[name] = sums.get(name, 0.0) + v
                n_batches += 1
            row = {name: v / n_batches for name, v in sums.items()}
            history.append(row)
            wall = elapsed + time.perf_counter() - t0
            mlflow.log_metrics({f"pretrain/{k}": v for k, v in row.items()}, step=epoch)
            _save(
                ckpt,
                {
                    "model": model.state_dict(),
                    "opt": opt.state_dict(),
                    "sched": sched.state_dict(),
                    "history": history,
                    "elapsed": wall,
                    "epoch": epoch + 1,
                    "skipped": skipped,
                },
            )
        mlflow.log_metric("pretrain/wall_clock_s", wall)
    _LOGGER.info("pretrain done: %d epochs, %.1fs wall-clock", len(history), wall)
    return PretrainResult(history, wall, len(history), ckpt, n_params, skipped)


# --- T-075: linear probe (Gate G6 input) -----------------------------------


def linear_probe(
    embed: Callable[[BagSample], np.ndarray | torch.Tensor],
    fold: Fold,
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    normalizer: Normalizer,
    cfg: DictConfig,
) -> dict[str, float | int]:
    """Frozen-encoder linear probe on a held-out VALIDATION fold (ADR-0017, Gate G6).

    Embeds every train bag and every val bag with `embed` (run under
    `torch.inference_mode`, so a pretrained encoder cannot receive gradients),
    fits standardisation + a class-balanced multinomial logistic regression on
    the TRAIN embeddings only, and scores the VAL bags. The fold's test bags are
    never built into a dataset, so they are never embedded or scored.

    Args:
        embed: frozen `BagSample -> [D]` embedding (e.g. the pretrained encoder,
            instance embeddings pooled to a bag vector).
        fold, bags, obs, normalizer, cfg: as for `BagDataset` (T-058).

    Returns:
        `balanced_accuracy` and `macro_f1` on the val bags (severity classes as
        labelled), plus `n_train`, `n_val`. This is the probe half of G6: it is
        compared with a from-scratch fine-tuned model by the caller (T-084).

    Raises:
        PactError: no val bags (`probe_no_val_bags`) or fewer than two train
            classes (`probe_single_class`) — a probe cannot be fit or scored.
    """
    require_benchmark_locked(fold.data_hash, _waiver(cfg))
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    from pact.datasets.bagset import BagDataset
    from pact.evaluation.metrics import balanced_accuracy, macro_f1

    def embed_split(split: str) -> tuple[np.ndarray, np.ndarray]:
        ds = BagDataset(bags, obs, fold, split, normalizer, cfg)
        xs, ys = [], []
        with torch.inference_mode():
            for i in range(len(ds)):
                sample = ds[i]
                xs.append(np.asarray(embed(sample), dtype=np.float64).reshape(-1))
                ys.append(sample.label)
        return (np.stack(xs) if xs else np.zeros((0, 0))), np.asarray(ys, dtype=int)

    x_tr, y_tr = embed_split("train")
    x_va, y_va = embed_split("val")
    if len(y_va) == 0:
        raise PactError(
            "linear_probe: fold has no val bags.", stage=_STAGE, reason_code="probe_no_val_bags"
        )
    if len(set(y_tr.tolist())) < 2:
        raise PactError(
            "linear_probe: train bags have a single class.",
            stage=_STAGE,
            reason_code="probe_single_class",
        )
    scaler = StandardScaler().fit(x_tr)
    clf = LogisticRegression(
        class_weight="balanced", C=1.0, max_iter=1000, random_state=int(cfg.seed)
    )
    clf.fit(scaler.transform(x_tr), y_tr)
    pred = clf.predict(scaler.transform(x_va))
    return {
        "balanced_accuracy": balanced_accuracy(y_va, pred),
        "macro_f1": macro_f1(y_va, pred),
        "n_train": len(y_tr),
        "n_val": len(y_va),
    }


@torch.no_grad()
def translation_report(
    model: torch.nn.Module,
    seqs: list[TokenSequence],
    cfg: DictConfig,
    device: str = "cpu",
    batch_size: int = 64,
) -> dict[str, float]:
    """Held-out cross-modal translation quality: Pearson r between predicted and true features.

    For each sequence the co-observed SAR->optical and optical->SAR token pairs
    (`cross_modal_pairs`, tolerance `cfg.pretrain.translation_tau_tol_gdd`) are scored on the
    target modality's standardized columns, with missing (NaN) target cells excluded. Returns the
    mean per-column r for each direction (`r_sar_to_opt`, `r_opt_to_sar`), the optical NDVI r
    (`r_ndvi`) and the number of pairs. The model must implement the pretraining contract.
    """
    from pact.featurestore.schema import OPT_FEATURES

    fwd = getattr(model, "pretrain_forward", model)
    model.eval()
    max_len = int(cfg.pretrain.max_len)
    tol = float(cfg.pretrain.translation_tau_tol_gdd)
    ndvi = OPT_FEATURES.index("ndvi")
    acc: dict[Modality, list[tuple[torch.Tensor, torch.Tensor, torch.Tensor]]] = {
        Modality.OPT: [],
        Modality.SAR: [],
    }
    for k in range(0, len(seqs), batch_size):
        chunk = seqs[k : k + batch_size]
        feats, tmask = pad_and_mask(chunk, max_len)
        missing = feats.isnan()
        feats = feats.nan_to_num(0.0)
        none_hidden = torch.zeros(len(chunk), max_len, _D_MAX, dtype=torch.bool)
        out = fwd(
            (feats * ~missing).to(device),
            _pad_field(chunk, "modality", max_len, torch.int64).to(device),
            _pad_field(chunk, "tau", max_len, torch.float32).to(device),
            _pad_field(chunk, "quality", max_len, torch.int64).to(device),
            tmask.to(device),
            (none_hidden | missing).to(device),
        )
        pred = out.translation.cpu()
        for i, s in enumerate(chunk):
            for src, tgt in _DIRECTIONS:
                _, ti = cross_modal_pairs(s, src, tgt, tol)
                if len(ti):
                    acc[tgt].append((pred[i, ti], feats[i, ti], ~missing[i, ti]))
    report: dict[str, float] = {}
    for tgt, key in ((Modality.OPT, "r_sar_to_opt"), (Modality.SAR, "r_opt_to_sar")):
        if not acc[tgt]:
            report[key] = float("nan")
            continue
        p = torch.cat([a[0] for a in acc[tgt]])
        t = torch.cat([a[1] for a in acc[tgt]])
        ok = torch.cat([a[2] for a in acc[tgt]])
        codes = torch.full((len(p),), list(Modality).index(tgt), dtype=torch.int64)
        scored = target_cell_mask(codes)
        rs = []
        for j in range(_D_MAX):
            sel = scored[:, j] & ok[:, j]
            if int(sel.sum()) > 2 and float(t[sel, j].std()) > 0 and float(p[sel, j].std()) > 0:
                rs.append(float(torch.corrcoef(torch.stack([p[sel, j], t[sel, j]]))[0, 1]))
        report[key] = float(np.mean(rs)) if rs else float("nan")
        if tgt is Modality.OPT:
            sel = ok[:, ndvi]
            report["r_ndvi"] = (
                float(torch.corrcoef(torch.stack([p[sel, ndvi], t[sel, ndvi]]))[0, 1])
                if int(sel.sum()) > 2
                else float("nan")
            )
            report["n_pairs_sar_to_opt"] = float(len(p))
        else:
            report["n_pairs_opt_to_sar"] = float(len(p))
    return report
