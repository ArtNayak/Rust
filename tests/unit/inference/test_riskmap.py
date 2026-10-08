"""Tests for parcel scores and the risk map (T-097 / T-098)."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from pact.core.exceptions import PactError
from pact.inference.predict import ensemble_uncertainty, parcel_scores
from pact.inference.riskmap import (
    build_risk_map,
    export_geopackage,
    export_geotiff,
    reliability_mask,
)


def _rows(seeds=(1, 2, 3)):  # noqa: ANN001, ANN202
    rows = []
    for s in seeds:
        rows.append(
            {
                "model": "pact", "regime": "r2", "fold_id": 0, "seed": s,
                "predictions": [
                    {"bag_id": "b0", "p_ge": 0.8, "parcel_ids": ["p0", "p1", "p2"],
                     "attention": [0.5, 0.3 + 0.1 * s, 0.2 - 0.1 * s + 0.1]},  # fmt: skip
                    {"bag_id": "b1", "p_ge": 0.2, "parcel_ids": ["q0", "q1"],
                     "attention": [0.9, 0.1]},
                ],
            }
        )  # fmt: skip
    return rows


def test_parcel_scores_risk_is_bag_probability_times_relative_attention() -> None:
    df = parcel_scores(_rows((1,)), "pact", "r2").set_index("parcel_id")
    assert df.loc["p0", "risk"] == pytest.approx(
        0.8 * 0.5 / 0.5
    )  # the top-attention parcel gets p_ge
    assert df.loc["q1", "risk"] == pytest.approx(0.2 * 0.1 / 0.9)
    assert (df["risk"] <= df["bag_p_ge"] + 1e-12).all() and (
        df["uncertainty"] == 0
    ).all()  # one seed


def test_uncertainty_is_the_sd_across_seeds_and_zero_for_identical_seeds() -> None:
    df = parcel_scores(_rows((1, 2, 3)), "pact", "r2").set_index("parcel_id")
    assert df.loc["q0", "uncertainty"] == pytest.approx(0.0, abs=1e-12)  # same attention every seed
    assert df.loc["p1", "uncertainty"] > 0 and df["n_seeds"].eq(3).all()
    per_seed = np.array([[0.1, 0.5], [0.3, 0.5], [0.5, 0.5]])
    assert ensemble_uncertainty(per_seed).tolist() == pytest.approx([0.2, 0.0])
    assert ensemble_uncertainty(per_seed[:1]).tolist() == [0.0, 0.0]
    with pytest.raises(PactError):
        ensemble_uncertainty(np.zeros(3))


def test_parcel_scores_need_stored_attention_and_rows() -> None:
    rows = _rows((1,))
    del rows[0]["predictions"][0]["attention"]
    with pytest.raises(PactError) as e:
        parcel_scores(rows, "pact", "r2")
    assert e.value.reason_code == "no_attention"
    with pytest.raises(PactError) as e2:
        parcel_scores(_rows(), "nope", "r2")
    assert e2.value.reason_code == "no_rows"


def _parcels() -> gpd.GeoDataFrame:
    ids = ["p0", "p1", "p2", "q0", "q1"]
    return gpd.GeoDataFrame(
        {
            "parcel_id": ids,
            "anchor_quality": [0, 1, 2, 0, 0],  # p2 is fallback-anchored
            "n_obs_opt": [10, 10, 10, 1, 10],
            "n_obs_sar": [10, 10, 10, 1, 10],  # q0 has only 2 valid observations
        },
        geometry=[box(i * 0.01, 0, i * 0.01 + 0.009, 0.009) for i in range(5)],
        crs="EPSG:4326",
    )


def test_reliability_mask_excludes_fallback_and_sparse_parcels() -> None:
    m = reliability_mask(_parcels().set_index("parcel_id"), min_valid_obs=6)
    assert m.to_dict() == {"p0": True, "p1": True, "p2": False, "q0": False, "q1": True}
    m2 = reliability_mask(_parcels().set_index("parcel_id"), min_valid_obs=1)
    assert m2["q0"] and not m2["p2"]  # fallback stays excluded whatever the observation floor
    with pytest.raises(PactError) as e:
        reliability_mask(pd.DataFrame({"anchor_quality": [0]}), 6)
    assert e.value.reason_code == "missing_reliability_columns"


def _map() -> gpd.GeoDataFrame:
    return build_risk_map(parcel_scores(_rows(), "pact", "r2"), _parcels(), min_valid_obs=6)


def test_build_risk_map_carries_risk_uncertainty_and_mask() -> None:
    rm = _map()
    assert {"risk", "uncertainty", "reliable"} <= set(rm.columns) and len(rm) == 5
    assert rm.set_index("parcel_id")["reliable"].to_dict() == {
        "p0": True, "p1": True, "p2": False, "q0": False, "q1": True,
    }  # fmt: skip
    assert rm.crs.to_string() == "EPSG:4326"
    missing = parcel_scores(_rows(), "pact", "r2").assign(parcel_id=lambda d: d.parcel_id + "x")
    with pytest.raises(PactError) as e:
        build_risk_map(missing, _parcels(), 6)
    assert e.value.reason_code == "parcel_without_geometry"


@pytest.mark.parametrize("drop", ["uncertainty", "reliable"])
def test_export_raises_without_uncertainty_or_the_mask(tmp_path: Path, drop: str) -> None:
    rm = _map().drop(columns=[drop])
    for fn, name in ((export_geopackage, "a.gpkg"), (export_geotiff, "a.tif")):
        with pytest.raises(PactError) as e:
            fn(rm, tmp_path / name)
        assert e.value.reason_code == "export_without_uncertainty_or_mask"
        assert not (tmp_path / name).exists()  # nothing was written


def test_export_asserts_the_crs(tmp_path: Path) -> None:
    rm = _map().to_crs("EPSG:3857")
    with pytest.raises(PactError) as e:
        export_geopackage(rm, tmp_path / "a.gpkg")
    assert e.value.reason_code == "crs_mismatch"
    full = _map()
    bare = gpd.GeoSeries.from_wkt(full.geometry.to_wkt())  # same shapes, no CRS
    no_crs = gpd.GeoDataFrame(full.drop(columns="geometry"), geometry=bare.values)
    assert no_crs.crs is None
    with pytest.raises(PactError):
        export_geotiff(no_crs, tmp_path / "a.tif")


def test_geopackage_round_trip_keeps_every_parcel_and_its_flag(tmp_path: Path) -> None:
    export_geopackage(_map(), tmp_path / "rm.gpkg")
    back = gpd.read_file(tmp_path / "rm.gpkg", layer="risk")
    assert len(back) == 5 and back.crs.to_string() == "EPSG:4326"
    assert back.set_index("parcel_id")["reliable"].astype(bool).to_dict()["p2"] is False


def test_geotiff_holds_reliable_parcels_only_with_nodata_elsewhere(tmp_path: Path) -> None:
    import rasterio

    export_geotiff(_map(), tmp_path / "rm.tif", resolution=0.001)
    with rasterio.open(tmp_path / "rm.tif") as src:
        assert src.crs.to_string() == "EPSG:4326" and src.count == 2 and src.nodata == -9999.0
        risk = src.read(1)
        assert (risk > -9998).any() and (risk == -9999.0).any()
        # sample the centre of the fallback-anchored parcel p2 and of the reliable parcel p0
        for pid, expect_data in (("p0", True), ("p2", False)):
            geom = _parcels().set_index("parcel_id").geometry[pid]
            row, col = src.index(geom.centroid.x, geom.centroid.y)
            assert bool(risk[row, col] > -9998) is expect_data
    # band 1 = risk, band 2 = uncertainty (checked on a parcel whose two values differ)
    rm = _map().set_index("parcel_id")
    with rasterio.open(tmp_path / "rm.tif") as src:
        geom = rm.geometry["p1"]
        row, col = src.index(geom.centroid.x, geom.centroid.y)
        assert src.read(1)[row, col] == pytest.approx(rm.loc["p1", "risk"], abs=1e-5)
        assert src.read(2)[row, col] == pytest.approx(rm.loc["p1", "uncertainty"], abs=1e-5)
    assert rm.loc["p1", "risk"] != pytest.approx(rm.loc["p1", "uncertainty"])
    unreliable = _map().assign(reliable=False)
    with pytest.raises(PactError) as e:
        export_geotiff(unreliable, tmp_path / "none.tif")
    assert e.value.reason_code == "no_reliable_parcels"
