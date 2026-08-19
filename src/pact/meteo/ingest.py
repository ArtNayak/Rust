"""ERA5-Land ingest — M06, ADR/Q9, T-035.

`fetch_era5` submits hourly `reanalysis-era5-land` requests via the official
`cdsapi` client (no reason to hand-roll its submit/poll/download protocol).
CDS's `year`/`month`/`day` request keys are a cross-product, not a literal
date list -- a request spanning a month boundary silently builds invalid
combinations (`WebSearch`-confirmed: ECMWF's own forum documents this
failure mode), so requests are grouped one-per-`(year, month)` and merged.
`to_daily` aggregates the downloaded hourly NetCDF to daily Tmin/Tmax/Tmean,
RHmean/RHmax (derived from dewpoint via `dewpoint_to_rh`, never assumed
present -- M06's own "Failure modes" note), precip, and wind.

ADR-0024 forbids network access in tests -- this module's only real I/O
boundary, `cdsapi.Client`, is monkeypatched there, never exercised live
(same convention as `preprocess_sar.calibrate`'s `_query_orbit_products`).

**No CDS credentials exist in this environment** (checked: no `CDSAPI_KEY`,
no `~/.cdsapirc`) -- `fetch_era5` is therefore unverified against a live
request this session, the same honest ceiling T-030's `chain.py` flagged
before its own live-verification follow-up. The exact `cdsapi` request-dict
key names (`data_format` vs `format`, etc.) are standard/documented but not
live-confirmed here; verify against a real request once credentials exist.

**Grid resolution** (DoD): ERA5-Land's native grid is 0.1° x 0.1° (~9 km) --
coarser than a parcel. Met features are district-scale, not parcel-scale;
this must be stated explicitly in the paper (M06 Failure modes), never
implied otherwise.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any, cast

import cdsapi
import numpy as np
import xarray as xr
from omegaconf import DictConfig
from shapely.geometry import Polygon

from pact.core.exceptions import PactError
from pact.core.paths import get_paths

_STAGE = "meteo"

_CDS_URL = "https://cds.climate.copernicus.eu/api"
_CDS_DATASET = "reanalysis-era5-land"
_CDS_VARIABLES = (
    "2m_temperature",
    "2m_dewpoint_temperature",
    "total_precipitation",
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
)

# ERA5-Land's native grid -- WebSearch-confirmed ECMWF product spec.
_ERA5_LAND_GRID_DEG = 0.1

# Magnus/August-Roche-Magnus formula constants -- WebSearch-confirmed against
# ECMWF's own ERA Explorer humidity notebook (Copernicus), the formula ECMWF
# itself uses to derive RH from t2m/d2m. Not guessed.
_MAGNUS_A = 17.625
_MAGNUS_B = 243.04


def get_cds_credentials() -> str:
    """Read the CDS (Climate Data Store) personal access token from the environment.

    Never stored in code or config -- `CDSAPI_KEY` must be set as an OS
    environment variable (`07-CONVENTIONS.md`: "never commit credentials,
    .env"). The unified CDS API (2024+) uses one token, unlike CDSE's
    username/password pair (`stac.get_cdse_credentials`).

    Returns:
        The API key/token.

    Raises:
        PactError (`reason_code="missing_cds_credentials"`): `CDSAPI_KEY`
            is unset. Names where to register.
    """
    key = os.environ.get("CDSAPI_KEY")
    if not key:
        raise PactError(
            "Missing CDSAPI_KEY. Register an account at "
            "https://cds.climate.copernicus.eu/ and set it as an OS "
            "environment variable (never in code or committed files) "
            "before running meteo ingest.",
            stage=_STAGE,
            reason_code="missing_cds_credentials",
        )
    return key


def dewpoint_to_rh(t_c: xr.DataArray, td_c: xr.DataArray) -> xr.DataArray:
    """Relative humidity (%) from air and dewpoint temperature, both in °C.

    Magnus/August-Roche-Magnus approximation:
    `RH = 100 * exp(a*Td/(b+Td)) / exp(a*T/(b+T))`, `a=17.625`, `b=243.04` --
    the same formula ECMWF's own ERA Explorer notebooks use to derive RH
    from `t2m`/`d2m` (WebSearch-confirmed, not guessed).

    Args:
        t_c: Air temperature, degrees Celsius.
        td_c: Dewpoint temperature, degrees Celsius. Physically `td_c <=
            t_c` (dewpoint never exceeds air temperature); not enforced
            here -- an out-of-order pair still produces a well-defined
            (>100%) output rather than raising, since ERA5-Land is a
            reanalysis product, not a live sensor read subject to
            instrument error.

    Returns:
        Relative humidity, percent (0-100 in the physical case).
    """

    def _saturation(x_c: xr.DataArray) -> xr.DataArray:
        return cast(xr.DataArray, np.exp((_MAGNUS_A * x_c) / (_MAGNUS_B + x_c)))

    result: xr.DataArray = 100.0 * _saturation(td_c) / _saturation(t_c)
    return result


def _days_in_range(start: date, end: date) -> list[date]:
    """Every calendar day in `[start, end]`, inclusive."""
    n_days = (end - start).days + 1
    return [start + timedelta(days=i) for i in range(n_days)]


def _month_groups(days: list[date]) -> list[tuple[int, int, list[int]]]:
    """`days` grouped by `(year, month)`, each with its sorted day-of-month list.

    CDS's `year`/`month`/`day` request keys are a cross-product -- a group
    per calendar month is the only way to avoid constructing invalid
    combinations across a month boundary (see module docstring).
    """
    groups: dict[tuple[int, int], set[int]] = {}
    for d in days:
        groups.setdefault((d.year, d.month), set()).add(d.day)
    return [(year, month, sorted(dom)) for (year, month), dom in sorted(groups.items())]


def _build_request(
    area: list[float], year: int, month: int, days_of_month: list[int]
) -> dict[str, Any]:
    """The `cdsapi` request dict for one `(year, month)` group.

    Args:
        area: `[North, West, South, East]`, CDS's documented order.
        year, month: The single calendar month this request covers.
        days_of_month: Day-of-month values to fetch within that month.
    """
    return {
        "variable": list(_CDS_VARIABLES),
        "year": [f"{year:04d}"],
        "month": [f"{month:02d}"],
        "day": [f"{d:02d}" for d in days_of_month],
        "time": [f"{h:02d}:00" for h in range(24)],
        "area": area,
        "data_format": "netcdf",
    }


def fetch_era5(aoi: Polygon, start: date, end: date, cfg: DictConfig) -> Path:
    """Fetch hourly ERA5-Land data covering `aoi` and `[start, end]` to a local NetCDF.

    Requests one extra trailing day beyond `end` -- `to_daily`'s
    precipitation de-accumulation needs `end + 1`'s 00:00 sample to recover
    `end`'s own daily total (ERA5-Land's forecast accumulation resets at
    00:00 UTC each day, `WebSearch`-confirmed; see `to_daily`).

    Args:
        aoi: Area of interest, EPSG:4326.
        start: First day of the request, inclusive.
        end: Last day of the request, inclusive.
        cfg: Composed config; reads `cfg.paths.root` (via `get_paths`) for
            the output location.

    Returns:
        Path to the downloaded NetCDF, at
        `get_paths(cfg).raw / "meteo" / f"{start}_{end}.nc"`.

    Raises:
        PactError: `CDSAPI_KEY` is missing (`get_cds_credentials`), or any
            CDS request fails (`reason_code="era5_fetch_failed"`).
    """
    key = get_cds_credentials()
    days = _days_in_range(start, end + timedelta(days=1))
    groups = _month_groups(days)

    minx, miny, maxx, maxy = aoi.bounds
    area = [maxy, minx, miny, maxx]  # CDS order: North, West, South, East

    dest = get_paths(cfg).raw / "meteo" / f"{start}_{end}.nc"
    dest.parent.mkdir(parents=True, exist_ok=True)
    client = cdsapi.Client(url=_CDS_URL, key=key)

    part_paths: list[Path] = []
    try:
        for i, (year, month, days_of_month) in enumerate(groups):
            request = _build_request(area, year, month, days_of_month)
            part = dest.parent / f"{dest.stem}.part{i}.nc"
            client.retrieve(_CDS_DATASET, request, str(part))
            part_paths.append(part)
    except PactError:
        raise
    except Exception as exc:  # cdsapi raises its own exception types, not PactError
        raise PactError(
            f"ERA5-Land request failed for {start}..{end}: {exc}",
            stage=_STAGE,
            reason_code="era5_fetch_failed",
        ) from exc

    if len(part_paths) == 1:
        part_paths[0].replace(dest)
    else:
        with xr.open_mfdataset([str(p) for p in part_paths], combine="by_coords") as merged:
            merged.to_netcdf(dest)
        for p in part_paths:
            p.unlink()
    return dest


def to_daily(hourly: xr.Dataset) -> xr.Dataset:
    """Aggregate an hourly ERA5-Land `xr.Dataset` (as `fetch_era5` downloads) to daily.

    One row per calendar day present in `hourly.time`. `t_min_c`/`t_max_c`/
    `t_mean_c` and `rh_mean_pct`/`rh_max_pct` (via `dewpoint_to_rh`, hourly
    then resampled) use exactly that day's own 24 hours. `precip_mm` uses
    the *following* day's 00:00 raw `tp` sample -- ERA5-Land's forecast
    accumulation resets there, so that single sample already holds the
    day's full total (`WebSearch`-confirmed: "the hour 00 UTC at day `d`
    gives the total accumulation value for the previous day `d-1`") -- and
    is `NaN` for any day whose own following-day 00:00 sample isn't present
    in `hourly` (expected when `hourly` doesn't extend a day past the last
    day of interest; documented, never fabricated, ADR-0028). `wind_speed_ms`
    is the daily mean of `sqrt(u10**2 + v10**2)`.

    Args:
        hourly: Must carry `t2m`/`d2m` (K), `tp` (m), `u10`/`v10` (m/s) --
            ERA5-Land's own short variable names -- and an hourly `time` dim.

    Returns:
        `xr.Dataset` with `t_min_c`, `t_max_c`, `t_mean_c`, `rh_mean_pct`,
        `rh_max_pct`, `precip_mm`, `wind_speed_ms`, one row per calendar day.
    """
    t_c = hourly["t2m"] - 273.15
    td_c = hourly["d2m"] - 273.15
    rh = dewpoint_to_rh(t_c, td_c)
    wind_speed = cast(xr.DataArray, np.sqrt(hourly["u10"] ** 2 + hourly["v10"] ** 2))

    daily = xr.Dataset(
        {
            "t_min_c": t_c.resample(time="1D").min(),
            "t_max_c": t_c.resample(time="1D").max(),
            "t_mean_c": t_c.resample(time="1D").mean(),
            "rh_mean_pct": rh.resample(time="1D").mean(),
            "rh_max_pct": rh.resample(time="1D").max(),
            "wind_speed_ms": wind_speed.resample(time="1D").mean(),
        }
    )

    tp_m = hourly["tp"]
    is_hour0 = (hourly["time"].dt.hour == 0).values
    hour0 = tp_m.isel(time=is_hour0)
    # hour0's own timestamp "day d" holds day (d-1)'s full-day total
    # (WebSearch-confirmed ERA5-Land accumulation convention) -- shift back
    # one day so it lands in the row it actually describes.
    precip_mm = hour0.assign_coords(time=hour0["time"] - np.timedelta64(1, "D")) * 1000.0

    daily["precip_mm"] = precip_mm.reindex(time=daily["time"], fill_value=np.nan)
    return daily
