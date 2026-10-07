"""Dated source-evidenced corrections (M02, T-127)."""

from __future__ import annotations

from typing import Any

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from pact.core.exceptions import PactError
from pact.groundtruth import corrections as corr
from pact.groundtruth.corrections import apply_corrections
from pact.groundtruth.geocode import GeocodePrecision

_NEW_GEOM = box(10, 10, 11, 11)


def _records() -> gpd.GeoDataFrame:
    rows = [
        # (record_id, state, district, rust_type, severity_level, season)
        ("r0", "Maharashtra", "Belgaum", "brown", 1, 2020.0),  # header-misattributed trace
        ("r1", "Maharashtra", "Satara", "brown", 1, 2020.0),  # genuinely Maharashtra
        ("r2", "Bihar", "Dharwad", "none", 0, 2017.0),  # spurious negation
        ("r3", "Karnataka", "Dharwad", "brown", 4, 2020.0),  # positive season 2020
    ]
    df = pd.DataFrame(
        rows, columns=["record_id", "state", "district", "rust_type", "severity_level", "season"]
    )
    df["issue_id"] = "iss.pdf"
    df["severity_raw"] = ["trace", "trace", None, "40S"]
    df["severity_confidence"] = 0.9
    df["cobb_pct"] = float("nan")
    df["host_response"] = None
    df["variety"] = None
    df["negative_pool"] = [None, None, "relaxed", None]
    df["geocode_precision"] = "state"
    df["geocode_needs_review"] = True
    df["geocode_review_reason"] = "district not found"
    return gpd.GeoDataFrame(df, geometry=[box(0, 0, 1, 1)] * 4, crs="EPSG:4326")


def _spec(**over: Any) -> dict[str, list[dict[str, Any]]]:
    fix = {
        "id": "c1", "action": "fix", "issue_id": "iss.pdf", "state": "Maharashtra",
        "districts": ["Belgaum"], "n_expected": 1,
        "set": {"state": "Karnataka", "rust_type": "none"},
    }  # fmt: skip
    quar = {
        "id": "c2", "action": "quarantine", "issue_id": "iss.pdf", "state": "Bihar",
        "n_expected": 1, "reason_code": "spurious_negation",
    }  # fmt: skip
    return {"corrections": [fix | over, quar], "scope_annotations": []}


@pytest.fixture(autouse=True)
def _geocode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        corr, "geocode_survey_unit", lambda *_a: (_NEW_GEOM, GeocodePrecision.DISTRICT, None)
    )


def test_fix_regeocodes_flips_to_none_and_tags_relaxed_pool() -> None:
    out, _ = apply_corrections(_records(), _spec(), gpd.GeoDataFrame())
    r0 = out[out.record_id == "r0"].iloc[0]
    assert (r0.state, r0.rust_type, r0.severity_level, r0.negative_pool) == (
        "Karnataka",
        "none",
        0,
        "relaxed",
    )
    assert r0.severity_raw is None and r0.correction_id == "c1"
    assert r0.geometry.equals(_NEW_GEOM) and r0.geocode_precision == "district"
    assert not r0.geocode_needs_review
    r1 = out[out.record_id == "r1"].iloc[0]  # untouched
    assert r1.state == "Maharashtra" and r1.correction_id is None and r1.severity_raw == "trace"


def test_quarantine_returns_rows_with_reason_and_removes_them() -> None:
    out, q = apply_corrections(_records(), _spec(), gpd.GeoDataFrame())
    assert "r2" not in set(out.record_id) and list(q.record_id) == ["r2"]
    assert list(q.reason_code) == ["spurious_negation"] and len(out) == 3


def test_selector_count_mismatch_raises() -> None:
    with pytest.raises(PactError) as e:
        apply_corrections(_records(), _spec(n_expected=2), gpd.GeoDataFrame())
    assert e.value.reason_code == "selector_count_mismatch"


def test_regeocode_must_be_clean_district_or_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        corr, "geocode_survey_unit", lambda *_a: (_NEW_GEOM, GeocodePrecision.STATE, "x")
    )
    with pytest.raises(PactError) as e:
        apply_corrections(_records(), _spec(), gpd.GeoDataFrame())
    assert e.value.reason_code == "regeocode_failed"


def test_scope_annotation_sets_flag_and_unknown_record_raises() -> None:
    spec = _spec()
    spec["scope_annotations"] = [{"record_id": "r0", "scope_inferred": True}]
    out, _ = apply_corrections(_records(), spec, gpd.GeoDataFrame())
    assert out.set_index("record_id").scope_inferred.to_dict() == {
        "r0": True, "r1": None, "r3": None,
    }  # fmt: skip
    spec["scope_annotations"] = [{"record_id": "r2", "scope_inferred": True}]  # quarantined
    with pytest.raises(PactError):
        apply_corrections(_records(), spec, gpd.GeoDataFrame())


def test_pure_and_repeatable_from_same_input() -> None:
    src = _records()
    a, _ = apply_corrections(src, _spec(), gpd.GeoDataFrame())
    b, _ = apply_corrections(src, _spec(), gpd.GeoDataFrame())
    assert (src.state == ["Maharashtra", "Maharashtra", "Bihar", "Karnataka"]).all()  # input intact
    pd.testing.assert_frame_equal(
        pd.DataFrame(a.drop(columns="geometry")), pd.DataFrame(b.drop(columns="geometry"))
    )


def test_bag_exclusions_split_by_region_and_unknown_bag_raises() -> None:
    bags = pd.DataFrame({"bag_id": ["a", "b", "c"], "x": [1, 2, 3]})
    ex = [
        {"bag_id": "b", "region": "r1", "date": "2026-10-07", "reason": "no_store"},
        {"bag_id": "zzz", "region": "other", "date": "2026-10-07", "reason": "n/a"},
    ]
    kept, out = corr.apply_bag_exclusions(bags, ex, "r1")
    assert list(kept.bag_id) == ["a", "c"] and list(out.bag_id) == ["b"]
    assert out.exclusion_reason.iloc[0] == "no_store"
    with pytest.raises(PactError):
        corr.apply_bag_exclusions(bags, ex, "other")  # 'zzz' is not in this bag table
