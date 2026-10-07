"""Unit tests for `pact.models.pact.encoder` — T-079 (M13, ADR-0015 / ADR-0016)."""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
from omegaconf import OmegaConf

from pact.models.benchmark_b6 import BenchmarkB6
from pact.models.pact.attention import windows_from_groups
from pact.models.pact.encoder import CrossModalBlock, DropPath, IntraModalBlock, PACTEncoder

_CFG = OmegaConf.load(Path(__file__).resolve().parents[3] / "configs" / "model" / "pact.yaml")
_WINDOWS = windows_from_groups(OmegaConf.to_container(_CFG.attn_scale_groups))  # type: ignore[arg-type]


def _enc(d: int | None = None, **over: object) -> PACTEncoder:
    kw: dict[str, object] = {
        "d_model": int(_CFG.d_model) if d is None else d,
        "windows_gdd": _WINDOWS,
        "bias_hidden": int(_CFG.bias_hidden),
        "bias_tau_scale_gdd": float(_CFG.bias_tau_scale_gdd),
        "bias_max": float(_CFG.bias_max),
        "ffn_mult": int(_CFG.ffn_mult),
        "dropout": float(_CFG.dropout),
        "drop_path": float(_CFG.drop_path),
        "n_intra": int(_CFG.n_intra),
        "n_cross": int(_CFG.n_cross),
        "modality_dropout": float(_CFG.modality_dropout),
        "tau_n_freq": int(_CFG.tau_n_freq),
        "tau_period_max_gdd": float(_CFG.tau_period_max_gdd),
        "tau_period_min_gdd": float(_CFG.tau_period_min_gdd),
        "n_quality": int(_CFG.n_quality),
    }
    kw.update(over)
    torch.manual_seed(0)
    return PACTEncoder(**kw)  # type: ignore[arg-type]


def _batch(n: int = 3, t: int = 12, real: tuple[int, ...] = (12, 7, 3), seed: int = 0):
    g = torch.Generator().manual_seed(seed)
    feats = torch.randn(n, t, 28, generator=g)
    mod = torch.randint(0, 3, (n, t), generator=g)
    tau = torch.sort(torch.rand(n, t, generator=g) * 600, dim=1).values
    qual = torch.randint(0, 3, (n, t), generator=g)
    mask = torch.zeros(n, t, dtype=torch.bool)
    for i, r in enumerate(real):
        mask[i, :r] = True
    return feats, mod, tau, qual, mask


# --- forward / ragged ---------------------------------------------------------


def test_forward_shapes_finite_and_ragged() -> None:
    e = _enc(48).eval()
    h, mask = e(*_batch())
    assert h.shape == (3, 12, 48) and torch.isfinite(h).all() and torch.equal(mask, _batch()[4])


def test_padded_batch_equals_truncated_sequence_alone() -> None:
    e = _enc(48).eval()
    f, m, t, q, mask = _batch(real=(12, 7, 3))
    with torch.no_grad():
        h, _ = e(f, m, t, q, mask)
        for i, r in enumerate((12, 7, 3)):
            solo, _ = e(
                f[i : i + 1, :r],
                m[i : i + 1, :r],
                t[i : i + 1, :r],
                q[i : i + 1, :r],
                torch.ones(1, r, dtype=torch.bool),
            )
            assert torch.allclose(h[i, :r], solo[0], atol=1e-4), i


def test_padding_junk_never_changes_real_outputs() -> None:
    e = _enc(48).eval()
    f, m, t, q, mask = _batch()
    f2, m2, t2, q2 = f.clone(), m.clone(), t.clone(), q.clone()
    f2[~mask] = 1e3
    t2[~mask] = 5.0  # padding taus inside real windows
    m2[~mask] = (m2[~mask] + 1) % 3
    with torch.no_grad():
        a, _ = e(f, m, t, q, mask)
        b, _ = e(f2, m2, t2, q2, mask)
    assert torch.allclose(a[mask], b[mask], atol=1e-4)


def test_stage_a_isolates_modalities() -> None:
    e = _enc(48).eval()
    f, m, t, q, mask = _batch(n=1, t=10, real=(10,))
    m = torch.tensor([[0, 1, 0, 1, 2, 0, 1, 2, 0, 1]])
    with torch.no_grad():
        h0 = e.embed(f, m, t, q)
        a = e.stage_a(h0, t, m, mask)
        h1 = h0.clone()
        # random (not constant: LayerNorm would erase a constant shift) optical perturbation
        h1[0, m[0] == 1] += 5.0 * torch.randn_like(h1[0, m[0] == 1])
        b = e.stage_a(h1, t, m, mask)
    sar = m[0] == 0
    assert torch.allclose(a[0, sar], b[0, sar], atol=1e-5)  # SAR branch unaffected
    assert not torch.allclose(a[0, m[0] == 1], b[0, m[0] == 1], atol=1e-3)


def test_each_branch_updates_only_its_own_modality() -> None:
    e = _enc(48).eval()
    f, m, t, q, mask = _batch(n=1, t=10, real=(10,))
    m = torch.tensor([[0, 1, 0, 1, 2, 0, 1, 2, 0, 1]])
    with torch.no_grad():
        h0 = e.embed(f, m, t, q)
        a = e.stage_a(h0, t, m, mask)
        for p in e.branches[0].parameters():  # change the SAR branch's weights only
            p.add_(0.5)
        b = e.stage_a(h0, t, m, mask)
    assert torch.equal(a[0, m[0] != 0], b[0, m[0] != 0])  # optical / met tokens untouched
    assert not torch.allclose(a[0, m[0] == 0], b[0, m[0] == 0], atol=1e-4)


def test_cross_stage_mixes_modalities() -> None:
    e = _enc(48).eval()
    f, m, t, q, mask = _batch(n=1, t=10, real=(10,))
    m = torch.tensor([[0, 1, 0, 1, 2, 0, 1, 2, 0, 1]])
    f2 = f.clone()
    f2[0, m[0] == 1] += 3.0  # change optical tokens only
    with torch.no_grad():
        a, _ = e(f, m, t, q, mask)
        b, _ = e(f2, m, t, q, mask)
    assert not torch.allclose(a[0, m[0] == 0], b[0, m[0] == 0], atol=1e-3)  # SAR outputs changed


# --- modality dropout -----------------------------------------------------------


def test_modality_dropout_rate_and_invariants() -> None:
    e = _enc(48).train()
    n, t = 6000, 9
    m = torch.tensor([0, 1, 2] * 3).expand(n, t)
    mask = torch.ones(n, t, dtype=torch.bool)
    eff = e.apply_modality_dropout(m, mask)
    dropped = (~eff).any(dim=1)
    assert abs(dropped.float().mean().item() - 0.15) < 0.02
    n_mod_hidden = torch.stack([(~eff & (m == c)).any(1) for c in range(3)], 1).sum(1)
    assert (n_mod_hidden[dropped] == 1).all()  # exactly one modality per dropped sample
    for c in range(3):  # whole modality masked, not part of it
        hit = (~eff & (m == c)).any(1)
        assert ((~eff & (m == c)).sum(1)[hit] == 3).all()


def test_modality_dropout_never_drops_the_only_modality_and_off_in_eval() -> None:
    e = _enc(48).train()
    m = torch.zeros(500, 6, dtype=torch.long)
    mask = torch.ones(500, 6, dtype=torch.bool)
    assert torch.equal(e.apply_modality_dropout(m, mask), mask)
    two = torch.tensor([0, 0, 1, 1]).expand(500, 4)
    eff = e.apply_modality_dropout(two, torch.ones(500, 4, dtype=torch.bool))
    assert eff.any(dim=1).all()  # every sample keeps >= 1 token
    e.eval()
    assert torch.equal(
        e.apply_modality_dropout(two, torch.ones(500, 4, dtype=torch.bool)),
        torch.ones(500, 4, dtype=torch.bool),
    )


def test_forward_returns_the_post_dropout_mask() -> None:
    e = _enc(48, modality_dropout=1.0).train()
    f, m, t, q, mask = _batch(n=4, t=12, real=(12, 12, 12, 12))
    m = torch.tensor([0, 1, 2] * 4).expand(4, 12)
    _, eff = e(f, m, t, q, mask)
    assert not torch.equal(eff, mask) and (eff & ~mask).sum() == 0  # strictly fewer real tokens
    assert eff.any(dim=1).all()


# --- stochastic depth / pre-LN ----------------------------------------------------


def test_drop_path_train_vs_eval_and_linear_rates() -> None:
    e = _enc(48)
    rates = [b.path.p for b in e.branches[0]] + [b.path.p for b in e.cross]
    assert len(rates) == 8 and rates[0] == 0.0 and rates[-1] == pytest.approx(0.1)
    assert all(b > a for a, b in zip(rates, rates[1:], strict=False))
    f, m, t, q, mask = _batch()
    e.train()
    torch.manual_seed(1)
    x, _ = e(f, m, t, q, mask)
    torch.manual_seed(2)
    y, _ = e(f, m, t, q, mask)
    assert not torch.allclose(x, y)
    e.eval()
    assert torch.equal(e(f, m, t, q, mask)[0], e(f, m, t, q, mask)[0])


def test_drop_path_module() -> None:
    dp = DropPath(0.5).train()
    x = torch.ones(2000, 4)
    out = dp(x)
    kept = (out != 0).float().mean().item()
    assert abs(kept - 0.5) < 0.05 and out.max() == pytest.approx(2.0)
    assert torch.equal(DropPath(0.5).eval()(x), x)


@pytest.mark.parametrize("cls", [IntraModalBlock, CrossModalBlock])
def test_block_is_pre_ln_residual(cls: type) -> None:
    blk = cls(48, _WINDOWS, 32, 500.0, 4.0, 4, 0.0, drop_path=0.0).eval()
    for lin in (blk.attn.out, blk.ffn[3]):  # zero both residual branches' output layers
        torch.nn.init.zeros_(lin.weight)
        torch.nn.init.zeros_(lin.bias)
    x = torch.randn(2, 6, 48) * 7  # un-normalised input must pass through untouched
    tau = torch.arange(6.0).expand(2, 6)
    out = blk(x, tau, torch.zeros(2, 6, dtype=torch.long), torch.ones(2, 6, dtype=torch.bool))
    assert torch.equal(out, x)


# --- size -----------------------------------------------------------------------------


def test_encoder_params_within_15pct_of_b6() -> None:
    n_pact = sum(p.numel() for p in _enc().parameters())
    n_b6 = sum(p.numel() for p in BenchmarkB6().parameters())
    assert 0.85 * n_b6 <= n_pact <= 1.15 * n_b6, (n_pact, n_b6)
