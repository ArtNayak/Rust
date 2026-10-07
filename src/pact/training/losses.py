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
    from pact.datasets.tokenize import TokenSequence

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
    pred: torch.Tensor, target: torch.Tensor, mask: torch.Tensor, target_modality: Modality
) -> torch.Tensor:
    """Translation loss — predict the other modality's features from one modality alone.

    Args:
        pred: `[P, d_max]` predicted target-modality features for P co-observed
            pairs (e.g. optical from SAR; see `cross_modal_pairs`).
        target: `[P, d_max]` true standardized features of the target tokens.
        mask: `[P]` bool — which pairs are scored (True = the target token was
            hidden from the model's input).
        target_modality: modality being predicted; selects the scored columns.
    """
    codes = torch.full((pred.shape[0],), _MOD_CODE[target_modality], dtype=torch.int64)
    cells = mask[:, None] & target_cell_mask(codes)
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
