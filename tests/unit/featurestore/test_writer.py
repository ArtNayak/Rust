"""T-044 — Hive-partitioned Parquet writer (M08, ADR-0014)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pyarrow as pa
import pytest

from pact.core.paths import Paths
from pact.featurestore.schema import PARCEL_OBS_SCHEMA
from pact.featurestore.writer import write_parcel_obs


def _sample_table(n_rows: int = 2) -> pa.Table:
    """One minimal, schema-conformant row per (state, district, season) pair."""
    states = ["Haryana", "Punjab"][:n_rows]
    districts = ["Ambala", "Sirsa"][:n_rows]
    seasons = [2023, 2024][:n_rows]
    columns: dict[str, pa.Array] = {}
    for field in PARCEL_OBS_SCHEMA:
        if field.name == "state":
            columns[field.name] = pa.array(states, type=field.type)
        elif field.name == "district":
            columns[field.name] = pa.array(districts, type=field.type)
        elif field.name == "season":
            columns[field.name] = pa.array(seasons, type=field.type)
        elif field.name == "obs_id":
            columns[field.name] = pa.array([f"obs_{i}" for i in range(n_rows)], type=field.type)
        elif field.name == "parcel_id":
            columns[field.name] = pa.array([f"parcel_{i}" for i in range(n_rows)], type=field.type)
        elif field.name == "modality":
            columns[field.name] = pa.array(["opt"] * n_rows, type=field.type)
        elif field.name == "acquisition_time":
            columns[field.name] = pa.array(
                [pd.Timestamp("2023-01-01", tz="UTC")] * n_rows, type=field.type
            )
        elif field.name == "quality_flag":
            columns[field.name] = pa.array([0] * n_rows, type=field.type)
        elif field.name == "is_available":
            columns[field.name] = pa.array([True] * n_rows, type=field.type)
        elif field.nullable:
            columns[field.name] = pa.array([None] * n_rows, type=field.type)
        else:  # pragma: no cover -- every non-nullable name is handled above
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


def test_write_creates_hive_partitions(paths: Paths) -> None:
    table = _sample_table(2)
    write_parcel_obs(table.to_pandas(), paths)
    root = paths.featurestore / "parcel_obs"
    assert (root / "state=Haryana" / "district=Ambala" / "season=2023").exists()
    assert (root / "state=Punjab" / "district=Sirsa" / "season=2024").exists()


def test_write_only_three_partition_levels(paths: Paths) -> None:
    # ADR-0014: state/district/season only -- no parcel_id or modality subfolder.
    table = _sample_table(1)
    write_parcel_obs(table.to_pandas(), paths)
    root = paths.featurestore / "parcel_obs"
    season_dir = root / "state=Haryana" / "district=Ambala" / "season=2023"
    files = list(season_dir.iterdir())
    assert files, "expected part-*.parquet directly under season="
    assert all(f.is_file() and f.suffix == ".parquet" for f in files)


def test_write_rejects_schema_mismatch(paths: Paths) -> None:
    df = pd.DataFrame({"not_a_real_column": [1, 2]})
    with pytest.raises((pa.ArrowInvalid, pa.ArrowTypeError, KeyError)):
        write_parcel_obs(df, paths)


def test_rewriting_a_season_replaces_only_that_seasons_files(paths: Paths) -> None:
    write_parcel_obs(_sample_table(1).to_pandas(), paths)
    season_dir = (
        paths.featurestore / "parcel_obs" / "state=Haryana" / "district=Ambala" / "season=2023"
    )
    first_files = set(season_dir.iterdir())
    write_parcel_obs(_sample_table(1).to_pandas(), paths)
    second_files = set(season_dir.iterdir())
    # overwrite_or_ignore: re-writing the same partition doesn't accumulate
    # ever-more part files.
    assert len(second_files) == len(first_files)
