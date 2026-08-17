"""Unit tests for `pact.acquisition.revisit` — T-024."""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd
import pytest

from pact.acquisition.revisit import constellation_regime, revisit_report, revisit_statistics
from pact.core.exceptions import PactError

# C-04's column set, spelled out independently rather than imported from
# `inventory.py`'s own `_INVENTORY_COLUMNS` — same precedent as `test_inventory.py`.
_CONTRACT_COLUMNS = [
    "scene_id",
    "platform",
    "sensor",
    "acquisition_time",
    "relative_orbit",
    "pass_direction",
    "mode",
    "polarizations",
    "tile_id",
    "cloud_cover_pct",
    "footprint",
    "constellation_regime",
    "download_status",
    "checksum",
    "quarantine_reason",
]


@pytest.mark.parametrize(
    ("d", "expected"),
    [
        # One point inside each of the 5 documented regimes.
        (date(2019, 6, 15), "2sat_6day"),  # pre-2021-12-23
        (date(2023, 1, 1), "1sat_12day"),  # 2021-12-23 - 2025-04-30
        (date(2025, 9, 1), "2sat_6day"),  # restored, 2025-05-01 - 2026-04-16
        (date(2026, 5, 15), "3sat_transition"),  # 2026-04-17 - 2026-06-28
        (date(2026, 8, 1), "cd_6day"),  # C/D final
        # Exact boundary dates (WORKFLOW Step 4 edge case): day-before/day-of
        # each of the 4 real, sourced transitions.
        (date(2021, 12, 22), "2sat_6day"),  # day before S1B anomaly
        (date(2021, 12, 23), "1sat_12day"),  # S1B anomaly (ESA)
        (date(2025, 4, 30), "1sat_12day"),  # day before S1C commissioning end
        (date(2025, 5, 1), "2sat_6day"),  # S1C commissioning end (early May 2025)
        (date(2026, 4, 16), "2sat_6day"),  # day before S1D user data opens
        (date(2026, 4, 17), "3sat_transition"),  # S1D user data opening
        (date(2026, 6, 28), "3sat_transition"),  # day before S1A terminates
        (date(2026, 6, 29), "cd_6day"),  # S1A operations terminated
    ],
)
def test_constellation_regime_boundaries(d: date, expected: str) -> None:
    assert constellation_regime(d) == expected


def _inv(rows: list[dict]) -> pd.DataFrame:
    """A minimal C-04-shaped frame carrying only the columns a test needs,
    with any other declared C-04 column filled `None` (never silently
    absent from the schema, even in a test fixture)."""
    df = pd.DataFrame(rows)
    for col in _CONTRACT_COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df


def test_revisit_statistics_known_gaps() -> None:
    """Synthetic inventory with hand-picked gaps: 6, 6, 12 days."""
    inv = _inv(
        [
            {"scene_id": "a", "relative_orbit": 1, "acquisition_time": datetime(2024, 1, 1)},
            {"scene_id": "b", "relative_orbit": 1, "acquisition_time": datetime(2024, 1, 7)},
            {"scene_id": "c", "relative_orbit": 1, "acquisition_time": datetime(2024, 1, 13)},
            {"scene_id": "d", "relative_orbit": 1, "acquisition_time": datetime(2024, 1, 25)},
        ]
    )
    result = revisit_statistics(inv, ["relative_orbit"])
    assert len(result) == 1
    row = result.iloc[0]
    assert row["n_obs"] == 4
    assert row["gap_mean_days"] == pytest.approx(8.0)
    assert row["gap_median_days"] == pytest.approx(6.0)
    assert row["gap_min_days"] == pytest.approx(6.0)
    assert row["gap_max_days"] == pytest.approx(12.0)


def test_revisit_statistics_single_observation_gap_is_nan() -> None:
    inv = _inv([{"scene_id": "a", "relative_orbit": 1, "acquisition_time": datetime(2024, 1, 1)}])
    result = revisit_statistics(inv, ["relative_orbit"])
    assert result.iloc[0]["n_obs"] == 1
    assert pd.isna(result.iloc[0]["gap_mean_days"])
    assert pd.isna(result.iloc[0]["gap_max_days"])


def test_revisit_statistics_empty_input() -> None:
    inv = _inv([]).iloc[0:0]  # zero rows, correct columns
    result = revisit_statistics(inv, ["relative_orbit"])
    assert len(result) == 0
    assert list(result.columns) == [
        "relative_orbit",
        "n_obs",
        "gap_mean_days",
        "gap_median_days",
        "gap_min_days",
        "gap_max_days",
    ]


def test_revisit_statistics_duplicate_timestamps_gap_zero() -> None:
    """Two scenes on the same date (e.g. different orbits' overlap) → a
    real 0-day gap, not an error and not dropped."""
    t = datetime(2024, 1, 1)
    inv = _inv(
        [
            {"scene_id": "a", "relative_orbit": 1, "acquisition_time": t},
            {"scene_id": "b", "relative_orbit": 1, "acquisition_time": t},
        ]
    )
    result = revisit_statistics(inv, ["relative_orbit"])
    assert result.iloc[0]["gap_mean_days"] == pytest.approx(0.0)


def test_revisit_statistics_missing_group_column_raises() -> None:
    inv = _inv([{"scene_id": "a", "relative_orbit": 1, "acquisition_time": datetime(2024, 1, 1)}])
    with pytest.raises(PactError, match="district"):
        revisit_statistics(inv, ["district"])


def test_revisit_statistics_by_district_season_synthetic() -> None:
    """DoD: 'per-district-season observation-count distributions produced.'

    C-04 carries no `district`/`season` columns — that join belongs to
    `groundtruth.boundaries`, a different module, and isn't built yet. This
    proves the generic `by` grouping produces the correct distribution once
    a caller supplies those columns, without M03 fabricating a join it
    doesn't own (see `PROGRESS.md` T-024 Risks)."""
    inv = _inv(
        [
            {
                "scene_id": "a",
                "district": "Ambala",
                "season": 2023,
                "acquisition_time": datetime(2023, 11, 5),
            },
            {
                "scene_id": "b",
                "district": "Ambala",
                "season": 2023,
                "acquisition_time": datetime(2023, 11, 11),
            },
            {
                "scene_id": "c",
                "district": "Sirsa",
                "season": 2023,
                "acquisition_time": datetime(2023, 12, 1),
            },
        ]
    )
    result = revisit_statistics(inv, ["district", "season"])
    result = result.set_index(["district", "season"])
    assert result.loc[("Ambala", 2023), "n_obs"] == 2
    assert result.loc[("Ambala", 2023), "gap_mean_days"] == pytest.approx(6.0)
    assert result.loc[("Sirsa", 2023), "n_obs"] == 1
    assert pd.isna(result.loc[("Sirsa", 2023), "gap_mean_days"])


def test_revisit_report_shape_and_gate_g2_fields() -> None:
    inv = _inv(
        [
            {
                "scene_id": "a",
                "sensor": "sar",
                "relative_orbit": 1,
                "constellation_regime": "2sat_6day",
                "acquisition_time": datetime(2019, 1, 1),
            },
            {
                "scene_id": "b",
                "sensor": "sar",
                "relative_orbit": 1,
                "constellation_regime": "2sat_6day",
                "acquisition_time": datetime(2019, 1, 7),
            },
            {
                "scene_id": "c",
                "sensor": "sar",
                "relative_orbit": 2,
                "constellation_regime": "1sat_12day",
                "acquisition_time": datetime(2023, 1, 1),
            },
        ]
    )
    report = revisit_report(inv)
    assert report.keys() == {
        "n_scenes",
        "date_range",
        "by_sensor",
        "by_constellation_regime",
        "by_relative_orbit",
    }
    assert report["n_scenes"] == 3
    assert report["date_range"] == (date(2019, 1, 1), date(2023, 1, 1))
    regimes = {
        row["constellation_regime"]: row["n_obs"] for row in report["by_constellation_regime"]
    }
    assert regimes == {"2sat_6day": 2, "1sat_12day": 1}


def test_revisit_report_empty_input() -> None:
    inv = _inv([]).iloc[0:0]
    report = revisit_report(inv)
    assert report["n_scenes"] == 0
    assert report["date_range"] == (None, None)
    assert report["by_sensor"] == []
