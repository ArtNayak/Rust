"""Sowing-date back-projection from green-up — M09, T-047.

ADR-0007: sowing date is estimated by fitting a double-logistic curve to the
optical NDVI/EVI2 series (T-046's `curvefit.py`), extracting green-up, and
back-projecting via an emergence GDD requirement. An uncertainty in days is
returned and carried forward.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
import xarray as xr
from omegaconf import DictConfig

from pact.core.exceptions import MissingDataError, PactError
from pact.phenology.curvefit import CurveFit

_STAGE = "phenology"


def estimate_sowing_date(fit: CurveFit, gdd: xr.DataArray, cfg: DictConfig) -> tuple[date, float]:
    """Back-project a sowing date from a fit's green-up point.

    Walks backward, day by day, from the green-up date through `gdd`'s daily
    values, accumulating until the running sum reaches
    `cfg.phenology.emergence_gdd_requirement` (ADR-0007 / Q16). That
    crossing day is the estimated sowing date.

    Args:
        fit: A `CurveFit` from `curvefit.fit_double_logistic`. Must be
            `quality_ok` — back-projecting from a rejected fit's green-up
            point is not meaningful (ADR-0025); routing a rejected fit to
            the SAR/district-modal fallback is the caller's job (T-049).
        gdd: Daily GDD (e.g. `meteo.gdd.daily_gdd`'s output), indexed by a
            `time` dim with datetime coordinates. **`fit.t` must be days
            since `gdd`'s first date** — a monotonic within-season axis, so
            `fit.params.s` (green-up) is a direct integer offset into `gdd`.
            (A day-of-year axis wraps at the Dec→Jan Rabi boundary and makes
            the double-logistic fit meaningless — T-113.)
        cfg: Composed config; reads `cfg.phenology.emergence_gdd_requirement`
            (default `core.constants.GDD_EMERGENCE_REQUIREMENT_C`).

    Returns:
        `(sowing_date, uncertainty_days)`. `uncertainty_days` is `fit.
        s_stderr` — the green-up fit's own parameter standard error. To
        first order, a shift in the fitted green-up date shifts the
        back-projected sowing date by the same amount, since the GDD
        trajectory is locally similar across the few weeks between sowing
        and green-up. Genuinely per-fit, never a fixed constant.

    Raises:
        PactError: `fit.quality_ok` is False
            (`reason_code="fit_quality_gate_failed"`), or `fit.s_stderr`
            isn't finite (`reason_code="uncertainty_not_estimable"`) —
            better to fail than fabricate an uncertainty.
        MissingDataError: green-up's offset falls outside `gdd`'s range
            (`reason_code="greenup_index_out_of_gdd_range"`), or there isn't
            enough pre-green-up history in `gdd` to reach the emergence
            requirement (`reason_code="insufficient_gdd_lead_time"`).
    """
    if not fit.quality_ok:
        raise PactError(
            f"estimate_sowing_date: fit rejected by quality gate ({fit.quality_reason}).",
            stage=_STAGE,
            reason_code="fit_quality_gate_failed",
        )
    if not math.isfinite(fit.s_stderr):
        raise PactError(
            "estimate_sowing_date: fit.s_stderr is not finite -- covariance not estimable.",
            stage=_STAGE,
            reason_code="uncertainty_not_estimable",
        )

    # fit.t is days since gdd's first date, so params.s is a direct offset.
    greenup_idx = round(fit.params.s)
    if not 0 <= greenup_idx < gdd.sizes["time"]:
        raise MissingDataError(
            f"estimate_sowing_date: green-up offset {greenup_idx} d is outside gdd's "
            f"0..{gdd.sizes['time'] - 1} d range.",
            stage=_STAGE,
            reason_code="greenup_index_out_of_gdd_range",
        )

    # gdd values are always >= 0 (daily_gdd's own clip), so the first index
    # where the reversed cumulative sum clears the requirement is the
    # crossing point walking backward from green-up.
    emergence_requirement = float(cfg.phenology.emergence_gdd_requirement)
    pre_greenup = gdd.values[:greenup_idx]
    rev_cum = np.cumsum(pre_greenup[::-1])
    if rev_cum.size == 0 or rev_cum[-1] < emergence_requirement:
        raise MissingDataError(
            "estimate_sowing_date: insufficient pre-greenup GDD history in `gdd` to reach "
            f"emergence_gdd_requirement={emergence_requirement} "
            f"(available: {float(rev_cum[-1]) if rev_cum.size else 0.0}).",
            stage=_STAGE,
            reason_code="insufficient_gdd_lead_time",
        )
    idx_from_end = int(np.argmax(rev_cum >= emergence_requirement))
    sowing_idx = greenup_idx - 1 - idx_from_end

    sowing_date = pd.Timestamp(gdd["time"].values[sowing_idx]).date()
    return sowing_date, float(fit.s_stderr)
