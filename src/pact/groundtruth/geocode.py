"""Survey-unit geocoding — M02, T-015.

Matches a newsletter record's textual state/district/block/village names
against T-014's boundary polygons (`combine_boundary_levels` turns
`acquire_boundaries()`'s per-level dict into the single `GeoDataFrame`
`geocode_table` expects), returning the **finest polygon actually
resolved** plus a `GeocodePrecision` — never a centroid standing in for a
point observation, and never a fuzzy nearest-name guess.

Matching is exact (case/diacritic/whitespace-normalized), never fuzzy —
same rule `severity.py`/ADR-0010 already applies to severity vocabulary,
for the same reason: fuzzy matching is silently wrong on the cases that
matter. `_DISTRICT_ALIASES` (T-116) is not an exception to that: it is an
explicit, hand-verified newsletter-name → boundary-`shapeName` map, the
same shape as `SEVERITY_VOCAB` — an unknown name still fails, it is never
guessed at. State names in the live boundary corpus carry diacritics that
plain-ASCII newsletter text doesn't (`Haryāna`, `Himāchal Pradesh`,
`Uttarākhand` — verified against the real T-014 download, not assumed),
so normalization strips those too.

Refinement proceeds broad-to-fine (state → district → block) and *stops*
at the first field that doesn't resolve **within the already-matched
parent region** — resolved via spatial containment (a candidate's
representative point must fall inside the parent polygon), since T-014's
boundary levels carry no parent-attribute join key. Stopping early still returns
the coarsest confirmed geometry, flagged for review, rather than
discarding the record or guessing a name. Only a **state** name that
matches nothing at all is fully unmatched (`None`).

`GeocodePrecision.VILLAGE` exists (C-01's contract lists it as a valid
value) but is **unreachable by this implementation**: T-014 acquired no
village-level boundaries (the source has none at national scale), and
`extract.py`'s real output carries no `village` column at all. `village`
is accepted here only for signature compliance with a future source.
"""

from __future__ import annotations

import unicodedata
from enum import StrEnum
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from shapely.geometry.base import BaseGeometry

from pact.core.logging import get_logger


class GeocodePrecision(StrEnum):
    VILLAGE = "village"
    BLOCK = "block"
    DISTRICT = "district"
    STATE = "state"


def combine_boundary_levels(levels: dict[str, gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    """Turn `acquire_boundaries()`'s `{"state": gdf, "district": gdf,
    "block": gdf}` into the single `level`-tagged `GeoDataFrame`
    `geocode_table` expects.

    Args:
        levels: Per-level `GeoDataFrame`s, each with a `shapeName` column
            (T-014's `load_boundaries` output).

    Returns:
        Concatenation of all levels with a `level` column added.
    """
    tagged = []
    for level, gdf in levels.items():
        g = gdf.copy()
        g["level"] = level
        tagged.append(g)
    return gpd.GeoDataFrame(pd.concat(tagged, ignore_index=True), crs=tagged[0].crs)


def _is_present(value: str | None) -> bool:
    """`False` for `None`, `NaN` (pandas fills absent columns with a
    truthy float when rows in one DataFrame have different keys — see
    `geocode_table`), and the empty/whitespace-only string.
    """
    return value is not None and pd.notna(value) and value.strip() != ""


def _normalize_name(name: str) -> str:
    """Casefold + strip diacritics (NFKD decompose, drop combining marks)
    + collapse whitespace, so `"Haryana"` matches the boundary source's
    `"Haryāna"` and `"  Punjab "` matches `"Punjab"`.
    """
    decomposed = unicodedata.normalize("NFKD", name)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.casefold().split())


# Newsletter district name -> the boundary layer's `shapeName` for the same
# district (both keys and values already `_normalize_name`-form). An
# **explicit, hand-verified exact lookup** — every entry was checked to
# resolve against the real T-014 boundary download (T-116). This is the
# same pattern `severity.py`'s versioned `SEVERITY_VOCAB` uses, NOT the
# fuzzy nearest-name matching this module's docstring forbids: an unknown
# name still fails, it is not guessed. Covers official renames (Narmadapuram
# = Hoshangabad, 2021), regional spellings (Belagavi / Belgaum), common
# abbreviations (SBS Nagar), and the two-word/one-word split the boundary
# source happens to use (Banas Kantha).
_DISTRICT_ALIASES: dict[str, str] = {
    "ropar": "rupnagar",
    "roopnagar": "rupnagar",
    "sbs nagar": "shahid bhagat singh nagar",
    "nawanshahr": "shahid bhagat singh nagar",
    "mohali": "sahibzada ajit singh nagar",
    "bagalkote": "bagalkot",
    "belagavi": "belgaum",
    "belgavi": "belgaum",
    "mehsana": "mahesana",
    "vijaypur": "bijapur",  # Karnataka Vijayapura, formerly (and in the boundary vintage) Bijapur
    "vijayapur": "bijapur",
    "vijayapura": "bijapur",
    "kutch": "kachchh",
    "banaskantha": "banas kantha",
    "sabarkantha": "sabar kantha",
    "arvalli": "aravali",
    "narmadapuram": "hoshangabad",
    "prayagraj": "allahabad",
    "ayodhya": "faizabad",
}


def _match_within(
    layer: gpd.GeoDataFrame, name: str, parent_geom: BaseGeometry | None
) -> gpd.GeoDataFrame:
    """Rows of `layer` whose normalized `shapeName` equals `name`, and
    (when `parent_geom` is given) whose representative point falls inside
    it — the spatial substitute for the parent-attribute join key T-014's
    boundary data doesn't have. `representative_point()`, not `centroid`:
    a centroid can fall outside a concave or multi-part polygon, which
    would make a correctly-nested child spuriously fail containment.
    """
    norm = _normalize_name(name)
    target = _DISTRICT_ALIASES.get(norm, norm)
    names = layer["shapeName"].map(_normalize_name)
    candidates = layer[names == target]
    # `parent_geom is not None` <=> this is a district/block match (state is
    # the only layer matched with no parent) — the tail retry is unsafe for
    # state names ("Madhya Pradesh" -> "Pradesh").
    if candidates.empty and parent_geom is not None and len(name.split()) > 1:
        # "Byahatti Dharwad", "X, Dharwad" — newsletters routinely prefix a
        # district with a village/tehsil/research-station name. Retry with
        # the last whitespace token alone (>= 4 chars, still an exact
        # shapeName match — not a fuzzy guess). T-116.
        tail = name.split()[-1]
        if len(tail) >= 4:
            tail_target = _DISTRICT_ALIASES.get(_normalize_name(tail), _normalize_name(tail))
            candidates = layer[names == tail_target]
    if parent_geom is not None and not candidates.empty:
        candidates = candidates[candidates.geometry.representative_point().within(parent_geom)]
    return candidates


def geocode_survey_unit(
    state: str,
    district: str | None,
    block: str | None,
    village: str | None,
    boundaries: gpd.GeoDataFrame,
) -> tuple[BaseGeometry, GeocodePrecision, str | None] | None:
    """Resolve one survey unit to the finest boundary polygon it matches.

    Args:
        state: State name (required — the anchor; everything else is
            matched within it).
        district: District name, or `None`/empty if not reported.
        block: Block name, or `None`/empty if not reported.
        village: Village name — accepted for signature compliance only;
            never elevates precision (see module docstring).
        boundaries: `combine_boundary_levels()`'s output — one
            `GeoDataFrame` with `level` (`state`/`district`/`block`) and
            `shapeName` columns.

    Returns:
        `None` if `state` matches nothing at all — the DoD's "unmatched
        names go to a review list, not a nearest-match guess": nothing
        usable exists for this record.

        Otherwise `(geometry, precision, review_reason)`: the finest
        polygon actually resolved (never a centroid), the precision it
        was resolved at, and `review_reason` — `None` if every provided
        field down to the finest non-empty one resolved, else a short
        string naming the first field that didn't (the record still gets
        a real, coarser geocode, just flagged).
    """
    state_layer = boundaries[boundaries["level"] == "state"]
    state_match = _match_within(state_layer, state, None)
    if state_match.empty:
        return None
    geom, precision = state_match.iloc[0].geometry, GeocodePrecision.STATE

    if not _is_present(district):
        return geom, precision, None
    assert district is not None  # narrowed by _is_present, for mypy
    district_layer = boundaries[boundaries["level"] == "district"]
    district_match = _match_within(district_layer, district, geom)
    if district_match.empty:
        return geom, precision, f"district {district!r} not found within state {state!r}"
    geom, precision = district_match.iloc[0].geometry, GeocodePrecision.DISTRICT

    if not _is_present(block):
        return geom, precision, None
    assert block is not None  # narrowed by _is_present, for mypy
    block_layer = boundaries[boundaries["level"] == "block"]
    block_match = _match_within(block_layer, block, geom)
    if block_match.empty:
        return geom, precision, f"block {block!r} not found within district {district!r}"
    geom, precision = block_match.iloc[0].geometry, GeocodePrecision.BLOCK

    # village: accepted, never used — no village boundary source exists
    # (see module docstring). Not flagged as a review reason: this is a
    # known, permanent limitation, not a per-record data anomaly.
    del village
    return geom, precision, None


def geocode_table(
    df: pd.DataFrame, boundaries: gpd.GeoDataFrame, review_path: Path | None = None
) -> gpd.GeoDataFrame:
    """Geocode every row of `df`.

    Args:
        df: Rows with at least a `state` column; `district`/`block`/
            `village` columns are read if present (`.get`-style, missing
            entirely is fine — matches `extract.py`'s real output, which
            has no `block`/`village` columns today).
        boundaries: `combine_boundary_levels()`'s output.
        review_path: If given, fully-unmatched rows (state didn't
            resolve) are written here as CSV rather than silently lost —
            same non-dropping intent as `extract.py`'s `manual_review.csv`
            (T-012), applied to a lookup step instead of an extraction one.

    Returns:
        One row per **resolvable** record (state matched, at minimum) —
        every row in this table carries a non-null `geocode_precision`
        and a real polygon `geometry` (DoD: "every record carries a
        precision level"; "a district centroid is never treated as a
        point observation"). Adds `geocode_needs_review` (`True` when a
        finer field was given but didn't resolve — kept, not dropped, per
        `geocode_survey_unit`'s `review_reason`) and `geocode_review_reason`.
    """
    logger = get_logger(__name__)
    resolved_rows: list[dict[Any, Any]] = []
    unmatched_rows: list[dict[Any, Any]] = []
    for _, row in df.iterrows():
        # Rows built from dicts with different keys (real caller shape:
        # extract.py's output has no block/village columns at all) leave
        # pandas-filled NaN (a truthy float), not None, for absent fields
        # in rows that share a DataFrame with rows that do have them.
        district = row.get("district")
        block = row.get("block")
        village = row.get("village")
        result = geocode_survey_unit(
            row["state"],
            district if pd.notna(district) else None,
            block if pd.notna(block) else None,
            village if pd.notna(village) else None,
            boundaries,
        )
        if result is None:
            unmatched_rows.append({**row.to_dict(), "reason": "state not found"})
            continue
        geom, precision, review_reason = result
        resolved_rows.append(
            {
                **row.to_dict(),
                "geometry": geom,
                "geocode_precision": precision.value,
                "geocode_needs_review": review_reason is not None,
                "geocode_review_reason": review_reason,
            }
        )

    if unmatched_rows:
        logger.warning("%d record(s) could not be geocoded (state not found).", len(unmatched_rows))
        if review_path is not None:
            review_path.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(unmatched_rows).to_csv(review_path, index=False)

    if not resolved_rows:
        cols = [
            *df.columns,
            "geometry",
            "geocode_precision",
            "geocode_needs_review",
            "geocode_review_reason",
        ]
        return gpd.GeoDataFrame(columns=cols, geometry="geometry", crs=boundaries.crs)
    result_df = pd.DataFrame(resolved_rows)
    return gpd.GeoDataFrame(result_df, geometry="geometry", crs=boundaries.crs)
