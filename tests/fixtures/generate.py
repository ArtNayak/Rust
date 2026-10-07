"""Synthetic fixture generator — M01, ADR-0024, T-007.

Produces the small, seeded, committed fixtures under `tests/fixtures/` that
the rest of the suite reads instead of touching real data or the network:
a raw scene raster, parcels, parcel observations, and bags. Re-run with
`uv run python tests/fixtures/generate.py` whenever a fixture needs to
change — regeneration is deterministic (same seed, same content).
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import Polygon

FIXTURE_SEED = 42
FIXTURE_DIR = Path(__file__).resolve().parent
CRS_UTM43N = "EPSG:32643"

_STATE, _DISTRICT, _SEASON = "punjab", "ludhiana", 2023


def _square(cx: float, cy: float, half_side_m: float = 20.0) -> Polygon:
    return Polygon(
        [
            (cx - half_side_m, cy - half_side_m),
            (cx + half_side_m, cy - half_side_m),
            (cx + half_side_m, cy + half_side_m),
            (cx - half_side_m, cy + half_side_m),
        ]
    )


def generate_raster(out_path: Path) -> None:
    """Write a small 2-band synthetic SAR-like GeoTIFF (`vv_db`, `vh_db`).

    32x32 px, EPSG:32643, 10 m pixels. Values drawn in the plausible gamma0
    backscatter range [-25, -5] dB — no contract governs raw scene rasters
    (C-01..C-14 cover processed artifacts only), so this stands in for any
    raw single-scene chip, not a specific sensor format.
    """
    rng = np.random.default_rng(FIXTURE_SEED)
    height = width = 32
    vv_db = rng.uniform(-25.0, -5.0, size=(height, width)).astype(np.float32)
    vh_db = rng.uniform(-25.0, -5.0, size=(height, width)).astype(np.float32)
    transform = from_origin(west=500000.0, north=3400000.0, xsize=10.0, ysize=10.0)
    with rasterio.open(
        out_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=2,
        dtype="float32",
        crs=CRS_UTM43N,
        transform=transform,
    ) as dst:
        dst.write(vv_db, 1)
        dst.write(vh_db, 2)
        dst.set_band_description(1, "vv_db")
        dst.set_band_description(2, "vh_db")


def generate_parcels(out_path: Path, n_parcels: int = 5) -> gpd.GeoDataFrame:
    """Build a small `Parcel` table (C-06), written as GeoParquet."""
    rng = np.random.default_rng(FIXTURE_SEED)
    rows = []
    for i in range(n_parcels):
        cx, cy = 500100.0 + i * 60.0, 3400100.0 + i * 40.0
        geom = _square(cx, cy)
        rows.append(
            {
                "parcel_id": f"p{i:03d}",
                "state": _STATE,
                "district": _DISTRICT,
                "season": _SEASON,
                "geometry": geom,
                "area_ha": round(float(rng.uniform(0.3, 2.5)), 3),
                "centroid_lon": geom.centroid.x,
                "centroid_lat": geom.centroid.y,
                "elevation_m": round(float(rng.uniform(200.0, 280.0)), 1),
                "slope_deg": round(float(rng.uniform(0.0, 5.0)), 2),
                "wheat_prob": round(float(rng.uniform(0.6, 0.99)), 3),
                "mask_fold_id": 0,
                "sowing_date_est": pd.Timestamp(f"{_SEASON}-11-15") + pd.Timedelta(days=int(i)),
                "sowing_uncertainty_days": round(float(rng.uniform(2.0, 7.0)), 1),
                "heading_date_est": pd.Timestamp(f"{_SEASON + 1}-02-10")
                + pd.Timedelta(days=int(i)),
                "anchor_method": "optical_fit",
                "anchor_quality": 0,
                "n_obs_sar": int(rng.integers(8, 20)),
                "n_obs_opt": int(rng.integers(4, 12)),
            }
        )
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs=CRS_UTM43N)
    gdf.to_parquet(out_path)
    return gdf


def generate_parcel_observations(out_path: Path, parcels: gpd.GeoDataFrame) -> pd.DataFrame:
    """Build a small `ParcelObservation` table (C-05), one row per (parcel, modality)."""
    rng = np.random.default_rng(FIXTURE_SEED)
    sar_cols = [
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
    ]
    opt_cols = [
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
    ]
    met_cols = [
        "t_min_c",
        "t_max_c",
        "t_mean_c",
        "rh_mean_pct",
        "rh_max_pct",
        "precip_mm",
        "gdd_daily",
        "conducive_hours",
        "conducive_hours_cum",
    ]
    all_feature_cols = sar_cols + opt_cols + met_cols

    rows = []
    for _, parcel in parcels.iterrows():
        for modality, acq_offset in (("sar", 0), ("opt", 1), ("met", 2)):
            acq_time = pd.Timestamp(f"{_SEASON}-12-01", tz="UTC") + pd.Timedelta(days=acq_offset)
            row: dict[str, object] = {
                "obs_id": f"{parcel['parcel_id']}_{modality}_{acq_time.isoformat()}",
                "parcel_id": parcel["parcel_id"],
                "state": parcel["state"],
                "district": parcel["district"],
                "season": parcel["season"],
                "modality": modality,
                "acquisition_time": acq_time,
                "tau_gdd": round(float(rng.uniform(50.0, 400.0)), 2),
                "days_since_sowing": int(rng.integers(10, 90)),
                "quality_flag": 0,
                "is_available": True,
            }
            for c in all_feature_cols:
                row[c] = None
            if modality == "sar":
                row["gamma0_vv_db"] = round(float(rng.uniform(-25.0, -5.0)), 3)
                row["gamma0_vh_db"] = round(float(rng.uniform(-30.0, -10.0)), 3)
                row["vh_vv_ratio"] = round(float(rng.uniform(0.1, 0.6)), 3)
                row["rvi"] = round(float(rng.uniform(0.0, 1.0)), 3)
                row["dpsvi"] = round(float(rng.uniform(0.0, 1.0)), 3)
                row["gamma0_vv_std_db"] = round(float(rng.uniform(0.1, 2.0)), 3)
                row["gamma0_vh_std_db"] = round(float(rng.uniform(0.1, 2.0)), 3)
                row["gamma0_vv_p90_p10_db"] = round(float(rng.uniform(0.5, 4.0)), 3)
                row["local_incidence_angle_deg"] = round(float(rng.uniform(30.0, 45.0)), 2)
                row["pass_direction_code"] = 0
                row["relative_orbit"] = int(rng.integers(1, 175))
                row["layover_shadow_frac"] = round(float(rng.uniform(0.0, 0.1)), 3)
                row["peer_resid_gamma0_vv_db"] = round(float(rng.normal(0.0, 1.0)), 3)
                row["peer_resid_gamma0_vh_db"] = round(float(rng.normal(0.0, 1.0)), 3)
            elif modality == "opt":
                for band in ("b02", "b03", "b04", "b05", "b06", "b07", "b08", "b8a", "b11", "b12"):
                    row[band] = round(float(rng.uniform(0.02, 0.4)), 4)
                row["ndvi"] = round(float(rng.uniform(0.2, 0.85)), 3)
                row["evi2"] = round(float(rng.uniform(0.1, 0.7)), 3)
                row["cire"] = round(float(rng.uniform(0.5, 4.0)), 3)
                row["ndre1"] = round(float(rng.uniform(0.1, 0.5)), 3)
                row["ndre2"] = round(float(rng.uniform(0.1, 0.5)), 3)
                row["redsi"] = round(float(rng.uniform(-0.2, 0.2)), 3)
                row["psri"] = round(float(rng.uniform(-0.2, 0.3)), 3)
                row["ari"] = round(float(rng.uniform(0.0, 2.0)), 3)
                row["ndwi"] = round(float(rng.uniform(-0.3, 0.3)), 3)
                row["ndmi"] = round(float(rng.uniform(-0.3, 0.3)), 3)
                row["ndvi_std"] = round(float(rng.uniform(0.01, 0.1)), 4)
                row["ndre_std"] = round(float(rng.uniform(0.01, 0.1)), 4)
                row["ndvi_p90_p10"] = round(float(rng.uniform(0.02, 0.2)), 4)
                row["valid_pixel_frac"] = round(float(rng.uniform(0.7, 1.0)), 3)
                row["cloud_proximity_px"] = round(float(rng.uniform(0.0, 20.0)), 2)
                row["peer_resid_ndvi"] = round(float(rng.normal(0.0, 0.05)), 4)
                row["peer_resid_ndre"] = round(float(rng.normal(0.0, 0.05)), 4)
                row["self_resid_ndvi"] = round(float(rng.normal(0.0, 0.05)), 4)
            else:  # met
                row["t_min_c"] = round(float(rng.uniform(5.0, 15.0)), 2)
                row["t_max_c"] = round(float(rng.uniform(18.0, 28.0)), 2)
                row["t_mean_c"] = round(float(rng.uniform(11.0, 21.0)), 2)
                row["rh_mean_pct"] = round(float(rng.uniform(50.0, 90.0)), 2)
                row["rh_max_pct"] = round(float(rng.uniform(80.0, 99.0)), 2)
                row["precip_mm"] = round(float(rng.uniform(0.0, 15.0)), 2)
                row["gdd_daily"] = round(float(rng.uniform(3.0, 12.0)), 2)
                row["conducive_hours"] = round(float(rng.uniform(0.0, 10.0)), 2)
                row["conducive_hours_cum"] = round(float(rng.uniform(0.0, 200.0)), 2)
            rows.append(row)

    df = pd.DataFrame(rows)
    df.to_parquet(out_path, index=False)
    return df


def generate_bags(out_path: Path, parcels: gpd.GeoDataFrame, n_bags: int = 3) -> pd.DataFrame:
    """Build a small `Bag` table (C-02) referencing `parcels`."""
    rng = np.random.default_rng(FIXTURE_SEED)
    parcel_ids = parcels["parcel_id"].tolist()
    rows = []
    for i in range(n_bags):
        is_positive = i < 2
        chosen = list(rng.choice(parcel_ids, size=min(2, len(parcel_ids)), replace=False))
        severity = int(rng.integers(3, 5)) if is_positive else 0
        rows.append(
            {
                "bag_id": f"rec{i:03d}_0",
                "record_id": f"rec{i:03d}",
                "state": _STATE,
                "district": _DISTRICT,
                "season": _SEASON,
                "tau_start": 100.0 + i * 10.0,
                "tau_end": 300.0 + i * 10.0,
                "date_start": pd.Timestamp(f"{_SEASON}-12-01") + pd.Timedelta(days=i),
                "date_end": pd.Timestamp(f"{_SEASON + 1}-02-01") + pd.Timedelta(days=i),
                "label_severity": severity,
                "label_binary": severity >= 3,
                "is_positive": is_positive,
                "scope_inferred": None,
                "negative_pool": None if is_positive else "matched",
                "n_instances": len(chosen),
                "parcel_ids": chosen,
                "group_id": f"grp{i:03d}",
                "prevalence_stratum": "high" if is_positive else "low",
                "has_fallback_anchor": False,
            }
        )
    df = pd.DataFrame(rows)
    df.to_parquet(out_path, index=False)
    return df


def main(out_dir: Path | None = None) -> None:
    """Regenerate every committed fixture. Deterministic given `FIXTURE_SEED`."""
    out_dir = out_dir or FIXTURE_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    generate_raster(out_dir / "sample_scene.tif")
    parcels = generate_parcels(out_dir / "sample_parcels.parquet")
    generate_parcel_observations(out_dir / "sample_parcel_obs.parquet", parcels)
    generate_bags(out_dir / "sample_bags.parquet", parcels)


if __name__ == "__main__":
    main()
