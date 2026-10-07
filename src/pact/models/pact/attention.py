"""PACT attention components — M13. T-077: attention biases (ADR-0008, lever L1).

`ContinuousTimeBias` adds `b(tau_i - tau_j)` to every attention logit, a
learned function of the *real* thermal-time separation of two observations
(ADR-0008 item 3). `ModalityPairBias` adds a learned per-head scalar for each
(query modality, key modality) pair (ADR-0016). T-078 adds `MultiScaleAttention`
to this file.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import torch
from torch import nn

from pact.core.exceptions import PactError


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


# --- T-078: multi-scale attention -------------------------------------------


def windows_from_groups(groups: Sequence[Mapping[str, Any]]) -> list[float | None]:
    """Expand scale groups `[{heads, window_gdd}, ...]` to one window per head (None = global)."""
    out: list[float | None] = []
    for g in groups:
        w = g["window_gdd"]
        out += [None if w is None else float(w)] * int(g["heads"])
    return out


class MultiScaleAttention(nn.Module):
    """Self-attention whose heads see different temporal scales, in thermal time (lever L2).

    Head h may attend from token i to token j only if j is a real token
    (`key_mask`) and `|tau_i - tau_j| <= windows_gdd[h]` GDD (`None` = global).
    Logits are `QK^T/sqrt(d_head) + ContinuousTimeBias(tau_i - tau_j)[h]`
    (+ `ModalityPairBias[h, m_i, m_j]` when `use_pair_bias`). Padding therefore
    receives exactly zero attention, and attention on a padded batch equals
    attention on the truncated input. Every token may attend to itself, so a
    row is never fully masked (padded query rows only see themselves and are
    ignored downstream).
    """

    def __init__(
        self,
        d_model: int,
        windows_gdd: Sequence[float | None],
        bias_hidden: int,
        bias_tau_scale_gdd: float,
        bias_max: float,
        use_pair_bias: bool,
        dropout: float,
    ) -> None:
        super().__init__()
        n_heads = len(windows_gdd)
        if d_model % n_heads:
            raise PactError(
                f"MultiScaleAttention: d_model={d_model} not divisible by {n_heads} heads.",
                stage="models",
                reason_code="bad_head_split",
            )
        self.n_heads, self.d_head = n_heads, d_model // n_heads
        self.window: torch.Tensor
        self.register_buffer(
            "window",
            torch.tensor(
                [float("inf") if w is None else w for w in windows_gdd], dtype=torch.float32
            ),
        )
        self.qkv = nn.Linear(d_model, 3 * d_model)
        self.out = nn.Linear(d_model, d_model)
        self.time_bias = ContinuousTimeBias(n_heads, bias_hidden, bias_tau_scale_gdd, bias_max)
        self.pair_bias = ModalityPairBias(n_heads) if use_pair_bias else None
        self.drop = nn.Dropout(dropout)

    def forward(
        self,
        x: torch.Tensor,
        tau: torch.Tensor,
        modality: torch.Tensor,
        key_mask: torch.Tensor,
        same_modality_only: bool = False,
        return_attn: bool = False,
    ) -> torch.Tensor | tuple[torch.Tensor, torch.Tensor]:
        """`x [N,L,d]`, `tau [N,L]` GDD, `modality [N,L]`, `key_mask [N,L]` bool -> `[N,L,d]`."""
        n, length, _ = x.shape
        q, k, v = self.qkv(x).view(n, length, 3, self.n_heads, self.d_head).unbind(dim=2)
        q, k, v = (t.transpose(1, 2) for t in (q, k, v))  # [N,H,L,dh]
        logits = q @ k.transpose(-1, -2) / math.sqrt(self.d_head)  # [N,H,L,L]
        dtau = tau.unsqueeze(-1) - tau.unsqueeze(-2)  # [N,L,L]  tau_i - tau_j
        logits = logits + self.time_bias(dtau).permute(0, 3, 1, 2)
        if self.pair_bias is not None:
            logits = logits + self.pair_bias(modality, modality)
        within = dtau.abs().unsqueeze(1) <= self.window.view(1, -1, 1, 1)  # [N,H,L,L]
        allowed = within & key_mask[:, None, None, :]
        if same_modality_only:
            allowed = allowed & (modality.unsqueeze(-1) == modality.unsqueeze(-2)).unsqueeze(1)
        allowed = allowed | torch.eye(length, dtype=torch.bool, device=x.device)
        attn = logits.masked_fill(~allowed, float("-inf")).softmax(dim=-1)
        out = (self.drop(attn) @ v).transpose(1, 2).reshape(n, length, -1)
        out = self.out(out)
        return (out, attn) if return_attn else out
