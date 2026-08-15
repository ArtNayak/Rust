"""Tests for pact.core.types — enum membership (T-005)."""

from pact.core.types import Modality, PassDirection, QualityFlag, SeverityLevel, SplitRegime


def _members(enum_cls: type) -> dict[str, object]:
    return {m.name: m.value for m in enum_cls}


def test_modality_members() -> None:
    assert _members(Modality) == {"SAR": "sar", "OPT": "opt", "MET": "met"}


def test_severity_level_members() -> None:
    assert _members(SeverityLevel) == {
        "ABSENT": 0,
        "TRACE": 1,
        "LOW": 2,
        "MODERATE": 3,
        "SEVERE": 4,
    }


def test_pass_direction_members() -> None:
    assert _members(PassDirection) == {"ASCENDING": "asc", "DESCENDING": "desc"}


def test_split_regime_members() -> None:
    assert _members(SplitRegime) == {
        "R1": "r1_random",
        "R2": "r2_spatial",
        "R3": "r3_temporal",
        "R4": "r4_spatiotemporal",
        "R5": "r5_hardtransfer",
    }


def test_quality_flag_members() -> None:
    assert _members(QualityFlag) == {"CLEAN": 0, "PARTIAL": 1, "FALLBACK": 2}


def test_severity_level_is_ordered() -> None:
    """Regression guard: SeverityLevel must be an IntEnum (ordinal comparisons work) —
    downstream ordinal-loss code (T-081, CORN head) depends on this ordering."""
    assert SeverityLevel.ABSENT < SeverityLevel.TRACE < SeverityLevel.SEVERE
