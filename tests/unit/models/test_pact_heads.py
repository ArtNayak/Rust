"""Unit tests for `pact.models.pact.heads` — T-081 (M13, ADR-0011)."""

from __future__ import annotations

import pytest
import torch

from pact.core.exceptions import PactError
from pact.models.pact.heads import BinaryHead, CORNHead, build_head


def test_rank_monotonicity_by_construction_property() -> None:
    """P(y>k) is non-increasing in k for ANY logits, including adversarially large ones."""
    g = torch.Generator().manual_seed(0)
    for scale in (1.0, 10.0, 1000.0):
        logits = torch.randn(2000, 4, generator=g) * scale
        cum = CORNHead.cumulative_probs(logits)
        assert (cum[:, 1:] <= cum[:, :-1] + 1e-7).all()
        assert (cum >= 0).all() and (cum <= 1).all() and torch.isfinite(cum).all()


def test_class_probabilities_are_a_distribution() -> None:
    head = CORNHead(8)
    logits = torch.randn(500, 4) * 5
    p = head.class_probs(logits)
    assert p.shape == (500, 5) and (p >= -1e-7).all()
    assert torch.allclose(p.sum(-1), torch.ones(500), atol=1e-5)


def test_forward_shape_and_k_minus_one_logits() -> None:
    assert CORNHead(8, 5)(torch.randn(3, 8)).shape == (3, 4)
    assert CORNHead(8, 3)(torch.randn(3, 8)).shape == (3, 2)


def test_predict_is_monotone_in_the_logits() -> None:
    head = CORNHead(8)
    base = torch.randn(300, 4)
    lo = head.predict(base)
    hi = head.predict(base + 3.0)  # every conditional logit raised -> severity cannot fall
    assert (hi >= lo).all() and (hi > lo).any()
    assert head.predict(torch.full((1, 4), 20.0)).item() == 4
    assert head.predict(torch.full((1, 4), -20.0)).item() == 0


def test_predict_uses_the_half_threshold() -> None:
    head = CORNHead(8)
    logit = torch.logit(torch.tensor(0.8))  # cumulative probs 0.8, 0.64, 0.512, 0.4096
    pred = head.predict(logit.expand(1, 4))
    assert head.cumulative_probs(logit.expand(1, 4)).tolist()[0] == pytest.approx(
        [0.8, 0.64, 0.512, 0.4096], rel=1e-5
    )
    assert pred.item() == 3  # the 4th is below 0.5, so severity 3, not 4


def test_prob_ge_matches_cumulative_product() -> None:
    head = CORNHead(8)
    logits = torch.randn(10, 4)
    sig = torch.sigmoid(logits)
    assert torch.allclose(head.prob_ge(logits, 3), sig[:, 0] * sig[:, 1] * sig[:, 2])
    assert torch.allclose(head.prob_ge(logits, 1), sig[:, 0])
    # P(y>=3) from class probabilities agrees
    assert torch.allclose(
        head.prob_ge(logits, 3), head.class_probs(logits)[:, 3:].sum(-1), atol=1e-6
    )


def test_binary_head_is_interchangeable() -> None:
    z = torch.randn(6, 8)
    for kind in ("corn", "binary"):
        head = build_head(kind, 8)
        p = head.prob_ge(head(z), 3)
        assert p.shape == (6,) and ((p >= 0) & (p <= 1)).all()
    assert isinstance(build_head("binary", 8), BinaryHead)
    assert BinaryHead(8)(z).shape == (6, 1)


def test_unknown_head_raises() -> None:
    with pytest.raises(PactError) as e:
        build_head("softmax", 8)
    assert e.value.reason_code == "unknown_head"


def test_head_gradient_flows() -> None:
    head = CORNHead(8)
    head.prob_ge(head(torch.randn(4, 8)), 3).sum().backward()
    assert head.fc.weight.grad is not None and head.fc.weight.grad.abs().sum() > 0
