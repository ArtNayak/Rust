"""Gated-attention multiple-instance pooling — M13, T-080, ADR-0009 (lever L3).

A bag is one survey unit x one reporting window and carries the label; an
instance is one parcel's sequence embedding (Ilse et al., 2018):

    a_p = softmax_p( w^T ( tanh(V z_p) * sigmoid(U z_p) ) ),    Z_bag = sum_p a_p z_p

The attention `a_p` over the real instances IS the risk map: a per-parcel
score from a bag-level label, without asserting a per-parcel label.
"""

from __future__ import annotations

import torch
from torch import nn

from pact.core.exceptions import PactError


class GatedAttentionMIL(nn.Module):
    """Gated attention pooling over the instances of each bag; padding gets zero weight."""

    def __init__(self, d_model: int, d_attn: int, dropout: float) -> None:
        super().__init__()
        self.v = nn.Linear(d_model, d_attn)
        self.u = nn.Linear(d_model, d_attn)
        self.w = nn.Linear(d_attn, 1)
        self.drop = nn.Dropout(dropout)

    def forward(
        self, z: torch.Tensor, instance_mask: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """`z [B,I,d]` instance embeddings, `instance_mask [B,I]` bool -> `(bag [B,d], attn [B,I])`.

        `attn` sums to 1 over each bag's real instances and is exactly 0 on padding.

        Raises:
            PactError: a bag has no real instance (`reason_code="empty_bag"`).
        """
        if not bool(instance_mask.any(dim=1).all()):
            raise PactError(
                "GatedAttentionMIL: a bag has no real instance.",
                stage="models",
                reason_code="empty_bag",
            )
        gate = torch.tanh(self.v(z)) * torch.sigmoid(self.u(z))
        score = self.w(self.drop(gate)).squeeze(-1)  # [B,I]
        attn = score.masked_fill(~instance_mask, float("-inf")).softmax(dim=-1)
        return (attn.unsqueeze(-1) * z).sum(dim=1), attn
