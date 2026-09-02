"""Wheat-mask training-label assembly — M07, ADR-0006, T-038.

Assembles `labels: gpd.GeoDataFrame` for `cropmask.fit_wheat_classifier`
(M07's declared consumer). This module didn't exist in the original spec —
assembling `labels` was never assigned anywhere; `fit_wheat_classifier` just
took it as a given input. Added 2026-08-21 by amendment (`01-ARCHITECTURE.md`,
`02-MODULES.md`, `05-DATA-CONTRACTS.md` C-15, `PROGRESS.md` T-038).

Two label sources, per Q7/Q8 (`08-OPEN-QUESTIONS.md`):

- `assemble_worldcereal_labels` — a real public crop map (Q7's primary path):
  ESA WorldCereal's 2021 scaled-final point product
  (`world_cereals_scaled_final_all.geoparquet`, `data.source.coop/streambatch/
  worldcereal` — real, live-downloaded and spatially verified this session).
  The raw 10m raster products are real too, but the `wintercereals`
  classification alone is an 18.5GB single Zenodo zip with no server-side
  `Range` support (live-verified: a `Range: bytes=0-1023` GET still returns
  HTTP 200 with the full `content-length`), so a partial `/vsizip/vsicurl/`
  read isn't viable and a full download isn't practical here. Its `Crop`
  column only carries positive crop-type detections (`Winter Cereals`,
  `Maize`) — no explicit non-crop/fallow negative class — so this gives a
  real wheat-proxy positive class and a real but narrow (Maize-only)
  negative class, recorded honestly via `label_confidence_note`, not a full
  wheat-vs-everything-else negative set (R7: no fabricated coverage).
  Covers season 2021 only — WorldCereal has no other year's product.
- `sample_label_candidates` — Q8's manual-labelling fallback for every other
  season. Draws candidate points from a real seasonal composite
  (`preprocess_optical.composites.seasonal_composite`'s output), NDVI-
  stratified into likely-wheat/likely-non-wheat halves so a human reviewer
  sees a roughly balanced candidate set, per Q8's "~100/~100". `label` is
  left `None` — the actual class call needs real human visual judgement on
  real imagery, which this function cannot supply itself (fabricating it
  would be exactly the imputation R7 forbids).

`split_holdout` and `write_label_manifest` are source-agnostic: a stratified
holdout split (Q8: 30%) and a per-season source/status record (mirrors
`data/raw/groundtruth/boundaries/manifest.csv`'s convention).

**`label_source="claude_visual_review"`** (season 2019, Ambala, 2026-08-25):
not a function in this module -- a one-off, non-reproducible visual review
Claude performed directly on `sample_label_candidates`' real output,
operator-authorized after the operator found the composite crops alone too
low-resolution to judge. Cross-referenced real ESRI World Imagery (~0.8m/px,
live-fetched, keyless) for field geometry/land-cover type against the real
in-season NDVI for vegetation state; genuinely ambiguous points left
unlabelled rather than guessed. Explicitly **not** `"manual"` in C-15
(`05-DATA-CONTRACTS.md`) -- that value is reserved for an independent human
reviewer, and this is not that. Full methodology, the reasoned index lists,
and the self-test (how often the review disagreed with the trivial
NDVI-pool-membership guess) are recorded in `PROGRESS.md` T-038, not
reproduced here since there is no function to document.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import rasterio
import rasterio.transform
import shapely.wkb
from omegaconf import DictConfig
from shapely.geometry import Point

from pact.core.constants import CANDIDATE_HIGH_NDVI_THRESHOLD, CANDIDATE_LOW_NDVI_THRESHOLD
from pact.core.exceptions import MissingDataError, PactError

_STAGE = "parcels"

# WorldCereal's scaled-final product only names these two crop classes in
# its India rows (live-verified this session) -- "Winter Cereals" is
# wheat+barley+rye combined (WorldCereal's own class definition), the
# closest available wheat proxy; "Maize" is a real, if narrow, negative.
_WORLDCEREAL_WHEAT_PROXY_CLASSES = frozenset({"Winter Cereals"})
_WORLDCEREAL_LABEL_SOURCE = "worldcereal_wintercereals_2021_scaled_v1"
_WORLDCEREAL_SEASON = 2021
_WORLDCEREAL_CAVEAT = (
    "WorldCereal 'Winter Cereals' combines wheat+barley+rye (not wheat-specific); "
    "'Crop' column has no explicit non-crop/fallow negative class, only other "
    "positive crop-type detections (here: Maize) -- see PROGRESS.md T-038."
)

_C15_COLUMNS = [
    "label_id",
    "state",
    "district",
    "season",
    "geometry",
    "label",
    "label_source",
    "label_confidence_note",
    "label_confidence",
    "crop_raw",
    "ndvi",
    "split",
]


def assemble_worldcereal_labels(
    geoparquet_path: Path, districts: gpd.GeoDataFrame, season: int, cfg: DictConfig
) -> gpd.GeoDataFrame:
    """Real 2021 wheat-proxy labels from WorldCereal's scaled-final product.

    Args:
        geoparquet_path: Local path to `world_cereals_scaled_final_all.geoparquet`
            (`data.source.coop/streambatch/worldcereal`).
        districts: Study districts, EPSG:4326, with `district` and `state`
            columns (e.g. `groundtruth.boundaries.load_boundaries`'s output,
            joined to a state name).
        season: Must be `2021` — the only season this product covers.
        cfg: Composed config; unused (matches `02-MODULES.md`'s declared M07
            signature convention, same as `acquisition.stac.search_s2`).

    Returns:
        C-15-shaped `GeoDataFrame`: one row per matched point within
        `districts`, `label` 1 (Winter Cereals) or 0 (Maize),
        `label_source="worldcereal_wintercereals_2021_scaled_v1"`.

    Raises:
        PactError: `season != 2021` (`reason_code="unsupported_season"`) —
            this source has no other year's product; never silently reused
            for a different season.
    """
    if season != _WORLDCEREAL_SEASON:
        raise PactError(
            f"assemble_worldcereal_labels: season={season} requested but this "
            f"product only covers {_WORLDCEREAL_SEASON}.",
            stage=_STAGE,
            reason_code="unsupported_season",
        )

    pf = pq.ParquetFile(geoparquet_path)
    tables = []
    for i in range(pf.num_row_groups):
        t = pf.read_row_group(i, columns=["Crop", "Country (Admin 0)", "geometry"])
        mask = pc.equal(t.column("Country (Admin 0)"), "India")
        filtered = t.filter(mask)
        if filtered.num_rows:
            tables.append(filtered)

    if not tables:
        return gpd.GeoDataFrame(columns=_C15_COLUMNS, geometry="geometry", crs="EPSG:4326")

    india = pa.concat_tables(tables)
    geoms = [shapely.wkb.loads(g) for g in india.column("geometry").to_pylist()]
    points = gpd.GeoDataFrame(
        {"crop_raw": india.column("Crop").to_pylist()}, geometry=geoms, crs="EPSG:4326"
    )

    parts = []
    for _, dist in districts.iterrows():
        within = points[points.intersects(dist.geometry)].copy()
        if within.empty:
            continue
        within = within.reset_index(drop=True)
        within["label_id"] = [f"{season}_{dist['district']}_{j}" for j in within.index]
        within["state"] = dist["state"]
        within["district"] = dist["district"]
        within["season"] = season
        within["label"] = within["crop_raw"].isin(_WORLDCEREAL_WHEAT_PROXY_CLASSES).astype("int8")
        within["label_source"] = _WORLDCEREAL_LABEL_SOURCE
        within["label_confidence_note"] = _WORLDCEREAL_CAVEAT
        # C-15 `label_confidence` (T-039/OBS-022): WorldCereal is a real crop
        # map -- the note above is a systematic class-definition caveat, not a
        # per-label uncertainty flag. Every row is a high-confidence label.
        within["label_confidence"] = "high"
        within["ndvi"] = None
        within["split"] = None
        parts.append(within)

    if not parts:
        return gpd.GeoDataFrame(columns=_C15_COLUMNS, geometry="geometry", crs="EPSG:4326")

    result = pd.concat(parts, ignore_index=True)
    return gpd.GeoDataFrame(result[_C15_COLUMNS], geometry="geometry", crs="EPSG:4326")


def sample_label_candidates(
    composite_path: Path,
    district: str,
    state: str,
    season: int,
    cfg: DictConfig,
    n: int = 200,
    seed: int = 0,
) -> gpd.GeoDataFrame:
    """Candidate points from a real composite for manual wheat/non-wheat labelling.

    Draws up to `n` points (Q8: "~200 parcels per season"), split evenly
    between two NDVI pools: below `core.constants.CANDIDATE_LOW_NDVI_THRESHOLD`
    (likely bare/water/built — a real non-wheat candidate) and above
    `CANDIDATE_HIGH_NDVI_THRESHOLD` (likely dense vegetation — a real
    wheat-leaning candidate). Absolute thresholds, not a rank-based
    top-half/bottom-half split — T-038's live pilot found rank-based
    splitting picks a visually indistinguishable "low" pool in a
    densely-cultivated district, where even the bottom half of pixels is
    still mostly cropland, just slightly less peak-green (OBS-021,
    `PROGRESS.md`). If a pool has fewer than `n // 2` real pixels past its
    threshold, this returns fewer than `n` rows rather than padding it with
    borderline pixels that wouldn't actually be distinguishable by eye.
    `label` is left `None` here regardless — filling it in requires real
    visual judgement on the composite this function cannot supply itself
    (R7 — fabricating it would be imputed ground truth, not a shortcut).

    Args:
        composite_path: `preprocess_optical.composites.seasonal_composite`'s
            output GeoTIFF (has an `ndvi` band, T-033's band-description
            convention).
        district, state, season: This composite's own district/state/season
            — carried onto every candidate row (C-15's non-null columns).
        cfg: Composed config; unused (declared-signature convention, as above).
        n: Total candidate points, split evenly wheat-leaning/non-wheat-leaning.
        seed: Explicit seed (`07-CONVENTIONS.md` §4 — no unseeded randomness).

    Returns:
        C-15-shaped `GeoDataFrame`, `label=None`, `label_source="manual_pending"`,
        `ndvi` populated, up to `n` rows (fewer if either NDVI pool has fewer
        than `n // 2` real pixels past its threshold).

    Raises:
        PactError: the composite has no `ndvi` band (`reason_code="missing_ndvi_band"`).
        MissingDataError: the composite has zero valid (non-NaN) NDVI pixels
            (`reason_code="no_valid_pixels"`).
    """
    with rasterio.open(composite_path) as src:
        names = list(src.descriptions)
        if "ndvi" not in names:
            raise PactError(
                f"{composite_path}: no 'ndvi' band among {names}.",
                stage=_STAGE,
                record_id=str(composite_path),
                reason_code="missing_ndvi_band",
            )
        ndvi = src.read(names.index("ndvi") + 1)
        transform = src.transform
        crs = src.crs

    valid_rows, valid_cols = np.where(~np.isnan(ndvi))
    if len(valid_rows) == 0:
        raise MissingDataError(
            f"{composite_path}: no valid (non-NaN) NDVI pixels.",
            stage=_STAGE,
            record_id=str(composite_path),
            reason_code="no_valid_pixels",
        )
    ndvi_valid = ndvi[valid_rows, valid_cols]
    low_pool = np.flatnonzero(ndvi_valid < CANDIDATE_LOW_NDVI_THRESHOLD)
    high_pool = np.flatnonzero(ndvi_valid > CANDIDATE_HIGH_NDVI_THRESHOLD)

    rng = np.random.default_rng(seed)
    half = n // 2
    low_pick = rng.choice(low_pool, size=min(half, len(low_pool)), replace=False)
    high_pick = rng.choice(high_pool, size=min(n - half, len(high_pool)), replace=False)
    picked = np.concatenate([low_pick, high_pick]).astype(int)

    rows = []
    for j, idx in enumerate(picked):
        r, c = int(valid_rows[idx]), int(valid_cols[idx])
        x, y = rasterio.transform.xy(transform, r, c)
        rows.append(
            {
                "label_id": f"{season}_{district}_pending_{j}",
                "state": state,
                "district": district,
                "season": season,
                "geometry": Point(x, y),
                "label": None,
                "label_source": "manual_pending",
                "label_confidence_note": None,
                # C-15 `label_confidence` is null until a real label is filled
                # in (same rule as `label` and `split`).
                "label_confidence": None,
                "crop_raw": None,
                "ndvi": float(ndvi_valid[idx]),
                "split": None,
            }
        )
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs=crs)
    return gdf.to_crs("EPSG:4326")


def split_holdout(
    labels: gpd.GeoDataFrame, holdout_frac: float, seed: int
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Stratified train/holdout split, by `label` (Q8: 30% held out for the accuracy report).

    Args:
        labels: C-15-shaped, every row's `label` non-null.
        holdout_frac: Fraction held out, per class (`label` value).
        seed: Explicit seed.

    Returns:
        `(train, holdout)`, each a copy of `labels`'s matching rows, `split`
        set to `"train"`/`"holdout"` accordingly.

    Raises:
        MissingDataError: any row has `label` null (`manual_pending`) — a
            holdout split over an unlabelled row is meaningless
            (`reason_code="unlabelled_rows"`).
    """
    n_null = int(labels["label"].isna().sum())
    if n_null:
        raise MissingDataError(
            f"split_holdout: {n_null} row(s) have label=None (manual_pending) — "
            "fill in real labels before splitting.",
            stage=_STAGE,
            reason_code="unlabelled_rows",
        )
    rng = np.random.default_rng(seed)
    holdout_ids = []
    for _, group in labels.groupby("label"):
        n_hold = round(len(group) * holdout_frac)
        picked = rng.choice(group.index.to_numpy(), size=n_hold, replace=False)
        holdout_ids.extend(picked.tolist())
    holdout_mask = labels.index.isin(holdout_ids)
    train = labels.loc[~holdout_mask].copy()
    holdout = labels.loc[holdout_mask].copy()
    train["split"] = "train"
    holdout["split"] = "holdout"
    return train, holdout


def write_label_manifest(rows: list[dict[str, object]], path: Path) -> None:
    """Write the per-season label-source manifest (Q7/Q8's "source recorded per season").

    Same convention as `data/raw/groundtruth/boundaries/manifest.csv`: one
    row per season, so a later reader sees exactly where each season's
    labels came from without opening the label parquet itself.

    Args:
        rows: One dict per season, e.g. `{"season": 2021, "source": "...",
            "status": "...", "n_positive": 0, "n_negative": 0, "n_pending":
            0, "notes": "..."}`.
        path: Output CSV path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)
