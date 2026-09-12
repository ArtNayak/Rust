"""Unit tests for `pact.acquisition.download` and `stac.get_item` — T-025.

No test touches the network (ADR-0024): CDSE auth, the STAC client, and
the HTTP session are all monkeypatched, same convention as `test_stac.py`.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pystac
import pytest
import requests
from omegaconf import DictConfig
from shapely.geometry import box, mapping

from pact.acquisition import download
from pact.acquisition.stac import get_item
from pact.core.exceptions import PactError

_CFG = DictConfig({})  # download_scenes doesn't read from cfg — see its docstring
_AOI = box(75.7, 30.8, 75.9, 31.0)

# C-04's column set, spelled out independently — same precedent as
# `test_revisit.py`/`test_inventory.py`.
_CONTRACT_COLUMNS = [
    "scene_id",
    "platform",
    "sensor",
    "acquisition_time",
    "relative_orbit",
    "pass_direction",
    "mode",
    "polarizations",
    "tile_id",
    "cloud_cover_pct",
    "footprint",
    "constellation_regime",
    "download_status",
    "checksum",
    "quarantine_reason",
]


def _inv(rows: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    for col in _CONTRACT_COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df


def _make_item(item_id: str, assets: dict[str, pystac.Asset]) -> pystac.Item:
    item = pystac.Item(
        id=item_id,
        geometry=mapping(_AOI),
        bbox=list(_AOI.bounds),
        datetime=datetime(2024, 1, 1, tzinfo=UTC),
        properties={},
    )
    for key, asset in assets.items():
        item.add_asset(key, asset)
    return item


def _patch_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(download, "get_cdse_credentials", lambda: ("u@example.com", "pw"))
    monkeypatch.setattr(download, "get_access_token", lambda u, p: "token-1")
    monkeypatch.setattr(download, "open_stac_client", lambda token: f"client({token})")


class _FakeResponse:
    def __init__(self, status_code: int, chunks: list[bytes]) -> None:
        self.status_code = status_code
        self.ok = status_code < 400
        self._chunks = chunks

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def iter_content(self, chunk_size: int) -> Any:
        yield from self._chunks


class _FakeSession:
    """Records every `.get()` call; `responder(headers) -> _FakeResponse`."""

    def __init__(self, responder: Any) -> None:
        self.calls: list[dict[str, Any]] = []
        self._responder = responder

    def get(self, url: str, headers: dict[str, str], stream: bool, timeout: int) -> _FakeResponse:
        self.calls.append({"url": url, "headers": dict(headers)})
        return self._responder(headers)


# --- download_scenes ---------------------------------------------------------


def test_download_scenes_empty_input() -> None:
    inv = _inv([]).iloc[0:0]
    result = download.download_scenes(inv, Path("/unused"), _CFG)
    assert len(result) == 0


def test_download_scenes_marks_done_and_records_checksum(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_auth(monkeypatch)
    content = b"scene-bytes-1234"
    item = _make_item("scene-a", {"prod": pystac.Asset(href="https://cdse/scene-a.zip")})
    monkeypatch.setattr(download, "get_item", lambda scene_id, sensor, client: item)
    monkeypatch.setattr(
        download, "_http_session", lambda: _FakeSession(lambda h: _FakeResponse(200, [content]))
    )

    inv = _inv(
        [{"scene_id": "scene-a", "sensor": "sar", "download_status": "pending", "checksum": None}]
    )
    result = download.download_scenes(inv, tmp_path, _CFG)

    row = result.iloc[0]
    assert row["download_status"] == "done"
    assert row["checksum"] == hashlib.sha256(content).hexdigest()
    assert row["quarantine_reason"] is None
    assert (tmp_path / "sar" / "scene-a.zip").read_bytes() == content


def test_download_scenes_checkpoints_after_every_scene_not_just_at_the_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Live incident, 2026-09-13 (PROGRESS.md): a batch that only persisted
    # progress once, at the very end, lost everything to a crash partway
    # through. The regression this guards: checkpoint must fire per scene.
    _patch_auth(monkeypatch)
    items = {
        "scene-a": _make_item("scene-a", {"prod": pystac.Asset(href="https://cdse/a.zip")}),
        "scene-b": _make_item("scene-b", {"prod": pystac.Asset(href="https://cdse/b.zip")}),
    }
    monkeypatch.setattr(download, "get_item", lambda scene_id, sensor, client: items[scene_id])
    monkeypatch.setattr(
        download, "_http_session", lambda: _FakeSession(lambda h: _FakeResponse(200, [b"x"]))
    )

    inv = _inv(
        [
            {"scene_id": "scene-a", "sensor": "sar", "download_status": "pending"},
            {"scene_id": "scene-b", "sensor": "sar", "download_status": "pending"},
        ]
    )
    snapshots: list[pd.DataFrame] = []
    download.download_scenes(inv, tmp_path, _CFG, checkpoint=lambda snap: snapshots.append(snap))

    assert len(snapshots) == 2, "one checkpoint call per scene, not one at the end"
    # After the first checkpoint, scene-a is already done but scene-b is not
    # -- proof the callback fires mid-batch, with the real partial state.
    first = snapshots[0].set_index("scene_id")
    assert first.loc["scene-a", "download_status"] == "done"
    assert first.loc["scene-b", "download_status"] == "pending"


def test_download_scenes_quarantines_a_zip_asset_that_isnt_a_zip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A zip asset with no checksum (common for CDSE S2): a truncated transfer
    # or an HTML error page would pass as "done" and then crash preprocessing
    # with BadZipFile. Verify the archive opens; quarantine if not.
    _patch_auth(monkeypatch)
    item = _make_item(
        "scene-a",
        {"prod": pystac.Asset(href="https://cdse/scene-a.zip", media_type="application/zip")},
    )
    monkeypatch.setattr(download, "get_item", lambda scene_id, sensor, client: item)
    monkeypatch.setattr(
        download,
        "_http_session",
        lambda: _FakeSession(lambda h: _FakeResponse(200, [b"<html>error</html>"])),
    )

    inv = _inv([{"scene_id": "scene-a", "sensor": "optical", "download_status": "pending"}])
    result = download.download_scenes(inv, tmp_path, _CFG)

    assert result.iloc[0]["download_status"] == "quarantined"
    assert result.iloc[0]["quarantine_reason"] == "corrupt_download"
    assert not (tmp_path / "optical" / "scene-a.zip").exists()  # discarded, not left


def test_download_scenes_skips_already_done_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_auth(monkeypatch)

    def _fail(*args: object, **kwargs: object) -> pystac.Item:
        raise AssertionError("get_item must not be called for an already-'done' row")

    monkeypatch.setattr(download, "get_item", _fail)

    inv = _inv(
        [
            {
                "scene_id": "scene-a",
                "sensor": "sar",
                "download_status": "done",
                "checksum": "abc123",
            }
        ]
    )
    result = download.download_scenes(inv, tmp_path, _CFG)
    assert result.iloc[0]["download_status"] == "done"
    assert result.iloc[0]["checksum"] == "abc123"


def test_download_scenes_resumes_after_simulated_interruption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DoD: 'Resumes correctly after simulated interruption.'"""
    _patch_auth(monkeypatch)
    chunk1, chunk2, chunk3 = b"AAAA", b"BBBB", b"CCCC"
    full_content = chunk1 + chunk2 + chunk3
    item = _make_item("scene-a", {"prod": pystac.Asset(href="https://cdse/scene-a.zip")})
    monkeypatch.setattr(download, "get_item", lambda scene_id, sensor, client: item)

    def _drop_connection(chunk_size: int) -> Any:
        yield chunk1
        yield chunk2
        raise requests.exceptions.ConnectionError("simulated interruption")

    class _InterruptedResponse(_FakeResponse):
        def __init__(self) -> None:
            self.status_code = 200
            self.ok = True

        def iter_content(self, chunk_size: int) -> Any:
            return _drop_connection(chunk_size)

    session_1 = _FakeSession(lambda h: _InterruptedResponse())
    monkeypatch.setattr(download, "_http_session", lambda: session_1)

    inv = _inv(
        [{"scene_id": "scene-a", "sensor": "sar", "download_status": "pending", "checksum": None}]
    )
    result_1 = download.download_scenes(inv, tmp_path, _CFG)

    partial_path = tmp_path / "sar" / "scene-a.zip"
    assert result_1.iloc[0]["download_status"] == "quarantined"
    assert result_1.iloc[0]["quarantine_reason"] == "download_failed"
    assert partial_path.read_bytes() == chunk1 + chunk2  # partial file survives, not deleted

    # Second call = a fresh process/run picking the same (still-quarantined,
    # not "done") row back up, resuming the on-disk partial file.
    def _resumed_response(headers: dict[str, str]) -> _FakeResponse:
        assert headers["Range"] == f"bytes={len(chunk1 + chunk2)}-"
        return _FakeResponse(206, [chunk3])

    session_2 = _FakeSession(_resumed_response)
    monkeypatch.setattr(download, "_http_session", lambda: session_2)

    result_2 = download.download_scenes(result_1, tmp_path, _CFG)
    assert result_2.iloc[0]["download_status"] == "done"
    assert result_2.iloc[0]["checksum"] == hashlib.sha256(full_content).hexdigest()
    assert partial_path.read_bytes() == full_content
    assert session_2.calls[0]["headers"]["Range"] == f"bytes={len(chunk1 + chunk2)}-"


def test_download_scenes_detects_checksum_mismatch_and_refetches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DoD: 'Corrupt download detected by checksum and re-fetched.'"""
    _patch_auth(monkeypatch)
    correct = b"the-real-bytes"
    wrong = b"corrupted-byte"
    expected_hex = hashlib.sha256(correct).hexdigest()
    asset = pystac.Asset(
        href="https://cdse/scene-a.zip", extra_fields={"checksum:multihash": "1220" + expected_hex}
    )
    item = _make_item("scene-a", {"prod": asset})
    monkeypatch.setattr(download, "get_item", lambda scene_id, sensor, client: item)

    attempts = {"n": 0}

    def _responder(headers: dict[str, str]) -> _FakeResponse:
        attempts["n"] += 1
        return _FakeResponse(200, [wrong if attempts["n"] == 1 else correct])

    monkeypatch.setattr(download, "_http_session", lambda: _FakeSession(_responder))

    inv = _inv(
        [{"scene_id": "scene-a", "sensor": "sar", "download_status": "pending", "checksum": None}]
    )
    result = download.download_scenes(inv, tmp_path, _CFG)

    assert attempts["n"] == 2  # one bad fetch, one re-fetch
    assert result.iloc[0]["download_status"] == "done"
    assert result.iloc[0]["checksum"] == expected_hex
    assert (tmp_path / "sar" / "scene-a.zip").read_bytes() == correct


def test_download_scenes_quarantines_persistent_checksum_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_auth(monkeypatch)
    expected_hex = hashlib.sha256(b"whatever-is-expected").hexdigest()
    asset = pystac.Asset(
        href="https://cdse/scene-a.zip", extra_fields={"checksum:multihash": "1220" + expected_hex}
    )
    item = _make_item("scene-a", {"prod": asset})
    monkeypatch.setattr(download, "get_item", lambda scene_id, sensor, client: item)
    monkeypatch.setattr(
        download,
        "_http_session",
        lambda: _FakeSession(lambda h: _FakeResponse(200, [b"always-wrong"])),
    )

    inv = _inv(
        [{"scene_id": "scene-a", "sensor": "sar", "download_status": "pending", "checksum": None}]
    )
    result = download.download_scenes(inv, tmp_path, _CFG)

    assert result.iloc[0]["download_status"] == "quarantined"
    assert result.iloc[0]["quarantine_reason"] == "checksum_mismatch"
    assert not (tmp_path / "sar" / "scene-a.zip").exists()  # deleted, not left corrupt


def test_download_scenes_quarantines_on_fetch_failure_other_rows_continue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-0028 rule 3: record-level failures quarantine, pipeline continues."""
    _patch_auth(monkeypatch)
    good_content = b"fine-bytes"
    good_item = _make_item("scene-b", {"prod": pystac.Asset(href="https://cdse/scene-b.zip")})

    def _get_item(scene_id: str, sensor: str, client: object) -> pystac.Item:
        if scene_id == "scene-a":
            raise PactError("not found", stage="acquisition", reason_code="scene_not_found")
        return good_item

    monkeypatch.setattr(download, "get_item", _get_item)
    monkeypatch.setattr(
        download,
        "_http_session",
        lambda: _FakeSession(lambda h: _FakeResponse(200, [good_content])),
    )

    inv = _inv(
        [
            {"scene_id": "scene-a", "sensor": "sar", "download_status": "pending"},
            {"scene_id": "scene-b", "sensor": "sar", "download_status": "pending"},
        ]
    )
    result = download.download_scenes(inv, tmp_path, _CFG)

    a, b = result.iloc[0], result.iloc[1]
    assert a["download_status"] == "quarantined"
    assert a["quarantine_reason"] == "scene_not_found"
    assert b["download_status"] == "done"
    assert b["checksum"] == hashlib.sha256(good_content).hexdigest()


def test_download_scenes_no_data_asset_quarantines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_auth(monkeypatch)
    item = _make_item(
        "scene-a",
        {
            "thumb": pystac.Asset(href="https://cdse/thumb.png"),
            "meta": pystac.Asset(href="https://cdse/meta.xml"),
        },
    )
    monkeypatch.setattr(download, "get_item", lambda scene_id, sensor, client: item)

    inv = _inv(
        [{"scene_id": "scene-a", "sensor": "sar", "download_status": "pending", "checksum": None}]
    )
    result = download.download_scenes(inv, tmp_path, _CFG)
    assert result.iloc[0]["download_status"] == "quarantined"
    assert result.iloc[0]["quarantine_reason"] == "no_data_asset"


def test_download_scenes_remints_token_and_retries_on_401(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 401 mid-batch = expired CDSE token → re-mint and retry, not quarantine."""
    tokens = iter(["token-1", "token-2"])
    n_mint = 0

    def _next_token(u: str, p: str) -> str:
        nonlocal n_mint
        n_mint += 1
        return next(tokens)

    monkeypatch.setattr(download, "get_cdse_credentials", lambda: ("u@example.com", "pw"))
    monkeypatch.setattr(download, "get_access_token", _next_token)
    monkeypatch.setattr(download, "open_stac_client", lambda token: f"client({token})")

    content = b"scene-bytes-after-refresh"
    item = _make_item("scene-a", {"prod": pystac.Asset(href="https://cdse/scene-a.zip")})
    monkeypatch.setattr(download, "get_item", lambda scene_id, sensor, client: item)

    def _responder(headers: dict[str, str]) -> _FakeResponse:
        # Stale token → 401; refreshed token → 200.
        if headers["Authorization"] == "Bearer token-1":
            return _FakeResponse(401, [])
        return _FakeResponse(200, [content])

    monkeypatch.setattr(download, "_http_session", lambda: _FakeSession(_responder))

    inv = _inv([{"scene_id": "scene-a", "sensor": "sar", "download_status": "pending"}])
    result = download.download_scenes(inv, tmp_path, _CFG)

    assert result.iloc[0]["download_status"] == "done"
    assert result.iloc[0]["quarantine_reason"] is None
    assert n_mint == 2  # initial + one re-mint
    assert (tmp_path / "sar" / "scene-a.zip").read_bytes() == content


# --- _data_asset / _expected_sha256 (pure helpers) ---------------------------


def test_data_asset_prefers_role_data() -> None:
    item = _make_item(
        "scene-a",
        {
            "thumb": pystac.Asset(href="https://cdse/thumb.png", roles=["thumbnail"]),
            "prod": pystac.Asset(href="https://cdse/prod.zip", roles=["data"]),
        },
    )
    assert download._data_asset(item).href == "https://cdse/prod.zip"


def test_data_asset_single_unroled_fallback() -> None:
    item = _make_item("scene-a", {"prod": pystac.Asset(href="https://cdse/prod.zip")})
    assert download._data_asset(item).href == "https://cdse/prod.zip"


def test_data_asset_prefers_zip_among_multiple_data_roled_assets() -> None:
    # Regression (T-030, live-verified): CDSE's real sentinel-1-grd items tag
    # per-band COG tiffs AND the full SAFE zip all role="data".
    item = _make_item(
        "scene-a",
        {
            "vv": pystac.Asset(
                href="https://cdse/vv.tif", roles=["data"], media_type="image/tiff; profile=cog"
            ),
            "vh": pystac.Asset(
                href="https://cdse/vh.tif", roles=["data"], media_type="image/tiff; profile=cog"
            ),
            "Product": pystac.Asset(
                href="https://cdse/prod.zip",
                roles=["data", "metadata", "archive"],
                media_type="application/zip",
            ),
        },
    )
    assert download._data_asset(item).href == "https://cdse/prod.zip"


def test_data_asset_ambiguous_raises() -> None:
    item = _make_item(
        "scene-a",
        {
            "a": pystac.Asset(href="https://cdse/a.zip"),
            "b": pystac.Asset(href="https://cdse/b.zip"),
        },
    )
    with pytest.raises(PactError, match="no_data_asset"):
        download._data_asset(item)


def test_expected_sha256_decodes_sha256_multihash() -> None:
    digest = hashlib.sha256(b"anything").hexdigest()
    asset = pystac.Asset(href="x", extra_fields={"checksum:multihash": "1220" + digest})
    assert download._expected_sha256(asset) == digest


def test_expected_sha256_none_when_field_absent() -> None:
    asset = pystac.Asset(href="x")
    assert download._expected_sha256(asset) is None


def test_expected_sha256_none_for_unrecognized_algorithm() -> None:
    # multihash code 0x11 (sha1), not the sha2-256 code this decodes.
    asset = pystac.Asset(href="x", extra_fields={"checksum:multihash": "1114" + "a" * 40})
    assert download._expected_sha256(asset) is None


# --- stac.get_item ------------------------------------------------------------


class _FakeSearchResult:
    def __init__(self, items: list[pystac.Item]) -> None:
        self._items = items

    def items(self) -> list[pystac.Item]:
        return self._items


class _FakeClient:
    def __init__(self, items: list[pystac.Item]) -> None:
        self._items = items

    def search(self, collections: list[str], ids: list[str]) -> _FakeSearchResult:
        return _FakeSearchResult(self._items)


def test_get_item_raises_on_unknown_sensor() -> None:
    with pytest.raises(PactError, match="unknown_sensor"):
        get_item("scene-a", "hyperspectral", client=_FakeClient([]))  # type: ignore[arg-type]


def test_get_item_raises_when_no_match() -> None:
    with pytest.raises(PactError, match="scene_not_found"):
        get_item("scene-a", "sar", client=_FakeClient([]))  # type: ignore[arg-type]


def test_get_item_raises_when_multiple_matches() -> None:
    dupes = [_make_item("scene-a", {}), _make_item("scene-a", {})]
    with pytest.raises(PactError, match="scene_not_found"):
        get_item("scene-a", "sar", client=_FakeClient(dupes))  # type: ignore[arg-type]


def test_get_item_returns_single_match() -> None:
    item = _make_item("scene-a", {})
    result = get_item("scene-a", "sar", client=_FakeClient([item]))  # type: ignore[arg-type]
    assert result.id == "scene-a"
