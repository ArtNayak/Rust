"""Ragged-bag collation — M11, T-060.

`collate_bags` stacks a list of `BagSample`s (variable instance count,
variable token count per instance) into one `BagBatch` (contract C-10):
dense `[B, I, T, …]` tensors plus a `token_mask` and an `instance_mask`.

**Padding is zero, and every padded slot is masked `False`.** The C-10
invariant is that any reduction over the instance axis `I` or the token
axis `T` must be taken *through* the matching mask — a plain mean over the
padded tensor silently averages in zeros. The DoD test
(`test_masked_reductions`) checks exactly that: a masked reduction on the
batch equals the same reduction on the original unpadded sequences.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import torch

from pact.core.exceptions import PactError

if TYPE_CHECKING:
    from pact.datasets.bagset import BagSample

_STAGE = "datasets"


@dataclass
class BagBatch:
    """A collated batch of bags — contract C-10. Not persisted."""

    features: torch.Tensor  # [B, I, T, d]  float32
    modality: torch.Tensor  # [B, I, T]     int64
    tau: torch.Tensor  # [B, I, T]     float32
    quality: torch.Tensor  # [B, I, T]     int64
    token_mask: torch.Tensor  # [B, I, T]     bool — real tokens
    instance_mask: torch.Tensor  # [B, I]        bool — real instances
    label: torch.Tensor  # [B]           int64, 0–4
    bag_id: list[str]
    parcel_ids: list[list[str]]

    def __len__(self) -> int:
        return int(self.features.shape[0])


def collate_bags(samples: list[BagSample]) -> BagBatch:
    """Stack ragged `BagSample`s into a padded, masked `BagBatch` (C-10).

    Raises:
        PactError: `samples` is empty (`reason_code="empty_batch"`), or a
            sample has no instances (`reason_code="empty_bag"`).
    """
    if not samples:
        raise PactError("collate_bags: no samples.", stage=_STAGE, reason_code="empty_batch")
    empty = [s.bag_id for s in samples if not s.instances]
    if empty:
        raise PactError(
            f"collate_bags: {len(empty)} bag(s) with no instances (e.g. {empty[:3]}).",
            stage=_STAGE,
            reason_code="empty_bag",
        )

    b = len(samples)
    max_i = max(len(s.instances) for s in samples)
    max_t = max(len(seq) for s in samples for seq in s.instances)
    d = samples[0].instances[0].features.shape[1]

    features = torch.zeros((b, max_i, max_t, d), dtype=torch.float32)
    modality = torch.zeros((b, max_i, max_t), dtype=torch.int64)
    tau = torch.zeros((b, max_i, max_t), dtype=torch.float32)
    quality = torch.zeros((b, max_i, max_t), dtype=torch.int64)
    token_mask = torch.zeros((b, max_i, max_t), dtype=torch.bool)
    instance_mask = torch.zeros((b, max_i), dtype=torch.bool)

    for bi, sample in enumerate(samples):
        for ii, seq in enumerate(sample.instances):
            n = len(seq)
            features[bi, ii, :n] = seq.features
            modality[bi, ii, :n] = seq.modality
            tau[bi, ii, :n] = seq.tau
            quality[bi, ii, :n] = seq.quality
            token_mask[bi, ii, :n] = True
            instance_mask[bi, ii] = True

    return BagBatch(
        features=features,
        modality=modality,
        tau=tau,
        quality=quality,
        token_mask=token_mask,
        instance_mask=instance_mask,
        label=torch.tensor([s.label for s in samples], dtype=torch.int64),
        bag_id=[s.bag_id for s in samples],
        parcel_ids=[list(s.parcel_ids) for s in samples],
    )
