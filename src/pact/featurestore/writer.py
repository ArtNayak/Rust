"""Hive-partitioned Parquet writer for `ParcelObservation` — M08, ADR-0014, T-044.

`write_parcel_obs` casts `df` against `schema.PARCEL_OBS_SCHEMA` (T-042) and
writes it under `paths.featurestore / "parcel_obs"`, partitioned
`state=<S>/district=<D>/season=<Y>/` (three levels only, per ADR-0014 — never
add `parcel_id`/`modality` as a fourth level, that's the "partition
explosion" alternative the ADR rejects). This enforces the schema's *types*
(a genuine mismatch raises) but not C-05's value-level invariants (dB/
reflectance ranges, NaN-only-where-permitted) — those are `validate.py`'s
job (T-045), deliberately not duplicated here.
"""

from __future__ import annotations

import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds

from pact.core.paths import Paths
from pact.featurestore.schema import PARCEL_OBS_SCHEMA

_PARTITIONING = ds.partitioning(
    pa.schema([("state", pa.string()), ("district", pa.string()), ("season", pa.int64())]),
    flavor="hive",
)


def write_parcel_obs(df: pd.DataFrame, paths: Paths) -> None:
    """Write `df` into the Hive-partitioned `ParcelObservation` store.

    Args:
        df: Rows matching `schema.PARCEL_OBS_SCHEMA` column-for-column
            (extra/missing/wrong-typed columns raise via `pa.Table.from_pandas`).
        paths: `core.paths.get_paths(cfg)`'s output — writes under
            `paths.featurestore / "parcel_obs"`.

    Raises:
        pyarrow.ArrowInvalid / ArrowTypeError: `df` doesn't conform to
            `PARCEL_OBS_SCHEMA` (missing column, extra column, or a value
            that can't cast to its declared type).
    """
    table = pa.Table.from_pandas(df, schema=PARCEL_OBS_SCHEMA, preserve_index=False)
    root = paths.featurestore / "parcel_obs"
    root.mkdir(parents=True, exist_ok=True)
    ds.write_dataset(
        table,
        base_dir=root,
        format="parquet",
        partitioning=_PARTITIONING,
        basename_template="part-{i}.parquet",
        # Re-running a write for a season replaces that season's own files
        # without touching other partitions' — never a full-store rebuild
        # for one season's data.
        existing_data_behavior="overwrite_or_ignore",
    )
