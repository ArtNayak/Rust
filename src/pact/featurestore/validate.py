"""Value-level validation for `ParcelObservation` — M08, contract C-05, T-045.

`schema.py`'s `PARCEL_OBS_SCHEMA` enforces types on write (T-044). This module
checks the invariants C-05 states *beyond* typing: dB ranges, reflectance
ranges, NaN permitted only where the contract allows (and only when flagged),
plus `modality` enum membership (explicitly deferred here by `schema.py`'s
docstring), `valid_pixel_frac` range, and `is_available == True`.

Not re-checked here: the frozen column set (`writer.write_parcel_obs` already
enforces it against the schema on every write) and "no interpolated row" /
"met rows are district-scale" (not observable from a DataFrame's values
alone).

NaN-permitted-by-modality is derived from C-05's prose ("residual columns,
`dpsvi`, and any index whose denominator was zero"): for `opt` rows this is
read as *all* 10 index columns, since any of them can hit a zero denominator.
Every permitted NaN must still carry `quality_flag > 0` — the schema has no
separate per-column flag column, so that is what C-05's "explicit per-column
flag" resolves to.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from pact.core.exceptions import DataContractViolation
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES

_STAGE = "featurestore"

_NAN_PERMITTED_BY_MODALITY: dict[str, set[str]] = {
    "sar": {"dpsvi", "peer_resid_gamma0_vv_db", "peer_resid_gamma0_vh_db"},
    "opt": {
        "ndvi",
        "evi2",
        "cire",
        "ndre1",
        "ndre2",
        "redsi",
        "psri",
        "ari",
        "ndwi",
        "ndmi",
        "peer_resid_ndvi",
        "peer_resid_ndre",
        "self_resid_ndvi",
    },
    "met": set(),
}

_MODALITY_FEATURES: dict[str, list[str]] = {
    "sar": SAR_FEATURES,
    "opt": OPT_FEATURES,
    "met": MET_FEATURES,
}
_REFLECTANCE_BANDS = ["b02", "b03", "b04", "b05", "b06", "b07", "b08", "b8a", "b11", "b12"]


@dataclass(frozen=True)
class Violation:
    column: str
    reason_code: str
    n_rows: int


@dataclass(frozen=True)
class ValidationReport:
    violations: list[Violation] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.violations


def _out_of_range(
    df: pd.DataFrame, col: str, lo: float, hi: float, reason_code: str
) -> Violation | None:
    vals = df[col].dropna()
    bad = ~vals.between(lo, hi)
    if bad.any():
        return Violation(col, reason_code, int(bad.sum()))
    return None


def validate_parcel_obs(df: pd.DataFrame) -> ValidationReport:
    """Check `df` against C-05's value-level invariants. Never raises."""
    violations: list[Violation] = []

    bad_modality = ~df["modality"].isin(["sar", "opt", "met"])
    if bad_modality.any():
        violations.append(Violation("modality", "invalid_modality", int(bad_modality.sum())))

    # C-05's [-35, 5] dB bound is on the backscatter *level*, not the derived
    # within-parcel spread (`_std_db`, `_p90_p10_db` — non-negative, routinely
    # > 5 dB over a heterogeneous field) or the peer *difference* residuals.
    for col in ("gamma0_vv_db", "gamma0_vh_db"):
        v = _out_of_range(df, col, -35, 5, "gamma0_db_out_of_range")
        if v:
            violations.append(v)

    for col in _REFLECTANCE_BANDS:
        v = _out_of_range(df, col, 0, 1.6, "reflectance_out_of_range")
        if v:
            violations.append(v)

    v = _out_of_range(df, "valid_pixel_frac", 0, 1, "valid_pixel_frac_out_of_range")
    if v:
        violations.append(v)

    if (~df["is_available"]).any():
        violations.append(
            Violation("is_available", "is_available_false", int((~df["is_available"]).sum()))
        )

    for modality, own_features in _MODALITY_FEATURES.items():
        sub = df[df["modality"] == modality]
        if sub.empty:
            continue
        permitted = _NAN_PERMITTED_BY_MODALITY[modality]
        for col in own_features:
            nan_mask = sub[col].isna()
            if not nan_mask.any():
                continue
            if col not in permitted:
                violations.append(Violation(col, "unpermitted_nan", int(nan_mask.sum())))
                continue
            unflagged = nan_mask & (sub["quality_flag"] <= 0)
            if unflagged.any():
                violations.append(Violation(col, "unflagged_nan", int(unflagged.sum())))

    return ValidationReport(violations)


def assert_valid(df: pd.DataFrame) -> None:
    """Raise `DataContractViolation` if `df` fails any C-05 value-level invariant."""
    report = validate_parcel_obs(df)
    if report.is_valid:
        return
    v = report.violations[0]
    raise DataContractViolation(
        f"parcel_obs validation failed: {len(report.violations)} violation(s), "
        f"first: column={v.column} rows={v.n_rows}",
        stage=_STAGE,
        record_id=v.column,
        reason_code=v.reason_code,
    )
