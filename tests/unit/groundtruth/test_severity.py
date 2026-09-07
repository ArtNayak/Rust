"""Unit tests for `pact.groundtruth.severity` — T-013.

The ≥30-string table (DoD requirement, ADR-0010) is real vocabulary from
the live ICAR-IIWBR newsletter corpus (`data/raw/groundtruth/newsletters/
*.pdf`): 23 distinct `severity_raw` strings that `extract_newsletter`
(T-012) actually produces from those PDFs (harvested and hand-checked, see
T-013's PROGRESS.md plan), plus qualitative-word forms attested elsewhere
in the same PDFs or producible by `extract.py`'s own `_QUAL_RE` pattern
(`nil`, `negligible`, `mild`, `light`, `heavy`, `very low`/`very high`,
and "X to Y" ranges) — not invented strings.
"""

from __future__ import annotations

import pandas as pd
import pytest

from pact.core.exceptions import PactError
from pact.core.types import SeverityLevel
from pact.groundtruth.severity import (
    SEVERITY_VOCAB,
    normalize_severity,
    normalize_severity_table,
    parse_modified_cobb,
)

# --- normalize_severity against real newsletter strings ---------------------

# (raw_severity_string, expected_level) — 36 real strings total, all 5
# SeverityLevel values exercised. cobb_pct/host_response are derived via
# parse_modified_cobb, exactly as a real C-01-assembly caller would do.
_REAL_STRINGS: list[tuple[str, SeverityLevel]] = [
    # Modified-Cobb form, harvested from extract_newsletter() over the full
    # live corpus (23 distinct strings, 47 occurrences).
    ("0.1 %", SeverityLevel.TRACE),
    ("0.1%", SeverityLevel.TRACE),
    ("100S", SeverityLevel.SEVERE),
    ("10MS", SeverityLevel.LOW),
    ("10S", SeverityLevel.LOW),
    ("10S to 20S", SeverityLevel.LOW),
    ("20S", SeverityLevel.MODERATE),
    ("20S to 40S", SeverityLevel.MODERATE),
    ("20S-40S", SeverityLevel.MODERATE),
    ("30S", SeverityLevel.MODERATE),
    ("40MS", SeverityLevel.MODERATE),
    ("40S", SeverityLevel.SEVERE),
    ("5MS to 10S", SeverityLevel.LOW),
    ("5S", SeverityLevel.LOW),
    ("5S to 10S", SeverityLevel.LOW),
    ("5ms to 20S", SeverityLevel.LOW),
    ("60S", SeverityLevel.SEVERE),
    ("80 S", SeverityLevel.SEVERE),
    ("80S", SeverityLevel.SEVERE),
    # Qualitative form, harvested the same way.
    ("Low infestation", SeverityLevel.LOW),
    ("Severe", SeverityLevel.SEVERE),
    ("low", SeverityLevel.LOW),
    ("trace", SeverityLevel.TRACE),
    # Additional real vocabulary attested in the same PDFs / producible by
    # extract.py's _QUAL_RE, not covered by this corpus snapshot's output.
    ("nil", SeverityLevel.ABSENT),
    ("negligible", SeverityLevel.TRACE),
    ("mild", SeverityLevel.LOW),
    ("light", SeverityLevel.LOW),
    ("heavy", SeverityLevel.SEVERE),
    ("very low", SeverityLevel.TRACE),
    ("very high", SeverityLevel.SEVERE),
    ("moderate", SeverityLevel.MODERATE),
    ("high", SeverityLevel.SEVERE),
    ("moderate to high", SeverityLevel.SEVERE),
    ("low to moderate", SeverityLevel.MODERATE),
    ("trace to low", SeverityLevel.LOW),
    ("very low to low", SeverityLevel.LOW),
]


def test_at_least_30_real_strings_covered() -> None:
    assert len(_REAL_STRINGS) >= 30  # DoD's literal floor


@pytest.mark.parametrize("raw,expected_level", _REAL_STRINGS)
def test_normalize_severity_real_strings(raw: str, expected_level: SeverityLevel) -> None:
    cobb_pct, host_response = parse_modified_cobb(raw)
    level, confidence = normalize_severity(raw, cobb_pct, host_response)
    assert level == expected_level
    assert 0.0 <= confidence <= 1.0


def test_all_five_severity_levels_exercised() -> None:
    seen = {level for _, level in _REAL_STRINGS}
    assert seen == set(SeverityLevel)


# --- unmapped term raises, never defaults to ABSENT --------------------------


def test_unmapped_term_raises() -> None:
    with pytest.raises(PactError) as exc_info:
        normalize_severity("xyzzy nonsense phrase", None, None)
    assert exc_info.value.reason_code == "unmapped_severity_term"


def test_unmapped_term_never_silently_absent() -> None:
    # Regression guard: a `.get(raw, SeverityLevel.ABSENT)`-style
    # implementation would pass every other test in this file but return
    # ABSENT here instead of raising — this is the one that catches it.
    with pytest.raises(PactError):
        normalize_severity("completely unrecognized severity phrase", None, None)


def test_missing_severity_input_raises() -> None:
    with pytest.raises(PactError) as exc_info:
        normalize_severity(None, None, None)
    assert exc_info.value.reason_code == "missing_severity_input"


# --- parse_modified_cobb -----------------------------------------------------


def test_parse_modified_cobb_single_form() -> None:
    assert parse_modified_cobb("40S") == (40.0, "S")
    assert parse_modified_cobb("10MS") == (10.0, "MS")


def test_parse_modified_cobb_percent_without_letter() -> None:
    assert parse_modified_cobb("0.1 %") == (0.1, None)


def test_parse_modified_cobb_range_averages_and_takes_worse_letter() -> None:
    pct, letter = parse_modified_cobb("5MS to 10S")
    assert pct == 7.5
    assert letter == "S"  # from the larger (10) endpoint


def test_parse_modified_cobb_no_digits_returns_none() -> None:
    assert parse_modified_cobb("low") == (None, None)
    assert parse_modified_cobb("trace") == (None, None)


# --- CI thresholds, property/edge test ---------------------------------------


def test_normalize_severity_cobb_zero_is_absent() -> None:
    level, _ = normalize_severity(None, 0.0, "S")
    assert level == SeverityLevel.ABSENT


@pytest.mark.parametrize(
    "cobb_pct,host_response,expected",
    [
        (100.0, "R", SeverityLevel.MODERATE),  # CI = 100*0.2 = 20
        (100.0, "S", SeverityLevel.SEVERE),  # CI = 100
        (10.0, None, SeverityLevel.LOW),  # no host response -> CI = pct
    ],
)
def test_normalize_severity_host_response_scales_ci(
    cobb_pct: float, host_response: str | None, expected: SeverityLevel
) -> None:
    level, _ = normalize_severity(None, cobb_pct, host_response)
    assert level == expected


# --- SEVERITY_VOCAB is explicit and versioned --------------------------------


def test_severity_vocab_values_are_severity_levels() -> None:
    assert all(isinstance(v, SeverityLevel) for v in SEVERITY_VOCAB.values())


def test_severity_vocab_nonempty_and_keys_lowercase() -> None:
    assert len(SEVERITY_VOCAB) > 0
    assert all(k == k.casefold() for k in SEVERITY_VOCAB)


# --- normalize_severity_table (T-021, closes OBS-004) ------------------------


def test_normalize_severity_table_none_rust_type_gets_absent_without_parsing() -> None:
    df = pd.DataFrame([{"rust_type": "none", "severity_raw": None}])
    usable, quarantined = normalize_severity_table(df)
    assert len(quarantined) == 0
    assert usable.iloc[0]["severity_level"] == int(SeverityLevel.ABSENT)
    assert usable.iloc[0]["severity_confidence"] == 1.0
    assert usable.iloc[0]["cobb_pct"] is None


def test_normalize_severity_table_unmapped_term_quarantined_not_raised() -> None:
    df = pd.DataFrame(
        [
            {"rust_type": "yellow", "severity_raw": "20S"},  # known
            {"rust_type": "brown", "severity_raw": "gibberish"},  # unmapped
        ]
    )
    usable, quarantined = normalize_severity_table(df)
    assert len(usable) == 1
    assert len(quarantined) == 1
    assert usable.iloc[0]["severity_raw"] == "20S"
    assert quarantined.iloc[0]["reason_code"] == "unmapped_severity_term"


def test_normalize_severity_table_populates_cobb_and_host_response() -> None:
    df = pd.DataFrame([{"rust_type": "yellow", "severity_raw": "40S"}])
    usable, _ = normalize_severity_table(df)
    assert usable.iloc[0]["cobb_pct"] == 40.0
    assert usable.iloc[0]["host_response"] == "S"
    assert usable.iloc[0]["severity_level"] == int(SeverityLevel.SEVERE)  # CI = 40*1.0 >= 40


def test_normalize_severity_table_missing_severity_text_on_positive_is_quarantined() -> None:
    df = pd.DataFrame([{"rust_type": "yellow", "severity_raw": None}])
    usable, quarantined = normalize_severity_table(df)
    assert len(usable) == 0
    assert quarantined.iloc[0]["reason_code"] == "missing_severity_input"


def test_normalize_severity_table_positive_with_zero_severity_is_quarantined() -> None:
    """T-116: a rust type named but severity resolves to 0 ("0", "0S",
    "nil") contradicts C-01's `severity_level == 0 iff rust_type == "none"`."""
    df = pd.DataFrame(
        [
            {"rust_type": "brown", "severity_raw": "0"},
            {"rust_type": "yellow", "severity_raw": "nil"},
        ]
    )
    usable, quarantined = normalize_severity_table(df)
    assert len(usable) == 0
    assert list(quarantined["reason_code"]) == [
        "contradictory_zero_severity",
        "contradictory_zero_severity",
    ]


def test_normalize_severity_table_empty_input() -> None:
    df = pd.DataFrame(columns=["rust_type", "severity_raw"])
    usable, quarantined = normalize_severity_table(df)
    assert len(usable) == 0
    assert len(quarantined) == 0
    assert "severity_level" in usable.columns
