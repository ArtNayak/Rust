"""Enums shared across modules — M01, `02-MODULES.md`.

Kept to exactly the members `02-MODULES.md` specifies. Adding a member here
is a cross-cutting change — every module that pattern-matches on one of
these enums needs to account for it.
"""

from __future__ import annotations

from enum import IntEnum, StrEnum


class Modality(StrEnum):
    SAR = "sar"
    OPT = "opt"
    MET = "met"


class SeverityLevel(IntEnum):
    ABSENT = 0
    TRACE = 1
    LOW = 2
    MODERATE = 3
    SEVERE = 4


class PassDirection(StrEnum):
    ASCENDING = "asc"
    DESCENDING = "desc"


class SplitRegime(StrEnum):
    R1 = "r1_random"
    R2 = "r2_spatial"
    R3 = "r3_temporal"
    R4 = "r4_spatiotemporal"
    R5 = "r5_hardtransfer"


class QualityFlag(IntEnum):
    CLEAN = 0
    PARTIAL = 1
    FALLBACK = 2
