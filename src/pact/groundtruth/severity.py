"""Severity normalization — M02, T-013.

Turns a newsletter's raw severity text (`RawObservation.severity_raw` from
`extract.py`) into the 5-level ordinal `SeverityLevel` scale ADR-0010
defines, plus a parser confidence. ICAR-IIWBR newsletters report severity
two ways, both handled here:

- **Modified-Cobb form** — a leaf-area percentage, usually paired with a
  host-response letter (R/MR/MRMS/MS/S/HS), e.g. ``"40S"``, ``"0.1 %"``,
  ``"10S to 20S"``. `parse_modified_cobb` extracts `(cobb_pct,
  host_response)`; `normalize_severity` then classifies via the standard
  **Coefficient of Infection** convention (Peterson, Campbell & Hannah
  1948): ``CI = cobb_pct * host_response_multiplier``, binned into the
  5-level scale. See `SEVERITY_VOCAB_VERSION`'s docstring note and
  ADR-0010's "Vocabulary and mapping" addendum for the concrete numbers —
  no ADR pinned these before this task; the choice is recorded there.
- **Qualitative text** — ``"trace"``, ``"moderate to high"``, etc.
  Normalized (casefold, trailing "incidence"/"infestation"/"infection"
  stripped, whitespace collapsed) and looked up in `SEVERITY_VOCAB`. A
  ``"X to Y"`` range takes the more severe of the two mapped levels —
  conservative under uncertainty, matching ADR-0012's "never under-report
  disease" spirit.

**An unmapped term always raises `PactError` — it never defaults to
ABSENT** (ADR-0010, ADR-0028). Silently mapping an unrecognized string to
"no disease" would manufacture false negatives.
"""

from __future__ import annotations

import re

import pandas as pd

from pact.core.exceptions import PactError
from pact.core.types import SeverityLevel

# Bumped whenever a term is added to SEVERITY_VOCAB or a threshold below
# changes — ADR-0010 requires the vocabulary be "explicit, versioned".
SEVERITY_VOCAB_VERSION = "1.0"

# Bare qualitative terms actually attested in the ICAR-IIWBR newsletter
# corpus (data/raw/groundtruth/newsletters/*.pdf) — either as
# `extract.py`'s `_QUAL_RE` output (trace, low, moderate, high, severe,
# very low, very high) or as free text elsewhere in the same PDFs (nil,
# negligible, mild, light, heavy). "nil" is an explicit zero-severity
# report, distinct from silence (ADR-0012). "X to Y" ranges are not
# enumerated here — `normalize_severity` splits and resolves them against
# this base table (see module docstring).
SEVERITY_VOCAB: dict[str, SeverityLevel] = {
    "nil": SeverityLevel.ABSENT,
    "negligible": SeverityLevel.TRACE,
    "trace": SeverityLevel.TRACE,
    "very low": SeverityLevel.TRACE,
    "low": SeverityLevel.LOW,
    "mild": SeverityLevel.LOW,
    "light": SeverityLevel.LOW,
    "moderate": SeverityLevel.MODERATE,
    "high": SeverityLevel.SEVERE,
    "severe": SeverityLevel.SEVERE,
    "very high": SeverityLevel.SEVERE,
    "heavy": SeverityLevel.SEVERE,
}

# Modified-Cobb host-response multipliers, Peterson/Campbell/Hannah (1948)
# convention: Coefficient of Infection = cobb_pct * multiplier. HS
# (highly susceptible) is treated the same as S — both saturate at 1.0.
_HOST_RESPONSE_MULTIPLIER: dict[str, float] = {
    "R": 0.2,
    "MR": 0.4,
    "MRMS": 0.6,
    "MS": 0.8,
    "S": 1.0,
    "HS": 1.0,
}

# CI -> SeverityLevel bins. See ADR-0010's addendum for the rationale
# (chosen to land consistently with SEVERITY_VOCAB's qualitative terms).
_CI_THRESHOLDS: list[tuple[float, SeverityLevel]] = [
    (5.0, SeverityLevel.TRACE),
    (20.0, SeverityLevel.LOW),
    (40.0, SeverityLevel.MODERATE),
]

# Longest-alternative-first so "MRMS" isn't split into "MR" + leftover "MS".
_COBB_TOKEN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(MRMS|MR|MS|HS|R|S)?\s*%?", re.IGNORECASE)

_RANGE_SUFFIXES = ("incidence", "infestation", "infection")


def parse_modified_cobb(s: str) -> tuple[float | None, str | None]:
    """Extract `(cobb_pct, host_response)` from a modified-Cobb severity
    string.

    Handles a single percentage (with or without a host-response letter,
    with or without a trailing "%") and a two-endpoint range ("X to Y" or
    "X-Y"), which is common where a section spans several districts. For a
    range, `cobb_pct` is the mean of the two endpoints and `host_response`
    is the letter attached to the larger endpoint (the more severe side) —
    ties keep whichever endpoint carried a letter.

    Args:
        s: Raw severity text, e.g. ``"40S"``, ``"0.1 %"``,
            ``"10S to 20S"``.

    Returns:
        `(cobb_pct, host_response)`, `host_response` upper-cased. Both
        `None` if `s` contains no percentage (a qualitative string like
        ``"trace"`` — normalize via `SEVERITY_VOCAB` instead).
    """
    tokens = [
        (float(pct), letter.upper() if letter else None)
        for pct, letter in _COBB_TOKEN_RE.findall(s)
    ]
    if not tokens:
        return None, None
    if len(tokens) == 1:
        return tokens[0]
    # Range: take the two most extreme endpoints found (real severity_raw
    # strings only ever carry two: "X to Y" / "X-Y").
    lo, hi = min(tokens, key=lambda t: t[0]), max(tokens, key=lambda t: t[0])
    pct = round((lo[0] + hi[0]) / 2, 2)
    host_response = hi[1] or lo[1]
    return pct, host_response


def _cobb_pct_to_level(cobb_pct: float, host_response: str | None) -> SeverityLevel:
    if cobb_pct == 0:
        return SeverityLevel.ABSENT
    multiplier = _HOST_RESPONSE_MULTIPLIER.get(host_response, 1.0) if host_response else 1.0
    ci = cobb_pct * multiplier
    for upper, level in _CI_THRESHOLDS:
        if ci < upper:
            return level
    return SeverityLevel.SEVERE


def _normalize_text(raw: str) -> str:
    text = raw.strip().casefold()
    for suffix in _RANGE_SUFFIXES:
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip()
    return re.sub(r"\s+", " ", text)


def _vocab_lookup(term: str) -> SeverityLevel | None:
    if term in SEVERITY_VOCAB:
        return SEVERITY_VOCAB[term]
    if " to " in term:
        left, _, right = term.partition(" to ")
        left_level, right_level = _vocab_lookup(left.strip()), _vocab_lookup(right.strip())
        if left_level is not None and right_level is not None:
            return max(left_level, right_level)  # worse side wins — ADR-0012
    return None


def normalize_severity(
    raw: str | None, cobb_pct: float | None, host_response: str | None
) -> tuple[SeverityLevel, float]:
    """Classify a severity observation into `(SeverityLevel, confidence)`.

    Prefers the numeric modified-Cobb reading (`cobb_pct`/`host_response`,
    typically from `parse_modified_cobb(raw)`) when available — it's the
    more precise of the two forms newsletters use. Falls back to a
    `SEVERITY_VOCAB` lookup on `raw` otherwise.

    Args:
        raw: Verbatim severity text (`severity_raw`), for the vocabulary
            fallback path. May be `None` if only a parsed Cobb reading is
            available.
        cobb_pct: Leaf-area percentage, 0-100, if the modified-Cobb form
            was used.
        host_response: `R`/`MR`/`MRMS`/`MS`/`S`/`HS`, if reported alongside
            `cobb_pct`.

    Returns:
        `(level, confidence)`, `confidence` in [0, 1].

    Raises:
        PactError: `cobb_pct` is `None` and `raw` doesn't match any known
            vocabulary term (bare or "X to Y" range) — this record needs a
            `SEVERITY_VOCAB` extension, not a silent ABSENT default
            (ADR-0010).
    """
    if cobb_pct is not None:
        level = _cobb_pct_to_level(cobb_pct, host_response)
        return level, 0.95 if host_response else 0.8

    if raw is None:
        raise PactError(
            "normalize_severity called with no severity text and no Cobb reading",
            stage="groundtruth_severity",
            reason_code="missing_severity_input",
        )

    term = _normalize_text(raw)
    vocab_level = _vocab_lookup(term)
    if vocab_level is None:
        raise PactError(
            f"Unmapped severity term: {raw!r} (normalized: {term!r})",
            stage="groundtruth_severity",
            record_id=raw,
            reason_code="unmapped_severity_term",
        )
    confidence = 0.9 if term in SEVERITY_VOCAB else 0.75  # range combo costs confidence
    return vocab_level, confidence


_QUARANTINE_COLUMNS = ["severity_level", "severity_confidence", "cobb_pct", "host_response"]


def normalize_severity_table(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply `normalize_severity` per record, adding `severity_level` /
    `severity_confidence` / `cobb_pct` / `host_response` (C-01) to `df`.

    `rust_type == "none"` rows skip the parser entirely and get
    `SeverityLevel.ABSENT` / confidence `1.0` directly — C-01's invariant
    `severity_level == 0 iff rust_type == "none"`, and there is no severity
    text to parse for an explicit no-rust report. Every other row's
    `severity_raw` is parsed via `parse_modified_cobb` then classified via
    `normalize_severity`. An unmapped term, missing severity text on a
    positive record, or a **positive record whose severity resolves to zero**
    (`reason_code="contradictory_zero_severity"` — C-01 requires
    `severity_level == 0 iff rust_type == "none"`) is a **record-level**
    failure, not a stage failure (ADR-0028): that row is quarantined, not
    raised, so one bad string from a real corpus run can't abort the whole
    pipeline the way a bare `normalize_severity` call would.

    Args:
        df: Records with `rust_type` and `severity_raw` columns (C-01
            shape, e.g. `extract_all`'s output after geocoding/windowing).

    Returns:
        `(usable, quarantined)`. `usable` is `df` plus the four new
        columns, indexed as `df`, for every row `normalize_severity`
        could classify. `quarantined` is the dropped rows plus a
        `reason_code` column (`PactError.reason_code`).
    """
    if not len(df):
        empty_extra = {c: pd.Series(dtype="object") for c in _QUARANTINE_COLUMNS}
        usable = df.assign(**empty_extra)
        quarantined = df.assign(reason_code=pd.Series(dtype="object"))
        return usable, quarantined

    levels: list[int] = []
    confidences: list[float] = []
    cobb_pcts: list[float | None] = []
    host_responses: list[str | None] = []
    keep: list[bool] = []
    reasons: list[str | None] = []

    for _, row in df.iterrows():
        if row["rust_type"] == "none":
            levels.append(int(SeverityLevel.ABSENT))
            confidences.append(1.0)
            cobb_pcts.append(None)
            host_responses.append(None)
            keep.append(True)
            reasons.append(None)
            continue

        raw = row["severity_raw"]
        cobb_pct, host_response = parse_modified_cobb(raw) if raw else (None, None)
        try:
            level, confidence = normalize_severity(raw, cobb_pct, host_response)
        except PactError as exc:
            levels.append(int(SeverityLevel.ABSENT))  # placeholder value, row is dropped below
            confidences.append(0.0)
            cobb_pcts.append(cobb_pct)
            host_responses.append(host_response)
            keep.append(False)
            reasons.append(exc.reason_code)
            continue

        if level == SeverityLevel.ABSENT:
            # A rust type was named (row["rust_type"] != "none" — checked
            # above) but the severity text resolves to zero ("0", "0S",
            # "nil"). C-01's invariant is `severity_level == 0 iff
            # rust_type == "none"`; a positive-with-zero-severity record is
            # contradictory, not informative — quarantine, don't keep
            # (ADR-0028, same as an unmapped term).
            levels.append(int(SeverityLevel.ABSENT))
            confidences.append(0.0)
            cobb_pcts.append(cobb_pct)
            host_responses.append(host_response)
            keep.append(False)
            reasons.append("contradictory_zero_severity")
            continue

        levels.append(int(level))
        confidences.append(confidence)
        cobb_pcts.append(cobb_pct)
        host_responses.append(host_response)
        keep.append(True)
        reasons.append(None)

    out = df.copy()
    out["severity_level"] = levels
    out["severity_confidence"] = confidences
    out["cobb_pct"] = cobb_pcts
    out["host_response"] = host_responses
    keep_mask = pd.Series(keep, index=df.index)

    usable = out[keep_mask].copy()
    quarantined = out[~keep_mask].copy()
    quarantined["reason_code"] = pd.Series(reasons, index=df.index)[~keep_mask]
    return usable, quarantined
