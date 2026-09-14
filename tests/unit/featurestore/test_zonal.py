"""T-043 — zonal statistics with exact partial-pixel weighting (M08)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from pact.core.exceptions import MissingDataError, PactError
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.featurestore.validate import assert_valid
from pact.featurestore.zonal import (
    _OPT_DIRECT_BANDS,
    _valid_pixel_frac,
    optical_obs_from_scene,
    zonal_stats,
)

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


# --- band / on_missing (T-063-adjacent, Live incident 2026-09-13) -----------


def _write_multiband(path: Path, bands: dict[str, np.ndarray], nodata: float = -9999.0) -> None:
    transform = from_origin(0, 50, 10, 10)
    names = list(bands)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=bands[names[0]].shape[0],
        width=bands[names[0]].shape[1],
        count=len(names),
        dtype="float64",
        crs=_CRS,
        transform=transform,
        nodata=nodata,
    ) as dst:
        for i, name in enumerate(names, start=1):
            dst.write(bands[name], i)
            dst.set_band_description(i, name)


def test_zonal_stats_band_by_name_matches_band_by_index(tmp_path: Path) -> None:
    path = tmp_path / "mb.tif"
    _write_multiband(path, {"b04": np.full((2, 2), 3.0), "ndvi": np.full((2, 2), 0.5)})
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 20, 50)], crs=_CRS)

    by_name = zonal_stats(path, parcels, ["mean"], cfg=None, band="ndvi")
    by_index = zonal_stats(path, parcels, ["mean"], cfg=None, band=2)
    assert by_name.loc[0, "mean"] == pytest.approx(0.5)
    assert by_index.loc[0, "mean"] == pytest.approx(by_name.loc[0, "mean"])


def test_zonal_stats_unknown_band_name_raises(tmp_path: Path) -> None:
    path = tmp_path / "mb.tif"
    _write_multiband(path, {"b04": np.full((2, 2), 3.0)})
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 20, 50)], crs=_CRS)
    with pytest.raises(PactError, match="no band named"):
        zonal_stats(path, parcels, ["mean"], cfg=None, band="nonexistent")


def test_zonal_stats_on_missing_skip_excludes_zero_coverage_parcel(tmp_path: Path) -> None:
    arr = np.full((2, 2), -9999.0)  # entirely nodata
    path = tmp_path / "allnodata.tif"
    _write_multiband(path, {"ndvi": arr})
    parcels = gpd.GeoDataFrame(
        {"parcel_id": ["p1", "p2"]},
        geometry=[box(0, 40, 20, 50), box(0, 40, 20, 50)],
        crs=_CRS,
    )
    out = zonal_stats(path, parcels, ["mean"], cfg=None, band="ndvi", on_missing="skip")
    assert len(out) == 0, "on_missing='skip' must exclude, not raise, on zero-coverage parcels"
    with pytest.raises(MissingDataError):
        zonal_stats(path, parcels, ["mean"], cfg=None, band="ndvi")  # default is still "raise"


# --- optical_obs_from_scene ---------------------------------------------------


def _make_optical_scene(
    path: Path, *, ndvi: np.ndarray, cloud_mask: np.ndarray | None = None
) -> None:
    """A tiny scene with every `_OPT_DIRECT_BANDS` band present, one real
    (non-constant) `ndvi` for the heterogeneity/valid_pixel_frac checks,
    everything else a constant so its zonal mean is trivially known."""
    bands = {name: np.full(ndvi.shape, 0.1, dtype="float64") for name in _OPT_DIRECT_BANDS}
    bands["ndvi"] = ndvi.astype("float64")
    bands["ndre1"] = np.full(ndvi.shape, 0.2, dtype="float64")
    if cloud_mask is not None:
        for arr in bands.values():
            arr[cloud_mask] = np.nan
    _write_multiband(path, bands, nodata=np.nan)


def test_optical_obs_from_scene_hand_computed(tmp_path: Path) -> None:
    scene = tmp_path / "scene.tif"
    # 2x2 ndvi grid: one full parcel-covering pixel each of value 0.4/0.6 --
    # weighted mean over the whole 2x2 parcel below = (0.4+0.4+0.6+0.6)/4 = 0.5.
    ndvi = np.array([[0.4, 0.6], [0.4, 0.6]])
    _make_optical_scene(scene, ndvi=ndvi)
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 20, 50)], crs=_CRS)
    acq = datetime(2023, 12, 1, tzinfo=UTC)

    out = optical_obs_from_scene(
        scene,
        parcels,
        cfg=None,
        state="Haryana",
        district="Ambala",
        season=2023,
        acquisition_time=acq,
    )

    assert len(out) == 1
    row = out.iloc[0]
    assert row["ndvi"] == pytest.approx(0.5)
    assert row["b04"] == pytest.approx(0.1)  # constant band, trivial mean
    assert row["ndvi_std"] == pytest.approx(np.std([0.4, 0.6, 0.4, 0.6]))
    assert row["ndvi_p90_p10"] > 0  # a real spread, not a fabricated 0
    assert row["ndre_std"] == pytest.approx(0.0)  # ndre1 was constant
    assert row["valid_pixel_frac"] == pytest.approx(1.0)  # nothing masked
    assert row["modality"] == "opt"
    # 1 ("partial"), not 0 -- the peer/self residual columns below are
    # unconditionally null here, and validate.py requires quality_flag > 0
    # wherever a permitted-NaN feature is actually NaN.
    assert row["quality_flag"] == 1
    assert bool(row["is_available"]) is True
    assert np.isnan(row["tau_gdd"])
    assert np.isnan(row["peer_resid_ndvi"])  # fold-aware -- never set at ingestion
    assert row["obs_id"] == f"p1_opt_{acq.isoformat()}"
    # Every declared OPT_FEATURES column is present.
    assert set(OPT_FEATURES) <= set(out.columns)


def test_optical_obs_from_scene_output_passes_assert_valid(tmp_path: Path) -> None:
    """Live-verified, 2026-09-15: every real row this function ever returned
    failed `assert_valid` with `unflagged_nan` on `peer_resid_ndvi` -- the 3
    residual columns are unconditionally null here, but `quality_flag` was
    hardcoded to 0 ("clean"). Exercises the real C-05 write path end-to-end
    (reindex to the full schema column set, same as `05_build_featurestore.py`),
    not just the raw `quality_flag` value."""
    scene = tmp_path / "scene.tif"
    _make_optical_scene(scene, ndvi=np.array([[0.4, 0.6], [0.4, 0.6]]))
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 20, 50)], crs=_CRS)

    out = optical_obs_from_scene(
        scene,
        parcels,
        cfg=None,
        state="Haryana",
        district="Ambala",
        season=2023,
        acquisition_time=datetime(2023, 12, 1, tzinfo=UTC),
    )
    for col in (*SAR_FEATURES, *MET_FEATURES):
        out[col] = np.nan
    out["days_since_sowing"] = out["days_since_sowing"].astype("Int64")
    assert_valid(out)  # must not raise


def test_valid_pixel_frac_clips_floating_point_overshoot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Live-verified, 2026-09-15: a real, fully-covered Ambala parcel's
    per-pixel polygon-intersection sum came back 1.0000000000025702 --
    scientifically 1.0, but C-05's `valid_pixel_frac` bound is a hard
    [0, 1] and `assert_valid` doesn't tolerate a 3e-12 float overshoot.
    Forces that overshoot deterministically (real geometry noise isn't
    reproducible on demand) by monkeypatching the one function that
    produces the weights, rather than fighting shapely for a fixture."""
    scene = tmp_path / "scene.tif"
    _make_optical_scene(scene, ndvi=np.array([[0.5, 0.5], [0.5, 0.5]]))
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 20, 50)], crs=_CRS)

    import pact.featurestore.zonal as zonal_mod

    real = zonal_mod._pixel_weights

    def _overshoot(arr, transform, geom, nodata):
        values, weights = real(arr, transform, geom, nodata)
        return values, weights * 1.0000000000025702

    monkeypatch.setattr(zonal_mod, "_pixel_weights", _overshoot)
    frac = _valid_pixel_frac(scene, parcels, band="ndvi")
    assert frac["p1"] == 1.0  # clipped, not the raw >1.0 the mocked sum implies


def test_optical_obs_from_scene_drops_fully_clouded_parcel(tmp_path: Path) -> None:
    scene = tmp_path / "clouded.tif"
    ndvi = np.array([[0.5, 0.5], [0.5, 0.5]])
    _make_optical_scene(scene, ndvi=ndvi, cloud_mask=np.array([[True, True], [True, True]]))
    parcels = gpd.GeoDataFrame({"parcel_id": ["p1"]}, geometry=[box(0, 40, 20, 50)], crs=_CRS)

    out = optical_obs_from_scene(
        scene,
        parcels,
        cfg=None,
        state="Haryana",
        district="Ambala",
        season=2023,
        acquisition_time=datetime(2023, 12, 1, tzinfo=UTC),
    )

    assert len(out) == 0, "a fully clouded parcel is dropped, never a fabricated row"


def test_optical_obs_from_scene_partial_cloud_drops_only_the_affected_parcel(
    tmp_path: Path,
) -> None:
    scene = tmp_path / "partial.tif"
    ndvi = np.full((2, 4), 0.5)
    # Left half (p1's footprint) clouded; right half (p2's) clear.
    cloud = np.zeros((2, 4), dtype=bool)
    cloud[:, :2] = True
    _make_optical_scene(scene, ndvi=ndvi, cloud_mask=cloud)
    parcels = gpd.GeoDataFrame(
        {"parcel_id": ["p1", "p2"]},
        geometry=[box(0, 40, 20, 50), box(20, 40, 40, 50)],
        crs=_CRS,
    )

    out = optical_obs_from_scene(
        scene,
        parcels,
        cfg=None,
        state="Haryana",
        district="Ambala",
        season=2023,
        acquisition_time=datetime(2023, 12, 1, tzinfo=UTC),
    )

    assert list(out["parcel_id"]) == ["p2"], "only the clear parcel survives, not both or neither"
