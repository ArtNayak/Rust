"""Unit tests for `pact.groundtruth.negatives` — T-018.

District boundaries are small synthetic squares (never a live download,
`acquire_boundaries` is monkeypatched — matches `test_boundaries.py`'s and
`test_crosscheck.py`'s precedent). Record geometry is a dummy point per
record — matching is season/district/date-based, not spatial, same as
`test_crosscheck.py`.
"""

from __future__ import annotations

from datetime import date

import geopandas as gpd
import pandas as pd
import pytest
from omegaconf import OmegaConf
from shapely.geometry import Point, Polygon

from pact.groundtruth.negatives import (
    _district_adjacency,
    build_matched_negatives,
    build_relaxed_negatives,
    matching_report,
)

# DISTRICT_A and DISTRICT_B share the edge x=10 (adjacent). DISTRICT_C is
# far away from both (not adjacent to anything).
_DISTRICT_A = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
_DISTRICT_B = Polygon([(10, 0), (20, 0), (20, 10), (10, 10)])
_DISTRICT_C = Polygon([(100, 100), (110, 100), (110, 110), (100, 110)])


def _district_layer() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"shapeName": ["DistrictA", "DistrictB", "DistrictC"]},
        geometry=[_DISTRICT_A, _DISTRICT_B, _DISTRICT_C],
        crs="EPSG:4326",
    )


def _records(rows: list[dict[str, object]]) -> gpd.GeoDataFrame:
    df = pd.DataFrame(rows)
    return gpd.GeoDataFrame(df, geometry=[Point(0, 0)] * len(df), crs="EPSG:4326")


def _cfg(tolerance_days: int = 10) -> object:
    return OmegaConf.create(
        {"data": {"matching": {"sowing_window_tolerance_days": tolerance_days}}}
    )


@pytest.fixture(autouse=True)
def _stub_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "pact.groundtruth.negatives.acquire_boundaries",
        lambda cfg: {"district": _district_layer()},
    )


# --- _district_adjacency -------------------------------------------------------


def test_district_adjacency_touching_polygons_are_adjacent() -> None:
    adjacency = _district_adjacency(_district_layer())
    assert "districtb" in adjacency["districta"]
    assert "districta" in adjacency["districtb"]


def test_district_adjacency_non_touching_polygons_are_not_adjacent() -> None:
    adjacency = _district_adjacency(_district_layer())
    assert "districtc" not in adjacency.get("districta", set())


# --- build_matched_negatives -----------------------------------------------------

_POSITIVE = _records(
    [
        {
            "record_id": "pos1",
            "season": 2023,
            "district": "DistrictA",
            "rust_type": "yellow",
            "valid_from": date(2023, 11, 10),  # offset 9 days
        }
    ]
)


def test_build_matched_negatives_same_district_within_tolerance() -> None:
    all_records = pd.concat(
        [
            _POSITIVE,
            _records(
                [
                    {
                        "record_id": "neg1",
                        "season": 2023,
                        "district": "DistrictA",
                        "rust_type": "none",
                        "valid_from": date(2023, 11, 15),  # offset 14 days, diff 5
                    }
                ]
            ),
        ]
    )
    out = build_matched_negatives(_POSITIVE, all_records, _cfg())
    assert list(out["record_id"]) == ["neg1"]
    assert out.iloc[0]["match_district_type"] == "exact"
    assert out.iloc[0]["matched_positive_ids"] == ["pos1"]
    assert (out["negative_pool"] == "matched").all()


def test_build_matched_negatives_adjacent_district_within_tolerance() -> None:
    all_records = pd.concat(
        [
            _POSITIVE,
            _records(
                [
                    {
                        "record_id": "neg1",
                        "season": 2023,
                        "district": "DistrictB",  # adjacent to DistrictA
                        "rust_type": "none",
                        "valid_from": date(2023, 11, 12),
                    }
                ]
            ),
        ]
    )
    out = build_matched_negatives(_POSITIVE, all_records, _cfg())
    assert list(out["record_id"]) == ["neg1"]
    assert out.iloc[0]["match_district_type"] == "adjacent"


def test_build_matched_negatives_different_season_excluded() -> None:
    all_records = pd.concat(
        [
            _POSITIVE,
            _records(
                [
                    {
                        "record_id": "neg1",
                        "season": 2024,
                        "district": "DistrictA",
                        "rust_type": "none",
                        "valid_from": date(2024, 11, 12),
                    }
                ]
            ),
        ]
    )
    out = build_matched_negatives(_POSITIVE, all_records, _cfg())
    assert len(out) == 0


def test_build_matched_negatives_outside_sowing_window_tolerance_excluded() -> None:
    all_records = pd.concat(
        [
            _POSITIVE,
            _records(
                [
                    {
                        "record_id": "neg1",
                        "season": 2023,
                        "district": "DistrictA",
                        "rust_type": "none",
                        "valid_from": date(2023, 12, 25),  # offset 54 days, diff 45
                    }
                ]
            ),
        ]
    )
    out = build_matched_negatives(_POSITIVE, all_records, _cfg())
    assert len(out) == 0


def test_build_matched_negatives_non_adjacent_district_excluded() -> None:
    all_records = pd.concat(
        [
            _POSITIVE,
            _records(
                [
                    {
                        "record_id": "neg1",
                        "season": 2023,
                        "district": "DistrictC",  # not adjacent to DistrictA
                        "rust_type": "none",
                        "valid_from": date(2023, 11, 12),
                    }
                ]
            ),
        ]
    )
    out = build_matched_negatives(_POSITIVE, all_records, _cfg())
    assert len(out) == 0


def test_build_matched_negatives_never_uses_unreported_record_as_negative() -> None:
    # rust_type is None (no explicit report either way) -- not "none".
    # Absence of a report is never evidence of absence (ADR-0012).
    all_records = pd.concat(
        [
            _POSITIVE,
            _records(
                [
                    {
                        "record_id": "neg1",
                        "season": 2023,
                        "district": "DistrictA",
                        "rust_type": None,
                        "valid_from": date(2023, 11, 12),
                    }
                ]
            ),
        ]
    )
    out = build_matched_negatives(_POSITIVE, all_records, _cfg())
    assert len(out) == 0


def test_build_matched_negatives_restricting_records_never_increases_matched_pool() -> None:
    # T-105: build_matched_negatives has no region/geography filter -- it
    # already searches the full `all_records`/`positives` it's given.
    # Restricting those inputs to a subset (simulating a narrower "primary
    # region" selection) can only drop candidate pairs, never add new
    # ones -- so the matched count for any subset is bounded above by the
    # unrestricted count. This is the mathematical basis for T-105's
    # finding that "broadening geography" cannot rescue a strict pool that
    # is already 0 on the full, unrestricted corpus.
    negative_in_district_a = _records(
        [
            {
                "record_id": "neg1",
                "season": 2023,
                "district": "DistrictA",
                "rust_type": "none",
                "valid_from": date(2023, 11, 15),  # offset 14 days, diff 5 -- matches
            }
        ]
    )
    full = pd.concat([_POSITIVE, negative_in_district_a])
    restricted = pd.concat([_POSITIVE])  # DistrictC-only "primary region": no candidates at all

    matched_full = build_matched_negatives(_POSITIVE, full, _cfg())
    matched_restricted = build_matched_negatives(_POSITIVE, restricted, _cfg())

    assert len(matched_restricted) <= len(matched_full)
    assert len(matched_full) == 1  # the unrestricted run is the ceiling
    assert len(matched_restricted) == 0  # the subset can't exceed it


def test_build_matched_negatives_empty_positives_returns_empty() -> None:
    empty_pos = _records([])
    all_records = _records(
        [
            {
                "record_id": "neg1",
                "season": 2023,
                "district": "DistrictA",
                "rust_type": "none",
                "valid_from": date(2023, 11, 12),
            }
        ]
    )
    out = build_matched_negatives(empty_pos, all_records, _cfg())
    assert len(out) == 0
    assert "negative_pool" in out.columns


# --- build_relaxed_negatives ------------------------------------------------------


def test_build_relaxed_negatives_matches_on_season_only() -> None:
    negative = _records(
        [
            {
                "record_id": "neg1",
                "season": 2023,
                "district": "DistrictC",  # not adjacent, would fail strict matching
                "rust_type": "none",
                "valid_from": date(2023, 12, 25),  # far outside the sowing tolerance
            }
        ]
    )
    all_records = pd.concat([_POSITIVE, negative])
    matched = build_matched_negatives(_POSITIVE, all_records, _cfg())
    assert len(matched) == 0  # confirms this negative fails strict matching
    relaxed = build_relaxed_negatives(_POSITIVE, all_records, _cfg(), matched)
    assert list(relaxed["record_id"]) == ["neg1"]
    assert (relaxed["negative_pool"] == "relaxed").all()


def test_build_relaxed_negatives_excludes_already_matched() -> None:
    negative = _records(
        [
            {
                "record_id": "neg1",
                "season": 2023,
                "district": "DistrictA",
                "rust_type": "none",
                "valid_from": date(2023, 11, 15),
            }
        ]
    )
    all_records = pd.concat([_POSITIVE, negative])
    matched = build_matched_negatives(_POSITIVE, all_records, _cfg())
    assert list(matched["record_id"]) == ["neg1"]  # in the strict pool
    relaxed = build_relaxed_negatives(_POSITIVE, all_records, _cfg(), matched)
    assert len(relaxed) == 0  # not re-counted in the relaxed pool


def test_build_relaxed_negatives_still_requires_explicit_no_rust() -> None:
    unreported = _records(
        [
            {
                "record_id": "neg1",
                "season": 2023,
                "district": "DistrictA",
                "rust_type": None,
                "valid_from": date(2023, 11, 15),
            }
        ]
    )
    all_records = pd.concat([_POSITIVE, unreported])
    empty_matched = build_matched_negatives(_records([]), all_records, _cfg())
    relaxed = build_relaxed_negatives(_POSITIVE, all_records, _cfg(), empty_matched)
    assert len(relaxed) == 0


# --- matching_report ---------------------------------------------------------------


def test_matching_report_flags_imbalanced_pool() -> None:
    positives = _records(
        [
            {
                "record_id": "p1",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 5),
            },
            {
                "record_id": "p2",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 8),
            },
        ]
    )
    negatives = _records(
        [
            {
                "record_id": "n1",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2024, 2, 1),  # far later in the season -- imbalanced
                "negative_pool": "matched",
                "matched_positive_ids": ["p1"],
                "match_district_type": "exact",
            },
            {
                "record_id": "n2",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2024, 2, 3),
                "negative_pool": "matched",
                "matched_positive_ids": ["p2"],
                "match_district_type": "exact",
            },
        ]
    )
    report = matching_report(positives, negatives)
    assert report["by_pool"]["matched"]["sowing_proxy_doy"]["flagged"] is True
    assert abs(report["by_pool"]["matched"]["sowing_proxy_doy"]["smd"]) > 0.25


def test_matching_report_does_not_flag_balanced_pool() -> None:
    positives = _records(
        [
            {
                "record_id": "p1",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 5),
            },
            {
                "record_id": "p2",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 8),
            },
        ]
    )
    negatives = _records(
        [
            {
                "record_id": "n1",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 5),  # same offset as p1 -- well matched
                "negative_pool": "matched",
                "matched_positive_ids": ["p1"],
                "match_district_type": "exact",
            },
            {
                "record_id": "n2",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 8),  # same offset as p2 -- well matched
                "negative_pool": "matched",
                "matched_positive_ids": ["p2"],
                "match_district_type": "exact",
            },
        ]
    )
    report = matching_report(positives, negatives)
    assert report["by_pool"]["matched"]["sowing_proxy_doy"]["smd"] == pytest.approx(0.0)
    assert report["by_pool"]["matched"]["sowing_proxy_doy"]["flagged"] is False


def test_matching_report_orbit_reported_as_none_not_fabricated() -> None:
    positives = _records(
        [
            {
                "record_id": "p1",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 5),
            }
        ]
    )
    negatives = _records(
        [
            {
                "record_id": "n1",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 6),
                "negative_pool": "matched",
                "matched_positive_ids": ["p1"],
                "match_district_type": "exact",
            }
        ]
    )
    report = matching_report(positives, negatives)
    assert report["orbit_matchable"] is False
    assert report["by_pool"]["matched"]["relative_orbit_distribution"] is None
    assert report["by_pool"]["matched"]["pass_direction_distribution"] is None


def test_matching_report_handles_relaxed_rows_missing_matched_positive_ids() -> None:
    # Regression: build_relaxed_negatives never sets matched_positive_ids/
    # match_district_type -- concatenating it with a matched pool (or, as
    # in the real corpus, calling matching_report with only a relaxed pool
    # present) leaves those columns NaN (a float), not an empty list, for
    # relaxed rows. Real-corpus live check (2026-08-16) crashed here with
    # `TypeError: 'float' object is not iterable`.
    positives = _POSITIVE
    all_records = pd.concat(
        [
            _POSITIVE,
            _records(
                [
                    {
                        "record_id": "neg1",
                        "season": 2023,
                        "district": "DistrictC",
                        "rust_type": "none",
                        "valid_from": date(2023, 12, 25),
                    }
                ]
            ),
        ]
    )
    matched = build_matched_negatives(positives, all_records, _cfg())
    relaxed = build_relaxed_negatives(positives, all_records, _cfg(), matched)
    assert len(matched) == 0 and len(relaxed) == 1  # matches the real-corpus shape
    report = matching_report(positives, pd.concat([matched, relaxed], ignore_index=True))
    assert report["by_pool"]["relaxed"]["observation_count_distribution"] == {}


def test_matching_report_counts_and_distributions_by_pool() -> None:
    positives = _records(
        [
            {
                "record_id": "p1",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 5),
            }
        ]
    )
    negatives = _records(
        [
            {
                "record_id": "n1",
                "season": 2023,
                "district": "DistrictA",
                "valid_from": date(2023, 11, 6),
                "negative_pool": "matched",
                "matched_positive_ids": ["p1"],
                "match_district_type": "exact",
            },
            {
                "record_id": "n2",
                "season": 2023,
                "district": "DistrictC",
                "valid_from": date(2024, 2, 1),
                "negative_pool": "relaxed",
                "matched_positive_ids": [],
                "match_district_type": None,
            },
        ]
    )
    report = matching_report(positives, negatives)
    assert report["counts_by_pool"] == {"matched": 1, "relaxed": 1}
    assert report["by_pool"]["matched"]["district_distribution"] == {"DistrictA": 1}
    assert report["by_pool"]["relaxed"]["district_distribution"] == {"DistrictC": 1}
    assert report["by_pool"]["matched"]["observation_count_distribution"] == {"p1": 1}
