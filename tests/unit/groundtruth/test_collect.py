"""Unit tests for `pact.groundtruth.collect` — T-011.

No test touches the network (ADR-0024, matching
`tests/unit/acquisition/test_stac.py`'s precedent): `requests.get` is
monkeypatched wherever `collect.py` would otherwise reach the network.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import PactError
from pact.groundtruth.collect import (
    _extract_pdf_links,
    collect_newsletters,
    coverage_report,
    download_issue,
    parse_issue_metadata,
)

# --- _extract_pdf_links -----------------------------------------------------


def test_extract_pdf_links_finds_all_hrefs() -> None:
    html = """
    <a href="/wp-content/uploads/2024/01/Wheat-Crop-Health-Newsletter-Jan-2024.pdf">Jan 2024</a>
    <a href='https://iiwbr.org.in/wp-content/uploads/Wheat-Crop-Health-Newsletter-Feb-2024.pdf'>Feb</a>
    <a href="/some/page/">not a pdf</a>
    """
    links = _extract_pdf_links(html, "https://iiwbr.org.in/crop-health-newsletter/")
    assert links == sorted(
        [
            "https://iiwbr.org.in/wp-content/uploads/2024/01/Wheat-Crop-Health-Newsletter-Jan-2024.pdf",
            "https://iiwbr.org.in/wp-content/uploads/Wheat-Crop-Health-Newsletter-Feb-2024.pdf",
        ]
    )


def test_extract_pdf_links_empty_when_none() -> None:
    assert (
        _extract_pdf_links("<html><body>no links here</body></html>", "https://example.com/") == []
    )


# --- parse_issue_metadata (real filenames found during T-011 research) -----


@pytest.mark.parametrize(
    ("filename", "expected_date", "expected_volume", "expected_season"),
    [
        ("Wheat-Crop-Health-Newsletter-Jan.-2023-final.pdf", date(2023, 1, 1), None, 2022),
        ("WCH-Newsletter-Dec.-2019.pdf", date(2019, 12, 1), None, 2019),
        ("Wheat-Crop-Health-Newsletter-Dec.-2017Vol-23.pdf", date(2017, 12, 1), "23", 2017),
        ("Crop-Health-News-Letter-MARCH-2026.pdf", date(2026, 3, 1), None, 2025),
        ("Wheat-Crop-Health-Newsletter-Februrary-2023-final.pdf", date(2023, 2, 1), None, 2022),
        ("WCHN-Nov.-2021.pdf", date(2021, 11, 1), None, 2021),
        (
            "for-Online-in-IIWBR-web-page-WHEAT-CROP-HEALTH-NEWSLETTERNov.2024.pdf",
            date(2024, 11, 1),
            None,
            2024,
        ),
    ],
)
def test_parse_issue_metadata_real_filenames(
    filename: str, expected_date: date, expected_volume: str | None, expected_season: int
) -> None:
    result = parse_issue_metadata(f"https://iiwbr.org.in/wp-content/uploads/2024/01/{filename}")
    assert result == {
        "issue_date": expected_date,
        "volume": expected_volume,
        "season": expected_season,
    }


@pytest.mark.parametrize(
    "filename",
    [
        "Wheat-Crop-Health-Newsletter-251-2019.pdf",  # volume/issue code, no month name
        "WCHN_-January_complete.pdf",  # month but no 4-digit year
    ],
)
def test_parse_issue_metadata_unparseable_returns_none_not_a_guess(filename: str) -> None:
    result = parse_issue_metadata(filename)
    assert result["issue_date"] is None
    assert result["season"] is None


# --- coverage_report ---------------------------------------------------------


def _manifest(seasons: list[int | None]) -> pd.DataFrame:
    return pd.DataFrame({"season": seasons})


def test_coverage_report_flags_season_below_threshold() -> None:
    manifest = _manifest([2022, 2022])  # 2 of 5 expected -> 40%, below 50%
    report = coverage_report(
        manifest, season_start=2022, season_end=2022, min_fraction=0.5, expected_per_season=5
    )
    assert report["by_season"][2022] == {"issue_count": 2, "coverage_fraction": 0.4, "drop": True}
    assert report["seasons_dropped"] == [2022]


def test_coverage_report_full_season_not_flagged() -> None:
    manifest = _manifest([2023] * 5)
    report = coverage_report(
        manifest, season_start=2023, season_end=2023, min_fraction=0.5, expected_per_season=5
    )
    assert report["by_season"][2023] == {"issue_count": 5, "coverage_fraction": 1.0, "drop": False}
    assert report["seasons_dropped"] == []


def test_coverage_report_missing_season_reported_as_zero_not_omitted() -> None:
    manifest = _manifest([2023])
    report = coverage_report(
        manifest, season_start=2018, season_end=2019, min_fraction=0.5, expected_per_season=5
    )
    assert report["by_season"][2018]["issue_count"] == 0
    assert report["by_season"][2018]["drop"] is True
    assert report["by_season"][2019]["issue_count"] == 0
    assert set(report["seasons_dropped"]) == {2018, 2019}


# --- download_issue -----------------------------------------------------------


class _FakeResponse:
    def __init__(
        self, ok: bool = True, status_code: int = 200, content: bytes = b"%PDF-1.4 fake"
    ) -> None:
        self.ok = ok
        self.status_code = status_code
        self.content = content


def test_download_issue_computes_checksum_and_writes_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "pact.groundtruth.collect.requests.get", lambda *a, **k: _FakeResponse(content=b"hello pdf")
    )
    entry = {
        "url": "https://iiwbr.org.in/.../Wheat-Crop-Health-Newsletter-Jan-2024.pdf",
        "retrieved_url": "https://iiwbr.org.in/.../Wheat-Crop-Health-Newsletter-Jan-2024.pdf",
        "source": "iiwbr.org.in",
    }
    row = download_issue(entry, tmp_path)
    assert Path(row["local_path"]).read_bytes() == b"hello pdf"
    assert row["checksum_sha256"] == __import__("hashlib").sha256(b"hello pdf").hexdigest()
    assert row["issue_date"] == date(2024, 1, 1)
    assert row["season"] == 2023


def test_download_issue_skips_when_already_present_with_matching_checksum(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_path = tmp_path / "Wheat-Crop-Health-Newsletter-Jan-2024.pdf"
    local_path.write_bytes(b"hello pdf")
    import hashlib

    existing = pd.DataFrame(
        [
            {
                "local_path": str(local_path),
                "checksum_sha256": hashlib.sha256(b"hello pdf").hexdigest(),
            }
        ]
    )
    calls: list[Any] = []
    monkeypatch.setattr("pact.groundtruth.collect.requests.get", lambda *a, **k: calls.append(1))
    entry = {
        "url": "https://iiwbr.org.in/.../Wheat-Crop-Health-Newsletter-Jan-2024.pdf",
        "retrieved_url": "https://iiwbr.org.in/.../Wheat-Crop-Health-Newsletter-Jan-2024.pdf",
        "source": "iiwbr.org.in",
    }
    download_issue(entry, tmp_path, existing=existing)
    assert calls == []  # network never touched — skip took effect


def test_download_issue_raises_on_http_error_no_partial_file_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "pact.groundtruth.collect.requests.get",
        lambda *a, **k: _FakeResponse(ok=False, status_code=404),
    )
    entry = {
        "url": "https://iiwbr.org.in/.../missing.pdf",
        "retrieved_url": "https://iiwbr.org.in/.../missing.pdf",
        "source": "iiwbr.org.in",
    }
    with pytest.raises(PactError, match="404"):
        download_issue(entry, tmp_path)
    assert list(tmp_path.iterdir()) == []


# --- collect_newsletters: the DoD's core invariant ----------------------------


def test_collect_newsletters_no_pdf_without_manifest_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entries = [
        {
            "url": f"https://iiwbr.org.in/.../Issue-{i}.pdf",
            "retrieved_url": f"https://iiwbr.org.in/.../Issue-{i}.pdf",
            "source": "iiwbr.org.in",
        }
        for i in range(3)
    ]
    monkeypatch.setattr("pact.groundtruth.collect.discover_issues", lambda cfg: entries)
    monkeypatch.setattr(
        "pact.groundtruth.collect.requests.get", lambda *a, **k: _FakeResponse(content=b"pdf bytes")
    )

    cfg = OmegaConf.create({"paths": {"root": str(tmp_path)}})
    manifest = collect_newsletters(cfg)

    dest_dir = tmp_path / "data" / "raw" / "groundtruth" / "newsletters"
    pdf_files = sorted(p.name for p in dest_dir.glob("*.pdf"))
    manifest_files = sorted(Path(p).name for p in manifest["local_path"])
    assert pdf_files == manifest_files
    assert len(pdf_files) == 3


def test_collect_newsletters_carries_over_hand_added_files_not_rediscovered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression guard: a manually-added manifest row (e.g. the Mehtaensis
    files added by hand in T-011) must survive a re-run even though
    discover_issues never finds it — a prior version of collect_newsletters
    overwrote the manifest with only this run's discoveries, stranding it.
    """
    dest_dir = tmp_path / "data" / "raw" / "groundtruth" / "newsletters"
    dest_dir.mkdir(parents=True)
    hand_added = dest_dir / "Mehtaensis-39-2-July-19.pdf"
    hand_added.write_bytes(b"hand added pdf")
    import hashlib

    manifest_path = dest_dir / "manifest.csv"
    pd.DataFrame(
        [
            {
                "issue_id": "Mehtaensis-39-2-July-19.pdf",
                "source": "mehtaensis",
                "issue_date": "2019-07-01",
                "volume": "39(2)",
                "season": 2018,
                "url": "user-provided",
                "retrieved_url": "user-provided",
                "retrieval_date": "2026-08-16",
                "checksum_sha256": hashlib.sha256(b"hand added pdf").hexdigest(),
                "local_path": str(hand_added),
                "bytes": len(b"hand added pdf"),
            }
        ]
    ).to_csv(manifest_path, index=False)

    monkeypatch.setattr("pact.groundtruth.collect.discover_issues", lambda cfg: [])
    cfg = OmegaConf.create({"paths": {"root": str(tmp_path)}})
    manifest = collect_newsletters(cfg)

    assert "Mehtaensis-39-2-July-19.pdf" in set(manifest["issue_id"])
    pdf_files = sorted(p.name for p in dest_dir.glob("*.pdf"))
    manifest_files = sorted(Path(p).name for p in manifest["local_path"])
    assert pdf_files == manifest_files  # still holds with the carried-over row


def test_collect_newsletters_skips_failed_downloads_without_raising(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entries = [
        {
            "url": "https://iiwbr.org.in/.../ok.pdf",
            "retrieved_url": "https://iiwbr.org.in/.../ok.pdf",
            "source": "iiwbr.org.in",
        },
        {
            "url": "https://iiwbr.org.in/.../broken.pdf",
            "retrieved_url": "https://iiwbr.org.in/.../broken.pdf",
            "source": "iiwbr.org.in",
        },
    ]
    monkeypatch.setattr("pact.groundtruth.collect.discover_issues", lambda cfg: entries)

    def _fake_get(url: str, *a: object, **k: object) -> _FakeResponse:
        if "broken" in url:
            return _FakeResponse(ok=False, status_code=500)
        return _FakeResponse(content=b"pdf bytes")

    monkeypatch.setattr("pact.groundtruth.collect.requests.get", _fake_get)
    cfg = OmegaConf.create({"paths": {"root": str(tmp_path)}})
    manifest = collect_newsletters(cfg)
    assert len(manifest) == 1
    assert manifest.iloc[0]["issue_id"] == "ok.pdf"
