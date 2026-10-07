"""PACT attention components — M13. T-077: attention biases (ADR-0008, lever L1).

`ContinuousTimeBias` adds `b(tau_i - tau_j)` to every attention logit, a
learned function of the *real* thermal-time separation of two observations
(ADR-0008 item 3). `ModalityPairBias` adds a learned per-head scalar for each
(query modality, key modality) pair (ADR-0016). T-078 adds `MultiScaleAttention`
to this file.
"""

from __future__ import annotations

import torch
from torch import nn


class ContinuousTimeBias(nn.Module):
    """2-layer MLP: delta-tau (GDD) -> one scalar bias per head, smooth and bounded.

    `delta_tau / tau_scale_gdd -> Linear -> tanh -> Linear -> max_bias * tanh(. / max_bias)`.
    Every piece is smooth, and the final squash bounds the bias to
    `[-max_bias, +max_bias]` for any delta-tau, so a large gap between
    acquisitions can never blow the attention logits up.
    """

    def __init__(self, n_heads: int, hidden: int, tau_scale_gdd: float, max_bias: float) -> None:
        super().__init__()
        self.tau_scale_gdd = tau_scale_gdd
        self.max_bias = max_bias
        self.net = nn.Sequential(nn.Linear(1, hidden), nn.Tanh(), nn.Linear(hidden, n_heads))

    def forward(self, delta_tau: torch.Tensor) -> torch.Tensor:
        """`delta_tau [...]` GDD (tau_i - tau_j, signed) -> `[..., n_heads]`."""
        raw = self.net(delta_tau.unsqueeze(-1).float() / self.tau_scale_gdd)
        return self.max_bias * torch.tanh(raw / self.max_bias)


class ModalityPairBias(nn.Module):
    """Learned per-head scalar bias for each (query modality, key modality) pair.

    Zero-initialised: training starts with no modality preference and learns,
    e.g., how strongly SAR tokens should attend to optical ones.
    """

    def __init__(self, n_heads: int, n_modalities: int = 3) -> None:
        super().__init__()
        self.table = nn.Parameter(torch.zeros(n_heads, n_modalities, n_modalities))

    def forward(self, mod_q: torch.Tensor, mod_k: torch.Tensor) -> torch.Tensor:
        """`mod_q [..., L]`, `mod_k [..., L]` int codes -> `[..., n_heads, L, L]`."""
        # table[:, q, k] for every (i, j): index with broadcast query/key codes.
        out = self.table[:, mod_q.unsqueeze(-1), mod_k.unsqueeze(-2)]  # [H, ..., L, L]
        return out.movedim(0, -3)
