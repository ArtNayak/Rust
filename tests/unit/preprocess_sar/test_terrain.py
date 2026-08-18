"""Unit tests for `pact.preprocess_sar.terrain` — T-028.

No test touches the network (ADR-0024): all fixtures are small, synthetic
`xr.DataArray`/`xr.Dataset` objects built inline.
"""

from __future__ import annotations

import numpy as np
import pytest
import xarray as xr

from pact.core.exceptions import PactError
from pact.preprocess_sar import terrain

_LINES = [0, 1]
_PIXELS = [0, 1, 2]


def _grid(
    values: list[list[float]], lines: list[int] = _LINES, pixels: list[int] = _PIXELS
) -> xr.DataArray:
    return xr.DataArray(
        np.array(values, dtype=np.float64),
        dims=("line", "pixel"),
        coords={"line": lines, "pixel": pixels},
    )


def _geom(
    incidence_deg: float, azimuth_spacing_m: float = 10.0, range_spacing_m: float = 10.0
) -> terrain.SarGeometry:
    # Constant incidence angle across the grid -- fine for hand-computed
    # cases, and .interp needs >=2 points on every axis (T-027's discovered
    # degenerate-axis issue), so the sparse grid duplicates both axes.
    incidence = _grid([[incidence_deg] * len(_PIXELS)] * len(_LINES))
    gcp = xr.Dataset(
        data_vars={
            "latitude": (("line", "pixel"), np.array([[28.0, 28.0, 28.0], [28.01, 28.01, 28.01]])),
            "longitude": (
                ("line", "pixel"),
                np.array([[77.0, 77.01, 77.02], [77.0, 77.01, 77.02]]),
            ),
            "height": (("line", "pixel"), np.full((2, 3), 250.0)),
        },
        coords={"line": _LINES, "pixel": _PIXELS},
    )
    return terrain.SarGeometry(
        incidence_angle_deg=incidence,
        azimuth_spacing_m=azimuth_spacing_m,
        range_spacing_m=range_spacing_m,
        gcp=gcp,
    )


# --- terrain_flatten -----------------------------------------------------


def test_terrain_flatten_hand_computed_flat_terrain() -> None:
    # Flat DEM -> theta_lia == theta_i. theta_i=45deg -> sin/cos = tan(45)=1,
    # so gamma0_linear == beta0 exactly.
    dem = _grid([[0.0] * 3] * 2)
    beta0 = _grid([[0.01] * 3] * 2)  # 0.01 linear == -20 dB
    geom = _geom(incidence_deg=45.0)

    gamma0_db = terrain.terrain_flatten(beta0, dem, geom)

    assert gamma0_db.values == pytest.approx(-20.0, abs=1e-4)


def test_terrain_flatten_raises_on_implausible() -> None:
    dem = _grid([[0.0] * 3] * 2)
    beta0 = _grid([[5.0] * 3] * 2)  # linear 5.0 -> gamma0 way above +5 dB
    geom = _geom(incidence_deg=45.0)

    with pytest.raises(PactError, match="gamma0_implausible"):
        terrain.terrain_flatten(beta0, dem, geom)


# Larger (4x6=24 px) grids for the nodata-fraction tests below -- reuses
# _geom()'s existing 2x3 GCP fixture unchanged (its sparse line/pixel range
# [0,1]x[0,2] covers these fractional coordinates fine via .interp()), so
# only beta0/dem need a bigger, non-uniform grid.
_BIG_LINES = [0.0, 0.33, 0.66, 1.0]
_BIG_PIXELS = [0.0, 0.4, 0.8, 1.2, 1.6, 2.0]


def test_terrain_flatten_tolerates_bounded_nodata_fraction() -> None:
    # Regression (T-030, live-verified, correcting T-028): a real rotated
    # swath leaves a small, bounded non-finite fraction after cropping to
    # its bounding box -- simulated here via one NaN beta0 pixel out of 24
    # (~4.2%, under terrain._MAX_NODATA_FRACTION's 5%).
    values = [[0.01] * 6 for _ in range(4)]
    values[0][0] = float("nan")
    beta0 = _grid(values, _BIG_LINES, _BIG_PIXELS)
    dem = _grid([[0.0] * 6] * 4, _BIG_LINES, _BIG_PIXELS)
    geom = _geom(incidence_deg=45.0)

    gamma0_db = terrain.terrain_flatten(beta0, dem, geom)

    assert np.isnan(gamma0_db.values[0, 0])  # stays nodata, never imputed
    assert gamma0_db.values[0, 1] == pytest.approx(-20.0, abs=1e-3)


def test_terrain_flatten_raises_when_nodata_fraction_too_high() -> None:
    # 23/24 (~96%) non-finite -- far past the 5% bound: a broken chain, not
    # real swath-rotation geometry, so this must still raise, not pass.
    values = [[float("nan")] * 6 for _ in range(4)]
    values[0][0] = 0.01
    beta0 = _grid(values, _BIG_LINES, _BIG_PIXELS)
    dem = _grid([[0.0] * 6] * 4, _BIG_LINES, _BIG_PIXELS)
    geom = _geom(incidence_deg=45.0)

    with pytest.raises(PactError, match="gamma0_too_much_nodata"):
        terrain.terrain_flatten(beta0, dem, geom)


# 200px (10x20) grids for the out-of-range-fraction tests -- 1% of 200 is 2
# pixels, too coarse for the 24px grid above to represent meaningfully.
_HUGE_LINES = np.linspace(0.0, 1.0, 10).tolist()
_HUGE_PIXELS = np.linspace(0.0, 2.0, 20).tolist()


def test_terrain_flatten_tolerates_bounded_out_of_range_fraction() -> None:
    # Regression (T-030, live-verified against 3 real scenes, correcting
    # T-028 a second time): a real swath is never 100% wheat/cropland -- a
    # small, bounded fraction of finite pixels legitimately falls outside
    # [-30, 5] dB (bright urban targets, water, shadow). Simulated here via
    # one deliberately implausible beta0 pixel out of 200 (0.5%, under
    # terrain._MAX_OUT_OF_RANGE_FRACTION's 1%).
    values = [[0.01] * 20 for _ in range(10)]  # 0.01 linear -> -20dB, in range
    values[0][0] = 5.0  # linear 5.0 -> gamma0 way above +5dB
    beta0 = _grid(values, _HUGE_LINES, _HUGE_PIXELS)
    dem = _grid([[0.0] * 20] * 10, _HUGE_LINES, _HUGE_PIXELS)
    geom = _geom(incidence_deg=45.0)

    gamma0_db = terrain.terrain_flatten(beta0, dem, geom)

    assert gamma0_db.values[0, 0] > terrain._GAMMA0_DB_MAX  # real value, not clamped
    assert gamma0_db.values[0, 1] == pytest.approx(-20.0, abs=1e-3)  # rest untouched


def test_terrain_flatten_raises_when_out_of_range_fraction_too_high() -> None:
    values = [[0.01] * 20 for _ in range(10)]
    for i in range(3):  # 3/200 = 1.5%, over the 1% bound
        values[0][i] = 5.0
    beta0 = _grid(values, _HUGE_LINES, _HUGE_PIXELS)
    dem = _grid([[0.0] * 20] * 10, _HUGE_LINES, _HUGE_PIXELS)
    geom = _geom(incidence_deg=45.0)

    with pytest.raises(PactError, match="gamma0_implausible"):
        terrain.terrain_flatten(beta0, dem, geom)


# --- gamma0_range_flag -----------------------------------------------------


def test_gamma0_range_flag_marks_only_finite_out_of_range() -> None:
    gamma0_db = _grid(
        [[-20.0, 10.0, -40.0], [float("nan"), 0.0, 5.0]]
    )  # in, >max, <min, nodata, in, at-max(in)

    flag = terrain.gamma0_range_flag(gamma0_db)

    assert flag.values.tolist() == [[False, True, True], [False, False, False]]


# --- layover_shadow_mask --------------------------------------------------


def test_layover_shadow_mask_nonempty_on_steep_fixture() -> None:
    # A steep artificial ridge: height jumps 500m over one 10m pixel step at
    # line 0, far exceeding arctan(...) >= theta_i=30deg for any reasonable slope.
    dem = _grid([[0.0, 500.0, 500.0], [0.0, 0.0, 0.0]])
    geom = _geom(incidence_deg=30.0)

    mask = terrain.layover_shadow_mask(dem, geom)

    assert bool(mask.values.any())


def test_layover_shadow_mask_empty_on_flat_fixture() -> None:
    dem = _grid([[100.0] * 3] * 2)
    geom = _geom(incidence_deg=30.0)

    mask = terrain.layover_shadow_mask(dem, geom)

    assert not mask.values.any()


# --- geocode ---------------------------------------------------------------


def test_geocode_output_crs_recorded_and_consistent() -> None:
    raster = _grid([[-15.0, -14.0, -13.0], [-16.0, -15.0, -14.0]])
    geom = _geom(incidence_deg=35.0)

    first = terrain.geocode(raster, geom, dst_crs="EPSG:32643", resolution_m=30.0)
    second = terrain.geocode(raster, geom, dst_crs="EPSG:32643", resolution_m=30.0)

    assert first.rio.crs.to_string() == "EPSG:32643"
    assert first.shape == second.shape
    np.testing.assert_array_equal(first.values, second.values)
