"""Unit tests for `pact.models.pact.embedding` — T-076 (M13, ADR-0015 / ADR-0008)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
import torch
from omegaconf import OmegaConf

from pact.datasets.tokenize import _MOD_CODE
from pact.models.pact.embedding import (
    _CODES,
    _WIDTH,
    ModalityProjection,
    QualityEmbedding,
    ThermalTimeEncoding,
)

_CFG = OmegaConf.load(Path(__file__).resolve().parents[3] / "configs" / "model" / "pact.yaml")
D = int(_CFG.d_model)


def _tte() -> ThermalTimeEncoding:
    return ThermalTimeEncoding(
        D, int(_CFG.tau_n_freq), float(_CFG.tau_period_max_gdd), float(_CFG.tau_period_min_gdd)
    )


# --- ModalityProjection ----------------------------------------------------


def test_modality_code_order_matches_tokenizer() -> None:
    assert {m.value: i for i, m in enumerate(_CODES)} == _MOD_CODE


def test_projection_shapes_with_extra_leading_dims() -> None:
    p = ModalityProjection(D)
    for lead in ((4, 7), (2, 3, 7)):
        f = torch.randn(*lead, 28)
        m = torch.randint(0, 3, lead)
        assert p(f, m).shape == (*lead, D)


def test_each_modality_uses_only_its_own_weights() -> None:
    p = ModalityProjection(D)
    f = torch.randn(1, 3, 28)
    m = torch.tensor([[0, 1, 2]])
    before = p(f, m)
    with torch.no_grad():
        p.proj[0].weight.add_(1.0)  # perturb SAR only
    after = p(f, m)
    assert not torch.equal(before[0, 0], after[0, 0])
    assert torch.equal(before[0, 1:], after[0, 1:])


def test_padded_feature_slots_are_ignored() -> None:
    p = ModalityProjection(D)
    f = torch.randn(1, 3, 28)
    m = torch.tensor([[0, 1, 2]])
    out = p(f, m)
    junk = f.clone()
    junk[0, 0, _WIDTH[_CODES[0]] :] = 999.0  # SAR token: slots past its 14 features
    junk[0, 2, _WIDTH[_CODES[2]] :] = -999.0  # met token: slots past its 9
    assert torch.equal(p(junk, m), out)
    changed = f.clone()
    changed[0, 1, 5] += 1.0  # an optical token's own feature
    assert not torch.equal(p(changed, m)[0, 1], out[0, 1])


def test_projection_is_differentiable_and_matches_manual_linear() -> None:
    p = ModalityProjection(D)
    f = torch.randn(2, 4, 28, requires_grad=True)
    m = torch.tensor([[0, 0, 1, 2], [2, 1, 0, 1]])
    out = p(f, m)
    out.sum().backward()
    assert f.grad is not None and torch.isfinite(f.grad).all()
    expect = p.proj[1](f[0, 2, :28])
    assert torch.allclose(out[0, 2], expect, atol=1e-6)


# --- ThermalTimeEncoding ---------------------------------------------------


def test_fourier_matches_analytic_at_off_grid_tau() -> None:
    enc = _tte()
    tau = torch.tensor([123.457, 987.001, 1500.3333])
    feats = enc.fourier(tau)
    omega = enc.omega.double()
    ang = tau.double()[:, None] * omega
    assert feats.shape == (3, 2 * int(_CFG.tau_n_freq))
    assert torch.allclose(feats[:, : omega.numel()], ang.sin().float(), atol=2e-4)
    assert torch.allclose(feats[:, omega.numel() :], ang.cos().float(), atol=2e-4)


def test_encoding_is_continuous_not_a_lookup() -> None:
    enc = _tte()
    tau = torch.tensor([400.0, 400.01, 400.5, 401.0])
    out = enc(tau)
    d_small = (out[1] - out[0]).norm()
    assert d_small > 0  # a grid / integer lookup would give exactly 0 here
    assert d_small < (out[2] - out[0]).norm() < (out[3] - out[0]).norm()  # grows with the gap


def test_encoding_is_lipschitz_bounded() -> None:
    enc = _tte()
    g = torch.Generator().manual_seed(0)
    tau = torch.rand(256, generator=g) * 3000.0
    eps = 0.05
    gap = (enc.fourier(tau + eps) - enc.fourier(tau)).norm(dim=-1) / eps
    omega = enc.omega
    bound = float(torch.sqrt((omega**2).sum()))  # |d fourier / d tau| <= ||omega||
    # 2%: fp32 rounding of the ~1e3 rad angles, divided by eps=0.05 in the finite difference
    assert gap.max() <= bound * 1.02
    assert gap.max() > 0.9 * bound  # and it is not trivially flat


def test_encoding_differentiable_in_tau() -> None:
    enc = _tte()
    tau = torch.tensor([10.5, 700.25, 1900.75], requires_grad=True)
    enc(tau).pow(2).sum().backward()
    assert tau.grad is not None and torch.isfinite(tau.grad).all() and (tau.grad != 0).all()


def test_encoding_separates_times_across_a_season() -> None:
    enc = _tte()
    grid = torch.arange(0.0, 3000.0, 10.0)
    f = enc.fourier(grid)
    dist = torch.cdist(f, f)
    dist.fill_diagonal_(float("inf"))
    assert dist.min() > 0.05  # no two acquisitions 10 GDD apart collapse together


def test_encoding_same_tau_same_vector_any_position() -> None:
    enc = _tte()
    tau = torch.tensor([[250.5, 900.1], [900.1, 250.5]])
    out = enc(tau)
    assert torch.equal(out[0, 0], out[1, 1]) and torch.equal(out[0, 1], out[1, 0])
    assert out.shape == (2, 2, D)


def test_frequencies_are_geometric_and_span_the_configured_periods() -> None:
    enc = _tte()
    periods = 2 * math.pi / enc.omega
    assert periods[0] == pytest.approx(float(_CFG.tau_period_max_gdd), rel=1e-4)
    assert periods[-1] == pytest.approx(float(_CFG.tau_period_min_gdd), rel=1e-4)
    ratios = periods[1:] / periods[:-1]
    assert torch.allclose(ratios, ratios[0].expand_as(ratios), rtol=1e-4)


# --- QualityEmbedding ------------------------------------------------------


def test_quality_embedding_three_distinct_vectors() -> None:
    q = QualityEmbedding(D, int(_CFG.n_quality))
    out = q(torch.tensor([[0, 1, 2, 0]]))
    assert out.shape == (1, 4, D)
    assert torch.equal(out[0, 0], out[0, 3])
    assert not torch.equal(out[0, 0], out[0, 1]) and not torch.equal(out[0, 1], out[0, 2])
