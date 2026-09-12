"""CDSE authentication and STAC search — M03, ADR-0003, T-009, T-022.

Credential loading and OAuth2 token acquisition for the Copernicus Data
Space Ecosystem, plus `search_s1`/`search_s2` — the rest of M03's public
API declared in `02-MODULES.md`.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import date, datetime

import pystac
import requests
from omegaconf import DictConfig
from pystac_client import Client
from pystac_client.exceptions import APIError
from pystac_client.stac_api_io import StacApiIO
from shapely.geometry import Polygon, shape

from pact.core.constants import STAC_RETRY_POLICY
from pact.core.exceptions import PactError
from pact.core.types import PassDirection

_TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
)
_STAC_URL = "https://stac.dataspace.copernicus.eu/v1"
_CLIENT_ID = "cdse-public"  # CDSE's documented public client — no client secret

# (username, password) -> (token, monotonic expiry). Module-level, single
# process (ADR-0026: one operator, not a production platform). Found
# necessary live (2026-09-12): _search re-authenticated on every call --
# ~100 password-grant requests in 25 min against a real production-region
# search tripped CDSE's identity-service rate limit (403, not the already-
# handled 401-expiry case). See PROGRESS.md "Live incident".
_TOKEN_CACHE: dict[tuple[str, str], tuple[str, float]] = {}
_TOKEN_EXPIRY_MARGIN_S = 30.0

# CDSE STAC collection ids — live-verified 2026-08-18 (T-022). Sentinel-2
# L2A per `00-PROJECT-BRIEF.md`'s data sources (surface reflectance, not L1C).
_S1_COLLECTION = "sentinel-1-grd"
_S2_COLLECTION = "sentinel-2-l2a"

_ORBIT_STATE_TO_PASS_DIRECTION = {
    "ascending": PassDirection.ASCENDING,
    "descending": PassDirection.DESCENDING,
}

_SENSOR_TO_COLLECTION = {"sar": _S1_COLLECTION, "optical": _S2_COLLECTION}


def get_cdse_credentials() -> tuple[str, str]:
    """Read CDSE credentials from the environment.

    Never stored in code or config — `CDSE_USERNAME`/`CDSE_PASSWORD` must be
    set as OS environment variables (`07-CONVENTIONS.md`: "never commit
    credentials, .env").

    Returns:
        `(username, password)`.

    Raises:
        PactError: either variable is unset. Names which one, and where to
            register an account and set it.
    """
    username = os.environ.get("CDSE_USERNAME")
    password = os.environ.get("CDSE_PASSWORD")
    missing = [
        name
        for name, value in (("CDSE_USERNAME", username), ("CDSE_PASSWORD", password))
        if not value
    ]
    if missing:
        raise PactError(
            f"Missing {', '.join(missing)}. Register an account at "
            "https://dataspace.copernicus.eu/ and set the missing variable(s) "
            "as OS environment variables (never in code or committed files) "
            "before running acquisition.",
            stage="acquisition",
            reason_code="missing_cdse_credentials",
        )
    assert username is not None and password is not None  # narrowed by the check above
    return username, password


def get_access_token(username: str, password: str, *, force_refresh: bool = False) -> str:
    """Exchange CDSE credentials for an OAuth2 access token, cached until near-expiry.

    Uses CDSE's documented public-client Resource Owner Password
    Credentials grant (`client_id="cdse-public"`, no client secret).

    A still-valid cached token for this `(username, password)` is reused
    rather than requesting a new one — CDSE's identity endpoint rate-limits
    repeated password-grant requests (see `PROGRESS.md` "Live incident",
    2026-09-12: ~100 fresh-token calls in 25 min drew a 403).

    Args:
        username: CDSE account email.
        password: CDSE account password.
        force_refresh: Skip the cache and request a genuinely new token —
            for the caller that already knows its cached token is stale
            (`_search`'s 401-refresh path), never for a routine call.

    Returns:
        Bearer access token.

    Raises:
        PactError: authentication failed (bad credentials, unverified
            account, identity service unreachable). Message includes the
            HTTP status so the failure is actionable, never a bare
            `requests` traceback.
    """
    key = (username, password)
    if not force_refresh:
        cached = _TOKEN_CACHE.get(key)
        if cached is not None and cached[1] > time.monotonic():
            return cached[0]

    response = requests.post(
        _TOKEN_URL,
        data={
            "client_id": _CLIENT_ID,
            "username": username,
            "password": password,
            "grant_type": "password",
        },
        timeout=30,
    )
    if not response.ok:
        raise PactError(
            f"CDSE authentication failed: HTTP {response.status_code} {response.reason}. "
            "Check CDSE_USERNAME/CDSE_PASSWORD are correct and the account is verified.",
            stage="acquisition",
            reason_code="cdse_auth_failed",
        )
    body = response.json()
    token: str = body["access_token"]
    expires_in = float(body.get("expires_in", 300))
    _TOKEN_CACHE[key] = (token, time.monotonic() + expires_in - _TOKEN_EXPIRY_MARGIN_S)
    return token


def check_connectivity(cfg: DictConfig) -> int:
    """Run one live STAC search against CDSE to verify end-to-end access.

    Authenticates from env credentials, then queries the `sentinel-1-grd`
    STAC collection over `cfg.data.test_aoi`'s bbox and date range. Not part of
    the pytest suite — ADR-0024 forbids network access in tests. Run once,
    by hand, via `scripts/02_acquire.py`.

    Args:
        cfg: Composed config with a `data.test_aoi` block (`bbox: [west,
            south, east, north]`, `start`, `end`).

    Returns:
        Number of scenes matched — the DoD's "live query returns scenes for
        a test AOI".

    Raises:
        PactError: see `get_cdse_credentials`/`get_access_token`.
    """
    username, password = get_cdse_credentials()
    get_access_token(username, password)  # fail loud on bad auth before spending a query
    client = Client.open(_STAC_URL)
    search = client.search(
        collections=["sentinel-1-grd"],
        bbox=list(cfg.data.test_aoi.bbox),
        datetime=f"{cfg.data.test_aoi.start}/{cfg.data.test_aoi.end}",
    )
    return len(list(search.items()))


@dataclass(frozen=True)
class SceneMeta:
    """One matched STAC item — M03, feeds `inventory.build_inventory` (C-04, T-023).

    Carries only the fields obtainable from a STAC search response.
    `constellation_regime`, `download_status`, `checksum`, and
    `quarantine_reason` are C-04 (`SceneInventory`) columns computed or set
    later, by `build_inventory` (T-023) and `download_scenes` (T-025)
    respectively — not by search.

    Fields that don't apply to a scene's sensor (e.g. `tile_id` for SAR,
    `mode` for optical) are `None`, never fabricated (ADR-0028).
    """

    scene_id: str
    platform: str  # "S1A" | "S1C" | "S1D" | "S2A" | "S2B" | "S2C" — C-04
    sensor: str  # "sar" | "optical" — C-04
    acquisition_time: datetime  # UTC
    relative_orbit: int
    pass_direction: PassDirection | None  # SAR only
    mode: str | None  # "IW"; SAR only
    polarizations: tuple[str, ...] | None  # e.g. ("VV", "VH"); SAR only
    tile_id: str | None  # MGRS tile, e.g. "43REQ"; optical only
    cloud_cover_pct: float | None  # 0-100; optical only
    footprint: Polygon  # EPSG:4326, per the STAC item-geometry spec


def _platform_code(raw: str) -> str:
    """CDSE's lowercase STAC `platform` (`"sentinel-1a"`) to C-04's short code (`"S1A"`)."""
    return raw.replace("sentinel-", "S", 1).upper()


def _pass_direction(raw: str) -> PassDirection:
    try:
        return _ORBIT_STATE_TO_PASS_DIRECTION[raw]
    except KeyError:
        raise PactError(
            f"Unrecognized STAC 'sat:orbit_state' value {raw!r} — expected "
            "'ascending' or 'descending'. CDSE's STAC schema may have changed.",
            stage="acquisition",
            reason_code="unknown_orbit_state",
        ) from None


def _item_to_scene_meta(item: pystac.Item, sensor: str) -> SceneMeta:
    """Map one CDSE STAC item to `SceneMeta`. Property names live-verified 2026-08-18."""
    props = item.properties
    is_sar = sensor == "sar"
    assert item.datetime is not None  # every item in this catalogue carries a datetime

    pass_direction = mode = polarizations = None
    if is_sar:
        pass_direction = _pass_direction(props["sat:orbit_state"])
        mode = props.get("sar:instrument_mode")
        pols = props.get("sar:polarizations")
        polarizations = tuple(pols) if pols else None

    tile_id = cloud_cover_pct = None
    if not is_sar:
        grid_code = props.get("grid:code")
        tile_id = grid_code.removeprefix("MGRS-") if grid_code else None
        cloud_cover_pct = props.get("eo:cloud_cover")

    assert item.geometry is not None  # every item in this catalogue carries a geometry
    footprint = shape(item.geometry)
    assert isinstance(footprint, Polygon), (
        f"expected a Polygon footprint for {item.id!r}, got {type(footprint).__name__}"
    )

    return SceneMeta(
        scene_id=item.id,
        platform=_platform_code(props["platform"]),
        sensor=sensor,
        acquisition_time=item.datetime,
        relative_orbit=props["sat:relative_orbit"],
        pass_direction=pass_direction,
        mode=mode,
        polarizations=polarizations,
        tile_id=tile_id,
        cloud_cover_pct=cloud_cover_pct,
        footprint=footprint,
    )


def open_stac_client(token: str) -> Client:
    """Open a STAC client with the retry policy and bearer token attached.

    Not underscore-prefixed: shared within M03 (`download.py`'s `get_item`
    also needs an authenticated client), not just `stac.py`-internal.
    """
    stac_io = StacApiIO(
        headers={"Authorization": f"Bearer {token}"},
        max_retries=STAC_RETRY_POLICY,
    )
    return Client.open(_STAC_URL, stac_io=stac_io)


def _run_search(
    client: Client, collection: str, aoi: Polygon, start: date, end: date
) -> list[pystac.Item]:
    # OBS-015 (PROGRESS.md, T-038 live-check): a real district boundary can be
    # a MultiPolygon (e.g. one with an exclave) even though this function's
    # signature says Polygon -- callers do pass one. CDSE's STAC search WAF
    # rejects a MultiPolygon `intersects` body outright: HTTP 200 with an
    # HTML "Request Rejected" page instead of JSON, which crashes
    # pystac_client's JSON parser downstream with an unhelpful
    # JSONDecodeError. `.convex_hull` is always a single Polygon (a no-op for
    # an already-single-part aoi) -- a small, harmless search-area
    # overestimate for a multi-part aoi is the right trade here: this is a
    # discovery/inventory query, not the final per-pixel mask, and a few
    # extra candidate scenes near the gap between an exclave and its parent
    # district cost nothing but get filtered normally downstream.
    search = client.search(
        collections=[collection],
        intersects=aoi.convex_hull,
        datetime=f"{start.isoformat()}/{end.isoformat()}",
    )
    return list(search.items())  # pystac-client follows the STAC API's `next` links itself


def _search(
    collection: str, sensor: str, aoi: Polygon, start: date, end: date, cfg: DictConfig
) -> list[SceneMeta]:
    """Search one CDSE STAC collection, recovering from an expired token.

    `cfg` matches `02-MODULES.md`'s declared M03 signature for `search_s1`/
    `search_s2`; this implementation doesn't read from it — the collection
    id is fixed per function, and the retry policy is `core.constants`, not
    config (see `PROGRESS.md` T-022).

    Pagination is handled by `pystac_client` itself (it follows the STAC
    API's `next` links transparently — live-verified against a real,
    multi-page CDSE result this session). Rate limiting (HTTP 429) and
    transient 5xx are retried with backoff at the HTTP layer
    (`STAC_RETRY_POLICY`, live-verified to recover a real 429). A 401
    (expired access token) can't be fixed by retrying the same request, so
    it's handled here instead: refresh the token, reopen the client, and
    retry the whole search exactly once. A second 401 is a real auth
    failure, not expiry, and is raised.
    """
    username, password = get_cdse_credentials()
    token = get_access_token(username, password)
    client = open_stac_client(token)
    try:
        items = _run_search(client, collection, aoi, start, end)
    except APIError as exc:
        if getattr(exc, "status_code", None) != 401:
            raise
        token = get_access_token(username, password, force_refresh=True)  # cached one is stale
        client = open_stac_client(token)
        items = _run_search(client, collection, aoi, start, end)  # retry once; a 2nd failure raises
    return [_item_to_scene_meta(item, sensor) for item in items]


def search_s1(aoi: Polygon, start: date, end: date, cfg: DictConfig) -> list[SceneMeta]:
    """Search CDSE's `sentinel-1-grd` STAC collection.

    Args:
        aoi: Area of interest, EPSG:4326.
        start, end: Inclusive UTC date range.
        cfg: Composed config — declared by `02-MODULES.md`'s M03 API,
            unused by this implementation (see `_search`'s docstring).

    Returns:
        One `SceneMeta` per matched scene, in the order CDSE returns them.

    Raises:
        PactError: missing/invalid CDSE credentials, or an unrecognized
            `sat:orbit_state` value in the response.
    """
    return _search(_S1_COLLECTION, "sar", aoi, start, end, cfg)


def search_s2(aoi: Polygon, start: date, end: date, cfg: DictConfig) -> list[SceneMeta]:
    """Search CDSE's `sentinel-2-l2a` STAC collection. See `search_s1`."""
    return _search(_S2_COLLECTION, "optical", aoi, start, end, cfg)


def get_item(scene_id: str, sensor: str, client: Client) -> pystac.Item:
    """Look up one CDSE STAC item by its id.

    C-04 (`SceneInventory`) stores no asset href, only the STAC item id
    (`scene_id`) — `download.py` uses this to resolve a downloadable asset
    for an inventory row at download time.

    Args:
        scene_id: The STAC item id (C-04's primary key).
        sensor: `"sar"` | `"optical"` — selects which collection to search.
        client: An already-authenticated client (`open_stac_client`).

    Returns:
        The matching `pystac.Item`.

    Raises:
        PactError: `sensor` is unrecognized (`reason_code="unknown_sensor"`),
            or zero or more than one item matched `scene_id`
            (`reason_code="scene_not_found"` — C-04's PK should be unique).
    """
    try:
        collection = _SENSOR_TO_COLLECTION[sensor]
    except KeyError:
        raise PactError(
            f"Unrecognized sensor {sensor!r} — expected 'sar' or 'optical'.",
            stage="acquisition",
            record_id=scene_id,
            reason_code="unknown_sensor",
        ) from None

    items = list(client.search(collections=[collection], ids=[scene_id]).items())
    if len(items) != 1:
        raise PactError(
            f"Expected exactly 1 STAC item for scene_id={scene_id!r}, found {len(items)}.",
            stage="acquisition",
            record_id=scene_id,
            reason_code="scene_not_found",
        )
    return items[0]
