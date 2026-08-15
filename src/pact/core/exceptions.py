"""Exception hierarchy — M01, ADR-0028, `07-CONVENTIONS.md` §5.

Every exception in the pipeline is a `PactError`, never a bare `Exception`
(`07-CONVENTIONS.md` §5). Each carries structured context — `stage`,
`record_id`, `reason_code` — so a failure is traceable from the exception
itself, not re-derived from a stack trace or a quarantine directory name.
"""

from __future__ import annotations


class PactError(Exception):
    """Base exception for the pipeline. Carries structured failure context.

    Args:
        message: Human-readable description of the failure.
        stage: Pipeline stage name, e.g. "sar_calibration". None if not
            applicable.
        record_id: Identifier of the scene/parcel/record involved, if any.
        reason_code: Short machine-readable code, e.g. "missing_dem" — the
            code recorded in `data/quarantine/<stage>/<reason_code>/` (ADR-0028).
    """

    def __init__(
        self,
        message: str,
        *,
        stage: str | None = None,
        record_id: str | None = None,
        reason_code: str | None = None,
    ) -> None:
        self.stage = stage
        self.record_id = record_id
        self.reason_code = reason_code
        context = ", ".join(
            f"{k}={v}"
            for k, v in (("stage", stage), ("record_id", record_id), ("reason_code", reason_code))
            if v is not None
        )
        super().__init__(f"{message} ({context})" if context else message)


class DataContractViolation(PactError):
    """A schema in `05-DATA-CONTRACTS.md` was violated."""


class LeakageError(PactError):
    """A leakage guard detected a fold/split boundary crossed by data."""


class QuarantineError(PactError):
    """A record was quarantined; the pipeline continues past this one record."""


class MissingDataError(PactError):
    """Data is missing and must not be silently imputed (ADR-0028)."""
