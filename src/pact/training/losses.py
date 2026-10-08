"""Pretraining objectives — M14, T-073, ADR-0017 (lever L6).

Three tensor-level losses; the model that produces `pred` / embeddings is
T-074's concern. All are plain means over *scored cells*, and an empty
scored set raises (`empty_loss_mask`) instead of returning NaN.

Scored columns. A token's feature vector is zero-padded to `d_max`, and only
some columns are standardized by the fold's `Normalizer`. ADR-0017 scores
reconstruction "on per-feature standardized values", so a cell is scorable
only if it is one of its modality's `NORMALIZED_FEATURES` columns — never
zero padding, τ, nominal codes (`relative_orbit`) or the already-relative
peer/self residuals (whose scale would dominate or whose values are fold
overlay products).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch
import torch.nn.functional as F  # noqa: N812

from pact.core.exceptions import PactError
from pact.core.types import Modality
from pact.datasets.tokenize import _D_MAX, _FEATURES_BY_MOD, _MOD_CODE
from pact.splits.normalize import NORMALIZED_FEATURES

if TYPE_CHECKING:
    from omegaconf import DictConfig

    from pact.datasets.collate import BagBatch
    from pact.datasets.tokenize import TokenSequence
    from pact.models.pact.model import PACTOutput

_STAGE = "training"

# [n_modalities, d_max] bool: row m = standardized columns of modality code m.
_TARGET_COLS = torch.zeros(len(_MOD_CODE), _D_MAX, dtype=torch.bool)
for _mod, _code in _MOD_CODE.items():
    for _j, _col in enumerate(_FEATURES_BY_MOD[_mod]):
        _TARGET_COLS[_code, _j] = _col in NORMALIZED_FEATURES[_mod]


def target_cell_mask(modality: torch.Tensor) -> torch.Tensor:
    """Scorable cells for tokens with Modality codes `modality` `[...]` -> bool `[..., d_max]`."""
    return _TARGET_COLS.to(modality.device)[modality]


def _masked_mse(pred: torch.Tensor, target: torch.Tensor, cells: torch.Tensor) -> torch.Tensor:
    if pred.shape != target.shape or pred.shape != cells.shape:
        raise PactError(
            f"loss: shape mismatch pred={tuple(pred.shape)} target={tuple(target.shape)} "
            f"cells={tuple(cells.shape)}.",
            stage=_STAGE,
            reason_code="loss_shape_mismatch",
        )
    if not cells.any():
        raise PactError(
            "loss: no scored cells (mask hides nothing scorable).",
            stage=_STAGE,
            reason_code="empty_loss_mask",
        )
    return ((pred - target)[cells] ** 2).mean()


def reconstruction_loss(
    pred: torch.Tensor, target: torch.Tensor, mask: torch.Tensor, modality: torch.Tensor
) -> torch.Tensor:
    """Masked feature reconstruction — mean squared error over hidden, scorable cells.

    Args:
        pred, target: `[..., d_max]` standardized feature values (fold `Normalizer` scale).
        mask: `[..., d_max]` bool, True = hidden (a T-072 `Mask`).
        modality: `[...]` int Modality codes of the tokens.
    """
    return _masked_mse(pred, target, mask & target_cell_mask(modality))


def cross_modal_pairs(
    seq: TokenSequence, source: Modality, target: Modality, tol_gdd: float
) -> tuple[torch.Tensor, torch.Tensor]:
    """Co-observed (source token, target token) index pairs of one sequence.

    Each `target` token is paired with the nearest-τ `source` token provided
    `|Δτ| <= tol_gdd` (GDD); targets with no such source are left out — no
    pair is ever made by interpolation (ADR-0008). Returns `(src_idx, tgt_idx)`.
    """
    src = torch.nonzero(seq.modality == _MOD_CODE[source]).flatten()
    tgt = torch.nonzero(seq.modality == _MOD_CODE[target]).flatten()
    empty = torch.zeros(0, dtype=torch.int64)
    if len(src) == 0 or len(tgt) == 0:
        return empty, empty
    dist = (seq.tau[tgt][:, None] - seq.tau[src][None, :]).abs()  # [n_tgt, n_src]
    best, arg = dist.min(dim=1)
    ok = best <= tol_gdd
    return src[arg[ok]], tgt[ok]


def cross_modal_translation_loss(
    pred: torch.Tensor,
    target: torch.Tensor,
    mask: torch.Tensor,
    target_modality: Modality,
    valid: torch.Tensor | None = None,
) -> torch.Tensor:
    """Translation loss — predict the other modality's features from one modality alone.

    Args:
        pred: `[P, d_max]` predicted target-modality features for P co-observed
            pairs (e.g. optical from SAR; see `cross_modal_pairs`).
        target: `[P, d_max]` true standardized features of the target tokens.
        mask: `[P]` bool — which pairs are scored (True = the target token was
            hidden from the model's input).
        target_modality: modality being predicted; selects the scored columns.
        valid: optional `[P, d_max]` bool, False where the target cell was missing in the data
            (NaN in C-05); such cells are never scored.
    """
    codes = torch.full(
        (pred.shape[0],), _MOD_CODE[target_modality], dtype=torch.int64, device=pred.device
    )
    cells = mask.to(pred.device)[:, None] & target_cell_mask(codes)
    if valid is not None:
        cells = cells & valid.to(pred.device)
    return _masked_mse(pred, target, cells)


def contrastive_loss(z_abs: torch.Tensor, z_res: torch.Tensor, temperature: float) -> torch.Tensor:
    """Symmetric InfoNCE between the absolute and peer-residual views of the same parcels.

    Args:
        z_abs, z_res: `[B, D]` embeddings; row i of both is the same parcel
            (positive pair), every other row in the batch is a negative.
        temperature: softmax temperature (`cfg.pretrain.contrastive_temperature`).
    """
    if z_abs.shape != z_res.shape or z_abs.ndim != 2:
        raise PactError(
            f"contrastive_loss: need two [B, D] tensors, got {tuple(z_abs.shape)} "
            f"and {tuple(z_res.shape)}.",
            stage=_STAGE,
            reason_code="loss_shape_mismatch",
        )
    if z_abs.shape[0] < 2:
        raise PactError(
            "contrastive_loss: batch of 1 has no negatives.",
            stage=_STAGE,
            reason_code="contrastive_batch_too_small",
        )
    logits = F.normalize(z_abs, dim=1) @ F.normalize(z_res, dim=1).T / temperature
    labels = torch.arange(logits.shape[0], device=logits.device)
    return (F.cross_entropy(logits, labels) + F.cross_entropy(logits.T, labels)) / 2


# --- T-083: fine-tuning losses --------------------------------------------------


def corn_loss(logits: torch.Tensor, targets: torch.Tensor, n_classes: int = 5) -> torch.Tensor:
    """CORN ordinal loss (Shi et al. 2023): conditional binary tasks, pooled.

    For each k = 0..K-2 the sigmoid of logit k models `P(y > k | y >= k)`: it is trained
    only on the samples with `y >= k` (all of them for k=0) against the target `y > k`.
    Cells are pooled across k and averaged, so a rare severity level is not drowned out.

    Args:
        logits: `[B, K-1]` conditional logits (`CORNHead.forward`).
        targets: `[B]` integer severities in `0..K-1`.
    """
    k = torch.arange(n_classes - 1, device=logits.device)
    used = targets.unsqueeze(1) >= k  # [B, K-1]: sample counts toward task k
    if not bool(used.any()):
        raise PactError("corn_loss: no samples.", stage=_STAGE, reason_code="empty_loss_mask")
    t = (targets.unsqueeze(1) > k).to(logits.dtype)
    per_cell = F.binary_cross_entropy_with_logits(logits, t, reduction="none")
    return per_cell[used].mean()


def focal_loss(
    logits: torch.Tensor,
    targets: torch.Tensor,
    gamma: float = 2.0,
    alpha: float | None = None,
    mask: torch.Tensor | None = None,
) -> torch.Tensor:
    """Binary focal loss (Lin et al. 2017) on logits; equals BCE-with-logits at `gamma=0`.

    `alpha` (if given) weights positives by `alpha` and negatives by `1 - alpha`.
    `mask` (bool, same shape) selects the scored entries.
    """
    t = targets.to(logits.dtype)
    ce = F.binary_cross_entropy_with_logits(logits, t, reduction="none")
    p_t = torch.exp(-ce)  # probability assigned to the true class
    loss = (1.0 - p_t) ** gamma * ce
    if alpha is not None:
        loss = loss * torch.where(t > 0.5, alpha, 1.0 - alpha)
    if mask is not None:
        if not bool(mask.any()):
            raise PactError("focal_loss: empty mask.", stage=_STAGE, reason_code="empty_loss_mask")
        return loss[mask].mean()
    return loss.mean()


def consistency_loss(
    student: torch.Tensor, teacher: torch.Tensor, mask: torch.Tensor
) -> torch.Tensor:
    """Mean squared difference of probabilities over the masked rows (teacher is not trained)."""
    if not bool(mask.any()):
        raise PactError(
            "consistency_loss: empty mask.", stage=_STAGE, reason_code="empty_loss_mask"
        )
    diff = (student - teacher.detach()) ** 2
    return diff[mask].mean()


def attention_smoothness(att: torch.Tensor, adjacency: torch.Tensor) -> torch.Tensor:
    """`sum_ij A_ij (a_i - a_j)^2 / sum_ij A_ij`: neighbouring parcels get similar attention.

    `att [B,I]`, `adjacency [B,I,I]` non-negative (0 for padding). Returns 0 with no edges.
    """
    sq = (att.unsqueeze(-1) - att.unsqueeze(-2)) ** 2
    denom = adjacency.sum()
    if float(denom) == 0.0:
        return att.sum() * 0.0
    return (adjacency * sq).sum() / denom


def attention_entropy(att: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """Mean Shannon entropy (nats) of each bag's attention over its real instances."""
    ent = -(att * att.clamp_min(1e-12).log()) * mask
    return ent.sum(dim=-1).mean()


def total_loss(
    out: PACTOutput,
    batch: BagBatch,
    cfg: DictConfig,
    teacher: PACTOutput | None = None,
    epoch: int = 0,
    adjacency: torch.Tensor | None = None,
) -> tuple[torch.Tensor, dict[str, float]]:
    """Weighted sum of the fine-tuning terms, with a per-term breakdown for logging.

    Terms: CORN (or BCE for the binary head), instance focal (bag label broadcast to its
    instances), consistency to a `teacher` (weight ramped linearly over
    `consistency_ramp_epochs`), attention entropy, and smoothness when `adjacency` is given.
    Reconstruction and forecast have no term here (see T-083 in PROGRESS.md).

    Returns:
        `(loss, breakdown)`: for each active term `<name>` the entries `<name>` (raw) and
        `<name>_w` (weight x raw), plus `total`.
    """
    ft = cfg.finetune
    w = ft.loss_weights
    level = int(ft.moderate_level)
    labels = batch.label
    terms: dict[str, tuple[float, torch.Tensor]] = {}

    if out.bag_logits.shape[-1] == 1:  # binary head (ablation A4)
        positive = (labels >= level).to(out.bag_logits.dtype)
        terms["corn"] = (
            float(w.corn),
            F.binary_cross_entropy_with_logits(out.bag_logits[:, 0], positive),
        )
    else:
        terms["corn"] = (
            float(w.corn),
            corn_loss(out.bag_logits, labels, out.bag_logits.shape[-1] + 1),
        )

    if out.instance_logits is not None:
        pos_inst = (labels >= level).unsqueeze(1).expand_as(out.instance_logits)
        terms["instance_focal"] = (
            float(w.instance_focal),
            focal_loss(
                out.instance_logits, pos_inst, float(ft.focal_gamma), None, batch.instance_mask
            ),
        )

    if teacher is not None:
        ramp = min(1.0, epoch / max(1, int(ft.consistency_ramp_epochs)))
        terms["consistency"] = (
            float(w.consistency) * ramp,
            consistency_loss(
                torch.sigmoid(out.bag_logits),
                torch.sigmoid(teacher.bag_logits),
                torch.ones(out.bag_logits.shape[0], dtype=torch.bool, device=out.bag_logits.device),
            ),
        )

    terms["entropy"] = (
        float(w.entropy),
        attention_entropy(out.instance_attention, batch.instance_mask),
    )
    if adjacency is not None:
        terms["smoothness"] = (
            float(w.smoothness),
            attention_smoothness(out.instance_attention, adjacency),
        )

    total = torch.stack([wt * v for wt, v in terms.values()]).sum()
    breakdown: dict[str, float] = {}
    for name, (wt, v) in terms.items():
        breakdown[name] = float(v.detach())
        breakdown[f"{name}_w"] = wt * float(v.detach())
    breakdown["total"] = float(total.detach())
    return total, breakdown
