"""Unit tests for `pact.acquisition.inventory` — `build_inventory` (C-04)
and `filter_inventory`. No network (ADR-0024); `SceneMeta`s are built by
hand, not fetched.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd
from omegaconf import DictConfig
from shapely.geometry import box

from pact.acquisition.inventory import build_inventory, filter_inventory
from pact.acquisition.revisit import constellation_regime
from pact.acquisition.stac import SceneMeta
from pact.core.types import PassDirection

# C-04's column set, spelled out independently rather than imported from
# `inventory.py`'s own `_INVENTORY_COLUMNS` — importing it back would only
# assert the module matches itself, not that it matches the contract.
_CONTRACT_COLUMNS = {
    "scene_id",
    "platform",
    "sensor",
    "acquisition_time",
    "relative_orbit",
    "pass_direction",
    "mode",
    "polarizations",
    "tile_id",
    "cloud_cover_pct",
    "footprint",
    "constellation_regime",
    "download_status",
    "checksum",
    "quarantine_reason",
    "sar_status",
    "sar_output_path",
    "sar_quarantine_reason",
    "opt_status",
    "opt_output_path",
    "opt_quarantine_reason",
}
_AOI = box(75.7, 30.8, 75.9, 31.0)


def _sar_scene(
    scene_id: str = "s1-1",
    acquisition_time: datetime = datetime(2023, 1, 10, tzinfo=UTC),
    relative_orbit: int = 100,
    polarizations: tuple[str, ...] | None = ("VV", "VH"),
    pass_direction: PassDirection = PassDirection.ASCENDING,
) -> SceneMeta:
    return SceneMeta(
        scene_id=scene_id,
        platform="S1A",
        sensor="sar",
        acquisition_time=acquisition_time,
        relative_orbit=relative_orbit,
        pass_direction=pass_direction,
        mode="IW",
        polarizations=polarizations,
        tile_id=None,
        cloud_cover_pct=None,
        footprint=_AOI,
    )


def _optical_scene(
    scene_id: str = "s2-1",
    acquisition_time: datetime = datetime(2023, 1, 12, tzinfo=UTC),
    relative_orbit: int = 5,
    cloud_cover_pct: float | None = 10.0,
) -> SceneMeta:
    return SceneMeta(
        scene_id=scene_id,
        platform="S2A",
        sensor="optical",
        acquisition_time=acquisition_time,
        relative_orbit=relative_orbit,
        pass_direction=None,
        mode=None,
        polarizations=None,
        tile_id="43REQ",
        cloud_cover_pct=cloud_cover_pct,
        footprint=_AOI,
    )


def _cfg(**inventory_filter: object) -> DictConfig:
    return DictConfig({"data": {"inventory_filter": inventory_filter}})


# --- build_inventory ---------------------------------------------------------


def test_build_inventory_columns_match_contract() -> None:
    inv = build_inventory([_sar_scene(), _optical_scene()])
    assert set(inv.columns) == _CONTRACT_COLUMNS


def test_build_inventory_empty_list_returns_empty_contract_frame() -> None:
    inv = build_inventory([])
    assert len(inv) == 0
    assert set(inv.columns) == _CONTRACT_COLUMNS


def test_build_inventory_relative_orbit_never_dropped() -> None:
    inv = build_inventory([_sar_scene(relative_orbit=42), _optical_scene(relative_orbit=7)])
    assert "relative_orbit" in inv.columns
    assert set(inv["relative_orbit"]) == {42, 7}


def test_build_inventory_constellation_regime_derived_not_hand_set() -> None:
    early = datetime(2019, 6, 15, tzinfo=UTC)
    late = datetime(2023, 1, 1, tzinfo=UTC)
    inv = build_inventory([_sar_scene(scene_id="a", acquisition_time=early)])
    inv2 = build_inventory([_sar_scene(scene_id="b", acquisition_time=late)])
    assert inv.iloc[0]["constellation_regime"] == constellation_regime(early.date())
    assert inv2.iloc[0]["constellation_regime"] == constellation_regime(late.date())
    assert inv.iloc[0]["constellation_regime"] != inv2.iloc[0]["constellation_regime"]


def test_build_inventory_download_status_pending_checksum_and_quarantine_null() -> None:
    inv = build_inventory([_sar_scene()])
    row = inv.iloc[0]
    assert row["download_status"] == "pending"
    assert row["checksum"] is None
    assert row["quarantine_reason"] is None


def test_build_inventory_deduplicates_by_scene_id() -> None:
    inv = build_inventory([_sar_scene(scene_id="dup"), _sar_scene(scene_id="dup")])
    assert len(inv) == 1


def test_build_inventory_sar_only_fields_null_for_optical_and_vice_versa() -> None:
    inv = build_inventory([_sar_scene(), _optical_scene()])
    sar_row = inv[inv["sensor"] == "sar"].iloc[0]
    opt_row = inv[inv["sensor"] == "optical"].iloc[0]
    assert sar_row["tile_id"] is None
    assert pd.isna(sar_row["cloud_cover_pct"])  # pandas coerces a mixed None/float column to NaN
    assert opt_row["pass_direction"] is None
    assert opt_row["mode"] is None
    assert opt_row["polarizations"] is None
    assert sar_row["pass_direction"] == "asc"


# --- filter_inventory ---------------------------------------------------------


def test_filter_inventory_empty_input_returns_empty() -> None:
    inv = build_inventory([])
    assert len(filter_inventory(inv, _cfg())) == 0


def test_filter_inventory_no_filters_configured_is_noop() -> None:
    inv = build_inventory([_sar_scene(), _optical_scene()])
    out = filter_inventory(inv, _cfg())
    assert len(out) == len(inv)


def test_filter_inventory_relative_orbit_filter_keeps_column() -> None:
    inv = build_inventory(
        [_sar_scene(relative_orbit=42), _sar_scene(scene_id="s2", relative_orbit=99)]
    )
    out = filter_inventory(inv, _cfg(relative_orbits=[42]))
    assert list(out["relative_orbit"]) == [42]
    assert "relative_orbit" in out.columns  # never dropped, even when filtered on


def test_filter_inventory_mode_filter_applies_to_sar_rows_only() -> None:
    inv = build_inventory([_sar_scene(), _optical_scene()])
    out = filter_inventory(inv, _cfg(modes=["SM"]))  # SAR scene is "IW" -- excluded
    assert list(out["sensor"]) == ["optical"]  # optical row untouched by a SAR-only filter


def test_filter_inventory_polarization_filter_requires_subset_present() -> None:
    dual = _sar_scene(scene_id="dual", polarizations=("VV", "VH"))
    single = _sar_scene(scene_id="single", polarizations=("VV",))
    inv = build_inventory([dual, single])
    out = filter_inventory(inv, _cfg(polarizations=["VV", "VH"]))
    assert list(out["scene_id"]) == ["dual"]


def test_filter_inventory_pass_direction_filter_applies_to_sar_rows_only() -> None:
    # OBS-029 / G5: ascending-only restriction in place of the terrain-
    # flattening geometry fix.
    ascending = _sar_scene(scene_id="asc", pass_direction=PassDirection.ASCENDING)
    descending = _sar_scene(scene_id="desc", pass_direction=PassDirection.DESCENDING)
    inv = build_inventory([ascending, descending, _optical_scene()])
    out = filter_inventory(inv, _cfg(pass_directions=["asc"]))
    assert set(out["scene_id"]) == {"asc", "s2-1"}  # descending SAR dropped, optical untouched


def test_filter_inventory_cloud_cover_filter_applies_to_optical_rows_only() -> None:
    inv = build_inventory([_sar_scene(), _optical_scene(cloud_cover_pct=50.0)])
    out = filter_inventory(inv, _cfg(max_cloud_cover_pct=10.0))
    assert list(out["sensor"]) == ["sar"]  # SAR row untouched; cloudy optical row dropped


def test_filter_inventory_missing_cloud_data_excluded_when_threshold_set() -> None:
    inv = build_inventory([_optical_scene(cloud_cover_pct=None)])
    out = filter_inventory(inv, _cfg(max_cloud_cover_pct=10.0))
    assert len(out) == 0  # unknown quality is not assumed acceptable, not silently kept
