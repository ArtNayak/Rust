"""Unit tests for `pact.groundtruth.geocode` — T-015.

Boundaries are small synthetic `GeoDataFrame`s (a state polygon, two
districts inside it — one real match, one same-named "collision" district
in a different state — and a block inside the real district), never a
live download. Mirrors the real corpus's shape: `shapeName` + geometry
per level, no parent-attribute join key.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Polygon

from pact.groundtruth.geocode import (
    GeocodePrecision,
    combine_boundary_levels,
    geocode_survey_unit,
    geocode_table,
)

# Two disjoint "states", each with a district inside it sharing the same
# name ("Central") — the real-world collision case (T-015's plan).
_STATE_A = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])
_STATE_B = Polygon([(20, 0), (30, 0), (30, 10), (20, 10)])
_DISTRICT_A = Polygon([(1, 1), (5, 1), (5, 5), (1, 5)])  # inside STATE_A
_DISTRICT_B = Polygon([(21, 1), (25, 1), (25, 5), (21, 5)])  # inside STATE_B, same name
_BLOCK_A = Polygon([(1.5, 1.5), (3, 1.5), (3, 3), (1.5, 3)])  # inside DISTRICT_A


def _boundaries() -> gpd.GeoDataFrame:
    levels = {
        "state": gpd.GeoDataFrame(
            {"shapeName": ["Haryāna", "Punjab"]},  # macron, matching the real corpus
            geometry=[_STATE_A, _STATE_B],
            crs="EPSG:4326",
        ),
        "district": gpd.GeoDataFrame(
            {"shapeName": ["Central", "Central"]},
            geometry=[_DISTRICT_A, _DISTRICT_B],
            crs="EPSG:4326",
        ),
        "block": gpd.GeoDataFrame(
            {"shapeName": ["Innerblock"]}, geometry=[_BLOCK_A], crs="EPSG:4326"
        ),
    }
    return combine_boundary_levels(levels)


_B = _boundaries()


def test_geocode_survey_unit_state_only() -> None:
    result = geocode_survey_unit("Haryana", None, None, None, _B)
    assert result is not None
    geom, precision, review_reason = result
    assert precision == GeocodePrecision.STATE
    assert geom.equals(_STATE_A)  # full polygon, not a centroid
    assert review_reason is None


def test_geocode_survey_unit_state_and_district() -> None:
    geom, precision, review_reason = geocode_survey_unit("Haryana", "Central", None, None, _B)
    assert precision == GeocodePrecision.DISTRICT
    assert geom.equals(_DISTRICT_A)
    assert review_reason is None


def test_geocode_survey_unit_state_district_block() -> None:
    geom, precision, review_reason = geocode_survey_unit(
        "Haryana", "Central", "Innerblock", None, _B
    )
    assert precision == GeocodePrecision.BLOCK
    assert geom.equals(_BLOCK_A)
    assert review_reason is None


def test_geocode_survey_unit_diacritics_normalized() -> None:
    # "Haryana" (plain ASCII, real newsletter spelling) must match the
    # boundary source's "Haryāna" (macron, real geoBoundaries spelling).
    result = geocode_survey_unit("Haryana", None, None, None, _B)
    assert result is not None
    assert result[1] == GeocodePrecision.STATE


def test_geocode_survey_unit_district_name_collision_across_states() -> None:
    # "Central" exists in both states — must resolve to the one actually
    # within the matched state (Punjab -> STATE_B -> DISTRICT_B).
    geom, precision, _ = geocode_survey_unit("Punjab", "Central", None, None, _B)
    assert geom.equals(_DISTRICT_B)
    assert precision == GeocodePrecision.DISTRICT


def test_geocode_survey_unit_village_never_claims_village_precision() -> None:
    geom, precision, review_reason = geocode_survey_unit(
        "Haryana", "Central", "Innerblock", "SomeVillage", _B
    )
    assert precision == GeocodePrecision.BLOCK  # not VILLAGE
    assert review_reason is None  # village presence isn't a review flag


def test_geocode_survey_unit_unmatched_state_returns_none() -> None:
    assert geocode_survey_unit("Nowhereland", None, None, None, _B) is None


def test_geocode_survey_unit_unmatched_finer_field_flags_review_not_guess() -> None:
    geom, precision, review_reason = geocode_survey_unit(
        "Haryana", "NoSuchDistrict", None, None, _B
    )
    # Falls back to STATE (the confirmed level), not a fuzzy nearest match.
    assert precision == GeocodePrecision.STATE
    assert geom.equals(_STATE_A)
    assert review_reason is not None
    assert "NoSuchDistrict" in review_reason


def test_geocode_survey_unit_unmatched_block_flags_review_not_guess() -> None:
    geom, precision, review_reason = geocode_survey_unit(
        "Haryana", "Central", "NoSuchBlock", None, _B
    )
    assert precision == GeocodePrecision.DISTRICT
    assert review_reason is not None
    assert "NoSuchBlock" in review_reason


# --- geocode_table --------------------------------------------------------------


def test_geocode_table_keeps_resolvable_rows_and_flags_partial_matches() -> None:
    df = pd.DataFrame(
        [
            {"record_id": "r1", "state": "Haryana", "district": "Central"},
            {"record_id": "r2", "state": "Haryana", "district": "NoSuchDistrict"},
        ]
    )
    out = geocode_table(df, _B)
    assert len(out) == 2
    assert set(out["geocode_precision"]) == {"district", "state"}
    r2 = out[out["record_id"] == "r2"].iloc[0]
    assert r2["geocode_needs_review"]
    assert r2["geocode_review_reason"] is not None


def test_geocode_table_writes_review_csv_for_fully_unmatched(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            {"record_id": "r1", "state": "Haryana"},
            {"record_id": "r2", "state": "Nowhereland"},
        ]
    )
    review_path = tmp_path / "geocode_review.csv"
    out = geocode_table(df, _B, review_path=review_path)
    assert len(out) == 1
    assert list(out["record_id"]) == ["r1"]
    review = pd.read_csv(review_path)
    assert list(review["record_id"]) == ["r2"]


def test_geocode_table_all_unmatched_returns_empty_geodataframe() -> None:
    df = pd.DataFrame([{"record_id": "r1", "state": "Nowhereland"}])
    out = geocode_table(df, _B)
    assert len(out) == 0
    assert "geocode_precision" in out.columns


# --- T-116: district aliases + last-token fallback --------------------------

_ALIASED = combine_boundary_levels(
    {
        "state": gpd.GeoDataFrame({"shapeName": ["Punjab"]}, geometry=[_STATE_A], crs="EPSG:4326"),
        "district": gpd.GeoDataFrame(
            {"shapeName": ["Rupnagar"]}, geometry=[_DISTRICT_A], crs="EPSG:4326"
        ),
    }
)


def test_geocode_alias_resolves_newsletter_spelling_to_boundary_name() -> None:
    # "Ropar" is the newsletter name; "Rupnagar" is the boundary shapeName.
    geom, precision, review_reason = geocode_survey_unit("Punjab", "Ropar", None, None, _ALIASED)
    assert precision == GeocodePrecision.DISTRICT
    assert geom.equals(_DISTRICT_A)
    assert review_reason is None


def test_geocode_alias_is_exact_not_fuzzy() -> None:
    # an unknown name still fails to district precision — no nearest-match guess
    _, precision, review_reason = geocode_survey_unit(
        "Punjab", "Roopnagarxyz", None, None, _ALIASED
    )
    assert precision == GeocodePrecision.STATE
    assert review_reason is not None


def test_geocode_last_token_fallback_for_village_district_blob() -> None:
    # "Byahatti Dharwad" style: village prefix + real district as the tail
    geom, precision, _ = geocode_survey_unit("Punjab", "Byahatti Rupnagar", None, None, _ALIASED)
    assert precision == GeocodePrecision.DISTRICT
    assert geom.equals(_DISTRICT_A)


def test_geocode_last_token_fallback_not_applied_to_state() -> None:
    # a two-word state that matches nothing must not fall back to its last
    # token ("... Pradesh")
    assert geocode_survey_unit("Madhya Pradesh", None, None, None, _ALIASED) is None
