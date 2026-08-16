"""Unit tests for `pact.groundtruth.crosscheck` — T-017.

`rt` (RustTracker export) fixtures are entirely synthetic: no real export
exists to test against (see `crosscheck.py`'s module docstring). Geometry is
a dummy point per record — matching is district/date-based, not spatial.
"""

from __future__ import annotations

from datetime import date

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

from pact.core.exceptions import PactError
from pact.groundtruth.crosscheck import agreement_report, crosscheck_rusttracker


def _records(rows: list[dict[str, object]]) -> gpd.GeoDataFrame:
    df = pd.DataFrame(rows)
    return gpd.GeoDataFrame(df, geometry=[Point(0, 0)] * len(df), crs="EPSG:4326")


def _rt(rows: list[dict[str, object]]) -> pd.DataFrame:
    cols = ["state", "district", "survey_date", "rust_type", "severity_level"]
    return pd.DataFrame(rows, columns=cols)


_ONE_RECORD = _records(
    [
        {
            "record_id": "r1",
            "season": 2023,
            "state": "Punjab",
            "district": "Ludhiana",
            "rust_type": "yellow",
            "severity_level": 3,
            "valid_from": date(2023, 12, 1),
            "valid_to": date(2023, 12, 31),
        }
    ]
)


def test_crosscheck_rusttracker_matches_within_window_and_district() -> None:
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 15),
                "rust_type": "yellow",
                "severity_level": 3,
            }
        ]
    )
    out = crosscheck_rusttracker(_ONE_RECORD, rt)
    assert out.loc[0, "rusttracker_matched"]
    assert out.loc[0, "rusttracker_rust_type"] == "yellow"
    assert out.loc[0, "rusttracker_severity_level"] == 3
    assert out.loc[0, "rusttracker_survey_date"] == date(2023, 12, 15)
    assert out.loc[0, "rusttracker_agrees"]


def test_crosscheck_rusttracker_flags_disagreement() -> None:
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 15),
                "rust_type": "brown",
                "severity_level": 1,
            }
        ]
    )
    out = crosscheck_rusttracker(_ONE_RECORD, rt)
    assert out.loc[0, "rusttracker_matched"]
    assert not out.loc[0, "rusttracker_agrees"]


def test_crosscheck_rusttracker_no_match_outside_window() -> None:
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2024, 2, 1),  # outside [2023-12-01, 2023-12-31]
                "rust_type": "yellow",
                "severity_level": 3,
            }
        ]
    )
    out = crosscheck_rusttracker(_ONE_RECORD, rt)
    assert not out.loc[0, "rusttracker_matched"]
    assert out.loc[0, "rusttracker_rust_type"] is None
    assert pd.isna(out.loc[0, "rusttracker_severity_level"])
    assert out.loc[0, "rusttracker_agrees"] is None


def test_crosscheck_rusttracker_district_name_normalized() -> None:
    # Diacritic/case/whitespace variants of the same names — same rule
    # geocode.py._normalize_name already applies (T-015 precedent).
    rt = _rt(
        [
            {
                "state": "  punjab ",
                "district": "LUDHIANA",
                "survey_date": date(2023, 12, 15),
                "rust_type": "yellow",
                "severity_level": 3,
            }
        ]
    )
    out = crosscheck_rusttracker(_ONE_RECORD, rt)
    assert out.loc[0, "rusttracker_matched"]


def test_crosscheck_rusttracker_never_overwrites_primary_label() -> None:
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 15),
                "rust_type": "brown",
                "severity_level": 0,
            }
        ]
    )
    out = crosscheck_rusttracker(_ONE_RECORD, rt)
    assert out.loc[0, "rust_type"] == "yellow"
    assert out.loc[0, "severity_level"] == 3


def test_crosscheck_rusttracker_empty_rt_marks_everything_unmatched() -> None:
    # Today's real state: no RustTracker export exists (see module docstring).
    rt = _rt([])
    out = crosscheck_rusttracker(_ONE_RECORD, rt)
    assert not out.loc[0, "rusttracker_matched"]
    assert out.loc[0, "rusttracker_agrees"] is None


def test_crosscheck_rusttracker_raises_on_unknown_rust_type() -> None:
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 15),
                "rust_type": "stripe",  # not in C-01's vocabulary
                "severity_level": 3,
            }
        ]
    )
    with pytest.raises(PactError):
        crosscheck_rusttracker(_ONE_RECORD, rt)


def test_crosscheck_rusttracker_raises_on_invalid_severity_level() -> None:
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 15),
                "rust_type": "yellow",
                "severity_level": 9,  # out of 0-4 range
            }
        ]
    )
    with pytest.raises(PactError):
        crosscheck_rusttracker(_ONE_RECORD, rt)


def test_crosscheck_rusttracker_picks_closest_match_when_multiple_candidates() -> None:
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 20),  # 19 days from valid_from
                "rust_type": "brown",
                "severity_level": 1,
            },
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 2),  # 1 day from valid_from — closest
                "rust_type": "yellow",
                "severity_level": 3,
            },
        ]
    )
    out = crosscheck_rusttracker(_ONE_RECORD, rt)
    assert out.loc[0, "rusttracker_survey_date"] == date(2023, 12, 2)
    assert out.loc[0, "rusttracker_agrees"]


def test_agreement_report_computes_rate_per_season_and_district() -> None:
    records = _records(
        [
            {
                "record_id": "r1",
                "season": 2023,
                "state": "Punjab",
                "district": "Ludhiana",
                "rust_type": "yellow",
                "severity_level": 3,
                "valid_from": date(2023, 12, 1),
                "valid_to": date(2023, 12, 31),
            },
            {
                "record_id": "r2",
                "season": 2023,
                "state": "Punjab",
                "district": "Amritsar",
                "rust_type": "yellow",
                "severity_level": 3,
                "valid_from": date(2023, 12, 1),
                "valid_to": date(2023, 12, 31),
            },
        ]
    )
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 15),
                "rust_type": "yellow",
                "severity_level": 3,
            },
            {
                "state": "Punjab",
                "district": "Amritsar",
                "survey_date": date(2023, 12, 15),
                "rust_type": "brown",
                "severity_level": 1,
            },
        ]
    )
    crosschecked = crosscheck_rusttracker(records, rt)
    report = agreement_report(crosschecked)
    assert report["n_primary_records"] == 2
    assert report["n_matched"] == 2
    assert report["coverage_fraction"] == 1.0
    assert report["overall_agreement_rate"] == pytest.approx(0.5)
    assert report["by_season"][2023]["agreement_rate"] == pytest.approx(0.5)
    assert report["by_district"]["Ludhiana"]["agreement_rate"] == pytest.approx(1.0)
    assert report["by_district"]["Amritsar"]["agreement_rate"] == pytest.approx(0.0)


def test_agreement_report_disagreements_list_both_sources_values() -> None:
    rt = _rt(
        [
            {
                "state": "Punjab",
                "district": "Ludhiana",
                "survey_date": date(2023, 12, 15),
                "rust_type": "brown",
                "severity_level": 1,
            }
        ]
    )
    crosschecked = crosscheck_rusttracker(_ONE_RECORD, rt)
    report = agreement_report(crosschecked)
    assert len(report["disagreements"]) == 1
    d = report["disagreements"][0]
    assert d["primary_rust_type"] == "yellow"
    assert d["primary_severity_level"] == 3
    assert d["rusttracker_rust_type"] == "brown"
    assert d["rusttracker_severity_level"] == 1


def test_agreement_report_overall_rate_none_when_no_matches() -> None:
    # Today's real state: empty rt end-to-end.
    crosschecked = crosscheck_rusttracker(_ONE_RECORD, _rt([]))
    report = agreement_report(crosschecked)
    assert report["n_matched"] == 0
    assert report["overall_agreement_rate"] is None
    assert report["disagreements"] == []


def test_agreement_report_raises_without_crosscheck_columns() -> None:
    with pytest.raises(PactError):
        agreement_report(_ONE_RECORD)
