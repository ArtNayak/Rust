"""Unit tests for `pact.datasets.bagset` — T-058 (M11, ADR-0009)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError, PactError
from pact.datasets.bagset import BagDataset, BagSample
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.normalize import NORMALIZED_FEATURES
from pact.splits.regimes import Fold

_ALL_FEATURES = [*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES]
_COV = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})
_CFG = OmegaConf.create({"seed": 42, "datasets": {"max_instances_per_bag": 64}})


def _norm():
    from pact.splits.normalize import Normalizer

    return Normalizer(
        regime="r4_spatiotemporal",
        fold_id=0,
        method="robust",
        center={c: 0.0 for c in _COV},
        scale={c: 1.0 for c in _COV},
        n_train_rows=1,
        data_hash="x",
    )


def _fold(train=(), val=(), test=()) -> Fold:
    return Fold(
        regime="r4_spatiotemporal",
        fold_id=0,
        seed=42,
        train_bag_ids=list(train),
        val_bag_ids=list(val),
        test_bag_ids=list(test),
        train_districts=["A"],
        test_districts=["B"],
        train_seasons=[2021],
        test_seasons=[2022],
        train_parcel_ids=[],
        group_assignment={},
        created_at="2026-09-07",
        config_hash="c",
        data_hash="d",
    )


def _obs_rows(parcel: str, taus: list[float], mod: str = "sar") -> list[dict]:
    rows = []
    for i, tau in enumerate(taus):
        r: dict[str, object] = {
            "obs_id": f"{parcel}_{mod}_{i}",
            "parcel_id": parcel,
            "modality": mod,
            "acquisition_time": pd.Timestamp("2021-01-01") + pd.Timedelta(days=i),
            "tau_gdd": tau,
            "quality_flag": 0,
        }
        for c in _ALL_FEATURES:
            r[c] = float(i + 1)
        rows.append(r)
    return rows


def _obs(parcels: dict[str, list[float]]) -> pd.DataFrame:
    rows: list[dict] = []
    for p, taus in parcels.items():
        rows += _obs_rows(p, taus)
    return pd.DataFrame(rows)


def _bags(spec: list[tuple[str, list[str], int]]) -> pd.DataFrame:
    """spec: (bag_id, parcel_ids, label_severity)."""
    rows = []
    for bag_id, pids, sev in spec:
        rows.append(
            {
                "bag_id": bag_id,
                "parcel_ids": pids,
                "label_severity": sev,
                "tau_start": 0.0,
                "tau_end": 1000.0,
                "district": "A",
                "season": 2021,
                "prevalence_stratum": "high",
                "has_fallback_anchor": False,
                "negative_pool": None,
                "is_positive": sev >= 3,
            }
        )
    return pd.DataFrame(rows)


# --- basics ------------------------------------------------------------


def test_len_matches_split() -> None:
    bags = _bags([("b0", ["p0"], 0), ("b1", ["p1"], 4), ("b2", ["p2"], 2)])
    obs = _obs({"p0": [100.0], "p1": [100.0], "p2": [100.0]})
    fold = _fold(train=["b0", "b1"], test=["b2"])
    assert len(BagDataset(bags, obs, fold, "train", _norm(), _CFG)) == 2
    assert len(BagDataset(bags, obs, fold, "test", _norm(), _CFG)) == 1


def test_ragged_bags() -> None:
    bags = _bags([("b0", ["p0"], 1), ("b1", ["p1", "p2", "p3"], 3)])
    obs = _obs({p: [100.0, 200.0] for p in ("p0", "p1", "p2", "p3")})
    ds = BagDataset(bags, obs, _fold(train=["b0", "b1"]), "train", _norm(), _CFG)
    assert len(ds[0].instances) == 1
    assert len(ds[1].instances) == 3
    assert isinstance(ds[0], BagSample)


def test_label_is_severity() -> None:
    bags = _bags([("b0", ["p0"], 4)])
    obs = _obs({"p0": [100.0]})
    ds = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG)
    assert ds[0].label == 4


def test_meta_carries_strata() -> None:
    bags = _bags([("b0", ["p0"], 3)])
    obs = _obs({"p0": [100.0]})
    ds = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG)
    meta = ds[0].meta
    assert meta["prevalence_stratum"] == "high"
    assert bool(meta["is_positive"]) and not bool(meta["has_fallback_anchor"])


# --- window ----------------------------------------------------------


def test_window_filters_obs() -> None:
    bags = _bags([("b0", ["p0"], 2)])
    bags.loc[0, "tau_start"] = 150.0
    bags.loc[0, "tau_end"] = 450.0
    obs = _obs({"p0": [100.0, 200.0, 300.0, 500.0]})  # 2 of 4 inside [150, 450]
    ds = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG)
    assert len(ds[0].instances[0]) == 2


def test_parcel_with_no_window_obs_raises() -> None:
    bags = _bags([("b0", ["p0"], 2)])
    bags.loc[0, "tau_start"] = 5000.0
    bags.loc[0, "tau_end"] = 6000.0
    obs = _obs({"p0": [100.0, 200.0]})
    ds = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG)
    with pytest.raises(MissingDataError, match="no observations in the bag window") as exc:
        _ = ds[0]
    assert exc.value.reason_code == "no_observations_in_window"


def test_null_tau_raises() -> None:
    bags = _bags([("b0", ["p0"], 2)])
    obs = _obs({"p0": [100.0, np.nan]})
    ds = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG)
    with pytest.raises(MissingDataError, match="unanchored") as exc:
        _ = ds[0]
    assert exc.value.reason_code == "unanchored_observation"


# --- instance cap (the DoD) -----------------------------------------


def test_instance_cap_identical_train_and_eval() -> None:
    pids = [f"p{i:03d}" for i in range(100)]
    bags = _bags([("b0", pids, 3)])
    obs = _obs({p: [100.0] for p in pids})
    cfg = OmegaConf.create({"seed": 42, "datasets": {"max_instances_per_bag": 64}})
    train = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), cfg)[0]
    ev = BagDataset(bags, obs, _fold(test=["b0"]), "test", _norm(), cfg)[0]
    assert len(train.parcel_ids) == 64
    assert train.parcel_ids == ev.parcel_ids  # same ids AND same order


def test_instance_cap_depends_on_seed() -> None:
    pids = [f"p{i:03d}" for i in range(100)]
    bags = _bags([("b0", pids, 3)])
    obs = _obs({p: [100.0] for p in pids})
    a = BagDataset(
        bags,
        obs,
        _fold(train=["b0"]),
        "train",
        _norm(),
        OmegaConf.create({"seed": 1, "datasets": {"max_instances_per_bag": 64}}),
    )[0]
    b = BagDataset(
        bags,
        obs,
        _fold(train=["b0"]),
        "train",
        _norm(),
        OmegaConf.create({"seed": 2, "datasets": {"max_instances_per_bag": 64}}),
    )[0]
    assert a.parcel_ids != b.parcel_ids


def test_no_cap_when_under_limit() -> None:
    pids = [f"p{i}" for i in range(5)]
    bags = _bags([("b0", pids, 1)])
    obs = _obs({p: [100.0] for p in pids})
    ds = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG)
    assert ds[0].parcel_ids == pids  # untouched, original order


# --- constructor contract ------------------------------------------


def test_unknown_split_raises() -> None:
    bags = _bags([("b0", ["p0"], 0)])
    obs = _obs({"p0": [100.0]})
    with pytest.raises(PactError, match="split") as exc:
        BagDataset(bags, obs, _fold(train=["b0"]), "holdout", _norm(), _CFG)
    assert exc.value.reason_code == "unknown_split"


def test_unknown_bag_id_raises() -> None:
    bags = _bags([("b0", ["p0"], 0)])
    obs = _obs({"p0": [100.0]})
    with pytest.raises(PactError, match="absent from the bag frame") as exc:
        BagDataset(bags, obs, _fold(train=["b0", "b_missing"]), "train", _norm(), _CFG)
    assert exc.value.reason_code == "unknown_bag_id"


def test_two_folds_coexist() -> None:
    bags = _bags([("b0", ["p0"], 0), ("b1", ["p1"], 4)])
    obs = _obs({"p0": [100.0], "p1": [100.0]})
    d0 = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG)
    d1 = BagDataset(bags, obs, _fold(train=["b1"]), "train", _norm(), _CFG)
    assert d0[0].bag_id == "b0" and d1[0].bag_id == "b1"


# --- T-118: per-fold obs overlay (C-17) ------------------------------------

_RESID = [
    "peer_resid_ndvi",
    "peer_resid_ndre",
    "peer_resid_gamma0_vv_db",
    "peer_resid_gamma0_vh_db",
]


def _overlay(obs: pd.DataFrame, drop: int = 0, add_ghost: bool = False) -> pd.DataFrame:
    ov = obs[["obs_id"]].copy()
    for c in _RESID:
        ov[c] = 0.5
    if drop:
        ov = ov.iloc[drop:]
    if add_ghost:
        ov = pd.concat([ov, ov.iloc[[0]].assign(obs_id="ghost")], ignore_index=True)
    return ov


def test_overlay_merges_and_overwrites_resid_cols() -> None:
    bags = _bags([("b0", ["p0"], 0)])
    obs = _obs({"p0": [100.0, 200.0]})
    obs["peer_resid_ndvi"] = -99.0  # stale fold-agnostic value the overlay must replace
    ds = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG, overlay=_overlay(obs))
    assert len(ds) == 1  # merged cleanly, dataset usable


def test_overlay_missing_a_base_row_raises() -> None:
    bags = _bags([("b0", ["p0"], 0)])
    obs = _obs({"p0": [100.0, 200.0]})
    with pytest.raises(PactError, match="obs_id sets differ") as exc:
        BagDataset(
            bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG, overlay=_overlay(obs, drop=1)
        )
    assert exc.value.reason_code == "overlay_obs_mismatch"


def test_overlay_stray_row_raises() -> None:
    bags = _bags([("b0", ["p0"], 0)])
    obs = _obs({"p0": [100.0]})
    with pytest.raises(PactError, match="obs_id sets differ"):
        BagDataset(
            bags,
            obs,
            _fold(train=["b0"]),
            "train",
            _norm(),
            _CFG,
            overlay=_overlay(obs, add_ghost=True),
        )


def test_no_overlay_is_the_single_fold_opt_out() -> None:
    bags = _bags([("b0", ["p0"], 0)])
    obs = _obs({"p0": [100.0]})
    ds = BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _CFG)  # overlay=None
    assert len(ds) == 1


# --- bag_window (OBS-049): calendar vs tau window ---------------------------------


def _cal_bags() -> pd.DataFrame:
    b = _bags([("b0", ["p0"], 4)])
    b["tau_start"], b["tau_end"] = 68.0, 98.0  # real bags hold days here, not GDD (OBS-049)
    b["date_start"] = pd.Timestamp("2021-01-03").date()
    b["date_end"] = pd.Timestamp("2021-01-05").date()
    return b


def _cal_cfg(window: str):
    return OmegaConf.create(
        {"seed": 42, "datasets": {"max_instances_per_bag": 64, "bag_window": window}}
    )


def test_calendar_window_selects_by_date_not_tau() -> None:
    # rows on 2021-01-01 .. 01-06 (day i), tau 100..600: none inside the tau window [68, 98]
    obs = _obs({"p0": [100.0, 200.0, 300.0, 400.0, 500.0, 600.0]})
    fold = _fold(train=["b0"])
    ds = BagDataset(_cal_bags(), obs, fold, "train", _norm(), _cal_cfg("calendar"))
    sample = ds[0]
    assert len(sample.instances[0]) == 3  # 2021-01-03, 04, 05
    assert sorted(sample.instances[0].tau.tolist()) == [300.0, 400.0, 500.0]
    tau_ds = BagDataset(_cal_bags(), obs, fold, "train", _norm(), _cal_cfg("tau"))
    with pytest.raises(MissingDataError) as e:
        tau_ds[0]
    assert e.value.reason_code == "no_observations_in_window"  # the old behaviour is unchanged


def test_unknown_bag_window_raises() -> None:
    with pytest.raises(PactError) as e:
        BagDataset(
            _cal_bags(),
            _obs({"p0": [1.0]}),
            _fold(train=["b0"]),
            "train",
            _norm(),
            _cal_cfg("weekly"),
        )
    assert e.value.reason_code == "unknown_bag_window"


# --- include_met (OBS-052): district weather joins every instance as met tokens -------


def _met_world():
    sar = pd.DataFrame(_obs_rows("p0", [100.0, 200.0, 300.0, 400.0], "sar")).assign(
        district="A", season=2021
    )
    met_a = pd.DataFrame(
        _obs_rows("A__district_met", [10.0, 20.0, 30.0, 40.0, 50.0, 60.0], "met")
    ).assign(district="A", season=2021)
    met_b = pd.DataFrame(_obs_rows("B__district_met", [10.0, 20.0], "met")).assign(
        district="B", season=2021
    )
    met_b["obs_id"] = "b_" + met_b["obs_id"]
    obs = pd.concat([sar, met_a, met_b], ignore_index=True)
    b = _bags([("b0", ["p0"], 4)])
    b["district"], b["season"] = "A", 2021
    b["date_start"] = pd.Timestamp("2021-01-02").date()
    b["date_end"] = pd.Timestamp("2021-01-04").date()
    return b, obs


def _met_cfg(include: bool):
    return OmegaConf.create(
        {
            "seed": 42,
            "datasets": {
                "max_instances_per_bag": 64,
                "bag_window": "calendar",
                "include_met": include,
            },
        }
    )


def test_include_met_adds_the_districts_in_window_weather_tokens() -> None:
    bags, obs = _met_world()
    fold = _fold(train=["b0"])
    on = BagDataset(bags, obs, fold, "train", _norm(), _met_cfg(True))[0].instances[0]
    mods = on.modality.tolist()
    assert mods.count(0) == 3 and mods.count(2) == 3  # 3 SAR + 3 met (Jan 2-4); district B excluded
    off = BagDataset(bags, obs, fold, "train", _norm(), _met_cfg(False))[0].instances[0]
    assert off.modality.tolist() == [0, 0, 0]  # the default is the old parcel-only behaviour


def test_include_met_without_weather_for_the_district_raises() -> None:
    bags, obs = _met_world()
    obs = obs[obs["district"] != "A"].copy()  # drop district A's rows, keep a SAR-less frame...
    sar = pd.DataFrame(_obs_rows("p0", [100.0, 200.0, 300.0], "sar")).assign(
        district="A", season=2021
    )
    obs = pd.concat([sar, obs], ignore_index=True)  # ...then give p0 back its SAR but no A weather
    with pytest.raises(MissingDataError) as e:
        BagDataset(bags, obs, _fold(train=["b0"]), "train", _norm(), _met_cfg(True))[0]
    assert e.value.reason_code == "no_met_observations"
