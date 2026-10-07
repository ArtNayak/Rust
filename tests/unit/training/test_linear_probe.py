"""Unit tests for `pact.training.pretrain.linear_probe` — T-075 (M14, ADR-0017)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import torch
from omegaconf import OmegaConf
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from pact.core.exceptions import PactError
from pact.datasets.bagset import BagSample
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.normalize import NORMALIZED_FEATURES, Normalizer
from pact.splits.regimes import Fold
from pact.training.pretrain import linear_probe

_ALL = [*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES]
_COV = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})
_CFG = OmegaConf.create({"seed": 42, "datasets": {"max_instances_per_bag": 64}})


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


def _world(n_train=40, n_val=20, n_test=10, flip_train=False, seed=0):
    """One-parcel bags, binary label; SAR feature 0 carries the class (+/-2) plus noise."""
    rng = np.random.default_rng(seed)
    bag_rows, obs_rows, ids = [], [], {"train": [], "val": [], "test": []}
    for split, n in (("train", n_train), ("val", n_val), ("test", n_test)):
        for i in range(n):
            label = i % 2
            bag_id, pid = f"{split}{i}", f"p_{split}{i}"
            ids[split].append(bag_id)
            shown = (1 - label) if (flip_train and split == "train") else label
            for k in range(2):
                r: dict[str, object] = {c: 0.0 for c in _ALL}
                r[SAR_FEATURES[0]] = (4.0 * shown - 2.0) + 0.5 * rng.normal()
                r[SAR_FEATURES[1]] = rng.normal()
                r.update(
                    obs_id=f"{pid}_{k}",
                    parcel_id=pid,
                    modality="sar",
                    acquisition_time=pd.Timestamp("2021-01-01") + pd.Timedelta(days=k),
                    tau_gdd=100.0 + k,
                    quality_flag=0,
                )
                obs_rows.append(r)
            bag_rows.append(
                {
                    "bag_id": bag_id,
                    "parcel_ids": [pid],
                    "label_severity": label,
                    "tau_start": 0.0,
                    "tau_end": 1000.0,
                }
            )
    fold = Fold(
        regime="r4_spatiotemporal",
        fold_id=0,
        seed=42,
        train_bag_ids=ids["train"],
        val_bag_ids=ids["val"],
        test_bag_ids=ids["test"],
        train_districts=["A"],
        test_districts=["B"],
        train_seasons=[2021],
        test_seasons=[2022],
        train_parcel_ids=[],
        group_assignment={},
        created_at="2026-10-08",
        config_hash="c",
        data_hash="synthetic:test",
    )
    return pd.DataFrame(bag_rows), pd.DataFrame(obs_rows), fold, ids


def _embed(sample: BagSample) -> np.ndarray:
    return sample.instances[0].features[:, :2].mean(0).numpy()


def test_probe_recovers_planted_signal() -> None:
    bags, obs, fold, _ = _world()
    res = linear_probe(_embed, fold, bags, obs, _norm(), _CFG)
    assert res["balanced_accuracy"] > 0.9 and res["macro_f1"] > 0.9
    assert (res["n_train"], res["n_val"]) == (40, 20)


def test_probe_at_chance_when_train_labels_decoupled() -> None:
    """Falsification control: the probe must not 'find' signal that isn't there."""
    bags, obs, fold, _ = _world(flip_train=True)
    res = linear_probe(_embed, fold, bags, obs, _norm(), _CFG)
    assert res["balanced_accuracy"] < 0.2  # learned the flipped mapping -> fails on val


def test_test_bags_never_embedded() -> None:
    bags, obs, fold, ids = _world()
    seen: list[str] = []

    def spy(sample: BagSample) -> np.ndarray:
        seen.append(sample.bag_id)
        return _embed(sample)

    linear_probe(spy, fold, bags, obs, _norm(), _CFG)
    assert set(seen) == set(ids["train"]) | set(ids["val"])
    assert not set(seen) & set(ids["test"])


def test_scaler_and_classifier_fit_on_train_rows_only(monkeypatch: pytest.MonkeyPatch) -> None:
    bags, obs, fold, _ = _world()
    rows: list[int] = []
    for cls in (StandardScaler, LogisticRegression):
        orig = cls.fit

        def spy(self, X, *a, _orig=orig, **k):  # noqa: ANN001, ANN002, ANN003, N803
            rows.append(len(X))
            return _orig(self, X, *a, **k)

        monkeypatch.setattr(cls, "fit", spy)
    linear_probe(_embed, fold, bags, obs, _norm(), _CFG)
    assert rows == [40, 40]  # n_train, never n_train + n_val


def test_embedding_runs_without_grad() -> None:
    bags, obs, fold, _ = _world()
    enc = torch.nn.Linear(2, 3)
    flags: list[bool] = []

    def embed(sample: BagSample) -> torch.Tensor:
        out = enc(sample.instances[0].features[:, :2].mean(0))
        flags.append(out.requires_grad)
        return out

    linear_probe(embed, fold, bags, obs, _norm(), _CFG)
    assert flags and not any(flags)
    assert all(p.grad is None for p in enc.parameters())


def test_single_class_train_raises() -> None:
    bags, obs, fold, ids = _world()
    bags.loc[bags["bag_id"].isin(ids["train"]), "label_severity"] = 1
    with pytest.raises(PactError) as e:
        linear_probe(_embed, fold, bags, obs, _norm(), _CFG)
    assert e.value.reason_code == "probe_single_class"


def test_no_val_bags_raises() -> None:
    bags, obs, fold, _ = _world(n_val=0)
    with pytest.raises(PactError) as e:
        linear_probe(_embed, fold, bags, obs, _norm(), _CFG)
    assert e.value.reason_code == "probe_no_val_bags"
