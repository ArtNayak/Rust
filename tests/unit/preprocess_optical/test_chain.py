"""Unit tests for `pact.preprocess_optical.chain` — T-033.

No test touches the network or opens a real Sentinel-2 SAFE product
(ADR-0024): `_open_scene_bands` (the sole real per-scene I/O boundary) is
monkeypatched with small synthetic georeferenced `xr.DataArray`s (same
convention as `test_masking.py`'s `_geo_bool`, `test_chain.py`'s SAR
precedent). `_boa_reflectance_params` is exercised against a small *real*
XML fixture written to `tmp_path` (cheap, deterministic real I/O -- same
"only monkeypatch what's genuinely external" precedent as SAR's
`test_chain.py` reading a real flat DEM GeoTIFF). That XML fixture omits
Sentinel-2's real root-element namespace prefix as a documented
simplification -- see `chain.py`'s own module docstring on the unverified
real-product ceiling.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
import xarray as xr
from omegaconf import DictConfig
from rasterio.transform import from_origin

from pact.core.exceptions import PactError
from pact.core.paths import get_paths
from pact.preprocess_optical import chain

_MTD_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<Level-2A_User_Product>
  <General_Info>
    <Product_Image_Characteristics>
      <QUANTIFICATION_VALUES_LIST>
        <BOA_QUANTIFICATION_VALUE unit="none">{quant}</BOA_QUANTIFICATION_VALUE>
      </QUANTIFICATION_VALUES_LIST>
      {offset_block}
    </Product_Image_Characteristics>
  </General_Info>
</Level-2A_User_Product>
"""

_OFFSET_BLOCK = """<BOA_ADD_OFFSET_VALUES_LIST>
        <BOA_ADD_OFFSET band_id="0">{offset}</BOA_ADD_OFFSET>
        <BOA_ADD_OFFSET band_id="1">{offset}</BOA_ADD_OFFSET>
      </BOA_ADD_OFFSET_VALUES_LIST>"""


def _cfg(tmp_path: Path, n_workers: int | None = 1) -> DictConfig:
    return DictConfig(
        {
            "paths": {"root": str(tmp_path)},
            "features": {
                "dst_crs": "EPSG:32643",
                "resolution_m": 10.0,
                "mask_scl_classes": [0, 1, 3, 8, 9, 10, 11],
                "cloud_proximity_max_dist_px": 50,
                "n_workers": n_workers,
            },
        }
    )


def _geo(
    values: list[list[float]], xsize: float, ysize: float, west: float = 0.0, north: float = 40.0
) -> xr.DataArray:
    """A georeferenced grid: origin `(west, north)`, `xsize`/`ysize`-metre pixels, EPSG:32643."""
    da = xr.DataArray(np.array(values, dtype=np.float32), dims=("y", "x"))
    transform = from_origin(west=west, north=north, xsize=xsize, ysize=ysize)
    da = da.rio.write_crs("EPSG:32643")
    da.rio.write_transform(transform, inplace=True)
    return da


def _scene_bands(
    scl_values: list[list[int]] | None = None,
    offset: float = 0.0,
    quantification_value: float = 10000.0,
) -> chain._SceneBands:
    """4x4 10m grid / 2x2 20m grid, same 40x40m footprint -- plausible reflectance*quant DNs."""
    dn_10m = {
        "B02": _geo([[1000] * 4] * 4, 10, 10),
        "B03": _geo([[3000] * 4] * 4, 10, 10),
        "B04": _geo([[2000] * 4] * 4, 10, 10),
        "B08": _geo([[6000] * 4] * 4, 10, 10),
    }
    dn_20m = {
        "B05": _geo([[2500, 2500], [2500, 2500]], 20, 20),
        "B06": _geo([[3200, 3200], [3200, 3200]], 20, 20),
        "B07": _geo([[3800, 3800], [3800, 3800]], 20, 20),
        "B8A": _geo([[6200, 6200], [6200, 6200]], 20, 20),
        "B11": _geo([[2800, 2800], [2800, 2800]], 20, 20),
        "B12": _geo([[1800, 1800], [1800, 1800]], 20, 20),
    }
    scl = _geo(scl_values or [[4, 4], [4, 4]], 20, 20)  # 4 = vegetation, clean
    return chain._SceneBands(
        dn={**dn_10m, **dn_20m},
        scl=scl,
        quantification_value=quantification_value,
        offset=offset,
    )


# --- _to_reflectance ---------------------------------------------------------


def test_to_reflectance_hand_computed() -> None:
    dn = xr.DataArray(np.array([[6000.0, 0.0]]), dims=("y", "x"))
    result = chain._to_reflectance(dn, offset=-1000.0, quantification_value=10000.0).values
    assert result[0, 0] == pytest.approx((6000.0 - 1000.0) / 10000.0)
    assert np.isnan(result[0, 1])  # DN == 0 -- ESA's nodata sentinel, not a real reading


# --- _boa_reflectance_params (real file I/O, small fixture) -----------------


def test_boa_reflectance_params_hand_computed(tmp_path: Path) -> None:
    (tmp_path / "MTD_MSIL2A.xml").write_text(
        _MTD_TEMPLATE.format(quant="10000.0", offset_block=_OFFSET_BLOCK.format(offset="-1000"))
    )
    quant, offset = chain._boa_reflectance_params(tmp_path)
    assert quant == pytest.approx(10000.0)
    assert offset == pytest.approx(-1000.0)


def test_boa_reflectance_params_defaults_offset_zero_when_absent(tmp_path: Path) -> None:
    (tmp_path / "MTD_MSIL2A.xml").write_text(_MTD_TEMPLATE.format(quant="10000.0", offset_block=""))
    quant, offset = chain._boa_reflectance_params(tmp_path)
    assert quant == pytest.approx(10000.0)
    assert offset == 0.0


def test_boa_reflectance_params_raises_when_metadata_missing(tmp_path: Path) -> None:
    with pytest.raises(PactError):
        chain._boa_reflectance_params(tmp_path)


# --- process_scene (monkeypatched _open_scene_bands) -------------------------


def test_ensure_extracted_raises_pacterror_on_a_corrupt_zip(tmp_path: Path) -> None:
    # A truncated / error-page download that slipped past acquisition must
    # quarantine the scene (PactError), not crash the batch with BadZipFile.
    bad = tmp_path / "S2A_MSIL2A_TRUNCATED.zip"
    bad.write_bytes(b"<html>not a zip</html>")

    with pytest.raises(PactError) as exc:
        chain._ensure_extracted(bad)
    assert exc.value.reason_code == "corrupt_product"


def test_process_scene_writes_expected_bands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(chain, "_open_scene_bands", lambda scene: _scene_bands())
    out = chain.process_scene(tmp_path / "S2A_MSIL2A_TEST.zip", _cfg(tmp_path))

    with rasterio.open(out) as ds:
        names = [ds.descriptions[i] for i in range(ds.count)]
        assert ds.count == 21
        assert ds.crs.to_string() == "EPSG:32643"
        expected = {
            "b02", "b03", "b04", "b08", "b05", "b06", "b07", "b8a", "b11", "b12",
            "ndvi", "evi2", "ndre1", "ndre2", "cire", "redsi", "psri", "ari", "ndwi", "ndmi",
            "cloud_proximity_px",
        }  # fmt: skip
        assert set(names) == expected
        # Tiled, not GDAL's default row-strip layout -- M08's zonal_stats
        # does one small per-parcel windowed read per stat call, thousands
        # of times per scene; a strip layout was live-verified (2026-09-15)
        # to make that not finish in over an hour on one real scene.
        assert ds.profile["tiled"] is True
        assert ds.block_shapes[0] == (256, 256)


def test_process_scene_scl_mask_propagates_to_nan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Top-left 20m SCL pixel is cloud (9) -- covers the top-left 2x2 block of
    # the resampled 4x4 10m grid (nearest-neighbour, no blending at the block
    # interior).
    monkeypatch.setattr(
        chain, "_open_scene_bands", lambda scene: _scene_bands(scl_values=[[9, 4], [4, 4]])
    )
    out = chain.process_scene(tmp_path / "S2A_MSIL2A_TEST.zip", _cfg(tmp_path))

    with rasterio.open(out) as ds:
        names = [ds.descriptions[i] for i in range(ds.count)]
        b02 = ds.read(names.index("b02") + 1)
        ndvi = ds.read(names.index("ndvi") + 1)
        assert np.isnan(b02[0, 0])
        assert np.isnan(ndvi[0, 0])
        # A clean pixel elsewhere is not NaN.
        assert not np.isnan(b02[3, 3])
        assert not np.isnan(ndvi[3, 3])


def test_process_scene_resamples_onto_10m_grid_explicit_bilinear(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Hand-computed bilinear upsampling: a 2x2, 20m-pixel grid [[100,200],
    # [300,400]] onto the matching 4x4, 10m grid is a known closed form
    # (independently verified against rioxarray's own reproject_match before
    # writing this assertion).
    bands = _scene_bands(quantification_value=1.0)  # quant=1 -- reflectance == DN, exact compare
    bands.dn["B05"] = _geo([[100, 200], [300, 400]], 20, 20)
    monkeypatch.setattr(chain, "_open_scene_bands", lambda scene: bands)
    out = chain.process_scene(tmp_path / "S2A_MSIL2A_TEST.zip", _cfg(tmp_path))

    with rasterio.open(out) as ds:
        names = [ds.descriptions[i] for i in range(ds.count)]
        b05 = ds.read(names.index("b05") + 1)
        expected = np.array(
            [
                [100, 125, 175, 200],
                [150, 175, 225, 250],
                [250, 275, 325, 350],
                [300, 325, 375, 400],
            ],
            dtype=np.float32,
        )
        np.testing.assert_allclose(b05, expected)
        # Falsifiability: nearest-neighbour would repeat each source pixel as
        # a flat 2x2 block (e.g. [0,0]==[0,1]==[1,0]==[1,1]==100) -- bilinear
        # does not.
        assert not (b05[0, 0] == b05[0, 1] == b05[1, 0] == b05[1, 1])


def test_process_scene_deterministic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chain, "_open_scene_bands", lambda scene: _scene_bands())
    cfg = _cfg(tmp_path)
    out1 = chain.process_scene(tmp_path / "S2A_MSIL2A_TEST.zip", cfg)
    out1_bytes = out1.read_bytes()
    out2 = chain.process_scene(tmp_path / "S2A_MSIL2A_TEST.zip", cfg)
    assert out1_bytes == out2.read_bytes()


# --- process_batch ------------------------------------------------------------


def _inv_row(scene_id: str, sensor: str, opt_status: str | None = None) -> dict:
    return {
        "scene_id": scene_id,
        "sensor": sensor,
        "opt_status": opt_status,
        "opt_output_path": None,
        "opt_quarantine_reason": None,
    }


def test_process_batch_resumable_skips_done_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _fail(scene: Path, cfg: DictConfig) -> Path:
        raise AssertionError("should not be called -- row already done")

    monkeypatch.setattr(chain, "process_scene", _fail)
    import pandas as pd

    inv = pd.DataFrame([_inv_row("S2A_DONE", "optical", opt_status="done")])
    out = chain.process_batch(inv, _cfg(tmp_path))
    assert out.at[0, "opt_status"] == "done"


def test_process_batch_quarantines_without_aborting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pandas as pd

    def _fake_process_scene(scene: Path, cfg: DictConfig) -> Path:
        if "BAD" in scene.stem:
            raise PactError(
                "synthetic failure", stage="preprocess_optical", reason_code="synthetic"
            )
        out = get_paths(cfg).interim / "sentinel2" / f"{scene.stem}.tif"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"fake")
        return out

    monkeypatch.setattr(chain, "process_scene", _fake_process_scene)
    inv = pd.DataFrame(
        [
            _inv_row("S2A_GOOD", "optical"),
            _inv_row("S2A_BAD", "optical"),
            _inv_row("S1A_SAR", "sar"),
        ]
    )
    out = chain.process_batch(inv, _cfg(tmp_path))
    assert out.at[0, "opt_status"] == "done"
    assert out.at[1, "opt_status"] == "quarantined"
    assert out.at[1, "opt_quarantine_reason"] == "synthetic"
    assert out.at[2, "opt_status"] is None  # SAR row untouched


def test_process_batch_idempotent_rerun(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pandas as pd

    def _fake_process_scene(scene: Path, cfg: DictConfig) -> Path:
        out = get_paths(cfg).interim / "sentinel2" / f"{scene.stem}.tif"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"fake")
        return out

    monkeypatch.setattr(chain, "process_scene", _fake_process_scene)
    inv = pd.DataFrame([_inv_row("S2A_ONE", "optical")])
    cfg = _cfg(tmp_path)
    out1 = chain.process_batch(inv, cfg)
    out2 = chain.process_batch(out1, cfg)
    pd.testing.assert_frame_equal(out1, out2)


def test_process_batch_writes_stage_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pandas as pd

    def _fake_process_scene(scene: Path, cfg: DictConfig) -> Path:
        out = get_paths(cfg).interim / "sentinel2" / f"{scene.stem}.tif"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"fake")
        return out

    monkeypatch.setattr(chain, "process_scene", _fake_process_scene)
    inv = pd.DataFrame([_inv_row("S2A_ONE", "optical")])
    chain.process_batch(inv, _cfg(tmp_path))

    manifest_path = get_paths(_cfg(tmp_path)).raw.parent / "preprocess_optical" / ".manifest.json"
    manifest = json.loads(manifest_path.read_text())
    assert manifest["n_records"] == 1
    assert manifest["n_quarantined"] == 0
