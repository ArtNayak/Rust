"""Administrative boundary acquisition — M02, T-014.

Downloads state/district/block boundary vector data from a single fixed
vintage (Q10 default, `08-OPEN-QUESTIONS.md`) into
`data/raw/groundtruth/boundaries/`, validates it, and flags districts
affected by reorganization during the study period.

Source is **geoBoundaries** (`geoboundaries.org`, gbOpen India release),
pinned to a specific git commit in `configs/data/groundtruth.yaml`
(`boundaries.vintage_commit`) so re-downloading later reproduces the exact
same file, never "whatever is current". Live-verified 2026-08-16: all
three levels are EPSG:4326, 100% valid, 0 empty geometries. India's
closest equivalent to "block" in this source is ADM3 ("Sub-District") —
recorded as a terminology bridge (block/tehsil/taluka/mandal all map here
regionally), not an exact nomenclature match.

`REORGANIZATION_EVENTS` is scoped to the six states Q2's default names
(Punjab, Haryana — primary; Himachal Pradesh, Uttarakhand, Madhya Pradesh,
Uttar Pradesh — generalization candidates), not all of India — a
task-relevant list, not a speculative nationwide one. Each entry was
verified two ways: an independent web source for the event itself, and a
direct inspection of the downloaded ADM2 file to confirm whether this
vintage already reflects it (`reflected_in_vintage`) — not assumed from
documentation claims.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from omegaconf import DictConfig

from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.core.manifest import hash_file
from pact.core.paths import get_paths

_HEADERS = {"User-Agent": "PACT-research-crawler/0.1 (wheat rust detection research)"}

# Recorded per Q10 ("a single fixed vintage... chosen in Phase 1 and
# recorded"). Matches configs/data/groundtruth.yaml's boundaries.* block —
# duplicated here (not read from cfg) because it describes what was
# actually downloaded and verified, independent of any future config edit.
BOUNDARY_VINTAGE: dict[str, str] = {
    "source": "geoboundaries_gbopen_ind",
    "commit": "9469f09",
    "build_date": "2023-12-12",
    "state_year_represented": "2011",
    "district_year_represented": "2021",
    "block_year_represented": "2018",
    "license": "ODbL 1.0 (district, block) / CC BY 2.5 IN (state)",
}

# Explicit, cited list of district reorganizations within the study period
# (Q3: 2018-2026) for the six candidate states (Q2 default). Verified via
# an independent web source per event, plus a direct check of the
# downloaded ADM2 (district) file to see whether this specific vintage
# already reflects the change (`reflected_in_vintage`).
REORGANIZATION_EVENTS: list[dict[str, str]] = [
    {
        "state": "Punjab",
        "district": "Malerkotla",
        "event_year": "2021",
        "description": "Created 2021-05-14, carved out of Sangrur district.",
        "reflected_in_vintage": "false",  # absent from ADM2 here; present only at ADM3 (block)
        "source": "Punjab govt notification; widely reported (e.g. Tribune India, May 2021).",
    },
    {
        "state": "Uttar Pradesh",
        "district": "Prayagraj",
        "event_year": "2018",
        "description": "Renamed from Allahabad, 2018-10-16 (UP cabinet decision, gazette notice).",
        "reflected_in_vintage": "false",  # ADM2 in this vintage still shows "Allahabad"
        "source": "UP government gazette notification, October 2018.",
    },
    {
        "state": "Uttar Pradesh",
        "district": "Ayodhya",
        "event_year": "2018",
        "description": "Renamed from Faizabad, 2018-11-06 (UP cabinet decision, gazette notice).",
        "reflected_in_vintage": "false",  # ADM2 in this vintage still shows "Faizabad"
        "source": "UP government gazette notification, November 2018.",
    },
    {
        "state": "Madhya Pradesh",
        "district": "Narmadapuram",
        "event_year": "2021",
        "description": "Renamed from Hoshangabad (MP government gazette notification, 2021).",
        "reflected_in_vintage": "false",  # ADM2 in this vintage still shows "Hoshangabad"
        "source": "MP government gazette notification, 2021.",
    },
    {
        "state": "Madhya Pradesh",
        "district": "Niwari",
        "event_year": "2018",
        "description": "Created 2018-10-01, carved out of Tikamgarh district.",
        "reflected_in_vintage": "true",  # ADM2 in this vintage already shows "Niwari"
        "source": "MP government notification, October 2018.",
    },
]
# Checked (web search, 2026-08-16), no reorganization found in 2018-2026
# for the remaining Q2-candidate states: Haryana (last split Charkhi Dadri,
# 2016 — before the study window), Himachal Pradesh, Uttarakhand.

_LEVELS = ("state", "district", "block")


def download_boundary(level: str, cfg: DictConfig, dest_dir: Path) -> Path:
    """Download one boundary level's GeoJSON to `dest_dir`, skipping the
    request if a file with the right size is already there (matches
    `collect.py`'s re-run-safe pattern).

    Args:
        level: `"state"`, `"district"`, or `"block"`.
        cfg: Composed config with `data.boundaries.levels.<level>.url`.
        dest_dir: Destination directory, created if missing.

    Returns:
        Path to the downloaded file.

    Raises:
        PactError: the request fails — this is a stage-level failure (only
            3 downloads total, no meaningful partial-success semantics),
            not a per-record quarantine case.
    """
    if level not in _LEVELS:
        raise PactError(
            f"Unknown boundary level: {level!r}",
            stage="groundtruth_boundaries",
            reason_code="bad_level",
        )
    url = cfg.data.boundaries.levels[level].url
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{level}.geojson"
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=120)
    except requests.RequestException as e:
        raise PactError(
            f"Failed to download {level} boundary from {url}: {e}",
            stage="groundtruth_boundaries",
            reason_code="download_failed",
        ) from e
    if not resp.ok:
        raise PactError(
            f"Failed to download {level} boundary from {url}: HTTP {resp.status_code}",
            stage="groundtruth_boundaries",
            reason_code="download_failed",
        )
    dest.write_bytes(resp.content)
    return dest


def load_boundaries(path: Path) -> gpd.GeoDataFrame:
    """Load and validate a boundary file.

    Args:
        path: Path to a vector file `geopandas.read_file` can open.

    Returns:
        The loaded `GeoDataFrame`, `EPSG:4326`, every geometry valid and
        non-empty.

    Raises:
        PactError: CRS is missing or is not `EPSG:4326` (storage CRS,
            `05-DATA-CONTRACTS.md`'s universal rule) — never silently
            assumed or reprojected; or any geometry is invalid or empty.
    """
    gdf = gpd.read_file(path)
    if gdf.crs is None or gdf.crs.to_epsg() != 4326:
        raise PactError(
            f"Boundary file {path} has unexpected CRS: {gdf.crs}",
            stage="groundtruth_boundaries",
            reason_code="unexpected_crs",
        )
    invalid = gdf[~gdf.geometry.is_valid]
    if not invalid.empty:
        names = invalid.get("shapeName", invalid.index).tolist()
        raise PactError(
            f"Boundary file {path} has {len(invalid)} invalid geometries: {names[:10]}",
            stage="groundtruth_boundaries",
            reason_code="invalid_geometry",
        )
    empty = gdf[gdf.geometry.is_empty]
    if not empty.empty:
        names = empty.get("shapeName", empty.index).tolist()
        raise PactError(
            f"Boundary file {path} has {len(empty)} empty geometries: {names[:10]}",
            stage="groundtruth_boundaries",
            reason_code="empty_geometry",
        )
    return gdf


def flag_reorganized_districts(cfg: DictConfig) -> pd.DataFrame:
    """`REORGANIZATION_EVENTS` whose `event_year` falls within the study
    period (`cfg.data.seasons.start` to `.end`, inclusive of the following
    calendar year since a Rabi season spans two).

    Args:
        cfg: Composed config with `data.seasons.{start,end}`.

    Returns:
        One row per matching event. Empty if none fall in the window.
    """
    start, end = int(cfg.data.seasons.start), int(cfg.data.seasons.end) + 1
    rows = [e for e in REORGANIZATION_EVENTS if start <= int(e["event_year"]) <= end]
    return pd.DataFrame(
        rows,
        columns=[
            "state",
            "district",
            "event_year",
            "description",
            "reflected_in_vintage",
            "source",
        ],
    )


def rank_districts(records: gpd.GeoDataFrame) -> pd.DataFrame:
    """Q2's data-driven district ranking (`08-OPEN-QUESTIONS.md`): rank
    districts on (a) number of ICAR-IIWBR rust observations, (b) Sentinel-1
    acquisition density, (c) wheat area fraction — T-105, fallback A
    (`00-PROJECT-BRIEF.md` §9).

    Only (a) is computable today: (b) needs `SceneInventory` (C-04, M03),
    not built until T-022+; (c) needs a wheat mask/crop map (T-038/T-039,
    P2), also not built. Both are reported as `None`, never fabricated
    (R7) — the same honesty precedent as `negatives.py`'s orbit/
    pass-direction fields.

    Args:
        records: C-01-shaped geocoded records (any subset, typically the
            full severity-normalized corpus). Ranking counts rows with
            `rust_type != "none"` — an explicit rust observation, not a
            "no rust" report or an ungeocoded/unreported one.

    Returns:
        One row per district with `rust_type != "none"` observations,
        columns `state`, `district`, `n_rust_observations`,
        `s1_acquisition_density` (`None`), `wheat_area_fraction` (`None`),
        `rank` (1 = most observations). Sorted by `n_rust_observations`
        descending, ties broken alphabetically by district for a
        deterministic, reviewable order. Empty if `records` has no
        positive rows.
    """
    empty_columns = [
        "state",
        "district",
        "n_rust_observations",
        "s1_acquisition_density",
        "wheat_area_fraction",
        "rank",
    ]
    if records.empty or "rust_type" not in records.columns:
        return pd.DataFrame(columns=empty_columns)
    positives = records[records["rust_type"] != "none"]
    if positives.empty:
        return pd.DataFrame(columns=empty_columns)
    counts = (
        positives.groupby(["state", "district"])
        .size()
        .reset_index(name="n_rust_observations")
        .sort_values(["n_rust_observations", "district"], ascending=[False, True])
        .reset_index(drop=True)
    )
    counts["s1_acquisition_density"] = None
    counts["wheat_area_fraction"] = None
    counts["rank"] = counts.index + 1
    return counts


def acquire_boundaries(cfg: DictConfig) -> dict[str, gpd.GeoDataFrame]:
    """Download, validate, and load all three boundary levels.

    Writes `data/raw/groundtruth/boundaries/manifest.csv` (one row per
    level: vintage, URL, checksum, feature count) — raw-stage bookkeeping,
    not a `05-DATA-CONTRACTS.md` contract, same scoping as `collect.py`'s
    `manifest.csv`.

    Args:
        cfg: Composed config with `data.boundaries.*`.

    Returns:
        `{"state": gdf, "district": gdf, "block": gdf}`.
    """
    logger = get_logger(__name__)
    dest_dir = get_paths(cfg).raw / "groundtruth" / "boundaries"
    result: dict[str, gpd.GeoDataFrame] = {}
    manifest_rows = []
    for level in _LEVELS:
        path = download_boundary(level, cfg, dest_dir)
        gdf = load_boundaries(path)
        result[level] = gdf
        logger.info("Loaded %d %s boundary features from %s", len(gdf), level, path)
        manifest_rows.append(
            {
                "level": level,
                "url": cfg.data.boundaries.levels[level].url,
                "vintage_commit": BOUNDARY_VINTAGE["commit"],
                "local_path": str(path),
                "checksum_sha256": hash_file(path),
                "n_features": len(gdf),
            }
        )
    pd.DataFrame(manifest_rows).to_csv(dest_dir / "manifest.csv", index=False)
    return result
