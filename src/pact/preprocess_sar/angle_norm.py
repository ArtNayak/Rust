"""Incidence-angle normalization — M04, ADR-0004, T-029.

Last step of the fixed SAR chain (ADR-0004): ... → dB conversion →
incidence-angle normalization by cosine-power correction to a reference
angle. Guards against incidence angle (which correlates with relative
orbit, which can correlate with sampling design) becoming a shortcut
feature — see ADR-0004's "Alternatives rejected" and SC4 in
`docs/adr/04-experiment.md`.

**Formula.** γ⁰ is already in dB (T-028's `terrain_flatten`), so the
standard linear-domain cosine-power correction
`gamma0_lin_norm = gamma0_lin * (cos(ref_theta) / cos(theta)) ** n`
becomes an additive dB term:

    gamma0_norm_db = gamma0_db + 10 * n * log10(cos(ref_theta) / cos(theta))

At `theta == ref_theta` the correction is `10*n*log10(1) == 0` — identity,
per ADR-0004's own verification line and this task's DoD.

`theta` is the **local** incidence angle (θ_lia, T-028's
`_local_incidence_geometry`, not the ellipsoidal θ_i) — this function takes
it as an explicit, undiscarded input; the caller (T-030) is responsible for
also writing it to the SAR feature store's `local_incidence_angle_deg`
column (`docs/05-DATA-CONTRACTS.md`).

`ref_theta`/`n` are caller-supplied (not read from `core.constants`
internally) so this stays a pure, directly testable transform — same
convention as `terrain.py`'s functions. `core.REF_INCIDENCE_ANGLE_DEG`/
`INCIDENCE_ANGLE_EXPONENT` hold the Q17-sourced defaults callers should pass.
"""

from __future__ import annotations

import numpy as np
import xarray as xr


def normalize_incidence_angle(
    gamma0_db: xr.DataArray, theta: xr.DataArray, ref_theta: float, n: float
) -> xr.DataArray:
    """Cosine-power correction of γ⁰ (dB) to a reference incidence angle.

    Args:
        gamma0_db: γ⁰, dB (e.g. `terrain.terrain_flatten`'s output).
        theta: Local incidence angle, degrees, same shape as `gamma0_db`.
        ref_theta: Reference incidence angle, degrees (Q17 default:
            `core.constants.REF_INCIDENCE_ANGLE_DEG`, 38°).
        n: Cosine exponent (Q17 default: `core.constants
            .INCIDENCE_ANGLE_EXPONENT`, 2.0).

    Returns:
        γ⁰, dB, normalized to `ref_theta`. Identity when `theta == ref_theta`.
    """
    ref_rad = np.deg2rad(ref_theta)
    theta_rad = np.deg2rad(theta)
    correction_db = 10.0 * n * np.log10(np.cos(ref_rad) / np.cos(theta_rad))
    return gamma0_db + correction_db
