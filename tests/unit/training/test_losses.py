"""Unit tests for `pact.training.losses` — T-073 (M14, ADR-0017)."""

from __future__ import annotations

import math
from collections.abc import Callable

import pytest
import torch

from pact.core.exceptions import PactError
from pact.core.types import Modality
from pact.datasets.tokenize import TokenSequence
from pact.featurestore.schema import OPT_FEATURES, SAR_FEATURES
from pact.training.losses import (
    contrastive_loss,
    cross_modal_pairs,
    cross_modal_translation_loss,
    reconstruction_loss,
    target_cell_mask,
)

SAR, OPT = 0, 1
_MODS = {"sar": SAR, "opt": OPT, "met": 2}
_NDVI = OPT_FEATURES.index("ndvi")


def _seq(mods: list[str], taus: list[float], feats: torch.Tensor | None = None) -> TokenSequence:
    n = len(mods)
    return TokenSequence(
        features=torch.zeros(n, 28) if feats is None else feats,
        modality=torch.tensor([_MODS[m] for m in mods], dtype=torch.int64),
        tau=torch.tensor(taus, dtype=torch.float32),
        quality=torch.zeros(n, dtype=torch.int64),
        available=torch.ones(n, dtype=torch.bool),
        parcel_id="p",
    )


def _fit(
    params, loss_fn: Callable[[], torch.Tensor], steps: int = 200, lr: float = 0.05
) -> tuple[float, float]:
    opt = torch.optim.Adam(params, lr=lr)
    first = last = 0.0
    for i in range(steps):
        opt.zero_grad()
        loss = loss_fn()
        loss.backward()
        opt.step()
        first = loss.item() if i == 0 else first
        last = loss.item()
    return first, last


# --- scored columns --------------------------------------------------------


def test_target_cells_exclude_padding_codes_and_residuals() -> None:
    sar = target_cell_mask(torch.tensor([SAR]))[0]
    opt = target_cell_mask(torch.tensor([OPT]))[0]
    assert not sar[len(SAR_FEATURES) :].any()  # zero padding past the SAR features
    assert not sar[SAR_FEATURES.index("relative_orbit")]
    assert not sar[SAR_FEATURES.index("peer_resid_gamma0_vv_db")]
    assert sar[SAR_FEATURES.index("gamma0_vv_db")]
    assert not opt[OPT_FEATURES.index("peer_resid_ndvi")]
    assert not opt[OPT_FEATURES.index("valid_pixel_frac")]
    assert opt[_NDVI]


# --- reconstruction --------------------------------------------------------


def test_reconstruction_known_value() -> None:
    mod = torch.tensor([OPT, OPT])
    target, pred = torch.zeros(2, 28), torch.zeros(2, 28)
    mask = torch.zeros(2, 28, dtype=torch.bool)
    pred[0, 0], mask[0, 0] = 2.0, True  # squared error 4
    pred[1, 1], mask[1, 1] = 4.0, True  # squared error 16
    pred[1, 2] = 100.0  # unmasked: must not count
    assert reconstruction_loss(pred, target, mask, mod).item() == pytest.approx(10.0)


def test_reconstruction_ignores_unscorable_cells() -> None:
    mod = torch.tensor([SAR])
    target, pred = torch.zeros(1, 28), torch.zeros(1, 28)
    mask = torch.ones(1, 28, dtype=torch.bool)
    pred[0, 0] = 1.0  # gamma0_vv_db: scored
    base = reconstruction_loss(pred, target, mask, mod).item()
    pred[0, 20] = 99.0  # zero-padding column
    pred[0, SAR_FEATURES.index("relative_orbit")] = 99.0
    pred[0, SAR_FEATURES.index("peer_resid_gamma0_vv_db")] = 99.0
    assert reconstruction_loss(pred, target, mask, mod).item() == pytest.approx(base)


def test_empty_mask_raises_not_nan() -> None:
    z = torch.zeros(2, 28)
    with pytest.raises(PactError) as e:
        reconstruction_loss(z, z, torch.zeros(2, 28, dtype=torch.bool), torch.tensor([OPT, OPT]))
    assert e.value.reason_code == "empty_loss_mask"
    only_padding = torch.zeros(1, 28, dtype=torch.bool)
    only_padding[0, 27] = True  # hides a cell, but not a scorable one for SAR
    with pytest.raises(PactError):
        reconstruction_loss(z[:1], z[:1], only_padding, torch.tensor([SAR]))


def test_reconstruction_shape_mismatch_raises() -> None:
    with pytest.raises(PactError) as e:
        reconstruction_loss(
            torch.zeros(2, 28),
            torch.zeros(3, 28),
            torch.ones(2, 28, dtype=torch.bool),
            torch.tensor([OPT, OPT]),
        )
    assert e.value.reason_code == "loss_shape_mismatch"


def test_reconstruction_decreases_on_fixture() -> None:
    g = torch.Generator().manual_seed(0)
    base = torch.randn(64, 1, generator=g)
    x = base + 0.1 * torch.randn(64, 28, generator=g)  # correlated features
    mod = torch.full((64,), OPT)
    mask = torch.rand(64, 28, generator=g) < 0.5
    model = torch.nn.Linear(28, 28)
    first, last = _fit(
        model.parameters(), lambda: reconstruction_loss(model(x * ~mask), x, mask, mod)
    )
    assert last < 0.5 * first


# --- cross-modal pairs -----------------------------------------------------


def test_pairs_nearest_within_tolerance() -> None:
    seq = _seq(["sar", "sar", "opt", "opt", "opt"], [100.0, 200.0, 110.0, 190.0, 400.0])
    s, t = cross_modal_pairs(seq, Modality.SAR, Modality.OPT, tol_gdd=30.0)
    assert t.tolist() == [2, 3] and s.tolist() == [0, 1]  # opt@400 has no SAR within 30


def test_pairs_direction_and_empty() -> None:
    seq = _seq(["sar", "opt"], [100.0, 105.0])
    s, t = cross_modal_pairs(seq, Modality.OPT, Modality.SAR, 30.0)
    assert (s.tolist(), t.tolist()) == ([1], [0])
    s, t = cross_modal_pairs(_seq(["sar", "sar"], [1.0, 2.0]), Modality.SAR, Modality.OPT, 30.0)
    assert len(s) == 0 and len(t) == 0


# --- translation -----------------------------------------------------------


def _parcel(g: torch.Generator) -> tuple[torch.Tensor, torch.Tensor]:
    """SAR->optical pairs of one synthetic parcel; opt ndvi is a function of SAR VV/VH."""
    n = 6
    taus = torch.arange(n, dtype=torch.float32) * 100.0
    sar = torch.zeros(n, 28)
    sar[:, :2] = torch.randn(n, 2, generator=g)
    opt = torch.zeros(n, 28)
    opt[:, _NDVI] = 1.5 * sar[:, 0] - 0.8 * sar[:, 1] + 0.1 * torch.randn(n, generator=g)
    seq = _seq(
        ["sar"] * n + ["opt"] * n,
        [*taus.tolist(), *(taus + 5).tolist()],
        torch.cat([sar, opt]),
    )
    s, t = cross_modal_pairs(seq, Modality.SAR, Modality.OPT, 30.0)
    return seq.features[s], seq.features[t]


def _translate(shuffle: bool) -> tuple[float, float]:
    """Train SAR->opt on 50 parcels; on 10 held-out parcels return (Pearson r, MSE/variance)."""
    g = torch.Generator().manual_seed(0)
    parcels = [_parcel(g) for _ in range(60)]
    xtr = torch.cat([p[0] for p in parcels[:50]])
    ytr = torch.cat([p[1] for p in parcels[:50]])
    xte = torch.cat([p[0] for p in parcels[50:]])
    yte = torch.cat([p[1] for p in parcels[50:]])
    if shuffle:  # break the SAR<->optical correspondence in training only
        ytr = ytr[torch.randperm(len(ytr), generator=g)]
    model = torch.nn.Linear(28, 28)
    ones = torch.ones(len(xtr), dtype=torch.bool)
    first, last = _fit(
        model.parameters(),
        lambda: cross_modal_translation_loss(model(xtr), ytr, ones, Modality.OPT),
        steps=300,
    )
    if not shuffle:
        assert last < 0.5 * first  # DoD: the loss decreases
    with torch.no_grad():
        p, y = model(xte)[:, _NDVI], yte[:, _NDVI]
        r = torch.corrcoef(torch.stack([p, y]))[0, 1].item()
        return r, ((p - y) ** 2).mean().item() / y.var().item()


def test_translation_correlates_with_truth_on_heldout() -> None:
    r, rel_mse = _translate(shuffle=False)
    assert r > 0.8 and rel_mse < 0.3


def test_translation_shuffled_pairs_control_has_no_skill() -> None:
    # Only 2 active inputs, so a spurious |r| can be large by chance; skill (held-out
    # MSE vs. predicting the mean) is the honest measure.
    _, rel_mse = _translate(shuffle=True)
    assert rel_mse > 0.8


def test_translation_pair_mask_selects_pairs() -> None:
    pred, target = torch.zeros(2, 28), torch.zeros(2, 28)
    pred[0, _NDVI] = 3.0
    pred[1, _NDVI] = 9.0
    loss = cross_modal_translation_loss(pred, target, torch.tensor([True, False]), Modality.OPT)
    n_cells = int(target_cell_mask(torch.tensor([OPT]))[0].sum())
    assert loss.item() == pytest.approx(9.0 / n_cells)  # pair 1 unscored; mean over pair 0's cells


# --- contrastive -----------------------------------------------------------


def test_contrastive_constant_embeddings_is_log_b() -> None:
    z = torch.ones(8, 4)
    assert contrastive_loss(z, z, 0.1).item() == pytest.approx(math.log(8), rel=1e-4)


def test_contrastive_aligned_below_misaligned() -> None:
    z = torch.eye(6)
    aligned = contrastive_loss(z, z, 0.1).item()
    misaligned = contrastive_loss(z, z.roll(1, dims=0), 0.1).item()
    assert aligned < 0.01 < misaligned


def test_contrastive_batch_of_one_raises() -> None:
    with pytest.raises(PactError) as e:
        contrastive_loss(torch.ones(1, 4), torch.ones(1, 4), 0.1)
    assert e.value.reason_code == "contrastive_batch_too_small"


def test_contrastive_decreases_on_fixture() -> None:
    g = torch.Generator().manual_seed(0)
    latent = torch.randn(64, 8, generator=g)
    abs_view = latent @ torch.randn(8, 16, generator=g)
    res_view = latent @ torch.randn(8, 16, generator=g)
    f_abs, f_res = torch.nn.Linear(16, 8), torch.nn.Linear(16, 8)
    first, last = _fit(
        [*f_abs.parameters(), *f_res.parameters()],
        lambda: contrastive_loss(f_abs(abs_view), f_res(res_view), 0.1),
        lr=0.02,
    )
    assert last < 0.5 * first


# --- T-083: fine-tuning losses ------------------------------------------------------

from omegaconf import OmegaConf  # noqa: E402

from pact.datasets.collate import BagBatch  # noqa: E402
from pact.models.pact.model import PACTOutput  # noqa: E402
from pact.training.losses import (  # noqa: E402
    attention_entropy,
    attention_smoothness,
    consistency_loss,
    corn_loss,
    focal_loss,
    total_loss,
)

_FT = OmegaConf.load("configs/config.yaml")


def _corn_reference(logits: torch.Tensor, y: torch.Tensor, k_classes: int = 5) -> float:
    """Loop-written CORN for cross-checking the vectorised version."""
    num, den = 0.0, 0
    for k in range(k_classes - 1):
        for b in range(len(y)):
            if int(y[b]) >= k:
                t = 1.0 if int(y[b]) > k else 0.0
                p = torch.sigmoid(logits[b, k]).item()
                num += -(t * math.log(p) + (1 - t) * math.log(1 - p))
                den += 1
    return num / den


def test_corn_loss_is_minimised_at_the_correct_ordinal_target() -> None:
    big = 12.0
    for y_true in range(5):
        y = torch.tensor([y_true])
        losses = []
        for cand in range(5):  # logits that confidently encode class `cand`
            lg = torch.full((1, 4), -big)
            lg[0, :cand] = big  # P(y > k | y >= k) ~ 1 for k < cand, ~0 from cand on
            losses.append(corn_loss(lg, y).item())
        assert int(torch.tensor(losses).argmin()) == y_true, (y_true, losses)


def test_corn_loss_matches_a_loop_reference() -> None:
    g = torch.Generator().manual_seed(0)
    logits = torch.randn(40, 4, generator=g) * 2
    y = torch.randint(0, 5, (40,), generator=g)
    assert corn_loss(logits, y).item() == pytest.approx(_corn_reference(logits, y), rel=1e-5)


def test_corn_loss_all_lowest_class_uses_only_the_first_task() -> None:
    logits = torch.zeros(6, 4)
    assert corn_loss(logits, torch.zeros(6, dtype=torch.long)).item() == pytest.approx(math.log(2))


def test_corn_loss_gradient_pushes_toward_the_target() -> None:
    logits = torch.zeros(1, 4, requires_grad=True)
    corn_loss(logits, torch.tensor([3])).backward()
    g = logits.grad
    assert g is not None and (g[0, :3] < 0).all() and g[0, 3] > 0  # raise logits 0-2, lower logit 3


def test_focal_equals_bce_at_gamma_zero_and_downweights_easy_examples() -> None:
    logits = torch.tensor([3.0, -2.0, 0.5, -0.1])
    t = torch.tensor([1.0, 0.0, 1.0, 1.0])
    bce = torch.nn.functional.binary_cross_entropy_with_logits(logits, t)
    assert focal_loss(logits, t, gamma=0.0).item() == pytest.approx(bce.item(), rel=1e-6)
    assert focal_loss(logits, t, gamma=2.0).item() < bce.item()
    easy = focal_loss(
        torch.tensor([6.0]), torch.tensor([1.0]), 2.0
    ) / torch.nn.functional.binary_cross_entropy_with_logits(
        torch.tensor([6.0]), torch.tensor([1.0])
    )
    hard = focal_loss(
        torch.tensor([-1.0]), torch.tensor([1.0]), 2.0
    ) / torch.nn.functional.binary_cross_entropy_with_logits(
        torch.tensor([-1.0]), torch.tensor([1.0])
    )
    assert easy < hard  # the easy example is down-weighted far more


def test_focal_alpha_and_mask() -> None:
    logits = torch.tensor([0.0, 0.0])
    t = torch.tensor([1.0, 0.0])
    a = focal_loss(logits, t, gamma=0.0, alpha=0.75).item()
    assert a == pytest.approx((0.75 * math.log(2) + 0.25 * math.log(2)) / 2, rel=1e-6)
    only_first = focal_loss(torch.tensor([2.0, -9.0]), t, 0.0, None, torch.tensor([True, False]))
    assert only_first.item() == pytest.approx(math.log1p(math.exp(-2.0)), rel=1e-5)
    with pytest.raises(PactError):
        focal_loss(logits, t, mask=torch.tensor([False, False]))


def test_consistency_loss() -> None:
    p = torch.rand(5, 3)
    m = torch.ones(5, 3, dtype=torch.bool)
    assert consistency_loss(p, p.clone(), m).item() == 0.0
    q = p.clone()
    q[0] += 1.0
    only_rest = torch.ones(5, 3, dtype=torch.bool)
    only_rest[0] = False
    assert consistency_loss(p, q, only_rest).item() == 0.0  # the changed row is masked out
    assert consistency_loss(p, q, m).item() == pytest.approx(3.0 / 15.0)
    s = p.clone().requires_grad_(True)
    t = q.clone().requires_grad_(True)
    consistency_loss(s, t, m).backward()
    assert s.grad is not None and t.grad is None  # the teacher is detached


def test_attention_smoothness() -> None:
    a_uniform = torch.full((1, 4), 0.25)
    adj = torch.ones(1, 4, 4)
    assert attention_smoothness(a_uniform, adj).item() == 0.0
    a = torch.tensor([[0.7, 0.1, 0.1, 0.1]])
    assert attention_smoothness(a, adj).item() > 0
    only_23 = torch.zeros(1, 4, 4)
    only_23[0, 2, 3] = only_23[0, 3, 2] = 1.0  # edge between two equal-attention instances
    assert attention_smoothness(a, only_23).item() == pytest.approx(0.0, abs=1e-9)
    assert attention_smoothness(a, torch.zeros(1, 4, 4)).item() == 0.0


def test_attention_entropy() -> None:
    n = 5
    uniform = torch.full((1, n), 1.0 / n)
    assert attention_entropy(uniform, torch.ones(1, n, dtype=torch.bool)).item() == pytest.approx(
        math.log(n), rel=1e-5
    )
    onehot = torch.tensor([[1.0, 0.0, 0.0]])
    assert attention_entropy(onehot, torch.ones(1, 3, dtype=torch.bool)).item() == pytest.approx(
        0.0, abs=1e-6
    )
    padded = torch.tensor([[0.5, 0.5, 0.0, 0.0]])  # two real instances, two padded (weight 0)
    mask = torch.tensor([[True, True, False, False]])
    assert attention_entropy(padded, mask).item() == pytest.approx(math.log(2), rel=1e-5)


def test_attention_entropy_ignores_padded_slots_even_if_nonzero() -> None:
    att = torch.full((1, 4), 0.25)
    mask = torch.tensor([[True, True, False, False]])
    assert attention_entropy(att, mask).item() == pytest.approx(
        -2 * 0.25 * math.log(0.25), rel=1e-5
    )


def test_attention_smoothness_known_value() -> None:
    a = torch.tensor([[0.7, 0.1, 0.1, 0.1]])
    adj = torch.zeros(1, 4, 4)
    adj[0, 0, 1] = adj[0, 1, 0] = 1.0  # one undirected edge: (0.7 - 0.1)^2 = 0.36 each way
    assert attention_smoothness(a, adj).item() == pytest.approx(
        0.36, rel=1e-5
    )  # normalised by 2 edges


def _out(binary: bool = False, inst: bool = True) -> tuple[PACTOutput, BagBatch]:
    b, i = 3, 4
    mask = torch.tensor([[1, 1, 1, 0], [1, 1, 0, 0], [1, 1, 1, 1]]).bool()
    attn = (torch.rand(b, i) * mask).softmax(-1) * mask
    attn = attn / attn.sum(-1, keepdim=True)
    out = PACTOutput(
        bag_logits=torch.randn(b, 1 if binary else 4, requires_grad=True),
        instance_attention=attn,
        instance_logits=torch.randn(b, i, requires_grad=True) if inst else None,
        forecast_logits=None,
        embeddings={},
    )
    batch = BagBatch(
        features=torch.zeros(b, i, 1, 28),
        modality=torch.zeros(b, i, 1, dtype=torch.long),
        tau=torch.zeros(b, i, 1),
        quality=torch.zeros(b, i, 1, dtype=torch.long),
        token_mask=torch.ones(b, i, 1, dtype=torch.bool),
        instance_mask=mask,
        label=torch.tensor([0, 2, 4]),
        bag_id=["a", "b", "c"],
        parcel_ids=[[], [], []],
    )
    return out, batch


def test_total_loss_breakdown_sums_and_uses_configured_weights() -> None:
    out, batch = _out()
    total, bd = total_loss(out, batch, _FT)
    w = _FT.finetune.loss_weights
    assert bd["total"] == pytest.approx(float(total))
    assert sum(v for k, v in bd.items() if k.endswith("_w")) == pytest.approx(bd["total"], rel=1e-5)
    assert bd["corn_w"] == pytest.approx(float(w.corn) * bd["corn"])
    assert bd["instance_focal_w"] == pytest.approx(float(w.instance_focal) * bd["instance_focal"])
    assert bd["entropy_w"] == pytest.approx(float(w.entropy) * bd["entropy"])
    assert "consistency" not in bd and "smoothness" not in bd  # no teacher / adjacency given
    total.backward()
    assert out.bag_logits.grad is not None and out.instance_logits is not None
    assert out.instance_logits.grad is not None


def test_total_loss_binary_head_and_instance_head_off() -> None:
    out, batch = _out(binary=True, inst=False)
    _, bd = total_loss(out, batch, _FT)
    assert "instance_focal" not in bd and bd["corn"] > 0
    # binary target is 'moderate or above' (>= 3): labels [0,2,4] -> [0,0,1]
    expect = torch.nn.functional.binary_cross_entropy_with_logits(
        out.bag_logits[:, 0], torch.tensor([0.0, 0.0, 1.0])
    ).item()
    assert bd["corn"] == pytest.approx(expect, rel=1e-6)


def test_consistency_weight_ramps_over_twenty_epochs() -> None:
    out, batch = _out()
    teacher, _ = _out()
    ramps = {}
    for epoch in (0, 10, 20, 40):
        _, bd = total_loss(out, batch, _FT, teacher=teacher, epoch=epoch)
        ramps[epoch] = bd["consistency_w"] / bd["consistency"]
    full = float(_FT.finetune.loss_weights.consistency)
    assert (
        ramps[0] == 0.0
        and ramps[10] == pytest.approx(0.5 * full)
        and ramps[20] == pytest.approx(full)
    )
    assert ramps[40] == pytest.approx(full)  # capped, not growing past the full weight


def test_total_loss_smoothness_only_with_an_adjacency() -> None:
    out, batch = _out()
    adj = torch.ones(3, 4, 4)
    _, bd = total_loss(out, batch, _FT, adjacency=adj)
    assert "smoothness" in bd


def test_translation_valid_mask_excludes_missing_cells() -> None:
    pred, target = torch.zeros(1, 28), torch.zeros(1, 28)
    pred[0, _NDVI] = 3.0  # an error that must NOT count when the target cell was missing
    pred[0, _NDVI + 1] = 1.0
    valid = torch.ones(1, 28, dtype=torch.bool)
    valid[0, _NDVI] = False
    all_cells = cross_modal_translation_loss(pred, target, torch.tensor([True]), Modality.OPT)
    masked = cross_modal_translation_loss(
        pred, target, torch.tensor([True]), Modality.OPT, valid=valid
    )
    n = int(target_cell_mask(torch.tensor([OPT]))[0].sum())
    assert all_cells.item() == pytest.approx((9.0 + 1.0) / n)
    assert masked.item() == pytest.approx(1.0 / (n - 1))


def test_translation_loss_builds_its_codes_on_the_predictions_device(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression (real GPU pilot): the modality codes were created on the default device."""
    import pact.training.losses as lm

    seen: list[str] = []

    def spy(codes):  # noqa: ANN001, ANN202
        seen.append(codes.device.type)
        return torch.ones(len(codes), 28, dtype=torch.bool, device=codes.device)

    monkeypatch.setattr(lm, "target_cell_mask", spy)
    monkeypatch.setattr(lm, "_masked_mse", lambda p, t, cells: cells.float().sum())
    pred = torch.zeros(3, 28, device="meta")
    out = lm.cross_modal_translation_loss(
        pred,
        pred,
        torch.ones(3, dtype=torch.bool),
        Modality.OPT,
        valid=torch.ones(3, 28, dtype=torch.bool),
    )
    assert (
        seen == ["meta"] and out.device.type == "meta"
    )  # codes, mask and valid all followed `pred`
