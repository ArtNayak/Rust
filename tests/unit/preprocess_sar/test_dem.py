"""Unit tests for `pact.preprocess_sar.dem` — T-026.

No test touches the network (ADR-0024): `_download_tile` is monkeypatched
to return small, real, locally-written GeoTIFFs (same fixture-writing
pattern as `tests/fixtures/generate.py`'s `generate_raster`, kept local
to this file since it's DEM-specific).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from omegaconf import DictConfig
from rasterio.transform import from_origin
from shapely.geometry import MultiPolygon, box

from pact.core.exceptions import PactError
from pact.preprocess_sar import dem

_CFG = DictConfig({})  # acquire_dem doesn't read from cfg — see its docstring


def _write_raster(
    path: Path, array: np.ndarray, origin: tuple[float, float], pixel_size: float
) -> None:
    transform = from_origin(west=origin[0], north=origin[1], xsize=pixel_size, ysize=pixel_size)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=array.shape[0],
        width=array.shape[1],
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=dem._NODATA,
    ) as dst:
        dst.write(array.astype("float32"), 1)


# --- _tile_id / tiles_for_aoi (pure) -----------------------------------------


@pytest.mark.parametrize(
    ("lat", "lon", "expected"),
    [
        (30, 75, "N30_00_E075_00"),
        (-5, 75, "S05_00_E075_00"),
        (30, -75, "N30_00_W075_00"),
        (-5, -75, "S05_00_W075_00"),
        (0, 0, "N00_00_E000_00"),
    ],
)
def test_tile_id_formats_ne_sw_quadrants(lat: int, lon: int, expected: str) -> None:
    assert dem._tile_id(lat, lon) == expected


def test_tiles_for_aoi_covers_all_overlapping_cells() -> None:
    aoi = box(75.5, 30.5, 76.5, 31.5)  # spans both a lat and a lon tile boundary
    tiles = dem.tiles_for_aoi(aoi)
    assert set(tiles) == {
        "N30_00_E075_00",
        "N30_00_E076_00",
        "N31_00_E075_00",
        "N31_00_E076_00",
    }


def test_tiles_for_aoi_single_cell() -> None:
    aoi = box(75.1, 30.1, 75.9, 30.9)
    assert dem.tiles_for_aoi(aoi) == ["N30_00_E075_00"]


def test_tiles_for_aoi_multipolygon_uses_per_part_bounds_not_the_union_bbox() -> None:
    # Live incident, 2026-09-13: two far-apart 1-tile districts (Karnataka,
    # ~15N; Himachal Pradesh, ~31N) unioned into a MultiPolygon must tile to
    # just their own 2 cells -- not the ~16x16 grid the bbox of the whole
    # union would span.
    far_apart = MultiPolygon([box(75.1, 15.1, 75.9, 15.9), box(76.1, 31.1, 76.9, 31.9)])
    assert set(dem.tiles_for_aoi(far_apart)) == {"N15_00_E075_00", "N31_00_E076_00"}


def test_tiles_for_aoi_multipolygon_dedupes_adjacent_parts() -> None:
    # Two parts of the same MultiPolygon that happen to share a tile cell
    # must not produce that tile id twice.
    same_cell = MultiPolygon([box(75.1, 30.1, 75.4, 30.4), box(75.5, 30.5, 75.9, 30.9)])
    assert dem.tiles_for_aoi(same_cell) == ["N30_00_E075_00"]


# --- detect_voids / fill_voids (pure) ----------------------------------------


def test_detect_voids_finds_nodata_pixels() -> None:
    arr = np.array([[1.0, dem._NODATA], [2.0, 3.0]], dtype=np.float32)
    mask = dem.detect_voids(arr, dem._NODATA)
    assert mask.tolist() == [[False, True], [False, False]]


def test_detect_voids_none_when_no_nodata() -> None:
    arr = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)
    assert not dem.detect_voids(arr, dem._NODATA).any()


def test_fill_voids_replaces_only_void_pixels() -> None:
    fine = np.array([[1.0, dem._NODATA], [3.0, dem._NODATA]], dtype=np.float32)
    coarse = np.array([[9.0, 20.0], [9.0, 40.0]], dtype=np.float32)
    mask = dem.detect_voids(fine, dem._NODATA)
    filled = dem.fill_voids(fine, mask, coarse)
    assert filled.tolist() == [[1.0, 20.0], [3.0, 40.0]]
    assert fine.tolist() == [[1.0, dem._NODATA], [3.0, dem._NODATA]]  # not mutated in place


# --- acquire_dem --------------------------------------------------------------


def test_acquire_dem_mosaics_two_tiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tile_a = tmp_path / "cache" / "a.tif"
    tile_b = tmp_path / "cache" / "b.tif"
    tile_a.parent.mkdir(parents=True)
    _write_raster(tile_a, np.full((4, 4), 100.0), origin=(75.00, 31.00), pixel_size=0.01)
    _write_raster(tile_b, np.full((4, 4), 200.0), origin=(75.04, 31.00), pixel_size=0.01)

    monkeypatch.setattr(dem, "tiles_for_aoi", lambda aoi: ["a", "b"])

    def _fake_download(tile_id: str, bucket: str, code: str, dest_dir: Path) -> Path:
        return {"a": tile_a, "b": tile_b}[tile_id]

    monkeypatch.setattr(dem, "_download_tile", _fake_download)

    result = dem.acquire_dem(box(75.0, 30.9, 75.08, 31.0), tmp_path / "out.tif", _CFG)

    assert result.n_void_pixels == 0
    assert result.n_filled_pixels == 0
    assert result.quarantined_tiles == []
    with rasterio.open(result.path) as out:
        assert out.count == 2
        assert out.width == 8  # two 4-px-wide tiles, abutting
        assert out.height == 4
        assert out.descriptions == ("elevation_m", "void_filled_flag")


def test_acquire_dem_fills_voids_from_coarse_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fine_path = tmp_path / "cache" / "fine.tif"
    coarse_path = tmp_path / "cache" / "coarse.tif"
    fine_path.parent.mkdir(parents=True)
    fine = np.array([[100.0, dem._NODATA], [100.0, dem._NODATA]])
    coarse = np.array([[90.0, 88.0], [90.0, 88.0]])
    _write_raster(fine_path, fine, origin=(75.0, 31.0), pixel_size=0.01)
    _write_raster(coarse_path, coarse, origin=(75.0, 31.0), pixel_size=0.01)

    monkeypatch.setattr(dem, "tiles_for_aoi", lambda aoi: ["t"])

    def _fake_download(tile_id: str, bucket: str, code: str, dest_dir: Path) -> Path:
        return fine_path if bucket == dem._GLO30_BUCKET else coarse_path

    monkeypatch.setattr(dem, "_download_tile", _fake_download)

    result = dem.acquire_dem(box(75.0, 30.98, 75.02, 31.0), tmp_path / "out.tif", _CFG)

    assert result.n_void_pixels == 2
    assert result.n_filled_pixels == 2
    with rasterio.open(result.path) as out:
        elevation = out.read(1)
        flag = out.read(2)
        assert not (elevation == dem._NODATA).any()  # voids filled, none left
        assert flag.sum() == 2  # 2 pixels flagged as originally void


def test_acquire_dem_quarantines_missing_tile_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    good_path = tmp_path / "cache" / "good.tif"
    good_path.parent.mkdir(parents=True)
    _write_raster(good_path, np.full((4, 4), 100.0), origin=(75.0, 31.0), pixel_size=0.01)

    monkeypatch.setattr(dem, "tiles_for_aoi", lambda aoi: ["good", "missing"])

    def _fake_download(tile_id: str, bucket: str, code: str, dest_dir: Path) -> Path:
        if tile_id == "missing":
            raise PactError("gone", stage="preprocess_sar", reason_code="dem_tile_unavailable")
        return good_path

    monkeypatch.setattr(dem, "_download_tile", _fake_download)

    result = dem.acquire_dem(box(75.0, 30.9, 75.08, 31.0), tmp_path / "out.tif", _CFG)

    assert result.quarantined_tiles == ["missing"]
    assert result.path.exists()


def test_acquire_dem_raises_when_zero_tiles_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dem, "tiles_for_aoi", lambda aoi: ["a", "b"])

    def _always_fail(tile_id: str, bucket: str, code: str, dest_dir: Path) -> Path:
        raise PactError("gone", stage="preprocess_sar", reason_code="dem_tile_unavailable")

    monkeypatch.setattr(dem, "_download_tile", _always_fail)

    with pytest.raises(PactError, match="dem_no_coverage"):
        dem.acquire_dem(box(75.0, 30.9, 75.08, 31.0), tmp_path / "out.tif", _CFG)


class _FakeResponse:
    """A "clean" truncated HTTP response -- ok, complete, just short (T-110:
    the real failure shape is a ranged/CDN transfer that finishes without
    raising, not a dropped connection)."""

    def __init__(self, body: bytes) -> None:
        self.status_code = 200
        self.ok = True
        self._body = body

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def iter_content(self, chunk_size: int) -> Any:
        yield self._body


class _FakeSession:
    def get(self, url: str, stream: bool, timeout: int) -> _FakeResponse:
        return _FakeResponse(b"not a real geotiff, truncated mid-transfer")


def test_download_tile_rejects_unreadable_file_and_does_not_cache_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A truncated-but-complete download must raise, not silently cache a
    corrupt tile that `path.exists()` would trust forever on the next run
    (T-110: exactly this shape truncated a WorldCereal extraction at 328 of
    503 MB with no error)."""
    monkeypatch.setattr(dem, "_http_session", lambda: _FakeSession())

    with pytest.raises(PactError, match="dem_tile_corrupt"):
        dem._download_tile("bad", dem._GLO30_BUCKET, dem._GLO30_CODE, tmp_path)

    assert not (tmp_path / "bad.tif").exists()
