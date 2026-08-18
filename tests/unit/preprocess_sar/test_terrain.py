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
