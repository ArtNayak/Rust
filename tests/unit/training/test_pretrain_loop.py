"""Unit tests for the pretraining loop + schedule — T-074 (M14, ADR-0017)."""

from __future__ import annotations

import copy
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import torch
from omegaconf import OmegaConf

from pact.core.exceptions import LeakageError, PactError
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.normalize import NORMALIZED_FEATURES, Normalizer
from pact.splits.regimes import Fold
from pact.training.pretrain import (
    PretrainOutput,
    _batch,
    build_pretrain_corpus,
    pretrain,
)
from pact.training.schedulers import warmup_cosine

_ALL = [*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES]
_COV = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})
_NDVI = OPT_FEATURES.index("ndvi")


def _cfg(epochs: int = 6, batch_size: int = 8, **over) -> object:
    return OmegaConf.create(
        {
            "seed": 42,
            "datasets": {"min_pretrain_parcel_seasons": 1},
            "pretrain": {
                "translation_tau_tol_gdd": 30.0,
                "contrastive_temperature": 0.1,
                "lr": 0.01,
                "weight_decay": 0.0,
                "warmup_epochs": 1,
                "epochs": epochs,
                "batch_size": batch_size,
                "max_len": 16,
                "loss_weights": {"reconstruction": 1.0, "translation": 1.0, "contrastive": 0.1},
                **over,
            },
        }
    )


def _norm() -> Normalizer:
    return Normalizer(
        regime="r4_spatiotemporal",
        fold_id=0,
        method="robust",
        center={c: 0.0 for c in _COV},
        scale={c: 1.0 for c in _COV},
        n_train_rows=1,
        data_hash="x",
    )


def _fold(seasons=(2021,)) -> Fold:
    return Fold(
        regime="r4_spatiotemporal",
        fold_id=0,
        seed=42,
        train_bag_ids=[],
        val_bag_ids=[],
        test_bag_ids=[],
        train_districts=["A"],
        test_districts=["B"],
        train_seasons=list(seasons),
        test_seasons=[2022],
        train_parcel_ids=[],
        group_assignment={},
        created_at="2026-10-08",
        config_hash="c",
        data_hash="synthetic:test",
    )


def _obs(n_parcels: int, seed: int = 0) -> pd.DataFrame:
    """Parcels with 4 SAR + 4 optical tokens at near-equal tau; opt ndvi = f(SAR vv, vh)."""
    rng = np.random.default_rng(seed)
    w_sar = rng.normal(size=(2, len(SAR_FEATURES)))
    w_opt = 0.5 * rng.normal(size=(2, len(OPT_FEATURES)))
    rows = []
    for p in range(n_parcels):
        z = rng.normal(size=2)  # per-parcel latent shared by both modalities and all dates
        for k in range(4):
            # hidden cells are predictable from the rest of the parcel's sequence
            sar = z @ w_sar + 0.05 * rng.normal(size=len(SAR_FEATURES))
            opt = z @ w_opt + 0.05 * rng.normal(size=len(OPT_FEATURES))
            opt[_NDVI] = 1.5 * sar[0] - 0.8 * sar[1]
            for mod, tau, vec, names in (
                ("sar", 100.0 * k, sar, SAR_FEATURES),
                ("opt", 100.0 * k + 5, opt, OPT_FEATURES),
            ):
                r: dict[str, object] = {c: 0.0 for c in _ALL}
                r.update(dict(zip(names, vec, strict=True)))
                r.update(
                    obs_id=f"p{p}_{mod}_{k}",
                    parcel_id=f"p{p}",
                    district="A",
                    season=2021,
                    modality=mod,
                    acquisition_time=pd.Timestamp("2021-01-01") + pd.Timedelta(days=k),
                    tau_gdd=tau,
                    quality_flag=0,
                )
                rows.append(r)
    return pd.DataFrame(rows)


def _corpus(n: int = 24, cfg=None):
    bags = pd.DataFrame({"bag_id": [], "parcel_ids": []})
    return build_pretrain_corpus(_obs(n), bags, _fold(), _norm(), cfg or _cfg())


class _Toy(torch.nn.Module):
    """Minimal pretraining model: per-token MLP + other-modality pooling + mean-pooled views."""

    def __init__(self, d: int = 28, crash_after: int | None = None) -> None:
        super().__init__()
        self.rec = torch.nn.Sequential(
            torch.nn.Linear(3 * d, 32), torch.nn.Tanh(), torch.nn.Linear(32, d)
        )
        self.tr = torch.nn.Linear(d, d)
        self.va = torch.nn.Linear(d, 8)
        self.vr = torch.nn.Linear(d, 8)
        self.calls, self.crash_after = 0, crash_after

    def forward(self, features, modality, tau, quality, token_mask, hidden):  # noqa: ANN001
        self.calls += 1
        if self.crash_after is not None and self.calls > self.crash_after:
            raise RuntimeError("simulated crash")
        tm = token_mask.float().unsqueeze(-1)
        mean = (features * tm).sum(1) / tm.sum(1).clamp(min=1)  # parcel context
        ctx = mean[:, None, :].expand_as(features)
        recon = self.rec(torch.cat([features, hidden.float(), ctx], dim=-1))
        trans = torch.zeros_like(features)
        for m, other in ((0, 1), (1, 0)):
            src = (modality == other) & token_mask  # [B,T]
            w = src.float() / src.float().sum(1, keepdim=True).clamp(min=1)
            pooled = torch.einsum("bt,btd->bd", w, features)  # other modality only
            trans = trans + (modality == m).unsqueeze(-1) * self.tr(pooled)[:, None, :]
        return PretrainOutput(recon, trans, self.va(mean), self.vr(mean))


def _run(tmp_path: Path, name: str, cfg=None, crash_after=None, init_seed=0, **kw):
    cfg = cfg or _cfg()
    torch.manual_seed(init_seed)
    model = _Toy(crash_after=crash_after)
    res = pretrain(
        cfg,
        _fold(),
        _corpus(cfg=cfg),
        model,
        tmp_path / name,
        tracking_uri=f"file:{tmp_path / 'mlruns'}",
        **kw,
    )
    return model, res


# --- schedule --------------------------------------------------------------


def test_warmup_cosine_shape() -> None:
    opt = torch.optim.SGD([torch.nn.Parameter(torch.zeros(1))], lr=1.0)
    s = warmup_cosine(opt, warmup_steps=4, total_steps=14)
    lrs = []
    for _ in range(16):
        lrs.append(opt.param_groups[0]["lr"])
        opt.step()
        s.step()
    assert lrs[0] == pytest.approx(0.25) and lrs[3] == pytest.approx(1.0)  # linear warmup to peak
    assert lrs[4] == pytest.approx(1.0)  # cosine starts at peak
    assert lrs[4:14] == sorted(lrs[4:14], reverse=True)  # monotone decay
    assert lrs[9] == pytest.approx(0.5, abs=1e-6)  # midpoint of cosine
    assert lrs[14] == pytest.approx(0.0, abs=1e-9) and lrs[15] == pytest.approx(0.0, abs=1e-9)


def test_warmup_cosine_bad_args() -> None:
    opt = torch.optim.SGD([torch.nn.Parameter(torch.zeros(1))], lr=1.0)
    with pytest.raises(PactError):
        warmup_cosine(opt, 10, 10)


# --- loop ------------------------------------------------------------------


def test_converges_all_terms_fall(tmp_path: Path) -> None:
    cfg = _cfg(epochs=60)
    _, res = _run(tmp_path, "a", cfg=cfg)
    h = res.history
    assert len(h) == 60
    for k in ("total", "reconstruction", "translation", "contrastive"):
        assert h[-1][k] < 0.6 * h[0][k], k


def test_wall_clock_recorded_and_mlflow_tracks_losses(tmp_path: Path) -> None:
    import mlflow

    _, res = _run(tmp_path, "a")
    assert res.wall_clock_s > 0
    client = mlflow.tracking.MlflowClient(f"file:{tmp_path / 'mlruns'}")
    exp = client.get_experiment_by_name("pact-pretrain")
    run = client.search_runs([exp.experiment_id])[0]
    assert [m.step for m in client.get_metric_history(run.info.run_id, "pretrain/total")] == list(
        range(6)
    )
    assert [
        m.step for m in client.get_metric_history(run.info.run_id, "pretrain/translation")
    ] == list(range(6))
    assert run.data.metrics["pretrain/wall_clock_s"] == pytest.approx(res.wall_clock_s)


def test_resume_equals_uninterrupted(tmp_path: Path) -> None:
    full_model, full = _run(tmp_path, "full")
    with pytest.raises(RuntimeError, match="simulated crash"):  # 3 batches/epoch: dies in epoch 3
        _run(tmp_path, "resumed", crash_after=9)
    assert (tmp_path / "resumed" / "last.pt").exists()
    # a different init: the checkpoint, not the init, must carry the run
    res_model, res = _run(tmp_path, "resumed", init_seed=1)
    assert res.epochs_run == 6
    assert res.history == full.history
    for a, b in zip(full_model.parameters(), res_model.parameters(), strict=True):
        assert torch.equal(a, b)
    assert res.wall_clock_s > 0


def test_resume_false_restarts(tmp_path: Path) -> None:
    _run(tmp_path, "r")
    _, res = _run(tmp_path, "r", resume=False)
    assert res.epochs_run == 6


def test_batch_of_one_skips_contrastive(tmp_path: Path) -> None:
    cfg = _cfg(epochs=2, batch_size=4)
    cfg.pretrain.epochs = 2
    bags = pd.DataFrame({"bag_id": [], "parcel_ids": []})
    corpus = build_pretrain_corpus(_obs(5), bags, _fold(), _norm(), cfg)  # batches 4 + 1
    torch.manual_seed(0)
    res = pretrain(
        cfg, _fold(), corpus, _Toy(), tmp_path / "o", tracking_uri=f"file:{tmp_path / 'm'}"
    )
    assert res.skipped_contrastive_batches == 2  # one per epoch, no crash


def test_corpus_outside_train_seasons_is_leakage(tmp_path: Path) -> None:
    cfg = _cfg()
    corpus = _corpus(cfg=cfg)
    with pytest.raises(LeakageError):
        pretrain(cfg, _fold(seasons=(2020,)), corpus, _Toy(), tmp_path / "x", tracking_uri="file:x")


def test_non_corpus_refused(tmp_path: Path) -> None:
    with pytest.raises(PactError) as e:
        pretrain(_cfg(), _fold(), [], _Toy(), tmp_path / "x")  # type: ignore[arg-type]
    assert e.value.reason_code == "corpus_not_fold_restricted"


def test_sample_masks_independent_of_batch_composition() -> None:
    cfg = _cfg()
    corpus = _corpus(cfg=cfg)
    a = _batch(corpus, [3, 5, 7], epoch=2, cfg=cfg)["hidden"]
    b = _batch(corpus, [7, 3], epoch=2, cfg=cfg)["hidden"]
    assert torch.equal(a[0], b[1]) and torch.equal(a[2], b[0])
    c = _batch(corpus, [3], epoch=3, cfg=cfg)["hidden"]
    assert not torch.equal(a[0], c[0])  # new epoch -> new mask


def test_hidden_cells_are_zeroed_in_model_input() -> None:
    cfg = _cfg()
    b = _batch(_corpus(cfg=cfg), [0, 1], epoch=0, cfg=cfg)
    assert b["hidden"].any() and (b["features"][b["hidden"]] == 0).all()
    assert not torch.equal(b["target"][b["hidden"]], b["features"][b["hidden"]])
    assert not b["hidden"][~b["token_mask"]].any()  # padding is never "hidden"


def test_n_params_and_config_roundtrip(tmp_path: Path) -> None:
    model, res = _run(tmp_path, "p")
    assert res.n_params == sum(p.numel() for p in model.parameters())
    assert math.isfinite(res.history[-1]["total"])
    assert copy.deepcopy(res.history) == res.history


def test_real_pact_model_runs_through_the_pretraining_loop(tmp_path: Path) -> None:
    """The M13 model satisfies the pretraining contract end to end and the loss falls."""
    from pact.models.pact.model import PACT

    mcfg = OmegaConf.to_container(OmegaConf.load(Path("configs/model/pact.yaml")))
    assert isinstance(mcfg, dict)
    mcfg.update(
        {
            "d_model": 48,
            "n_cross": 2,
            "n_intra": 1,
            "mil_attn_dim": 16,
            "dropout": 0.0,
            "drop_path": 0.0,
            "modality_dropout": 0.0,
        }
    )
    cfg = _cfg(epochs=8, batch_size=12, lr=0.003)
    torch.manual_seed(0)
    model = PACT(OmegaConf.create(mcfg))
    res = pretrain(
        cfg,
        _fold(),
        _corpus(cfg=cfg),
        model,
        tmp_path / "pact",
        tracking_uri=f"file:{tmp_path / 'mlruns'}",
    )
    h = res.history
    assert len(h) == 8 and all(abs(v) < 1e6 for row in h for v in row.values())
    assert set(h[0]) >= {"reconstruction", "translation", "contrastive", "total"}
    assert h[-1]["total"] < h[0]["total"]


def test_missing_cells_are_flagged_to_the_model_and_never_scored(tmp_path: Path) -> None:
    obs = _obs(24)
    obs.loc[obs["modality"] == "sar", "dpsvi"] = float("nan")  # a column that is missing everywhere
    cfg = _cfg()
    bags = pd.DataFrame({"bag_id": [], "parcel_ids": []})
    corpus = build_pretrain_corpus(obs, bags, _fold(), _norm(), cfg)
    b = _batch(corpus, [0, 1, 2], epoch=0, cfg=cfg)
    from pact.featurestore.schema import SAR_FEATURES

    j = SAR_FEATURES.index("dpsvi")
    sar = b["modality"] == 0
    assert not torch.isnan(b["target"]).any() and not torch.isnan(b["features"]).any()
    assert b["missing"][..., j][sar & b["token_mask"]].all()  # flagged ...
    assert b["hidden"][..., j][sar & b["token_mask"]].all()  # ... to the model as unavailable
    assert not b["score_hidden"][..., j][sar].any()  # ... and never a reconstruction target
    cfg2 = _cfg(epochs=2)
    res = pretrain(
        cfg2,
        _fold(),
        build_pretrain_corpus(obs, bags, _fold(), _norm(), cfg2),
        _Toy(),
        tmp_path / "n",
        tracking_uri=f"file:{tmp_path / 'm'}",
    )
    assert all(v == v for row in res.history for v in row.values())  # no NaN loss


def test_run_shorter_than_the_configured_warmup_still_trains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression (real-data pilot): epochs < warmup_epochs used to abort the schedule."""
    import pact.training.pretrain as pre

    seen: list[tuple[int, int]] = []
    orig = pre.warmup_cosine

    def spy(opt, warm, total):  # noqa: ANN001
        seen.append((warm, total))
        return orig(opt, warm, total)

    monkeypatch.setattr(pre, "warmup_cosine", spy)
    cfg = _cfg(epochs=2, warmup_epochs=10)
    torch.manual_seed(0)
    res = pretrain(
        cfg, _fold(), _corpus(cfg=cfg), _Toy(), tmp_path / "short",
        tracking_uri=f"file:{tmp_path / 'm'}",
    )  # fmt: skip
    assert res.epochs_run == 2 and all(v == v for row in res.history for v in row.values())
    ((warm, total),) = seen
    assert 0 <= warm <= total // 5 and warm < total  # warm-up is a fifth of the run, not 10 epochs


def test_batches_follow_the_models_device(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (real GPU pilot): pretrain() fed CPU batches to a CUDA model."""
    import pact.training.pretrain as pre

    cfg = _cfg(epochs=1)
    b = _batch(_corpus(cfg=cfg), [0, 1], epoch=0, cfg=cfg)
    moved = pre._move(b, "meta")
    assert all(moved[k].device.type == "meta" for k in pre._TENSOR_KEYS)
    assert moved["pairs"] is b["pairs"]  # the CPU index lists are left alone
    calls: list[object] = []
    orig = pre._move

    def spy(batch, device):  # noqa: ANN001
        calls.append(device)
        return orig(batch, device)

    monkeypatch.setattr(pre, "_move", spy)
    torch.manual_seed(0)
    pretrain(
        cfg,
        _fold(),
        _corpus(cfg=cfg),
        _Toy(),
        tmp_path / "dev",
        tracking_uri=f"file:{tmp_path / 'm'}",
    )
    assert calls and all(str(d) == "cpu" for d in calls)  # one call per step, to the model's device
