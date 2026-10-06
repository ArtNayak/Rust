"""Frozen `ParcelObservation` schema — M08, contract C-05, ADR-0014.

This is the single source of truth for the feature store's columns.
`writer.write_parcel_obs` (T-044) validates every write against
`PARCEL_OBS_SCHEMA`; `validate.validate_parcel_obs` (T-045) checks the
value-level invariants C-05 states beyond plain typing (dB ranges,
reflectance ranges, NaN-only-where-permitted). Changing this file is a
contract change — update `05-DATA-CONTRACTS.md` C-05 in the same commit
(per that file's "Universal rules").

**Feature-column nullability.** `ParcelObservation` is one row per
`(parcel_id, modality, acquisition_time)` (C-05's `obs_id` key). A row's
`modality` selects which of `SAR_FEATURES` / `OPT_FEATURES` / `MET_FEATURES`
are meaningful for it — an `opt` row structurally has null `SAR_FEATURES`
and `MET_FEATURES` columns, not a data-quality NaN. All three feature
blocks are therefore `nullable=True` in the Arrow schema; that is a
different thing from C-05's stated same-modality NaN exceptions (residual
columns, `dpsvi`, a zero-denominator index), which `validate_parcel_obs`
enforces at the value level, not the type level.

`pass_direction_code` and `relative_orbit` (SAR) are integer-valued in
concept but kept `float64` here for uniformity across the feature block —
C-05 gives no per-column type table for the feature lists (only the
keys/metadata table has one), and every other SAR/OPT/MET column is a
continuous physical quantity. `modality` is a plain `string`, not a native
Arrow enum/dictionary type, matching how C-01's `rust_type` (also
documented as "enum" in `05-DATA-CONTRACTS.md`) is stored elsewhere in
this repo — membership in `{"sar", "opt", "met"}` is a value-level check,
owned by `validate_parcel_obs` (T-045), not the schema.
"""

from __future__ import annotations

import pyarrow as pa

# --- SAR features (14) — C-05 "SAR features (14) — modality == 'sar'" ---
SAR_FEATURES: list[str] = [
    "gamma0_vv_db",
    "gamma0_vh_db",
    "vh_vv_ratio",
    "rvi",
    "dpsvi",
    "gamma0_vv_std_db",
    "gamma0_vh_std_db",
    "gamma0_vv_p90_p10_db",
    "local_incidence_angle_deg",
    "pass_direction_code",
    "relative_orbit",
    "layover_shadow_frac",
    "peer_resid_gamma0_vv_db",
    "peer_resid_gamma0_vh_db",
]

# --- Optical features (28) — C-05 "Optical features (28) — modality == 'opt'" ---
OPT_FEATURES: list[str] = [
    # bands (10) — surface reflectance, scaled 0-1, float32 per C-05
    "b02",
    "b03",
    "b04",
    "b05",
    "b06",
    "b07",
    "b08",
    "b8a",
    "b11",
    "b12",
    # indices (10)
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
    # heterogeneity (3) — features, never diagnostics (C-05 invariant)
    "ndvi_std",
    "ndre_std",
    "ndvi_p90_p10",
    # quality (2)
    "valid_pixel_frac",
    "cloud_proximity_px",
    # residuals (3)
    "peer_resid_ndvi",
    "peer_resid_ndre",
    "self_resid_ndvi",
]

# --- Meteorological features (9) — C-05 "modality == 'met'" ---
MET_FEATURES: list[str] = [
    "t_min_c",
    "t_max_c",
    "t_mean_c",
    "rh_mean_pct",
    "rh_max_pct",
    "precip_mm",
    "gdd_daily",
    "conducive_hours",
    "conducive_hours_cum",
]

# Metadata/geometry columns within SAR_FEATURES/OPT_FEATURES -- orbit id, pass
# direction flag, incidence angle, quality fractions -- as opposed to real
# continuous radiometric intensity/index values (backscatter dB, reflectance,
# vegetation indices). T-124/T-092 real-bug finding: B6's radiometric-jitter
# equivalent (ADR-0019) was matching column membership against the *whole*
# SAR_FEATURES/OPT_FEATURES lists, which added Gaussian "calibration noise"
# to things like `relative_orbit` (an integer orbit id) and
# `pass_direction_code` (a binary flag, and empirically constant across this
# corpus -- see PROGRESS.md T-092's contingency report) -- physically
# meaningless for a non-radiometric column. SC4 (metadata-only shortcut
# audit) uses exactly these columns as its feature set, the complement of
# what jitter should ever touch.
SAR_METADATA_FEATURES: list[str] = [
    "local_incidence_angle_deg",
    "pass_direction_code",
    "relative_orbit",
    "layover_shadow_frac",
]
SAR_RADIOMETRIC_FEATURES: list[str] = [c for c in SAR_FEATURES if c not in SAR_METADATA_FEATURES]
OPT_METADATA_FEATURES: list[str] = [
    "valid_pixel_frac",
    "cloud_proximity_px",
]
OPT_RADIOMETRIC_FEATURES: list[str] = [c for c in OPT_FEATURES if c not in OPT_METADATA_FEATURES]

_KEY_METADATA_FIELDS: list[pa.Field] = [
    pa.field("obs_id", pa.string(), nullable=False),
    pa.field("parcel_id", pa.string(), nullable=False),
    pa.field("state", pa.string(), nullable=False),
    pa.field("district", pa.string(), nullable=False),
    pa.field("season", pa.int64(), nullable=False),
    pa.field("modality", pa.string(), nullable=False),  # "sar" | "opt" | "met"
    pa.field("acquisition_time", pa.timestamp("us", tz="UTC"), nullable=False),
    pa.field("tau_gdd", pa.float64(), nullable=True),  # null before anchoring (C-05)
    pa.field("days_since_sowing", pa.int64(), nullable=True),  # inspection only, never a feature
    pa.field("quality_flag", pa.int8(), nullable=False),  # 0 clean, 1 partial, 2 fallback-anchored
    pa.field("is_available", pa.bool_(), nullable=False),  # always True in the store (C-05)
]

# Every feature column is nullable — see module docstring
# ("Feature-column nullability") for why.
_FEATURE_FIELDS: list[pa.Field] = [
    pa.field(name, pa.float64(), nullable=True)
    for name in (*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES)
]

PARCEL_OBS_SCHEMA: pa.Schema = pa.schema([*_KEY_METADATA_FIELDS, *_FEATURE_FIELDS])
