"""Unit tests for `pact.groundtruth.boundaries` — T-014.

No test touches the network (ADR-0024, matching `test_collect.py`'s
precedent): `requests.get` is monkeypatched wherever `boundaries.py` would
otherwise reach the network. `load_boundaries` is exercised against small
synthetic GeoJSON files written to `tmp_path`, never a live download.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import pytest
from omegaconf import OmegaConf
from shapely.geometry import Point, Polygon, mapping

from pact.core.exceptions import PactError
from pact.groundtruth.boundaries import (
    REORGANIZATION_EVENTS,
    acquire_boundaries,
    download_boundary,
    flag_reorganized_districts,
    load_boundaries,
    rank_districts,
)

_SQUARE = Polygon([(75, 30), (76, 30), (76, 31), (75, 31)])
# Self-intersecting "bowtie" — the standard invalid-polygon test case.
_BOWTIE = Polygon([(0, 0), (1, 1), (1, 0), (0, 1)])


def _write_geojson(
    path: Path, shapes: list[tuple[str, Any]], crs: str | None = "EPSG:4326"
) -> None:
    gdf = gpd.GeoDataFrame(
        {"shapeName": [s[0] for s in shapes]},
        geometry=[s[1] for s in shapes],
        crs=crs,
    )
    gdf.to_file(path, driver="GeoJSON")


# --- load_boundaries ----------------------------------------------------------


def test_load_boundaries_valid_file(tmp_path: Path) -> None:
    path = tmp_path / "state.geojson"
    _write_geojson(path, [("Punjab", _SQUARE), ("Haryana", _SQUARE)])
    gdf = load_boundaries(path)
    assert len(gdf) == 2
    assert gdf.crs.to_epsg() == 4326


def test_load_boundaries_rejects_invalid_geometry(tmp_path: Path) -> None:
    path = tmp_path / "bad.geojson"
    _write_geojson(path, [("Bowtie", _BOWTIE)])
    with pytest.raises(PactError) as exc_info:
        load_boundaries(path)
    assert exc_info.value.reason_code == "invalid_geometry"


def test_load_boundaries_rejects_missing_crs(tmp_path: Path) -> None:
    # GeoJSON always implies EPSG:4326 (RFC 7946) even with no CRS member,
    # so geopandas can't produce a genuinely CRS-less GeoJSON — use GeoPackage
    # instead, which can store "no CRS", to exercise the guard for real.
    gdf = gpd.GeoDataFrame({"shapeName": ["X"]}, geometry=[_SQUARE])  # crs unset (None) by default
    path = tmp_path / "no_crs.gpkg"
    gdf.to_file(path, driver="GPKG")
    with pytest.raises(PactError) as exc_info:
        load_boundaries(path)
    assert exc_info.value.reason_code == "unexpected_crs"


def test_load_boundaries_rejects_wrong_crs(tmp_path: Path) -> None:
    path = tmp_path / "wrong_crs.geojson"
    _write_geojson(path, [("X", _SQUARE)], crs="EPSG:32643")
    with pytest.raises(PactError) as exc_info:
        load_boundaries(path)
    assert exc_info.value.reason_code == "unexpected_crs"


# --- flag_reorganized_districts ------------------------------------------------


def test_flag_reorganized_districts_within_window() -> None:
    cfg = OmegaConf.create({"data": {"seasons": {"start": 2018, "end": 2025}}})
    df = flag_reorganized_districts(cfg)
    assert set(df["district"]) == {e["district"] for e in REORGANIZATION_EVENTS}


def test_flag_reorganized_districts_outside_window_excluded() -> None:
    cfg = OmegaConf.create({"data": {"seasons": {"start": 2022, "end": 2025}}})
    df = flag_reorganized_districts(cfg)
    # Prayagraj/Ayodhya/Niwari (2018) and Narmadapuram/Malerkotla (2021)
    # all predate a 2022-2025 window's start (2022) — all excluded.
    assert df.empty


def test_reorganization_events_nonempty_and_cited() -> None:
    assert len(REORGANIZATION_EVENTS) > 0
    assert all(e["source"] for e in REORGANIZATION_EVENTS)


# --- download_boundary ---------------------------------------------------------


class _FakeResponse:
    def __init__(self, ok: bool = True, status_code: int = 200, content: bytes = b"{}") -> None:
        self.ok = ok
        self.status_code = status_code
        self.content = content


def _cfg_with_url(url: str) -> Any:
    return OmegaConf.create({"data": {"boundaries": {"levels": {"district": {"url": url}}}}})


def test_download_boundary_writes_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "pact.groundtruth.boundaries.requests.get",
        lambda *a, **k: _FakeResponse(content=b'{"type": "FeatureCollection", "features": []}'),
    )
    path = download_boundary(
        "district", _cfg_with_url("https://example.org/adm2.geojson"), tmp_path
    )
    assert path.read_bytes() == b'{"type": "FeatureCollection", "features": []}'


def test_download_boundary_skips_when_already_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    existing = tmp_path / "district.geojson"
    existing.write_bytes(b"cached content")
    calls: list[int] = []
    monkeypatch.setattr("pact.groundtruth.boundaries.requests.get", lambda *a, **k: calls.append(1))
    path = download_boundary(
        "district", _cfg_with_url("https://example.org/adm2.geojson"), tmp_path
    )
    assert calls == []
    assert path.read_bytes() == b"cached content"


def test_download_boundary_raises_on_http_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "pact.groundtruth.boundaries.requests.get",
        lambda *a, **k: _FakeResponse(ok=False, status_code=404),
    )
    with pytest.raises(PactError, match="404"):
        download_boundary(
            "district", _cfg_with_url("https://example.org/missing.geojson"), tmp_path
        )


def test_download_boundary_rejects_unknown_level(tmp_path: Path) -> None:
    with pytest.raises(PactError) as exc_info:
        download_boundary("village", _cfg_with_url("https://example.org/x.geojson"), tmp_path)
    assert exc_info.value.reason_code == "bad_level"


# --- acquire_boundaries: wiring ------------------------------------------------


def test_acquire_boundaries_writes_manifest_and_returns_all_levels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    square_geojson = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "properties": {"shapeName": "X"}, "geometry": mapping(_SQUARE)}
            ],
        }
    ).encode()
    monkeypatch.setattr(
        "pact.groundtruth.boundaries.requests.get",
        lambda *a, **k: _FakeResponse(content=square_geojson),
    )
    monkeypatch.setattr(
        "pact.groundtruth.boundaries.get_paths",
        lambda cfg: type("P", (), {"raw": tmp_path})(),
    )
    cfg = OmegaConf.create(
        {
            "data": {
                "boundaries": {
                    "levels": {
                        "state": {"url": "https://example.org/state.geojson"},
                        "district": {"url": "https://example.org/district.geojson"},
                        "block": {"url": "https://example.org/block.geojson"},
                    }
                }
            }
        }
    )
    result = acquire_boundaries(cfg)
    assert set(result) == {"state", "district", "block"}
    for gdf in result.values():
        assert len(gdf) == 1
    manifest = pd.read_csv(tmp_path / "groundtruth" / "boundaries" / "manifest.csv")
    assert set(manifest["level"]) == {"state", "district", "block"}
    assert (manifest["n_features"] == 1).all()


# --- rank_districts (Q2, T-105) -------------------------------------------------


def _records(rows: list[dict[str, object]]) -> gpd.GeoDataFrame:
    df = pd.DataFrame(rows)
    return gpd.GeoDataFrame(df, geometry=[Point(0, 0)] * len(df), crs="EPSG:4326")


def test_rank_districts_orders_by_observation_count_desc() -> None:
    records = _records(
        [
            {"state": "Punjab", "district": "Ludhiana", "rust_type": "yellow"},
            {"state": "Punjab", "district": "Ludhiana", "rust_type": "brown"},
            {"state": "Haryana", "district": "Karnal", "rust_type": "yellow"},
        ]
    )
    ranking = rank_districts(records)
    assert list(ranking["district"]) == ["Ludhiana", "Karnal"]
    assert list(ranking["n_rust_observations"]) == [2, 1]
    assert list(ranking["rank"]) == [1, 2]


def test_rank_districts_ties_broken_alphabetically() -> None:
    records = _records(
        [
            {"state": "Punjab", "district": "Ludhiana", "rust_type": "yellow"},
            {"state": "Haryana", "district": "Karnal", "rust_type": "yellow"},
        ]
    )
    ranking = rank_districts(records)
    assert list(ranking["district"]) == ["Karnal", "Ludhiana"]


def test_rank_districts_excludes_no_rust_records() -> None:
    records = _records(
        [
            {"state": "Punjab", "district": "Ludhiana", "rust_type": "none"},
            {"state": "Haryana", "district": "Karnal", "rust_type": "yellow"},
        ]
    )
    ranking = rank_districts(records)
    assert list(ranking["district"]) == ["Karnal"]


def test_rank_districts_records_unavailable_criteria_as_none() -> None:
    # (b) Sentinel-1 acquisition density and (c) wheat area fraction have
    # no data source until M03/wheat-mask tasks land (T-022+, T-038/T-039)
    # -- must be None, never fabricated (R7).
    records = _records([{"state": "Punjab", "district": "Ludhiana", "rust_type": "yellow"}])
    ranking = rank_districts(records)
    assert ranking.iloc[0]["s1_acquisition_density"] is None
    assert ranking.iloc[0]["wheat_area_fraction"] is None


def test_rank_districts_empty_input() -> None:
    ranking = rank_districts(_records([]))
    assert ranking.empty
    assert list(ranking.columns) == [
        "state",
        "district",
        "n_rust_observations",
        "s1_acquisition_density",
        "wheat_area_fraction",
        "rank",
    ]


def test_rank_districts_all_none_rust_type_returns_empty() -> None:
    records = _records([{"state": "Punjab", "district": "Ludhiana", "rust_type": "none"}])
    ranking = rank_districts(records)
    assert ranking.empty
