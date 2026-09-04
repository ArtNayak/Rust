"""Unit tests for `pact.references.peer` — T-051 (M10, ADR-0013)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pact.core.exceptions import MissingDataError, PactError
from pact.references.neighbours import Neighbourhood
from pact.references.peer import peer_reference, peer_residual, prevalence_stratum


def _obs(rows: list[tuple[str, float, float]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["parcel_id", "tau_gdd", "ndvi"])


def test_peer_reference_zero_residual_when_parcel_equals_reference() -> None:
    # p0's only neighbour, n0, has the identical ndvi at the identical tau.
    obs = _obs([("p0", 100.0, 0.6), ("n0", 100.0, 0.6)])
    neigh = {"p0": Neighbourhood(0, ["n0"], 1, 1.0, False)}

    ref = peer_reference(obs, neigh)
    resid = peer_residual(obs, ref, ["ndvi"])

    assert resid.loc[0, "ndvi"] == pytest.approx(0.0)


def test_healthy_quantile_degrades_more_gracefully_than_median_under_high_prevalence() -> None:
    # 7 diseased peers (ndvi=0.2) + 3 healthy peers (ndvi=0.8) -- 70% diseased.
    healthy_ndvi = 0.8
    rows = [("p0", 0.0, 0.5)]
    rows += [(f"d{i}", 0.0, 0.2) for i in range(7)]
    rows += [(f"h{i}", 0.0, healthy_ndvi) for i in range(3)]
    obs = _obs(rows)
    neighbour_ids = [f"d{i}" for i in range(7)] + [f"h{i}" for i in range(3)]
    neigh = {"p0": Neighbourhood(0, neighbour_ids, 10, 1.0, False)}

    ref_median = peer_reference(obs, neigh, method="median")
    ref_q75 = peer_reference(obs, neigh, method="healthy_quantile", q=0.75)

    dist_median = abs(ref_median.loc[0, "ndvi"] - healthy_ndvi)
    dist_q75 = abs(ref_q75.loc[0, "ndvi"] - healthy_ndvi)
    assert dist_q75 < dist_median


def test_peer_reference_nan_when_no_neighbours() -> None:
    obs = _obs([("p0", 100.0, 0.6)])

    ref = peer_reference(obs, {})

    assert np.isnan(ref.loc[0, "ndvi"])


def test_peer_residual_absolute_and_residual_both_retained() -> None:
    obs = _obs([("p0", 100.0, 0.6), ("n0", 100.0, 0.4)])
    neigh = {"p0": Neighbourhood(0, ["n0"], 1, 1.0, False)}

    ref = peer_reference(obs, neigh)
    resid = peer_residual(obs, ref, ["ndvi"])

    # absolute values in `obs` are untouched by computing a residual
    assert obs.loc[0, "ndvi"] == pytest.approx(0.6)
    assert resid.loc[0, "ndvi"] == pytest.approx(0.2)


def test_peer_reference_unknown_method_raises() -> None:
    obs = _obs([("p0", 100.0, 0.6)])

    with pytest.raises(PactError):
        peer_reference(obs, {}, method="mode")


def test_prevalence_stratum_matches_median_split() -> None:
    records = pd.DataFrame(
        {
            "bag_id": ["b0", "b1", "b2", "b3"],
            "district": ["Ambala", "Ambala", "Sirsa", "Sirsa"],
            "season": [2021, 2021, 2021, 2021],
            "is_positive": [True, True, False, False],  # Ambala 1.0, Sirsa 0.0
        }
    )

    assert prevalence_stratum("b0", records) == "high"
    assert prevalence_stratum("b2", records) == "low"


def test_prevalence_stratum_raises_when_bag_id_missing() -> None:
    records = pd.DataFrame(
        {
            "bag_id": ["b0"],
            "district": ["Ambala"],
            "season": [2021],
            "is_positive": [True],
        }
    )

    with pytest.raises(MissingDataError):
        prevalence_stratum("nonexistent", records)


def test_prevalence_stratum_raises_on_empty_records() -> None:
    records = pd.DataFrame(columns=["bag_id", "district", "season", "is_positive"])

    with pytest.raises(MissingDataError):
        prevalence_stratum("b0", records)
