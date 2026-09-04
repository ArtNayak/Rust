"""T-045 — feature store value-level validation (M08, contract C-05)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pact.core.exceptions import DataContractViolation
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, PARCEL_OBS_SCHEMA, SAR_FEATURES
from pact.featurestore.validate import assert_valid, validate_parcel_obs


def _clean_row(_modality: str, **overrides: object) -> dict[str, object]:
    """One schema-conformant, contract-clean row for the given modality."""
    row: dict[str, object] = {
        "obs_id": f"p1_{_modality}_2023-01-01",
        "parcel_id": "p1",
        "state": "Haryana",
        "district": "Ambala",
        "season": 2023,
        "modality": _modality,
        "acquisition_time": pd.Timestamp("2023-01-01", tz="UTC"),
        "tau_gdd": 100.0,
        "days_since_sowing": 30,
        "quality_flag": 0,
        "is_available": True,
    }
    for name in (*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES):
        row[name] = None
    if _modality == "sar":
        for name in SAR_FEATURES:
            row[name] = -15.0
    elif _modality == "opt":
        for name in OPT_FEATURES:
            row[name] = 0.3
    else:
        for name in MET_FEATURES:
            row[name] = 20.0
    row.update(overrides)
    return row


def _frame(*rows: dict[str, object]) -> pd.DataFrame:
    df = pd.DataFrame(list(rows))
    return df[list(PARCEL_OBS_SCHEMA.names)]


def test_clean_fixture_is_valid() -> None:
    df = _frame(_clean_row("sar"), _clean_row("opt"), _clean_row("met"))
    report = validate_parcel_obs(df)
    assert report.is_valid
    assert_valid(df)  # does not raise


def test_invalid_modality_caught() -> None:
    df = _frame(_clean_row("sar", modality="radar"))
    report = validate_parcel_obs(df)
    assert not report.is_valid
    assert any(
        v.column == "modality" and v.reason_code == "invalid_modality" for v in report.violations
    )


def test_gamma0_db_out_of_range_caught() -> None:
    df = _frame(_clean_row("sar", gamma0_vv_db=10.0))
    report = validate_parcel_obs(df)
    assert any(
        v.column == "gamma0_vv_db" and v.reason_code == "gamma0_db_out_of_range"
        for v in report.violations
    )


def test_reflectance_out_of_range_caught() -> None:
    df = _frame(_clean_row("opt", b04=2.0))
    report = validate_parcel_obs(df)
    assert any(
        v.column == "b04" and v.reason_code == "reflectance_out_of_range" for v in report.violations
    )


def test_valid_pixel_frac_out_of_range_caught() -> None:
    df = _frame(_clean_row("opt", valid_pixel_frac=1.5))
    report = validate_parcel_obs(df)
    assert any(v.reason_code == "valid_pixel_frac_out_of_range" for v in report.violations)


def test_is_available_false_caught() -> None:
    df = _frame(_clean_row("sar", is_available=False))
    report = validate_parcel_obs(df)
    assert any(
        v.column == "is_available" and v.reason_code == "is_available_false"
        for v in report.violations
    )


def test_unpermitted_nan_caught() -> None:
    # gamma0_vv_db has no NaN exemption -- a NaN there is a real violation
    # even with quality_flag flagged.
    df = _frame(_clean_row("sar", gamma0_vv_db=np.nan, quality_flag=1))
    report = validate_parcel_obs(df)
    assert any(
        v.column == "gamma0_vv_db" and v.reason_code == "unpermitted_nan" for v in report.violations
    )


def test_permitted_nan_without_flag_caught() -> None:
    # dpsvi is NaN-exempt, but only when accompanied by quality_flag > 0.
    df = _frame(_clean_row("sar", dpsvi=np.nan, quality_flag=0))
    report = validate_parcel_obs(df)
    assert any(v.column == "dpsvi" and v.reason_code == "unflagged_nan" for v in report.violations)


def test_permitted_nan_with_flag_passes() -> None:
    df = _frame(_clean_row("sar", dpsvi=np.nan, quality_flag=1))
    report = validate_parcel_obs(df)
    assert report.is_valid


def test_assert_valid_raises_with_column_and_row_count() -> None:
    df = _frame(_clean_row("sar", modality="bogus"), _clean_row("sar", modality="bogus"))
    with pytest.raises(DataContractViolation) as exc_info:
        assert_valid(df)
    msg = str(exc_info.value)
    assert "modality" in msg
    assert "rows=2" in msg
