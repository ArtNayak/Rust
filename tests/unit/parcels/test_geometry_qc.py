"""Unit tests for `pact.parcels.geometry_qc` — T-041 (ADR-0005)."""

from __future__ import annotations

import logging

import geopandas as gpd
import numpy as np
import pytest
import shapely
from omegaconf import OmegaConf
from shapely.geometry import Polygon, box

from pact.parcels.geometry_qc import (
    _buffer_parallel,
    _elongation,
    _elongation_batch,
    erode_edges,
    filter_geometry,
    qc_report,
)

# UTM (EPSG:32643), metres. segment_parcels emits EPSG:4326, so tests build in
# UTM and reproject, mirroring that output.
_UTM = "EPSG:32643"
_X0, _Y0 = 500_000.0, 2_200_000.0


def _cfg(*, min_area_ha: float = 0.2, max_elongation: float = 8.0) -> OmegaConf:
    return OmegaConf.create(
        {"parcels": {"min_area_ha": min_area_ha, "max_elongation": max_elongation}}
    )


def _parcels(geoms: list[Polygon]) -> gpd.GeoDataFrame:
    """Build a raw-geometry-set frame (parcel_id, geometry, area_ha) in EPSG:4326."""
    gdf = gpd.GeoDataFrame(geometry=geoms, crs=_UTM)
    gdf["area_ha"] = gdf.geometry.area / 10_000.0
    gdf["parcel_id"] = [f"p_{i:05d}" for i in range(len(gdf))]
    return gdf[["parcel_id", "geometry", "area_ha"]].to_crs("EPSG:4326")


def _rect(w: float, h: float, *, ox: float = 0.0, oy: float = 0.0) -> Polygon:
    return box(_X0 + ox, _Y0 + oy, _X0 + ox + w, _Y0 + oy + h)


def test_erode_edges_reduces_area_monotonically() -> None:
    parcels = _parcels([_rect(100, 100)])  # 1.0 ha

    a0 = erode_edges(parcels, px=0)["area_ha"].iloc[0]
    a1 = erode_edges(parcels, px=1)["area_ha"].iloc[0]
    a2 = erode_edges(parcels, px=2)["area_ha"].iloc[0]

    assert a0 > a1 > a2  # DoD: erosion reduces area monotonically
    assert a1 == pytest.approx(0.64, rel=1e-3)  # 80 x 80 m


def test_erode_edges_recomputes_area_and_keeps_crs() -> None:
    parcels = _parcels([_rect(100, 100)])

    out = erode_edges(parcels, px=1)

    assert out.crs == "EPSG:4326"
    assert list(out.columns) == ["parcel_id", "geometry", "area_ha"]
    recomputed = out.geometry.to_crs(out.estimate_utm_crs()).area.iloc[0] / 10_000.0
    assert out["area_ha"].iloc[0] == pytest.approx(recomputed, rel=1e-6)


def test_erode_edges_drops_parcel_eroded_to_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    parcels = _parcels([_rect(100, 100), _rect(100, 5, oy=500)])  # 2nd is a 5 m sliver

    with caplog.at_level(logging.INFO, logger="pact.parcels.geometry_qc"):
        out = erode_edges(parcels, px=1)

    assert len(out) == 1
    assert any("dropped 1 parcel" in r.message for r in caplog.records)


def test_filter_geometry_drops_below_min_area() -> None:
    parcels = _parcels([_rect(120, 120), _rect(30, 30, oy=500)])  # 1.44 ha, 0.09 ha

    out = filter_geometry(parcels, _cfg())

    assert len(out) == 1
    assert (out["area_ha"] >= 0.2).all()


def test_filter_geometry_drops_elongated() -> None:
    parcels = _parcels([_rect(60, 60), _rect(300, 12, oy=500)])  # 0.36 ha square, 25:1 ribbon

    out = filter_geometry(parcels, _cfg())

    assert list(out["parcel_id"]) == ["p_00000"]


def test_filter_geometry_drops_invalid() -> None:
    bowtie = Polygon([(_X0, _Y0), (_X0 + 50, _Y0 + 50), (_X0 + 50, _Y0), (_X0, _Y0 + 50)])
    parcels = _parcels([_rect(120, 120), bowtie])
    assert not parcels.geometry.iloc[1].is_valid  # precondition

    out = filter_geometry(parcels, _cfg())

    assert len(out) == 1
    assert out.geometry.is_valid.all()  # DoD: all output geometries valid


def test_filter_geometry_reports_dropped_count(caplog: pytest.LogCaptureFixture) -> None:
    parcels = _parcels([_rect(120, 120), _rect(30, 30, oy=300), _rect(300, 12, oy=600)])

    with caplog.at_level(logging.INFO, logger="pact.parcels.geometry_qc"):
        filter_geometry(parcels, _cfg())

    msg = "\n".join(r.message for r in caplog.records)
    assert "kept 1/3" in msg
    assert "1 small" in msg and "1 elongated" in msg


def test_qc_report_structure() -> None:
    bowtie = Polygon([(_X0, _Y0), (_X0 + 50, _Y0 + 50), (_X0 + 50, _Y0), (_X0, _Y0 + 50)])
    parcels = _parcels([_rect(100, 100), _rect(200, 50, oy=300), bowtie])

    rep = qc_report(parcels)

    assert rep["n_parcels"] == 3
    assert rep["n_invalid"] == 1
    assert rep["area_ha"]["max"] == pytest.approx(1.0, rel=1e-3)
    assert rep["elongation"]["max"] == pytest.approx(4.0, rel=1e-2)  # the 200x50 rect


def test_qc_report_empty() -> None:
    empty = _parcels([]).iloc[0:0]

    rep = qc_report(empty)

    assert rep["n_parcels"] == 0
    assert rep["area_ha"]["min"] is None


def test_elongation_batch_matches_scalar_on_varied_shapes() -> None:
    """T-122 perf finding (Pune/2021): `filter_geometry`'s per-row `_elongation`
    Python loop measured as a real bottleneck on a 100k+-parcel district.
    `_elongation_batch` replaces it with shapely's vectorized batch geometry
    ops — must be element-wise identical to the original scalar version on a
    varied, non-trivial shape set (square, ribbon, triangle, L-shape, and a
    degenerate collinear "polygon"), not just the simple rectangles the rest
    of this file already covers.
    """
    square = box(0, 0, 10, 10)
    ribbon = box(0, 0, 100, 10)
    triangle = Polygon([(0, 0), (20, 0), (10, 30)])
    l_shape = Polygon([(0, 0), (10, 0), (10, 5), (5, 5), (5, 10), (0, 10)])
    degenerate = Polygon([(0, 0), (5, 0), (10, 0)])  # collinear -> empty/invalid Polygon
    geoms = np.array([square, ribbon, triangle, l_shape, degenerate], dtype=object)

    expected = np.array([_elongation(g) for g in geoms])
    actual = _elongation_batch(geoms)

    np.testing.assert_allclose(actual, expected, rtol=1e-9)


def test_buffer_parallel_matches_single_threaded_call() -> None:
    """T-122 perf finding (Satara/2021): `erode_edges`'s single `.buffer()`
    call measured at 7207.8s (~2 hours) on 127,831 real field-boundary
    parcels (~50 vertices each) -- GEOS buffer cost scales with real
    per-polygon complexity, not just count. `shapely`'s vectorized buffer
    releases the GIL during the GEOS computation (verified directly, not
    assumed, via a real threaded-vs-single-call timing comparison before
    landing this), so splitting the array across threads is real
    parallelism, not GIL-bound busywork. Must give element-wise identical
    geometry to a single un-split call, above the chunking threshold.
    """
    rng = np.random.default_rng(1)
    geoms = np.array(
        [
            box(
                rng.uniform(0, 1000),
                rng.uniform(0, 1000),
                rng.uniform(1000, 2000),
                rng.uniform(1000, 2000),
            )
            for _ in range(6_000)
        ],
        dtype=object,
    )

    single = np.asarray(shapely.buffer(geoms, -5.0))
    parallel = _buffer_parallel(geoms, -5.0)

    assert len(parallel) == len(single)
    assert all(a.equals_exact(b, tolerance=0) for a, b in zip(parallel, single, strict=True))
