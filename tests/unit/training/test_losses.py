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
