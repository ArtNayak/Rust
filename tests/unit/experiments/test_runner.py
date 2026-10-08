"""Unit tests for the PACT search (T-086) and fold evaluation (T-087)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import torch
from omegaconf import DictConfig, OmegaConf

from pact.core.exceptions import PactError
from pact.core.paths import get_paths
from pact.datasets.bagset import BagSample
from pact.datasets.tokenize import TokenSequence
from pact.experiments.runner import (
    evaluate_pact_fold,
    select_threshold,
    subsample_train_bags,
)
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.models.pact.model import PACT
from pact.splits.build import write_fold_overlay
from pact.splits.normalize import NORMALIZED_FEATURES, Normalizer, write_normalizer
from pact.splits.regimes import Fold
from pact.training.finetune import search_pact

_ROOT = Path(__file__).resolve().parents[3]
_ALL = [*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES]
_COV = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})
_MODEL = OmegaConf.to_container(OmegaConf.load(_ROOT / "configs" / "model" / "pact.yaml"))
assert isinstance(_MODEL, dict)
_MODEL.update(
    {"d_model": 48, "n_cross": 2, "n_intra": 1, "mil_attn_dim": 16, "dropout": 0.0,
     "drop_path": 0.0, "modality_dropout": 0.0}
)  # fmt: skip


def _cfg(root: Path, n_trials: int = 3) -> DictConfig:
    c = OmegaConf.create(OmegaConf.to_container(OmegaConf.load(_ROOT / "configs" / "config.yaml")))
    assert isinstance(c, DictConfig)
    c.seed = 42
    c.paths = {"root": str(root)}
    c.model = _MODEL
    c.datasets.bag_window = "calendar"
    c.finetune.search.n_trials = n_trials
    c.finetune.search.epochs = [2, 4]
    c.finetune.augment = False
    return c


def _world(root: Path):
    """20 bags (10 positive) in 4 districts, 6 parcels each, an SAR signal in the positives."""
    rng = np.random.default_rng(0)
    bag_rows, obs_rows = [], []
    for i in range(20):
        pos = i % 2 == 0
        district = f"D{i % 4}"
        pids = [f"b{i}_p{k}" for k in range(6)]
        bag_rows.append(
            {
                "bag_id": f"b{i}", "state": "S", "district": district, "season": 2021,
                "parcel_ids": pids, "label_severity": 4 if pos else 0, "label_binary": pos,
                "tau_start": 0.0, "tau_end": 1.0,
                "date_start": pd.Timestamp("2021-01-02").date(),
                "date_end": pd.Timestamp("2021-01-08").date(),
            }
        )  # fmt: skip
        for pid in pids:
            for d in range(6):
                for mod, names in (("sar", SAR_FEATURES), ("opt", OPT_FEATURES)):
                    r: dict[str, object] = {c: 0.0 for c in _ALL}
                    r.update({c: 0.3 * rng.normal() for c in names})
                    if pos and mod == "sar":
                        r[SAR_FEATURES[0]] = 2.5 + 0.3 * rng.normal()
                    r.update(
                        obs_id=f"{pid}_{mod}_{d}", parcel_id=pid, modality=mod,
                        tau_gdd=100.0 + 50 * d,
                        acquisition_time=pd.Timestamp("2021-01-02") + pd.Timedelta(days=d),
                        quality_flag=0, district=district, season=2021,
                    )  # fmt: skip
                    obs_rows.append(r)
    return pd.DataFrame(bag_rows).set_index("bag_id"), pd.DataFrame(obs_rows)


def _fold(bags: pd.DataFrame) -> Fold:
    ids = list(bags.index)
    return Fold(
        regime="r2_spatial", fold_id=0, seed=42, train_bag_ids=ids[:12], val_bag_ids=ids[12:16],
        test_bag_ids=ids[16:], train_districts=["D0"], test_districts=["D1"], train_seasons=[2021],
        test_seasons=[2022], train_parcel_ids=[], group_assignment={}, created_at="2026-10-08",
        config_hash="c", data_hash="synthetic:runner",
    )  # fmt: skip


@pytest.fixture
def world(tmp_path: Path):
    cfg = _cfg(tmp_path)
    paths = get_paths(cfg)
    bags, obs = _world(tmp_path)
    fold = _fold(bags)
    write_normalizer(
        Normalizer(
            regime=fold.regime, fold_id=0, method="robust", center={c: 0.0 for c in _COV},
            scale={c: 1.0 for c in _COV}, n_train_rows=1, data_hash="x",
        ),
        paths,
    )  # fmt: skip
    ov = obs[["obs_id"]].copy()
    for c in (
        "peer_resid_ndvi",
        "peer_resid_ndre",
        "peer_resid_gamma0_vv_db",
        "peer_resid_gamma0_vh_db",
    ):
        ov[c] = np.nan
    write_fold_overlay(ov, fold.regime, 0, paths)
    return cfg, paths, bags, obs, fold


# --- B6-parity of the budget (T-086 DoD) ---------------------------------------------


def test_search_budget_equals_b6s() -> None:
    pact = OmegaConf.load(_ROOT / "configs" / "config.yaml").finetune.search
    b6 = OmegaConf.load(_ROOT / "configs" / "model" / "b6_benchmark.yaml")
    assert int(pact.n_trials) == int(b6.n_trials) == 30
    assert list(pact.lr) == list(b6.search_space.lr)
    assert list(pact.weight_decay) == list(b6.search_space.weight_decay)
    assert list(pact.epochs) == list(b6.search_space.epochs)


def test_search_uses_a_seeded_tpe_sampler(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import optuna

    seen: dict[str, object] = {}
    orig = optuna.samplers.TPESampler

    class Spy(orig):  # type: ignore[valid-type, misc]
        def __init__(self, *a: object, **k: object) -> None:
            seen.update(k)
            super().__init__(*a, **k)

    monkeypatch.setattr(optuna.samplers, "TPESampler", Spy)
    cfg = _cfg(tmp_path, n_trials=1)
    bags, obs = _world(tmp_path)  # noqa: F841
    train, val = _bag_samples(8, 0), _bag_samples(4, 100)
    search_pact(cfg, _fold(bags), lambda: PACT(cfg.model), train, val)
    assert seen == {"seed": 42}


# --- search --------------------------------------------------------------------------


def _bag_samples(n: int, seed0: int) -> list[BagSample]:
    out = []
    for i in range(n):
        pos = i % 2 == 0
        insts = []
        for k in range(3):
            g = torch.Generator().manual_seed(seed0 + 10 * i + k)
            f = torch.randn(6, 28, generator=g) * 0.3
            if pos:
                f[:, 0] += 2.5
            insts.append(
                TokenSequence(
                    f, torch.tensor([j % 3 for j in range(6)]),
                    torch.sort(torch.rand(6, generator=g) * 300).values,
                    torch.zeros(6, dtype=torch.int64), torch.ones(6, dtype=torch.bool), f"p{i}{k}",
                )
            )  # fmt: skip
        out.append(
            BagSample(insts, 4 if pos else 0, f"b{seed0}_{i}", [f"p{k}" for k in range(3)], {})
        )
    return out


def test_search_is_deterministic_and_scores_only_validation_bags(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import pact.training.finetune as ft

    cfg = _cfg(tmp_path, n_trials=2)
    bags, _ = _world(tmp_path)
    train, val = _bag_samples(8, 0), _bag_samples(4, 100)
    scored: list[set[str]] = []
    orig = ft.predict_bags

    def spy(model, samples, level, device="cpu", batch_size=8):  # noqa: ANN001
        scored.append({s.bag_id for s in samples})
        return orig(model, samples, level, device, batch_size)

    monkeypatch.setattr(ft, "predict_bags", spy)
    a = search_pact(cfg, _fold(bags), lambda: PACT(cfg.model), train, val)
    b = search_pact(cfg, _fold(bags), lambda: PACT(cfg.model), train, val)
    assert {k: a[k] for k in ("lr", "weight_decay", "epochs")} == {
        k: b[k] for k in ("lr", "weight_decay", "epochs")
    }
    assert a["n_trials"] == 2
    assert all(ids <= {s.bag_id for s in val} for ids in scored)  # only validation bags


def test_search_refuses_empty_val_and_single_class_train(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, n_trials=1)
    bags, _ = _world(tmp_path)
    train = _bag_samples(6, 0)
    with pytest.raises(PactError) as e:
        search_pact(cfg, _fold(bags), lambda: PACT(cfg.model), train, [])
    assert e.value.reason_code == "empty_val_split"
    one_class = [s for s in train if s.label == 0]
    with pytest.raises(PactError) as e2:
        search_pact(cfg, _fold(bags), lambda: PACT(cfg.model), one_class, _bag_samples(2, 50))
    assert e2.value.reason_code == "degenerate_train_labels"


# --- label fractions / threshold --------------------------------------------------------


def test_subsample_train_bags(tmp_path: Path) -> None:
    bags, _ = _world(tmp_path)
    ids = list(bags.index)
    assert subsample_train_bags(ids, bags, 1.0, 42) == ids
    half = subsample_train_bags(ids, bags, 0.5, 42)
    assert half == subsample_train_bags(ids, bags, 0.5, 42)  # deterministic
    assert half != subsample_train_bags(ids, bags, 0.5, 7)  # seed-dependent
    assert len(half) < len(ids) and set(half) <= set(ids)
    sub = bags.loc[half]
    assert set(sub["label_binary"]) == {True, False}  # both classes survive
    assert set(sub["district"]) == set(bags["district"])  # every district survives
    tiny = subsample_train_bags(ids, bags, 0.01, 42)
    assert set(bags.loc[tiny, "label_binary"]) == {True, False}
    # one bag per (label, district) stratum survives even at a tiny fraction: here 4 strata
    assert len(tiny) == 4 and set(bags.loc[tiny, "district"]) == set(bags["district"])


def test_select_threshold() -> None:
    p = np.array([0.1, 0.2, 0.8, 0.9])
    assert select_threshold(p, np.array([0, 0, 1, 1])) == 0.5  # ties go to the point nearest 0.5
    off = select_threshold(np.array([0.1, 0.3, 0.35, 0.9]), np.array([0, 0, 1, 1]))
    assert off == pytest.approx(0.325)  # 0.5 would miss the 0.35 positive
    assert (
        select_threshold(np.array([0.2, 0.9]), np.array([1, 1])) == 0.5
    )  # single class: no signal
    # BA is 1.0 at both 0.4 and 0.5 here; the tie goes to the candidate nearest 0.5
    plateau = select_threshold(np.array([0.1, 0.2, 0.6, 0.7, 0.9]), np.array([0, 0, 1, 1, 1]))
    assert plateau == pytest.approx(0.5)


# --- evaluation ------------------------------------------------------------------------


def test_val_evaluation_never_builds_the_test_dataset(
    world, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pact.experiments.runner as runner

    cfg, paths, bags, obs, fold = world
    built: list[str] = []
    orig = runner.BagDataset.__init__

    def spy(self, bags_, obs_, fold_, split, *a, **k):  # noqa: ANN001
        built.append(split)
        orig(self, bags_, obs_, fold_, split, *a, **k)

    monkeypatch.setattr(runner.BagDataset, "__init__", spy)
    res, meta = evaluate_pact_fold(
        bags, obs, fold, cfg, paths, seeds=(1, 2), device="cpu", eval_split="val"
    )
    assert set(built) == {"train", "val"} and "test" not in built  # DoD: test folds unopened
    assert len(res) == 2 and meta["eval_split"] == "val" and meta["n_eval_bags"] == 4
    r = res[0]
    assert r.model == "pact" and r.regime == "r2_spatial" and r.fold_id == 0
    assert {"bag_id", "y_true", "y_pred", "block_id", "p_ge", "y_pred_t05"} <= set(
        r.predictions.columns
    )
    assert 0.0 <= r.metrics["balanced_accuracy"] <= 1.0 and r.metrics["n_train_bags"] == 12
    assert set(r.predictions["bag_id"]) == set(fold.val_bag_ids)


def test_test_split_needs_an_explicit_allow_flag(world) -> None:
    cfg, paths, bags, obs, fold = world
    with pytest.raises(PactError) as e:
        evaluate_pact_fold(bags, obs, fold, cfg, paths, seeds=(1,), eval_split="test")
    assert e.value.reason_code == "test_fold_closed"
    with pytest.raises(PactError) as e2:
        evaluate_pact_fold(bags, obs, fold, cfg, paths, seeds=(1,), eval_split="holdout")
    assert e2.value.reason_code == "unknown_eval_split"
    res, _ = evaluate_pact_fold(
        bags, obs, fold, cfg, paths, seeds=(1,), eval_split="test", allow_test=True,
        best_params={"lr": 3e-3, "weight_decay": 1e-4, "epochs": 3},
    )  # fmt: skip
    assert set(res[0].predictions["bag_id"]) == set(fold.test_bag_ids)


def test_best_params_skip_the_search_and_fractions_shrink_training(
    world, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pact.experiments.runner as runner

    cfg, paths, bags, obs, fold = world
    calls: list[int] = []
    monkeypatch.setattr(runner, "search_pact", lambda *a, **k: calls.append(1) or {})
    res, meta = evaluate_pact_fold(
        bags, obs, fold, cfg, paths, seeds=(1,), label_fraction=0.5,
        best_params={"lr": 3e-3, "weight_decay": 1e-4, "epochs": 3},
    )  # fmt: skip
    assert not calls  # a supplied search result is reused
    assert res[0].model == "pact_f50"
    assert meta["n_train_bags"] < 12 and res[0].metrics["n_train_bags"] == meta["n_train_bags"]


def test_seeds_give_distinct_models(world) -> None:
    cfg, paths, bags, obs, fold = world
    res, _ = evaluate_pact_fold(
        bags, obs, fold, cfg, paths, seeds=(1, 2, 3),
        best_params={"lr": 3e-3, "weight_decay": 1e-4, "epochs": 3},
    )  # fmt: skip
    ps = [r.predictions["p_ge"].to_numpy() for r in res]
    assert not (np.allclose(ps[0], ps[1]) and np.allclose(ps[1], ps[2]))


@pytest.mark.parametrize("thr", [0.0, 1.01])  # all-positive / all-negative whatever p_ge is
def test_the_selected_threshold_is_the_one_applied_to_y_pred(
    world, monkeypatch: pytest.MonkeyPatch, thr: float
) -> None:
    import pact.experiments.runner as runner

    cfg, paths, bags, obs, fold = world
    monkeypatch.setattr(runner, "select_threshold", lambda p, y: thr)
    res, _ = evaluate_pact_fold(
        bags, obs, fold, cfg, paths, seeds=(1,),
        best_params={"lr": 3e-3, "weight_decay": 1e-4, "epochs": 3},
    )  # fmt: skip
    r = res[0]
    assert r.metrics["threshold"] == thr
    assert (
        r.predictions["y_pred"] == int(thr == 0.0)
    ).all()  # the selected threshold decides y_pred
    assert (r.predictions["y_pred_t05"] == (r.predictions["p_ge"] >= 0.5).astype(int)).all()


def test_each_seed_initialises_its_own_model(world, monkeypatch: pytest.MonkeyPatch) -> None:
    import pact.experiments.runner as runner

    cfg, paths, bags, obs, fold = world
    firsts: list[torch.Tensor] = []
    real = runner.PACT

    def spy(c):  # noqa: ANN001
        m = real(c)
        firsts.append(next(m.parameters()).detach().clone())
        return m

    monkeypatch.setattr(runner, "PACT", spy)
    evaluate_pact_fold(
        bags, obs, fold, cfg, paths, seeds=(1, 2, 3),
        best_params={"lr": 3e-3, "weight_decay": 1e-4, "epochs": 2},
    )  # fmt: skip
    assert len(firsts) == 3
    assert not torch.equal(firsts[0], firsts[1]) and not torch.equal(firsts[1], firsts[2])


def test_predictions_carry_the_risk_map_attention(world) -> None:
    cfg, paths, bags, obs, fold = world
    res, _ = evaluate_pact_fold(
        bags, obs, fold, cfg, paths, seeds=(1,),
        best_params={"lr": 3e-3, "weight_decay": 1e-4, "epochs": 2},
    )  # fmt: skip
    pred = res[0].predictions
    for _, r in pred.iterrows():
        assert len(r["parcel_ids"]) == len(r["attention"]) == 6  # the bag's 6 parcels
        assert sum(r["attention"]) == pytest.approx(1.0, abs=1e-5)
    import json

    json.dumps(pred.to_dict("records"))  # the runner writes these rows as JSON lines
