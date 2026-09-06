"""Unit tests for `pact.splits.regimes` — T-053 (M12, ADR-0018)."""

from __future__ import annotations

import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import PactError
from pact.core.paths import Paths
from pact.core.types import SplitRegime
from pact.splits.regimes import Fold, load_folds, make_splits, write_folds


def _cfg(**splits):
    base = {
        "n_folds": 5,
        "val_fraction": 0.15,
        "exclude_district_seasons": [],
        "r5_train_regions": ["d0", "d1"],
        "r5_test_regions": ["d2", "d3"],
    }
    base.update(splits)
    return OmegaConf.create({"seed": 42, "splits": base})


def _bags(districts=("d0", "d1", "d2", "d3"), seasons=(2020, 2021, 2022), per=3, groups_of=2):
    """A C-02-shaped bag frame: `per` bags per (district, season), grouped in
    pairs so a real group_id spans >1 bag (exercises the no-group-split rule)."""
    rows = []
    for d in districts:
        for s in seasons:
            for j in range(per):
                bid = f"{d}_{s}_{j}"
                rows.append(
                    {
                        "bag_id": bid,
                        "record_id": f"{d}_{s}_{j // groups_of}",
                        "state": "st",
                        "district": d,
                        "season": s,
                        "tau_start": 100.0,
                        "tau_end": 300.0,
                        "date_start": pd.Timestamp(f"{s}-12-01"),
                        "date_end": pd.Timestamp(f"{s + 1}-02-01"),
                        "label_severity": 3 if j == 0 else 0,
                        "label_binary": j == 0,
                        "is_positive": j == 0,
                        "negative_pool": None if j == 0 else "matched",
                        "n_instances": 2,
                        "parcel_ids": [f"{bid}_p0", f"{bid}_p1"],
                        "group_id": f"{d}_{s}_{j // groups_of}",
                        "prevalence_stratum": "high" if j == 0 else "low",
                        "has_fallback_anchor": False,
                    }
                )
    return pd.DataFrame(rows)


def _no_created_at(fold: Fold) -> dict:
    d = fold.to_dict()
    d.pop("created_at")
    return d


# --- determinism ---------------------------------------------------------


@pytest.mark.parametrize("regime", list(SplitRegime))
def test_make_splits_deterministic(regime) -> None:
    bags, cfg = _bags(), _cfg()
    a = make_splits(bags, regime, cfg)
    b = make_splits(bags.sample(frac=1, random_state=1), regime, cfg)  # row order must not matter
    assert [_no_created_at(f) for f in a] == [_no_created_at(f) for f in b]
    assert a[0].data_hash == b[0].data_hash


# --- per-regime invariants (C-07 / ADR-0018) ---------------------------


def test_r4_test_folds_share_no_district_and_no_season_with_train() -> None:
    folds = make_splits(_bags(), SplitRegime.R4, _cfg())
    assert folds
    for f in folds:
        assert not (set(f.train_districts) & set(f.test_districts))
        assert not (set(f.train_seasons) & set(f.test_seasons))


def test_r5_train_and_test_regions_are_disjoint() -> None:
    folds = make_splits(_bags(), SplitRegime.R5, _cfg())
    assert folds
    for f in folds:
        assert set(f.train_districts) == {"d0", "d1"}
        assert set(f.test_districts) == {"d2", "d3"}
        assert not (set(f.train_districts) & set(f.test_districts))


def test_r5_raises_when_test_regions_empty() -> None:
    with pytest.raises(PactError, match="disjoint"):
        make_splits(_bags(), SplitRegime.R5, _cfg(r5_test_regions=[]))


def test_no_group_is_split_across_train_val_test() -> None:
    for regime in SplitRegime:
        for f in make_splits(_bags(), regime, _cfg()):
            g = f.group_assignment
            tr = {g[b] for b in f.train_bag_ids}
            va = {g[b] for b in f.val_bag_ids}
            te = {g[b] for b in f.test_bag_ids}
            assert not (tr & va) and not (tr & te) and not (va & te), (regime, f.fold_id)


def test_no_parcel_in_two_of_train_val_test() -> None:
    bags = _bags()
    by_id = bags.set_index("bag_id")["parcel_ids"].to_dict()
    for regime in SplitRegime:
        for f in make_splits(bags, regime, _cfg()):
            sets = []
            for ids in (f.train_bag_ids, f.val_bag_ids, f.test_bag_ids):
                s = set()
                for b in ids:
                    s.update(by_id[b])
                sets.append(s)
            assert not (sets[0] & sets[1]) and not (sets[0] & sets[2]) and not (sets[1] & sets[2])


# --- district-season exclusion ---------------------------------------


def test_excluded_district_season_absent_from_every_fold() -> None:
    bags = _bags()
    cfg = _cfg(exclude_district_seasons=[["d1", 2021]])
    for regime in SplitRegime:
        for f in make_splits(bags, regime, cfg):
            for bset in (f.train_bag_ids, f.val_bag_ids, f.test_bag_ids):
                assert not any(b.startswith("d1_2021_") for b in bset), (regime, f.fold_id)


def test_all_bags_excluded_returns_empty_list() -> None:
    bags = _bags(districts=("d0",), seasons=(2020,))
    cfg = _cfg(exclude_district_seasons=[["d0", 2020]])
    assert make_splits(bags, SplitRegime.R1, cfg) == []


# --- too-small data raises, never silently degenerate -----------------


def test_r2_raises_with_one_district() -> None:
    with pytest.raises(PactError, match="districts"):
        make_splits(_bags(districts=("d0",)), SplitRegime.R2, _cfg())


def test_r3_raises_with_one_season() -> None:
    with pytest.raises(PactError, match="seasons"):
        make_splits(_bags(seasons=(2020,)), SplitRegime.R3, _cfg())


# --- C-07 disk round-trip -------------------------------------------


def test_write_and_load_folds_round_trip(tmp_path) -> None:
    paths = Paths(
        raw=tmp_path / "raw",
        interim=tmp_path / "interim",
        processed=tmp_path / "processed",
        featurestore=tmp_path / "fs",
        quarantine=tmp_path / "q",
        outputs=tmp_path / "out",
        runs=tmp_path / "runs",
    )
    folds = make_splits(_bags(), SplitRegime.R4, _cfg())
    written = write_folds(folds, paths)
    assert len(written) == len(folds)
    assert load_folds(SplitRegime.R4, paths) == folds

    # a later, shorter run must not leave orphan fold files behind
    write_folds(folds[:1], paths)
    assert len(load_folds(SplitRegime.R4, paths)) == 1


# --- T-054: overlapping windows consolidated before splitting ---------


def test_cross_record_overlapping_windows_never_split_across_folds() -> None:
    """Two bags, different record_id/group_id, overlapping window on a shared
    parcel-season -> make_splits must keep them in one group in every regime,
    never across a train/val/test boundary (ADR-0018 control 2)."""
    bags = _bags()
    # forge an overlap: bag d0_2020_2 now shares a parcel + window with
    # d0_2020_0 (season 2020, tau 100-300) but keeps its own group_id
    bags.loc[bags["bag_id"] == "d0_2020_2", "parcel_ids"] = pd.Series(
        [["d0_2020_0_p0"]], index=bags.index[bags["bag_id"] == "d0_2020_2"]
    )
    for regime in SplitRegime:
        for f in make_splits(bags, regime, _cfg()):
            g = f.group_assignment
            if "d0_2020_0" in g and "d0_2020_2" in g:
                assert g["d0_2020_0"] == g["d0_2020_2"], (regime, f.fold_id)
            for a, b in (
                (f.train_bag_ids, f.test_bag_ids),
                (f.train_bag_ids, f.val_bag_ids),
                (f.val_bag_ids, f.test_bag_ids),
            ):
                assert not ({"d0_2020_0"} & set(a) and {"d0_2020_2"} & set(b))
                assert not ({"d0_2020_2"} & set(a) and {"d0_2020_0"} & set(b))
