"""Every ablation is a config flag with a measurable effect (T-089, protocol section 8)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import torch
from omegaconf import DictConfig, OmegaConf

from pact.core.exceptions import PactError
from pact.datasets.bagset import BagDataset, BagSample
from pact.datasets.collate import collate_bags
from pact.datasets.tokenize import TokenSequence
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.models.pact.model import PACT
from pact.splits.normalize import NORMALIZED_FEATURES, Normalizer
from pact.splits.regimes import Fold
from pact.training.finetune import _augment_bag
from pact.training.pretrain import _structured_mask

_ROOT = Path(__file__).resolve().parents[3]
_ALL = [*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES]
_COV = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})
_BASE = OmegaConf.load(_ROOT / "configs" / "config.yaml")
_MODEL = OmegaConf.to_container(OmegaConf.load(_ROOT / "configs" / "model" / "pact.yaml"))
assert isinstance(_MODEL, dict)


def _model_cfg(**over: object) -> DictConfig:
    m = dict(_MODEL)
    m.update({"d_model": 48, "n_cross": 2, "n_intra": 1, "mil_attn_dim": 16, "dropout": 0.0,
              "drop_path": 0.0, "modality_dropout": 0.0, **over})  # fmt: skip
    return OmegaConf.create(m)


def _seq(seed: int, n: int = 9) -> TokenSequence:
    g = torch.Generator().manual_seed(seed)
    return TokenSequence(
        torch.randn(n, 28, generator=g), torch.tensor([i % 3 for i in range(n)]),
        torch.sort(torch.rand(n, generator=g) * 400).values, torch.zeros(n, dtype=torch.int64),
        torch.ones(n, dtype=torch.bool), f"p{seed}",
    )  # fmt: skip


def _bag(sizes: list[int], seed: int = 0) -> BagSample:
    return BagSample(
        [_seq(seed * 50 + k, 9) for k in range(len(sizes))],
        4,
        f"b{seed}",
        [str(k) for k in sizes],
        {},
    )


# --- the 12 config files ------------------------------------------------------------


def _paths(d: object, prefix: str = "") -> list[str]:
    out = []
    for k, v in d.items():  # type: ignore[attr-defined]
        out += _paths(v, f"{prefix}{k}.") if isinstance(v, dict) else [f"{prefix}{k}"]
    return out


@pytest.mark.parametrize("name", [f"A{i}" for i in range(1, 13)])
def test_every_ablation_file_overrides_existing_keys_and_builds_a_model(name: str) -> None:
    ov = OmegaConf.load(_ROOT / "configs" / "ablation" / f"{name}.yaml")
    base = OmegaConf.create(OmegaConf.to_container(_BASE))
    base.model = _model_cfg()  # the composed `model` group, shrunk for speed
    for key in _paths(OmegaConf.to_container(ov)):
        assert OmegaConf.select(base, key, default="<<missing>>") != "<<missing>>", key  # no typos
    merged = OmegaConf.merge(base, ov)
    PACT(merged.model)  # constructs under the ablated flags


def test_ablation_files_are_the_documented_twelve() -> None:
    names = sorted(p.stem for p in (_ROOT / "configs" / "ablation").glob("A*.yaml"))
    assert names == sorted(f"A{i}" for i in range(1, 13))


# --- A5 / A9: dropped columns ---------------------------------------------------------


def test_dropped_columns_are_invisible_to_the_model_and_other_columns_are_not() -> None:
    torch.manual_seed(0)
    drop = ["peer_resid_ndvi", "ndvi_std"]
    model = PACT(_model_cfg(drop_columns=drop)).eval()
    batch = collate_bags([_bag([1, 1, 1])])
    base = model(batch).bag_logits
    j_drop = OPT_FEATURES.index("peer_resid_ndvi")
    opt = batch.modality == 1
    for fill in (123.0, float("nan")):  # a value change AND a NaN in the dropped column
        b2 = collate_bags([_bag([1, 1, 1])])
        b2.features[..., j_drop][opt] = fill
        assert torch.equal(model(b2).bag_logits, base)
    j_keep = OPT_FEATURES.index("ndvi")
    b3 = collate_bags([_bag([1, 1, 1])])
    b3.features[..., j_keep][opt] += 5.0
    assert not torch.allclose(model(b3).bag_logits, base, atol=1e-5)
    b4 = collate_bags([_bag([1, 1, 1])])
    b4.features[..., j_keep][opt] = float("nan")  # a NON-dropped NaN is still flagged, not ignored
    assert not torch.allclose(model(b4).bag_logits, base, atol=1e-6)


def test_unknown_drop_column_raises() -> None:
    with pytest.raises(PactError) as e:
        PACT(_model_cfg(drop_columns=["not_a_feature"]))
    assert e.value.reason_code == "unknown_drop_column"


def test_a5_and_a9_drop_the_right_columns() -> None:
    a5 = OmegaConf.load(_ROOT / "configs" / "ablation" / "A5.yaml").model.drop_columns
    a9 = OmegaConf.load(_ROOT / "configs" / "ablation" / "A9.yaml").model.drop_columns
    assert all(c.startswith(("peer_resid_", "self_resid_")) for c in a5) and len(a5) == 5
    assert set(a9) == {
        "gamma0_vv_std_db", "gamma0_vh_std_db", "gamma0_vv_p90_p10_db",
        "ndvi_std", "ndre_std", "ndvi_p90_p10",
    }  # fmt: skip


# --- A3: mean pooling ---------------------------------------------------------------------


def test_mean_pooling_gives_uniform_weights_over_real_instances() -> None:
    torch.manual_seed(0)
    model = PACT(_model_cfg(pooling="mean")).eval()
    batch = collate_bags([_bag([1, 1, 1]), _bag([1], seed=1)])
    out = model(batch)
    a = out.instance_attention
    assert torch.allclose(a[0], torch.full((3,), 1 / 3), atol=1e-6)
    assert a[1, 0] == pytest.approx(1.0) and a[1, 1:].sum() == 0
    z = out.embeddings["instance"]
    assert torch.allclose(out.embeddings["bag"][0], z[0].mean(0), atol=1e-6)
    att = PACT(_model_cfg(pooling="attention")).eval()(batch).instance_attention
    assert not torch.allclose(att[0], a[0], atol=1e-3)  # the default really is non-uniform


def test_unknown_pooling_raises() -> None:
    with pytest.raises(PactError) as e:
        PACT(_model_cfg(pooling="max"))
    assert e.value.reason_code == "unknown_pooling"


# --- A1 / A2: dataset transforms -----------------------------------------------------------


def _norm() -> Normalizer:
    return Normalizer(
        regime="r2_spatial", fold_id=0, method="robust", center={c: 0.0 for c in _COV},
        scale={c: 1.0 for c in _COV}, n_train_rows=1, data_hash="x",
    )  # fmt: skip


def _world():
    rows = []
    for d, (tau, val) in enumerate(
        [(100.0, 1.0), (180.0, 2.0), (260.0, 3.0)]
    ):  # SAR on Jan 2, 4, 6
        r = {c: 0.0 for c in _ALL}
        r.update(
            {SAR_FEATURES[0]: val, SAR_FEATURES[1]: float("nan")}
        )  # one value column, one all-NaN column
        r.update(
            obs_id=f"s{d}", parcel_id="p0", modality="sar", tau_gdd=tau, quality_flag=0,
            acquisition_time=pd.Timestamp("2021-01-02") + pd.Timedelta(days=2 * d),
        )  # fmt: skip
        rows.append(r)
    bags = pd.DataFrame(
        [
            {
                "bag_id": "b0",
                "parcel_ids": ["p0"],
                "label_severity": 4,
                "tau_start": 0.0,
                "tau_end": 1.0,
                "date_start": pd.Timestamp("2021-01-02").date(),
                "date_end": pd.Timestamp("2021-01-06").date(),
                "district": "A",
                "season": 2021,
            }  # fmt: skip
        ]
    )
    fold = Fold(
        regime="r2_spatial", fold_id=0, seed=0, train_bag_ids=["b0"], val_bag_ids=[],
        test_bag_ids=[],
        train_districts=["A"], test_districts=[], train_seasons=[2021], test_seasons=[],
        train_parcel_ids=[], group_assignment={}, created_at="x", config_hash="c",
        data_hash="synthetic:t",
    )  # fmt: skip
    return bags, pd.DataFrame(rows), fold


def _dcfg(**ds: object) -> DictConfig:
    return OmegaConf.create(
        {"seed": 0, "datasets": {"max_instances_per_bag": 64, "bag_window": "calendar", **ds}}
    )


def test_calendar_axis_replaces_thermal_time_by_days_times_gdd_per_day() -> None:
    bags, obs, fold = _world()
    gdd = BagDataset(bags, obs, fold, "train", _norm(), _dcfg())[0].instances[0]
    cal = BagDataset(bags, obs, fold, "train", _norm(), _dcfg(tau_axis="calendar"))[0].instances[0]
    assert gdd.tau.tolist() == [100.0, 180.0, 260.0]  # unchanged by default
    assert cal.tau.tolist() == [0.0, 24.0, 48.0]  # days since window start (0, 2, 4) x 12
    with pytest.raises(PactError) as e:
        BagDataset(bags, obs, fold, "train", _norm(), _dcfg(tau_axis="lunar"))
    assert e.value.reason_code == "unknown_tau_axis"


def test_grid_resample_fills_every_day_by_linear_interpolation() -> None:
    bags, obs, fold = _world()
    seq = BagDataset(bags, obs, fold, "train", _norm(), _dcfg(resample_grid=True))[0].instances[0]
    assert len(seq) == 5  # one SAR token per calendar day Jan 2..6, none of them real gaps
    j = SAR_FEATURES.index(SAR_FEATURES[0])
    order = torch.argsort(seq.tau)
    vals = seq.features[order, j].tolist()
    assert vals == pytest.approx([1.0, 1.5, 2.0, 2.5, 3.0])  # linear fill between real days
    assert seq.tau[order].tolist() == pytest.approx([100.0, 140.0, 180.0, 220.0, 260.0])
    assert torch.isnan(
        seq.features[:, SAR_FEATURES.index(SAR_FEATURES[1])]
    ).all()  # no value: stays NaN
    real = BagDataset(bags, obs, fold, "train", _norm(), _dcfg())[0].instances[0]
    assert len(real) == 3  # the default keeps only real acquisitions


# --- A12 / A6 -------------------------------------------------------------------------------


def test_jitter_only_keeps_every_token_and_the_full_suite_may_not() -> None:
    cfg = OmegaConf.create(OmegaConf.to_container(_BASE))
    assert isinstance(cfg, DictConfig)
    bag = _bag([1, 1, 1, 1, 1, 1])
    cfg.finetune.augment_mode = "jitter_only"
    j = _augment_bag(bag, cfg, np.random.default_rng(0))
    assert all(len(a) == len(b) for a, b in zip(j.instances, bag.instances, strict=True))
    assert all(torch.equal(a.tau, b.tau) for a, b in zip(j.instances, bag.instances, strict=True))
    assert any(
        not torch.equal(a.features, b.features)
        for a, b in zip(j.instances, bag.instances, strict=True)
    )
    cfg.finetune.augment_mode = "full"
    shrunk = [
        len(i) for s in range(8) for i in _augment_bag(bag, cfg, np.random.default_rng(s)).instances
    ]
    assert min(shrunk) < 9  # temporal_subsample drops tokens in the full suite


def test_vanilla_masking_is_random_tokens_only() -> None:
    seq = _seq(0, 40)
    rng = np.random.default_rng(0)
    van = _structured_mask(seq, rng, vanilla=True)
    assert van.any(dim=1).sum() == round(
        0.6 * 40
    )  # exactly the 60% random-token rate, nothing more
    assert (van.all(dim=1) == van.any(dim=1)).all()  # whole tokens only (no spectral-group cells)
