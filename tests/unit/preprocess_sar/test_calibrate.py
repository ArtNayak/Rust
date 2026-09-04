"""Unit tests for `pact.preprocess_sar.calibrate` — T-027.

No test touches the network (ADR-0024): `_query_orbit_products` and
`_download_orbit_file` are monkeypatched.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from omegaconf import DictConfig

from pact.core.exceptions import PactError
from pact.preprocess_sar import calibrate

_CFG = DictConfig({})  # apply_orbit doesn't read from cfg — see its docstring


def _grid(values: list[list[float]], lines: list[int], pixels: list[int]) -> xr.DataArray:
    coords = {"line": lines, "pixel": pixels}
    return xr.DataArray(np.array(values, dtype=np.float64), dims=("line", "pixel"), coords=coords)


# --- thermal_noise_removal ----------------------------------------------------


def test_thermal_noise_removal_hand_computed() -> None:
    dn = _grid([[10.0, 20.0], [30.0, 40.0]], [0, 1], [0, 1])
    noise = _grid([[1.0, 1.0], [1.0, 1.0]], [0, 1], [0, 1])
    denoised = calibrate.thermal_noise_removal(dn, noise)
    # |DN|^2 - NEBN: 100-1, 400-1, 900-1, 1600-1
    assert denoised.values.tolist() == [[99.0, 399.0], [899.0, 1599.0]]


def test_thermal_noise_removal_clips_negative_to_zero() -> None:
    # xarray's linear `.interp` needs >=2 points on every interpolated axis
    # (a size-1 "line" axis is degenerate for scipy's RegularGridInterpolator),
    # so fixtures duplicate the row across 2 identical lines; only line 0 is asserted.
    dn = _grid([[1.0, 2.0]] * 2, [0, 1], [0, 1])  # |DN|^2 = 1, 4
    noise = _grid([[10.0, 1.0]] * 2, [0, 1], [0, 1])  # noise exceeds power for the first pixel
    denoised = calibrate.thermal_noise_removal(dn, noise)
    assert denoised.values[0].tolist() == [0.0, 3.0]  # never negative (ADR-0028)


def test_thermal_noise_removal_interpolates_coarse_lut() -> None:
    dn = _grid([[10.0, 10.0, 10.0]] * 2, [0, 1], [0, 1, 2])
    # Noise LUT only defined at pixel 0 and 2 -> pixel 1 is the midpoint (linear interp).
    noise = _grid([[0.0, 4.0]] * 2, [0, 1], [0, 2])
    denoised = calibrate.thermal_noise_removal(dn, noise)
    assert denoised.values[0].tolist() == [100.0, 98.0, 96.0]  # 100-0, 100-2, 100-4


# --- border_noise_mask ---------------------------------------------------------


def test_border_noise_mask_flags_zero_dn() -> None:
    dn = _grid([[0.0, 5.0], [7.0, 0.0]], [0, 1], [0, 1])
    mask = calibrate.border_noise_mask(dn)
    assert mask.values.tolist() == [[True, False], [False, True]]


def test_border_noise_mask_flags_nan_dn() -> None:
    # Regression (T-030, live-verified against a real CDSE COG-converted
    # scene): that product family uses NaN, not 0, for the border margin.
    dn = _grid([[float("nan"), 5.0], [7.0, float("nan")]], [0, 1], [0, 1])
    mask = calibrate.border_noise_mask(dn)
    assert mask.values.tolist() == [[True, False], [False, True]]


def test_border_noise_mask_all_valid_when_no_zero() -> None:
    dn = _grid([[1.0, 2.0], [3.0, 4.0]], [0, 1], [0, 1])
    assert not calibrate.border_noise_mask(dn).values.any()


# --- calibrate_beta0 ------------------------------------------------------------


def test_calibrate_beta0_hand_computed() -> None:
    power = _grid([[100.0, 400.0]] * 2, [0, 1], [0, 1])
    lut = _grid([[2.0, 2.0]] * 2, [0, 1], [0, 1])
    beta0 = calibrate.calibrate_beta0(power, lut)
    assert beta0.values[0].tolist() == [25.0, 100.0]  # 100/4, 400/4


def test_calibrate_beta0_interpolates_coarse_lut() -> None:
    power = _grid([[100.0, 100.0, 100.0]] * 2, [0, 1], [0, 1, 2])
    lut = _grid([[1.0, 2.0]] * 2, [0, 1], [0, 2])  # midpoint (pixel 1) interpolates to 1.5
    beta0 = calibrate.calibrate_beta0(power, lut)
    assert beta0.values[0].tolist() == pytest.approx([100.0, 100.0 / 1.5**2, 25.0])


# --- apply_orbit -----------------------------------------------------------------

_S1A = "S1A"
_AT = datetime(2026, 3, 15, 6, 0, 0, tzinfo=UTC)

_POEORB_PRODUCT = {
    "Id": "poe-1",
    "Name": "S1A_OPER_AUX_POEORB_OPOD_20260404T120000_V20260314T225942_20260316T005942.EOF",
}
_RESORB_PRODUCT = {
    "Id": "res-1",
    "Name": "S1A_OPER_AUX_RESORB_OPOD_20260315T090000_V20260315T050000_20260315T080000.EOF",
}


def test_apply_orbit_prefers_poeorb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_query(platform: str, orbit_type: str, at: object) -> list[dict[str, str]]:
        return [_POEORB_PRODUCT] if orbit_type == "POEORB" else [_RESORB_PRODUCT]

    downloaded: list[str] = []

    def _fake_download(pid: str, tok: str, dest: Path) -> None:
        downloaded.append(pid)
        dest.write_text("x")

    monkeypatch.setattr(calibrate, "_query_orbit_products", _fake_query)
    monkeypatch.setattr(calibrate, "_download_orbit_file", _fake_download)
    monkeypatch.setattr(calibrate, "get_cdse_credentials", lambda: ("u", "p"))
    monkeypatch.setattr(calibrate, "get_access_token", lambda u, p: "tok")

    result = calibrate.apply_orbit(_S1A, _AT, tmp_path, _CFG)

    assert result.orbit_type == "POEORB"
    assert result.path.name == _POEORB_PRODUCT["Name"]
    assert downloaded == ["poe-1"]


def test_apply_orbit_falls_back_to_resorb_when_no_poeorb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _fake_query(platform: str, orbit_type: str, at: object) -> list[dict[str, str]]:
        return [] if orbit_type == "POEORB" else [_RESORB_PRODUCT]

    monkeypatch.setattr(calibrate, "_query_orbit_products", _fake_query)
    monkeypatch.setattr(
        calibrate, "_download_orbit_file", lambda pid, tok, dest: dest.write_text("x")
    )
    monkeypatch.setattr(calibrate, "get_cdse_credentials", lambda: ("u", "p"))
    monkeypatch.setattr(calibrate, "get_access_token", lambda u, p: "tok")

    result = calibrate.apply_orbit(_S1A, _AT, tmp_path, _CFG)

    assert result.orbit_type == "RESORB"
    assert result.path.name == _RESORB_PRODUCT["Name"]


def test_apply_orbit_picks_latest_when_multiple_candidates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    older = dict(_POEORB_PRODUCT)  # creation 20260404 in _POEORB_PRODUCT's Name
    newer = {
        "Id": "poe-2",
        "Name": "S1A_OPER_AUX_POEORB_OPOD_20260405T120000_V20260314T225942_20260316T005942.EOF",
    }

    def _fake_query(platform: str, ot: str, at: object) -> list[dict[str, str]]:
        return [older, newer] if ot == "POEORB" else []

    monkeypatch.setattr(calibrate, "_query_orbit_products", _fake_query)
    monkeypatch.setattr(
        calibrate, "_download_orbit_file", lambda pid, tok, dest: dest.write_text("x")
    )
    monkeypatch.setattr(calibrate, "get_cdse_credentials", lambda: ("u", "p"))
    monkeypatch.setattr(calibrate, "get_access_token", lambda u, p: "tok")

    result = calibrate.apply_orbit(_S1A, _AT, tmp_path, _CFG)

    assert result.path.name == newer["Name"]  # lexicographically-later Name wins, deterministically


def test_apply_orbit_raises_when_neither_orbit_type_covers_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(calibrate, "_query_orbit_products", lambda platform, ot, at: [])

    with pytest.raises(PactError, match="orbit_file_unavailable"):
        calibrate.apply_orbit(_S1A, _AT, tmp_path, _CFG)


def test_apply_orbit_reuses_cached_file_no_redownload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / _POEORB_PRODUCT["Name"]).write_text("already here")

    def _fake_query(platform: str, ot: str, at: object) -> list[dict[str, str]]:
        return [_POEORB_PRODUCT] if ot == "POEORB" else []

    monkeypatch.setattr(calibrate, "_query_orbit_products", _fake_query)

    def _fail_download(pid: str, tok: str, dest: Path) -> None:
        raise AssertionError("should not re-download a cached orbit file")

    monkeypatch.setattr(calibrate, "_download_orbit_file", _fail_download)

    result = calibrate.apply_orbit(_S1A, _AT, tmp_path, _CFG)

    assert result.path.read_text() == "already here"


def test_apply_orbit_deterministic_given_identical_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _fake_query(platform: str, ot: str, at: object) -> list[dict[str, str]]:
        return [_POEORB_PRODUCT] if ot == "POEORB" else []

    monkeypatch.setattr(calibrate, "_query_orbit_products", _fake_query)
    monkeypatch.setattr(
        calibrate, "_download_orbit_file", lambda pid, tok, dest: dest.write_text("x")
    )
    monkeypatch.setattr(calibrate, "get_cdse_credentials", lambda: ("u", "p"))
    monkeypatch.setattr(calibrate, "get_access_token", lambda u, p: "tok")

    first = calibrate.apply_orbit(_S1A, _AT, tmp_path, _CFG)
    second = calibrate.apply_orbit(_S1A, _AT, tmp_path, _CFG)

    assert first == second


class _FakeOrbitResponse:
    """A "clean" truncated HTTP response -- ok, complete, just short (T-110:
    the real failure shape is a transfer that finishes without raising)."""

    def __init__(self, body: bytes) -> None:
        self.status_code = 200
        self.ok = True
        self._body = body

    def __enter__(self) -> _FakeOrbitResponse:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def iter_content(self, chunk_size: int) -> object:
        yield self._body


class _FakeOrbitSession:
    def get(self, url: str, headers: dict, stream: bool, timeout: int) -> _FakeOrbitResponse:
        return _FakeOrbitResponse(b"<Earth_Explorer_File><truncated mid-el")


def test_download_orbit_file_rejects_unparseable_xml_and_does_not_cache_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A truncated-but-complete download must raise, not silently cache a
    corrupt .EOF that `dest.exists()` would trust forever on the next run
    (T-110: exactly this shape truncated a WorldCereal extraction with no
    error)."""
    monkeypatch.setattr(calibrate, "_http_session", lambda: _FakeOrbitSession())
    dest = tmp_path / "orbit.EOF"

    with pytest.raises(PactError, match="orbit_file_corrupt"):
        calibrate._download_orbit_file("p1", "tok", dest)

    assert not dest.exists()
