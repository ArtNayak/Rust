"""Unit tests for `pact.groundtruth.bags` — T-020.

Records/parcels are small synthetic squares in EPSG:4326 (never a live
download), same style as `test_negatives.py`'s locally-built fixtures.
Records default to district "D1" so multi-record tests that aren't
exercising the spatial-intersection or same-district-overlap logic can use
distinct districts to isolate each record's candidate parcels without
juggling geometry.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import geopandas as gpd
import pandas as pd
from omegaconf import OmegaConf
from shapely.geometry import Polygon

from pact.groundtruth.bags import build_bags, label_budget_report

_CONTRACT_BAG_COLUMNS = {
    "bag_id",
    "record_id",
    "state",
    "district",
    "season",
    "tau_start",
    "tau_end",
    "date_start",
    "date_end",
    "label_severity",
    "label_binary",
    "is_positive",
    "scope_inferred",
    "negative_pool",
    "n_instances",
    "parcel_ids",
    "group_id",
    "prevalence_stratum",
    "has_fallback_anchor",
}

_RECORD_COLUMNS = [
    "record_id",
    "state",
    "district",
    "season",
    "rust_type",
    "severity_level",
    "valid_from",
    "valid_to",
    "negative_pool",
    "geometry",
]
_PARCEL_COLUMNS = ["parcel_id", "state", "district", "season", "geometry"]


def _square(cx: float, cy: float, half: float = 1.0) -> Polygon:
    return Polygon(
        [
            (cx - half, cy - half),
            (cx + half, cy - half),
            (cx + half, cy + half),
            (cx - half, cy + half),
        ]
    )


def _record(record_id: str, **kw: Any) -> dict[str, Any]:
    row = {
        "record_id": record_id,
        "state": "Punjab",
        "district": "D1",
        "season": 2023,
        "rust_type": "yellow",
        "severity_level": 3,
        "valid_from": date(2023, 12, 1),
        "valid_to": date(2023, 12, 15),
        "negative_pool": None,
        "geometry": _square(0, 0, 1.0),
    }
    row.update(kw)
    return row


def _records_gdf(rows: list[dict[str, Any]], crs: str = "EPSG:4326") -> gpd.GeoDataFrame:
    if not rows:
        return gpd.GeoDataFrame(columns=_RECORD_COLUMNS, geometry="geometry", crs=crs)
    return gpd.GeoDataFrame(pd.DataFrame(rows), geometry="geometry", crs=crs)


def _parcel(parcel_id: str, **kw: Any) -> dict[str, Any]:
    row = {
        "parcel_id": parcel_id,
        "state": "Punjab",
        "district": "D1",
        "season": 2023,
        "geometry": _square(0, 0, 0.1),
    }
    row.update(kw)
    return row


def _parcels_gdf(rows: list[dict[str, Any]], crs: str = "EPSG:4326") -> gpd.GeoDataFrame:
    if not rows:
        return gpd.GeoDataFrame(columns=_PARCEL_COLUMNS, geometry="geometry", crs=crs)
    return gpd.GeoDataFrame(pd.DataFrame(rows), geometry="geometry", crs=crs)


def _cfg() -> Any:
    return OmegaConf.create({})


def _by_record(bags: pd.DataFrame) -> dict[str, dict[str, Any]]:
    return {r["record_id"]: r for r in bags.to_dict("records")}


# --- build_bags: spatial intersection ---------------------------------------------


def test_build_bags_assigns_intersecting_parcels_only() -> None:
    records = _records_gdf([_record("rec1", geometry=_square(0, 0, 1.0))])
    parcels = _parcels_gdf(
        [
            _parcel("p_in", geometry=_square(0, 0, 0.1)),
            _parcel("p_out", geometry=_square(50, 50, 0.1)),
        ]
    )
    bags = build_bags(records, parcels, _cfg())
    assert len(bags) == 1
    assert bags.iloc[0]["parcel_ids"] == ["p_in"]


def test_build_bags_record_with_no_intersecting_parcels_excluded() -> None:
    records = _records_gdf([_record("rec1", geometry=_square(0, 0, 0.1))])
    parcels = _parcels_gdf([_parcel("p1", geometry=_square(50, 50, 0.1))])
    bags = build_bags(records, parcels, _cfg())
    assert len(bags) == 0


def test_build_bags_reprojects_mismatched_parcel_crs() -> None:
    # Same real-world location, built once in EPSG:4326 then reprojected to
    # UTM43N -- must still intersect after build_bags reprojects it back.
    records = _records_gdf([_record("rec1", geometry=_square(0, 0, 1.0))])
    parcel_wgs84 = _parcels_gdf([_parcel("p1", geometry=_square(0, 0, 0.1))])
    parcel_utm = parcel_wgs84.to_crs("EPSG:32643")
    bags = build_bags(records, parcel_utm, _cfg())
    assert len(bags) == 1
    assert bags.iloc[0]["parcel_ids"] == ["p1"]


# --- build_bags: no-parcel-reuse invariant (C-02) ----------------------------------


def test_build_bags_no_parcel_reused_across_overlapping_windows_same_season() -> None:
    # rec1's polygon covers only p_shared. rec2's (larger) polygon covers
    # both p_shared and p_only2. Windows overlap (both December, same
    # season) -- p_shared must go to whichever record is processed first
    # (record_id order: rec1), never both.
    rec1 = _record(
        "rec1",
        geometry=_square(0, 0, 1.0),
        valid_from=date(2023, 12, 1),
        valid_to=date(2023, 12, 15),
    )
    rec2 = _record(
        "rec2",
        geometry=_square(0.5, 0, 1.5),
        valid_from=date(2023, 12, 10),
        valid_to=date(2023, 12, 20),
    )
    records = _records_gdf([rec1, rec2])
    parcels = _parcels_gdf(
        [
            _parcel("p_shared", geometry=_square(0, 0, 0.1)),
            _parcel("p_only2", geometry=_square(1.5, 0, 0.1)),
        ]
    )
    bags = build_bags(records, parcels, _cfg())
    by_record = _by_record(bags)
    assert by_record["rec1"]["parcel_ids"] == ["p_shared"]
    assert by_record["rec2"]["parcel_ids"] == ["p_only2"]  # p_shared already claimed


def test_build_bags_non_overlapping_windows_same_season_can_share_a_parcel() -> None:
    # Same parcel, same season, but the two reporting windows don't
    # overlap -- both may legitimately claim it.
    rec1 = _record("rec1", valid_from=date(2023, 11, 1), valid_to=date(2023, 11, 10))
    rec2 = _record("rec2", valid_from=date(2024, 2, 1), valid_to=date(2024, 2, 10))
    records = _records_gdf([rec1, rec2])
    parcels = _parcels_gdf([_parcel("p1")])
    bags = build_bags(records, parcels, _cfg())
    by_record = _by_record(bags)
    assert by_record["rec1"]["parcel_ids"] == ["p1"]
    assert by_record["rec2"]["parcel_ids"] == ["p1"]


# --- build_bags: negative pool / label columns -------------------------------------


def test_build_bags_excludes_untagged_negatives() -> None:
    records = _records_gdf(
        [_record("rec1", rust_type="none", severity_level=0, negative_pool=None)]
    )
    parcels = _parcels_gdf([_parcel("p1")])
    bags = build_bags(records, parcels, _cfg())
    assert len(bags) == 0


def test_build_bags_negative_pool_null_for_positives_set_for_negatives() -> None:
    records = _records_gdf(
        [
            _record(
                "rec1", district="D1", rust_type="yellow", severity_level=3, negative_pool=None
            ),
            _record(
                "rec2", district="D2", rust_type="none", severity_level=0, negative_pool="matched"
            ),
        ]
    )
    parcels = _parcels_gdf([_parcel("p1", district="D1"), _parcel("p2", district="D2")])
    bags = build_bags(records, parcels, _cfg())
    by_record = _by_record(bags)
    assert pd.isna(by_record["rec1"]["negative_pool"])
    assert by_record["rec2"]["negative_pool"] == "matched"
    assert by_record["rec1"]["is_positive"] is True
    assert by_record["rec2"]["is_positive"] is False


def test_build_bags_severity_and_binary_label_columns() -> None:
    records = _records_gdf(
        [
            _record("rec1", district="D1", severity_level=3),
            _record("rec2", district="D2", severity_level=1),
        ]
    )
    parcels = _parcels_gdf([_parcel("p1", district="D1"), _parcel("p2", district="D2")])
    bags = build_bags(records, parcels, _cfg())
    by_record = _by_record(bags)
    assert by_record["rec1"]["label_binary"] is True  # severity 3 -- moderate+
    assert by_record["rec2"]["label_binary"] is False  # severity 1


# --- build_bags: contract shape -----------------------------------------------------


def test_build_bags_columns_match_contract() -> None:
    records = _records_gdf([_record("rec1")])
    parcels = _parcels_gdf([_parcel("p1")])
    bags = build_bags(records, parcels, _cfg())
    assert set(bags.columns) == _CONTRACT_BAG_COLUMNS
    assert (bags["n_instances"] == bags["parcel_ids"].apply(len)).all()
    assert (bags["label_binary"] == (bags["label_severity"] >= 3)).all()


def test_build_bags_empty_records_returns_empty_frame_with_contract_columns() -> None:
    records = _records_gdf([])
    parcels = _parcels_gdf([_parcel("p1")])
    bags = build_bags(records, parcels, _cfg())
    assert len(bags) == 0
    assert set(bags.columns) == _CONTRACT_BAG_COLUMNS


# --- label_budget_report -------------------------------------------------------------


def test_label_budget_report_counts_by_severity_season_district_pool() -> None:
    bags = pd.DataFrame(
        [
            {
                "season": 2023,
                "district": "D1",
                "label_severity": 3,
                "label_binary": True,
                "is_positive": True,
                "negative_pool": None,
            },
            {
                "season": 2023,
                "district": "D1",
                "label_severity": 0,
                "label_binary": False,
                "is_positive": False,
                "negative_pool": "matched",
            },
            {
                "season": 2024,
                "district": "D2",
                "label_severity": 4,
                "label_binary": True,
                "is_positive": True,
                "negative_pool": None,
            },
        ]
    )
    report = label_budget_report(bags)
    assert report["n_bags"] == 3
    assert report["n_is_positive"] == 2
    assert report["n_is_negative"] == 1
    assert report["n_label_binary_positive"] == 2
    assert report["n_label_binary_negative"] == 1
    assert report["by_severity"] == {3: 1, 0: 1, 4: 1}
    assert report["by_season"] == {2023: 2, 2024: 1}
    assert report["by_district"] == {"D1": 2, "D2": 1}
    assert report["by_negative_pool"] == {"matched": 1}


def test_label_budget_report_splits_is_positive_from_label_binary() -> None:
    # severity 2 (LOW) = real rust (is_positive) but below MODERATE+ (label_binary).
    bags = pd.DataFrame(
        {
            "season": [2021, 2021],
            "district": ["D1", "D1"],
            "label_severity": [2, 0],
            "label_binary": [False, False],
            "is_positive": [True, False],
            "negative_pool": [None, "relaxed"],
        }
    )
    report = label_budget_report(bags)
    assert (report["n_is_positive"], report["n_label_binary_positive"]) == (1, 0)
    assert (report["n_is_negative"], report["n_label_binary_negative"]) == (1, 2)


def test_label_budget_report_empty_bags() -> None:
    bags = pd.DataFrame(
        columns=[
            "season",
            "district",
            "label_severity",
            "label_binary",
            "is_positive",
            "negative_pool",
        ]
    )
    report = label_budget_report(bags)
    assert report["n_bags"] == 0
    assert report["by_severity"] == {}
    assert report["by_negative_pool"] == {}


def test_build_bags_passes_scope_inferred_through_and_defaults_to_none() -> None:
    records = _records_gdf(
        [
            _record("neg", rust_type="none", severity_level=0, negative_pool="relaxed",
                    scope_inferred=True, geometry=_square(0, 0, 1.0)),
            _record("pos", valid_from=date(2023, 12, 20), valid_to=date(2023, 12, 30)),
        ]
    )  # fmt: skip
    bags = _by_record(build_bags(records, _parcels_gdf([_parcel("p")]), _cfg()))
    assert bags["neg"]["scope_inferred"] is True
    assert bags["pos"]["scope_inferred"] is None  # not audited
