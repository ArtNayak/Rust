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


# --- MultiScaleAttention (T-078) ----------------------------------------------

from pact.models.pact.attention import MultiScaleAttention, windows_from_groups  # noqa: E402

_WINDOWS = windows_from_groups(OmegaConf.to_container(_CFG.attn_scale_groups))  # type: ignore[arg-type]
D = 48  # small d_model for tests; the module only needs d_model % n_heads == 0


def _msa(use_pair_bias: bool = True) -> MultiScaleAttention:
    torch.manual_seed(0)
    m = MultiScaleAttention(
        D,
        _WINDOWS,
        int(_CFG.bias_hidden),
        float(_CFG.bias_tau_scale_gdd),
        float(_CFG.bias_max),
        use_pair_bias,
        dropout=0.0,
    )
    with torch.no_grad():
        m.pair_bias.table.normal_(0, 0.5) if m.pair_bias is not None else None
    return m.eval()


def test_scale_groups_layout_matches_config() -> None:
    assert _WINDOWS == [36.0, 36.0, 84.0, 84.0, 168.0, None]
    assert len(_WINDOWS) == H == 6
    assert len(_CFG.attn_scale_groups) == 4


def test_masked_attention_equals_attention_on_truncated_input() -> None:
    m = _msa()
    g = torch.Generator().manual_seed(1)
    real = 10
    x = torch.randn(2, real, D, generator=g)
    tau = torch.sort(torch.rand(2, real, generator=g) * 400, dim=1).values
    mod = torch.randint(0, 3, (2, real), generator=g)
    ref = m(x, tau, mod, torch.ones(2, real, dtype=torch.bool))

    pad = 6
    junk = lambda *s: torch.randn(*s, generator=g) * 100  # noqa: E731
    xp = torch.cat([x, junk(2, pad, D)], dim=1)
    taup = torch.cat([tau, junk(2, pad).abs()], dim=1)  # padding taus land inside real windows
    modp = torch.cat([mod, torch.randint(0, 3, (2, pad), generator=g)], dim=1)
    mask = torch.cat([torch.ones(2, real), torch.zeros(2, pad)], dim=1).bool()
    out = m(xp, taup, modp, mask)
    assert torch.allclose(out[:, :real], ref, atol=1e-5)
    # and independent of what the padding holds
    out2 = m(torch.cat([x, junk(2, pad, D)], 1), taup, modp, mask)
    assert torch.allclose(out2[:, :real], out[:, :real], atol=1e-6)


def test_padded_keys_get_zero_weight_and_real_rows_sum_to_one() -> None:
    m = _msa()
    x = torch.randn(1, 8, D)
    tau = torch.arange(8.0).unsqueeze(0) * 10
    mask = torch.tensor([[True] * 5 + [False] * 3])
    _, attn = m(x, tau, torch.zeros(1, 8, dtype=torch.long), mask, return_attn=True)
    assert (attn[:, :, :5, 5:] == 0).all()
    assert torch.allclose(attn[:, :, :5].sum(-1), torch.ones(1, H, 5), atol=1e-5)


def test_window_boundaries_are_in_gdd() -> None:
    m = _msa(use_pair_bias=False)
    # query at tau=0; keys at -1 GDD inside / +1 GDD outside each window, plus a far key
    keys = [35.0, 37.0, 83.0, 85.0, 167.0, 169.0, 5000.0]
    tau = torch.tensor([[0.0, *keys]])
    n = tau.shape[1]
    _, attn = m(
        torch.randn(1, n, D),
        tau,
        torch.zeros(1, n, dtype=torch.long),
        torch.ones(1, n, dtype=torch.bool),
        return_attn=True,
    )
    a = attn[0, :, 0, 1:]  # [H, keys]
    seen = a > 0
    expect = lambda w: torch.tensor([abs(k) <= w for k in keys])  # noqa: E731
    for h, w in enumerate(_WINDOWS):
        want = torch.ones(len(keys), dtype=torch.bool) if w is None else expect(w)
        assert torch.equal(seen[h], want), (h, w)


def test_same_modality_only_blocks_cross_modal_keys() -> None:
    m = _msa()
    mod = torch.tensor([[0, 1, 0, 1]])
    tau = torch.tensor([[0.0, 5.0, 10.0, 15.0]])
    _, attn = m(
        torch.randn(1, 4, D),
        tau,
        mod,
        torch.ones(1, 4, dtype=torch.bool),
        same_modality_only=True,
        return_attn=True,
    )
    assert (attn[0, :, 0, [1, 3]] == 0).all() and (attn[0, :, 0, [0, 2]] > 0).all()


def test_lone_real_token_is_finite_and_attention_is_differentiable() -> None:
    m = _msa()
    x = torch.randn(2, 5, D, requires_grad=True)
    tau = torch.tensor([[0.0, 10, 20, 30, 40]] * 2)
    mask = torch.tensor([[True, False, False, False, False], [True] * 5])
    out = m(x, tau, torch.zeros(2, 5, dtype=torch.long), mask)
    assert torch.isfinite(out).all()
    out.pow(2).sum().backward()
    assert x.grad is not None and torch.isfinite(x.grad).all()
    assert all(p.grad is not None for p in m.time_bias.parameters())
    assert m.pair_bias is not None and m.pair_bias.table.grad is not None


def test_head_split_must_divide() -> None:
    from pact.core.exceptions import PactError

    with pytest.raises(PactError):
        MultiScaleAttention(50, _WINDOWS, 8, 500.0, 4.0, False, 0.0)
