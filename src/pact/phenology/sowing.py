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
            `time` dim with datetime coordinates covering the season
            `fit.t`'s day-of-year values were computed over.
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
        MissingDataError: green-up's day-of-year matches no date in `gdd`'s
            time index (`reason_code="greenup_date_not_in_gdd_index"`), or
            there isn't enough pre-green-up history in `gdd` to reach the
            emergence requirement (`reason_code="insufficient_gdd_lead_time"`).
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

    greenup_doy = round(fit.params.s)
    doy = gdd["time"].dt.dayofyear
    matches = np.flatnonzero(doy.values == greenup_doy)
    if matches.size == 0:
        raise MissingDataError(
            f"estimate_sowing_date: greenup day-of-year={greenup_doy} matches no date in "
            f"gdd's time index ({gdd['time'].min().item()}..{gdd['time'].max().item()}).",
            stage=_STAGE,
            reason_code="greenup_date_not_in_gdd_index",
        )
    greenup_idx = int(matches[0])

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
