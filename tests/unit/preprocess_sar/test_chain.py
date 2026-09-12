"""Unit tests for `pact.preprocess_sar.chain` — T-030.

No test touches the network or opens a real Sentinel-1 product (ADR-0024):
`_open_scene_meta`/`_open_scene_pol` are monkeypatched with small synthetic
`xr.Dataset`s (same fixture pattern as `test_terrain.py`'s `_geom`), and
`process_batch` tests monkeypatch `process_scene` itself to isolate
batch-orchestration logic from full-chain correctness (covered separately by
the `process_scene` tests below).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import rasterio
import xarray as xr
from omegaconf import DictConfig
from rasterio.transform import from_origin

from pact.core.exceptions import PactError
from pact.core.paths import get_paths
from pact.preprocess_sar import chain, terrain

_LINES = [0, 1]
_PIXELS = [0, 1, 2]


def _cfg(tmp_path: Path, n_workers: int | None = 1) -> DictConfig:
    return DictConfig(
        {
            "paths": {"root": str(tmp_path)},
            "region": {"name": "testregion"},
            "features": {"dst_crs": "EPSG:32643", "resolution_m": 30.0, "n_workers": n_workers},
        }
    )


def _write_flat_dem(path: Path) -> None:
    # Covers the _geom() GCP grid's lat [28.0, 28.01] / lon [77.0, 77.02] range.
    transform = from_origin(west=76.99, north=28.02, xsize=0.01, ysize=0.01)
    array = np.zeros((5, 5), dtype=np.float32)  # flat terrain, 0m everywhere
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=5,
        width=5,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
    ) as out:
        out.write(array, 1)


def _grid(value: float, lines: list[int] = _LINES, pixels: list[int] = _PIXELS) -> xr.DataArray:
    return xr.DataArray(
        np.full((len(lines), len(pixels)), value, dtype=np.float64),
        dims=("line", "pixel"),
        coords={"line": lines, "pixel": pixels},
    )


def _geom(incidence_deg: float = 45.0) -> terrain.SarGeometry:
    # Same fixture shape as test_terrain.py's _geom(): flat, constant-incidence.
    incidence = _grid(incidence_deg)
    gcp = xr.Dataset(
        data_vars={
            "latitude": (("line", "pixel"), np.array([[28.0, 28.0, 28.0], [28.01, 28.01, 28.01]])),
            "longitude": (
                ("line", "pixel"),
                np.array([[77.0, 77.01, 77.02], [77.0, 77.01, 77.02]]),
            ),
            "height": (("line", "pixel"), np.full((2, 3), 0.0)),
        },
        coords={"line": _LINES, "pixel": _PIXELS},
    )
    return terrain.SarGeometry(
        incidence_angle_deg=incidence, azimuth_spacing_m=10.0, range_spacing_m=10.0, gcp=gcp
    )


def _fake_meta(polarizations: tuple[str, ...] = ("VV",)) -> chain._SceneMeta:
    return chain._SceneMeta(
        platform="S1A",
        acquisition_time=datetime(2026, 3, 1, tzinfo=UTC),
        mode="IW",
        polarizations=polarizations,
    )


def _fake_pol_data() -> chain._ScenePolData:
    # DN=0.1 everywhere (nonzero -> no border masking), noise=0, cal_lut=1.0
    # -> beta0 == 0.01 exactly, matching test_terrain.py's own flat-terrain
    # hand-computed fixture (beta0=0.01, incidence=45deg -> gamma0=-20dB
    # before angle normalization).
    return chain._ScenePolData(
        digital_number=_grid(0.1),
        noise_range_lut=_grid(0.0),
        beta_nought_lut=_grid(1.0),
        geom=_geom(),
    )


def _patch_scene_io(
    monkeypatch: pytest.MonkeyPatch, polarizations: tuple[str, ...] = ("VV",)
) -> None:
    monkeypatch.setattr(chain, "_open_scene_meta", lambda scene: _fake_meta(polarizations))
    monkeypatch.setattr(chain, "_open_scene_pol", lambda scene, mode, pol: _fake_pol_data())
    monkeypatch.setattr(
        chain.calibrate,
        "apply_orbit",
        lambda platform, at, cache_dir, cfg: chain.calibrate.OrbitResult(
            path=cache_dir / "fake.EOF", orbit_type="POEORB"
        ),
    )


# --- process_scene -----------------------------------------------------------


def test_process_scene_writes_expected_bands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_scene_io(monkeypatch)
    dem_path = tmp_path / "dem.tif"
    _write_flat_dem(dem_path)
    cfg = _cfg(tmp_path)
    scene = tmp_path / "S1A_FAKE_SCENE.zip"

    out_path = chain.process_scene(scene, dem_path, cfg)

    assert out_path == get_paths(cfg).interim / "sentinel1" / "S1A_FAKE_SCENE.tif"
    with rasterio.open(out_path) as ds:
        assert ds.count == 4
        descriptions = set(ds.descriptions)
        assert descriptions == {
            "gamma0_vv_db",
            "gamma0_vv_range_flag",
            "local_incidence_angle_deg",
            "layover_shadow_mask",
        }
        assert ds.crs.to_string() == "EPSG:32643"


def test_process_scene_deterministic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_scene_io(monkeypatch)
    dem_path = tmp_path / "dem.tif"
    _write_flat_dem(dem_path)
    cfg = _cfg(tmp_path)
    scene = tmp_path / "S1A_FAKE_SCENE.zip"

    first = chain.process_scene(scene, dem_path, cfg)
    with rasterio.open(first) as ds:
        first_arrays = ds.read()
        first_desc = ds.descriptions

    second = chain.process_scene(scene, dem_path, cfg)
    with rasterio.open(second) as ds:
        second_arrays = ds.read()
        second_desc = ds.descriptions

    assert first_desc == second_desc
    np.testing.assert_array_equal(first_arrays, second_arrays)


def test_process_scene_raises_when_no_polarization_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(chain, "_open_scene_meta", lambda scene: _fake_meta(("VV",)))

    def _raise(scene: Path, mode: str, pol: str) -> chain._ScenePolData:
        raise ValueError(f"no group {mode}/{pol}")

    monkeypatch.setattr(chain, "_open_scene_pol", _raise)
    monkeypatch.setattr(
        chain.calibrate,
        "apply_orbit",
        lambda platform, at, cache_dir, cfg: chain.calibrate.OrbitResult(
            path=cache_dir / "fake.EOF", orbit_type="POEORB"
        ),
    )
    dem_path = tmp_path / "dem.tif"
    _write_flat_dem(dem_path)
    cfg = _cfg(tmp_path)

    with pytest.raises(PactError, match="no_polarization_available"):
        chain.process_scene(tmp_path / "S1A_FAKE.zip", dem_path, cfg)


# --- process_batch -------------------------------------------------------------


def _inv(rows: list[dict]) -> pd.DataFrame:
    cols = ["scene_id", "sensor", "sar_status", "sar_output_path", "sar_quarantine_reason"]
    return pd.DataFrame(rows, columns=cols)


def _setup_dem(cfg: DictConfig) -> None:
    dem_path = get_paths(cfg).interim / f"{cfg.region.name}_dem.tif"
    dem_path.parent.mkdir(parents=True, exist_ok=True)
    _write_flat_dem(dem_path)


def test_process_batch_raises_when_dem_missing(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    inv = _inv(
        [
            {
                "scene_id": "s1",
                "sensor": "sar",
                "sar_status": None,
                "sar_output_path": None,
                "sar_quarantine_reason": None,
            }
        ]
    )

    with pytest.raises(PactError, match="dem_missing"):
        chain.process_batch(inv, cfg)


def test_process_batch_resumable_skips_done_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _cfg(tmp_path)
    _setup_dem(cfg)

    def _fake_process_scene(scene: Path, dem: Path, cfg: DictConfig) -> Path:
        if scene.stem == "already-done":
            raise AssertionError("should not reprocess an already-done row")
        return scene.parent / f"{scene.stem}_out.tif"

    monkeypatch.setattr(chain, "process_scene", _fake_process_scene)

    inv = _inv(
        [
            {
                "scene_id": "already-done",
                "sensor": "sar",
                "sar_status": "done",
                "sar_output_path": "/existing/path.tif",
                "sar_quarantine_reason": None,
            },
            {
                "scene_id": "pending-one",
                "sensor": "sar",
                "sar_status": None,
                "sar_output_path": None,
                "sar_quarantine_reason": None,
            },
        ]
    )

    out = chain.process_batch(inv, cfg)

    assert out.loc[0, "sar_status"] == "done"
    assert out.loc[0, "sar_output_path"] == "/existing/path.tif"  # untouched
    assert out.loc[1, "sar_status"] == "done"
    assert out.loc[1, "sar_output_path"] is not None


def test_process_batch_quarantines_without_aborting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _cfg(tmp_path)
    _setup_dem(cfg)

    def _fake_process_scene(scene: Path, dem: Path, cfg: DictConfig) -> Path:
        if scene.stem == "bad":
            raise PactError("boom", stage="preprocess_sar", reason_code="fake_failure")
        return scene.parent / f"{scene.stem}_out.tif"

    monkeypatch.setattr(chain, "process_scene", _fake_process_scene)

    inv = _inv(
        [
            {
                "scene_id": "bad",
                "sensor": "sar",
                "sar_status": None,
                "sar_output_path": None,
                "sar_quarantine_reason": None,
            },
            {
                "scene_id": "good",
                "sensor": "sar",
                "sar_status": None,
                "sar_output_path": None,
                "sar_quarantine_reason": None,
            },
        ]
    )

    out = chain.process_batch(inv, cfg)

    assert out.loc[0, "sar_status"] == "quarantined"
    assert out.loc[0, "sar_quarantine_reason"] == "fake_failure"
    assert out.loc[1, "sar_status"] == "done"


def test_process_batch_idempotent_rerun(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _cfg(tmp_path)
    _setup_dem(cfg)
    monkeypatch.setattr(
        chain, "process_scene", lambda scene, dem, cfg: scene.parent / f"{scene.stem}_out.tif"
    )

    inv = _inv(
        [
            {
                "scene_id": "s1",
                "sensor": "sar",
                "sar_status": None,
                "sar_output_path": None,
                "sar_quarantine_reason": None,
            }
        ]
    )

    first = chain.process_batch(inv, cfg)
    second = chain.process_batch(first, cfg)  # nothing left to do -> no-op

    pd.testing.assert_frame_equal(first, second)


def test_process_batch_writes_stage_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _cfg(tmp_path)
    _setup_dem(cfg)

    def _fake_process_scene(scene: Path, dem: Path, cfg: DictConfig) -> Path:
        if scene.stem == "bad":
            raise PactError("boom", stage="preprocess_sar", reason_code="fake_failure")
        return scene.parent / f"{scene.stem}_out.tif"

    monkeypatch.setattr(chain, "process_scene", _fake_process_scene)

    inv = _inv(
        [
            {
                "scene_id": "bad",
                "sensor": "sar",
                "sar_status": None,
                "sar_output_path": None,
                "sar_quarantine_reason": None,
            },
            {
                "scene_id": "good",
                "sensor": "sar",
                "sar_status": None,
                "sar_output_path": None,
                "sar_quarantine_reason": None,
            },
        ]
    )

    chain.process_batch(inv, cfg)

    manifest_path = get_paths(cfg).raw.parent / "preprocess_sar" / ".manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text())
    assert manifest["n_records"] == 1
    assert manifest["n_quarantined"] == 1
