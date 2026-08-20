"""Unit tests for `pact.meteo.ingest` — T-035.

`fetch_era5`'s only real I/O boundary is `cdsapi.Client` — monkeypatched
here (ADR-0024: no network in tests), same convention as
`preprocess_sar.calibrate`'s `_query_orbit_products` tests. The fake
`retrieve` writes small real NetCDF files so the multi-month merge path
(`xr.open_mfdataset`) is exercised for real, not mocked away.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from omegaconf import DictConfig
from shapely.geometry import Polygon

from pact.core.exceptions import PactError
from pact.meteo import ingest

_AOI = Polygon([(75.7, 30.8), (75.9, 30.8), (75.9, 31.0), (75.7, 31.0)])


def _cfg(tmp_path: Path) -> DictConfig:
    return DictConfig({"paths": {"root": str(tmp_path)}})


def _write_fake_era5_netcdf(target: Path, request: dict) -> None:
    """Write a small real NetCDF matching CDS's real (live-verified) shape.

    Real CDS files name the time dim `valid_time`, not `time`, and carry
    `expver`/`number` as extra time-indexed coordinates -- both confirmed
    live this session, not `time`-only as a naive mock would assume.
    `fetch_era5` normalizes both away; these fixtures exercise that for
    real rather than only against a friendlier shape.
    """
    times = [
        pd.Timestamp(f"{request['year'][0]}-{request['month'][0]}-{day}T{hour}")
        for day in request["day"]
        for hour in request["time"]
    ]
    n = len(times)
    ds = xr.Dataset(
        {
            "t2m": ("valid_time", np.full(n, 300.0)),
            "d2m": ("valid_time", np.full(n, 290.0)),
            "tp": ("valid_time", np.zeros(n)),
            "u10": ("valid_time", np.ones(n)),
            "v10": ("valid_time", np.zeros(n)),
        },
        coords={
            "valid_time": times,
            "expver": ("valid_time", ["0001"] * n),
            "number": 0,
        },
    )
    ds.to_netcdf(target)


class _FakeCdsClient:
    """Records every `retrieve` call and writes a real fixture NetCDF instead of downloading."""

    calls: list[tuple[str, dict, str]] = []

    def __init__(self, url: str, key: str) -> None:
        self.url = url
        self.key = key

    def retrieve(self, dataset: str, request: dict, target: str) -> None:
        _FakeCdsClient.calls.append((dataset, request, target))
        _write_fake_era5_netcdf(Path(target), request)


@pytest.fixture(autouse=True)
def _reset_fake_client_calls() -> None:
    _FakeCdsClient.calls = []


# --- dewpoint_to_rh -------------------------------------------------------------


def test_dewpoint_to_rh_reference_values() -> None:
    # Independently computed via the same published Magnus formula
    # (a=17.625, b=243.04), not by re-running this module.
    cases = [
        (20.0, 10.0, 52.5413),
        (30.0, 20.0, 55.0775),
        (15.0, 15.0, 100.0),
        (25.0, -5.0, 13.3442),
        (5.0, 5.0, 100.0),
        (35.0, 24.0, 53.0135),
    ]
    t_c = xr.DataArray([c[0] for c in cases])
    td_c = xr.DataArray([c[1] for c in cases])
    expected = np.array([c[2] for c in cases])

    np.testing.assert_allclose(ingest.dewpoint_to_rh(t_c, td_c).values, expected, atol=1e-3)


def test_dewpoint_to_rh_saturation_is_100_pct() -> None:
    t_c = xr.DataArray([0.0, 40.0, -10.0])
    assert ingest.dewpoint_to_rh(t_c, t_c).values == pytest.approx([100.0, 100.0, 100.0])


# --- get_cds_credentials ---------------------------------------------------------


def test_get_cds_credentials_raises_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CDSAPI_KEY", raising=False)
    with pytest.raises(PactError):
        ingest.get_cds_credentials()


def test_get_cds_credentials_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CDSAPI_KEY", "test-token")
    assert ingest.get_cds_credentials() == "test-token"


# --- _days_in_range / _month_groups / _build_request -----------------------------


def test_build_request_covers_full_period_and_aoi() -> None:
    # start..end spans a month boundary; fetch_era5 always requests one
    # extra trailing day beyond `end` (precip de-accumulation).
    days = ingest._days_in_range(date(2023, 1, 30), date(2023, 2, 2))
    assert days == [date(2023, 1, 30), date(2023, 1, 31), date(2023, 2, 1), date(2023, 2, 2)]

    groups = ingest._month_groups(days)
    assert groups == [(2023, 1, [30, 31]), (2023, 2, [1, 2])]

    minx, miny, maxx, maxy = _AOI.bounds
    area = [maxy, minx, miny, maxx]
    request = ingest._build_request(area, 2023, 1, [30, 31])
    assert request["day"] == ["30", "31"]
    assert request["year"] == ["2023"]
    assert request["month"] == ["01"]
    assert request["time"] == [f"{h:02d}:00" for h in range(24)]
    assert set(request["variable"]) == set(ingest._CDS_VARIABLES)
    assert request["area"] == area == [31.0, 75.7, 30.8, 75.9]


# --- _extract_netcdfs --------------------------------------------------------------


def test_extract_netcdfs_passthrough_when_not_a_zip(tmp_path: Path) -> None:
    path = tmp_path / "plain.nc"
    xr.Dataset({"t2m": ("time", [1.0])}, coords={"time": [pd.Timestamp("2023-01-01")]}).to_netcdf(
        path
    )
    assert ingest._extract_netcdfs(path) == [path]
    assert path.exists()  # not touched


def test_extract_netcdfs_unpacks_a_real_zip(tmp_path: Path) -> None:
    # CDS zips ERA5-Land results anyway for a nontrivial fraction of real
    # multi-variable requests, live-verified this session even with
    # download_format="unarchived" set.
    import zipfile

    inner = tmp_path / "t2m.nc"
    xr.Dataset({"t2m": ("time", [1.0])}, coords={"time": [pd.Timestamp("2023-01-01")]}).to_netcdf(
        inner
    )
    zip_path = tmp_path / "bundle.nc"  # CDS names the download target .nc even when it's a zip
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.write(inner, arcname="t2m.nc")
    inner.unlink()

    extracted = ingest._extract_netcdfs(zip_path)

    assert not zip_path.exists()  # the zip itself is removed
    assert len(extracted) == 1
    assert extracted[0].name == "t2m.nc"
    assert extracted[0].exists()
    with xr.open_dataset(extracted[0]) as ds:
        assert ds["t2m"].item() == pytest.approx(1.0)


# --- fetch_era5 -------------------------------------------------------------------


def test_fetch_era5_single_month_one_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CDSAPI_KEY", "test-token")
    monkeypatch.setattr(ingest.cdsapi, "Client", _FakeCdsClient)

    out = ingest.fetch_era5(_AOI, date(2023, 1, 5), date(2023, 1, 6), _cfg(tmp_path))

    assert len(_FakeCdsClient.calls) == 1  # start..end+1 stays within January
    assert out == tmp_path / "data" / "raw" / "meteo" / "2023-01-05_2023-01-06.nc"
    assert out.exists()
    with xr.open_dataset(out) as ds:
        assert len(ds["time"]) == 3 * 24  # Jan 5, 6, 7 (trailing day for precip)
        assert "valid_time" not in ds.variables  # renamed, per CDS's real shape


def test_fetch_era5_merges_multiple_month_groups(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CDSAPI_KEY", "test-token")
    monkeypatch.setattr(ingest.cdsapi, "Client", _FakeCdsClient)

    out = ingest.fetch_era5(_AOI, date(2023, 1, 31), date(2023, 2, 1), _cfg(tmp_path))

    assert len(_FakeCdsClient.calls) == 2  # Jan and Feb -- never one cross-product request
    assert out.exists()
    with xr.open_dataset(out) as ds:
        # Jan 31, Feb 1, Feb 2 (trailing day) -- merged from both parts.
        assert len(ds["time"]) == 3 * 24
        assert "valid_time" not in ds.variables
    # Part files cleaned up, only the merged output remains.
    assert list(out.parent.glob("*.part*.nc")) == []
    assert list(out.parent.glob("*_unzipped")) == []


def test_fetch_era5_raises_without_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CDSAPI_KEY", raising=False)
    with pytest.raises(PactError):
        ingest.fetch_era5(_AOI, date(2023, 1, 5), date(2023, 1, 6), _cfg(tmp_path))


# --- to_daily ---------------------------------------------------------------------


def _hourly_da(hours: list[str], values: list[float]) -> xr.DataArray:
    return xr.DataArray(values, coords={"time": pd.to_datetime(hours)}, dims="time")


def test_to_daily_temp_rh_hand_computed() -> None:
    hours = pd.date_range("2023-01-01T00:00", periods=24, freq="1h")
    t_c = np.arange(24, dtype=float)
    td_c = t_c - 10.0

    hourly = xr.Dataset(
        {
            "t2m": ("time", t_c + 273.15),
            "d2m": ("time", td_c + 273.15),
            "tp": ("time", np.zeros(24)),
            "u10": ("time", np.zeros(24)),
            "v10": ("time", np.zeros(24)),
        },
        coords={"time": hours},
    )

    daily = ingest.to_daily(hourly)

    assert len(daily["time"]) == 1
    assert daily["t_min_c"].item() == pytest.approx(0.0)
    assert daily["t_max_c"].item() == pytest.approx(23.0)
    assert daily["t_mean_c"].item() == pytest.approx(11.5)
    # Independently computed via the Magnus formula (see module docstring),
    # not by re-running dewpoint_to_rh.
    assert daily["rh_mean_pct"].item() == pytest.approx(50.205852, abs=1e-4)
    assert daily["rh_max_pct"].item() == pytest.approx(53.320073, abs=1e-4)


def _precip_test_hourly() -> xr.Dataset:
    """2 days of hourly data, no trailing hour past Jan 2's own 24 hours.

    Jan 2's hour 0 sample (0.012 m) is Jan 1's real daily total (ERA5-Land
    accumulation convention). Jan 2's own total would need Jan 3's hour 0,
    which this fixture deliberately omits.
    """
    hours = pd.date_range("2023-01-01T00:00", periods=48, freq="1h")
    tp = np.zeros(48)
    tp[24] = 0.012  # Jan 2, 00:00 -- Jan 1's full-day total
    n = len(hours)
    return xr.Dataset(
        {
            "t2m": ("time", np.full(n, 293.15)),
            "d2m": ("time", np.full(n, 283.15)),
            "tp": ("time", tp),
            "u10": ("time", np.full(n, 3.0)),
            "v10": ("time", np.full(n, 4.0)),
        },
        coords={"time": hours},
    )


def test_to_daily_precip_uses_next_day_hour0() -> None:
    daily = ingest.to_daily(_precip_test_hourly())
    jan1 = daily.sel(time="2023-01-01")
    assert jan1["precip_mm"].item() == pytest.approx(12.0)


def test_to_daily_last_day_precip_nan_without_trailing_hour() -> None:
    daily = ingest.to_daily(_precip_test_hourly())
    jan2 = daily.sel(time="2023-01-02")
    assert np.isnan(jan2["precip_mm"].item())


def test_to_daily_wind_speed_hand_computed() -> None:
    # u=3, v=4 -> speed=5 (3-4-5 triangle), every hour of one day.
    daily = ingest.to_daily(_precip_test_hourly())
    jan1 = daily.sel(time="2023-01-01")
    assert jan1["wind_speed_ms"].item() == pytest.approx(5.0)


def test_to_daily_survives_real_expver_number_coords() -> None:
    # Real ERA5-Land files (live-verified) carry expver (object/string,
    # time-indexed) and number (scalar) coordinates that crash a naive
    # reindex deep inside xarray's scipy backend (AttributeError:
    # 'ScipyArrayWrapper' object has no attribute 'oindex') unless dropped.
    hours = pd.date_range("2023-01-01T00:00", periods=24, freq="1h")
    n = len(hours)
    hourly = xr.Dataset(
        {
            "t2m": ("time", np.full(n, 293.15)),
            "d2m": ("time", np.full(n, 283.15)),
            "tp": ("time", np.zeros(n)),
            "u10": ("time", np.zeros(n)),
            "v10": ("time", np.zeros(n)),
        },
        coords={
            "time": hours,
            "expver": ("time", ["0001"] * n),
            "number": 0,
        },
    )

    daily = ingest.to_daily(hourly)  # must not raise

    assert "expver" not in daily.coords
    assert "number" not in daily.coords
    assert daily["t_mean_c"].item() == pytest.approx(20.0)


def test_to_daily_covers_every_day_no_gaps() -> None:
    hours = pd.date_range("2023-01-01T00:00", periods=24 * 3, freq="1h")
    n = len(hours)
    hourly = xr.Dataset(
        {
            "t2m": ("time", np.full(n, 293.15)),
            "d2m": ("time", np.full(n, 283.15)),
            "tp": ("time", np.zeros(n)),
            "u10": ("time", np.zeros(n)),
            "v10": ("time", np.zeros(n)),
        },
        coords={"time": hours},
    )

    daily = ingest.to_daily(hourly)

    assert list(pd.to_datetime(daily["time"].values).date) == [
        date(2023, 1, 1),
        date(2023, 1, 2),
        date(2023, 1, 3),
    ]
