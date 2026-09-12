"""Resumable, checksummed scene downloads — M03, ADR-0026, ADR-0028, T-025.

`download_scenes` fetches every not-yet-`"done"` row's product from CDSE,
resuming a partial file via HTTP Range, verifying integrity against the
STAC checksum extension when the source declares one, and quarantining
(never aborting) any single scene that can't be resolved, fetched, or
verified. C-04 stores no asset href — only the STAC item id (`scene_id`) —
so each scene's downloadable asset is resolved via `stac.get_item` at
download time, not carried in the inventory.
"""

from __future__ import annotations

import hashlib
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
import pystac
import requests
from omegaconf import DictConfig
from pystac_client import Client
from pystac_client.exceptions import APIError
from requests.adapters import HTTPAdapter

from pact.acquisition.stac import get_access_token, get_cdse_credentials, get_item, open_stac_client
from pact.core.constants import STAC_RETRY_POLICY
from pact.core.exceptions import PactError
from pact.core.logging import get_logger

_CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming chunks

# CDSE OAuth access tokens live ~600 s. Re-mint this far in (well under 600)
# so a token can't lapse between scenes on a long multi-GB batch.
_TOKEN_REFRESH_S = 420.0

# Multihash (https://multiformats.io/multihash/) prefix for sha2-256: one
# byte hash-function code 0x12, one byte digest length 0x20 (32 bytes) —
# both single-byte varints. STAC's checksum extension encodes
# `checksum:multihash` this way; any other algorithm code is left
# unrecognized rather than guessed.
_MULTIHASH_SHA256_PREFIX = "1220"
_MULTIHASH_SHA256_HEXLEN = len(_MULTIHASH_SHA256_PREFIX) + 64


def _dest_path(dest: Path, sensor: str, scene_id: str) -> Path:
    return dest / sensor / f"{scene_id}.zip"


def _data_asset(item: pystac.Item) -> pystac.Asset:
    """Pick the downloadable product asset off a STAC item.

    Prefers the STAC-spec `roles: ["data"]` convention over guessing a
    CDSE-specific asset key. Falls back to the sole asset when there's
    exactly one and none is role-tagged.

    Live-verified T-030: CDSE's `sentinel-1-grd` collection tags *three*
    `role="data"` assets on a real item (per-band COG `vv`/`vh` tiffs, plus
    the full SAFE archive under the `Product` key) -- the original
    "exactly one `data`-role asset" rule is ambiguous on real data, not just
    a theoretical edge case. The SAFE zip (`media_type="application/zip"`) is
    what every downstream consumer (`chain.py`'s `xarray_sentinel` opener)
    needs, not a single-band COG, so it wins when it's the sole zip among
    multiple `data`-role candidates.

    Raises:
        PactError (`reason_code="no_data_asset"`): zero, or more than one
            with no single zip to prefer — never guessed.
    """
    data_assets = [a for a in item.assets.values() if a.roles and "data" in a.roles]
    zip_assets = [a for a in data_assets if a.media_type == "application/zip"]
    if len(zip_assets) == 1:
        return zip_assets[0]
    if len(data_assets) == 1:
        return data_assets[0]
    if not data_assets and len(item.assets) == 1:
        return next(iter(item.assets.values()))
    raise PactError(
        f"No unambiguous data asset on STAC item {item.id!r} "
        f"({len(item.assets)} asset(s), {len(data_assets)} role='data').",
        stage="acquisition",
        record_id=item.id,
        reason_code="no_data_asset",
    )


def _expected_sha256(asset: pystac.Asset) -> str | None:
    """Decode `asset`'s STAC checksum extension field, sha2-256 only.

    Returns None (never fabricated) when the field is absent or encodes a
    different hash algorithm — verification against the source is then
    skipped for this asset rather than guessed.
    """
    multihash = asset.extra_fields.get("checksum:multihash")
    if not isinstance(multihash, str) or not multihash.startswith(_MULTIHASH_SHA256_PREFIX):
        return None
    if len(multihash) != _MULTIHASH_SHA256_HEXLEN:
        return None
    return multihash[len(_MULTIHASH_SHA256_PREFIX) :]


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _http_session() -> requests.Session:
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=STAC_RETRY_POLICY))
    return session


def _stream_download(url: str, token: str, path: Path) -> None:
    """Stream `url` to `path`, resuming from `path`'s current size via HTTP Range.

    A 200 response to a ranged request means the server ignored the range
    (no resume support) — the response body is the full file, so it
    overwrites rather than appends.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    resume_from = path.stat().st_size if path.exists() else 0
    headers = {"Authorization": f"Bearer {token}"}
    if resume_from:
        headers["Range"] = f"bytes={resume_from}-"

    with _http_session().get(url, headers=headers, stream=True, timeout=60) as response:
        if not response.ok:
            # 401/403 = the bearer token expired mid-batch (CDSE tokens live
            # ~600 s). Distinct reason_code so `download_scenes` can re-mint
            # and retry rather than quarantine a scene that is actually fine.
            auth = response.status_code in (401, 403)
            raise PactError(
                f"Download failed: HTTP {response.status_code} for {url}",
                stage="acquisition",
                reason_code="download_auth_expired" if auth else "download_http_error",
            )
        mode = "ab" if resume_from and response.status_code == 206 else "wb"
        with path.open(mode) as f:
            for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
                f.write(chunk)


def _download_one(scene_id: str, sensor: str, dest: Path, client: Client, token: str) -> str:
    """Download one scene, verifying checksum and retrying once on mismatch.

    Returns:
        The final local file's sha256 hex digest.

    Raises:
        PactError: the asset can't be resolved, the fetch fails, or the
            checksum still mismatches after one full re-fetch.
    """
    try:
        item = get_item(scene_id, sensor, client)
        asset = _data_asset(item)
        expected = _expected_sha256(asset)
        path = _dest_path(dest, sensor, scene_id)

        is_zip = asset.media_type == "application/zip"

        _stream_download(asset.href, token, path)
        actual = _sha256_of(path)
        bad_sum = expected is not None and actual != expected
        # No checksum on the CDSE asset (common for S2) means a truncated
        # transfer or an HTML error page silently passes as "done" -- and
        # then crashes preprocessing with a BadZipFile. Verify the archive
        # actually opens.
        bad_zip = is_zip and not zipfile.is_zipfile(path)
        if bad_sum or bad_zip:
            path.unlink()  # discard and re-fetch once from scratch
            _stream_download(asset.href, token, path)
            actual = _sha256_of(path)
            if expected is not None and actual != expected:
                path.unlink(missing_ok=True)
                raise PactError(
                    f"Checksum mismatch for {scene_id} persisted after retry.",
                    stage="acquisition",
                    record_id=scene_id,
                    reason_code="checksum_mismatch",
                )
            if is_zip and not zipfile.is_zipfile(path):
                path.unlink(missing_ok=True)
                raise PactError(
                    f"{scene_id} is not a valid zip archive after retry "
                    "(truncated transfer or an error page).",
                    stage="acquisition",
                    record_id=scene_id,
                    reason_code="corrupt_download",
                )
        return actual
    except PactError:
        raise
    except (APIError, requests.RequestException) as exc:
        raise PactError(
            f"Download failed for {scene_id}: {exc}",
            stage="acquisition",
            record_id=scene_id,
            reason_code="download_failed",
        ) from exc


def download_scenes(
    inv: pd.DataFrame,
    dest: Path,
    cfg: DictConfig,
    *,
    checkpoint: Callable[[pd.DataFrame], None] | None = None,
) -> pd.DataFrame:
    """Download every not-yet-`"done"` scene in `inv` to `dest`, resumably.

    For each row whose `download_status != "done"`: resolves the CDSE STAC
    asset for `scene_id`, streams it to `dest/<sensor>/<scene_id>.zip`
    (resuming via HTTP Range if a partial file already exists there from a
    prior interrupted run), and verifies it against the STAC checksum
    extension when the source declares one, retrying once from scratch on
    mismatch. Any single scene that can't be resolved, fetched, or
    verified is quarantined with a reason code (ADR-0028 rule 3) — it
    never aborts the rest of the batch, and stays eligible for a future
    `download_scenes` call to retry (quarantined rows are not skipped,
    only `"done"` rows are).

    Args:
        inv: C-04-shaped `DataFrame` (e.g. `filter_inventory`'s output).
        dest: Root download directory; scenes land at
            `dest/<sensor>/<scene_id>.zip` (`sensor` is C-04's actual
            `"sar"`/`"optical"` column).
        cfg: Composed config — declared by `02-MODULES.md`'s M03 API,
            unused by this implementation (same precedent as
            `search_s1`/`search_s2` in `stac.py`).
        checkpoint: Optional callback invoked with the current partial
            `inv` after every scene's status is finalized (done or
            quarantined) — not just once at the end. This module owns no
            disk I/O itself (`inventory.py`'s own precedent: "persisting
            is for whichever task next needs it on disk"); the caller
            supplies this to persist progress incrementally. Added live,
            2026-09-13 (`PROGRESS.md` "Live incident" / operator
            instruction: checkpoint downloads at least as finely as the
            inventory stage did) — a multi-hundred-scene batch losing all
            progress to one crash near the end is the same failure this
            fixed for `stage_inventory`, just at a much higher real cost
            per lost item (minutes of transfer, not seconds of search).

    Returns:
        `inv` with `download_status`, `checksum`, `quarantine_reason`
        updated per row. Column set, row order, and row count unchanged.

    Raises:
        PactError: CDSE credentials are missing/invalid — a stage-level
            failure (ADR-0028 rule 3), since no scene in the batch is
            reachable without them.
    """
    logger = get_logger(__name__)
    if not len(inv):
        return inv

    username, password = get_cdse_credentials()

    def _mint() -> tuple[str, Client, float]:
        tok = get_access_token(username, password)
        return tok, open_stac_client(tok), time.monotonic()

    token, client, minted_at = _mint()

    statuses = list(inv["download_status"])
    checksums = list(inv["checksum"])
    reasons: list[Any] = list(inv["quarantine_reason"])

    def _snapshot() -> pd.DataFrame:
        snap = inv.copy()
        snap["download_status"] = statuses
        snap["checksum"] = checksums
        snap["quarantine_reason"] = reasons
        return snap

    for i, (_, row) in enumerate(inv.iterrows()):
        if row["download_status"] == "done":
            continue
        # CDSE access tokens live ~600 s; a multi-GB batch outlasts one token
        # many times over. Refresh with margin before it can expire mid-scene.
        if time.monotonic() - minted_at > _TOKEN_REFRESH_S:
            token, client, minted_at = _mint()
        scene_id, sensor = str(row["scene_id"]), str(row["sensor"])
        try:
            checksums[i] = _download_one(scene_id, sensor, dest, client, token)
            statuses[i] = "done"
            reasons[i] = None
        except PactError as exc:
            if exc.reason_code == "download_auth_expired":
                # Token died mid-scene despite the proactive refresh (a slow
                # single scene). Re-mint once and retry before quarantining.
                token, client, minted_at = _mint()
                try:
                    checksums[i] = _download_one(scene_id, sensor, dest, client, token)
                    statuses[i] = "done"
                    reasons[i] = None
                    if checkpoint is not None:
                        checkpoint(_snapshot())
                    continue
                except PactError as retry_exc:
                    exc = retry_exc
            statuses[i] = "quarantined"
            reasons[i] = exc.reason_code or "download_failed"
            logger.info("download_scenes: quarantined %s (%s)", scene_id, reasons[i])
        if checkpoint is not None:
            checkpoint(_snapshot())

    out = inv.copy()
    out["download_status"] = statuses
    out["checksum"] = checksums
    out["quarantine_reason"] = reasons
    return out
