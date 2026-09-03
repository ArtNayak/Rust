"""Seasonal optical composites — M05, ADR-0008, T-034.

# NOTE: composites are used ONLY for crop masking and parcel segmentation
# (M07). They are NEVER used as model input -- ADR-0008 forbids temporal
# compositing anywhere in the modelling path. Enforced by a static-import
# test (`tests/unit/test_import_rules.py`), since nothing in the modelling
# path (M11/M13/M14) exists yet to runtime-test against.

`seasonal_composite` takes a list of `process_scene`'s own output paths
(T-033's already masked/resampled/index-augmented interim GeoTIFFs -- not raw
SAFE products, reusing what's already computed rather than re-deriving it)
and reduces them, per pixel per band, with a **nanmedian** across the scene
(time) dimension. Median is standard cloud-robust seasonal-compositing
practice, and matches ADR-0006's "multi-date Sentinel-2 seasonal composite"
(the real consumer, the wheat-mask classifier -- M07, unbuilt as of this
task). Not config-driven: a fixed algorithmic choice, same bar as
`indices.py`'s `_safe_div` NaN convention.

**Grid alignment, explicit, never assumed.** Each scene's own `process_scene`
output was reprojected from *that scene's own* native footprint (T-033's
`chain.process_scene`), so two scenes covering the same tile -- or, more to
the point, adjacent MGRS tiles of the same district -- land on different
extents. The composite grid is the **union** of every scene's extent
(snapped to the first scene's pixel origin so pixels align exactly), at the
scenes' own resolution; every scene, the first included, is explicitly
`.rio.reproject(...)`ed onto that union grid before stacking. A pixel only
one scene covers takes that scene's value; where scenes overlap, the median
as usual. Taking the first scene's extent as the grid (the pre-T-107
behaviour) silently dropped everything outside it -- a district split across
two tiles composited to whichever tile happened to sort first.

**Per-band, not all-bands-at-once (OBS-020, T-038 live pilot).** The
reduction across scenes is per-pixel *and per-band independent* -- one
band's median doesn't need any other band's data. Stacking all 21 bands
together for that reduction wastes ~21x the memory the computation actually
needs: `nanmedian`'s internal sort allocates a second same-size array
transiently, so a real (district-clipped) 2-scene, 21-band stack exceeded
available RAM on a real machine, when the same 2 scenes processed one band
at a time did not. Every scene is still opened once (not once per band);
only the reproject+stack+median loop is per-band.

**Row-tiled, not whole-band, median (OBS-024, T-038 live pilot).** Per-band
alone wasn't enough for a large district (Bagalkot, 10544x14348): NaN-aware
`nanmedian` on real cloud-masked data routes through `numpy.ma.median`,
which `argsort`s a full extra `(n_scenes, h, w)` int64 array -- ~4.5GB for
one band there. Median is per-pixel independent (unlike `reproject_match`
just above, which needs resampling context and stays whole-array), so it's
computed and written row-tile by row-tile instead, bounding that argsort's
peak size regardless of district size or scene count.

**BigTIFF, always (OBS-025, T-038 Bagalkot/2018 live-run).** Standard TIFF
uses 32-bit internal offsets, capped at ~4GB. Bagalkot's composite crossed
that even after compression -- the write itself succeeded, but reading it
back failed (`TIFFReadDirectory: Failed to read directory at offset
4294965326`, i.e. ~2**32). GDAL normally auto-detects this and switches to
BigTIFF, but that heuristic isn't reliable once compression is involved
(final size isn't known upfront). `bigtiff="YES"` forces 64-bit offsets
unconditionally -- a no-op cost for small files, and the only thing that
actually fixes this for large ones.
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import cast

import numpy as np
import rasterio
import rioxarray  # noqa: F401 -- registers the `.rio` accessor
import xarray as xr
from affine import Affine
from omegaconf import DictConfig
from rasterio.enums import Resampling
from rasterio.windows import Window

from pact.core.exceptions import PactError
from pact.core.manifest import hash_dataset
from pact.core.paths import get_paths

_STAGE = "preprocess_optical"
# OBS-024: bounds one row-tile's (n_scenes x tile_rows x width) nanmedian
# argsort to ~160MB (20M cells x 8-byte int64) regardless of district size.
_COMPOSITE_TILE_TARGET_CELLS = 20_000_000


def _read_composite_scene(scene: Path) -> tuple[xr.DataArray, list[str]]:
    """Open one `process_scene` output GeoTIFF (T-033) with its band names.

    Raises:
        PactError (`reason_code="missing_band_description"`): a band has no
            recorded name -- `_write_interim_geotiff` always sets one, so its
            absence means the file wasn't produced by this pipeline.
    """
    with rasterio.open(scene) as src:
        names = list(src.descriptions)
    if any(n is None for n in names):
        raise PactError(
            f"{scene}: missing band description(s) {names}.",
            stage=_STAGE,
            record_id=scene.stem,
            reason_code="missing_band_description",
        )
    # Same single-file default-args guarantee as chain._open_jp2.
    arr = cast(xr.DataArray, rioxarray.open_rasterio(scene))
    return arr, names


def seasonal_composite(scenes: list[Path], cfg: DictConfig) -> Path:
    """Per-pixel, per-band nanmedian composite across `scenes`.

    Args:
        scenes: `process_scene`'s own output paths (T-033) for one season/
            parcel-window -- already masked, resampled onto
            `cfg.features.dst_crs`/`resolution_m`, index-augmented.
        cfg: Composed config; reads `cfg.features.dst_crs`.

    Returns:
        Path to the written composite GeoTIFF, same band names as every
        input scene, covering the **union** of all scenes' extents (snapped
        to the first scene's pixel grid), at `get_paths(cfg).interim /
        "sentinel2_composite" / f"{hash_dataset(scenes)}.tif"`
        (content-addressed, order-independent -- the same scene set always
        resolves to the same output path).

    Raises:
        PactError: `scenes` is empty, a scene's CRS doesn't match
            `cfg.features.dst_crs`, or two scenes carry different band sets
            -- a composite from zero, wrongly-projected, or inconsistent
            inputs is undefined, never silently produced (ADR-0028).
    """
    if not scenes:
        raise PactError(
            "seasonal_composite: no scenes given -- a composite from zero inputs is undefined.",
            stage=_STAGE,
            reason_code="empty_scene_list",
        )
    dst_crs = str(cfg.features.dst_crs)

    arrays: list[xr.DataArray] = []
    _, band_names = _read_composite_scene(scenes[0])
    for scene in scenes:
        arr, names = _read_composite_scene(scene)
        if arr.rio.crs.to_string() != dst_crs:
            raise PactError(
                f"{scene}: CRS {arr.rio.crs} != cfg.features.dst_crs {dst_crs}.",
                stage=_STAGE,
                record_id=scene.stem,
                reason_code="crs_mismatch",
            )
        if names != band_names:
            raise PactError(
                f"{scene}: band set {names} != {scenes[0]}'s {band_names}.",
                stage=_STAGE,
                record_id=scene.stem,
                reason_code="band_mismatch",
            )
        arrays.append(arr)

    # Composite grid = union of every scene's extent, snapped to the first
    # scene's pixel origin (so every scene resamples onto exactly aligned
    # pixels, no half-pixel drift) at the scenes' own resolution. Not the
    # first scene's extent -- that dropped everything the other scenes cover
    # outside it (a two-MGRS-tile district -> half a district, T-107).
    ref_t = arrays[0].rio.transform()
    res_x, res_y = abs(ref_t.a), abs(ref_t.e)
    ox, oy = ref_t.c, ref_t.f  # first scene's top-left corner
    lefts, bottoms, rights, tops = zip(*(a.rio.bounds() for a in arrays), strict=True)
    # snap each edge onto the first scene's pixel grid, outward
    minx = ox + np.floor((min(lefts) - ox) / res_x) * res_x
    maxx = ox + np.ceil((max(rights) - ox) / res_x) * res_x
    maxy = oy + np.ceil((max(tops) - oy) / res_y) * res_y
    miny = oy + np.floor((min(bottoms) - oy) / res_y) * res_y
    width = int(round((maxx - minx) / res_x))
    height = int(round((maxy - miny) / res_y))
    transform = Affine(res_x, 0.0, minx, 0.0, -res_y, maxy)

    def _on_grid(band: xr.DataArray) -> xr.DataArray:
        out = band.rio.reproject(
            dst_crs,
            shape=(height, width),
            transform=transform,
            resampling=Resampling.bilinear,
            nodata=np.nan,
        )
        return out.isel(band=0, drop=True) if "band" in out.dims else out

    # Write each band straight to disk as it's computed instead of collecting
    # all of them in a dict first (OBS-020's sibling, found the same way --
    # T-038 live pilot, this time on a much larger district): holding every
    # band's full-size result in memory until the end is O(n_bands x
    # band_size), which is fine for small districts but real-OOM'd on
    # Bagalkot's ~10544x14348 grid (21 bands x ~605MB ~= 12.7GB retained on
    # top of each iteration's own ~7GB working set). Per-band was already the
    # fix for stacking all bands at once (OBS-020); this is per-band *and*
    # write-as-you-go, so at most one band's worth of extra memory is live.
    out_path = get_paths(cfg).interim / "sentinel2_composite" / f"{hash_dataset(scenes)}.tif"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Row-tiled median (OBS-024). numpy's nanmedian on NaN data routes through
    # numpy.ma.median, which argsorts a full extra (n_scenes, h, w) int64
    # array -- for a large district (Bagalkot: 4 scenes x 10544x14348) that's
    # ~4.5GB for one band alone, real-OOM'd even after per-band writing
    # (above) removed the *cross-band* accumulation. The median is per-pixel
    # independent (unlike reproject_match, which needs neighbourhood context
    # and stays whole-array) -- tiling it row-wise is exact, not an
    # approximation, it just bounds the argsort's peak size regardless of
    # district size or scene count.
    tile_rows = max(1, _COMPOSITE_TILE_TARGET_CELLS // (width * max(len(scenes), 1)))
    # Write to a sibling .tmp then rename on success (OBS-027) -- same reason
    # as chain.py's writer: a killed process must never leave a corrupt file
    # at the path a caller's existence-check would trust.
    tmp_path = out_path.with_name(out_path.name + ".tmp")
    with rasterio.open(
        tmp_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=len(band_names),
        dtype="float32",
        crs=dst_crs,
        transform=transform,
        nodata=np.nan,
        compress="deflate",
        predictor=3,
        interleave="band",
        bigtiff="YES",
    ) as dst:
        for i, name in enumerate(band_names):
            band_arrays = [_on_grid(a.isel(band=i)) for a in arrays]
            stacked = xr.concat(band_arrays, dim="_scene")
            for row0 in range(0, height, tile_rows):
                row1 = min(row0 + tile_rows, height)
                with warnings.catch_warnings():
                    # A pixel masked (cloud) in every scene is legitimately all-NaN --
                    # nanmedian's "Mean/median of empty slice" warning is expected,
                    # not a bug; the resulting NaN is correct (no fabrication, ADR-0028).
                    warnings.simplefilter("ignore", category=RuntimeWarning)
                    tile = stacked.isel(y=slice(row0, row1))
                    median_tile = tile.median(dim="_scene", skipna=True)
                dst.write(
                    median_tile.to_numpy().astype("float32"),
                    i + 1,
                    window=Window(0, row0, width, row1 - row0),
                )
                del median_tile
            dst.set_band_description(i + 1, name)
            del band_arrays, stacked
    tmp_path.replace(out_path)
    return out_path
