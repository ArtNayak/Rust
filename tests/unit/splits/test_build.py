"""Unit tests for `pact.splits.build` — T-118 (M12, closes OBS-032).

Synthetic fixtures only — this proves the **orchestration wiring**, not Gate
G4. The real end-to-end pass (T-117's slice-1 bags) produces the actual G4
evidence.
"""

from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from omegaconf import OmegaConf
from shapely.geometry import Point

from pact.core.exceptions import PactError
from pact.core.paths import Paths
from pact.core.types import SplitRegime
from pact.splits.build import build_all_splits, load_fold_overlay, merge_fold_overlay
from pact.splits.normalize import NORMALIZED_FEATURES

_COVERED = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})
_DISTRICTS = ("d0", "d1", "d2", "d3")
_SEASONS = (2020, 2021)


def _cfg():
    return OmegaConf.create(
        {
            "seed": 42,
            "splits": {
                "n_folds": 2,
                "val_fraction": 0.2,
                "exclude_district_seasons": [],
                "r5_train_regions": ["d0", "d1"],
                "r5_test_regions": [],  # no hills subset yet — R5 is not buildable
                "normalize": {"method": "robust"},
            },
        }
    )


def _bags() -> pd.DataFrame:
    rows = []
    for d in _DISTRICTS:
        for s in _SEASONS:
            for j in range(2):
                bid = f"{d}_{s}_{j}"
                rows.append(
                    {
                        "bag_id": bid,
                        "district": d,
                        "season": s,
                        "is_positive": j == 0,
                        "label_severity": 3 if j == 0 else 0,
                        "tau_start": 100.0,
                        "tau_end": 400.0,
                        "parcel_ids": [f"{bid}_p0", f"{bid}_p1"],
                        "group_id": f"{d}_{s}_{j // 2}",
                        "prevalence_stratum": "high" if j == 0 else "low",
                        "has_fallback_anchor": False,
                    }
                )
    return pd.DataFrame(rows)


def _parcels(bags: pd.DataFrame) -> gpd.GeoDataFrame:
    rng = np.random.default_rng(0)
    rows = []
    for _, b in bags.iterrows():
        for k, pid in enumerate(b["parcel_ids"]):
            lon, lat = 75.0 + rng.uniform(0, 0.05), 15.0 + rng.uniform(0, 0.05)
            rows.append(
                {
                    "parcel_id": pid,
                    "district": b["district"],
                    "season": b["season"],
                    "centroid_lon": lon,
                    "centroid_lat": lat,
                    "sowing_date_est": pd.Timestamp(f"{b['season']}-11-{10 + k:02d}"),
                    "geometry": Point(lon, lat),
                }
            )
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def _obs(bags: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    rows = []
    for _, b in bags.iterrows():
        for pid in b["parcel_ids"]:
            for modality in ("opt", "sar", "met"):
                for t in (150.0, 300.0):
                    r = {
                        "obs_id": f"{pid}_{modality}_{int(t)}",
                        "parcel_id": pid,
                        "modality": modality,
                        "tau_gdd": t,
                    }
                    for c in _COVERED:
                        r[c] = float(rng.normal(0.4, 0.1))
                    rows.append(r)
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("build")
    bags, cfg = _bags(), _cfg()
    parcels, obs = _parcels(bags), _obs(bags)
    paths = Paths(
        raw=tmp_path / "raw",
        interim=tmp_path / "i",
        processed=tmp_path / "p",
        featurestore=tmp_path / "f",
        quarantine=tmp_path / "q",
        outputs=tmp_path / "o",
        runs=tmp_path / "r",
    )
    results = build_all_splits(bags, obs, parcels, cfg, paths)
    return results, paths, obs


def test_all_regimes_attempted_r5_not_buildable(built):
    results, _, _ = built
    assert set(results) == {r.value for r in SplitRegime}
    for r in ("r1_random", "r2_spatial", "r3_temporal", "r4_spatiotemporal"):
        assert results[r], f"{r} should have produced folds"
    assert results["r5_hardtransfer"] == []  # r5_test_regions empty → recorded, not fatal


def test_every_fold_has_a_distinct_normalizer(built):
    results, paths, _ = built
    for regime, reports in results.items():
        for rep in reports:
            p = paths.processed / "splits" / regime / f"fold_{rep.fold_id}" / "normalizer.json"
            assert p.exists()
    r2 = results["r2_spatial"]
    j0 = json.loads(
        (
            paths.processed / "splits" / "r2_spatial" / f"fold_{r2[0].fold_id}" / "normalizer.json"
        ).read_text()
    )
    j1 = json.loads(
        (
            paths.processed / "splits" / "r2_spatial" / f"fold_{r2[1].fold_id}" / "normalizer.json"
        ).read_text()
    )
    assert j0["center"] != j1["center"]  # different train slices → different stats


def test_overlay_written_with_all_obs_and_resid_cols(built):
    results, paths, obs = built
    for rep in results["r2_spatial"]:
        ov = load_fold_overlay("r2_spatial", rep.fold_id, paths)
        assert set(ov["obs_id"]) == set(obs["obs_id"])
        assert {
            "peer_resid_ndvi",
            "peer_resid_ndre",
            "peer_resid_gamma0_vv_db",
            "peer_resid_gamma0_vh_db",
        } <= set(ov.columns)


def test_leakage_audit_passes_every_fold(built):
    results, paths, _ = built
    for regime, reports in results.items():
        for rep in reports:
            assert rep.passed, f"{regime} fold {rep.fold_id}: {rep.checks}"
    audit = json.loads(
        (paths.processed / "splits" / "r4_spatiotemporal" / "leakage_audit.json").read_text()
    )
    assert all(r["passed"] for r in audit)


def test_merge_fold_overlay_total_or_raises(built):
    _, paths, obs = built
    ov = load_fold_overlay("r2_spatial", 0, paths)
    merged = merge_fold_overlay(obs, ov)
    assert len(merged) == len(obs)
    assert merged["peer_resid_ndvi"].notna().any()

    with pytest.raises(PactError, match="overlay_obs_mismatch|obs_id sets differ"):
        merge_fold_overlay(obs, ov.iloc[1:])  # one base row with no overlay

    stray = pd.concat([ov, ov.iloc[[0]].assign(obs_id="ghost")], ignore_index=True)
    with pytest.raises(PactError, match="overlay_obs_mismatch|obs_id sets differ"):
        merge_fold_overlay(obs, stray)
