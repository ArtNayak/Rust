"""Unit tests for `pact.acquisition.gee` — the pure-Python parts only.

Every GEE call needs the network and a Cloud project (ADR-0024 forbids
network in tests), so `fetch_optical_obs` / `fetch_sar_obs` are exercised
with `init_ee`, `_fc_from_parcels` and `_collection_to_frame` monkeypatched:
what's under test is the GEE-property → C-05-column remapping, the
reflectance scaling passthrough, the p90−p10 derivation, and the
no-coverage-row drop. The live end-to-end call is the T-113 pilot run.
"""

from __future__ import annotations

from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from omegaconf import DictConfig
from shapely.geometry import box

from pact.acquisition import gee
from pact.core.exceptions import PactError

_CFG = DictConfig(
    {
        "gee": {
            "project": "ee-test",
            "service_account_key": None,
            "s2_valid_scl_classes": [4, 5, 6, 7, 11],
            "parcel_batch_size": 2,
            "tile_scale": 4,
        }
    }
)


def _parcels(n: int) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"parcel_id": [f"p{i}" for i in range(n)]},
        geometry=[box(75.0 + i * 0.01, 30.0, 75.0 + i * 0.01 + 0.005, 30.005) for i in range(n)],
        crs="EPSG:4326",
    )


def test_init_ee_raises_without_project() -> None:
    cfg = DictConfig({"gee": {"project": None}})
    with pytest.raises(PactError) as exc:
        gee.init_ee(cfg)
    assert exc.value.reason_code == "missing_gee_project"


def test_drive_service_refreshes_with_the_credential_files_own_client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object
) -> None:
    """T-121 regression: a refresh_token must be refreshed as the OAuth
    client that issued it (e.g. a per-project "notebook" authenticator
    client), never the library's shared default — Google rejects a
    mismatched client with `unauthorized_client` regardless of scope or
    account validity. Found live: the `wheat-rust` project's notebook
    client (`client_id` a project-number-prefixed string) failed every
    Drive download until `_drive_service` stopped hardcoding
    `oauth.CLIENT_ID`/`CLIENT_SECRET` and read the file's own values.
    """
    import json

    creds_path = tmp_path / "credentials"
    creds_path.write_text(
        json.dumps(
            {
                "refresh_token": "rt-under-test",
                "client_id": "966174100757-project-specific-client",
                "client_secret": "project-specific-secret",
                "scopes": ["https://www.googleapis.com/auth/drive"],
            }
        )
    )
    monkeypatch.setattr(gee.Path, "home", lambda: tmp_path.parent)
    (tmp_path.parent / ".config" / "earthengine").mkdir(parents=True, exist_ok=True)
    (tmp_path.parent / ".config" / "earthengine" / "credentials").write_text(creds_path.read_text())

    captured: dict[str, object] = {}

    class _FakeCredentials:
        def __init__(self, *a: object, **kw: object) -> None:
            captured.update(kw)

        def refresh(self, *_a: object) -> None:
            pass

    # `_drive_service` imports these locally, so patch the real modules it
    # resolves them from, not nonexistent attributes on `gee`.
    import google.auth.transport.requests as real_gtr
    import google.oauth2.credentials as real_goc
    import googleapiclient.discovery as real_discovery

    monkeypatch.setattr(real_goc, "Credentials", _FakeCredentials)
    monkeypatch.setattr(real_gtr, "Request", lambda: None)
    monkeypatch.setattr(real_discovery, "build", lambda *a, **k: _Stub())

    gee._drive_service(DictConfig({"gee": {"service_account_key": None}}))

    assert captured["client_id"] == "966174100757-project-specific-client"
    assert captured["client_secret"] == "project-specific-secret"


class _Stub:
    def __getattr__(self, _name: str) -> _Stub:
        return self

    def __call__(self, *a: object, **k: object) -> _Stub:
        return self


def _patch_gee(monkeypatch: pytest.MonkeyPatch, reduced: pd.DataFrame) -> None:
    """Stub `ee` and `_reduce_images` — the GEE-property → C-05-column remap is
    what's under test, not the (network) reduce itself."""
    stub = _Stub()
    monkeypatch.setattr(gee, "ee", stub)
    monkeypatch.setattr(gee, "init_ee", lambda cfg: None)
    monkeypatch.setattr(gee, "_export_reduce", lambda *a, **k: reduced.copy())


def test_fetch_optical_obs_maps_columns_scales_and_drops_no_coverage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    t = pd.Timestamp("2024-01-10T05:31:00Z")
    reduced = pd.DataFrame(
        {
            "parcel_id": ["p0", "p1"],
            "acquisition_time": [t, t],
            **{f"{g}_mean": [0.12, np.nan] for g in gee._S2_BANDS},
            **{f"{g}_stdDev": [0.01, 0.02] for g in gee._S2_BANDS},
            "ndvi_mean": [0.7, np.nan],
            "ndvi_stdDev": [0.05, np.nan],
            "ndvi_p10": [0.6, np.nan],
            "ndvi_p90": [0.8, np.nan],
            "ndre1_stdDev": [0.03, np.nan],
            "valid_mean": [0.95, 0.0],
            "cloud_proximity_px_mean": [40.0, 0.0],
        }
    )
    _patch_gee(monkeypatch, reduced)

    out = gee.fetch_optical_obs(_parcels(1), date(2024, 1, 1), date(2024, 2, 1), _CFG)

    assert list(out["parcel_id"]) == ["p0"]  # p1 (all bands masked) dropped
    assert out.loc[0, "b02"] == pytest.approx(0.12)  # scaling is server-side, passthrough
    assert out.loc[0, "ndvi_p90_p10"] == pytest.approx(0.2)
    assert out.loc[0, "ndre_std"] == pytest.approx(0.03)
    assert out.loc[0, "valid_pixel_frac"] == pytest.approx(0.95)
    assert {"b02", "b12", "ndvi", "ndvi_std", "cloud_proximity_px"} <= set(out.columns)


def test_fetch_sar_obs_maps_pass_direction_and_ipr(monkeypatch: pytest.MonkeyPatch) -> None:
    t = pd.Timestamp("2024-01-11T00:12:00Z")
    reduced = pd.DataFrame(
        {
            "parcel_id": ["p0", "p1"],
            "acquisition_time": [t, t],
            "VV_mean": [-9.0, -8.5],
            "VH_mean": [-15.0, -14.2],
            "VV_stdDev": [0.5, 0.6],
            "VH_stdDev": [0.7, 0.8],
            "VV_p10": [-10.0, -9.0],
            "VV_p90": [-8.0, -8.0],
            "VH_p10": [-16.0, -15.0],
            "VH_p90": [-14.0, -13.0],
            "angle_mean": [38.1, 38.2],
            "orbit_pass": ["ASCENDING", "DESCENDING"],
            "relative_orbit": [56, 56],
        }
    )
    _patch_gee(monkeypatch, reduced)

    out = gee.fetch_sar_obs(_parcels(1), date(2024, 1, 1), date(2024, 2, 1), _CFG)

    assert list(out["pass_direction"]) == ["asc", "desc"]
    assert out.loc[0, "gamma0_vv_p90_p10_db"] == pytest.approx(2.0)
    assert out.loc[0, "local_incidence_angle_deg"] == pytest.approx(38.1)
    assert list(out["relative_orbit"]) == [56, 56]


def test_fetch_optical_obs_empty_collection_returns_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_gee(monkeypatch, pd.DataFrame())
    out = gee.fetch_optical_obs(_parcels(1), date(2024, 1, 1), date(2024, 2, 1), _CFG)
    assert out.empty
