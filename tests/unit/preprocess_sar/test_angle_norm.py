"""Unit tests for `pact.preprocess_sar.angle_norm` — T-029.

No test touches the network (ADR-0024): all fixtures are small, synthetic
`xr.DataArray` objects built inline.
"""

from __future__ import annotations

import numpy as np
import pytest
import xarray as xr

from pact.core.constants import INCIDENCE_ANGLE_EXPONENT, REF_INCIDENCE_ANGLE_DEG
from pact.preprocess_sar import angle_norm


def _grid(value: float) -> xr.DataArray:
    return xr.DataArray(np.full((2, 3), value, dtype=np.float64), dims=("line", "pixel"))


def test_identity_at_reference_angle() -> None:
    gamma0_db = _grid(-15.0)
    theta = _grid(REF_INCIDENCE_ANGLE_DEG)

    result = angle_norm.normalize_incidence_angle(
        gamma0_db, theta, REF_INCIDENCE_ANGLE_DEG, INCIDENCE_ANGLE_EXPONENT
    )

    xr.testing.assert_allclose(result, gamma0_db)


def test_hand_computed_off_reference() -> None:
    # ref=45deg, theta=30deg, n=2 -> 10*2*log10(cos45/cos30)
    gamma0_db = _grid(-15.0)
    theta = _grid(30.0)
    expected = -15.0 + 20.0 * np.log10(np.cos(np.deg2rad(45.0)) / np.cos(np.deg2rad(30.0)))

    result = angle_norm.normalize_incidence_angle(gamma0_db, theta, ref_theta=45.0, n=2.0)

    assert result.values == pytest.approx(expected, abs=1e-9)


def test_theta_below_reference_decreases_gamma0() -> None:
    # cos(theta) > cos(ref_theta) when theta < ref_theta, so the correction
    # ratio cos(ref_theta)/cos(theta) < 1 -> log10 negative -> gamma0 moves
    # down toward the (larger-angle, lower-backscatter) reference.
    gamma0_db = _grid(-15.0)
    theta = _grid(30.0)

    result = angle_norm.normalize_incidence_angle(gamma0_db, theta, ref_theta=45.0, n=2.0)

    assert float(result.values[0, 0]) < -15.0
