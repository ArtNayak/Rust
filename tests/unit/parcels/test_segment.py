"""Unit tests for `pact.parcels.segment` — T-040 (ADR-0005)."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from omegaconf import OmegaConf
from rasterio.transform import from_origin

from pact.core.exceptions import PactError
from pact.parcels.segment import _spectral_gradient_u8, segment_parcels
from pact.preprocess_optical import chain

# UTM (EPSG:32643), 10 m pixels -> parcel area is exactly pixel_count * 100 m2,
# so the 0.2 ha (= 20 px) minimum is easy to reason about.
_CRS = "EPSG:32643"
_TRANSFORM = from_origin(west=500_000.0, north=2_200_000.0, xsize=10.0, ysize=10.0)


def _cfg(*, opening: int = 1, split: int = 2) -> OmegaConf:
    return OmegaConf.create(
        {
            "seed": 42,
            "parcels": {
                "min_area_ha": 0.2,
                "opening_iterations": opening,
                "split_erosion_px": split,
            },
        }
    )


_CFG = _cfg()


def _write_composite(
    path: Path, ndvi: np.ndarray | None = None, ny: int = 40, nx: int = 40
) -> None:
    if ndvi is None:
        ndvi = np.zeros((ny, nx), dtype=np.float32)
    da = xr.DataArray(ndvi.astype(np.float32), dims=("y", "x"))
    chain._write_interim_geotiff(path, {"ndvi": da}, _CRS, _TRANSFORM)


def _mask(ny: int = 40, nx: int = 40) -> np.ndarray:
    return np.zeros((ny, nx), dtype=np.int8)


def test_segment_parcels_no_polygon_below_min_area(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    _write_composite(composite)
    mask = _mask()
    mask[2:12, 2:12] = 1  # 10x10 = 100 px = 1.0 ha -- kept
    mask[30:32, 30:32] = 1  # 2x2 = 4 px = 0.04 ha -- dropped

    parcels = segment_parcels(mask, composite, _CFG)

    assert len(parcels) == 1
    assert (parcels["area_ha"] >= 0.2).all()


def test_segment_parcels_no_polygon_below_min_area_falsifiable(tmp_path: Path) -> None:
    # The filter is load-bearing: without it the 2x2 blob would survive.
    composite = tmp_path / "c.tif"
    _write_composite(composite)
    mask = _mask()
    mask[30:32, 30:32] = 1
    assert len(segment_parcels(mask, composite, _CFG)) == 0


def test_segment_parcels_deterministic(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    _write_composite(composite)
    mask = _mask()
    mask[2:12, 2:12] = 1
    mask[5:20, 24:34] = 1

    a = segment_parcels(mask, composite, _CFG)
    b = segment_parcels(mask, composite, _CFG)

    assert list(a["parcel_id"]) == list(b["parcel_id"])
    assert list(a.geometry.to_wkb()) == list(b.geometry.to_wkb())


def test_segment_parcels_separates_disjoint_blocks(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    _write_composite(composite)
    mask = _mask()
    mask[2:12, 2:12] = 1
    mask[2:12, 24:34] = 1  # separated by a non-wheat gap

    parcels = segment_parcels(mask, composite, _CFG)

    assert len(parcels) == 2
    assert parcels["parcel_id"].nunique() == 2


def test_segment_parcels_empty_mask_returns_empty(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    _write_composite(composite)

    parcels = segment_parcels(_mask(), composite, _CFG)

    assert len(parcels) == 0
    assert list(parcels.columns) == ["parcel_id", "geometry", "area_ha"]
    assert parcels.crs == _CRS


def test_segment_parcels_treats_nodata_and_nonwheat_alike(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    _write_composite(composite)
    mask = _mask()
    mask[0:20, 0:20] = -1  # nodata block
    mask[0:20, 20:40] = 0  # explicit non-wheat block
    mask[22:34, 22:34] = 1  # the only wheat

    parcels = segment_parcels(mask, composite, _CFG)

    assert len(parcels) == 1


def test_segment_parcels_area_ha_is_hectares(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    _write_composite(composite)
    mask = _mask()
    mask[4:16, 4:16] = 1  # 12x12 = 144 px * 100 m2 = 14_400 m2 = 1.44 ha

    # opening/split off -> isolate the m2 -> ha conversion from morphology.
    parcels = segment_parcels(mask, composite, _cfg(opening=0, split=0))

    assert len(parcels) == 1
    assert parcels["area_ha"].iloc[0] == pytest.approx(1.44, rel=1e-3)


def _joined_fields() -> tuple[np.ndarray, np.ndarray]:
    """Two wheat blocks bridged by a 4px neck (survives opening, severed by the
    2px split-erosion); NDVI differs across blocks."""
    mask = _mask()
    mask[4:16, 4:16] = 1  # left field
    mask[4:16, 22:34] = 1  # right field
    mask[8:12, 16:22] = 1  # neck -- one contiguous component
    ndvi = np.zeros((40, 40), dtype=np.float32)
    ndvi[mask == 1] = 0.35
    ndvi[4:16, 22:34] = 0.75  # a real reflectance boundary between the two
    return mask, ndvi


def test_segment_parcels_splits_fields_joined_by_a_neck(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    mask, ndvi = _joined_fields()
    _write_composite(composite, ndvi)

    parcels = segment_parcels(mask, composite, _CFG)

    assert len(parcels) == 2  # the gradient watershed cut the contiguous block


def test_segment_parcels_no_split_when_disabled(tmp_path: Path) -> None:
    # falsifiable pair: split_erosion_px=0 -> the same block stays a single parcel.
    composite = tmp_path / "c.tif"
    mask, ndvi = _joined_fields()
    _write_composite(composite, ndvi)
    assert len(segment_parcels(mask, composite, _cfg(split=0))) == 1


def test_segment_parcels_does_not_oversegment_uniform_block(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    ndvi = np.zeros((40, 40), dtype=np.float32)
    ndvi[6:30, 6:30] = 0.6  # one solid block, no internal boundary
    _write_composite(composite, ndvi)
    mask = _mask()
    mask[6:30, 6:30] = 1

    parcels = segment_parcels(mask, composite, _CFG)

    assert len(parcels) == 1  # erosion keeps it one piece -> watershed not triggered


def test_segment_parcels_raises_on_shape_mismatch(tmp_path: Path) -> None:
    composite = tmp_path / "c.tif"
    _write_composite(composite, ny=40, nx=40)
    with pytest.raises(PactError, match="shape"):
        segment_parcels(_mask(ny=30, nx=30), composite, _CFG)


def test_segment_parcels_reports_count(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    composite = tmp_path / "c.tif"
    _write_composite(composite)
    mask = _mask()
    mask[2:12, 2:12] = 1

    with caplog.at_level(logging.INFO, logger="pact.parcels.segment"):
        segment_parcels(mask, composite, _CFG)

    assert any("segmented 1 parcel" in r.message for r in caplog.records)


def test_spectral_gradient_u8_float32_input_matches_float64() -> None:
    """T-122 perf finding (Pune/2021): `segment_parcels` used to force its
    whole multi-band read to float64 before calling this function, even
    though this function already upcasts each band to float64 itself, one
    band at a time, inside its own loop -- an outer upcast only doubled peak
    memory for no behavioural difference. Proves that claim: float32 and
    float64 stacks carrying the same values must give bit-identical output.
    """
    rng = np.random.default_rng(0)
    wheat = np.ones((30, 30), dtype=bool)
    wheat[0, 0] = False  # exercise the "outside wheat -> walled off" branch
    # float32 is the ground truth (what rasterio.read() returns for this
    # project's composites) -- upcasting float32 -> float64 is lossless (every
    # float32 value is exactly representable in float64), so this models the
    # real "native float32 read" vs "old eager float64 upcast" comparison
    # correctly. Downcasting a float64 array to float32 instead would lose
    # precision and not prove the real equivalence.
    stack32 = rng.uniform(0.0, 1.0, size=(3, 30, 30)).astype(np.float32)
    stack64 = stack32.astype(np.float64)

    out32 = _spectral_gradient_u8(stack32, wheat)
    out64 = _spectral_gradient_u8(stack64, wheat)

    np.testing.assert_array_equal(out32, out64)
