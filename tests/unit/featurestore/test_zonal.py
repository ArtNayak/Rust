"""T-043 — zonal statistics with exact partial-pixel weighting (M08)."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from pact.core.exceptions import MissingDataError, PactError
from pact.featurestore.zonal import zonal_stats

_CRS = "EPSG:32643"


def _write_raster(path: Path, arr: np.ndarray, nodata: float | None = None) -> None:
    # 5x5, 10m pixels, origin (0, 50) so row 0 spans y in [40, 50).
    transform = from_origin(0, 50, 10, 10)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=arr.shape[0],
        width=arr.shape[1],
        count=1,
        dtype=arr.dtype,
        crs=_CRS,
        transform=transform,
        nodata=nodata,
    ) as dst:
        dst.write(arr, 1)


@pytest.fixture
def raster_5x5(tmp_path: Path) -> Path:
    # Row 0 (y in [40,50)): 1 2 3 4 5 ; rows 1-4 constant 10 (unused by the polygons below).
    arr = np.full((5, 5), 10.0, dtype=np.float64)
    arr[0] = [1.0, 2.0, 3.0, 4.0, 5.0]
    path = tmp_path / "r.tif"
    _write_raster(path, arr)
    return path


def test_whole_pixel_weight_one(raster_5x5: Path) -> None:
    # Pixel (row=0, col=0) spans x in [0,10), y in [40,50), value 1.0.
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 10, 50)], crs=_CRS)
    out = zonal_stats(raster_5x5, parcels, ["mean"], cfg=None)
    assert out.loc[0, "mean"] == pytest.approx(1.0)


def test_hand_computed_fractional_edge(raster_5x5: Path) -> None:
    # Polygon covers pixel col=0 fully (value 1, weight 1.0) and half of
    # pixel col=1 (value 2, weight 0.5): x in [0, 15), y in [40, 50).
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 15, 50)], crs=_CRS)
    out = zonal_stats(raster_5x5, parcels, ["mean", "std", "median", "p10", "p90"], cfg=None)
    row = out.iloc[0]
    # weighted mean = (1*1.0 + 2*0.5) / 1.5 = 2/1.5
    assert row["mean"] == pytest.approx(2.0 / 1.5)
    # weighted std: sqrt(sum(w*(v-mean)^2)/sum(w))
    mean = 2.0 / 1.5
    expected_std = np.sqrt((1.0 * (1 - mean) ** 2 + 0.5 * (2 - mean) ** 2) / 1.5)
    assert row["std"] == pytest.approx(expected_std)
    # weighted percentile: values [1,2], weights [1.0,0.5] -> cw = [(1-0.5)/1.5, (1.5-0.25)/1.5]
    cw = [(1.0 - 0.5) / 1.5, (1.5 - 0.25) / 1.5]
    assert row["median"] == pytest.approx(np.interp(0.5, cw, [1.0, 2.0]))
    assert row["p10"] == pytest.approx(np.interp(0.10, cw, [1.0, 2.0]))
    assert row["p90"] == pytest.approx(np.interp(0.90, cw, [1.0, 2.0]))


def test_nodata_pixel_excluded_not_zero_filled(tmp_path: Path) -> None:
    arr = np.array([[1.0, -9999.0], [10.0, 10.0]], dtype=np.float64)
    path = tmp_path / "nd.tif"
    _write_raster(path, arr, nodata=-9999.0)
    # Polygon covers both top-row pixels equally.
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 20, 50)], crs=_CRS)
    out = zonal_stats(path, parcels, ["mean"], cfg=None)
    # Only the valid pixel (value 1.0) counts -- not averaged with a fabricated 0.
    assert out.loc[0, "mean"] == pytest.approx(1.0)


def test_parcel_with_zero_valid_overlap_raises(tmp_path: Path) -> None:
    arr = np.full((2, 2), -9999.0, dtype=np.float64)
    path = tmp_path / "allnodata.tif"
    _write_raster(path, arr, nodata=-9999.0)
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 20, 50)], crs=_CRS)
    with pytest.raises(MissingDataError):
        zonal_stats(path, parcels, ["mean"], cfg=None)


def test_multiple_parcels_one_row_each(raster_5x5: Path) -> None:
    parcels = gpd.GeoDataFrame(
        {"parcel_id": ["p1", "p2"]},
        geometry=[box(0, 40, 10, 50), box(10, 40, 20, 50)],
        crs=_CRS,
    )
    out = zonal_stats(raster_5x5, parcels, ["mean"], cfg=None)
    assert list(out["parcel_id"]) == ["p1", "p2"]
    assert out.loc[0, "mean"] == pytest.approx(1.0)
    assert out.loc[1, "mean"] == pytest.approx(2.0)


def test_unknown_stat_raises(raster_5x5: Path) -> None:
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 10, 50)], crs=_CRS)
    with pytest.raises(PactError):
        zonal_stats(raster_5x5, parcels, ["bogus_stat"], cfg=None)
