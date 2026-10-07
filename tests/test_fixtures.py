"""Tests for the fixture generator itself — T-007 DoD.

Cross-cutting, at `tests/` root alongside `test_leakage.py` /
`test_reproducibility.py` (07-CONVENTIONS.md §7) — `generate.py` is test
infrastructure, not `src/` code, so it has no `tests/unit/` mirror target.
"""

from pathlib import Path

import geopandas as gpd
import pandas as pd
import rasterio

from tests.fixtures.generate import (
    generate_bags,
    generate_parcel_observations,
    generate_parcels,
    generate_raster,
)

_PARCEL_COLUMNS = {
    "parcel_id",
    "state",
    "district",
    "season",
    "geometry",
    "area_ha",
    "centroid_lon",
    "centroid_lat",
    "elevation_m",
    "slope_deg",
    "wheat_prob",
    "mask_fold_id",
    "sowing_date_est",
    "sowing_uncertainty_days",
    "heading_date_est",
    "anchor_method",
    "anchor_quality",
    "n_obs_sar",
    "n_obs_opt",
}

_PARCEL_OBS_COLUMNS = {
    "obs_id",
    "parcel_id",
    "state",
    "district",
    "season",
    "modality",
    "acquisition_time",
    "tau_gdd",
    "days_since_sowing",
    "quality_flag",
    "is_available",
    "gamma0_vv_db",
    "gamma0_vh_db",
    "vh_vv_ratio",
    "rvi",
    "dpsvi",
    "gamma0_vv_std_db",
    "gamma0_vh_std_db",
    "gamma0_vv_p90_p10_db",
    "local_incidence_angle_deg",
    "pass_direction_code",
    "relative_orbit",
    "layover_shadow_frac",
    "peer_resid_gamma0_vv_db",
    "peer_resid_gamma0_vh_db",
    "b02",
    "b03",
    "b04",
    "b05",
    "b06",
    "b07",
    "b08",
    "b8a",
    "b11",
    "b12",
    "ndvi",
    "evi2",
    "cire",
    "ndre1",
    "ndre2",
    "redsi",
    "psri",
    "ari",
    "ndwi",
    "ndmi",
    "ndvi_std",
    "ndre_std",
    "ndvi_p90_p10",
    "valid_pixel_frac",
    "cloud_proximity_px",
    "peer_resid_ndvi",
    "peer_resid_ndre",
    "self_resid_ndvi",
    "t_min_c",
    "t_max_c",
    "t_mean_c",
    "rh_mean_pct",
    "rh_max_pct",
    "precip_mm",
    "gdd_daily",
    "conducive_hours",
    "conducive_hours_cum",
}

_BAG_COLUMNS = {
    "bag_id",
    "record_id",
    "state",
    "district",
    "season",
    "tau_start",
    "tau_end",
    "date_start",
    "date_end",
    "label_severity",
    "label_binary",
    "is_positive",
    "scope_inferred",
    "negative_pool",
    "n_instances",
    "parcel_ids",
    "group_id",
    "prevalence_stratum",
    "has_fallback_anchor",
}


def test_regeneration_is_deterministic(tmp_path: Path) -> None:
    """T-007 DoD: fixtures regenerate identically."""
    a_dir, b_dir = tmp_path / "a", tmp_path / "b"
    a_dir.mkdir()
    b_dir.mkdir()

    generate_raster(a_dir / "r.tif")
    generate_raster(b_dir / "r.tif")
    with rasterio.open(a_dir / "r.tif") as ra, rasterio.open(b_dir / "r.tif") as rb:
        assert (ra.read() == rb.read()).all()

    parcels_a = generate_parcels(a_dir / "p.parquet")
    parcels_b = generate_parcels(b_dir / "p.parquet")
    pd.testing.assert_frame_equal(
        pd.DataFrame(parcels_a.drop(columns="geometry")),
        pd.DataFrame(parcels_b.drop(columns="geometry")),
    )

    obs_a = generate_parcel_observations(a_dir / "o.parquet", parcels_a)
    obs_b = generate_parcel_observations(b_dir / "o.parquet", parcels_b)
    pd.testing.assert_frame_equal(obs_a, obs_b)

    bags_a = generate_bags(a_dir / "bg.parquet", parcels_a)
    bags_b = generate_bags(b_dir / "bg.parquet", parcels_b)
    pd.testing.assert_frame_equal(bags_a, bags_b)


def test_fixtures_total_size_under_5mb(fixture_dir: Path) -> None:
    """T-007 DoD: fixtures small enough to commit (<5 MB total)."""
    total_bytes = sum(p.stat().st_size for p in fixture_dir.glob("*") if p.is_file())
    assert total_bytes < 5 * 1024 * 1024


def test_parcels_match_contract_columns(sample_parcels: gpd.GeoDataFrame) -> None:
    """C-06 Parcel: column set matches the contract exactly."""
    assert set(sample_parcels.columns) == _PARCEL_COLUMNS
    assert (sample_parcels["area_ha"] >= 0.2).all()


def test_parcel_obs_match_contract_columns(sample_parcel_obs: pd.DataFrame) -> None:
    """C-05 ParcelObservation: column set matches the contract exactly."""
    assert set(sample_parcel_obs.columns) == _PARCEL_OBS_COLUMNS
    assert sample_parcel_obs["is_available"].all()


def test_bags_match_contract_columns(sample_bags: pd.DataFrame) -> None:
    """C-02 Bag: column set and invariants match the contract."""
    assert set(sample_bags.columns) == _BAG_COLUMNS
    assert (sample_bags["n_instances"] == sample_bags["parcel_ids"].apply(len)).all()
    assert (sample_bags["label_binary"] == (sample_bags["label_severity"] >= 3)).all()
    assert sample_bags.loc[~sample_bags["is_positive"], "negative_pool"].notna().all()


def test_bags_reference_real_parcels(
    sample_bags: pd.DataFrame, sample_parcels: gpd.GeoDataFrame
) -> None:
    known_ids = set(sample_parcels["parcel_id"])
    referenced_ids = {pid for ids in sample_bags["parcel_ids"] for pid in ids}
    assert referenced_ids <= known_ids


def test_raster_is_readable_small(sample_raster_path: Path) -> None:
    with rasterio.open(sample_raster_path) as src:
        assert src.count == 2
        assert src.crs.to_string() == "EPSG:32643"
    assert sample_raster_path.stat().st_size < 1 * 1024 * 1024
