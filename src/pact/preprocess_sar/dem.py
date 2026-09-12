"""DEM acquisition and void filling — M04, ADR-0028, T-026.

`terrain.py`'s `terrain_flatten` always took a DEM as a given input;
nothing acquired one. `acquire_dem` downloads the Copernicus DEM GLO-30
tiles covering an AOI (public, unauthenticated AWS Open Data — confirmed
via `WebSearch`/`WebFetch` against registry.opendata.aws/copernicus-dem
and both products' own `readme.html`, not assumed), mosaics them,
identifies voids, and fills them from the co-located GLO-90 product
(the "coarser source" the module spec already names). Any tile that
can't be fetched is quarantined by id, never silently skipped without a
record (ADR-0028).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import requests
from numpy.typing import NDArray
from omegaconf import DictConfig
from rasterio.enums import Resampling
from rasterio.merge import merge as rasterio_merge
from rasterio.warp import reproject
from requests.adapters import HTTPAdapter
from shapely.geometry import MultiPolygon, Polygon

from pact.core.constants import STAC_RETRY_POLICY
from pact.core.exceptions import PactError

# Both confirmed via WebFetch against each product's own readme.html —
# GLO-30's numeric code is "10", GLO-90's is "30" (arc-second labels the
# vendor uses; not literal 10/30 arcsec at these ground resolutions).
_GLO30_BUCKET = "copernicus-dem-30m"
_GLO90_BUCKET = "copernicus-dem-90m"
_GLO30_CODE = "10"
_GLO90_CODE = "30"

_NODATA = -32767.0  # Copernicus DEM's documented fill value


def _tile_id(lat: int, lon: int) -> str:
    """1x1deg Copernicus DEM tile id for the cell whose SW corner is (lat, lon)."""
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    return f"{ns}{abs(lat):02d}_00_{ew}{abs(lon):03d}_00"


def tiles_for_aoi(aoi: Polygon | MultiPolygon) -> list[str]:
    """Every 1x1deg Copernicus DEM tile id whose grid cell overlaps `aoi`.

    Per-part bounds for a `MultiPolygon`, not the bbox of the whole thing:
    found live, 2026-09-13 — a scattered multi-district region (19 districts,
    Himachal Pradesh to Karnataka) unioned into one `aoi` has a bounding box
    spanning nearly all of India (209 tiles), when the districts themselves
    are small and need a small fraction of that. Each part's own bbox is
    still used (not the exact polygon) — a tile only slightly outside a
    single district is harmless (same tradeoff `03_preprocess.py`'s own
    `_clip_tif_to_aoi` makes, OBS-023), but bbox-of-the-*union* across
    far-apart parts is not the same kind of slight overestimate.

    Args:
        aoi: Area of interest, EPSG:4326.

    Returns:
        Tile ids, e.g. `["N30_00_E075_00", "N30_00_E076_00"]`, deduplicated
        and sorted (a `MultiPolygon` whose parts are tile-adjacent would
        otherwise repeat an id once per part).
    """
    parts = aoi.geoms if isinstance(aoi, MultiPolygon) else [aoi]
    tiles: set[str] = set()
    for part in parts:
        minx, miny, maxx, maxy = part.bounds
        lats = range(math.floor(miny), math.ceil(maxy))
        lons = range(math.floor(minx), math.ceil(maxx))
        tiles.update(_tile_id(lat, lon) for lat in lats for lon in lons)
    return sorted(tiles)


def _tile_url(tile_id: str, bucket: str, code: str) -> str:
    key = f"Copernicus_DSM_COG_{code}_{tile_id}_DEM"
    return f"https://{bucket}.s3.amazonaws.com/{key}/{key}.tif"


def _http_session() -> requests.Session:
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=STAC_RETRY_POLICY))
    return session


def _download_tile(tile_id: str, bucket: str, code: str, dest_dir: Path) -> Path:
    """Fetch one anonymous, public DEM tile, skipping if already on disk.

    Raises:
        PactError (`reason_code="dem_tile_unavailable"`): the tile doesn't
            exist at this source (e.g. an ocean-only or unreleased cell)
            or the request otherwise failed.
    """
    path = dest_dir / f"{tile_id}.tif"
    if path.exists():
        return path
    url = _tile_url(tile_id, bucket, code)
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        with _http_session().get(url, stream=True, timeout=60) as response:
            if not response.ok:
                raise PactError(
                    f"DEM tile unavailable: HTTP {response.status_code} for {tile_id} ({url})",
                    stage="preprocess_sar",
                    record_id=tile_id,
                    reason_code="dem_tile_unavailable",
                )
            with path.open("wb") as f:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    f.write(chunk)
    except requests.RequestException as exc:
        path.unlink(missing_ok=True)
        raise PactError(
            f"DEM tile fetch failed for {tile_id}: {exc}",
            stage="preprocess_sar",
            record_id=tile_id,
            reason_code="dem_tile_unavailable",
        ) from exc
    # `path.exists()` above is the resume/skip check on every future call --
    # an unverified partial write (e.g. a dropped connection that completes
    # the HTTP response without raising, T-110) would cache a corrupt tile
    # forever. Verify it actually opens as a raster before trusting it.
    try:
        with rasterio.open(path):
            pass
    except rasterio.errors.RasterioIOError as exc:
        path.unlink(missing_ok=True)
        raise PactError(
            f"DEM tile fetch for {tile_id} produced an unreadable file (truncated?): {exc}",
            stage="preprocess_sar",
            record_id=tile_id,
            reason_code="dem_tile_corrupt",
        ) from exc
    return path


def detect_voids(dem: NDArray[Any], nodata: float) -> NDArray[np.bool_]:
    """Boolean mask of `dem` pixels equal to `nodata` — never silently averaged over."""
    return dem == nodata


def fill_voids(
    dem: NDArray[Any], void_mask: NDArray[np.bool_], coarse_dem: NDArray[Any]
) -> NDArray[Any]:
    """Replace `dem`'s void pixels with `coarse_dem`'s co-located values.

    `coarse_dem` must already be the same shape as `dem` (resampled onto
    `dem`'s grid by the caller) — same "caller pre-aligns inputs"
    convention as `terrain.terrain_flatten`.

    Returns:
        A new array; `dem` is not modified in place.
    """
    filled = dem.copy()
    filled[void_mask] = coarse_dem[void_mask]
    return filled


@dataclass(frozen=True)
class DemResult:
    """`acquire_dem`'s output — T-026's DoD: coverage, voids, and what was flagged."""

    path: Path
    n_void_pixels: int
    n_filled_pixels: int
    quarantined_tiles: list[str]


def _mosaic(tile_paths: list[Path]) -> tuple[NDArray[Any], Any, Any]:
    """Merge `tile_paths` into one array. Returns `(array_2d, transform, crs)`."""
    sources = [rasterio.open(p) for p in tile_paths]
    try:
        mosaic, transform = rasterio_merge(sources)
    finally:
        for src in sources:
            src.close()
    return mosaic[0], transform, sources[0].crs if sources else None


def acquire_dem(aoi: Polygon | MultiPolygon, dest: Path, cfg: DictConfig) -> DemResult:
    """Acquire a void-filled Copernicus DEM covering `aoi`, written to `dest`.

    Downloads every GLO-30 tile `tiles_for_aoi(aoi)` names, mosaics them,
    and detects voids (`nodata`-valued pixels). If any voids exist,
    downloads the same footprint's GLO-90 tiles, resamples that mosaic
    onto the GLO-30 grid, and fills the voids from it (ADR-0028: never
    fabricated — a void GLO-90 can't fill stays void, flagged, not
    guessed). Any single tile fetch failure (either resolution) is
    quarantined by id and does not abort the AOI.

    Args:
        aoi: Area of interest, EPSG:4326. A `MultiPolygon` (e.g. a
            multi-district region's `unary_union`) is tiled per-part, not
            by its overall bounding box — see `tiles_for_aoi`.
        dest: Output GeoTIFF path — 2 bands, `elevation_m` (float32) and
            `void_filled_flag` (uint8, 1 where GLO-30 was void, filled or
            not).
        cfg: Composed config — declared for consistency with M03's
            `search_s1`/`search_s2`/`download_scenes`; unused here (tile
            cache directory is `dest.parent`, same precedent).

    Returns:
        `DemResult` — path, void/filled pixel counts, quarantined tile ids.

    Raises:
        PactError (`reason_code="dem_no_coverage"`): every GLO-30 tile for
            this AOI failed — nothing exists to represent it with at all
            (a stage-level failure, ADR-0028 rule 3, not a partial void).
    """
    cache_dir = dest.parent
    quarantined: list[str] = []

    fine_paths: list[Path] = []
    for tile_id in tiles_for_aoi(aoi):
        try:
            fine_paths.append(_download_tile(tile_id, _GLO30_BUCKET, _GLO30_CODE, cache_dir))
        except PactError:
            quarantined.append(tile_id)

    if not fine_paths:
        raise PactError(
            f"No Copernicus DEM GLO-30 tile available for this AOI (tried {quarantined}).",
            stage="preprocess_sar",
            reason_code="dem_no_coverage",
        )

    dem, transform, crs = _mosaic(fine_paths)
    void_mask = detect_voids(dem, _NODATA)
    n_void = int(void_mask.sum())

    filled = dem
    n_filled = 0
    if n_void:
        coarse_paths: list[Path] = []
        for tile_id in tiles_for_aoi(aoi):
            try:
                coarse_paths.append(_download_tile(tile_id, _GLO90_BUCKET, _GLO90_CODE, cache_dir))
            except PactError:
                quarantined.append(f"{tile_id}(90m)")

        if coarse_paths:
            coarse_dem, coarse_transform, coarse_crs = _mosaic(coarse_paths)
            coarse_resampled = np.empty_like(dem)
            reproject(
                source=coarse_dem,
                destination=coarse_resampled,
                src_transform=coarse_transform,
                src_crs=coarse_crs,
                dst_transform=transform,
                dst_crs=crs,
                resampling=Resampling.bilinear,
            )
            filled = fill_voids(dem, void_mask, coarse_resampled)
            still_void = detect_voids(filled, _NODATA) & void_mask
            n_filled = n_void - int(still_void.sum())

    dest.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        dest,
        "w",
        driver="GTiff",
        height=filled.shape[0],
        width=filled.shape[1],
        count=2,
        dtype="float32",
        crs=crs,
        transform=transform,
        nodata=_NODATA,
    ) as out:
        out.write(filled.astype("float32"), 1)
        out.write(void_mask.astype("uint8"), 2)
        out.set_band_description(1, "elevation_m")
        out.set_band_description(2, "void_filled_flag")

    return DemResult(
        path=dest, n_void_pixels=n_void, n_filled_pixels=n_filled, quarantined_tiles=quarantined
    )
