"""Unit tests for `pact.parcels.labels` — T-038."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import rasterio
import xarray as xr
from rasterio.transform import from_origin
from shapely.geometry import Point, box

from pact.core.exceptions import MissingDataError, PactError
from pact.parcels.labels import (
    assemble_worldcereal_labels,
    assemble_worldcereal_raster_labels,
    sample_label_candidates,
    split_holdout,
    write_label_manifest,
)
from pact.preprocess_optical import chain

# --- assemble_worldcereal_labels ------------------------------------------------


def _write_geoparquet(path: Path, rows: list[dict]) -> None:
    import shapely.wkb

    table = pa.table(
        {
            "Crop": [r["Crop"] for r in rows],
            "Country (Admin 0)": [r["Country (Admin 0)"] for r in rows],
            "geometry": [shapely.wkb.dumps(r["geometry"]) for r in rows],
        }
    )
    pq.write_table(table, path)


def test_assemble_worldcereal_labels_maps_crop_and_filters_by_district(tmp_path: Path) -> None:
    district_a = box(0, 0, 1, 1)  # unit square
    district_b = box(10, 10, 11, 11)
    rows = [
        {"Crop": "Winter Cereals", "Country (Admin 0)": "India", "geometry": Point(0.5, 0.5)},
        {"Crop": "Maize", "Country (Admin 0)": "India", "geometry": Point(0.4, 0.4)},
        {"Crop": "Winter Cereals", "Country (Admin 0)": "India", "geometry": Point(10.5, 10.5)},
        # outside both districts -- must not appear
        {"Crop": "Winter Cereals", "Country (Admin 0)": "India", "geometry": Point(50, 50)},
        # right country class but wrong country -- must not appear
        {"Crop": "Winter Cereals", "Country (Admin 0)": "Pakistan", "geometry": Point(0.6, 0.6)},
    ]
    geoparquet_path = tmp_path / "worldcereal.geoparquet"
    _write_geoparquet(geoparquet_path, rows)

    districts = gpd.GeoDataFrame(
        {"district": ["A", "B"], "state": ["StateA", "StateB"]},
        geometry=[district_a, district_b],
        crs="EPSG:4326",
    )

    result = assemble_worldcereal_labels(geoparquet_path, districts, 2021, cfg=None)

    assert len(result) == 3  # the 3 India points inside district A or B
    assert set(result["district"]) == {"A", "B"}
    a_rows = result[result["district"] == "A"]
    assert sorted(a_rows["label"].tolist()) == [0, 1]  # Maize=0, Winter Cereals=1
    b_rows = result[result["district"] == "B"]
    assert b_rows["label"].tolist() == [1]
    assert (result["label_source"] == "worldcereal_wintercereals_2021_scaled_v1").all()
    assert result["label_confidence_note"].notna().all()
    assert (result["label_confidence"] == "high").all()  # C-15, T-039/OBS-022


def test_assemble_worldcereal_labels_rejects_non_2021_season(tmp_path: Path) -> None:
    geoparquet_path = tmp_path / "worldcereal.geoparquet"
    _write_geoparquet(
        geoparquet_path,
        [{"Crop": "Winter Cereals", "Country (Admin 0)": "India", "geometry": Point(0.5, 0.5)}],
    )
    districts = gpd.GeoDataFrame(
        {"district": ["A"], "state": ["StateA"]}, geometry=[box(0, 0, 1, 1)], crs="EPSG:4326"
    )
    with pytest.raises(PactError):
        assemble_worldcereal_labels(geoparquet_path, districts, 2020, cfg=None)


# --- assemble_worldcereal_raster_labels -----------------------------------------

_AEZ_TRANSFORM = from_origin(west=0.0, north=4.0, xsize=1.0, ysize=1.0)


def _write_aez_raster(path: Path, array: np.ndarray) -> None:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=4,
        width=4,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=_AEZ_TRANSFORM,
        nodata=255,
    ) as dst:
        dst.write(array.astype("uint8"), 1)


def test_assemble_worldcereal_raster_labels_filters_by_confidence_uniformly(
    tmp_path: Path,
) -> None:
    # 4x4 AEZ grid. Row 0: 2 confident wheat pixels, 1 LOW-confidence wheat
    # pixel (must be excluded) sharing (row,col)=(0,2). Rows 2-3: confident
    # non-wheat/non-cropland negative pool.
    wc = np.array([[100, 100, 100, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], dtype=np.uint8)
    tc = np.array([[100, 100, 100, 0], [100, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], dtype=np.uint8)
    wc_conf = np.full((4, 4), 95, dtype=np.uint8)
    wc_conf[0, 2] = 50  # the one low-confidence wheat pixel
    tc_conf = np.full((4, 4), 95, dtype=np.uint8)

    raster_dir = tmp_path / "rasters"
    raster_dir.mkdir()
    _write_aez_raster(raster_dir / "1_wintercereals_classification.tif", wc)
    _write_aez_raster(raster_dir / "1_temporarycrops_classification.tif", tc)
    _write_aez_raster(raster_dir / "1_wintercereals_confidence.tif", wc_conf)
    _write_aez_raster(raster_dir / "1_temporarycrops_confidence.tif", tc_conf)

    districts = gpd.GeoDataFrame(
        {"district": ["A"], "state": ["StateA"]},
        geometry=[box(0, 0, 4, 4)],
        crs="EPSG:4326",
    )

    result = assemble_worldcereal_raster_labels(
        raster_dir, districts, aez_ids={"A": "1"}, cfg=None, n_per_class=10, seed=0
    )

    assert set(result["label"]) == {0, 1}
    # Only the 2 confident wheat pixels are eligible -- the low-confidence one
    # must never appear regardless of n_per_class.
    assert (result["label"] == 1).sum() == 2
    assert (result["label_source"] == "worldcereal_wintercereals_2021_raster_conf90").all()
    assert (result["season"] == 2021).all()
    assert (result["label_confidence"] == "high").all()


def test_assemble_worldcereal_raster_labels_skips_district_without_aez_id(
    tmp_path: Path,
) -> None:
    districts = gpd.GeoDataFrame(
        {"district": ["NoAez"], "state": ["StateX"]}, geometry=[box(0, 0, 1, 1)], crs="EPSG:4326"
    )
    result = assemble_worldcereal_raster_labels(
        tmp_path, districts, aez_ids={}, cfg=None, n_per_class=10, seed=0
    )
    assert len(result) == 0


def test_assemble_worldcereal_raster_labels_raises_on_missing_raster(tmp_path: Path) -> None:
    districts = gpd.GeoDataFrame(
        {"district": ["A"], "state": ["StateA"]}, geometry=[box(0, 0, 4, 4)], crs="EPSG:4326"
    )
    with pytest.raises(PactError, match="worldcereal_raster_missing"):
        assemble_worldcereal_raster_labels(
            tmp_path, districts, aez_ids={"A": "1"}, cfg=None, n_per_class=10, seed=0
        )


# --- sample_label_candidates -----------------------------------------------------

_TRANSFORM = from_origin(west=0.0, north=10.0, xsize=1.0, ysize=1.0)


def _write_composite(path: Path, ndvi: np.ndarray) -> None:
    das = {"ndvi": xr.DataArray(ndvi.astype(np.float32), dims=("y", "x"))}
    chain._write_interim_geotiff(path, das, "EPSG:32643", _TRANSFORM)


def test_sample_label_candidates_stratifies_low_and_high_ndvi(tmp_path: Path) -> None:
    # 10x10 grid, half real bare/water-range NDVI (well under the 0.2
    # threshold), half real dense-vegetation-range NDVI (well over 0.5) --
    # unambiguous pools on either side of both thresholds.
    ndvi = np.where(
        np.arange(100).reshape(10, 10) < 50,
        np.linspace(0.0, 0.1, 100).reshape(10, 10),
        np.linspace(0.6, 0.9, 100).reshape(10, 10),
    ).astype(np.float32)
    composite_path = tmp_path / "composite.tif"
    _write_composite(composite_path, ndvi)

    result = sample_label_candidates(
        composite_path, district="Ambala", state="Haryana", season=2019, cfg=None, n=20, seed=0
    )

    assert len(result) == 20
    assert (result["label"].isna()).all()
    assert (result["label_source"] == "manual_pending").all()
    assert result["label_confidence"].isna().all()  # C-15: null while label is null
    assert (result["district"] == "Ambala").all()
    assert (result["ndvi"] < 0.2).sum() == 10
    assert (result["ndvi"] > 0.5).sum() == 10


def test_sample_label_candidates_fewer_rows_when_a_pool_is_small(tmp_path: Path) -> None:
    # T-038 live pilot (OBS-021): a densely-cultivated real district had
    # <4% of pixels below the low threshold -- the function must return
    # fewer than n rows, not pad the low pool with borderline (0.2-0.5)
    # pixels that wouldn't actually be visually distinguishable.
    ndvi = np.full((10, 10), 0.6, dtype=np.float32)
    ndvi[0, :3] = 0.05  # only 3 pixels below the low threshold
    composite_path = tmp_path / "composite.tif"
    _write_composite(composite_path, ndvi)

    result = sample_label_candidates(
        composite_path, "Ambala", "Haryana", 2019, cfg=None, n=20, seed=0
    )

    assert (result["ndvi"] < 0.2).sum() == 3  # every real low-pool pixel, no more
    assert len(result) == 3 + 10  # 3 low + min(n-10, high_pool_size=97)=10 high


def test_sample_label_candidates_deterministic_under_fixed_seed(tmp_path: Path) -> None:
    ndvi = np.random.default_rng(1).uniform(-1, 1, size=(10, 10)).astype(np.float32)
    composite_path = tmp_path / "composite.tif"
    _write_composite(composite_path, ndvi)

    r1 = sample_label_candidates(composite_path, "Ambala", "Haryana", 2019, cfg=None, n=10, seed=42)
    r2 = sample_label_candidates(composite_path, "Ambala", "Haryana", 2019, cfg=None, n=10, seed=42)
    assert r1["ndvi"].tolist() == r2["ndvi"].tolist()

    r3 = sample_label_candidates(composite_path, "Ambala", "Haryana", 2019, cfg=None, n=10, seed=7)
    assert r1["ndvi"].tolist() != r3["ndvi"].tolist()


def test_sample_label_candidates_missing_ndvi_band_raises(tmp_path: Path) -> None:
    composite_path = tmp_path / "composite.tif"
    das = {"b02": xr.DataArray(np.ones((5, 5), dtype=np.float32), dims=("y", "x"))}
    chain._write_interim_geotiff(composite_path, das, "EPSG:32643", _TRANSFORM)
    with pytest.raises(PactError):
        sample_label_candidates(composite_path, "Ambala", "Haryana", 2019, cfg=None)


def test_sample_label_candidates_all_nan_raises(tmp_path: Path) -> None:
    composite_path = tmp_path / "composite.tif"
    _write_composite(composite_path, np.full((5, 5), np.nan, dtype=np.float32))
    with pytest.raises(MissingDataError):
        sample_label_candidates(composite_path, "Ambala", "Haryana", 2019, cfg=None)


# --- split_holdout -----------------------------------------------------------------


def _labels_gdf(n_pos: int, n_neg: int) -> gpd.GeoDataFrame:
    labels = [1] * n_pos + [0] * n_neg
    geoms = [Point(i, i) for i in range(len(labels))]
    return gpd.GeoDataFrame({"label": labels}, geometry=geoms, crs="EPSG:4326")


def test_split_holdout_stratified_by_label() -> None:
    labels = _labels_gdf(n_pos=20, n_neg=20)
    train, holdout = split_holdout(labels, holdout_frac=0.25, seed=0)

    assert len(holdout) == 10  # 5 per class
    assert (holdout["label"] == 1).sum() == 5
    assert (holdout["label"] == 0).sum() == 5
    assert len(train) == 30
    assert set(train.index).isdisjoint(set(holdout.index))
    assert (train["split"] == "train").all()
    assert (holdout["split"] == "holdout").all()


def test_split_holdout_raises_on_unlabelled_rows() -> None:
    labels = _labels_gdf(n_pos=5, n_neg=5)
    labels.loc[0, "label"] = None
    with pytest.raises(MissingDataError):
        split_holdout(labels, holdout_frac=0.3, seed=0)


# --- write_label_manifest -----------------------------------------------------------


def test_write_label_manifest_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "manifest.csv"
    rows = [
        {"season": 2021, "source": "worldcereal", "status": "complete", "n_positive": 100},
        {"season": 2020, "source": "manual", "status": "pending", "n_positive": 0},
    ]
    write_label_manifest(rows, path)

    read_back = pd.read_csv(path)
    assert read_back["season"].tolist() == [2021, 2020]
    assert read_back["source"].tolist() == ["worldcereal", "manual"]
