"""T-042 — frozen `ParcelObservation` schema (M08, contract C-05)."""

from __future__ import annotations

from pact.featurestore.schema import (
    MET_FEATURES,
    OPT_FEATURES,
    PARCEL_OBS_SCHEMA,
    SAR_FEATURES,
)

_KEY_METADATA_NAMES = {
    "obs_id",
    "parcel_id",
    "state",
    "district",
    "season",
    "modality",
    "acquisition_time",
    "tau_gdd",
    "days_since_sowing",
    "quality_flag",
    "is_available",
}
_NULLABLE_KEY_METADATA = {"tau_gdd", "days_since_sowing"}


def test_sar_features_count_and_membership() -> None:
    assert len(SAR_FEATURES) == 14
    assert len(set(SAR_FEATURES)) == 14
    assert "gamma0_vv_db" in SAR_FEATURES
    assert "peer_resid_gamma0_vh_db" in SAR_FEATURES


def test_opt_features_count_and_membership() -> None:
    assert len(OPT_FEATURES) == 28
    assert len(set(OPT_FEATURES)) == 28
    assert "ndvi" in OPT_FEATURES
    assert "ndvi_std" in OPT_FEATURES  # heterogeneity — a feature, not a diagnostic


def test_met_features_count_and_membership() -> None:
    assert len(MET_FEATURES) == 9
    assert len(set(MET_FEATURES)) == 9
    assert "gdd_daily" in MET_FEATURES


def test_schema_column_count_matches_contract() -> None:
    # 11 key/metadata + 14 SAR + 28 optical + 9 meteorological = 62 (C-05)
    assert len(PARCEL_OBS_SCHEMA.names) == 62


def test_schema_field_names_are_frozen_set() -> None:
    expected = _KEY_METADATA_NAMES | set(SAR_FEATURES) | set(OPT_FEATURES) | set(MET_FEATURES)
    actual = set(PARCEL_OBS_SCHEMA.names)
    assert actual == expected
    assert len(PARCEL_OBS_SCHEMA.names) == len(set(PARCEL_OBS_SCHEMA.names))  # no duplicates


def test_key_metadata_nullability_matches_contract() -> None:
    for name in _KEY_METADATA_NAMES:
        field = PARCEL_OBS_SCHEMA.field(name)
        expected_nullable = name in _NULLABLE_KEY_METADATA
        assert field.nullable is expected_nullable, name


def test_feature_columns_nullable() -> None:
    # Structural, not a data-quality NaN: an "opt" row leaves SAR_FEATURES
    # and MET_FEATURES null by construction (module docstring).
    for name in (*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES):
        assert PARCEL_OBS_SCHEMA.field(name).nullable is True, name


def test_regression_schema_is_frozen_constant_not_rebuilt() -> None:
    # Guards against schema.py turning PARCEL_OBS_SCHEMA into a factory
    # function/property that could drift between calls — it must be one
    # module-level object, imported, not recomputed.
    from pact.featurestore import schema as schema_module

    assert PARCEL_OBS_SCHEMA is schema_module.PARCEL_OBS_SCHEMA
