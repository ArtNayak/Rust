"""Unit tests for `pact.acquisition.stac` — credential loading and the auth
error-response shape only. No test touches the network (ADR-0024);
`check_connectivity` and the real CDSE token exchange are verified manually
via `scripts/02_acquire.py`.
"""

from __future__ import annotations

import pytest

from pact.acquisition.stac import get_access_token, get_cdse_credentials
from pact.core.exceptions import PactError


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
