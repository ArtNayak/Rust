"""PACT encoder — M13, T-079, ADR-0015 / ADR-0016 (levers L1, L2).

Two stages over one token sequence per parcel-season (padded `[N, T]`):

- **Stage A** — one branch per modality, `n_intra` pre-LN blocks each, whose
  attention is restricted to tokens of that modality (`IntraModalBlock`): every
  modality forms its own temporal representation first.
- **Stage B** — `n_cross` pre-LN blocks over the single joint sequence
  (`CrossModalBlock`), with the learned modality-pair bias, so a SAR token at
  one thermal time can inform an optical token at another (ADR-0016).

Token embedding = `ModalityProjection + ThermalTimeEncoding + QualityEmbedding`.
Modality dropout (training only): with probability `p` per sample, all tokens
of one modality are masked out, never the sample's only modality.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast

import torch
from torch import nn

from pact.core.types import Modality
from pact.models.pact.attention import MultiScaleAttention
from pact.models.pact.embedding import ModalityProjection, QualityEmbedding, ThermalTimeEncoding

_N_MOD = len(Modality)
_SAR, _OPT = 0, 1  # Modality codes (enum order)


class DropPath(nn.Module):
    """Stochastic depth: drop a whole residual branch per sample w.p. `p` (train only)."""

    def __init__(self, p: float) -> None:
        super().__init__()
        self.p = p

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if not self.training or self.p == 0.0:
            return x
        keep = (torch.rand(x.shape[0], *([1] * (x.ndim - 1)), device=x.device) >= self.p).to(
            x.dtype
        )
        return x * keep / (1.0 - self.p)


class _Block(nn.Module):
    """Pre-LN transformer block: `x + DP(attn(LN(x)))`, then `x + DP(ffn(LN(x)))`."""

    def __init__(
        self,
        d_model: int,
        windows_gdd: Sequence[float | None],
        bias_hidden: int,
        bias_tau_scale_gdd: float,
        bias_max: float,
        ffn_mult: int,
        dropout: float,
        drop_path: float,
        use_pair_bias: bool,
        same_modality_only: bool,
    ) -> None:
        super().__init__()
        self.same_modality_only = same_modality_only
        self.norm1 = nn.LayerNorm(d_model)
        self.attn = MultiScaleAttention(
            d_model, windows_gdd, bias_hidden, bias_tau_scale_gdd, bias_max, use_pair_bias, dropout
        )
        self.norm2 = nn.LayerNorm(d_model)
        self.ffn = nn.Sequential(
            nn.Linear(d_model, ffn_mult * d_model),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(ffn_mult * d_model, d_model),
        )
        self.drop = nn.Dropout(dropout)
        self.path = DropPath(drop_path)

    def forward(
        self, x: torch.Tensor, tau: torch.Tensor, modality: torch.Tensor, key_mask: torch.Tensor
    ) -> torch.Tensor:
        a = self.attn(self.norm1(x), tau, modality, key_mask, self.same_modality_only)
        assert isinstance(a, torch.Tensor)  # return_attn is False
        x = x + self.path(self.drop(a))
        return x + self.path(self.drop(self.ffn(self.norm2(x))))


class IntraModalBlock(_Block):
    """Stage A block: attention only among tokens of one modality, no modality-pair bias."""

    def __init__(
        self,
        d_model: int,
        windows_gdd: Sequence[float | None],
        bias_hidden: int,
        bias_tau_scale_gdd: float,
        bias_max: float,
        ffn_mult: int,
        dropout: float,
        drop_path: float,
    ) -> None:
        super().__init__(
            d_model,
            windows_gdd,
            bias_hidden,
            bias_tau_scale_gdd,
            bias_max,
            ffn_mult,
            dropout,
            drop_path,
            use_pair_bias=False,
            same_modality_only=True,
        )


class CrossModalBlock(_Block):
    """Stage B block: attention over the joint sequence, with the modality-pair bias."""

    def __init__(
        self,
        d_model: int,
        windows_gdd: Sequence[float | None],
        bias_hidden: int,
        bias_tau_scale_gdd: float,
        bias_max: float,
        ffn_mult: int,
        dropout: float,
        drop_path: float,
    ) -> None:
        super().__init__(
            d_model,
            windows_gdd,
            bias_hidden,
            bias_tau_scale_gdd,
            bias_max,
            ffn_mult,
            dropout,
            drop_path,
            use_pair_bias=True,
            same_modality_only=False,
        )


class PACTEncoder(nn.Module):
    """Token embeddings -> stage A (per-modality) -> stage B (cross-modal) -> final LayerNorm.

    Depth 8 = `n_intra` (per branch, in parallel across the 3 modalities) + `n_cross`;
    the stochastic-depth rate rises linearly 0 -> `drop_path` over those 8 levels.
    """

    def __init__(
        self,
        d_model: int,
        windows_gdd: Sequence[float | None],
        bias_hidden: int,
        bias_tau_scale_gdd: float,
        bias_max: float,
        ffn_mult: int,
        dropout: float,
        drop_path: float,
        n_intra: int,
        n_cross: int,
        modality_dropout: float,
        tau_n_freq: int,
        tau_period_max_gdd: float,
        tau_period_min_gdd: float,
        n_quality: int,
    ) -> None:
        super().__init__()
        self.modality_dropout = modality_dropout
        self.proj = ModalityProjection(d_model)
        self.tau_enc = ThermalTimeEncoding(
            d_model, tau_n_freq, tau_period_max_gdd, tau_period_min_gdd
        )
        self.quality = QualityEmbedding(d_model, n_quality)
        self.embed_drop = nn.Dropout(dropout)

        rates = torch.linspace(0.0, drop_path, n_intra + n_cross).tolist()
        common = (
            d_model,
            windows_gdd,
            bias_hidden,
            bias_tau_scale_gdd,
            bias_max,
            ffn_mult,
            dropout,
        )
        self.branches = nn.ModuleList(
            nn.ModuleList(IntraModalBlock(*common, drop_path=rates[i]) for i in range(n_intra))
            for _ in range(_N_MOD)
        )
        self.cross = nn.ModuleList(
            CrossModalBlock(*common, drop_path=rates[n_intra + j]) for j in range(n_cross)
        )
        self.norm = nn.LayerNorm(d_model)

    def apply_modality_dropout(
        self, modality: torch.Tensor, token_mask: torch.Tensor
    ) -> torch.Tensor:
        """Training-time: per sample, w.p. `p`, mask all tokens of one present modality.

        Never drops a sample's only modality (it needs >= 2 present). Returns the
        effective token mask; a no-op in eval mode.
        """
        if not self.training or self.modality_dropout == 0.0:
            return token_mask
        n = modality.shape[0]
        present = torch.stack(
            [((modality == m) & token_mask).any(dim=1) for m in range(_N_MOD)], dim=1
        )  # [N, 3]
        eligible = present.sum(dim=1) >= 2
        do_drop = (torch.rand(n, device=modality.device) < self.modality_dropout) & eligible
        # pick one present modality uniformly: argmax of random scores over present ones
        scores = torch.rand(n, _N_MOD, device=modality.device).masked_fill(~present, -1.0)
        victim = scores.argmax(dim=1)  # [N]
        drop = do_drop.unsqueeze(1) & (modality == victim.unsqueeze(1))
        return token_mask & ~drop

    def embed(
        self,
        features: torch.Tensor,
        modality: torch.Tensor,
        tau: torch.Tensor,
        quality: torch.Tensor,
    ) -> torch.Tensor:
        return self.embed_drop(
            self.proj(features, modality) + self.tau_enc(tau) + self.quality(quality)
        )

    def stage_a(
        self, h: torch.Tensor, tau: torch.Tensor, modality: torch.Tensor, mask: torch.Tensor
    ) -> torch.Tensor:
        """Each modality's branch updates only its own tokens."""
        for code, blocks in enumerate(self.branches):
            hb = h
            for blk in cast(nn.ModuleList, blocks):
                hb = blk(hb, tau, modality, mask)
            h = torch.where((modality == code).unsqueeze(-1), hb, h)
        return h

    def forward(
        self,
        features: torch.Tensor,
        modality: torch.Tensor,
        tau: torch.Tensor,
        quality: torch.Tensor,
        token_mask: torch.Tensor,
        extra: torch.Tensor | None = None,
        modality_dropout_on: bool = True,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """`features [N,T,28]`, `modality/tau/quality/token_mask [N,T]` -> `(h [N,T,d], mask)`.

        `mask` is the effective token mask after modality dropout; reductions over
        tokens (pooling, losses) must use it, not the input mask. `extra [N,T,d]` is an
        optional additive embedding (pretraining's hidden-cell embedding);
        `modality_dropout_on=False` skips modality dropout (pretraining's translation and
        residual-view passes, where the visible modalities are chosen explicitly).
        """
        mask = (
            self.apply_modality_dropout(modality, token_mask) if modality_dropout_on else token_mask
        )
        h = self.embed(features, modality, tau, quality)
        if extra is not None:
            h = h + extra
        h = self.stage_a(h, tau, modality, mask)
        for blk in self.cross:
            h = blk(h, tau, modality, mask)
        return self.norm(h), mask
