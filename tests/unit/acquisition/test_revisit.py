"""Unit tests for `pact.acquisition.revisit.constellation_regime`."""

from __future__ import annotations

from datetime import date

import pytest

from pact.acquisition.revisit import constellation_regime


@pytest.mark.parametrize(
    ("d", "expected"),
    [
        # One point inside each of the 5 documented regimes.
        (date(2019, 6, 15), "2sat_6day"),  # pre-Dec-2021
        (date(2023, 1, 1), "1sat_12day"),  # Dec-2021 - Apr-2025
        (date(2025, 9, 1), "2sat_6day"),  # restored, May-2025 - Mar-2026
        (date(2026, 5, 15), "3sat_transition"),  # Apr-Jun 2026
        (date(2026, 8, 1), "cd_6day"),  # C/D final
        # Exact month-boundary transition dates (WORKFLOW Step 4 edge case).
        (date(2021, 11, 30), "2sat_6day"),
        (date(2021, 12, 1), "1sat_12day"),
        (date(2025, 4, 30), "1sat_12day"),
        (date(2025, 5, 1), "2sat_6day"),
        (date(2026, 3, 31), "2sat_6day"),
        (date(2026, 4, 1), "3sat_transition"),
        (date(2026, 6, 30), "3sat_transition"),
        (date(2026, 7, 1), "cd_6day"),
    ],
)
def test_constellation_regime_boundaries(d: date, expected: str) -> None:
    assert constellation_regime(d) == expected
