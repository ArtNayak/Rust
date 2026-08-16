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
    _dates_in,
    _match_header,
    _rust_in,
    _split_sections,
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
