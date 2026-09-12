"""Unit tests for `pact.acquisition.stac` — credential loading, the auth
error-response shape, STAC item-to-`SceneMeta` mapping, and the 401
refresh-and-retry wiring. No test touches the network (ADR-0024);
`check_connectivity`, `search_s1`, and `search_s2` are verified manually,
live, via `scripts/02_acquire.py`.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pystac
import pytest
from omegaconf import DictConfig
from pystac_client.exceptions import APIError
from shapely.geometry import MultiPolygon, Polygon, box, mapping

from pact.acquisition.stac import (
    _TOKEN_CACHE,
    _item_to_scene_meta,
    _platform_code,
    _run_search,
    get_access_token,
    get_cdse_credentials,
    search_s1,
)
from pact.core.exceptions import PactError
from pact.core.types import PassDirection

_AOI = box(75.7, 30.8, 75.9, 31.0)
_ACQUISITION_TIME = datetime(2023, 1, 10, 13, 4, 25, tzinfo=UTC)
_CFG = DictConfig({})  # search_s1/search_s2 don't read from cfg — see stac.py's docstring


@pytest.fixture(autouse=True)
def _clear_token_cache() -> None:
    # _TOKEN_CACHE is module-level state (deliberately, to survive across
    # calls within one real run) -- must not leak between tests.
    _TOKEN_CACHE.clear()


def _make_item(properties: dict[str, object]) -> pystac.Item:
    return pystac.Item(
        id="test-item",
        geometry=mapping(_AOI),
        bbox=list(_AOI.bounds),
        datetime=_ACQUISITION_TIME,
        properties=properties,
    )


def test_get_cdse_credentials_raises_when_both_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CDSE_USERNAME", raising=False)
    monkeypatch.delenv("CDSE_PASSWORD", raising=False)
    with pytest.raises(PactError, match="CDSE_USERNAME.*CDSE_PASSWORD"):
        get_cdse_credentials()


def test_get_cdse_credentials_raises_when_password_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CDSE_USERNAME", "user@example.com")
    monkeypatch.delenv("CDSE_PASSWORD", raising=False)
    with pytest.raises(PactError, match="CDSE_PASSWORD"):
        get_cdse_credentials()


def test_get_cdse_credentials_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CDSE_USERNAME", "user@example.com")
    monkeypatch.setenv("CDSE_PASSWORD", "hunter2")
    assert get_cdse_credentials() == ("user@example.com", "hunter2")


def test_get_access_token_raises_clear_error_on_401(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeResponse:
        ok = False
        status_code = 401
        reason = "Unauthorized"

        def json(self) -> dict[str, str]:
            raise AssertionError("must not be called on a failed response")

    def _fake_post(*args: object, **kwargs: object) -> _FakeResponse:
        return _FakeResponse()

    monkeypatch.setattr("pact.acquisition.stac.requests.post", _fake_post)
    with pytest.raises(PactError, match="401"):
        get_access_token("user@example.com", "wrong-password")


def _fake_token_post(calls: list[int], expires_in: float = 300.0):
    class _FakeResponse:
        ok = True

        def json(self) -> dict[str, object]:
            calls.append(1)
            return {"access_token": f"token-{len(calls)}", "expires_in": expires_in}

    def _post(*args: object, **kwargs: object) -> _FakeResponse:
        return _FakeResponse()

    return _post


def test_get_access_token_reuses_a_still_valid_cached_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    monkeypatch.setattr("pact.acquisition.stac.requests.post", _fake_token_post(calls))

    first = get_access_token("user@example.com", "hunter2")
    second = get_access_token("user@example.com", "hunter2")

    assert first == second
    assert len(calls) == 1  # the second call hit the cache, not the network


def test_get_access_token_force_refresh_bypasses_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr("pact.acquisition.stac.requests.post", _fake_token_post(calls))

    first = get_access_token("user@example.com", "hunter2")
    second = get_access_token("user@example.com", "hunter2", force_refresh=True)

    assert first != second
    assert len(calls) == 2


def test_get_access_token_refetches_after_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        "pact.acquisition.stac.requests.post", _fake_token_post(calls, expires_in=60.0)
    )

    fake_now = [1000.0]
    monkeypatch.setattr("pact.acquisition.stac.time.monotonic", lambda: fake_now[0])

    first = get_access_token("user@example.com", "hunter2")
    fake_now[0] += 60.0  # past expiry (60s TTL - 30s margin = expires at +30s)
    second = get_access_token("user@example.com", "hunter2")

    assert first != second
    assert len(calls) == 2


def test_get_access_token_cache_is_keyed_per_credential(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr("pact.acquisition.stac.requests.post", _fake_token_post(calls))

    get_access_token("user@example.com", "hunter2")
    get_access_token("other@example.com", "hunter2")

    assert len(calls) == 2  # different username -> not a cache hit


# --- _platform_code ---------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("sentinel-1a", "S1A"),
        ("sentinel-1c", "S1C"),
        ("sentinel-1d", "S1D"),
        ("sentinel-2a", "S2A"),
        ("sentinel-2b", "S2B"),
        ("sentinel-2c", "S2C"),
    ],
)
def test_platform_code_maps_sentinel_ids(raw: str, expected: str) -> None:
    assert _platform_code(raw) == expected


# --- _item_to_scene_meta -----------------------------------------------------

_SAR_PROPS = {
    "platform": "sentinel-1a",
    "sat:relative_orbit": 100,
    "sat:orbit_state": "ascending",
    "sar:instrument_mode": "IW",
    "sar:polarizations": ["VV", "VH"],
}

_OPTICAL_PROPS = {
    "platform": "sentinel-2a",
    "sat:relative_orbit": 5,
    "grid:code": "MGRS-43REQ",
    "eo:cloud_cover": 0.06,
}


def test_item_to_scene_meta_sar() -> None:
    scene = _item_to_scene_meta(_make_item(_SAR_PROPS), sensor="sar")
    assert scene.scene_id == "test-item"
    assert scene.platform == "S1A"
    assert scene.sensor == "sar"
    assert scene.acquisition_time == _ACQUISITION_TIME
    assert scene.relative_orbit == 100
    assert scene.pass_direction == PassDirection.ASCENDING
    assert scene.mode == "IW"
    assert scene.polarizations == ("VV", "VH")
    # optical-only fields never fabricated for a SAR scene
    assert scene.tile_id is None
    assert scene.cloud_cover_pct is None
    assert isinstance(scene.footprint, Polygon)


def test_item_to_scene_meta_optical() -> None:
    scene = _item_to_scene_meta(_make_item(_OPTICAL_PROPS), sensor="optical")
    assert scene.platform == "S2A"
    assert scene.sensor == "optical"
    assert scene.relative_orbit == 5
    assert scene.tile_id == "43REQ"
    assert scene.cloud_cover_pct == 0.06
    # SAR-only fields never fabricated for an optical scene
    assert scene.pass_direction is None
    assert scene.mode is None
    assert scene.polarizations is None


def test_item_to_scene_meta_unknown_orbit_state_raises() -> None:
    props = {**_SAR_PROPS, "sat:orbit_state": "sideways"}
    with pytest.raises(PactError, match="sideways"):
        _item_to_scene_meta(_make_item(props), sensor="sar")


# --- search_s1 / search_s2: pagination is pystac-client's own job (verified
# live, `scripts/02_acquire.py`); these test only the 401 refresh-and-retry
# wiring this task adds on top, offline. -------------------------------------


# --- _run_search: OBS-015, MultiPolygon AOI / CDSE WAF ----------------------


class _FakeSearch:
    def items(self) -> list[pystac.Item]:
        return []


class _FakeClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def search(self, **kwargs: object) -> _FakeSearch:
        self.calls.append(kwargs)
        return _FakeSearch()


def test_run_search_convex_hulls_a_multipolygon_aoi() -> None:
    """A real district can have an exclave (a MultiPolygon) -- OBS-015:
    CDSE's STAC WAF rejects a MultiPolygon `intersects` body outright. The
    geometry actually sent must always be a single Polygon.
    """
    exclave = box(0, 0, 1, 1)
    main_part = box(2, 2, 3, 3)
    multipolygon_aoi = MultiPolygon([exclave, main_part])
    assert multipolygon_aoi.geom_type == "MultiPolygon"  # sanity: the fixture is what it claims

    client = _FakeClient()
    _run_search(client, "sentinel-2-l2a", multipolygon_aoi, date(2023, 1, 1), date(2023, 1, 15))

    assert len(client.calls) == 1
    sent_geometry = client.calls[0]["intersects"]
    assert sent_geometry.geom_type == "Polygon"


def test_run_search_leaves_a_single_polygon_aoi_unchanged() -> None:
    client = _FakeClient()
    _run_search(client, "sentinel-2-l2a", _AOI, date(2023, 1, 1), date(2023, 1, 15))

    sent_geometry = client.calls[0]["intersects"]
    assert sent_geometry.geom_type == "Polygon"
    assert sent_geometry.equals(_AOI)  # _AOI is already convex -- convex_hull is a no-op


def _patch_credentials_and_client(monkeypatch: pytest.MonkeyPatch, token_calls: list[str]) -> None:
    monkeypatch.setattr(
        "pact.acquisition.stac.get_cdse_credentials", lambda: ("user@example.com", "hunter2")
    )

    def _fake_get_access_token(username: str, password: str, *, force_refresh: bool = False) -> str:
        token = f"token-{len(token_calls) + 1}"
        token_calls.append(token)
        return token

    monkeypatch.setattr("pact.acquisition.stac.get_access_token", _fake_get_access_token)
    monkeypatch.setattr("pact.acquisition.stac.open_stac_client", lambda token: f"client({token})")


def test_search_refreshes_token_and_retries_once_on_401(monkeypatch: pytest.MonkeyPatch) -> None:
    token_calls: list[str] = []
    search_calls: list[str] = []
    _patch_credentials_and_client(monkeypatch, token_calls)

    def _fake_run_search(
        client: object, collection: str, aoi: object, start: object, end: object
    ) -> list[pystac.Item]:
        search_calls.append(str(client))
        if len(search_calls) == 1:
            err = APIError("unauthorized")
            err.status_code = 401
            raise err
        return [_make_item(_SAR_PROPS)]

    monkeypatch.setattr("pact.acquisition.stac._run_search", _fake_run_search)

    result = search_s1(_AOI, date(2023, 1, 1), date(2023, 1, 15), cfg=_CFG)

    assert len(result) == 1
    assert token_calls == ["token-1", "token-2"]  # initial fetch + refresh after the 401
    assert search_calls == ["client(token-1)", "client(token-2)"]  # retried on the new client


def test_search_raises_after_second_401(monkeypatch: pytest.MonkeyPatch) -> None:
    token_calls: list[str] = []
    _patch_credentials_and_client(monkeypatch, token_calls)

    def _always_401(
        client: object, collection: str, aoi: object, start: object, end: object
    ) -> list[pystac.Item]:
        err = APIError("unauthorized")
        err.status_code = 401
        raise err

    monkeypatch.setattr("pact.acquisition.stac._run_search", _always_401)

    with pytest.raises(APIError):
        search_s1(_AOI, date(2023, 1, 1), date(2023, 1, 15), cfg=_CFG)
    assert token_calls == ["token-1", "token-2"]  # refreshed once, then gave up


def test_search_reraises_non_401_api_error(monkeypatch: pytest.MonkeyPatch) -> None:
    token_calls: list[str] = []
    _patch_credentials_and_client(monkeypatch, token_calls)

    def _rate_limited(
        client: object, collection: str, aoi: object, start: object, end: object
    ) -> list[pystac.Item]:
        err = APIError("still rate-limited after retries")
        err.status_code = 429
        raise err

    monkeypatch.setattr("pact.acquisition.stac._run_search", _rate_limited)

    with pytest.raises(APIError):
        search_s1(_AOI, date(2023, 1, 1), date(2023, 1, 15), cfg=_CFG)
    assert token_calls == ["token-1"]  # no pointless token refresh for a non-auth error
