"""CDSE authentication and connectivity — M03, ADR-0003, T-009.

Credential loading and OAuth2 token acquisition for the Copernicus Data
Space Ecosystem. `search_s1`/`search_s2` (the rest of M03's public API) are
T-022's deliverable; this module only proves the account/token/query path
works end to end, per T-009's DoD.
"""

from __future__ import annotations

import os

import requests
from omegaconf import DictConfig
from pystac_client import Client

from pact.core.exceptions import PactError

_TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
)
_STAC_URL = "https://stac.dataspace.copernicus.eu/v1"
_CLIENT_ID = "cdse-public"  # CDSE's documented public client — no client secret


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


def get_access_token(username: str, password: str) -> str:
    """Exchange CDSE credentials for an OAuth2 access token.

    Uses CDSE's documented public-client Resource Owner Password
    Credentials grant (`client_id="cdse-public"`, no client secret).

    Args:
        username: CDSE account email.
        password: CDSE account password.

    Returns:
        Bearer access token.

    Raises:
        PactError: authentication failed (bad credentials, unverified
            account, identity service unreachable). Message includes the
            HTTP status so the failure is actionable, never a bare
            `requests` traceback.
    """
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
    token: str = response.json()["access_token"]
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
