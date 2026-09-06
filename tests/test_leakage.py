"""Cross-cutting leakage suite — T-056, ADR-0018. Always runs in CI.

One deliberately-violating fixture per documented leak; each test asserts the
project's guard catches it. ADR-0018: *a guard that never fails is not a
guard*, and Gate G4 (CRITICAL, no fallback) points here.

The five documented leaks (`docs/02-MODULES.md` M12 failure modes):
  1. a parcel appearing in two folds
  2. overlapping windows from one parcel-season split across folds
  3. peer neighbourhoods crossing a fold boundary  (C-08, the subtlest)
  4. the wheat mask / phenology fit once on all data instead of per fold
  5. pseudo-labels drawn from held-out districts or seasons

Per-guard unit depth lives in `tests/unit/splits/test_leakage.py` and
`tests/unit/{parcels,phenology}/`. This file is the single always-on
aggregation, one case per leak.
"""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import NamedTuple

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

from pact.core.exceptions import LeakageError, PactError
from pact.parcels.cropmask import fit_wheat_classifier
from pact.phenology.curvefit import fit_double_logistic
from pact.splits.leakage import (
    assert_neighbourhoods_within_fold,
    assert_no_group_split,
    assert_no_parcel_overlap,
    assert_pseudolabels_in_domain,
)
from pact.splits.regimes import Fold


def _fold(**overrides: object) -> Fold:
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
        created_at="2026-09-07T00:00:00+00:00",
        config_hash="cfg",
        data_hash="dat",
    )
    base.update(overrides)
    return Fold(**base)  # type: ignore[arg-type]


def _bags(rows: list[tuple[str, list[str]]]) -> pd.DataFrame:
    return pd.DataFrame({"bag_id": [r[0] for r in rows], "parcel_ids": [r[1] for r in rows]})


class _Nb(NamedTuple):
    neighbour_ids: list[str]


# --- leak 1: a parcel in two folds -----------------------------------


def test_leak_parcel_in_two_folds() -> None:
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
            ("b6", ["p9"]),  # p9 tested in fold 0 and fold 1
        ]
    )
    with pytest.raises(LeakageError, match="test set of both"):
        assert_no_parcel_overlap([f0, f1], bags)


# --- leak 2: overlapping windows split across a fold boundary --------


def test_leak_overlapping_windows_group_split() -> None:
    # b0 (train) and b3 (test) carry the same group_id — an overlapping
    # window from one parcel-season landed on both sides of the split.
    bad = _fold(group_assignment={"b0": "g0", "b1": "g0", "b2": "g1", "b3": "g0"})
    with pytest.raises(LeakageError, match="span the"):
        assert_no_group_split([bad])


# --- leak 3: peer neighbourhood crosses the fold boundary -----------


def test_leak_neighbourhood_crosses_fold() -> None:
    neigh = {"p3": _Nb(["p0", "p99"])}  # p99 is not a train-fold parcel
    with pytest.raises(LeakageError, match="outside the train fold"):
        assert_neighbourhoods_within_fold(neigh, _fold())


# --- leak 4: mask / phenology fit once on all data -----------------


def test_leak_mask_fit_on_all_data() -> None:
    # A labels frame with no `fold` column is "fit on everything". The mask
    # classifier refuses it — fold assignment is required, never defaulted.
    labels = gpd.GeoDataFrame(
        {"label": [1], "split": ["train"], "geometry": [Point(70.0, 20.0)]},
        crs="EPSG:4326",
    )
    with pytest.raises(PactError, match="fold") as exc:
        fit_wheat_classifier(Path("does-not-exist.tif"), labels, fold_id=0, cfg=None)
    assert exc.value.reason_code == "missing_fold_column"

    # Phenology limb: `fit_double_logistic` takes one 1-D series (t, ndvi, cfg)
    # — it has no parcel axis to pool over. If that changes, this trips.
    assert list(inspect.signature(fit_double_logistic).parameters) == ["t", "ndvi", "cfg"]


# --- leak 5: pseudo-labels from a held-out domain ------------------


def test_leak_pseudolabels_from_held_out_domain() -> None:
    pl = pd.DataFrame({"district": ["d0", "d2"], "season": [2020, 2020]})  # d2 is held out
    with pytest.raises(LeakageError, match="held-out"):
        assert_pseudolabels_in_domain(pl, _fold())


# --- Gate G4 tripwire: every guard above actually fired -------------


def test_every_documented_leak_has_a_failing_fixture() -> None:
    """A guard that never fails is not a guard (ADR-0018)."""
    guards = {
        "parcel_in_two_folds": lambda: assert_no_parcel_overlap(
            [_fold(fold_id=0), _fold(fold_id=1)],
            _bags([("b0", ["x"]), ("b1", ["x"]), ("b2", ["x"]), ("b3", ["x"])]),
        ),
        "group_split": lambda: assert_no_group_split(
            [_fold(group_assignment={"b0": "g0", "b1": "g0", "b2": "g1", "b3": "g0"})]
        ),
        "neighbourhood_crosses_fold": lambda: assert_neighbourhoods_within_fold(
            {"p3": _Nb(["p99"])}, _fold()
        ),
        "pseudolabels_out_of_domain": lambda: assert_pseudolabels_in_domain(
            pd.DataFrame({"district": ["d2"], "season": [2020]}), _fold()
        ),
    }
    for trip in guards.values():
        with pytest.raises(LeakageError):
            trip()
