"""Unit tests for `pact.datasets.collate` — T-060 (M11, contract C-10)."""

from __future__ import annotations

import pytest
import torch

from pact.datasets.bagset import BagSample
from pact.datasets.collate import collate_bags
from pact.datasets.tokenize import TokenSequence

_D = 28


def _seq(taus: list[float], fill: float) -> TokenSequence:
    n = len(taus)
    feats = torch.full((n, _D), fill, dtype=torch.float32)
    feats += torch.arange(n, dtype=torch.float32).unsqueeze(1)  # per-token ramp
    return TokenSequence(
        features=feats,
        modality=torch.zeros(n, dtype=torch.int64),
        tau=torch.tensor(taus, dtype=torch.float32),
        quality=torch.full((n,), 1, dtype=torch.int64),
        available=torch.ones(n, dtype=torch.bool),
        parcel_id="p",
    )


def _sample(bag_id: str, label: int, seqs: list[TokenSequence]) -> BagSample:
    return BagSample(
        instances=seqs,
        label=label,
        bag_id=bag_id,
        parcel_ids=[f"{bag_id}_p{k}" for k in range(len(seqs))],
        meta={},
    )


def _batch() -> list[BagSample]:
    return [
        _sample("b0", 0, [_seq([100.0, 200.0, 300.0], 1.0), _seq([150.0], 2.0)]),
        _sample("b1", 4, [_seq([120.0, 240.0], 3.0)]),
        _sample("b2", 2, [_seq([90.0], 4.0), _seq([80.0, 160.0], 5.0), _seq([70.0], 6.0)]),
    ]


def test_shapes_ragged() -> None:
    batch = collate_bags(_batch())
    assert batch.features.shape == (3, 3, 3, _D)  # B=3, max_I=3, max_T=3
    assert batch.instance_mask.sum(dim=1).tolist() == [2, 1, 3]
    assert batch.token_mask[0].sum(dim=1).tolist() == [3, 1, 0]  # bag 0: 3-tok, 1-tok, padded
    assert batch.label.tolist() == [0, 4, 2]


def test_masked_reductions_equal_unpadded() -> None:
    samples = _batch()
    batch = collate_bags(samples)

    # --- token axis: masked mean over T == mean of the real TokenSequence ---
    seq = samples[0].instances[0]  # 3 real tokens
    m = batch.token_mask[0, 0].unsqueeze(-1)
    masked_mean = (batch.features[0, 0] * m).sum(dim=0) / m.sum()
    assert torch.allclose(masked_mean, seq.features.mean(dim=0))

    # a naive mean over the padded token axis is wrong for a padded instance
    seq1 = samples[0].instances[1]  # 1 real token, 2 padded
    naive = batch.features[0, 1].mean(dim=0)
    m1 = batch.token_mask[0, 1].unsqueeze(-1)
    masked1 = (batch.features[0, 1] * m1).sum(dim=0) / m1.sum()
    assert torch.allclose(masked1, seq1.features.mean(dim=0))
    assert not torch.allclose(naive, masked1)  # padding corrupts the naive one

    # --- instance axis: masked mean over I == mean over real instances ---
    # per-instance token-sum as a stand-in for an instance embedding
    inst_repr = (batch.features * batch.token_mask.unsqueeze(-1)).sum(dim=2)  # [B, I, d]
    im = batch.instance_mask.unsqueeze(-1)
    masked_bag = (inst_repr * im).sum(dim=1) / im.sum(dim=1)
    for bi, s in enumerate(samples):
        want = torch.stack([seq.features.sum(dim=0) for seq in s.instances]).mean(dim=0)
        assert torch.allclose(masked_bag[bi], want)


def test_padding_is_zero_and_masked() -> None:
    batch = collate_bags(_batch())
    # bag 1 has 1 instance → rows 1,2 are padded
    assert not batch.instance_mask[1, 1:].any()
    assert not batch.token_mask[1, 1:].any()
    assert torch.equal(batch.features[1, 1:], torch.zeros_like(batch.features[1, 1:]))
    # bag 1 instance 0 has 2 tokens → token 2 padded
    assert batch.token_mask[1, 0].tolist() == [True, True, False]
    assert torch.equal(batch.features[1, 0, 2], torch.zeros(_D))


def test_modality_tau_quality_carried() -> None:
    samples = _batch()
    batch = collate_bags(samples)
    seq = samples[2].instances[1]  # 2 tokens
    assert torch.equal(batch.tau[2, 1, :2], seq.tau)
    assert torch.equal(batch.quality[2, 1, :2], seq.quality)
    assert batch.tau[2, 1, 2].item() == 0.0  # padded
    assert batch.quality[2, 1, 2].item() == 0


def test_ids_carried() -> None:
    batch = collate_bags(_batch())
    assert batch.bag_id == ["b0", "b1", "b2"]
    assert batch.parcel_ids[2] == ["b2_p0", "b2_p1", "b2_p2"]


def test_single_bag_single_instance() -> None:
    batch = collate_bags([_sample("solo", 3, [_seq([100.0, 200.0], 1.0)])])
    assert batch.features.shape == (1, 1, 2, _D)
    assert batch.instance_mask.tolist() == [[True]]
    assert batch.token_mask[0, 0].tolist() == [True, True]


def test_empty_batch_raises() -> None:
    with pytest.raises(Exception, match="no samples"):
        collate_bags([])


def test_empty_bag_raises() -> None:
    with pytest.raises(Exception, match="no instances"):
        collate_bags([_sample("b0", 0, [])])
