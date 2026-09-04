"""Double-logistic phenology curve fitting and phenophase extraction — M09, T-046.

ADR-0007: sowing-date estimation (T-047) starts from the green-up point of a
double-logistic fit to the Sentinel-2 NDVI/EVI2 series. ADR-0025 step 1 of the
fallback ladder: **bad fits are rejected, not accepted** — `fit_double_logistic`
carries an explicit fit-quality gate (R², parameter plausibility), and
`extract_phenophases` refuses to extract from a fit that failed it. Whether a
rejected fit falls through to the SAR/district-modal fallback steps is
`fallback.anchor_with_fallback`'s job (T-049), not this module's.

Curve form (Zhang et al. 2003 / Beck et al. 2006 double-logistic):

    f(t) = vb + va * (sigmoid(m_s*(t-s)) - sigmoid(m_a*(t-a)))

`vb` is the base (pre-green-up / post-senescence) value, `va` the plateau
amplitude, `s`/`a` the green-up/senescence inflection times (same units as
the caller's `t` — typically day-of-year), `m_s`/`m_a` the transition rates.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import scipy.optimize
from omegaconf import DictConfig

from pact.core.exceptions import PactError

_STAGE = "phenology"


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _double_logistic(
    t: np.ndarray, vb: float, va: float, s: float, m_s: float, a: float, m_a: float
) -> np.ndarray:
    return vb + va * (_sigmoid(m_s * (t - s)) - _sigmoid(m_a * (t - a)))


@dataclass(frozen=True)
class DoubleLogisticParams:
    """Fitted double-logistic parameters. `s`/`a` in the same units as `t`."""

    vb: float
    va: float
    s: float
    m_s: float
    a: float
    m_a: float


@dataclass(frozen=True, eq=False)
class CurveFit:
    """Result of `fit_double_logistic`.

    Args:
        params: Fitted `DoubleLogisticParams`.
        t: Input time coordinate, as given to `fit_double_logistic`.
        ndvi: Input vegetation-index series, as given to `fit_double_logistic`.
        r2: Coefficient of determination of the fit against `ndvi`.
        quality_ok: Fit-quality gate result — False means the fit must not be
            used (ADR-0025: "bad fits are rejected, not accepted").
        quality_reason: Why the gate failed, or None if `quality_ok`.
        s_stderr: Standard error of the green-up parameter `s`, from
            `scipy.optimize.curve_fit`'s covariance matrix (`NaN` when the
            optimizer didn't converge). T-047's real per-fit sowing-date
            uncertainty source — not fabricated separately.
    """

    params: DoubleLogisticParams
    t: np.ndarray
    ndvi: np.ndarray
    r2: float
    quality_ok: bool
    quality_reason: str | None
    s_stderr: float = float("nan")


@dataclass(frozen=True)
class Phenophases:
    """Growth-stage timings, same time units as the `CurveFit.t` they came from."""

    greenup: float
    peak: float
    senescence: float


def fit_double_logistic(t: np.ndarray, ndvi: np.ndarray, cfg: DictConfig) -> CurveFit:
    """Fit a double-logistic curve to a vegetation-index time series.

    Args:
        t: Time coordinate (e.g. day-of-year), shape (n,), strictly increasing
            not required but at least two distinct values needed.
        ndvi: Vegetation-index value (NDVI or EVI2, unitless) at each `t`,
            shape (n,).
        cfg: Composed config; reads `cfg.phenology.min_r2` for the
            fit-quality gate (ADR-0025).

    Returns:
        `CurveFit`. `quality_ok is False` (never an exception) when the
        optimizer fails to converge, the series is degenerate (constant), or
        the fit-quality gate rejects the result — the caller (T-049's
        `anchor_with_fallback`) always gets a `CurveFit` back to route on.

    Raises:
        PactError: `t`/`ndvi` have fewer than 2 points or mismatched shape
            (`reason_code="insufficient_observations"`) — not a fit-quality
            question, a precondition the caller must not silently paper over.
    """
    t = np.asarray(t, dtype=np.float64)
    ndvi = np.asarray(ndvi, dtype=np.float64)
    if t.shape != ndvi.shape or t.shape[0] < 2:
        raise PactError(
            "fit_double_logistic: t and ndvi need matching shape with >=2 points, "
            f"got t.shape={t.shape}, ndvi.shape={ndvi.shape}.",
            stage=_STAGE,
            reason_code="insufficient_observations",
        )

    t_range = float(t.max() - t.min())
    ndvi_lo, ndvi_hi = float(np.percentile(ndvi, 5)), float(np.percentile(ndvi, 95))
    amplitude = max(ndvi_hi - ndvi_lo, 1e-3)
    # Optimizer bootstrapping only (not a scientific constant): a plausible
    # green-up/senescence split at 30%/70% of the observed time span, and a
    # rate implying a ~10%-of-range 10-90% transition width.
    p0 = [
        ndvi_lo,
        amplitude,
        t.min() + 0.3 * t_range,
        4.394 / max(0.1 * t_range, 1e-3),
        t.min() + 0.7 * t_range,
        4.394 / max(0.1 * t_range, 1e-3),
    ]
    pad = max(0.5 * t_range, 1.0)
    lower = [ndvi_lo - amplitude, 1e-6, t.min() - pad, 1e-6, t.min() - pad, 1e-6]
    upper = [ndvi_hi + amplitude, 3 * amplitude, t.max() + pad, 1e3, t.max() + pad, 1e3]

    ss_tot = float(np.sum((ndvi - ndvi.mean()) ** 2))
    try:
        if ss_tot <= 0:
            raise RuntimeError("degenerate series: ndvi is constant")
        popt, pcov = scipy.optimize.curve_fit(
            _double_logistic, t, ndvi, p0=p0, bounds=(lower, upper), maxfev=10_000
        )
    except (RuntimeError, ValueError) as exc:
        params = DoubleLogisticParams(*p0)
        return CurveFit(
            params=params,
            t=t,
            ndvi=ndvi,
            r2=0.0,
            quality_ok=False,
            quality_reason=f"fit_did_not_converge: {exc}",
        )

    params = DoubleLogisticParams(*(float(v) for v in popt))
    residuals = ndvi - _double_logistic(t, *popt)
    r2 = 1.0 - float(np.sum(residuals**2)) / ss_tot
    # index 2 = `s` (green-up), matching DoubleLogisticParams field order.
    s_var = float(pcov[2, 2])
    s_stderr = float(np.sqrt(s_var)) if np.isfinite(s_var) and s_var >= 0 else float("nan")

    min_r2 = float(cfg.phenology.min_r2)
    if r2 < min_r2:
        quality_ok, reason = False, f"r2={r2:.3f} below min_r2={min_r2}"
    elif params.m_s <= 0 or params.m_a <= 0:
        quality_ok, reason = False, "non-positive transition rate"
    elif params.s >= params.a:
        quality_ok, reason = False, "greenup not before senescence (s >= a)"
    elif params.va <= 0:
        quality_ok, reason = False, "non-positive amplitude"
    else:
        quality_ok, reason = True, None

    return CurveFit(
        params=params,
        t=t,
        ndvi=ndvi,
        r2=r2,
        quality_ok=quality_ok,
        quality_reason=reason,
        s_stderr=s_stderr,
    )


def extract_phenophases(fit: CurveFit) -> Phenophases:
    """Green-up / peak / senescence timings from a fitted curve.

    `greenup`/`senescence` are the fitted inflection points; `peak` is the
    time of maximum fitted value (not just the S/A midpoint — asymmetric
    rates can shift the true peak), found on a 1000-point grid over the
    input `t` span.

    Raises:
        PactError: `fit.quality_ok` is False (`reason_code="fit_quality_gate_failed"`)
            — ADR-0025: bad fits are never accepted, extracted, or pooled.
    """
    if not fit.quality_ok:
        raise PactError(
            f"extract_phenophases: fit rejected by quality gate ({fit.quality_reason}).",
            stage=_STAGE,
            reason_code="fit_quality_gate_failed",
        )
    grid = np.linspace(fit.t.min(), fit.t.max(), 1000)
    values = _double_logistic(
        grid,
        fit.params.vb,
        fit.params.va,
        fit.params.s,
        fit.params.m_s,
        fit.params.a,
        fit.params.m_a,
    )
    peak = float(grid[int(np.argmax(values))])
    return Phenophases(greenup=fit.params.s, peak=peak, senescence=fit.params.a)
