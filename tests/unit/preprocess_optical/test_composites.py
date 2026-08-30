"""Unit tests for `pact.preprocess_optical.composites` — T-034.

Fixture scenes are written directly via `chain._write_interim_geotiff` —
exactly the function `process_scene` (T-033) itself calls to produce a real
composite input — rather than re-running the whole masking/indices chain,
which these tests don't exercise.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pytest
import rasterio
import xarray as xr
from omegaconf import DictConfig
from rasterio.transform import from_origin

from pact.core.exceptions import PactError
from pact.preprocess_optical import chain, composites


def _cfg(tmp_path: Path) -> DictConfig:
    return DictConfig(
        {
            "paths": {"root": str(tmp_path)},
            "features": {"dst_crs": "EPSG:32643"},
        }
    )


def _write_scene(
    path: Path,
    bands: dict[str, np.ndarray],
    transform: rasterio.Affine,
    dst_crs: str = "EPSG:32643",
) -> None:
    das = {
        name: xr.DataArray(arr.astype(np.float32), dims=("y", "x")) for name, arr in bands.items()
    }
    chain._write_interim_geotiff(path, das, dst_crs, transform)


_TRANSFORM = from_origin(west=0.0, north=40.0, xsize=10.0, ysize=10.0)


def _read_band(path: Path, name: str) -> np.ndarray:
    with rasterio.open(path) as ds:
        names = [ds.descriptions[i] for i in range(ds.count)]
        return ds.read(names.index(name) + 1)


# --- seasonal_composite --------------------------------------------------------


def test_seasonal_composite_hand_computed_nanmedian(tmp_path: Path) -> None:
    scene1 = tmp_path / "scene1.tif"
    scene2 = tmp_path / "scene2.tif"
    _write_scene(scene1, {"ndvi": np.array([[0.1, 0.2], [0.3, 0.4]])}, _TRANSFORM)
    _write_scene(scene2, {"ndvi": np.array([[0.5, 0.0], [0.3, 0.8]])}, _TRANSFORM)

    out = composites.seasonal_composite([scene1, scene2], _cfg(tmp_path))

    ndvi = _read_band(out, "ndvi")
    # Median of 2 values == their mean.
    expected = np.array([[0.3, 0.1], [0.3, 0.6]], dtype=np.float32)
    np.testing.assert_allclose(ndvi, expected, atol=1e-6)


def test_seasonal_composite_single_scene_returns_it_unchanged(tmp_path: Path) -> None:
    scene1 = tmp_path / "scene1.tif"
    values = np.array([[0.1, 0.2], [0.3, 0.4]])
    _write_scene(scene1, {"ndvi": values}, _TRANSFORM)

    out = composites.seasonal_composite([scene1], _cfg(tmp_path))

    np.testing.assert_allclose(_read_band(out, "ndvi"), values.astype(np.float32))


def test_seasonal_composite_all_nan_pixel_stays_nan(tmp_path: Path) -> None:
    scene1 = tmp_path / "scene1.tif"
    scene2 = tmp_path / "scene2.tif"
    _write_scene(scene1, {"ndvi": np.array([[np.nan, 0.2], [0.3, 0.4]])}, _TRANSFORM)
    _write_scene(scene2, {"ndvi": np.array([[np.nan, 0.6], [0.3, 0.8]])}, _TRANSFORM)

    out = composites.seasonal_composite([scene1, scene2], _cfg(tmp_path))

    ndvi = _read_band(out, "ndvi")
    assert np.isnan(ndvi[0, 0])  # masked in every scene -- stays NaN, never fabricated
    assert ndvi[0, 1] == pytest.approx(0.4)


def test_seasonal_composite_empty_list_raises(tmp_path: Path) -> None:
    with pytest.raises(PactError):
        composites.seasonal_composite([], _cfg(tmp_path))


def test_seasonal_composite_band_mismatch_raises(tmp_path: Path) -> None:
    scene1 = tmp_path / "scene1.tif"
    scene2 = tmp_path / "scene2.tif"
    _write_scene(scene1, {"ndvi": np.zeros((2, 2)), "b02": np.zeros((2, 2))}, _TRANSFORM)
    _write_scene(scene2, {"ndvi": np.zeros((2, 2)), "b03": np.zeros((2, 2))}, _TRANSFORM)

    with pytest.raises(PactError):
        composites.seasonal_composite([scene1, scene2], _cfg(tmp_path))


def test_seasonal_composite_aligns_mismatched_grids(tmp_path: Path) -> None:
    reference = tmp_path / "reference.tif"
    larger = tmp_path / "larger.tif"
    ref_values = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0, 8.0, 9.0]])
    larger_values = np.array(
        [
            [10.0, 20.0, 30.0, 40.0],
            [50.0, 60.0, 70.0, 80.0],
            [90.0, 100.0, 110.0, 120.0],
            [130.0, 140.0, 150.0, 160.0],
        ]
    )
    # Same origin/resolution as `_TRANSFORM` -- only extent differs, so
    # `reproject_match` degenerates to an exact crop, no interpolation.
    _write_scene(reference, {"ndvi": ref_values}, _TRANSFORM)
    _write_scene(larger, {"ndvi": larger_values}, _TRANSFORM)

    out = composites.seasonal_composite([reference, larger], _cfg(tmp_path))

    ndvi = _read_band(out, "ndvi")
    assert ndvi.shape == (3, 3)  # follows the reference (first scene), not the larger one
    cropped = larger_values[:3, :3]
    expected = (ref_values + cropped) / 2  # median of 2 == mean
    np.testing.assert_allclose(ndvi, expected, atol=1e-5)


def test_seasonal_composite_multi_band_each_band_keeps_its_own_values(tmp_path: Path) -> None:
    # OBS-020's per-band restructuring means each band is sliced and
    # reprojected independently -- distinct per-band values catch a "wrong
    # band index" regression that every other test here (all single-band)
    # cannot: they'd pass even if every band silently got band 0's data.
    scene1 = tmp_path / "scene1.tif"
    scene2 = tmp_path / "scene2.tif"
    _write_scene(
        scene1,
        {"ndvi": np.array([[0.1, 0.2]]), "b02": np.array([[10.0, 20.0]])},
        _TRANSFORM,
    )
    _write_scene(
        scene2,
        {"ndvi": np.array([[0.3, 0.4]]), "b02": np.array([[30.0, 40.0]])},
        _TRANSFORM,
    )

    out = composites.seasonal_composite([scene1, scene2], _cfg(tmp_path))

    np.testing.assert_allclose(_read_band(out, "ndvi"), [[0.2, 0.3]], atol=1e-6)
    np.testing.assert_allclose(_read_band(out, "b02"), [[20.0, 30.0]], atol=1e-6)


def test_seasonal_composite_multi_tile_matches_untiled_reference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # OBS-024: row-tiling the median must be exact, not approximate -- force
    # a tiny tile size (1 row) on a taller-than-one-tile raster so the tile
    # loop actually runs multiple iterations, including a boundary between
    # tiles, and check every row against a hand-computed nanmedian.
    monkeypatch.setattr(composites, "_COMPOSITE_TILE_TARGET_CELLS", 1)
    scene1 = tmp_path / "scene1.tif"
    scene2 = tmp_path / "scene2.tif"
    scene3 = tmp_path / "scene3.tif"
    values1 = np.array([[0.1, 0.2], [np.nan, 0.4], [0.5, 0.6], [0.7, 0.8], [0.9, 1.0]])
    values2 = np.array([[0.3, 0.0], [0.6, 0.8], [0.1, 0.2], [0.5, 0.4], [0.3, 0.6]])
    values3 = np.array([[0.5, 0.4], [0.9, np.nan], [0.9, 0.8], [0.1, 0.0], [0.5, 0.2]])
    _write_scene(scene1, {"ndvi": values1}, _TRANSFORM)
    _write_scene(scene2, {"ndvi": values2}, _TRANSFORM)
    _write_scene(scene3, {"ndvi": values3}, _TRANSFORM)

    out = composites.seasonal_composite([scene1, scene2, scene3], _cfg(tmp_path))

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        expected = np.nanmedian(np.stack([values1, values2, values3]), axis=0)
    np.testing.assert_allclose(_read_band(out, "ndvi"), expected.astype(np.float32), atol=1e-6)


def test_seasonal_composite_multi_band_multi_tile_survives_and_matches_reference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Real bug (2026-08-31): compression + multiple row-tiles per band wrote
    # a corrupt GeoTIFF under the default pixel interleaving -- each test
    # above exercises multi-band OR multi-tile, never both together, which
    # is exactly the combination that broke (out.write's band-outer,
    # row-tile-inner loop revisits already-compressed blocks under
    # INTERLEAVE=PIXEL). Force both at once and actually re-read every band.
    monkeypatch.setattr(composites, "_COMPOSITE_TILE_TARGET_CELLS", 1)
    scene1 = tmp_path / "scene1.tif"
    scene2 = tmp_path / "scene2.tif"
    ndvi1 = np.array([[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]])
    ndvi2 = np.array([[0.3, 0.0], [0.5, 0.6], [0.1, 0.2]])
    b02_1 = np.array([[10.0, 20.0], [30.0, 40.0], [50.0, 60.0]])
    b02_2 = np.array([[30.0, 40.0], [50.0, 20.0], [70.0, 80.0]])
    _write_scene(scene1, {"ndvi": ndvi1, "b02": b02_1}, _TRANSFORM)
    _write_scene(scene2, {"ndvi": ndvi2, "b02": b02_2}, _TRANSFORM)

    out = composites.seasonal_composite([scene1, scene2], _cfg(tmp_path))

    np.testing.assert_allclose(_read_band(out, "ndvi"), (ndvi1 + ndvi2) / 2, atol=1e-6)
    np.testing.assert_allclose(_read_band(out, "b02"), (b02_1 + b02_2) / 2, atol=1e-6)


def test_seasonal_composite_deterministic(tmp_path: Path) -> None:
    scene1 = tmp_path / "scene1.tif"
    scene2 = tmp_path / "scene2.tif"
    _write_scene(scene1, {"ndvi": np.array([[0.1, 0.2], [0.3, 0.4]])}, _TRANSFORM)
    _write_scene(scene2, {"ndvi": np.array([[0.5, 0.0], [0.3, 0.8]])}, _TRANSFORM)

    cfg = _cfg(tmp_path)
    out1 = composites.seasonal_composite([scene1, scene2], cfg)
    out1_bytes = out1.read_bytes()
    out2 = composites.seasonal_composite([scene1, scene2], cfg)
    assert out1_bytes == out2.read_bytes()
