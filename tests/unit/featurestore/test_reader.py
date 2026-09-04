"""T-044 — partition-pruned Parquet reader (M08, ADR-0014)."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pytest

from pact.core.paths import Paths
from pact.featurestore.reader import read_parcel_obs
from pact.featurestore.schema import PARCEL_OBS_SCHEMA
from pact.featurestore.writer import _PARTITIONING, write_parcel_obs

_DISTRICTS = ["Ambala", "Sirsa", "Kaithal"]


def _rows(n_rows: int) -> pa.Table:
    """One schema-conformant row per district; `gamma0_vv_db` set to a value to round-trip."""
    columns: dict[str, pa.Array] = {}
    for field in PARCEL_OBS_SCHEMA:
        if field.name == "state":
            columns[field.name] = pa.array(["Haryana"] * n_rows, type=field.type)
        elif field.name == "district":
            columns[field.name] = pa.array(_DISTRICTS[:n_rows], type=field.type)
        elif field.name == "season":
            columns[field.name] = pa.array([2023] * n_rows, type=field.type)
        elif field.name == "obs_id":
            columns[field.name] = pa.array([f"obs_{i}" for i in range(n_rows)], type=field.type)
        elif field.name == "parcel_id":
            columns[field.name] = pa.array([f"parcel_{i}" for i in range(n_rows)], type=field.type)
        elif field.name == "modality":
            columns[field.name] = pa.array(["sar"] * n_rows, type=field.type)
        elif field.name == "acquisition_time":
            columns[field.name] = pa.array(
                [pd.Timestamp("2023-01-01", tz="UTC")] * n_rows, type=field.type
            )
        elif field.name == "quality_flag":
            columns[field.name] = pa.array([0] * n_rows, type=field.type)
        elif field.name == "is_available":
            columns[field.name] = pa.array([True] * n_rows, type=field.type)
        elif field.name == "gamma0_vv_db":
            columns[field.name] = pa.array(
                [float(i) - 10.0 for i in range(n_rows)], type=field.type
            )
        elif field.nullable:
            columns[field.name] = pa.array([None] * n_rows, type=field.type)
        else:  # pragma: no cover
            raise AssertionError(f"unhandled non-nullable field: {field.name}")
    return pa.table(columns, schema=PARCEL_OBS_SCHEMA)


@pytest.fixture
def paths(tmp_path: Path) -> Paths:
    return Paths(
        raw=tmp_path / "raw",
        interim=tmp_path / "interim",
        processed=tmp_path / "processed",
        featurestore=tmp_path / "featurestore",
        quarantine=tmp_path / "quarantine",
        outputs=tmp_path / "outputs",
        runs=tmp_path / "runs",
    )


@pytest.fixture
def written(paths: Paths) -> Paths:
    write_parcel_obs(_rows(3).to_pandas(), paths)
    return paths


def test_round_trip_preserves_dtypes_and_values(written: Paths) -> None:
    original = _rows(3).to_pandas(types_mapper=pd.ArrowDtype)
    df = read_parcel_obs(written).sort_values("parcel_id").reset_index(drop=True)
    original = original.sort_values("parcel_id").reset_index(drop=True)

    assert set(df.columns) == set(original.columns)
    for col in original.columns:
        # Arrow-backed dtype -- compare the underlying pyarrow type, not the
        # pandas-extension-dtype repr, so int64 vs Int64 boxing doesn't matter.
        assert pa.array(df[col]).type == pa.array(original[col]).type, col
    assert df["gamma0_vv_db"].tolist() == original["gamma0_vv_db"].tolist()
    assert df["parcel_id"].tolist() == original["parcel_id"].tolist()
    assert df["quality_flag"].tolist() == original["quality_flag"].tolist()


def test_district_filter_prunes_partitions_by_bytes(written: Paths) -> None:
    root = written.featurestore / "parcel_obs"
    all_files = list(root.rglob("*.parquet"))
    total_bytes = sum(f.stat().st_size for f in all_files)

    df = read_parcel_obs(written, districts=["Ambala"])
    assert set(df["district"]) == {"Ambala"}

    import pyarrow.dataset as ds

    dataset = ds.dataset(root, format="parquet", partitioning=_PARTITIONING)
    matching_fragments = list(dataset.get_fragments(filter=ds.field("district") == "Ambala"))
    matching_bytes = sum(os.path.getsize(f.path) for f in matching_fragments)

    assert matching_bytes < total_bytes
    assert len(matching_fragments) < len(all_files)


def test_season_filter_narrows_independently(written: Paths) -> None:
    df = read_parcel_obs(written, seasons=[2023])
    assert set(df["season"]) == {2023}
    df_empty = read_parcel_obs(written, seasons=[1999])
    assert df_empty.empty


def test_parcels_filter_applies_post_scan(written: Paths) -> None:
    df = read_parcel_obs(written, parcels=["parcel_0"])
    assert df["parcel_id"].tolist() == ["parcel_0"]
