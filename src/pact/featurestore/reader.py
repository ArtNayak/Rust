"""Partition-pruned Parquet reader for `ParcelObservation` — M08, ADR-0014, T-044.

`read_parcel_obs` pushes `district`/`season` filters down to
`pyarrow.dataset` so only matching partition files are opened at all (ADR-
0014's whole point — file-level pruning, not "read everything then filter").
`parcels` is not a partition key (three levels only), so it's applied after
the scan.
"""

from __future__ import annotations

import pandas as pd
import pyarrow.dataset as ds

from pact.core.paths import Paths
from pact.featurestore.writer import _PARTITIONING


def read_parcel_obs(
    paths: Paths,
    districts: list[str] | None = None,
    seasons: list[int] | None = None,
    parcels: list[str] | None = None,
) -> pd.DataFrame:
    """Read `ParcelObservation` rows, pruning partitions by `districts`/`seasons`.

    Args:
        paths: `core.paths.get_paths(cfg)`'s output.
        districts: Restrict to these districts (a partition key — pruned at
            the file level, not read-then-filtered). `None` reads all.
        seasons: Restrict to these seasons (a partition key, same pruning).
        parcels: Restrict to these `parcel_id`s. Not a partition key —
            applied after the scan.

    Returns:
        Matching rows, arrow-backed dtypes (`pd.ArrowDtype`) preserved
        exactly as written — see `writer.py`'s module docstring for why a
        plain `to_pandas()` would silently lose that fidelity.
    """
    root = paths.featurestore / "parcel_obs"
    dataset = ds.dataset(root, format="parquet", partitioning=_PARTITIONING)

    filter_expr = None
    if districts is not None:
        filter_expr = ds.field("district").isin(districts)
    if seasons is not None:
        season_expr = ds.field("season").isin(seasons)
        filter_expr = season_expr if filter_expr is None else filter_expr & season_expr

    table = dataset.to_table(filter=filter_expr)
    df = table.to_pandas(types_mapper=pd.ArrowDtype)

    if parcels is not None:
        df = df[df["parcel_id"].isin(parcels)].reset_index(drop=True)
    return df
