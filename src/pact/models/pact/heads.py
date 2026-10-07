"""PACT prediction heads — M13. T-081: the severity heads (ADR-0011, lever L4).

`CORNHead` is a rank-consistent ordinal head: `K-1` conditional logits with
`P(y > k | y > k-1) = sigmoid(f_k)`, so `P(y > k) = prod_{j<=k} sigmoid(f_j)` is
non-increasing in k by construction (no penalty needed). `BinaryHead` is the
ablation-A4 alternative with the same `prob_ge` interface. The CORN training
loss is `training.losses.corn_loss` (T-083).
"""

from __future__ import annotations

import torch
from torch import nn

from pact.core.exceptions import PactError


class CORNHead(nn.Module):
    """K-1 conditional logits over severity levels 0..K-1; monotone cumulative probabilities."""

    def __init__(self, d_in: int, n_classes: int = 5) -> None:
        super().__init__()
        self.n_classes = n_classes
        self.fc = nn.Linear(d_in, n_classes - 1)

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        """`z [B,d]` -> conditional logits `[B,K-1]`."""
        return self.fc(z)

    @staticmethod
    def cumulative_probs(logits: torch.Tensor) -> torch.Tensor:
        """`P(y > k)`, k = 0..K-2, `[B,K-1]`: a cumulative product of sigmoids (non-increasing)."""
        return torch.cumprod(torch.sigmoid(logits), dim=-1)

    def class_probs(self, logits: torch.Tensor) -> torch.Tensor:
        """`P(y = k)` for k = 0..K-1, `[B,K]`, non-negative and summing to 1."""
        cum = self.cumulative_probs(logits)
        ones = torch.ones_like(cum[:, :1])
        zeros = torch.zeros_like(cum[:, :1])
        upper = torch.cat([ones, cum], dim=-1)  # P(y > k-1), with P(y > -1) = 1
        lower = torch.cat([cum, zeros], dim=-1)  # P(y > k), with P(y > K-1) = 0
        return upper - lower

    def predict(self, logits: torch.Tensor) -> torch.Tensor:
        """Predicted severity `[B]` = number of cumulative probabilities above 0.5."""
        return (self.cumulative_probs(logits) > 0.5).sum(dim=-1)

    def prob_ge(self, logits: torch.Tensor, level: int) -> torch.Tensor:
        """`P(y >= level)` `[B]` (level in 1..K-1); level 3 is 'moderate or above'."""
        return self.cumulative_probs(logits)[:, level - 1]


class BinaryHead(nn.Module):
    """Single logit for 'moderate or above' (ablation A4); same `prob_ge` interface as CORN."""

    def __init__(self, d_in: int, n_classes: int = 5) -> None:
        super().__init__()
        self.n_classes = n_classes
        self.fc = nn.Linear(d_in, 1)

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        """`z [B,d]` -> logit `[B,1]`."""
        return self.fc(z)

    def prob_ge(self, logits: torch.Tensor, level: int) -> torch.Tensor:  # noqa: ARG002
        """`P(moderate or above)` `[B]`; `level` is ignored (a binary head has one threshold)."""
        return torch.sigmoid(logits[:, 0])


def build_head(kind: str, d_in: int, n_classes: int = 5) -> CORNHead | BinaryHead:
    """The severity head named by `cfg.model.pact.head` (`corn` or `binary`)."""
    if kind == "corn":
        return CORNHead(d_in, n_classes)
    if kind == "binary":
        return BinaryHead(d_in, n_classes)
    raise PactError(
        f"build_head: unknown head {kind!r} (expected 'corn' or 'binary').",
        stage="models",
        reason_code="unknown_head",
    )


# --- T-082: auxiliary heads ---------------------------------------------------


class InstanceHead(nn.Module):
    """One logit per instance from its embedding (weak auxiliary; see ADR-0009 caveat)."""

    def __init__(self, d_in: int) -> None:
        super().__init__()
        self.fc = nn.Linear(d_in, 1)

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        """`z [B,I,d]` -> `[B,I]`."""
        return self.fc(z).squeeze(-1)


class ForecastHead(nn.Module):
    """14-day-ahead auxiliary logit from the bag embedding (secondary comparability only)."""

    def __init__(self, d_in: int) -> None:
        super().__init__()
        self.fc = nn.Linear(d_in, 1)

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        """`z [B,d]` -> `[B,1]`."""
        return self.fc(z)


class ReconstructionHead(nn.Module):
    """Per-token decoder: token embedding -> `d_out` standardized feature values.

    Used twice by pretraining (reconstruction and cross-modal translation).
    """

    def __init__(self, d_in: int, d_out: int = 28) -> None:
        super().__init__()
        self.net = nn.Sequential(nn.Linear(d_in, d_in), nn.GELU(), nn.Linear(d_in, d_out))

    def forward(self, h: torch.Tensor) -> torch.Tensor:
        """`h [N,T,d]` -> `[N,T,d_out]`."""
        return self.net(h)
