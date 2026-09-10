"""Phenology fallback ladder — M09, T-049, ADR-0025.

Sowing-date anchoring depends on a good optical fit (ADR-0007), which
cloud-gapped parcels don't have. ADR-0025's three-step ladder: optical fit
(T-046/T-047) -> SAR fit (VH rises with canopy development) -> district
modal sowing. Each step's `QualityFlag` is fed to the model as an input
feature (C-05 `quality_flag` / C-06 `anchor_quality`) rather than silently
pooling fallback-anchored parcels with clean ones.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import xarray as xr
from omegaconf import DictConfig

from pact.core.exceptions import MissingDataError, PactError
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.core.types import QualityFlag
from pact.phenology.curvefit import CurveFit, fit_double_logistic
from pact.phenology.sowing import estimate_sowing_date

_STAGE = "phenology"
_LOGGER = get_logger(__name__)


def sar_phenology(vh_series: pd.DataFrame, gdd: xr.DataArray, cfg: DictConfig) -> CurveFit | None:
    """Fallback step 2: fit phenology from SAR VH backscatter.

    VH rises with canopy development (ADR-0025), so the same double-logistic
    form used for optical NDVI (`curvefit.fit_double_logistic`, R2 — not
    reimplemented) is fit against `vh_series`'s `gamma0_vh_db` column.

    Args:
        vh_series: SAR observations with `acquisition_time` (datetime) and
            `gamma0_vh_db` (float, C-05 convention) columns.
        gdd: The district-season daily GDD series — its first date is the
            time origin, so the fit's axis is days-since-that (monotonic,
            no Rabi year-wrap; matches `sowing.estimate_sowing_date`).
        cfg: Composed config; reads `cfg.phenology.min_r2` (same fit-quality
            gate as the optical step).

    Returns:
        A `quality_ok` `CurveFit`, or `None` if there are too few
        observations or the fit-quality gate rejects it — never raises, so
        the ladder can always fall through to the next step.
    """
    origin = pd.Timestamp(gdd["time"].values[0]).normalize()
    acq = pd.DatetimeIndex(vh_series["acquisition_time"]).tz_localize(None).normalize()
    t = (acq - origin).days.to_numpy(dtype=np.float64)
    vh = vh_series["gamma0_vh_db"].to_numpy(dtype=np.float64)
    try:
        fit = fit_double_logistic(t, vh, cfg)
    except PactError:
        return None
    return fit if fit.quality_ok else None


def sowing_date_plausible(sowing: date | str | pd.Timestamp, season: int, cfg: DictConfig) -> bool:
    """Whether `sowing` falls inside the agronomic Rabi sowing window (ADR-0025, T-114).

    The fit-quality gate (`curvefit.fit_double_logistic`) checks the *shape*
    parameters (R², `m_s>0`, `m_a>0`, `s<a`, `va>0`) but not the calendar date
    the fit implies. A structurally-valid double-logistic whose back-projected
    sowing date lands in, say, March is an agronomically impossible mis-fit —
    `anchor_with_fallback` routes it to the next rung instead of recording it
    as CLEAN, and `district_modal_sowing` drops it from the modal pool.

    Args:
        sowing: The candidate sowing date (`date`, `datetime`, `pd.Timestamp`
            or anything `pd.Timestamp` accepts).
        season: Rabi season start year (C-01/C-06 `season`).
        cfg: Composed config; reads `cfg.phenology.sowing_window` as
            `{start: "MM-DD", end: "MM-DD"}`. `start` is in the `season`
            calendar year; `end` is in `season` if its month is not before
            `start`'s, else `season + 1` (the Rabi window straddles new year).

    Returns:
        `True` if `cfg.phenology.sowing_window` is unset (gate disabled) or
        `start <= sowing <= end`, else `False`.
    """
    win = cfg.phenology.get("sowing_window") if "phenology" in cfg else None
    if win is None:
        return True
    d = pd.Timestamp(sowing).date()
    sm, sd = (int(x) for x in str(win["start"]).split("-"))
    em, ed = (int(x) for x in str(win["end"]).split("-"))
    lo = date(season, sm, sd)
    hi = date(season if em >= sm else season + 1, em, ed)
    return lo <= d <= hi


def district_modal_sowing(
    district: str,
    season: int,
    cfg: DictConfig,
    *,
    parcels: pd.DataFrame | None = None,
    train_parcel_ids: set[str] | None = None,
    region_groups: dict[str, str] | None = None,
) -> date:
    """Fallback step 3: district-season modal sowing date.

    The mode of already-anchored `sowing_date_est` for the same district and
    season, excluding rows anchored by this same fallback step (no
    modal-of-modal circularity) and any implausible mis-fit (T-114), ties
    broken by the earliest date.

    Args:
        district: District name, matching C-06's `district` column.
        season: Season year, matching C-06's `season` column.
        cfg: Composed config.
        parcels: The anchored parcel frame to read from (columns `parcel_id`,
            `district`, `season`, `sowing_date_est`, `anchor_method`). When
            `None`, the C-06 `parcels.parquet` artifact is read.
        train_parcel_ids: **LEAKAGE-CRITICAL (ADR-0025 2nd amendment, T-120).**
            When given, the modal pool is restricted to parcels in this set —
            the per-fold caller passes `fold.train_parcel_ids` so a held-out
            parcel's direct fit never enters a train parcel's modal anchor.
        region_groups: `district -> agroecological group`. When a held-out
            `(district, season)` cell has **no** eligible train parcel (R2/R4
            hold the whole district out), the modal falls back to the mode
            across train parcels of the **same season** whose district shares
            `region_groups[district]` — a same-regime, train-only prior.
            Without `region_groups` the fallback is season-only (any district).

    Returns:
        The modal `sowing_date_est` (deterministic; earliest on a tie).

    Raises:
        MissingDataError: the artifact is missing, or no eligible anchor
            survives the cell → same-season-regime fallback → (nothing) —
            never fabricates a district default (R7). The per-fold caller
            catches this and marks the parcel `unanchored`.
    """
    if parcels is None:
        path = get_paths(cfg).processed / "parcels" / "parcels.parquet"
        if not path.exists():
            raise MissingDataError(
                f"district_modal_sowing: no parcels artifact at {path}.",
                stage=_STAGE,
                reason_code="parcels_artifact_missing",
            )
        want = ["district", "season", "sowing_date_est", "anchor_method"]
        if train_parcel_ids is not None:
            want = ["parcel_id", *want]
        parcels = pd.read_parquet(path, columns=want)

    pool = parcels[
        parcels["sowing_date_est"].notna()
        & (parcels["anchor_method"] != "district_modal")
        & (parcels["anchor_method"] != "unanchored")
    ]
    if train_parcel_ids is not None:
        pool = pool[pool["parcel_id"].isin(train_parcel_ids)]
    # agronomically-valid anchors only — a T-114 implausible mis-fit must not
    # drag the mode, and must not be re-derivable here.
    plausible = pool["sowing_date_est"].map(lambda d: sowing_date_plausible(d, season, cfg))
    pool = pool[plausible.to_numpy(dtype=bool)]

    cell = pool[(pool["district"] == district) & (pool["season"] == season)]
    if not cell.empty:
        return _mode_date(cell["sowing_date_est"])

    # Held-out cell (no eligible train parcel here): same-season, same
    # agroecological region, train-only.
    if region_groups is not None and district in region_groups:
        same_region = [d for d, g in region_groups.items() if g == region_groups[district]]
        fallback = pool[(pool["season"] == season) & pool["district"].isin(same_region)]
    else:
        fallback = pool[pool["season"] == season]
    if not fallback.empty:
        return _mode_date(fallback["sowing_date_est"])

    raise MissingDataError(
        f"district_modal_sowing: no plausibly-anchored train sowing date for "
        f"district={district!r}, season={season} (cell empty; same-season-regime "
        f"fallback empty).",
        stage=_STAGE,
        reason_code="no_anchored_parcels_in_district_season",
    )


def _mode_date(s: pd.Series) -> date:
    """Modal date of `s`, earliest on a tie (deterministic)."""
    result = s.mode().sort_values().iloc[0]
    return result if isinstance(result, date) else pd.Timestamp(result).date()


def anchor_with_fallback(
    t_ndvi: np.ndarray,
    ndvi: np.ndarray,
    gdd: xr.DataArray,
    vh_series: pd.DataFrame,
    district: str,
    season: int,
    cfg: DictConfig,
) -> tuple[date, float, QualityFlag]:
    """The three-step fallback ladder (ADR-0025), in order.

    `t_ndvi` (and, internally, the SAR axis) is **days since `gdd`'s first
    date** — a monotonic within-season axis. A day-of-year axis wraps at the
    Dec→Jan Rabi boundary, which makes every double-logistic fit fail the
    quality gate (T-113 — this was silently sending ~95% of real parcels to
    the district-modal rung).

    1. Optical fit (`curvefit.fit_double_logistic` + `sowing.estimate_sowing_date`
       on `t_ndvi`/`ndvi`) -> `QualityFlag.CLEAN`.
    2. SAR fit (`sar_phenology` + `estimate_sowing_date` on `vh_series`) ->
       `QualityFlag.PARTIAL`.
    3. District modal sowing (`district_modal_sowing`) -> `QualityFlag.FALLBACK`,
       with `uncertainty_days = nan` (not estimable at this tier — never
       fabricated, R7).

    Steps 1 and 2 additionally require the back-projected sowing date to fall
    inside `cfg.phenology.sowing_window` (`sowing_date_plausible`, T-114) — a
    structurally-valid fit that implies an agronomically impossible sowing
    date is a mis-fit and routes to the next rung, not recorded as CLEAN.

    A step's rejection (bad fit, insufficient GDD history, too few SAR
    observations) falls through to the next step rather than propagating —
    that is exactly the condition this ladder exists to route around.

    Returns:
        `(sowing_date, uncertainty_days, quality_flag)`. `quality_flag`'s
        int value is already C-05/C-06's own `quality_flag`/`anchor_quality`
        encoding (`core.types.QualityFlag`) — this is the DoD's "fed to the
        model as an input feature" value.
    """
    # A double-logistic has 6 free parameters; below a floor of real
    # acquisitions a "fit" is underdetermined and can pass the quality gate on
    # noise (e.g. a parcel whose optical series is gutted by cloud or a corrupt
    # tile). Skip straight to the SAR rung rather than trust it — never a
    # silent spurious CLEAN, never a silent drop (R7).
    min_obs = int(cfg.phenology.get("min_optical_obs_for_fit", 0))
    if np.asarray(ndvi).shape[0] >= min_obs:
        try:
            optical_fit = fit_double_logistic(t_ndvi, ndvi, cfg)
            if optical_fit.quality_ok:
                sowing_date, uncertainty = estimate_sowing_date(optical_fit, gdd, cfg)
                if sowing_date_plausible(sowing_date, season, cfg):
                    return sowing_date, uncertainty, QualityFlag.CLEAN
                _LOGGER.info(
                    "anchor: optical fit for %s/%s implies implausible sowing %s "
                    "(outside phenology.sowing_window) -- routing to SAR rung",
                    district,
                    season,
                    sowing_date,
                )
        except PactError:
            pass

    sar_fit = sar_phenology(vh_series, gdd, cfg)
    if sar_fit is not None:
        try:
            sowing_date, uncertainty = estimate_sowing_date(sar_fit, gdd, cfg)
            if sowing_date_plausible(sowing_date, season, cfg):
                return sowing_date, uncertainty, QualityFlag.PARTIAL
            _LOGGER.info(
                "anchor: SAR fit for %s/%s implies implausible sowing %s "
                "(outside phenology.sowing_window) -- routing to district-modal rung",
                district,
                season,
                sowing_date,
            )
        except PactError:
            pass

    sowing_date = district_modal_sowing(district, season, cfg)
    return sowing_date, float("nan"), QualityFlag.FALLBACK
