"""Newsletter collection — M02, T-011.

Downloads ICAR-IIWBR Wheat Crop Health Newsletter PDFs into
`data/raw/groundtruth/newsletters/` and builds a source manifest
(`manifest.csv`, columns: `issue_id, source, issue_date, volume, season,
url, retrieved_url, retrieval_date, checksum_sha256, local_path, bytes`).
Not a `05-DATA-CONTRACTS.md` contract — this is a raw-stage bookkeeping
artifact consumed within M02 itself by T-012, the same scoping as raw S1/S2
downloads (only the built `SceneInventory`, C-04, is contracted).

Two discovery paths (`configs/data/groundtruth.yaml`): the current site's
HTML archive pages (primary), and a Wayback Machine CDX fallback for issues
no longer hosted live — the pre-2023 archive lived on a domain that no
longer resolves (verified 2026-08-16) but is still fetchable through
web.archive.org. Extraction of newsletter *content* (severity, geography,
etc.) is T-012's job (`extract.py`); this module only collects and
inventories the raw PDFs.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import pandas as pd
import requests
from omegaconf import DictConfig

from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.core.manifest import hash_file
from pact.core.paths import get_paths

_HEADERS = {"User-Agent": "PACT-research-crawler/0.1 (wheat rust detection research)"}
_CDX_URL = "http://web.archive.org/cdx/search/cdx"

# Source newsletters report month-level dates, never a day — every parsed
# date is the 1st of the reported month. Includes typos observed in real
# filenames ("Febuary", "Februrary").
_MONTHS = {
    "jan": 1,
    "feb": 2,
    "febuary": 2,
    "februrary": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_MONTH_ALTS = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_RE = re.compile(rf"(?i)({_MONTH_ALTS})[a-z]*\.?[\s_-]*(\d{{4}})")
_VOLUME_RE = re.compile(r"(?i)vol[.\s-]*(\d+)")

_MANIFEST_COLUMNS = [
    "issue_id",
    "source",
    "issue_date",
    "volume",
    "season",
    "url",
    "retrieved_url",
    "retrieval_date",
    "checksum_sha256",
    "local_path",
    "bytes",
]


def parse_issue_metadata(url: str) -> dict[str, Any]:
    """Best-effort issue date/volume/season parsed from a PDF's filename.

    Args:
        url: PDF URL (or any string containing the filename); parsed from
            its basename, case-insensitively.

    Returns:
        `{"issue_date": date | None, "volume": str | None, "season": int |
        None}`. `issue_date`/`season` are `None`, never guessed, when the
        filename has no recognizable "<month> <4-digit year>" (ADR-0028 —
        no silent imputation). `volume` is best-effort only: the
        authoritative volume/issue lives inside the PDF text (T-012's job),
        not always in the filename.
    """
    name = Path(url).name
    issue_date: date | None = None
    date_match = _DATE_RE.search(name)
    if date_match:
        month = _MONTHS[date_match.group(1).lower()]
        year = int(date_match.group(2))
        issue_date = date(year, month, 1)
    volume_match = _VOLUME_RE.search(name)
    volume = volume_match.group(1) if volume_match else None
    season = _rabi_season(issue_date) if issue_date else None
    return {"issue_date": issue_date, "volume": volume, "season": season}


def _rabi_season(d: date) -> int:
    """Rabi season start year for a date (C-01: "2018-19" -> `2018`).

    A Rabi season runs sowing (~Nov) to harvest (~Apr-Jun); a date from
    July onward belongs to the season starting that same calendar year,
    a date before July belongs to the season that started the previous year.
    """
    return d.year if d.month >= 7 else d.year - 1


def _extract_pdf_links(html: str, base_url: str) -> list[str]:
    """Every `href="*.pdf"` in `html`, resolved against `base_url`. No network."""
    hrefs = re.findall(r'href=["\']([^"\']+\.pdf)["\']', html, re.IGNORECASE)
    return sorted({urljoin(base_url, h) for h in hrefs})


def _fetch_text(url: str) -> str:
    try:
        response = requests.get(url, timeout=30, headers=_HEADERS)
    except requests.RequestException as e:
        raise PactError(
            f"Failed to fetch {url}: {e}", stage="groundtruth_collect", reason_code="fetch_failed"
        ) from e
    if not response.ok:
        raise PactError(
            f"Failed to fetch {url}: HTTP {response.status_code}",
            stage="groundtruth_collect",
            reason_code="fetch_failed",
        )
    return response.text


def _wayback_candidates(domain: str, pattern: re.Pattern[str]) -> list[tuple[str, str]]:
    """Original URL + Wayback snapshot proxy URL for every archived PDF on
    `domain` matching `pattern`, via the CDX API. No network in tests
    (ADR-0024) — this is the one function that talks to web.archive.org.
    """
    params: dict[str, str | list[str]] = {
        "url": domain,
        "matchType": "domain",
        "filter": ["urlkey:.*\\.pdf$", "statuscode:200"],
        "collapse": "urlkey",
        "output": "json",
        "limit": "2000",
    }
    try:
        response = requests.get(_CDX_URL, params=params, timeout=45, headers=_HEADERS)
    except requests.RequestException as e:
        raise PactError(
            f"Wayback CDX query failed for {domain}: {e}",
            stage="groundtruth_collect",
            reason_code="cdx_failed",
        ) from e
    if not response.ok:
        raise PactError(
            f"Wayback CDX query failed for {domain}: HTTP {response.status_code}",
            stage="groundtruth_collect",
            reason_code="cdx_failed",
        )
    rows: list[list[str]] = response.json()
    if len(rows) <= 1:
        return []
    header, *records = rows
    idx = {name: i for i, name in enumerate(header)}
    out: list[tuple[str, str]] = []
    for record in records:
        original = record[idx["original"]]
        if not pattern.search(original):
            continue
        timestamp = record[idx["timestamp"]]
        out.append((original, f"https://web.archive.org/web/{timestamp}id_/{original}"))
    return out


def discover_issues(cfg: DictConfig) -> list[dict[str, str]]:
    """Find every candidate newsletter PDF across configured sources.

    Live pages (primary) are scraped first; the Wayback fallback fills in
    anything not already found live, keyed by parsed issue date — so a
    live copy always wins over an archived one. A source that can't be
    reached is logged and skipped, not fatal to the rest of discovery
    (ADR-0028: record/source-level failure quarantines, it doesn't abort).

    Args:
        cfg: Composed config with `data.newsletter_sources` (see
            `configs/data/groundtruth.yaml`: `live_pages`, `wayback_domain`,
            `filename_pattern`).

    Returns:
        List of `{"url", "retrieved_url", "source"}` dicts, one per
        candidate PDF matching `filename_pattern`.
    """
    logger = get_logger(__name__)
    src_cfg = cfg.data.newsletter_sources
    pattern = re.compile(src_cfg.filename_pattern, re.IGNORECASE)
    found: dict[str, dict[str, str]] = {}

    for page_url in src_cfg.live_pages:
        try:
            html = _fetch_text(page_url)
        except PactError as e:
            logger.warning("Skipping source page: %s", e)
            continue
        for pdf_url in _extract_pdf_links(html, page_url):
            if not pattern.search(pdf_url):
                continue
            meta = parse_issue_metadata(pdf_url)
            key = meta["issue_date"].isoformat() if meta["issue_date"] else pdf_url
            found.setdefault(
                key, {"url": pdf_url, "retrieved_url": pdf_url, "source": "iiwbr.org.in"}
            )

    try:
        for original, snapshot in _wayback_candidates(src_cfg.wayback_domain, pattern):
            meta = parse_issue_metadata(original)
            key = meta["issue_date"].isoformat() if meta["issue_date"] else original
            found.setdefault(
                key,
                {
                    "url": original,
                    "retrieved_url": snapshot,
                    "source": f"wayback:{src_cfg.wayback_domain}",
                },
            )
    except PactError as e:
        logger.warning("Skipping Wayback fallback: %s", e)

    return list(found.values())


def download_issue(
    entry: dict[str, str], dest_dir: Path, existing: pd.DataFrame | None = None
) -> dict[str, Any]:
    """Download one newsletter PDF and return its manifest row.

    Idempotent: if `existing` already has a row for this file and the file
    on disk still matches its recorded checksum, the download is skipped
    and the existing row is returned unchanged.

    Args:
        entry: One `discover_issues` result — `url`, `retrieved_url`, `source`.
        dest_dir: Directory PDFs are saved into; created if absent.
        existing: Prior manifest (for the idempotent skip), or `None`.

    Returns:
        One manifest row (see module docstring for columns).

    Raises:
        PactError: the download failed (network error or non-2xx status).
            The response is fully buffered before any file is written, so
            no partial file is ever left on disk.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = Path(entry["url"]).name
    local_path = dest_dir / filename

    if existing is not None and not existing.empty:
        prior = existing.loc[existing["local_path"] == str(local_path)]
        if (
            not prior.empty
            and local_path.exists()
            and hash_file(local_path) == prior.iloc[0]["checksum_sha256"]
        ):
            return {str(k): v for k, v in prior.iloc[0].items()}

    try:
        response = requests.get(entry["retrieved_url"], timeout=60, headers=_HEADERS)
    except requests.RequestException as e:
        raise PactError(
            f"Download failed for {entry['retrieved_url']}: {e}",
            stage="groundtruth_collect",
            reason_code="download_failed",
        ) from e
    if not response.ok:
        raise PactError(
            f"Download failed for {entry['retrieved_url']}: HTTP {response.status_code}",
            stage="groundtruth_collect",
            reason_code="download_failed",
        )

    local_path.write_bytes(response.content)
    meta = parse_issue_metadata(entry["url"])
    return {
        "issue_id": filename,
        "source": entry.get("source", ""),
        "issue_date": meta["issue_date"],
        "volume": meta["volume"],
        "season": meta["season"],
        "url": entry["url"],
        "retrieved_url": entry["retrieved_url"],
        "retrieval_date": datetime.now(UTC).date(),
        "checksum_sha256": hash_file(local_path),
        "local_path": str(local_path),
        "bytes": local_path.stat().st_size,
    }


def collect_newsletters(cfg: DictConfig) -> pd.DataFrame:
    """Discover, download, and inventory every retrievable newsletter issue.

    Writes `data/raw/groundtruth/newsletters/manifest.csv`. Idempotent
    re-runs (unchanged files are not re-downloaded). Individual issue-download
    failures are logged and skipped, not raised — the DoD is a best-effort,
    honestly-reported manifest, not an all-or-nothing batch (ADR-0028).

    Any existing manifest row whose `local_path` file is still present but
    wasn't rediscovered this run (e.g. added by hand — see T-011's Mehtaensis
    addendum in PROGRESS.md — or from a source page that was briefly
    unreachable) is carried over rather than dropped: this function must
    never silently strand a PDF without a manifest row.

    Args:
        cfg: Composed config with `paths.root` and `data.newsletter_sources`
            (see `configs/data/groundtruth.yaml`).

    Returns:
        The manifest as a DataFrame — every row corresponds to exactly one
        PDF on disk, and every PDF on disk has exactly one row (the DoD's
        "no PDF present without a manifest entry").
    """
    logger = get_logger(__name__)
    dest_dir = get_paths(cfg).raw / "groundtruth" / "newsletters"
    manifest_path = dest_dir / "manifest.csv"
    existing = pd.read_csv(manifest_path) if manifest_path.exists() else None

    rows: list[dict[str, Any]] = []
    for entry in discover_issues(cfg):
        try:
            rows.append(download_issue(entry, dest_dir, existing=existing))
        except PactError as e:
            logger.warning("Skipping newsletter issue: %s", e)

    manifest = pd.DataFrame(rows, columns=_MANIFEST_COLUMNS)
    if existing is not None and not existing.empty:
        still_on_disk = existing[existing["local_path"].apply(lambda p: Path(p).exists())]
        carried_over = still_on_disk[~still_on_disk["issue_id"].isin(manifest["issue_id"])]
        if not carried_over.empty:
            manifest = pd.concat([manifest, carried_over], ignore_index=True)
    manifest = manifest.sort_values("issue_date", na_position="last").reset_index(drop=True)
    dest_dir.mkdir(parents=True, exist_ok=True)
    manifest.to_csv(manifest_path, index=False)
    return manifest


def coverage_report(
    manifest: pd.DataFrame,
    season_start: int,
    season_end: int,
    min_fraction: float,
    expected_per_season: int,
) -> dict[str, Any]:
    """Per-season issue counts and coverage gaps (Q3, `08-OPEN-QUESTIONS.md`).

    Args:
        manifest: Output of `collect_newsletters`.
        season_start: First Rabi season start year to report (inclusive).
        season_end: Last Rabi season start year to report (inclusive).
        min_fraction: A season below `min_fraction * expected_per_season`
            issues is flagged for drop (Q3 default: 0.5).
        expected_per_season: Approximate issues per season (Nov-Mar,
            ~monthly), used as the coverage denominator.

    Returns:
        `{"by_season": {season: {"issue_count", "coverage_fraction",
        "drop"}}, "seasons_dropped": [...]}`. A season with zero retrieved
        issues still appears with `issue_count=0, drop=True` — never
        silently omitted from the report.
    """
    counts = manifest["season"].dropna().astype(int).value_counts().to_dict()
    by_season: dict[int, dict[str, Any]] = {}
    dropped: list[int] = []
    for season in range(season_start, season_end + 1):
        n = int(counts.get(season, 0))
        fraction = n / expected_per_season
        drop = fraction < min_fraction
        by_season[season] = {
            "issue_count": n,
            "coverage_fraction": round(fraction, 2),
            "drop": drop,
        }
        if drop:
            dropped.append(season)
    return {"by_season": by_season, "seasons_dropped": dropped}
