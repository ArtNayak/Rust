"""Unit tests for `pact.preprocess_optical.masking` — T-031."""

from __future__ import annotations

import numpy as np
import pytest
import xarray as xr
from omegaconf import DictConfig
from rasterio.transform import from_origin
from shapely.geometry import box

from pact.core.exceptions import DataContractViolation
from pact.preprocess_optical import masking

_CFG = DictConfig({"features": {"mask_scl_classes": [0, 1, 3, 8, 9, 10, 11]}})


def _scl(values: list[list[int]]) -> xr.DataArray:
    return xr.DataArray(np.array(values, dtype=np.int32), dims=("y", "x"))


def _geo_bool(values: list[list[bool]]) -> xr.DataArray:
    """A boolean grid georeferenced like `terrain.geocode`'s output: 10 m
    pixels, origin at (0, 40) in EPSG:32643, dims `(y, x)`."""
    da = xr.DataArray(np.array(values, dtype=bool), dims=("y", "x"))
    transform = from_origin(west=0.0, north=40.0, xsize=10.0, ysize=10.0)
    da = da.rio.write_crs("EPSG:32643")
    da.rio.write_transform(transform, inplace=True)
    return da


# --- scl_mask --------------------------------------------------------------


def test_scl_mask_flags_labelled_cloudy_pixels() -> None:
    # 4 vegetation (clean) mixed with one of every masked class.
    scl = _scl(
        [
            [4, 0, 1, 3],
            [4, 8, 9, 10],
            [4, 11, 4, 4],
        ]
    )
    mask = masking.scl_mask(scl, _CFG)
    assert mask.values.tolist() == [
        [False, True, True, True],
        [False, True, True, True],
        [False, True, False, False],
    ]


def test_scl_mask_leaves_land_cover_classes_unmasked() -> None:
    # topographic shadow, not-vegetated, water, unclassified — real land
    # cover, not artifacts, outside this module's declared scope.
    scl = _scl([[2, 5, 6, 7]])
    mask = masking.scl_mask(scl, _CFG)
    assert not mask.values.any()


def test_scl_mask_raises_on_invalid_code() -> None:
    scl = _scl([[4, 12]])  # 12 is outside Sen2Cor's 0-11 range
    with pytest.raises(DataContractViolation):
        masking.scl_mask(scl, _CFG)


# --- cloud_proximity ---------------------------------------------------------


def test_cloud_proximity_zero_at_cloud_pixel() -> None:
    mask = _geo_bool([[False, False], [False, True]])
    dist = masking.cloud_proximity(mask, max_dist_px=10)
    assert dist.values[1, 1] == 0.0


def test_cloud_proximity_hand_computed_distance() -> None:
    values = [[False] * 5 for _ in range(5)]
    values[2][2] = True  # single cloud pixel at the center
    mask = _geo_bool(values)
    dist = masking.cloud_proximity(mask, max_dist_px=10)
    assert dist.values[2, 2] == pytest.approx(0.0)
    assert dist.values[0, 2] == pytest.approx(2.0)  # 2 rows away, same column
    assert dist.values[2, 0] == pytest.approx(2.0)  # 2 columns away, same row
    assert dist.values[0, 0] == pytest.approx(2.0 * 2**0.5)  # diagonal


def test_cloud_proximity_clips_at_max_dist() -> None:
    values = [[False] * 5 for _ in range(5)]
    values[0][0] = True  # true distance to the far corner is sqrt(32) ~= 5.66
    mask = _geo_bool(values)
    dist = masking.cloud_proximity(mask, max_dist_px=1)
    assert dist.values[4, 4] == 1.0


def test_cloud_proximity_all_clear_scene() -> None:
    mask = _geo_bool([[False, False], [False, False]])
    dist = masking.cloud_proximity(mask, max_dist_px=5)
    assert (dist.values == 5.0).all()


def test_cloud_proximity_rejects_non_positive_max_dist() -> None:
    mask = _geo_bool([[False, False], [False, False]])
    with pytest.raises(ValueError, match="max_dist_px"):
        masking.cloud_proximity(mask, max_dist_px=0)


# --- valid_fraction ------------------------------------------------------------

# 4x4 grid, 10 m pixels, origin (0, 40) EPSG:32643 -- pixel (row, col) spans
# x in [col*10, col*10+10], y in [40-(row+1)*10, 40-row*10].
_LEFT_HALF = box(0.0, 0.0, 20.0, 40.0)  # covers columns 0-1, all 4 rows


def test_valid_fraction_partially_masked_parcel() -> None:
    values = [[False] * 4 for _ in range(4)]
    values[0][0] = True  # one masked pixel inside the geometry
    values[3][3] = True  # one masked pixel outside the geometry (ignored)
    mask = _geo_bool(values)
    frac = masking.valid_fraction(mask, _LEFT_HALF)
    assert frac == pytest.approx(7 / 8)  # 8 pixels inside, 1 masked


def test_valid_fraction_fully_clean_parcel() -> None:
    mask = _geo_bool([[False] * 4 for _ in range(4)])
    assert masking.valid_fraction(mask, _LEFT_HALF) == pytest.approx(1.0)


def test_valid_fraction_raises_when_geom_outside_grid() -> None:
    mask = _geo_bool([[False] * 4 for _ in range(4)])
    far_away = box(10_000.0, 10_000.0, 10_010.0, 10_010.0)
    with pytest.raises(DataContractViolation):
        masking.valid_fraction(mask, far_away)
