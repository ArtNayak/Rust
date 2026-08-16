"""Newsletter content extraction — M02, T-012.

Turns each newsletter PDF's free-text "state wise" crop-health section into
one `RawObservation` row per state/region paragraph. This is a heuristic,
regex-based extractor, not an NLP model — the newsletters span 2017-2026
with no stable layout, mixing Hindi and English, prose and tables. The
extractor is deliberately conservative: it only pulls out what a small set
of well-tested patterns can find (state, district mentions, survey dates,
rust type + raw severity text, variety codes), and it never infers
`rust_type == "none"` from silence (ADR-0028) — only from an explicit
negation ("no incidence of rust", "free from ... rust") found in the text.

Confidence is computed **per issue**, not per record (matches C-01's
`extraction_confidence` docstring: "0-1, per-issue"): the fraction of
recognized state sections that yielded at least one concrete signal
(a date, district, rust mention, or variety). Issues below
`min_extraction_confidence` (`configs/data/groundtruth.yaml`) are never
dropped — every extracted row stays in the raw table with `needs_review`
set, and the issue is additionally listed in `manual_review.csv` so a human
can read the source PDF directly.

Output is a raw-stage bookkeeping artifact, not yet contract C-01
(`SurveillanceRecord`) — severity normalization (T-013) and geocoding
(T-015) still need to run before the table matches that contract. Written
to `data/interim/groundtruth/{raw_observations.parquet,manual_review.csv}`,
same non-contract scoping as `collect.py`'s `manifest.csv` (T-011).

`assign_validity_window` (T-016) also lives here: it turns the extracted
`survey_date` (a specific day, when the extractor found one) plus the
issue's own publication month into C-01's `valid_from`/`valid_to` window —
the same "extraction ambiguity" this module already owns, just resolved
against calendar time instead of against text.

ponytail: section-splitting and field extraction are regex heuristics with
a real, measurable ceiling (see `_scan_sections`/`_split_sections`) — not a
learned parser. Upgrade path if precision matters more than this: hand-label
a sample via the manual-review CSV and either tighten patterns against it or
swap in a small NER model once enough labels exist.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any, TypedDict

import pandas as pd
import pdfplumber
from omegaconf import DictConfig

from pact.core.exceptions import MissingDataError, PactError
from pact.core.logging import get_logger
from pact.core.paths import get_paths

# A newsletter issue below this fraction of usably-parsed state sections is
# routed to manual review rather than trusted. Matches the documented
# default in `configs/data/groundtruth.yaml: data.newsletter_sources.
# min_extraction_confidence` — callers should pass that value explicitly;
# this is only the fallback when they don't.
_DEFAULT_CONFIDENCE_THRESHOLD = 0.6

# T-016 temporal validity window defaults — see `groundtruth.yaml`'s
# `newsletter_sources.survey_window_days`/`survey_date_tolerance_days` for
# the source comment; these are only the fallback when a caller doesn't
# pass `cfg`.
_DEFAULT_SURVEY_WINDOW_DAYS = 30
_DEFAULT_SURVEY_DATE_TOLERANCE_DAYS = 60

# The real "state wise crop health" section (the only part of the issue this
# extractor targets) always follows one of these two intro phrases in every
# format variant seen across 2017-2026 issues. Text before the anchor is
# generic advisory/summary boilerplate — scanning it produces false
# positives (aggregate tables, disease-management templates repeated
# verbatim every issue) rather than real observations, so it is skipped
# entirely. No anchor found -> nothing to extract -> confidence 0.0.
# [\s-]* (not \s*) between "state" and "wise": the 2026-format issues
# (Volume 31(3-5)) spell it "state-wise" (hyphenated), which a plain \s*
# never matches — that silently zeroed out three consecutive issues before
# this fix (see PROGRESS.md Observed issues).
_ANCHOR_RE = re.compile(r"state[\s-]*wise|crop\s*health\s*report", re.IGNORECASE)

_STATE_NAMES = sorted(
    [
        "Jammu and Kashmir",
        "Jammu & Kashmir",
        "Himachal Pradesh",
        "Uttar Pradesh",
        "Madhya Pradesh",
        "West Bengal",
        "Uttarakhand",
        "Chhattisgarh",
        "Maharashtra",
        "Karnataka",
        "Rajasthan",
        "Jharkhand",
        "Haryana",
        "Gujarat",
        "Punjab",
        "Bihar",
        "Delhi",
        "Jammu",
        "Ladakh",
    ],
    key=len,
    reverse=True,  # longest first so "Jammu and Kashmir" wins over "Jammu"
)
_STATE_ALT = "|".join(re.escape(s) for s in _STATE_NAMES)
_STATE_CANON = {s.lower(): s for s in _STATE_NAMES}
# A section header is a line that is *only* one state name, or two joined by
# "and"/"&" (newsletters routinely report "Haryana and Punjab" together).
_HEADER_RE = re.compile(rf"^(?:{_STATE_ALT})(?:\s*(?:and|&)\s*(?:{_STATE_ALT}))?$", re.IGNORECASE)

_DATE_NUM_RE = re.compile(r"\b(\d{1,2})[.\-](\d{1,2})[.\-](\d{4})\b")

# ponytail: free-text district lists, not a gazetteer lookup — occasionally
# captures a trailing clause instead of a district name (e.g. "district
# Jaipur to know the status of..."). Nullable/best-effort field, not tied to
# any invariant; upgrade path is validating candidates against T-014's
# boundary shapefile once that task lands (T-012 doesn't depend on it).
_DISTRICT_PATTERNS = [
    re.compile(r"districts?\s+(?:of|in)\s+([A-Z][\w,\s.&]+?)(?=[.\n]|\s+(?:on|for|were|was)\b)"),
    re.compile(r"districts?\s+([A-Z][\w,\s.&]+?)(?=[.\n]|\s+(?:on|enroute|were|was)\b)"),
    re.compile(r"([A-Z][\w.]+(?:,\s*[A-Z][\w.]+)*(?:\s+and\s+[A-Z][\w.]+)?)\s+districts?\b"),
]

_VARIETY_RE = re.compile(
    r"\b(?:DBW|HD|PBW|WH|HS|HI|GW|MP|UAS|VL|RAJ|MACS|NIAW|DDK|HW|CG|PDW|DDW|HPW|CBW|NW)"
    r"\s?-?\d{2,4}\b",
    re.IGNORECASE,
)

# Rust-type keywords in priority order, mapped to C-01's `rust_type` enum.
# "leaf rust"/"brown rust" is Puccinia triticina, "stem rust"/"black rust"
# is P. graminis, "yellow rust"/"stripe rust" is P. striiformis.
_RUST_TERMS = [
    ("yellow rust", "yellow"),
    ("stripe rust", "yellow"),
    ("brown rust", "brown"),
    ("leaf rust", "brown"),
    ("stem rust", "black"),
    ("black rust", "black"),
]
_NEGATION_RE = re.compile(r"\b(no|not|free from|free of|without)\b")
# An explicit observation verb/noun — a rust term mentioned without one of
# these (e.g. "yellow rust hot spot locations", describing a place rather
# than reporting a finding) is ambiguous, not positive evidence.
_POSITIVE_CUE_RE = re.compile(
    r"\b(observed|noticed|recorded|found|reported|noted|detected|incidence|"
    r"infection|infested|infestation|affected|prevalent|occurrence)\b",
    re.IGNORECASE,
)

_PCT_RE = re.compile(r"\d{1,3}(?:\.\d+)?\s*(?:-|to)\s*\d{1,3}(?:\.\d+)?\s*%|\d{1,3}(?:\.\d+)?\s*%")
_COBB_RE = re.compile(
    r"\b\d{1,3}\s*(?:MS|MR|S|R)\b(?:\s*(?:to|-)\s*\d{1,3}\s*(?:MS|MR|S|R)\b)?", re.IGNORECASE
)
_QUAL_RE = re.compile(
    r"\b(?:very\s+low|very\s+high|low|moderate|high|severe|trace)"
    r"(?:\s+to\s+(?:very\s+low|very\s+high|low|moderate|high|severe|trace))?"
    r"\s*(?:incidence|infestation|infection)?\b",
    re.IGNORECASE,
)

_OBSERVATION_COLUMNS = [
    "record_id",
    "issue_id",
    "source",
    "state",
    "district",
    "survey_date",
    "season",
    "rust_type",
    "severity_raw",
    "variety",
    "extraction_confidence",
    "needs_review",
]


class RawObservation(TypedDict):
    state: str
    district: str | None
    survey_date: date | None
    rust_type: str | None
    severity_raw: str | None
    variety: str | None
    extraction_confidence: float


def _pdf_text(pdf: Path) -> str:
    """Concatenated page text. Any parse failure -> `PactError` (ADR-0028:
    record-level failure, quarantined by the caller, not a stage abort).
    """
    try:
        with pdfplumber.open(pdf) as doc:
            return "\n".join(page.extract_text() or "" for page in doc.pages)
    except Exception as e:
        raise PactError(
            f"Failed to read PDF text from {pdf}: {e}",
            stage="groundtruth_extract",
            reason_code="pdf_parse_failed",
        ) from e


def _match_header(line: str) -> str | None:
    """Canonical state name(s) if `line` is exactly a state-section header,
    else `None`. Two conjoined states (e.g. "Haryana and Punjab") return
    both joined by " & " — the text genuinely covers both together and
    splitting it further would fabricate an attribution the source doesn't
    make.
    """
    stripped = line.strip()
    if not stripped or not _HEADER_RE.match(stripped):
        return None
    found = re.findall(_STATE_ALT, stripped, re.IGNORECASE)
    names: list[str] = []
    for f in found:
        canon = _STATE_CANON[f.lower()]
        if canon not in names:
            names.append(canon)
    return " & ".join(names)


def _split_sections(text: str) -> list[tuple[str, str]]:
    """`(state, body_text)` per recognized state-header paragraph, scanning
    only the region after the "state wise" / "crop health report" anchor
    (see module docstring). Empty if no anchor is found.
    """
    anchor = _ANCHOR_RE.search(text)
    if not anchor:
        return []
    sections: list[tuple[str, str]] = []
    current_state: str | None = None
    buf: list[str] = []
    for line in text[anchor.end() :].split("\n"):
        header = _match_header(line)
        if header:
            if current_state is not None and buf:
                sections.append((current_state, "\n".join(buf)))
            current_state = header
            buf = []
        elif current_state is not None:
            buf.append(line)
    if current_state is not None and buf:
        sections.append((current_state, "\n".join(buf)))
    return sections


def _dates_in(body: str) -> list[date]:
    out: list[date] = []
    for d, m, y in _DATE_NUM_RE.findall(body):
        try:
            out.append(date(int(y), int(m), int(d)))
        except ValueError:
            continue  # not a real calendar date — skip rather than guess
    return out


def _clean_tokens(raw: str) -> list[str]:
    tokens = re.split(r",|\band\b|&", raw)
    out: list[str] = []
    for t in tokens:
        t = t.strip(" .\n\t")
        if len(t) >= 3 and t not in out:
            out.append(t)
    return out


def _districts_in(body: str) -> str | None:
    found: list[str] = []
    for pattern in _DISTRICT_PATTERNS:
        for m in pattern.finditer(body):
            for tok in _clean_tokens(m.group(1)):
                if tok not in found:
                    found.append(tok)
    return "; ".join(found[:8]) if found else None


def _varieties_in(body: str) -> str | None:
    found = sorted({v.upper().replace(" ", "") for v in _VARIETY_RE.findall(body)})
    return ", ".join(found) if found else None


def _find_severity(sentence: str) -> str | None:
    for pattern in (_PCT_RE, _COBB_RE, _QUAL_RE):
        m = pattern.search(sentence)
        if m:
            return m.group(0).strip()
    return None


def _rust_in(body: str) -> tuple[str | None, str | None]:
    """`(rust_type, severity_raw)` for one section's text.

    `rust_type` is `None` (not `"none"`) unless the text explicitly negates
    rust — absence of a mention is never treated as absence of disease
    (ADR-0028, M02 failure modes).
    """
    positive: set[str] = set()
    negated = False
    severity_raw: str | None = None
    for sentence in re.split(r"(?<=[.!?])\s+", body):
        low = sentence.lower()
        if "rust" not in low:
            continue
        # Negation ("... rust was not found", "no incidence of ... rust")
        # routinely trails the term rather than preceding it, so it's
        # checked over the whole sentence, not just the text before "rust".
        # Negation always wins over a co-occurring positive cue in the same
        # sentence ("free from ... rust infection" contains "infection").
        is_negated = bool(_NEGATION_RE.search(low))
        is_evidenced = bool(_POSITIVE_CUE_RE.search(low))
        matched_specific = False
        for term, rust_type in _RUST_TERMS:
            if term in low:
                matched_specific = True
                if is_negated:
                    negated = True
                elif is_evidenced:
                    positive.add(rust_type)
                    if severity_raw is None:
                        severity_raw = _find_severity(sentence)
                # else: term mentioned with neither cue (e.g. "yellow rust
                # hot spot locations") — ambiguous, not counted either way.
        if not matched_specific and is_negated:
            negated = True  # bare "no incidence of rust", no type qualifier
    if positive:
        return ("mixed" if len(positive) > 1 else next(iter(positive))), severity_raw
    if negated:
        return "none", None  # explicit negation; no severity was reported
    return None, None


def extract_newsletter(pdf: Path) -> list[RawObservation]:
    """One `RawObservation` per recognized state-section paragraph in `pdf`.

    Every row carries the same `extraction_confidence` (per-issue, per
    C-01's contract note) — the fraction of recognized sections that
    produced at least one concrete signal (date, district, rust mention, or
    variety). No sections found -> empty list (the caller is responsible
    for still recording the issue at confidence 0.0, never silently
    dropping it — see `extract_all`).

    Args:
        pdf: Path to one newsletter PDF.

    Returns:
        Best-effort structured rows. See module docstring for what "raw"
        means here — not yet contract C-01.
    """
    text = _pdf_text(pdf)
    sections = _split_sections(text)
    if not sections:
        return []

    rows: list[RawObservation] = []
    n_signal = 0
    for state, body in sections:
        district = _districts_in(body)
        dates = _dates_in(body)
        variety = _varieties_in(body)
        rust_type, severity_raw = _rust_in(body)
        if district or dates or rust_type or variety:
            n_signal += 1
        rows.append(
            RawObservation(
                state=state,
                district=district,
                survey_date=dates[0] if dates else None,
                rust_type=rust_type,
                severity_raw=severity_raw,
                variety=variety,
                extraction_confidence=0.0,  # patched below once known
            )
        )
    confidence = round(n_signal / len(sections), 2)
    for row in rows:
        row["extraction_confidence"] = confidence
    return rows


def flag_low_confidence(
    df: pd.DataFrame, threshold: float = _DEFAULT_CONFIDENCE_THRESHOLD
) -> pd.DataFrame:
    """Rows whose issue-level `extraction_confidence` is below `threshold`
    — the subset that needs manual review rather than automated trust.
    """
    return df[df["extraction_confidence"] < threshold]


def extract_all(newsletter_dir: Path, cfg: DictConfig) -> pd.DataFrame:
    """Extract every issue in `newsletter_dir`'s manifest (from
    `collect_newsletters`, T-011).

    Writes `data/interim/groundtruth/raw_observations.parquet` (every row,
    including low-confidence ones — never dropped, ADR-0028) and
    `manual_review.csv` (one row per issue below
    `cfg.data.newsletter_sources.min_extraction_confidence`, for a human to
    read the source PDF directly).

    A PDF that fails to parse, or is missing from disk, is treated as
    confidence 0.0 and listed for review rather than aborting the run
    (record-level failure, ADR-0028) — it contributes zero rows, not a
    silent gap: it always appears in `manual_review.csv`.

    Args:
        newsletter_dir: Directory holding `manifest.csv` and the PDFs
            (`collect_newsletters`'s output directory).
        cfg: Composed config with `data.newsletter_sources.
            min_extraction_confidence` (see `configs/data/groundtruth.yaml`).

    Returns:
        The raw observation table — not yet contract C-01 (see module
        docstring).
    """
    logger = get_logger(__name__)
    manifest = pd.read_csv(newsletter_dir / "manifest.csv")
    threshold = float(
        cfg.data.newsletter_sources.get("min_extraction_confidence", _DEFAULT_CONFIDENCE_THRESHOLD)
    )

    all_rows: list[dict[str, Any]] = []
    issue_confidence: dict[str, float] = {}
    for _, issue in manifest.iterrows():
        issue_id = issue["issue_id"]
        pdf_path = Path(issue["local_path"])
        if not pdf_path.exists():
            logger.warning("Skipping missing newsletter PDF for issue %s", issue_id)
            issue_confidence[issue_id] = 0.0
            continue
        try:
            records = extract_newsletter(pdf_path)
        except PactError as e:
            logger.warning("Extraction failed for issue %s: %s", issue_id, e)
            issue_confidence[issue_id] = 0.0
            continue
        issue_confidence[issue_id] = records[0]["extraction_confidence"] if records else 0.0
        for seq, record in enumerate(records):
            row: dict[str, Any] = dict(record)
            row["record_id"] = f"{issue_id}_{seq}"
            row["issue_id"] = issue_id
            row["source"] = "iiwbr"
            row["season"] = issue["season"]
            all_rows.append(row)

    df = pd.DataFrame(all_rows, columns=_OBSERVATION_COLUMNS)
    low_conf_record_ids = set(flag_low_confidence(df, threshold)["record_id"])
    df["needs_review"] = df["record_id"].isin(low_conf_record_ids)

    review_rows = [
        {
            "issue_id": issue_id,
            "extraction_confidence": conf,
            "n_records_extracted": int((df["issue_id"] == issue_id).sum()),
        }
        for issue_id, conf in issue_confidence.items()
        if conf < threshold
    ]
    review_df = pd.DataFrame(
        review_rows, columns=["issue_id", "extraction_confidence", "n_records_extracted"]
    )

    dest_dir = get_paths(cfg).interim / "groundtruth"
    dest_dir.mkdir(parents=True, exist_ok=True)
    review_df.to_csv(dest_dir / "manual_review.csv", index=False)
    df.to_parquet(dest_dir / "raw_observations.parquet", index=False)
    return df


def _as_date(value: Any) -> date | None:
    """Normalize `value` to a plain `date`, or `None` if absent.

    Handles every representation a date can take after a parquet/CSV round
    trip: a `datetime.date`, a `pandas.Timestamp`, an ISO date string, or a
    missing marker (`None`/`NaN`/`NaT`).
    """
    if value is None or pd.isna(value):
        return None
    if isinstance(value, date) and not isinstance(value, pd.Timestamp):
        return value
    return pd.Timestamp(value).date()


def assign_validity_window(
    df: pd.DataFrame, manifest: pd.DataFrame, cfg: DictConfig | None = None
) -> pd.DataFrame:
    """Assign a `[valid_from, valid_to]` temporal window to every record — a
    survey is informative over a window, not an instant (M02 failure modes,
    C-01's `valid_from`/`valid_to`).

    Derivation rule (see `groundtruth.yaml`'s `newsletter_sources.
    survey_window_days`/`survey_date_tolerance_days` for the source
    comment):

    1. `issue_start` = the issue's own reporting month (`issue_date` looked
       up from `manifest` by `issue_id`, normalized to day 1 —
       `collect.py`'s `parse_issue_metadata` never parses a real day, only
       month + year).
    2. If the record's `survey_date` (from `extract_newsletter`'s body-text
       extraction) is present and within `survey_date_tolerance_days` of
       `issue_start`, it anchors the window — it's a real, specific
       observation day. Otherwise (missing, or implausibly far from the
       issue's own month — a typo year or a stale reference) the window
       falls back to `issue_start`, which is always grounded in real
       metadata. A `survey_date` that was present but rejected sets
       `temporal_needs_review=True`; a merely-absent one does not (that is
       the expected, common case, not an anomaly).
    3. `valid_from = anchor`, `valid_to = anchor + survey_window_days` — the
       finding is treated as the best available estimate of ground
       condition for one newsletter cycle, forward-only (backdating would
       fabricate information about conditions before the observation).

    Args:
        df: Rows with at least `issue_id` and `survey_date` columns
            (`extract_all`'s or `geocode_table`'s output).
        manifest: `collect_newsletters`'s manifest (`issue_id`,
            `issue_date`).
        cfg: Composed config with `data.newsletter_sources.
            survey_window_days`/`survey_date_tolerance_days`. `None` uses
            the module defaults.

    Returns:
        `df` with `valid_from`, `valid_to` (both `date`, never null — C-01)
        and `temporal_needs_review` (bool) added.

    Raises:
        MissingDataError: A record has neither a plausible `survey_date`
            nor a resolvable `issue_date` — no anchor can be derived
            without fabricating one (ADR-0028, R7: fail loud, never impute).
    """
    sources = cfg.data.newsletter_sources if cfg is not None else {}
    window_days = int(sources.get("survey_window_days", _DEFAULT_SURVEY_WINDOW_DAYS))
    tolerance_days = int(
        sources.get("survey_date_tolerance_days", _DEFAULT_SURVEY_DATE_TOLERANCE_DAYS)
    )
    issue_dates = manifest.set_index("issue_id")["issue_date"]

    valid_from: list[date] = []
    valid_to: list[date] = []
    needs_review: list[bool] = []
    for _, row in df.iterrows():
        survey_date = _as_date(row.get("survey_date"))
        issue_date = _as_date(issue_dates.get(row["issue_id"]))
        issue_start = issue_date.replace(day=1) if issue_date is not None else None

        if survey_date is not None and (
            issue_start is None or abs((survey_date - issue_start).days) <= tolerance_days
        ):
            anchor, flagged = survey_date, False
        elif issue_start is not None:
            anchor, flagged = issue_start, survey_date is not None
        else:
            raise MissingDataError(
                "No survey_date or resolvable issue_date; cannot derive a "
                "temporal validity window without fabricating one.",
                stage="groundtruth_temporal",
                record_id=str(row.get("record_id")),
                reason_code="no_date_information",
            )

        valid_from.append(anchor)
        valid_to.append(anchor + timedelta(days=window_days))
        needs_review.append(flagged)

    result = df.copy()
    result["valid_from"] = valid_from
    result["valid_to"] = valid_to
    result["temporal_needs_review"] = needs_review
    return result
