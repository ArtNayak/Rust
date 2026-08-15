"""Tests for pact.core.exceptions — PactError hierarchy (T-005)."""

import pytest

from pact.core.exceptions import (
    DataContractViolation,
    LeakageError,
    MissingDataError,
    PactError,
    QuarantineError,
)

_SUBCLASSES = [DataContractViolation, LeakageError, QuarantineError, MissingDataError]


@pytest.mark.parametrize("exc_cls", _SUBCLASSES)
def test_pact_error_hierarchy(exc_cls: type[PactError]) -> None:
    """Every declared exception is a PactError, never raised as a bare Exception."""
    exc = exc_cls("boom")
    assert isinstance(exc, PactError)
    assert isinstance(exc, Exception)


def test_pact_error_carries_structured_context() -> None:
    """stage/record_id/reason_code are readable back and shown in str() (T-005 DoD)."""
    exc = MissingDataError(
        "GDD missing", stage="meteo", record_id="parcel-42", reason_code="no_era5_cell"
    )
    assert exc.stage == "meteo"
    assert exc.record_id == "parcel-42"
    assert exc.reason_code == "no_era5_cell"
    s = str(exc)
    assert "stage=meteo" in s
    assert "record_id=parcel-42" in s
    assert "reason_code=no_era5_cell" in s


def test_pact_error_context_is_optional() -> None:
    """Edge case: no context kwargs given — message is unembellished, attrs are None."""
    exc = PactError("plain failure")
    assert str(exc) == "plain failure"
    assert exc.stage is None
    assert exc.record_id is None
    assert exc.reason_code is None
