"""Unit tests for `pact.preprocess_optical.indices` — T-032.

Each `test_*_hand_computed` doubles as the divide-by-zero test where the
formula's denominator can be driven to exactly 0 with in-range ([0,1])
band inputs (row 2 of the 3x3 fixture, per-index). `evi2`'s denominator
(`nir + 2.4*red + 1`) can never reach 0 for non-negative inputs -- no such
row for it.
"""

from __future__ import annotations

import inspect

import numpy as np
import pytest
import xarray as xr

from pact.preprocess_optical import indices


def _b(values: list[list[float]]) -> xr.DataArray:
    return xr.DataArray(np.array(values, dtype=np.float64), dims=("y", "x"))


def test_ndvi_hand_computed_and_zero_denom():
    nir = _b([[0.6, 0.6, 0.6], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    red = _b([[0.2, 0.2, 0.2], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    result = indices.ndvi(nir, red).values
    assert result[0] == pytest.approx(0.5)
    assert result[1] == pytest.approx(0.0)
    assert np.isnan(result[2]).all()


def test_evi2_hand_computed():
    nir = _b([[0.6, 0.6, 0.6], [0.5, 0.5, 0.5]])
    red = _b([[0.2, 0.2, 0.2], [0.5, 0.5, 0.5]])
    result = indices.evi2(nir, red).values
    # 2.5*(0.6-0.2)/(0.6+2.4*0.2+1) = 1.0/2.08
    assert result[0] == pytest.approx(1.0 / 2.08)
    # 2.5*(0.5-0.5)/(0.5+2.4*0.5+1) = 0
    assert result[1] == pytest.approx(0.0)


def test_ndre1_hand_computed_and_zero_denom():
    nir = _b([[0.6, 0.6, 0.6], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    re1 = _b([[0.2, 0.2, 0.2], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    result = indices.ndre1(nir, re1).values
    assert result[0] == pytest.approx(0.5)
    assert result[1] == pytest.approx(0.0)
    assert np.isnan(result[2]).all()


def test_ndre2_hand_computed_and_zero_denom():
    nir = _b([[0.6, 0.6, 0.6], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    re2 = _b([[0.2, 0.2, 0.2], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    result = indices.ndre2(nir, re2).values
    assert result[0] == pytest.approx(0.5)
    assert result[1] == pytest.approx(0.0)
    assert np.isnan(result[2]).all()


def test_cire_hand_computed_and_zero_denom():
    re3 = _b([[0.6, 0.6, 0.6], [0.4, 0.4, 0.4], [0.3, 0.3, 0.3]])
    re1 = _b([[0.2, 0.2, 0.2], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    result = indices.cire(re3, re1).values
    assert result[0] == pytest.approx(2.0)  # 0.6/0.2 - 1
    assert result[1] == pytest.approx(-0.2)  # 0.4/0.5 - 1
    assert np.isnan(result[2]).all()  # re1 == 0


def test_redsi_hand_computed_and_zero_denom():
    re3 = _b([[0.3, 0.3, 0.3], [0.2, 0.2, 0.2], [0.3, 0.3, 0.3]])
    re1 = _b([[0.2, 0.2, 0.2], [0.15, 0.15, 0.15], [0.2, 0.2, 0.2]])
    red = _b([[0.1, 0.1, 0.1], [0.1, 0.1, 0.1], [0.0, 0.0, 0.0]])
    result = indices.redsi(re3, re1, red).values
    # [40*(0.3-0.1) - 118*(0.2-0.1)] / (2*0.1) = [8 - 11.8] / 0.2 = -19.0
    assert result[0] == pytest.approx(-19.0)
    # [40*(0.2-0.1) - 118*(0.15-0.1)] / (2*0.1) = [4 - 5.9] / 0.2 = -9.5
    assert result[1] == pytest.approx(-9.5)
    assert np.isnan(result[2]).all()  # red == 0


def test_psri_hand_computed_and_zero_denom():
    red = _b([[0.3, 0.3, 0.3], [0.2, 0.2, 0.2], [0.3, 0.3, 0.3]])
    blue = _b([[0.1, 0.1, 0.1], [0.2, 0.2, 0.2], [0.1, 0.1, 0.1]])
    re2 = _b([[0.2, 0.2, 0.2], [0.4, 0.4, 0.4], [0.0, 0.0, 0.0]])
    result = indices.psri(red, blue, re2).values
    assert result[0] == pytest.approx(1.0)  # (0.3-0.1)/0.2
    assert result[1] == pytest.approx(0.0)  # (0.2-0.2)/0.4
    assert np.isnan(result[2]).all()  # re2 == 0


def test_ari_hand_computed_and_zero_denom():
    green = _b([[0.5, 0.5, 0.5], [0.2, 0.2, 0.2], [0.0, 0.0, 0.0]])
    re1 = _b([[0.25, 0.25, 0.25], [0.2, 0.2, 0.2], [0.3, 0.3, 0.3]])
    result = indices.ari(green, re1).values
    assert result[0] == pytest.approx(-2.0)  # 1/0.5 - 1/0.25 = 2 - 4
    assert result[1] == pytest.approx(0.0)  # 1/0.2 - 1/0.2
    assert np.isnan(result[2]).all()  # green == 0


def test_ndwi_hand_computed_and_zero_denom():
    green = _b([[0.6, 0.6, 0.6], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    nir_narrow = _b([[0.2, 0.2, 0.2], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    result = indices.ndwi(green, nir_narrow).values
    assert result[0] == pytest.approx(0.5)
    assert result[1] == pytest.approx(0.0)
    assert np.isnan(result[2]).all()


def test_ndmi_hand_computed_and_zero_denom():
    nir_narrow = _b([[0.6, 0.6, 0.6], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    swir1 = _b([[0.2, 0.2, 0.2], [0.5, 0.5, 0.5], [0.0, 0.0, 0.0]])
    result = indices.ndmi(nir_narrow, swir1).values
    assert result[0] == pytest.approx(0.5)
    assert result[1] == pytest.approx(0.0)
    assert np.isnan(result[2]).all()


def test_ndvi_masks_out_of_range_pixel_to_nan():
    # Real BOA reflectance can legitimately go slightly negative at
    # dark-target/shadow pixels (T-038 live pilot, PROGRESS.md OBS-018) --
    # (a-b)/(a+b) can then exceed [-1,1] for a real, uncorrupted scene.
    # The out-of-range pixel is masked (undefined ratio), not raised on --
    # a whole real scene must not be quarantined over this.
    nir = _b([[-2.0, 0.5], [0.5, 0.5]])
    red = _b([[1.0, 0.5], [0.5, 0.5]])
    result = indices.ndvi(nir, red).values
    assert np.isnan(result[0, 0])  # the out-of-range pixel
    assert result[0, 1] == pytest.approx(0.0)  # unaffected pixels pass through


def test_ndwi_masks_out_of_range_pixel_to_nan():
    green = _b([[-2.0, 0.5], [0.5, 0.5]])
    nir_narrow = _b([[1.0, 0.5], [0.5, 0.5]])
    result = indices.ndwi(green, nir_narrow).values
    assert np.isnan(result[0, 0])
    assert result[0, 1] == pytest.approx(0.0)


def test_unranged_index_no_raise_on_extreme_value():
    # cire has no enforced valid_range (documented, sourced decision) -- a
    # near-zero (not exactly zero) denominator produces a large finite
    # value, not a raise and not a silent clamp.
    re3 = _b([[1.0]])
    re1 = _b([[1e-6]])
    result = indices.cire(re3, re1).values
    assert np.isfinite(result).all()
    assert result[0, 0] > 1000.0


def test_index_registry_matches_functions():
    for name, spec in indices.INDEX_REGISTRY.items():
        fn = getattr(indices, name)
        n_params = len(inspect.signature(fn).parameters)
        assert n_params == len(spec.bands), f"{name}: {n_params} params vs {len(spec.bands)} bands"
