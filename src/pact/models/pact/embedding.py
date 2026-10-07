"""PACT token embeddings — M13, T-076, ADR-0015 / ADR-0008 (lever L1).

A token is one real (modality, acquisition). Its embedding is the sum of
three parts, added by the encoder (T-079):

- `ModalityProjection` — the token's own feature slots through a per-modality
  linear map to `d_model`.
- `ThermalTimeEncoding` — a **continuous** Fourier function of thermal time τ
  (GDD since sowing), defined at any real τ; there is no grid and no lookup.
- `QualityEmbedding` — clean / partial / fallback-anchored.

All three accept arbitrary leading dims (`[B,T]`, `[B,I,T]`, ...).
"""

from __future__ import annotations

import math

import torch
from torch import nn

from pact.core.types import Modality
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES

_WIDTH: dict[Modality, int] = {
    Modality.SAR: len(SAR_FEATURES),
    Modality.OPT: len(OPT_FEATURES),
    Modality.MET: len(MET_FEATURES),
}
# Modality code = enum order (sar 0, opt 1, met 2), the same convention as datasets.tokenize.
_CODES: list[Modality] = list(Modality)


class ModalityProjection(nn.Module):
    """Per-modality linear projection of a token's features to `d_model`.

    Tokens are zero-padded to `d_max` across modalities (C-09); only the first
    `len(<modality>_FEATURES)` slots of a token are its own features, so only
    those are read. Padding tokens (any modality code) simply project their
    zeros; masking them out is the attention's job.
    """

    def __init__(self, d_model: int) -> None:
        super().__init__()
        self.proj = nn.ModuleList(nn.Linear(_WIDTH[m], d_model) for m in _CODES)
        self.d_model = d_model

    def forward(self, features: torch.Tensor, modality: torch.Tensor) -> torch.Tensor:
        """`features [..., d_max]`, `modality [...]` int codes -> `[..., d_model]`."""
        lead = modality.shape
        flat_f = features.reshape(-1, features.shape[-1])
        flat_m = modality.reshape(-1)
        out = flat_f.new_zeros(flat_f.shape[0], self.d_model)
        for code, mod in enumerate(_CODES):
            sel = flat_m == code
            if sel.any():
                out[sel] = self.proj[code](flat_f[sel][:, : _WIDTH[mod]])
        return out.reshape(*lead, -1)


class ThermalTimeEncoding(nn.Module):
    """Continuous Fourier encoding of thermal time τ (GDD), then a learned projection.

    `sin(w_k τ), cos(w_k τ)` for `n_freq` fixed frequencies with geometrically
    spaced periods in `[period_min_gdd, period_max_gdd]`, followed by
    `Linear(2*n_freq, d_model)`. A smooth function of real-valued τ: it is
    defined at arbitrary irregular acquisition times (ADR-0008).
    """

    def __init__(
        self, d_model: int, n_freq: int, period_max_gdd: float, period_min_gdd: float
    ) -> None:
        super().__init__()
        periods = torch.logspace(
            math.log10(period_max_gdd), math.log10(period_min_gdd), n_freq, dtype=torch.float64
        )
        self.omega: torch.Tensor
        self.register_buffer("omega", (2 * math.pi / periods).float())  # rad per GDD
        self.proj = nn.Linear(2 * n_freq, d_model)

    def fourier(self, tau: torch.Tensor) -> torch.Tensor:
        """`tau [...]` GDD -> `[..., 2*n_freq]` (sin block then cos block)."""
        ang = tau.unsqueeze(-1).float() * self.omega
        return torch.cat([ang.sin(), ang.cos()], dim=-1)

    def forward(self, tau: torch.Tensor) -> torch.Tensor:
        """`tau [...]` GDD -> `[..., d_model]`."""
        return self.proj(self.fourier(tau))


class QualityEmbedding(nn.Module):
    """Embedding of the C-05 `quality_flag` (0 clean, 1 partial, 2 fallback-anchored)."""

    def __init__(self, d_model: int, n_quality: int) -> None:
        super().__init__()
        self.emb = nn.Embedding(n_quality, d_model)

    def forward(self, quality: torch.Tensor) -> torch.Tensor:
        """`quality [...]` int codes -> `[..., d_model]`."""
        return self.emb(quality)
