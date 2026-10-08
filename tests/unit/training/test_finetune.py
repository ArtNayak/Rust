"""Unit tests for `pact.training.finetune` — T-084 (M14, ADR-0011 / ADR-0019)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import torch
from omegaconf import DictConfig, OmegaConf

from pact.core.exceptions import PactError
from pact.datasets.bagset import BagSample
from pact.datasets.collate import collate_bags
from pact.datasets.tokenize import TokenSequence
from pact.models.pact.model import PACT
from pact.splits.regimes import Fold
from pact.training.finetune import (
    EMA,
    _augment_bag,
    _jitter,
    balanced_bag_order,
    finetune,
    layerwise_lr_groups,
    predict_bags,
)

_ROOT = Path(__file__).resolve().parents[3]
_MCFG = OmegaConf.load(_ROOT / "configs" / "model" / "pact.yaml")
_CFG0 = OmegaConf.load(_ROOT / "configs" / "config.yaml")


def _model_cfg(**over: object) -> DictConfig:
    base = OmegaConf.to_container(_MCFG)
    assert isinstance(base, dict)
    base.update({"d_model": 48, "n_cross": 2, "n_intra": 1, "mil_attn_dim": 16, **over})
    return OmegaConf.create(base)


def _cfg(**ft: object) -> DictConfig:
    c = OmegaConf.create(OmegaConf.to_container(_CFG0))
    assert isinstance(c, DictConfig)
    c.seed = 0
    for k, v in ft.items():
        c.finetune[k] = v
    return c


def _fold(real: bool = False) -> Fold:
    return Fold(
        regime="r2_spatial",
        fold_id=0,
        seed=0,
        train_bag_ids=[],
        val_bag_ids=[],
        test_bag_ids=[],
        train_districts=["A"],
        test_districts=["B"],
        train_seasons=[2021],
        test_seasons=[2022],
        train_parcel_ids=[],
        group_assignment={},
        created_at="2026-10-08",
        config_hash="c",
        data_hash="a1b2c3d4e5f6" if real else "synthetic:test",
    )


def _seq(seed: int, positive: bool, n: int = 6) -> TokenSequence:
    g = torch.Generator().manual_seed(seed)
    f = torch.randn(n, 28, generator=g) * 0.3
    mod = torch.tensor([i % 3 for i in range(n)])
    if positive:
        f[:, 0] += 2.5  # planted, class-linked signal visible in every modality's first slot
    return TokenSequence(
        f,
        mod,
        torch.sort(torch.rand(n, generator=g) * 400).values,
        torch.zeros(n, dtype=torch.int64),
        torch.ones(n, dtype=torch.bool),
        f"p{seed}",
    )


def _bags(n: int, seed0: int) -> list[BagSample]:
    out = []
    for i in range(n):
        pos = i % 2 == 0
        out.append(
            BagSample(
                [_seq(seed0 + 10 * i + k, pos) for k in range(5)],
                4 if pos else 0,
                f"b{seed0}_{i}",
                [f"p{k}" for k in range(5)],
                {},
            )
        )
    return out


def _small_model() -> PACT:
    torch.manual_seed(0)
    return PACT(_model_cfg(dropout=0.0, drop_path=0.0, modality_dropout=0.0))


# --- layer-wise learning rates ----------------------------------------------------


@pytest.mark.parametrize(
    "over", [{}, {"head": "binary", "instance_head": False, "recon_head": False}]
)
def test_lr_groups_cover_every_parameter_exactly_once(over: dict) -> None:
    model = PACT(_model_cfg(**over))
    groups = layerwise_lr_groups(model, 3e-4, 0.75, 0.01)
    ids = [id(p) for g in groups for p in g["params"]]  # type: ignore[union-attr]
    assert len(ids) == len(set(ids))  # no parameter twice
    assert set(ids) == {id(p) for p in model.parameters()}  # none missing


def test_lr_rises_towards_the_head_by_the_decay_factor() -> None:
    model = PACT(_model_cfg())
    groups = layerwise_lr_groups(model, 3e-4, 0.75, 0.01)
    by_level: dict[int, float] = {int(g["level"]): float(g["lr"]) for g in groups}  # type: ignore[call-overload]
    levels = sorted(by_level)
    assert by_level[levels[-1]] == pytest.approx(3e-4)  # head
    for lo, hi in zip(levels, levels[1:], strict=False):
        assert by_level[lo] == pytest.approx(by_level[hi] * 0.75)
    assert by_level[0] < by_level[levels[-1]]
    nodecay = [g for g in groups if g["weight_decay"] == 0.0]
    assert nodecay and all(p.ndim < 2 for g in nodecay for p in g["params"])  # type: ignore[union-attr]


# --- EMA / sampler ---------------------------------------------------------------------


def test_ema_warmup_moves_and_swap_restores() -> None:
    lin = torch.nn.Linear(3, 3)
    ema = EMA(lin, 0.999)
    start = lin.weight.detach().clone()
    for _ in range(50):
        with torch.no_grad():
            lin.weight.add_(0.1)
        ema.update(lin)
    # plain decay 0.999 would leave the shadow ~95% at `start`; warm-up lets it follow
    moved = (ema.shadow["weight"] - start).abs().mean().item()
    raw_moved = (lin.weight - start).abs().mean().item()
    assert moved > 0.4 * raw_moved
    raw = ema.swap_in(lin)
    assert torch.equal(lin.weight, ema.shadow["weight"])
    lin.load_state_dict(raw)
    assert (lin.weight - start).abs().mean().item() == pytest.approx(raw_moved)


def test_balanced_order_equalises_classes() -> None:
    labels = np.array([1] * 3 + [0] * 21)
    rng = np.random.default_rng(0)
    pos = np.mean([labels[balanced_bag_order(labels, rng)].mean() for _ in range(300)])
    assert 0.45 < pos < 0.55  # ~50/50 despite 12.5% positives
    single = balanced_bag_order(np.zeros(5, dtype=int), rng)
    assert sorted(single.tolist()) == [0, 1, 2, 3, 4]  # single class: a plain permutation


# --- augmentation ------------------------------------------------------------------------


def test_jitter_touches_only_radiometric_slots_of_sar_and_optical() -> None:
    seq = _seq(0, False, n=9)
    out = _jitter(seq, 0.5, 0.01, np.random.default_rng(0))
    changed = (out.features != seq.features).any(dim=0)
    from pact.featurestore.schema import OPT_FEATURES, SAR_FEATURES

    meta = {
        SAR_FEATURES.index(c)
        for c in (
            "local_incidence_angle_deg",
            "pass_direction_code",
            "relative_orbit",
            "layover_shadow_frac",
        )
    }
    met_rows = seq.modality == 2
    assert torch.equal(out.features[met_rows], seq.features[met_rows])  # met untouched
    sar_rows = seq.modality == 0
    for j in meta:
        assert torch.equal(
            out.features[sar_rows, j], seq.features[sar_rows, j]
        )  # metadata untouched
    assert changed.any()
    assert out.features.shape == seq.features.shape and len(OPT_FEATURES) == 28


def test_augment_bag_is_seed_reproducible_and_changes_the_bag() -> None:
    bag = _bags(1, 0)[0]
    a = _augment_bag(bag, _cfg(), np.random.default_rng(3))
    b = _augment_bag(bag, _cfg(), np.random.default_rng(3))
    assert all(
        torch.equal(x.features, y.features) for x, y in zip(a.instances, b.instances, strict=True)
    )
    assert any(
        x.features.shape != y.features.shape or not torch.equal(x.features, y.features)
        for x, y in zip(a.instances, bag.instances, strict=True)
    )  # augmentation changed the bag (tokens dropped and/or values jittered)


# --- the loop -------------------------------------------------------------------------------


def test_finetune_learns_a_planted_signal_and_evaluates_with_ema(tmp_path: Path) -> None:
    cfg = _cfg(augment=False, patience=40)
    model = _small_model()
    train, val, test = _bags(16, 0), _bags(4, 1000), _bags(8, 2000)
    res = finetune(cfg, _fold(), model, train, val, lr=3e-3, weight_decay=1e-4, epochs=40, seed=0)
    h = res.history
    assert h[-1]["corn"] < 0.6 * h[0]["corn"]  # DoD: training reduces the loss
    pred = predict_bags(model, test, 3)
    y = (pred["label"] >= 3).to_numpy()
    acc = ((pred["p_ge"] >= 0.5).to_numpy() == y).mean()
    assert acc >= 0.85  # separates held-out bags
    # the model left loaded IS the best-epoch EMA snapshot, not the raw last weights
    for k, v in model.state_dict().items():
        assert torch.equal(v.cpu(), res.state[k])
    assert res.best_val_f1 >= 0.75 and res.wall_clock_s > 0


def test_early_stopping_triggers_when_val_does_not_improve() -> None:
    cfg = _cfg(augment=False, patience=3)
    model = _small_model()
    train = _bags(8, 0)
    # val bags whose label is unlearnable noise: F1 cannot keep improving
    val = _bags(4, 500)
    for b in val:
        b.label = 4 - b.label  # flip: the planted signal now points the wrong way
    res = finetune(cfg, _fold(), model, train, val, lr=3e-3, weight_decay=0.0, epochs=40, seed=0)
    assert res.stopped_early and len(res.history) < 40


def test_prediction_is_deterministic_and_eval_mode() -> None:
    model = PACT(_model_cfg())  # dropout / modality dropout ON in the config
    bags = _bags(4, 0)
    a = predict_bags(model, bags, 3)
    b = predict_bags(model, bags, 3)
    assert a.equals(b)
    assert not model.training


def test_init_loads_pretrained_weights(tmp_path: Path) -> None:
    src = _small_model()
    torch.save({"model": src.state_dict()}, tmp_path / "last.pt")
    cfg = _cfg(augment=False)
    tgt = PACT(_model_cfg(dropout=0.0, drop_path=0.0, modality_dropout=0.0))
    for p in tgt.parameters():
        torch.nn.init.zeros_(p) if p.ndim == 1 else torch.nn.init.normal_(p, 0, 0.5)
    finetune(
        cfg,
        _fold(),
        tgt,
        _bags(4, 0),
        [],
        lr=1e-9,
        weight_decay=0.0,
        epochs=1,
        seed=0,
        init=tmp_path / "last.pt",
    )
    # lr ~ 0: weights stay (to EMA-averaging tolerance) at the loaded values, not the random ones
    diff = max(
        (a - b).abs().max().item() for a, b in zip(src.parameters(), tgt.parameters(), strict=True)
    )
    assert diff < 1e-3


def test_no_train_bags_raises_and_guard_fires_on_a_real_fold() -> None:
    cfg = _cfg()
    with pytest.raises(PactError) as e:
        finetune(cfg, _fold(), _small_model(), [], [], lr=1e-3, weight_decay=0.0, epochs=1, seed=0)
    assert e.value.reason_code == "no_train_bags"
    no_waiver = OmegaConf.create(OmegaConf.to_container(cfg))
    no_waiver.protocol.benchmark_lock_waiver = ""
    import pact.core.manifest as manifest

    orig = manifest._tag_exists
    manifest._tag_exists = lambda *a, **k: False  # type: ignore[assignment]
    try:
        with pytest.raises(PactError) as e2:
            finetune(
                no_waiver,
                _fold(real=True),
                _small_model(),
                _bags(2, 0),
                [],
                lr=1e-3,
                weight_decay=0.0,
                epochs=1,
                seed=0,
            )
    finally:
        manifest._tag_exists = orig  # type: ignore[assignment]
    assert e2.value.reason_code == "benchmark_not_locked"


def test_nan_features_give_finite_loss_and_the_flag_changes_the_output() -> None:
    model = _small_model().eval()
    bag = _bags(1, 0)[0]
    batch = collate_bags([bag])
    clean = model(batch).bag_logits
    nan_batch = collate_bags([bag])
    nan_batch.features = nan_batch.features.clone()
    nan_batch.features[:, :, :, 5] = float("nan")  # one column missing everywhere
    out = model(nan_batch).bag_logits
    zero_batch = collate_bags([bag])
    zero_batch.features = zero_batch.features.clone()
    zero_batch.features[:, :, :, 5] = 0.0
    zeroed = model(zero_batch).bag_logits
    assert torch.isfinite(out).all()
    assert not torch.allclose(out, zeroed, atol=1e-6)  # NaN is flagged, NOT silently equal to 0
    assert not torch.allclose(out, clean, atol=1e-6)


def test_validation_is_scored_with_ema_weights_and_best_epoch_is_restored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import pact.training.finetune as ft_mod

    emas: list[EMA] = []
    orig_init = EMA.__init__

    def stash(self, model, decay):  # noqa: ANN001
        orig_init(self, model, decay)
        emas.append(self)

    seen: list[bool] = []
    per_epoch: list[dict[str, torch.Tensor]] = []  # the EMA weights each validation pass scored
    orig_pred = ft_mod.predict_bags

    def spy(model, samples, level, device="cpu", batch_size=8):  # noqa: ANN001
        ema = emas[0]
        seen.append(all(torch.equal(v, ema.shadow[k]) for k, v in model.state_dict().items()))
        per_epoch.append({k: v.detach().cpu().clone() for k, v in model.state_dict().items()})
        return orig_pred(model, samples, level, device, batch_size)

    monkeypatch.setattr(EMA, "__init__", stash)
    monkeypatch.setattr(ft_mod, "predict_bags", spy)
    cfg = _cfg(augment=False, patience=3)
    model = _small_model()
    val = _bags(4, 500)
    for b in val:
        b.label = 4 - b.label  # unlearnable val: best epoch comes early, training runs on
    res = finetune(
        cfg, _fold(), model, _bags(8, 0), val, lr=3e-3, weight_decay=0.0, epochs=40, seed=0
    )
    assert seen and all(seen)  # every validation pass saw exactly the EMA weights
    assert res.best_epoch < len(res.history) - 1  # the best epoch is not the last one
    final_ema = emas[0].shadow
    assert any(not torch.equal(v, final_ema[k]) for k, v in model.state_dict().items())
    best = per_epoch[res.best_epoch]  # the EMA weights as scored at the best epoch
    for k, v in model.state_dict().items():  # the model left loaded IS that snapshot
        assert torch.equal(v.cpu(), best[k]) and torch.equal(res.state[k], best[k])


@pytest.mark.parametrize("switch", [True, False])
def test_augmentation_follows_the_config_switch(
    monkeypatch: pytest.MonkeyPatch, switch: bool
) -> None:
    import pact.training.finetune as ft_mod

    calls: list[int] = []
    orig = ft_mod._augment_bag

    def counting(sample, cfg, rng):  # noqa: ANN001
        calls.append(1)
        return orig(sample, cfg, rng)

    monkeypatch.setattr(ft_mod, "_augment_bag", counting)
    finetune(
        _cfg(augment=switch),
        _fold(),
        _small_model(),
        _bags(4, 0),
        [],
        lr=1e-3,
        weight_decay=0.0,
        epochs=2,
        seed=0,
    )
    assert bool(calls) is switch


def test_predict_bags_can_return_the_mil_attention_over_real_parcels() -> None:
    model = _small_model()
    bags = [
        BagSample(
            [_seq(i, i % 2 == 0) for i in range(n)], 4, f"b{n}", [f"p{n}_{i}" for i in range(n)], {}
        )
        for n in (2, 5, 3)
    ]
    plain = predict_bags(model, bags, 3)
    assert list(plain.columns) == ["bag_id", "label", "p_ge", "pred_severity"]
    full = predict_bags(
        model, bags, 3, with_attention=True, batch_size=3
    )  # padded batch: 3 vs 5 parcels
    for (_, r), n in zip(full.iterrows(), (2, 5, 3), strict=True):
        assert r["parcel_ids"] == [f"p{n}_{i}" for i in range(n)]
        assert len(r["attention"]) == n and sum(r["attention"]) == pytest.approx(1.0, abs=1e-5)
    assert full["p_ge"].tolist() == pytest.approx(plain["p_ge"].tolist(), abs=1e-5)
