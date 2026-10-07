"""Unit tests for `pact.models.pact.mil` — T-080 (M13, ADR-0009)."""

from __future__ import annotations

import math

import pytest
import torch

from pact.core.exceptions import PactError
from pact.models.pact.mil import GatedAttentionMIL

D = 16


def _mil() -> GatedAttentionMIL:
    torch.manual_seed(0)
    return GatedAttentionMIL(D, 32, dropout=0.0).eval()


def test_attention_sums_to_one_over_real_and_zero_on_padding() -> None:
    mil = _mil()
    z = torch.randn(3, 6, D)
    mask = torch.tensor([[1, 1, 1, 1, 1, 1], [1, 1, 1, 0, 0, 0], [1, 0, 0, 0, 0, 0]]).bool()
    _, a = mil(z, mask)
    assert torch.allclose(a.sum(-1), torch.ones(3), atol=1e-6)
    assert (a[~mask] == 0).all() and (a[mask] > 0).all()


def test_bag_embedding_is_the_attention_weighted_sum() -> None:
    mil = _mil()
    z = torch.randn(2, 5, D)
    mask = torch.tensor([[1, 1, 1, 1, 0], [1, 1, 0, 0, 0]]).bool()
    bag, a = mil(z, mask)
    manual = torch.stack([(a[b].unsqueeze(-1) * z[b]).sum(0) for b in range(2)])
    assert torch.allclose(bag, manual, atol=1e-6)


def test_padded_bag_equals_truncated_bag_and_ignores_padding_junk() -> None:
    mil = _mil()
    z = torch.randn(1, 4, D)
    bag, a = mil(z, torch.ones(1, 4, dtype=torch.bool))
    zp = torch.cat([z, torch.randn(1, 3, D) * 1e3], dim=1)
    mask = torch.tensor([[True] * 4 + [False] * 3])
    bag_p, a_p = mil(zp, mask)
    assert torch.allclose(bag, bag_p, atol=1e-5) and torch.allclose(a, a_p[:, :4], atol=1e-6)


def test_empty_bag_raises() -> None:
    with pytest.raises(PactError) as e:
        _mil()(torch.randn(2, 3, D), torch.tensor([[1, 1, 0], [0, 0, 0]]).bool())
    assert e.value.reason_code == "empty_bag"


def test_gradients_reach_v_u_and_w() -> None:
    mil = GatedAttentionMIL(D, 32, dropout=0.0)
    bag, _ = mil(torch.randn(2, 4, D), torch.ones(2, 4, dtype=torch.bool))
    bag.pow(2).sum().backward()
    for p in (mil.v.weight, mil.u.weight, mil.w.weight):
        assert p.grad is not None and p.grad.abs().sum() > 0


def _key_bags(seed: int, n_bags: int = 4096, n_inst: int = 8):
    """Bag is positive iff it holds one 'key' instance (feature 0 raised by 6)."""
    g = torch.Generator().manual_seed(seed)
    z = torch.randn(n_bags, n_inst, D, generator=g)
    pos = torch.rand(n_bags, generator=g) < 0.5
    key = torch.randint(0, n_inst, (n_bags,), generator=g)
    z[pos, key[pos], 0] += 6.0
    return z, pos, key


def test_attention_is_non_uniform_on_a_discriminative_fixture() -> None:
    """Collapse to uniform is the named failure mode; evaluate on HELD-OUT bags.

    (A first version trained on 256 bags: the 1.1k-parameter model memorised noise, reaching
    97% train accuracy while attending AWAY from the key. 4096 bags and a held-out set
    measure what the model learned, not what it memorised.)
    """
    z, pos, _ = _key_bags(0)
    zt, post, keyt = _key_bags(1)
    mask = torch.ones(z.shape[:2], dtype=torch.bool)
    torch.manual_seed(0)
    mil, clf = GatedAttentionMIL(D, 32, dropout=0.0), torch.nn.Linear(D, 1)
    opt = torch.optim.Adam([*mil.parameters(), *clf.parameters()], lr=0.01)
    for _ in range(400):
        opt.zero_grad()
        bag, _ = mil(z, mask)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(
            clf(bag).squeeze(-1), pos.float()
        )
        loss.backward()
        opt.step()
    with torch.no_grad():
        bag, a = mil(zt, torch.ones(zt.shape[:2], dtype=torch.bool))
        acc = ((clf(bag).squeeze(-1) > 0) == post).float().mean().item()
    on_key = a[post].gather(1, keyt[post].unsqueeze(1)).mean().item()
    assert acc > 0.95, acc
    assert on_key > 0.5, on_key  # uniform would be 1/8 = 0.125
    entropy = -(a[post] * a[post].clamp_min(1e-9).log()).sum(-1).mean().item()
    assert entropy < 0.5 * math.log(zt.shape[1])
