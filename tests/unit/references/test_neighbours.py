"""Unit tests for `pact.references.neighbours` — T-050 (M10, ADR-0013/0018)."""

from __future__ import annotations

from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest

from pact.core.exceptions import PactError
from pact.references.neighbours import build_neighbourhoods


def _parcels(rows: list[tuple[str, float, float]]) -> gpd.GeoDataFrame:
    ids, lons, lats = zip(*rows, strict=True)
    return gpd.GeoDataFrame(
        {"parcel_id": list(ids), "centroid_lon": list(lons), "centroid_lat": list(lats)}
    )


# Roughly 30.0 N, 76.0 E (Ambala) -- 0.01 deg ~= 1.1 km at this latitude.
_BASE_LON, _BASE_LAT = 76.0, 30.0


def test_build_neighbourhoods_excludes_non_train_parcels() -> None:
    # p0 queries; p1 is a CLOSER non-train parcel, p2 a FARTHER train parcel.
    # The leaking answer would pick p1. The correct answer must pick only p2.
    parcels = _parcels(
        [
            ("p0", _BASE_LON, _BASE_LAT),
            ("p1", _BASE_LON + 0.01, _BASE_LAT),  # ~1.1 km, NOT train
            ("p2", _BASE_LON + 0.05, _BASE_LAT),  # ~5.4 km, train
        ]
    )
    sowing = pd.Series({"p0": date(2021, 11, 5), "p1": date(2021, 11, 5), "p2": date(2021, 11, 5)})
    train_mask = np.array([True, False, True])

    result = build_neighbourhoods(parcels, sowing, fold_id=0, train_mask=train_mask, k=30)

    assert result["p0"].neighbour_ids == ["p2"]
    assert "p1" not in result["p0"].neighbour_ids


def test_build_neighbourhoods_respects_max_km() -> None:
    parcels = _parcels(
        [
            ("p0", _BASE_LON, _BASE_LAT),
            ("p1", _BASE_LON + 0.5, _BASE_LAT),  # ~48 km -- too far
        ]
    )
    sowing = pd.Series({"p0": date(2021, 11, 5), "p1": date(2021, 11, 5)})
    train_mask = np.array([True, True])

    result = build_neighbourhoods(
        parcels, sowing, fold_id=0, train_mask=train_mask, k=30, max_km=10.0
    )

    assert result["p0"].neighbour_ids == []
    assert result["p0"].insufficient


def test_build_neighbourhoods_respects_sowing_tolerance() -> None:
    parcels = _parcels([("p0", _BASE_LON, _BASE_LAT), ("p1", _BASE_LON + 0.01, _BASE_LAT)])
    sowing = pd.Series({"p0": date(2021, 11, 5), "p1": date(2021, 11, 20)})  # 15 days apart
    train_mask = np.array([True, True])

    result = build_neighbourhoods(
        parcels, sowing, fold_id=0, train_mask=train_mask, k=30, sow_tol_days=10
    )

    assert result["p0"].neighbour_ids == []


def test_build_neighbourhoods_respects_k_and_sorts_by_distance() -> None:
    rows = [("p0", _BASE_LON, _BASE_LAT)]
    rows += [(f"n{i}", _BASE_LON + 0.001 * (i + 1), _BASE_LAT) for i in range(5)]
    parcels = _parcels(rows)
    sowing = pd.Series({pid: date(2021, 11, 5) for pid, _, _ in rows})
    train_mask = np.array([True] * len(rows))

    result = build_neighbourhoods(parcels, sowing, fold_id=0, train_mask=train_mask, k=3)

    assert result["p0"].neighbour_ids == ["n0", "n1", "n2"]  # nearest-first
    assert result["p0"].n_neighbours == 3
    assert not result["p0"].insufficient


def test_build_neighbourhoods_flags_insufficient_without_shrinking() -> None:
    parcels = _parcels([("p0", _BASE_LON, _BASE_LAT), ("p1", _BASE_LON + 0.001, _BASE_LAT)])
    sowing = pd.Series({"p0": date(2021, 11, 5), "p1": date(2021, 11, 5)})
    train_mask = np.array([True, True])

    result = build_neighbourhoods(parcels, sowing, fold_id=0, train_mask=train_mask, k=30)

    assert result["p0"].neighbour_ids == ["p1"]  # real result kept, not padded/hidden
    assert result["p0"].n_neighbours == 1
    assert result["p0"].insufficient


def test_build_neighbourhoods_train_mask_length_mismatch_raises() -> None:
    parcels = _parcels([("p0", _BASE_LON, _BASE_LAT), ("p1", _BASE_LON + 0.001, _BASE_LAT)])
    sowing = pd.Series({"p0": date(2021, 11, 5), "p1": date(2021, 11, 5)})

    with pytest.raises(PactError):
        build_neighbourhoods(parcels, sowing, fold_id=0, train_mask=np.array([True]))


def test_build_neighbourhoods_skips_parcels_without_sowing_date() -> None:
    parcels = _parcels([("p0", _BASE_LON, _BASE_LAT), ("p1", _BASE_LON + 0.001, _BASE_LAT)])
    sowing = pd.Series({"p0": pd.NaT, "p1": date(2021, 11, 5)})
    train_mask = np.array([True, True])

    result = build_neighbourhoods(parcels, sowing, fold_id=0, train_mask=train_mask, k=30)

    assert "p0" not in result
