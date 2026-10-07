"""Unit tests for the assembled `PACT` model and auxiliary heads — T-082 (M13)."""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
from omegaconf import DictConfig, OmegaConf

from pact.datasets.bagset import BagSample
from pact.datasets.collate import BagBatch, collate_bags
from pact.datasets.tokenize import TokenSequence
from pact.models.benchmark_b6 import BenchmarkB6
from pact.models.pact.heads import ForecastHead, InstanceHead, ReconstructionHead
from pact.models.pact.model import PACT, PACTOutput, PretrainOutput

_CFG = OmegaConf.load(Path(__file__).resolve().parents[3] / "configs" / "model" / "pact.yaml")
_SAR, _OPT, _MET = 0, 1, 2
RESID_SAR, RESID_OPT = [12, 13], [25, 26, 27]


def _cfg(**over: object) -> DictConfig:
    base = OmegaConf.to_container(_CFG)
    assert isinstance(base, dict)
    base.update({"d_model": 48, "n_cross": 2, "n_intra": 1, "mil_attn_dim": 16, **over})
    return OmegaConf.create(base)


def _model(**over: object) -> PACT:
    torch.manual_seed(0)
    return PACT(_cfg(**over)).eval()


def _seq(n: int, seed: int, mods: list[int] | None = None) -> TokenSequence:
    g = torch.Generator().manual_seed(seed)
    m = torch.tensor(mods if mods else [i % 3 for i in range(n)], dtype=torch.int64)
    return TokenSequence(
        features=torch.randn(n, 28, generator=g),
        modality=m,
        tau=torch.sort(torch.rand(n, generator=g) * 500).values,
        quality=torch.randint(0, 3, (n,), generator=g),
        available=torch.ones(n, dtype=torch.bool),
        parcel_id=f"p{seed}",
    )


def _bag(sizes: list[int], seed: int = 0, label: int = 2) -> BagSample:
    insts = [_seq(n, seed * 100 + k) for k, n in enumerate(sizes)]
    return BagSample(insts, label, f"b{seed}", [f"p{k}" for k in range(len(sizes))], {})


def _batch() -> BagBatch:
    return collate_bags([_bag([9, 6, 4], 0, 1), _bag([7], 1, 4)])


# --- aux heads ----------------------------------------------------------------


def test_aux_head_shapes() -> None:
    assert InstanceHead(8)(torch.randn(2, 5, 8)).shape == (2, 5)
    assert ForecastHead(8)(torch.randn(2, 8)).shape == (2, 1)
    assert ReconstructionHead(8, 28)(torch.randn(2, 6, 8)).shape == (2, 6, 28)


# --- forward on ragged bags -----------------------------------------------------


def test_forward_shapes_and_attention_over_real_instances_only() -> None:
    m = _model()
    out = m(_batch())
    assert isinstance(out, PACTOutput)
    assert out.bag_logits.shape == (2, 4)  # CORN: K-1 logits
    assert out.instance_attention.shape == (2, 3) and out.instance_logits is not None
    assert out.instance_logits.shape == (2, 3) and out.forecast_logits is None  # off by default
    assert out.embeddings["bag"].shape == (2, 48) and out.embeddings["instance"].shape == (2, 3, 48)
    a = out.instance_attention
    assert torch.allclose(a.sum(-1), torch.ones(2), atol=1e-5)
    assert a[1, 1:].sum() == 0  # bag 1 has one real instance; the padded two get nothing


def test_padded_instances_and_tokens_change_nothing() -> None:
    m = _model()
    solo = collate_bags([_bag([9, 6], 0)])
    padded = collate_bags(
        [_bag([9, 6], 0), _bag([5, 5, 5, 5], 3)]
    )  # pads bag 0 to 4 instances, 9 tokens
    with torch.no_grad():
        a, b = m(solo), m(padded)
    assert torch.allclose(a.bag_logits[0], b.bag_logits[0], atol=1e-4)
    assert torch.allclose(a.instance_attention[0, :2], b.instance_attention[0, :2], atol=1e-5)


def test_binary_head_via_config() -> None:
    out = _model(head="binary")(_batch())
    assert out.bag_logits.shape == (2, 1)


@pytest.mark.parametrize(
    ("flag", "attr"),
    [("instance_head", "instance_head"), ("forecast_head", "forecast_head")],
)
def test_each_aux_head_is_independently_disableable(flag: str, attr: str) -> None:
    on = _model(**{flag: True})
    off = _model(**{flag: False})
    assert getattr(on, attr) is not None and getattr(off, attr) is None
    out_on, out_off = on(_batch()), off(_batch())
    key = "instance_logits" if flag == "instance_head" else "forecast_logits"
    assert getattr(out_on, key) is not None and getattr(out_off, key) is None
    assert sum(p.numel() for p in on.parameters()) > sum(p.numel() for p in off.parameters())


def test_recon_head_disable_blocks_pretraining() -> None:
    m = _model(recon_head=False)
    assert m.recon_head is None and m.translation_head is None
    with pytest.raises(RuntimeError):
        m.pretrain_forward(*_pretrain_inputs())


# --- pretraining contract ----------------------------------------------------------


def _pretrain_inputs(seed: int = 0):
    seqs = [_seq(10, seed + k) for k in range(3)]
    feats = torch.stack([s.features for s in seqs])
    mod = torch.stack([s.modality for s in seqs])
    tau = torch.stack([s.tau for s in seqs])
    qual = torch.stack([s.quality for s in seqs])
    mask = torch.ones(3, 10, dtype=torch.bool)
    hidden = torch.zeros(3, 10, 28, dtype=torch.bool)
    hidden[:, 2:4] = True
    return feats * ~hidden, mod, tau, qual, mask, hidden


def test_pretrain_forward_shapes() -> None:
    f, m, t, q, mask, hid = _pretrain_inputs()
    out = _model().pretrain_forward(f, m, t, q, mask, hid)
    assert isinstance(out, PretrainOutput)
    assert out.recon.shape == out.translation.shape == (3, 10, 28)
    assert out.z_abs.shape == out.z_res.shape == (3, 48)
    assert (out.translation[m == _MET] == 0).all()  # met tokens are never translated


def test_translation_never_sees_the_target_tokens_own_features() -> None:
    """Leakage test: a token's translation must not depend on that token's own features."""
    model = _model()
    f, m, t, q, mask, hid = _pretrain_inputs()
    hid = torch.zeros_like(hid)  # no structured mask: every cell is visible to the encoder
    with torch.no_grad():
        base = model.pretrain_forward(f, m, t, q, mask, hid).translation
        # perturb ONLY optical features: optical translations (predicted from SAR) must not move
        f2 = f.clone()
        f2[m == _OPT] += torch.randn_like(f2[m == _OPT]) * 5
        moved = model.pretrain_forward(f2, m, t, q, mask, hid).translation
        assert torch.allclose(base[m == _OPT], moved[m == _OPT], atol=1e-5)
        # ...while SAR tokens' translations (predicted from optical) DO move
        assert not torch.allclose(base[m == _SAR], moved[m == _SAR], atol=1e-3)
        # and perturbing SAR features moves the optical translations (source -> target path works)
        f3 = f.clone()
        f3[m == _SAR] += torch.randn_like(f3[m == _SAR]) * 5
        moved3 = model.pretrain_forward(f3, m, t, q, mask, hid).translation
        assert not torch.allclose(base[m == _OPT], moved3[m == _OPT], atol=1e-3)


def test_translation_context_is_only_the_source_modality() -> None:
    """Other modalities' tokens (here met) are never context for SAR<->optical translation."""
    model = _model()
    f, m, t, q, mask, hid = _pretrain_inputs()
    hid = torch.zeros_like(hid)
    with torch.no_grad():
        base = model.pretrain_forward(f, m, t, q, mask, hid).translation
        t2, q2 = t.clone(), q.clone()
        t2[m == _MET] += 40.0  # shift the met tokens in thermal time, still inside real windows
        q2[m == _MET] = (q2[m == _MET] + 1) % 3
        out = model.pretrain_forward(f, m, t2, q2, mask, hid).translation
    assert torch.allclose(base[m != _MET], out[m != _MET], atol=1e-5)


def test_hidden_flag_reaches_the_reconstruction_pass() -> None:
    model = _model()
    f, m, t, q, mask, hid = _pretrain_inputs()
    f = torch.zeros_like(f)  # identical (all-zero) inputs ...
    h0 = torch.zeros_like(hid)
    h1 = torch.zeros_like(hid)
    h1[:, 1:5] = True  # ... differing only in which cells are flagged hidden
    with torch.no_grad():
        a = model.pretrain_forward(f, m, t, q, mask, h0).recon
        b = model.pretrain_forward(f, m, t, q, mask, h1).recon
    assert not torch.allclose(a, b, atol=1e-4)


def test_hidden_cells_values_cannot_reach_reconstruction() -> None:
    model = _model()
    f, m, t, q, mask, hid = _pretrain_inputs()
    f2 = f.clone()
    f2[hid] = 123.0  # garbage written into the hidden cells
    with torch.no_grad():
        a = model.pretrain_forward(f, m, t, q, mask, hid)
        b = model.pretrain_forward(f2, m, t, q, mask, hid)
    assert torch.allclose(a.recon, b.recon, atol=1e-5)
    assert torch.allclose(a.translation, b.translation, atol=1e-5)


def test_views_are_absolute_only_and_residual_only() -> None:
    model = _model()
    f, m, t, q, mask, hid = _pretrain_inputs()
    hid = torch.zeros_like(hid)
    resid = torch.zeros_like(hid)
    for code, cols in ((_SAR, RESID_SAR), (_OPT, RESID_OPT)):
        sel = (m == code).unsqueeze(-1).expand(-1, -1, 28).clone()
        keep = torch.zeros(28, dtype=torch.bool)
        keep[cols] = True
        resid |= sel & keep
    with torch.no_grad():
        base = model.pretrain_forward(f, m, t, q, mask, hid)
        f_res_changed = torch.where(resid, f + 7.0, f)  # change residual columns only
        f_abs_changed = torch.where(~resid, f + 7.0, f)  # change every OTHER column
        a = model.pretrain_forward(f_res_changed, m, t, q, mask, hid)
        b = model.pretrain_forward(f_abs_changed, m, t, q, mask, hid)
    assert torch.allclose(base.z_abs, a.z_abs, atol=1e-5)  # z_abs ignores residual columns
    assert not torch.allclose(base.z_res, a.z_res, atol=1e-3)
    assert torch.allclose(base.z_res, b.z_res, atol=1e-5)  # z_res ignores everything else
    assert not torch.allclose(base.z_abs, b.z_abs, atol=1e-3)


# --- size / integration --------------------------------------------------------------


def test_full_model_params_within_15pct_of_b6() -> None:
    torch.manual_seed(0)
    n_pact = sum(
        p.numel() for p in PACT(OmegaConf.create(OmegaConf.to_container(_CFG))).parameters()
    )
    n_b6 = sum(p.numel() for p in BenchmarkB6().parameters())
    assert 0.85 * n_b6 <= n_pact <= 1.15 * n_b6, (n_pact, n_b6)


def test_fine_tuning_step_reduces_loss_on_a_fixture() -> None:
    torch.manual_seed(0)
    m = PACT(_cfg(dropout=0.0, drop_path=0.0, modality_dropout=0.0)).train()
    batch = _batch()
    y = torch.tensor([1.0, 0.0])
    opt = torch.optim.Adam(m.parameters(), lr=3e-3)
    losses = []
    for _ in range(25):
        opt.zero_grad()
        out = m(batch)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(out.bag_logits[:, 0], y)
        loss.backward()
        opt.step()
        losses.append(loss.item())
    assert losses[-1] < 0.5 * losses[0]
