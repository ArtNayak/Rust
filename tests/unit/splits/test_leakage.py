"""Unit tests for `pact.splits.leakage` — T-055 (M12, ADR-0018).

DoD: every guard fails on its own deliberately violating fixture. Each
guard here has a clean case (returns None) and a violating case
(`pytest.raises(LeakageError)`).
"""

from __future__ import annotations

from typing import NamedTuple

import pandas as pd
import pytest

from pact.core.exceptions import LeakageError
from pact.splits.leakage import (
    AuditReport,
    assert_neighbourhoods_within_fold,
    assert_no_group_split,
    assert_no_parcel_overlap,
    assert_pseudolabels_in_domain,
    leakage_audit,
)
from pact.splits.regimes import Fold


def _fold(**overrides) -> Fold:
    base = dict(
        regime="r4_spatiotemporal",
        fold_id=0,
        seed=42,
        train_bag_ids=["b0", "b1"],
        val_bag_ids=["b2"],
        test_bag_ids=["b3"],
        train_districts=["d0", "d1"],
        test_districts=["d2"],
        train_seasons=[2020, 2021],
        test_seasons=[2022],
        train_parcel_ids=["p0", "p1", "p2"],
        group_assignment={"b0": "g0", "b1": "g0", "b2": "g1", "b3": "g2"},
        created_at="2026-09-06T00:00:00+00:00",
        config_hash="cfg",
        data_hash="dat",
    )
    base.update(overrides)
    return Fold(**base)


def _bags(rows: list[tuple[str, list[str]]]) -> pd.DataFrame:
    return pd.DataFrame({"bag_id": [r[0] for r in rows], "parcel_ids": [r[1] for r in rows]})


class _Nb(NamedTuple):
    neighbour_ids: list[str]


# --- assert_no_group_split ------------------------------------------


def test_no_group_split_clean() -> None:
    assert assert_no_group_split([_fold()]) is None


def test_no_group_split_raises_when_group_spans_train_and_test() -> None:
    bad = _fold(group_assignment={"b0": "g0", "b1": "g0", "b2": "g1", "b3": "g0"})
    with pytest.raises(LeakageError, match="span the"):
        assert_no_group_split([bad])


def test_no_group_split_raises_when_group_tested_in_two_folds() -> None:
    f0 = _fold(
        fold_id=0,
        test_bag_ids=["b3"],
        group_assignment={"b0": "g0", "b1": "g0", "b2": "g1", "b3": "gX"},
    )
    f1 = _fold(
        fold_id=1,
        train_bag_ids=["b4"],
        val_bag_ids=["b5"],
        test_bag_ids=["b6"],
        group_assignment={"b4": "g4", "b5": "g5", "b6": "gX"},
    )
    with pytest.raises(LeakageError, match="tested in both"):
        assert_no_group_split([f0, f1])


# --- assert_no_parcel_overlap --------------------------------------


def test_no_parcel_overlap_clean() -> None:
    bags = _bags([("b0", ["p0"]), ("b1", ["p1"]), ("b2", ["p2"]), ("b3", ["p3"])])
    assert assert_no_parcel_overlap([_fold()], bags) is None


def test_no_parcel_overlap_raises_within_fold() -> None:
    # b3 (test) and b0 (train) share p0
    bags = _bags([("b0", ["p0"]), ("b1", ["p1"]), ("b2", ["p2"]), ("b3", ["p0"])])
    with pytest.raises(LeakageError, match="both train and test"):
        assert_no_parcel_overlap([_fold()], bags)


def test_no_parcel_overlap_raises_across_folds() -> None:
    f0 = _fold(fold_id=0, test_bag_ids=["b3"])
    f1 = _fold(
        fold_id=1,
        train_bag_ids=["b4"],
        val_bag_ids=["b5"],
        test_bag_ids=["b6"],
        group_assignment={"b4": "g4", "b5": "g5", "b6": "g6"},
    )
    bags = _bags(
        [
            ("b0", ["p0"]),
            ("b1", ["p1"]),
            ("b2", ["p2"]),
            ("b3", ["p9"]),
            ("b4", ["p4"]),
            ("b5", ["p5"]),
            ("b6", ["p9"]),
        ]  # p9 tested in fold 0 and fold 1
    )
    with pytest.raises(LeakageError, match="test set of both"):
        assert_no_parcel_overlap([f0, f1], bags)


# --- assert_neighbourhoods_within_fold ----------------------------


def test_neighbourhoods_within_fold_clean() -> None:
    neigh = {"p3": _Nb(["p0", "p1"]), "p4": _Nb(["p2"])}
    assert assert_neighbourhoods_within_fold(neigh, _fold()) is None


def test_neighbourhoods_within_fold_raises_on_test_peer() -> None:
    neigh = {"p3": _Nb(["p0", "p99"])}  # p99 not in train_parcel_ids
    with pytest.raises(LeakageError, match="outside the train fold"):
        assert_neighbourhoods_within_fold(neigh, _fold())


# --- assert_pseudolabels_in_domain -------------------------------


def test_pseudolabels_in_domain_clean() -> None:
    pl = pd.DataFrame({"district": ["d0", "d1"], "season": [2020, 2021]})
    assert assert_pseudolabels_in_domain(pl, _fold()) is None


def test_pseudolabels_in_domain_raises_on_held_out_district() -> None:
    pl = pd.DataFrame({"district": ["d0", "d2"], "season": [2020, 2020]})  # d2 is test
    with pytest.raises(LeakageError, match="held-out"):
        assert_pseudolabels_in_domain(pl, _fold())


def test_pseudolabels_in_domain_raises_on_held_out_season() -> None:
    pl = pd.DataFrame({"district": ["d0"], "season": [2022]})  # 2022 is test
    with pytest.raises(LeakageError, match="held-out"):
        assert_pseudolabels_in_domain(pl, _fold())


def test_pseudolabels_in_domain_raises_when_columns_missing() -> None:
    with pytest.raises(LeakageError, match="missing column"):
        assert_pseudolabels_in_domain(pd.DataFrame({"foo": [1]}), _fold())


# --- leakage_audit -----------------------------------------------


def test_leakage_audit_all_pass() -> None:
    bags = _bags([("b0", ["p0"]), ("b1", ["p1"]), ("b2", ["p2"]), ("b3", ["p3"])])
    report = leakage_audit(
        _fold(),
        {
            "folds": [_fold()],
            "bags": bags,
            "neighbourhoods": {"p3": _Nb(["p0"])},
            "pseudolabels": pd.DataFrame({"district": ["d0"], "season": [2020]}),
        },
    )
    assert isinstance(report, AuditReport)
    assert report.passed is True
    assert set(report.checks) == {
        "group_split",
        "parcel_overlap",
        "neighbourhoods_within_fold",
        "pseudolabels_in_domain",
    }
    assert all(v == "pass" for v in report.checks.values())


def test_leakage_audit_flags_one_poisoned_artifact() -> None:
    report = leakage_audit(
        _fold(),
        {"folds": [_fold()], "neighbourhoods": {"p3": _Nb(["p0", "p99"])}},
    )
    assert report.passed is False
    assert report.checks["group_split"] == "pass"
    assert "outside the train fold" in report.checks["neighbourhoods_within_fold"]


def test_leakage_audit_runs_group_check_with_no_artifacts() -> None:
    report = leakage_audit(_fold(), {})
    assert report.checks == {"group_split": "pass"}
    assert report.passed is True
