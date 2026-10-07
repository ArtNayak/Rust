"""Unit tests for `pact.models.pact.attention` — T-077 biases, T-078 multi-scale attention."""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
from omegaconf import OmegaConf

from pact.models.pact.attention import ContinuousTimeBias, ModalityPairBias

_CFG = OmegaConf.load(Path(__file__).resolve().parents[3] / "configs" / "model" / "pact.yaml")
H = int(_CFG.n_heads)


def _bias() -> ContinuousTimeBias:
    torch.manual_seed(0)
    return ContinuousTimeBias(
        H, int(_CFG.bias_hidden), float(_CFG.bias_tau_scale_gdd), float(_CFG.bias_max)
    )


# --- ContinuousTimeBias (T-077) ---------------------------------------------


def test_bias_bounded_over_the_full_range() -> None:
    b = _bias()
    with torch.no_grad():
        for p in b.parameters():  # adversarially large weights must still be bounded
            p.mul_(50.0)
        d = torch.cat([torch.linspace(-1e5, 1e5, 20001), torch.tensor([0.0, 1e9, -1e9])])
        out = b(d)
    assert out.shape == (d.numel(), H)
    assert out.abs().max() <= float(_CFG.bias_max) + 1e-5
    assert torch.isfinite(out).all()


def test_bias_is_smooth_no_jumps() -> None:
    b = _bias()
    d = torch.linspace(-3000.0, 3000.0, 6001)
    with torch.no_grad():
        out = b(d)
    step = (out[1:] - out[:-1]).abs().max()  # 1 GDD apart
    assert step < 0.05
    assert (b(torch.tensor([-1e-3])) - b(torch.tensor([1e-3]))).abs().max() < 1e-3  # across zero


def test_per_head_outputs_are_distinct() -> None:
    out = _bias()(torch.tensor([-400.0, 0.0, 120.0, 900.0]))
    for i in range(H):
        for j in range(i + 1, H):
            assert not torch.allclose(out[:, i], out[:, j], atol=1e-4)


def test_bias_depends_only_on_the_separation() -> None:
    b = _bias()
    ti, tj = torch.tensor([300.0, 900.0]), torch.tensor([100.0, 650.0])
    assert torch.equal(b(ti - tj), b((ti + 777.0) - (tj + 777.0)))


def test_bias_differentiable() -> None:
    b = _bias()
    d = torch.tensor([-250.0, 30.0, 800.0], requires_grad=True)
    b(d).pow(2).sum().backward()
    assert d.grad is not None and torch.isfinite(d.grad).all()
    assert all(p.grad is not None for p in b.parameters())


# --- ModalityPairBias (T-077) -----------------------------------------------


def test_pair_bias_starts_at_zero_and_selects_the_cell() -> None:
    pb = ModalityPairBias(H)
    mq = torch.tensor([[0, 1, 2, 1]])
    out = pb(mq, mq)
    assert out.shape == (1, H, 4, 4) and (out == 0).all()
    with torch.no_grad():
        pb.table[2, 0, 1] = 5.0  # head 2: SAR query -> optical key
    out = pb(mq, mq)
    assert out[0, 2, 0, 1] == 5.0 and out[0, 2, 0, 3] == 5.0  # keys 1 and 3 are optical
    assert out[0, 2, 1, 0] == 0.0  # the reverse pair is a different cell
    assert out[0, 1].abs().sum() == 0  # other heads untouched


def test_pair_bias_extra_leading_dims() -> None:
    pb = ModalityPairBias(H)
    m = torch.randint(0, 3, (5, 7))
    assert pb(m, m).shape == (5, H, 7, 7)


@pytest.mark.parametrize("n", [1, 3])
def test_bias_shapes_for_matrices(n: int) -> None:
    d = torch.randn(n, 6, 6) * 500
    assert _bias()(d).shape == (n, 6, 6, H)
