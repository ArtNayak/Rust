"""Unit tests for `pact.groundtruth.extract` — T-012.

No test touches the network (ADR-0024). The five real newsletter PDFs in
`tests/fixtures/groundtruth/` (copied from the live corpus, one per
2017-2023 format era — see T-012's PROGRESS.md plan for which issue and
why) are read directly, and every assertion below reflects a hand read of
that issue's actual text, not a guess at what the extractor "should" do.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError
from pact.groundtruth.extract import (
    _clean_tokens,
    _dates_in,
    _districts_in,
    _location_column_index,
    _looks_like_place,
    _match_header,
    _rust_in,
    _split_sections,
    _table_location_rows,
    assign_validity_window,
    extract_all,
    extract_newsletter,
    flag_low_confidence,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "groundtruth"

# --- _match_header ----------------------------------------------------------


def test_match_header_single_state() -> None:
    assert _match_header("Karnataka") == "Karnataka"
    assert _match_header("  Rajasthan  \n") == "Rajasthan"


def test_match_header_two_states_joined() -> None:
    assert _match_header("Haryana and Punjab") == "Haryana & Punjab"


def test_match_header_rejects_prose_line() -> None:
    assert _match_header("Surveys are conducted in Haryana and Punjab") is None
    assert _match_header("") is None
    assert _match_header("Central Zone (Madhya Pradesh, Chhattisgarh, Gujarat)") is None


# --- _split_sections -----------------------------------------------------


def test_split_sections_finds_hyphenated_state_wise_anchor() -> None:
    """The 2026-format issues (Volume 31(3-5)) spell the section intro
    "state-wise" (hyphenated) rather than "state wise" — a real regression
    that silently zeroed out extraction for three consecutive real issues
    before the `_ANCHOR_RE` fix (see PROGRESS.md Observed issues)."""
    text = (
        "Detailed state-wise reports are available below:\n"
        "Haryana\n"
        "No incidence of yellow rust was observed in the surveyed fields."
    )
    sections = _split_sections(text)
    assert sections == [
        ("Haryana", "No incidence of yellow rust was observed in the surveyed fields.")
    ]


# --- _dates_in ----------------------------------------------------------------


def test_dates_in_numeric_forms() -> None:
    assert _dates_in("visited on 20.12.2022 and again on 15-12-2023") == [
        date(2022, 12, 20),
        date(2023, 12, 15),
    ]


def test_dates_in_skips_impossible_calendar_dates() -> None:
    assert _dates_in("reported on 31.02.2020") == []  # Feb 31 doesn't exist


def test_dates_in_empty_when_no_date() -> None:
    assert _dates_in("no dates mentioned here at all") == []


# --- _rust_in: the ADR-0028 invariant (never infer "none" from silence, ---
# --- never infer positive from an unevidenced mention) -----------------------


def test_rust_in_explicit_negation_leading() -> None:
    assert _rust_in("There was no incidence of rust in the surveyed area.") == ("none", None)


def test_rust_in_explicit_negation_trailing() -> None:
    """Regression: negation trailing the term ("... was not found") was
    missed by an earlier version that only scanned text *before* "rust".
    """
    text = "Incidence of leaf rust, stem rust was not found in any of the farmers' field."
    assert _rust_in(text) == ("none", None)


def test_rust_in_bare_mention_without_evidence_is_unknown() -> None:
    """Regression: 'yellow rust hot spot locations' names a place, not a
    finding — an earlier version counted any unnegated mention as positive.
    """
    text = "The wheat fields of yellow rust hot spot locations were visited."
    assert _rust_in(text) == (None, None)


def test_rust_in_no_mention_at_all_is_unknown_not_none() -> None:
    assert _rust_in("Neither any disease nor pest was noticed in any field.") == (None, None)


def test_rust_in_positive_single_type_with_severity() -> None:
    rust_type, severity = _rust_in(
        "The leaf rust was recorded both in rainfed and irrigated situations "
        "and the reaction recorded from 5MS to 10S."
    )
    assert rust_type == "brown"
    assert severity == "5MS to 10S"


def test_rust_in_mixed_when_two_types_positively_evidenced() -> None:
    rust_type, _ = _rust_in(
        "The stem rust and leaf rust incidence was noticed to the extent of "
        "10S and 5MS, respectively."
    )
    assert rust_type == "mixed"


# --- flag_low_confidence ------------------------------------------------------


def test_flag_low_confidence_filters_by_threshold() -> None:
    df = pd.DataFrame(
        [
            {"record_id": "a", "extraction_confidence": 0.9},
            {"record_id": "b", "extraction_confidence": 0.3},
            {"record_id": "c", "extraction_confidence": 0.6},
        ]
    )
    flagged = flag_low_confidence(df, threshold=0.6)
    assert list(flagged["record_id"]) == ["b"]  # 0.6 itself is not < 0.6


# --- extract_newsletter: five real issues, hand-verified against the -------
# --- source PDF text (DoD: "tested against >=5 issues with hand-verified
# --- expected output") -------------------------------------------------------


def test_extract_newsletter_2017_nov_only_maharashtra_negated() -> None:
    """No "state wise" survey section exists in this era's format except a
    single "Crop health report / Maharashtra" block, which explicitly
    states "no natural incidence of any rust, blight and other pests".
    """
    rows = extract_newsletter(FIXTURES / "2017-11.pdf")
    assert [r["state"] for r in rows] == ["Maharashtra"]
    assert rows[0]["rust_type"] == "none"
    assert rows[0]["extraction_confidence"] == 1.0


@pytest.mark.parametrize("filename", ["2019-11.pdf", "2020-11.pdf"])
def test_extract_newsletter_pre_state_wise_format_yields_nothing(filename: str) -> None:
    """These two issues have no "state wise"/"crop health report" section at
    all (verified by reading the full text) — only an aggregate Karnal-bunt
    table and generic disease-management boilerplate, neither of which this
    extractor targets. Zero rows is the honest answer, not a bug.
    """
    assert extract_newsletter(FIXTURES / filename) == []


def test_extract_newsletter_2021_dec_states_and_rust_calls() -> None:
    rows = extract_newsletter(FIXTURES / "2021-12.pdf")
    by_state = {r["state"]: r for r in rows}
    assert list(by_state) == [
        "Haryana & Punjab",
        "Jammu",
        "Himachal Pradesh",
        "Rajasthan",
        "Madhya Pradesh",
        "Bihar",
        "Maharashtra",
        "Karnataka",
    ]
    # "found free from any type of yellow rust infection" -> explicit negation
    assert by_state["Haryana & Punjab"]["rust_type"] == "none"
    assert by_state["Haryana & Punjab"]["variety"] == (
        "DBW187, HD2967, HD3086, HD3226, PBW303, PBW726"
    )
    # "No yellow rust was observed in farmer's field" -> explicit negation
    assert by_state["Jammu"]["rust_type"] == "none"
    # never surveyed for rust in this issue's text -> unknown, not "none"
    assert by_state["Himachal Pradesh"]["rust_type"] is None
    # "The leaf rust was recorded ... reaction recorded from 5MS to 10S"
    assert by_state["Karnataka"]["rust_type"] == "brown"
    assert by_state["Karnataka"]["severity_raw"] == "5MS to 10S"
    assert by_state["Karnataka"]["survey_date"] == date(2021, 12, 10)


def test_extract_newsletter_2023_dec_states_and_rust_calls() -> None:
    rows = extract_newsletter(FIXTURES / "2023-12.pdf")
    by_state = {r["state"]: r for r in rows}
    assert list(by_state) == [
        "Haryana & Punjab",
        "Uttar Pradesh",
        "Madhya Pradesh",
        "Rajasthan",
        "Gujarat",
        "Bihar",
        "West Bengal",
        "Maharashtra",
        "Karnataka",
    ]
    # "no symptoms or foci of yellow rust were noticed" -> explicit negation
    assert by_state["Haryana & Punjab"]["rust_type"] == "none"
    assert by_state["Haryana & Punjab"]["survey_date"] == date(2022, 12, 20)
    # "stem rust and leaf rust incidence was noticed ... 10S and 5MS" -> mixed
    assert by_state["Karnataka"]["rust_type"] == "mixed"
    assert by_state["Karnataka"]["severity_raw"] == "10S"
    # Gujarat's survey only says "no symptoms of any pest and diseases" —
    # never names rust — so unknown, never inferred "none" (ADR-0028)
    assert by_state["Gujarat"]["rust_type"] is None
    assert all(r["extraction_confidence"] == 1.0 for r in rows)


# --- _location_column_index: T-104 ---------------------------------------


def test_location_column_index_finds_district_and_village() -> None:
    assert _location_column_index(["District", "Village", "Taluka"]) == (0, 1, None)


def test_location_column_index_finds_severity_column() -> None:
    """T-116: a `Reaction`/`ACI`/`Severity` column is captured so the table
    path can read per-row severity, not just the section's single value."""
    assert _location_column_index(["District", "Variety", "ACI"]) == (0, None, 2)
    assert _location_column_index(["Village", "Rust reaction"]) == (None, 0, 1)


def test_location_column_index_village_only_header() -> None:
    """Real shape (`Wheat-Crop-Health-Newsletter-Jan-2025.pdf`'s survey
    table): no `District` column at all, only `Village`."""
    assert _location_column_index(["S. No.", "Date of\nSurvey", "Village", "Lat"]) == (
        None,
        2,
        None,
    )


def test_location_column_index_no_location_column() -> None:
    """Real shape (a Mehtaensis pathotype-summary table) — never mistaken
    for a location table."""
    assert _location_column_index(["S. No.", "Description", "No of Pathotypes"]) == (
        None,
        None,
        None,
    )


def test_location_column_index_rejects_prose_cell_containing_the_word() -> None:
    """Regression: real corpus false positive (`2018-02.pdf`, Haryana
    section, page 14) — a misdetected "table" whose first cell is a full
    prose sentence that happens to contain "village" ("The farmers in Laha
    village area..."). A real header cell is short; this isn't — must not
    be mistaken for a `Village` column.
    """
    header = [
        None,
        "The farmers in Laha village area sown variety SR 3122 (from Shriram seeds),",
        None,
        None,
    ]
    assert _location_column_index(header) == (None, None, None)


# --- extract_newsletter: per-location tables, T-104 -----------------------
# Three real corpus issues with table-structured state sections, hand-
# verified against the source PDF (see T-104's PROGRESS.md plan for the
# row-by-row derivation).


def test_extract_newsletter_karnataka_village_table_splits_into_per_row_districts() -> None:
    """`2026-01.pdf`'s Karnataka section reports via a `Village`/`District`
    survey table spanning two pages (14 data rows each, no repeated header
    on the second page) rather than prose — 28 real per-location rows, not
    one collapsed row. Every row shares the section's own single
    `rust_type`/`survey_date` (the documented per-table ceiling — table
    cell SR/LR/LB codes aren't parsed per row).
    """
    rows = extract_newsletter(FIXTURES / "2026-01.pdf")
    karnataka = [r for r in rows if r["state"] == "Karnataka"]
    assert len(karnataka) == 28
    assert karnataka[0]["district"] == "Vijayapura"
    assert karnataka[-1]["district"] == "Belagavi"
    assert all(r["rust_type"] == "mixed" for r in karnataka)
    assert all(r["survey_date"] == date(2026, 1, 5) for r in karnataka)
    # the 7 non-table sections now explode to one row per named district
    # (T-116) — e.g. Maharashtra's prose names four
    mh = [r["district"] for r in rows if r["state"] == "Maharashtra"]
    assert mh == ["Kolhapur", "Sangli", "Nashik", "Dhule"]
    assert all(r["state"] == "Karnataka" or "; " not in (r["district"] or "") for r in rows)


def test_extract_newsletter_madhya_pradesh_district_table_splits_into_per_row_districts() -> None:
    """`2026-03.pdf`'s Madhya Pradesh section reports via a `District` table
    spanning two pages (10 + 5 data rows, no repeated header on the second
    page) — 15 real per-district rows.
    """
    rows = extract_newsletter(FIXTURES / "2026-03.pdf")
    mp = [r for r in rows if r["state"] == "Madhya Pradesh"]
    assert len(mp) == 15
    assert [r["district"] for r in mp] == [
        "Narmadapuram",
        "Harda",
        "Betul & Pandurna",
        "Sehore",
        "Raisen",
        "Bhopal",
        "Vidisha",
        "Satana",
        "Rewa",
        "Sidhi",
        "Narmadapuram",  # continuation table on the next page, real duplicate
        "Singrauli",
        "Damoh",
        "Jabalpur",
        "Narsinghpur",
    ]


def test_extract_newsletter_multiple_states_with_tables_attributed_correctly() -> None:
    """`2018-02.pdf` has real `District`/`Village` survey tables for several
    states — confirms each table is attributed to *its own* state, not
    collapsed together, and that a state with no table (Haryana) keeps
    today's one-row prose behavior even though its own section contains a
    misdetected "table" whose first cell merely mentions the word "village"
    in prose (page 14 — see `_location_column_index`'s regression test).
    """
    rows = extract_newsletter(FIXTURES / "2018-02.pdf")
    by_state: dict[str, list[str | None]] = {}
    for r in rows:
        by_state.setdefault(r["state"], []).append(r["district"])

    assert len(by_state["Punjab"]) == 23
    assert by_state["Punjab"][0] == "Ropar"
    assert len(by_state["Maharashtra"]) == 12
    assert by_state["Maharashtra"][0] == "Baramati, Pune"
    assert len(by_state["Gujarat"]) == 24
    assert by_state["Gujarat"][0] == "Patan"
    # the group-header "date" rows (e.g. a bare "14/02/2018" row spanning
    # the whole table width) are never emitted as a district
    assert "14/02/2018" not in by_state["Gujarat"]
    # Haryana: no location table in its own section -> unaffected, one row
    assert by_state["Haryana"] == ["Ambala"]


def test_extract_newsletter_confidence_counts_table_section_once() -> None:
    """A section with N table rows still contributes exactly 1 to the
    confidence numerator (C-01's `extraction_confidence` is per *issue*,
    via per-*section* signal — not per row; `2026-01.pdf`'s Karnataka
    section becomes 28 rows but only 1 of 8 sections)."""
    rows = extract_newsletter(FIXTURES / "2026-01.pdf")
    # 8 sections total (7 single-row + Karnataka's 28), all signalled ->
    # confidence 1.0, not diluted by Karnataka's extra rows.
    assert len({r["state"] for r in rows}) == 8
    assert all(r["extraction_confidence"] == 1.0 for r in rows)


def test_extract_newsletter_prose_only_fixture_table_path_never_fires() -> None:
    """`2021-12.pdf` has no location table — the table code path stays
    silent (every row's district comes from prose). T-116: a prose section
    naming several districts now emits one row each, so the section order is
    preserved but sections are no longer 1:1 with rows."""
    rows = extract_newsletter(FIXTURES / "2021-12.pdf")
    seen: list[str] = []
    for r in rows:
        if r["state"] not in seen:
            seen.append(r["state"])
    assert seen == [
        "Haryana & Punjab",
        "Jammu",
        "Himachal Pradesh",
        "Rajasthan",
        "Madhya Pradesh",
        "Bihar",
        "Maharashtra",
        "Karnataka",
    ]
    # the multi-district prose sections explode (T-116); none carries a
    # ";"-joined blob any more
    hp = [r["district"] for r in rows if r["state"] == "Haryana & Punjab"]
    assert hp == ["Ludhiana", "Malerkotla", "Sangrur", "Mansa"]
    assert all("; " not in (r["district"] or "") for r in rows)


# --- T-116: multi-location split + severity recovery ------------------------


def test_looks_like_place_accepts_names_rejects_clauses() -> None:
    assert _looks_like_place("Dharwad")
    assert _looks_like_place("Byahatti Dharwad")  # 2-word "village district"
    assert not _looks_like_place("found 40S leaf rust incidence in the field")
    assert not _looks_like_place("06.01.2018")  # bare date
    assert not _looks_like_place("Punjab")  # a state, not a district
    assert not _looks_like_place("to know the status of the crop")


def test_clean_tokens_splits_on_semicolon_comma_and() -> None:
    assert _clean_tokens("Dharwad; Bagalkote; Belagavi") == ["Dharwad", "Bagalkote", "Belagavi"]
    assert _clean_tokens("Jind, Naraingarh and Yamunanagar") == [
        "Jind",
        "Naraingarh",
        "Yamunanagar",
    ]


def test_clean_tokens_drops_clause_fragments_falsifiable() -> None:
    """The clause filter is load-bearing — without it every semicolon split
    that catches a sentence tail becomes its own bogus observation row."""
    got = _clean_tokens("Ambala; found 40S leaf rust in the farmers field; Hisar")
    assert got == ["Ambala", "Hisar"]


def test_districts_in_returns_one_entry_per_named_district() -> None:
    body = "Yellow rust was recorded in districts Ludhiana, Sangrur and Mansa on 10.01.2024."
    assert _districts_in(body) == ["Ludhiana", "Sangrur", "Mansa"]


def test_extract_newsletter_prose_section_emits_one_row_per_district() -> None:
    """`2021-12.pdf` Madhya Pradesh prose names two districts -> two rows,
    each geocodable (was one `"Hoshangabad; Sehore"` blob stuck at state
    precision)."""
    rows = extract_newsletter(FIXTURES / "2021-12.pdf")
    mp = [r["district"] for r in rows if r["state"] == "Madhya Pradesh"]
    assert mp == ["Hoshangabad", "Sehore"]


def test_table_location_rows_reads_per_row_severity_when_column_present() -> None:
    rows = [
        ["District", "Variety", "ACI"],
        ["Dharwad", "DBW-303", "40S"],
        ["Gadag", "GW-322", "10MR"],
    ]
    assert _table_location_rows(rows, 0, None, 2) == [("Dharwad", "40S"), ("Gadag", "10MR")]


def test_table_location_rows_severity_none_when_no_column() -> None:
    rows = [["District", "Variety"], ["Dharwad", "DBW-303"]]
    assert _table_location_rows(rows, 0, None, None) == [("Dharwad", None)]


def test_rust_in_picks_up_severity_from_the_next_sentence() -> None:
    body = "Yellow rust was observed in the trial plots. The ACI recorded was 40S."
    rust_type, severity_raw = _rust_in(body)
    assert rust_type == "yellow"
    assert severity_raw == "40S"


def test_rust_in_does_not_steal_severity_across_a_second_rust_mention() -> None:
    """Falsifiable guard: a severity token in the *next* sentence is only
    borrowed when that sentence names no rust — here it names another rust
    observation (no positive cue, so not counted), and its `60S` must not
    be attributed to the yellow-rust finding above it."""
    body = "Yellow rust was observed here. Brown rust 60S in the adjacent block."
    rust_type, severity_raw = _rust_in(body)
    assert rust_type == "yellow"
    assert severity_raw is None


# --- extract_all: corpus-level wiring ----------------------------------------


def _write_manifest(dest_dir: Path, rows: list[dict[str, object]]) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(dest_dir / "manifest.csv", index=False)


def test_extract_all_flags_zero_signal_and_missing_issues_for_review(tmp_path: Path) -> None:
    dest_dir = tmp_path / "newsletters"
    manifest_rows = [
        {  # confidently extracted
            "issue_id": "2023-12.pdf",
            "local_path": str(FIXTURES / "2023-12.pdf"),
            "season": 2023,
        },
        {  # no "state wise" section at all -> confidence 0.0
            "issue_id": "2019-11.pdf",
            "local_path": str(FIXTURES / "2019-11.pdf"),
            "season": 2019,
        },
        {  # not on disk -> quarantined, not silently dropped
            "issue_id": "missing.pdf",
            "local_path": str(tmp_path / "does-not-exist.pdf"),
            "season": 2022,
        },
    ]
    _write_manifest(dest_dir, manifest_rows)
    cfg = OmegaConf.create(
        {
            "paths": {"root": str(tmp_path)},
            "data": {"newsletter_sources": {"min_extraction_confidence": 0.6}},
        }
    )

    df = extract_all(dest_dir, cfg)

    assert set(df["issue_id"]) == {"2023-12.pdf"}  # only issue with any rows
    assert not df["needs_review"].any()  # its confidence (1.0) is above threshold

    review = pd.read_csv(tmp_path / "data" / "interim" / "groundtruth" / "manual_review.csv")
    assert set(review["issue_id"]) == {"2019-11.pdf", "missing.pdf"}
    assert (review["extraction_confidence"] == 0.0).all()
    assert (review["n_records_extracted"] == 0).all()

    interim_dir = tmp_path / "data" / "interim" / "groundtruth"
    roundtrip = pd.read_parquet(interim_dir / "raw_observations.parquet")
    assert len(roundtrip) == len(df)


# --- assign_validity_window: T-016 --------------------------------------


def _manifest(rows: list[dict[str, object]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["issue_id", "issue_date"])


def test_assign_validity_window_trusts_plausible_survey_date() -> None:
    df = pd.DataFrame(
        [{"record_id": "r0", "issue_id": "issue-a", "survey_date": date(2021, 12, 10)}]
    )
    manifest = _manifest([{"issue_id": "issue-a", "issue_date": date(2021, 12, 1)}])

    out = assign_validity_window(df, manifest)

    assert out.loc[0, "valid_from"] == date(2021, 12, 10)
    assert out.loc[0, "valid_to"] == date(2022, 1, 9)  # +30 days, the default
    assert not out.loc[0, "temporal_needs_review"]


def test_assign_validity_window_falls_back_to_issue_month_when_survey_date_missing() -> None:
    """The common case — 64% of the real extracted corpus has no survey_date
    at all. Falling back to the issue's own month is not an anomaly.
    """
    df = pd.DataFrame([{"record_id": "r0", "issue_id": "issue-a", "survey_date": None}])
    manifest = _manifest([{"issue_id": "issue-a", "issue_date": date(2021, 12, 15)}])

    out = assign_validity_window(df, manifest)

    assert out.loc[0, "valid_from"] == date(2021, 12, 1)  # issue_date normalized to day 1
    assert out.loc[0, "valid_to"] == date(2021, 12, 31)
    assert not out.loc[0, "temporal_needs_review"]


def test_assign_validity_window_rejects_implausible_survey_date() -> None:
    """Regression: real corpus case (issue `Jan.-2018Vol-23-1.pdf`) —
    `_dates_in`'s numeric-date regex extracted `1018-01-19` (an OCR/typo
    year) as a `survey_date`, ~365,000 days from the issue's actual month.
    Trusting it verbatim would produce a nonsensical thousand-year-wide
    window; this is the guard that must reject it.
    """
    df = pd.DataFrame(
        [{"record_id": "r0", "issue_id": "jan-2018", "survey_date": date(1018, 1, 19)}]
    )
    manifest = _manifest([{"issue_id": "jan-2018", "issue_date": date(2018, 1, 1)}])

    out = assign_validity_window(df, manifest)

    assert out.loc[0, "valid_from"] == date(2018, 1, 1)  # falls back to issue month
    assert out.loc[0, "valid_to"] == date(2018, 1, 31)
    assert out.loc[0, "temporal_needs_review"]  # flagged, not silently dropped


def test_assign_validity_window_year_off_survey_date_flagged() -> None:
    """Real corpus case (issue `2023-12`, Haryana & Punjab section):
    extracted `survey_date` is 2022-12-20, a full year before the issue's
    own month — the DoD's literal "ambiguous survey dating" case.
    """
    df = pd.DataFrame(
        [{"record_id": "r0", "issue_id": "dec-2023", "survey_date": date(2022, 12, 20)}]
    )
    manifest = _manifest([{"issue_id": "dec-2023", "issue_date": date(2023, 12, 1)}])

    out = assign_validity_window(df, manifest)

    assert out.loc[0, "valid_from"] == date(2023, 12, 1)
    assert out.loc[0, "temporal_needs_review"]


def test_assign_validity_window_raises_when_no_date_information_at_all() -> None:
    df = pd.DataFrame([{"record_id": "r0", "issue_id": "unknown-issue", "survey_date": None}])
    manifest = _manifest([{"issue_id": "unknown-issue", "issue_date": None}])

    with pytest.raises(MissingDataError, match="no_date_information"):
        assign_validity_window(df, manifest)


def test_assign_validity_window_invariant_valid_from_le_valid_to() -> None:
    df = pd.DataFrame(
        [
            {"record_id": "r0", "issue_id": "a", "survey_date": date(2020, 2, 5)},
            {"record_id": "r1", "issue_id": "a", "survey_date": None},
            {"record_id": "r2", "issue_id": "b", "survey_date": date(1018, 1, 19)},
        ]
    )
    manifest = _manifest(
        [
            {"issue_id": "a", "issue_date": date(2020, 2, 1)},
            {"issue_id": "b", "issue_date": date(2020, 3, 1)},
        ]
    )

    out = assign_validity_window(df, manifest)

    assert (out["valid_from"] <= out["valid_to"]).all()


def test_assign_validity_window_config_overrides_defaults() -> None:
    """`survey_window_days`/`survey_date_tolerance_days` are config-driven
    (`groundtruth.yaml`), not hardcoded — regression guard for that wiring.
    """
    df = pd.DataFrame([{"record_id": "r0", "issue_id": "a", "survey_date": date(2020, 3, 1)}])
    manifest = _manifest([{"issue_id": "a", "issue_date": date(2020, 1, 1)}])  # 60 days off
    cfg = OmegaConf.create(
        {
            "data": {
                "newsletter_sources": {"survey_date_tolerance_days": 90, "survey_window_days": 7}
            }
        }
    )

    out = assign_validity_window(df, manifest, cfg)

    assert out.loc[0, "valid_from"] == date(2020, 3, 1)  # trusted: within the widened tolerance
    assert out.loc[0, "valid_to"] == date(2020, 3, 8)  # 7-day window, not the 30-day default
    assert not out.loc[0, "temporal_needs_review"]
