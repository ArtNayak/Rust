"""Per-district DEM stage test for `scripts/03_preprocess.py`'s `stage_dem`
(Live incident, 2026-09-13 — `PROGRESS.md`): a region-wide mosaic over a
scattered multi-district region merges every tile into one raster spanning
the bbox of the whole union (found live: 19 districts, Himachal Pradesh to
Karnataka, ~17GB+ of mostly-empty space). `stage_dem` now builds one DEM per
district instead.

Not under `tests/unit/` — see `tests/test_preprocess_inventory_resume.py`'s
docstring for why (same precedent, same script, same importlib loading).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import geopandas as gpd
import pytest
from omegaconf import OmegaConf
from shapely.geometry import MultiPolygon, box

from pact.preprocess_sar.dem import DemResult

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "preprocess03_dem_test", _REPO_ROOT / "scripts" / "03_preprocess.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _district_geojson(path: Path) -> None:
    # Far apart -- if stage_dem ever regresses to a single region-wide
    # acquire_dem call, this AOI's bbox would span both, unlike either
    # district's own geometry.
    gdf = gpd.GeoDataFrame(
        {"shapeName": ["DistrictA", "DistrictB"]},
        geometry=[box(70.0, 15.0, 70.1, 15.1), box(80.0, 30.0, 80.1, 30.1)],
        crs="EPSG:4326",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path, driver="GeoJSON")


def _cfg(tmp_path: Path) -> OmegaConf:
    return OmegaConf.create(
        {
            "paths": {"root": str(tmp_path)},
            "region": {"name": "demtest", "districts": ["DistrictA", "DistrictB"]},
        }
    )


def test_stage_dem_builds_one_dem_per_district_not_one_region_wide_mosaic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_script()
    _district_geojson(tmp_path / "data" / "raw" / "groundtruth" / "boundaries" / "district.geojson")
    cfg = _cfg(tmp_path)

    calls: list[tuple[object, Path]] = []

    def _fake_acquire_dem(aoi: object, dest: Path, _cfg: object):
        calls.append((aoi, dest))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("fake dem")
        return DemResult(path=dest, n_void_pixels=0, n_filled_pixels=0, quarantined_tiles=[])

    monkeypatch.setattr(mod, "acquire_dem", _fake_acquire_dem)

    mod.stage_dem(cfg)

    assert len(calls) == 2, "one acquire_dem call per district, not one for the whole region"
    aois = [c[0] for c in calls]
    assert not any(isinstance(a, MultiPolygon) for a in aois), (
        "each call must get its own district's geometry, never the region-wide union"
    )
    dests = {c[1].name for c in calls}
    assert dests == {"demtest_DistrictA_dem.tif", "demtest_DistrictB_dem.tif"}


def test_stage_dem_resumes_skipping_already_built_districts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_script()
    _district_geojson(tmp_path / "data" / "raw" / "groundtruth" / "boundaries" / "district.geojson")
    cfg = _cfg(tmp_path)

    # DistrictA's DEM already exists (a prior interrupted run) -- must be skipped.
    existing = mod._dem_path(cfg, "DistrictA")
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_text("already built")

    calls: list[str] = []

    def _fake_acquire_dem(aoi: object, dest: Path, _cfg: object):
        calls.append(dest.name)
        dest.write_text("fake dem")
        return DemResult(path=dest, n_void_pixels=0, n_filled_pixels=0, quarantined_tiles=[])

    monkeypatch.setattr(mod, "acquire_dem", _fake_acquire_dem)

    mod.stage_dem(cfg)

    assert calls == ["demtest_DistrictB_dem.tif"], "already-built DistrictA must not be re-acquired"
