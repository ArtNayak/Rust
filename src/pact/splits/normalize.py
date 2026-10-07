"""Per-fold feature-normalization statistics — M12, T-115, ADR-0018 control 6.

ADR-0018 control 6: "feature normalization statistics computed on the train
fold only". `fit_normalizer` restricts `obs` to `fold.train_parcel_ids`
**before** it computes anything — same discipline as
`references.build_neighbourhoods`. The result is a `Normalizer` (contract
C-16), consumed by `datasets.tokenize_parcel` (T-057) and, per ADR-0017, as
the reconstruction target of structured MAE pretraining.

Only the continuous-magnitude feature columns are normalized. Excluded, by
category (see `docs/02-MODULES.md` M12 "Column scope"):

  * `tau_gdd` / `days_since_sowing` — positional / inspection-only; τ drives
    the Fourier positional encoding and the GDD-equivalent attention windows
    (lever L2) and must stay in physical GDD units.
  * `pass_direction_code`, `relative_orbit` — nominal codes, not magnitudes.
  * `layover_shadow_frac`, `valid_pixel_frac` — already [0, 1] by definition.
  * `peer_resid_*`, `self_resid_*` — already per-fold and already relative
    (ADR-0013); the residual's zero point is load-bearing and re-centering
    would move it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from pact.core.exceptions import MissingDataError, PactError
from pact.core.logging import get_logger
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.regimes import _frame_hash

_LOGGER = get_logger(__name__)

if TYPE_CHECKING:
    from pathlib import Path

    from omegaconf import DictConfig

    from pact.core.paths import Paths
    from pact.splits.regimes import Fold

_STAGE = "splits"

# --- column scope (frozen 2026-09-07, operator-approved) --------------

NORMALIZE_EXCLUDED: frozenset[str] = frozenset(
    {
        "tau_gdd",
        "days_since_sowing",
        "pass_direction_code",
        "relative_orbit",
        "layover_shadow_frac",
        "valid_pixel_frac",
        "peer_resid_gamma0_vv_db",
        "peer_resid_gamma0_vh_db",
        "peer_resid_ndvi",
        "peer_resid_ndre",
        "self_resid_ndvi",
    }
)

NORMALIZED_FEATURES: dict[str, tuple[str, ...]] = {
    "sar": tuple(c for c in SAR_FEATURES if c not in NORMALIZE_EXCLUDED),
    "opt": tuple(c for c in OPT_FEATURES if c not in NORMALIZE_EXCLUDED),
    "met": tuple(c for c in MET_FEATURES if c not in NORMALIZE_EXCLUDED),
}

_FEATURE_COLS: frozenset[str] = frozenset((*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES))
_COVERED: frozenset[str] = frozenset(c for cols in NORMALIZED_FEATURES.values() for c in cols)

# The partition invariant, asserted at import so it cannot drift from schema.py.
assert _COVERED.isdisjoint(NORMALIZE_EXCLUDED)
assert _COVERED | (NORMALIZE_EXCLUDED & _FEATURE_COLS) == _FEATURE_COLS
assert not any(c.startswith(("peer_resid_", "self_resid_")) for c in _COVERED)
assert "tau_gdd" in NORMALIZE_EXCLUDED and "tau_gdd" not in _COVERED

_METHODS = ("robust", "zscore")


# --- artifact --------------------------------------------------------


@dataclass(frozen=True)
class Normalizer:
    """Per-(regime, fold) feature-normalization statistics — contract C-16.

    `center` and `scale` are keyed by exactly the covered columns
    (`NORMALIZED_FEATURES` flattened). Every `scale` value is strictly
    positive — a zero-spread train column raises at fit time, it is never
    stored. `apply_normalizer` computes ``(x - center) / scale`` per column.

    `passthrough_cols` names covered columns that had no usable train
    spread (all-NaN or constant) and were stored as an identity transform
    (`center=0.0`, `scale=1.0`) rather than raising. Only possible when
    `cfg.splits.normalize.allow_degenerate_passthrough` is set — a
    provisional-store escape hatch (e.g. a GEE pilot where `dpsvi` is not
    computed); empty on a production fit.
    """

    regime: str
    fold_id: int
    method: str  # "robust" (median / IQR) | "zscore" (mean / std, ddof=0)
    center: dict[str, float]
    scale: dict[str, float]
    n_train_rows: int
    data_hash: str
    passthrough_cols: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Normalizer:
        return cls(
            regime=str(d["regime"]),
            fold_id=int(d["fold_id"]),
            method=str(d["method"]),
            center={str(k): float(v) for k, v in d["center"].items()},
            scale={str(k): float(v) for k, v in d["scale"].items()},
            n_train_rows=int(d["n_train_rows"]),
            data_hash=str(d["data_hash"]),
            passthrough_cols=tuple(str(c) for c in d.get("passthrough_cols", ())),
        )


# --- fit / apply -----------------------------------------------------


def fit_normalizer(
    obs: pd.DataFrame, fold: Fold, cfg: DictConfig, bags: pd.DataFrame
) -> Normalizer:
    """Fit the fold's feature normalizer on **train-fold parcels only**.

    `met` observations carry a synthetic per-`(district, season)` parcel id
    (C-05: `f"{district}__district_met"`) that never appears in any fold's
    `train_parcel_ids` — a plain `parcel_id.isin(...)` filter silently
    excludes every met row from every fold's training statistics (T-123,
    found 2026-10-06; same root-cause class as OBS-039). Met rows are
    therefore matched separately, by `(district, season)` membership in the
    fold's **train-exclusive** cells: a cell counted only if it belongs to a
    train bag and to no val/test bag. `fold.train_districts`/`train_seasons`
    (regime-wide unions) are deliberately not used for this — R2/R4 make
    train/test districts and seasons disjoint by construction, but R1
    (random) and R3 (leave-one-season-out) can legitimately split the same
    `(district, season)` cell across train and test bags; only the exact
    per-bag cell difference is leakage-safe for all four regimes uniformly.

    Args:
        obs: C-05 `ParcelObservation` rows (any districts/seasons). Needs
            `parcel_id`, `obs_id`, `modality`, `district`, `season`, and the
            covered feature columns.
        fold: The fold whose `train_parcel_ids` bound the training slice.
        cfg: Composed config. Reads `cfg.splits.normalize.method`
            (`"robust"` default | `"zscore"`).
        bags: C-02 `Bag` frame indexed by `bag_id`, carrying `district`/
            `season` — used only to compute the train-exclusive met cells
            above; required so the met fix can never be silently skipped by
            a caller forgetting to pass it (R7).

    Returns:
        A `Normalizer` (C-16) — `center` / `scale` keyed by every covered
        column, every `scale` > 0.

    Raises:
        MissingDataError: no `obs` row belongs to a train-fold parcel
            (`reason_code="empty_train_obs"`), or a covered column has zero
            non-NaN train values (`reason_code="no_train_data_for_column"`).
        PactError: `cfg.splits.normalize.method` is not `robust`/`zscore`
            (`reason_code="unknown_normalize_method"`); a covered column has
            zero spread across the train slice
            (`reason_code="zero_variance_column"`).
    """
    norm_cfg = cfg.splits.get("normalize", {})
    method = str(norm_cfg.get("method", "robust"))
    if method not in _METHODS:
        raise PactError(
            f"fit_normalizer: unknown method {method!r}, expected one of {_METHODS}.",
            stage=_STAGE,
            reason_code="unknown_normalize_method",
        )
    allow_passthrough = bool(norm_cfg.get("allow_degenerate_passthrough", False))
    passthrough: list[str] = []

    own_parcel = obs["parcel_id"].isin(set(fold.train_parcel_ids))
    own_train_met = pd.Series(False, index=obs.index)
    if "bag_id" in bags.columns:  # `06_build_splits` hands over a default-indexed C-02 frame
        bags = bags.set_index("bag_id")
    if {"modality", "district", "season"}.issubset(obs.columns):
        held_out_ids = [*fold.val_bag_ids, *fold.test_bag_ids]
        held_out_cells = {
            (d, s)
            for d, s in bags.loc[held_out_ids, ["district", "season"]].itertuples(index=False)
        }
        train_cells = {
            (d, s)
            for d, s in bags.loc[list(fold.train_bag_ids), ["district", "season"]].itertuples(
                index=False
            )
        }
        train_met_cells = train_cells - held_out_cells
        if train_met_cells:
            cell_idx = pd.MultiIndex.from_arrays([obs["district"], obs["season"]])
            own_train_met = (obs["modality"] == "met") & cell_idx.isin(train_met_cells)

    train = obs[own_parcel | own_train_met]
    if train.empty:
        raise MissingDataError(
            f"fit_normalizer: no observations for any train parcel of "
            f"{fold.regime} fold {fold.fold_id}.",
            stage=_STAGE,
            reason_code="empty_train_obs",
        )

    center: dict[str, float] = {}
    scale: dict[str, float] = {}
    for col in sorted(_COVERED):
        vals = pd.to_numeric(train[col], errors="coerce").dropna().to_numpy(dtype=float)
        degenerate = None
        if vals.size == 0:
            degenerate = "no non-NaN value"
        if method == "robust":
            p25, p50, p75 = (
                np.percentile(vals, [25.0, 50.0, 75.0]) if vals.size else (0.0, 0.0, 0.0)
            )
            c, s = float(p50), float(p75 - p25)
        else:  # zscore
            c, s = (float(np.mean(vals)), float(np.std(vals))) if vals.size else (0.0, 0.0)
        if degenerate is None and s <= 0.0:
            degenerate = f"zero spread ({method}, n={vals.size})"
        if degenerate is not None:
            if not allow_passthrough:
                exc = MissingDataError if vals.size == 0 else PactError
                rc = "no_train_data_for_column" if vals.size == 0 else "zero_variance_column"
                raise exc(
                    f"fit_normalizer: covered column {col!r} has {degenerate} across "
                    f"{fold.regime} fold {fold.fold_id}'s train slice — a constant/absent "
                    f"training feature is a real data problem.",
                    stage=_STAGE,
                    reason_code=rc,
                )
            _LOGGER.warning(
                "fit_normalizer: %s fold %d — covered column %r has %s; storing an "
                "identity transform (allow_degenerate_passthrough).",
                fold.regime,
                fold.fold_id,
                col,
                degenerate,
            )
            c, s = 0.0, 1.0
            passthrough.append(col)
        center[col], scale[col] = c, s

    return Normalizer(
        regime=fold.regime,
        fold_id=fold.fold_id,
        method=method,
        center=center,
        scale=scale,
        n_train_rows=len(train),
        data_hash=_frame_hash(train, key="obs_id"),
        passthrough_cols=tuple(passthrough),
    )


def apply_normalizer(obs: pd.DataFrame, norm: Normalizer) -> pd.DataFrame:
    """Return a copy of `obs` with every covered column centred and scaled.

    ``(obs[col] - center[col]) / scale[col]`` for each covered column
    present in the frame. Excluded columns, key/metadata columns, and τ pass
    through byte-identical. NaN in → NaN out — never imputed (R7).
    """
    out = obs.copy()
    for col in _COVERED:
        if col in out.columns:
            out[col] = (out[col] - norm.center[col]) / norm.scale[col]
    return out


# --- JSON I/O (contract C-16) ---------------------------------------


def write_normalizer(norm: Normalizer, paths: Paths) -> Path:
    """Write `normalizer.json` to `splits/{regime}/fold_{k}/` (C-16).

    Returns the path written. The fold directory is created if absent.
    """
    import json

    fold_dir = paths.processed / "splits" / norm.regime / f"fold_{norm.fold_id}"
    fold_dir.mkdir(parents=True, exist_ok=True)
    p = fold_dir / "normalizer.json"
    p.write_text(json.dumps(norm.to_dict(), indent=2, sort_keys=True))
    return p


def load_normalizer(regime: str, fold_id: int, paths: Paths) -> Normalizer:
    """Load `normalizer.json` for one (regime, fold)."""
    import json

    p = paths.processed / "splits" / str(regime) / f"fold_{fold_id}" / "normalizer.json"
    return Normalizer.from_dict(json.loads(p.read_text()))
