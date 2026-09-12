"""Scene inventory — M03, T-023.

`build_inventory` turns `stac.py`'s `SceneMeta` search results into a C-04
(`SceneInventory`)-shaped `DataFrame`. `filter_inventory` narrows it by
orbit/mode/polarization/cloud cover, config-driven per T-023's DoD.

No Parquet I/O here — M03's public API declares no inventory writer/reader
(unlike M08's `write_parcel_obs`/`read_parcel_obs` for C-05); persisting to
`data/raw/{sentinel1,sentinel2}/inventory.parquet` is for whichever task
next needs it on disk.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from omegaconf import DictConfig

from pact.acquisition.revisit import constellation_regime
from pact.acquisition.stac import SceneMeta
from pact.core.logging import get_logger

_INVENTORY_COLUMNS = [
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
    "sar_status",
    "sar_output_path",
    "sar_quarantine_reason",
    "opt_status",
    "opt_output_path",
    "opt_quarantine_reason",
]

# C-04's `download_status` enum has no core.types StrEnum backing it (same
# precedent as SceneMeta.sensor: a plain-string domain, not a cross-cutting
# enum) -- named here so "pending" isn't a bare magic string.
_DOWNLOAD_STATUS_PENDING = "pending"


def build_inventory(scenes: list[SceneMeta]) -> pd.DataFrame:
    """Build a `SceneInventory` (C-04) from search results.

    Args:
        scenes: `SceneMeta`s from `search_s1`/`search_s2` (T-022), one or
            both sensors mixed freely -- each row carries its own `sensor`.

    Returns:
        C-04-shaped `DataFrame`. `download_status` is `"pending"` and
        `checksum`/`quarantine_reason` are null for every row -- nothing
        has been downloaded yet (`download_scenes`, T-025, advances these).
        `constellation_regime` is derived per row via
        `revisit.constellation_regime`, never hand-set (C-04 invariant).
        Duplicate `scene_id`s (C-04's PK) are de-duplicated, keeping the
        first occurrence -- e.g. the same scene returned by two overlapping
        AOI queries.
    """
    logger = get_logger(__name__)
    if not scenes:
        return pd.DataFrame(columns=_INVENTORY_COLUMNS)

    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    n_duplicate = 0
    for scene in scenes:
        if scene.scene_id in seen:
            n_duplicate += 1
            continue
        seen.add(scene.scene_id)
        rows.append(
            {
                "scene_id": scene.scene_id,
                "platform": scene.platform,
                "sensor": scene.sensor,
                "acquisition_time": scene.acquisition_time,
                "relative_orbit": scene.relative_orbit,
                "pass_direction": scene.pass_direction.value if scene.pass_direction else None,
                "mode": scene.mode,
                "polarizations": scene.polarizations,
                "tile_id": scene.tile_id,
                "cloud_cover_pct": scene.cloud_cover_pct,
                "footprint": scene.footprint,
                "constellation_regime": constellation_regime(scene.acquisition_time.date()),
                "download_status": _DOWNLOAD_STATUS_PENDING,
                "checksum": None,
                "quarantine_reason": None,
                # M04 (T-030) fields -- unset until process_batch touches this
                # row; distinct from the download-stage fields above (C-04).
                "sar_status": None,
                "sar_output_path": None,
                "sar_quarantine_reason": None,
                # M05 (T-033) fields -- same convention, unset until
                # preprocess_optical.chain.process_batch touches this row.
                "opt_status": None,
                "opt_output_path": None,
                "opt_quarantine_reason": None,
            }
        )
    if n_duplicate:
        logger.info("build_inventory: dropped %d duplicate scene_id row(s) (C-04 PK).", n_duplicate)
    return pd.DataFrame(rows, columns=_INVENTORY_COLUMNS)


def filter_inventory(inv: pd.DataFrame, cfg: DictConfig) -> pd.DataFrame:
    """Filter a `SceneInventory` by orbit, mode, polarization, cloud cover.

    Criteria come from `cfg.data.inventory_filter`; any left `null` is a
    no-op (default: keep everything -- no scientific threshold is fixed at
    this phase, `PROGRESS.md` T-023). Mode/polarization/pass-direction
    filters apply only to `sensor == "sar"` rows; cloud cover only to
    `sensor == "optical"` rows; relative-orbit applies to both. Never drops
    the `relative_orbit` *column* (ADR-0012 stratification key) -- only
    optionally narrows rows by it.

    `pass_directions` (SAR-only, values are `PassDirection`'s short codes
    `"asc"`/`"desc"`) is G5's OBS-029 resolution: T-028's GCP+cosine
    terrain-flattening approximation fails on descending orbits over flat
    terrain (`gamma0_implausible`). Restricting to `["asc"]` is the
    documented restriction G5's own criterion permits in place of a
    geometry fix (`03-PHASES.md` P5 entry).

    Args:
        inv: C-04-shaped `DataFrame` (`build_inventory`'s output).
        cfg: Composed config with `data.inventory_filter`.

    Returns:
        The filtered rows, same columns, index reset.
    """
    if not len(inv):
        return inv

    filters = cfg.data.get("inventory_filter", {})
    keep = pd.Series(True, index=inv.index)
    is_sar = inv["sensor"] == "sar"
    is_optical = inv["sensor"] == "optical"

    orbits = filters.get("relative_orbits")
    if orbits:
        keep &= inv["relative_orbit"].isin(list(orbits))

    modes = filters.get("modes")
    if modes:
        keep &= ~is_sar | inv["mode"].isin(list(modes))

    pols = filters.get("polarizations")
    if pols:
        wanted = set(pols)
        keep &= ~is_sar | inv["polarizations"].apply(lambda p: bool(p) and wanted.issubset(set(p)))

    directions = filters.get("pass_directions")
    if directions:
        keep &= ~is_sar | inv["pass_direction"].isin(list(directions))

    max_cloud = filters.get("max_cloud_cover_pct")
    if max_cloud is not None:
        # Coerce first: missing cloud data (None on a SAR row, or an
        # optical row CDSE didn't report it for) compares as NaN, never
        # raises, and is excluded rather than assumed acceptable (ADR-0028
        # spirit) when a threshold is actually configured.
        cloud = pd.to_numeric(inv["cloud_cover_pct"], errors="coerce")
        keep &= ~is_optical | (cloud <= max_cloud)

    return inv[keep].reset_index(drop=True)
