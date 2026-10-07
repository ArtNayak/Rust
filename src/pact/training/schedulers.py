"""LR schedules — M14. `warmup_cosine` is the pretraining schedule (ADR-0017)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from torch.optim.lr_scheduler import LambdaLR

from pact.core.exceptions import PactError

if TYPE_CHECKING:
    from torch.optim import Optimizer


def warmup_cosine(optimizer: Optimizer, warmup_steps: int, total_steps: int) -> LambdaLR:
    """Linear warmup 0 -> base lr over `warmup_steps`, then cosine decay to 0 at `total_steps`.

    Step the returned scheduler once per optimizer step. After `total_steps`
    the multiplier stays at 0.
    """
    if not 0 <= warmup_steps < total_steps:
        raise PactError(
            f"warmup_cosine: need 0 <= warmup_steps < total_steps, got {warmup_steps}, "
            f"{total_steps}.",
            stage="training",
            reason_code="bad_schedule",
        )

    def factor(step: int) -> float:
        if step < warmup_steps:
            return (step + 1) / warmup_steps
        progress = min(1.0, (step - warmup_steps) / (total_steps - warmup_steps))
        return 0.5 * (1.0 + math.cos(math.pi * progress))

    return LambdaLR(optimizer, factor)
