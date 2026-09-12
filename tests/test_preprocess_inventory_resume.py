"""Deliberate mid-district interruption test for `scripts/03_preprocess.py`'s
`stage_inventory` checkpoint/resume fix (Live incident, 2026-09-13 —
`PROGRESS.md`).

Not under `tests/unit/` — that tree mirrors `src/pact/` (`01-ARCHITECTURE.md`
§4) and `scripts/` isn't part of it; this follows the same cross-cutting
precedent as `tests/test_leakage.py`. `scripts/03_preprocess.py`'s numeric
filename prefix isn't a valid dotted import name, so it's loaded via
`importlib.util`, same technique used to hand-verify the district
disambiguation fix earlier this session.

No real network (ADR-0024): `search_s1`/`search_s2` are monkeypatched on the
loaded script module directly.
"""

from __future__ import annotations

import importlib.util
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType

import geopandas as gpd
import pytest
from omegaconf import OmegaConf
from shapely.geometry import box

from pact.acquisition.stac import SceneMeta
from pact.core.types import PassDirection

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_script() -> ModuleType:
    """Fresh import of `03_preprocess.py` per test — it holds no state of its
    own (all state lives in `cfg`/on disk), but a fresh module avoids any
    monkeypatch from one test leaking into another via a cached module."""
    spec = importlib.util.spec_from_file_location(
        "preprocess03_resume_test", _REPO_ROOT / "scripts" / "03_preprocess.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _district_geojson(path: Path) -> None:
    # Two disjoint 0.1deg squares -- far enough apart that a real spatial
    # predicate would never confuse them; no ambiguous names here (that's
    # OBS-034/the district_states fix's own test surface, verified
    # separately against real district.geojson).
    gdf = gpd.GeoDataFrame(
        {"shapeName": ["DistrictA", "DistrictB"]},
        geometry=[box(70.0, 20.0, 70.1, 20.1), box(80.0, 25.0, 80.1, 25.1)],
        crs="EPSG:4326",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path, driver="GeoJSON")


def _cfg(tmp_path: Path) -> OmegaConf:
    return OmegaConf.create(
        {
            "paths": {"root": str(tmp_path)},
            "region": {
                "name": "resumetest",
                "districts": ["DistrictA", "DistrictB"],
                "seasons": [2020],
                "season_window": {"start_month_day": "11-01", "end_month_day": "04-30"},
                "max_optical_per_tile": 10,
                "max_sar_per_season": 10,
            },
            "features": {
                "phenophase_windows": {"mid": ["11-01", "04-30"]},
                "dst_crs": "EPSG:32643",
            },
        }
    )


def _fake_scene(district_tag: str, season: int) -> SceneMeta:
    return SceneMeta(
        scene_id=f"s1-{district_tag}-{season}",
        platform="S1A",
        sensor="sar",
        acquisition_time=datetime(season, 12, 15, tzinfo=UTC),
        relative_orbit=100,
        pass_direction=PassDirection.ASCENDING,
        mode="IW",
        polarizations=("VV", "VH"),
        tile_id=None,
        cloud_cover_pct=None,
        footprint=box(70.0, 20.0, 70.1, 20.1),
    )


def test_stage_inventory_resumes_after_mid_district_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_script()
    _district_geojson(tmp_path / "data" / "raw" / "groundtruth" / "boundaries" / "district.geojson")
    cfg = _cfg(tmp_path)

    calls: list[str] = []

    def _search_s1(aoi: object, start: date, end: date, cfg: object) -> list[SceneMeta]:
        # Identify which district this call is for by which AOI it's given --
        # DistrictA's box is (70,20)-(70.1,20.1); crash deliberately once we
        # reach DistrictB, simulating the real incident's mid-run failure.
        west = aoi.bounds[0]
        tag = "A" if west < 75 else "B"
        calls.append(tag)
        if tag == "B":
            raise RuntimeError("simulated crash mid-district (deliberate, for this test)")
        return [_fake_scene(tag, 2020)]

    def _search_s2(aoi: object, start: date, end: date, cfg: object) -> list[SceneMeta]:
        return []  # keep the fixture to one sensor -- SAR-only is enough to exercise resume

    monkeypatch.setattr(mod, "search_s1", _search_s1)
    monkeypatch.setattr(mod, "search_s2", _search_s2)

    with pytest.raises(RuntimeError, match="simulated crash"):
        mod.stage_inventory(cfg)

    # --- Crash checkpoint assertions ---
    full_path = mod._inv_path(cfg).with_name(f"{cfg.region.name}_inventory_full.parquet")
    assert full_path.exists(), "a crash mid-district must still leave DistrictA checkpointed"
    partial = mod._read_inv(full_path)
    assert set(partial["district"]) == {"DistrictA"}, "DistrictB must not appear -- it crashed"
    assert calls == ["A", "B"], "DistrictA completed, DistrictB is where it crashed"

    # --- Resume: fix the "outage" and rerun ---
    calls.clear()

    def _search_s1_recovered(aoi: object, start: date, end: date, cfg: object) -> list[SceneMeta]:
        west = aoi.bounds[0]
        tag = "A" if west < 75 else "B"
        calls.append(tag)
        return [_fake_scene(tag, 2020)]

    monkeypatch.setattr(mod, "search_s1", _search_s1_recovered)

    mod.stage_inventory(cfg)  # must not raise this time

    # --- The core claim: DistrictA is never re-searched, only DistrictB is ---
    assert calls == ["B"], (
        f"resume must skip the already-checkpointed DistrictA and search only "
        f"DistrictB, got {calls}"
    )

    final = mod._read_inv(full_path)
    assert set(final["district"]) == {"DistrictA", "DistrictB"}, (
        "both districts present after resume"
    )
    assert len(final) == 2  # one SAR scene each, no duplication of DistrictA's row

    # The decimated inventory (stage_inventory's other output) also reflects both.
    decimated = mod._read_inv(mod._inv_path(cfg))
    assert set(decimated["district"]) == {"DistrictA", "DistrictB"}
