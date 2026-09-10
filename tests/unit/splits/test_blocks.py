"""Unit tests for `pact.splits.blocks` — T-054 (M12, ADR-0018)."""

from __future__ import annotations

import pandas as pd
import pytest

from pact.core.exceptions import PactError
from pact.splits.blocks import group_overlapping_windows, spatial_blocks


def _bag(
    bag_id, group_id, *, season=2023, tau=(100.0, 300.0), parcels=("p0",), state="st", district="d0"
):
    return {
        "bag_id": bag_id,
        "record_id": bag_id.rsplit("_", 1)[0],
        "group_id": group_id,
        "state": state,
        "district": district,
        "season": season,
        "tau_start": tau[0],
        "tau_end": tau[1],
        "parcel_ids": list(parcels),
    }


# --- group_overlapping_windows ----------------------------------------


def test_cross_record_overlap_on_shared_parcel_merges_groups() -> None:
    bags = pd.DataFrame(
        [
            _bag("recA_0", "gA", tau=(100.0, 300.0), parcels=["p0", "p1"]),
            _bag("recB_0", "gB", tau=(250.0, 400.0), parcels=["p1", "p2"]),  # overlaps recA on p1
            _bag("recC_0", "gC", tau=(600.0, 800.0), parcels=["p9"]),  # isolated
        ]
    )
    g = group_overlapping_windows(bags)
    assert g["recA_0"] == g["recB_0"]
    assert g["recC_0"] != g["recA_0"]
    assert g["recA_0"] == "gA"  # lexicographically smallest member label


def test_no_merge_when_parcels_disjoint() -> None:
    bags = pd.DataFrame(
        [
            _bag("recA_0", "gA", tau=(100.0, 300.0), parcels=["p0"]),
            _bag("recB_0", "gB", tau=(100.0, 300.0), parcels=["p1"]),
        ]
    )
    g = group_overlapping_windows(bags)
    assert g["recA_0"] == "gA" and g["recB_0"] == "gB"


def test_no_merge_when_seasons_differ() -> None:
    # real parcel_ids embed the season, so a different-season bag never shares
    # a parcel_id — no merge, by the same "disjoint parcels" path.
    bags = pd.DataFrame(
        [
            _bag("recA_0", "gA", season=2022, parcels=["d0_2022_00001"]),
            _bag("recB_0", "gB", season=2023, parcels=["d0_2023_00001"]),
        ]
    )
    g = group_overlapping_windows(bags)
    assert g["recA_0"] != g["recB_0"]


def test_merge_on_shared_parcel_even_when_windows_disjoint() -> None:
    # district-level bags for two rust reports in the same district-season:
    # identical parcel set, non-overlapping [tau_start, tau_end]. A shared
    # parcel is leakage regardless of window, so they MUST merge (T-119).
    bags = pd.DataFrame(
        [
            _bag("recA_0", "gA", tau=(100.0, 200.0), parcels=["p0"]),
            _bag("recB_0", "gB", tau=(250.0, 400.0), parcels=["p0"]),
        ]
    )
    g = group_overlapping_windows(bags)
    assert g["recA_0"] == g["recB_0"] == "gA"


def test_existing_group_id_partition_is_preserved() -> None:
    # two bags build_bags already grouped (same group_id), non-overlapping
    bags = pd.DataFrame(
        [
            _bag("recA_0", "gA", tau=(100.0, 200.0), parcels=["p0"]),
            _bag("recA_1", "gA", tau=(500.0, 600.0), parcels=["p1"]),
        ]
    )
    g = group_overlapping_windows(bags)
    assert g["recA_0"] == g["recA_1"] == "gA"


def test_group_overlapping_windows_is_row_order_independent() -> None:
    bags = pd.DataFrame(
        [
            _bag("recA_0", "gA", tau=(100.0, 300.0), parcels=["p0", "p1"]),
            _bag("recB_0", "gB", tau=(250.0, 400.0), parcels=["p1"]),
            _bag("recC_0", "gC", tau=(600.0, 800.0), parcels=["p9"]),
        ]
    )
    a = group_overlapping_windows(bags).to_dict()
    b = group_overlapping_windows(bags.sample(frac=1, random_state=3)).to_dict()
    assert a == b


# Falsifiability for the shared-parcel union: `test_cross_record_overlap_on_
# shared_parcel_merges_groups` and `test_merge_on_shared_parcel_even_when_
# windows_disjoint` both fail if that union is removed or re-gated on a window.


# --- spatial_blocks --------------------------------------------------


def test_spatial_blocks_district_level_labels() -> None:
    bags = pd.DataFrame(
        [
            _bag("a_0", "gA", state="Haryana", district="Sirsa"),
            _bag("b_0", "gB", state="Punjab", district="Sirsa"),  # same district name, other state
        ]
    )
    s = spatial_blocks(bags)
    assert s["a_0"] == "Haryana:Sirsa"
    assert s["b_0"] == "Punjab:Sirsa"
    assert s.name == "block_id"


def test_spatial_blocks_state_level_labels() -> None:
    bags = pd.DataFrame(
        [
            _bag("a_0", "gA", state="Haryana", district="Sirsa"),
            _bag("b_0", "gB", state="Haryana", district="Ambala"),
        ]
    )
    s = spatial_blocks(bags, level="state")
    assert set(s) == {"Haryana"}


def test_spatial_blocks_rejects_unknown_level() -> None:
    bags = pd.DataFrame([_bag("a_0", "gA")])
    with pytest.raises(PactError, match="level"):
        spatial_blocks(bags, level="village")
