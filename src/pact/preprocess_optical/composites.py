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
at a time did not. Each scene is re-opened once per band (T-107): reading a
band-interleaved GeoTIFF's one band is cheap, and it means no scene's file
handle is held open across the whole run -- a lingering rioxarray handle
locks the interim on Windows, so a caller that clips/deletes the interims
right after (the pilot's disk budget) hit WinError 32.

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

import os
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
# T-109: vegetation indices `phenophase_composite` also emits as between-window
# *differences* (phenology shape). Fixed choice, same bar as the nanmedian.
_SHAPE_INDICES = ("ndvi", "evi2", "ndre1")


def _scene_meta(scene: Path) -> tuple[list[str], str, tuple[float, float, float, float], tuple]:
    """`(band names, CRS string, bounds, transform)` for one `process_scene` output.

    Opened and closed here -- `seasonal_composite` never holds a scene's file
    handle open across the whole run (a lingering rioxarray handle locks the
    interim GeoTIFF on Windows, breaking the caller's cleanup).

    Raises:
        PactError (`reason_code="missing_band_description"`): a band has no
            recorded name -- `_write_interim_geotiff` always sets one, so its
            absence means the file wasn't produced by this pipeline.
    """
    with rasterio.open(scene) as src:
        names = list(src.descriptions)
        crs = src.crs.to_string()
        bounds = tuple(src.bounds)
        transform = tuple(src.transform)[:6]
    if any(n is None for n in names):
        raise PactError(
            f"{scene}: missing band description(s) {names}.",
            stage=_STAGE,
            record_id=scene.stem,
            reason_code="missing_band_description",
        )
    return names, crs, cast("tuple[float, float, float, float]", bounds), transform


def _read_band(scene: Path, band_index: int) -> xr.DataArray:
    """Read one band of a `process_scene` output fully into memory (handle closed)."""
    arr = cast("xr.DataArray", rioxarray.open_rasterio(scene))
    try:
        return arr.isel(band=band_index).load()
    finally:
        arr.close()


def _union_grid(
    metas: list[tuple[tuple[float, float, float, float], tuple]],
) -> tuple[int, int, Affine]:
    """`(height, width, transform)` spanning the union of `metas`' bounds.

    Snapped outward onto the first meta's pixel grid, at its resolution — so
    every raster resamples onto exactly aligned pixels (no half-pixel drift).
    """
    ref_t = metas[0][1]
    res_x, res_y = abs(ref_t[0]), abs(ref_t[4])
    ox, oy = ref_t[2], ref_t[5]
    lefts, bottoms, rights, tops = zip(*(m[0] for m in metas), strict=True)
    minx = ox + np.floor((min(lefts) - ox) / res_x) * res_x
    maxx = ox + np.ceil((max(rights) - ox) / res_x) * res_x
    maxy = oy + np.ceil((max(tops) - oy) / res_y) * res_y
    miny = oy + np.floor((min(bottoms) - oy) / res_y) * res_y
    width = int(round((maxx - minx) / res_x))
    height = int(round((maxy - miny) / res_y))
    return height, width, Affine(res_x, 0.0, minx, 0.0, -res_y, maxy)


def _reproject_band(
    band: xr.DataArray, dst_crs: str, height: int, width: int, transform: Affine
) -> xr.DataArray:
    out = band.rio.reproject(
        dst_crs,
        shape=(height, width),
        transform=transform,
        resampling=Resampling.bilinear,
        nodata=np.nan,
    )
    return out.isel(band=0, drop=True) if "band" in out.dims else out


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

    band_names, _, _, _ = _scene_meta(scenes[0])
    metas = []
    for scene in scenes:
        names, crs, bounds, meta_t = _scene_meta(scene)
        if crs != dst_crs:
            raise PactError(
                f"{scene}: CRS {crs} != cfg.features.dst_crs {dst_crs}.",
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
        metas.append((bounds, meta_t))

    # Composite grid = union of every scene's extent (not scenes[0]'s — that
    # dropped everything the other scenes cover outside it: a two-MGRS-tile
    # district -> half a district, T-107).
    height, width, transform = _union_grid(metas)

    def _on_grid(band: xr.DataArray) -> xr.DataArray:
        return _reproject_band(band, dst_crs, height, width, transform)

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
    tmp_path = out_path.with_name(f"{out_path.name}.{os.getpid()}.tmp")  # see optical chain.py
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
            # Re-open each scene per band, read that one band into memory, close.
            # No scene's file handle is held across the run -- OBS-020 already
            # established per-band processing; this also frees the handle each
            # time so the caller can delete the interims (Windows WinError 32).
            band_arrays = [_on_grid(_read_band(scene, i)) for scene in scenes]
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


def phenophase_composite(windows: dict[str, list[Path]], cfg: DictConfig) -> Path:
    """One GeoTIFF stacking a nanmedian `seasonal_composite` per Rabi phenophase window.

    A single all-season median collapses the Rabi phenology trajectory that
    ADR-0006's mask relies on ("wheat has a distinctive Rabi phenology curve
    that separates cleanly on a multi-date composite") -- on the T-107 pilot
    it left wheat and non-wheat label points spectrally inseparable (G2
    criterion 7). Splitting the season into a few windows and medianing each
    keeps the trajectory: wheat peaks later and higher than mustard/gram.

    Args:
        windows: `{window-name -> that window's `process_scene` output paths}`
            (T-033 interims). Insertion order is preserved in the output band
            order. Every window must have >= 1 scene.
        cfg: reads `cfg.features.dst_crs`.

    Returns:
        Path to the written GeoTIFF: one `<window>_<band>` band per window per
        input band (e.g. `peak_ndvi`), then one `d<w2>_<idx>` band per
        consecutive window pair for each of `_SHAPE_INDICES` (e.g. `dpeak_ndvi`
        = `peak_ndvi - early_ndvi`) -- the explicit phenology-shape features
        (T-109). Covers the **union** of every window composite's extent. An
        empty window raises -- a window with no real acquisitions is a gap,
        never an imputed all-NaN block (ADR-0028).
        Written at `get_paths(cfg).interim / "sentinel2_composite" /
        f"pheno_{hash_dataset([p for ps in windows.values() for p in ps])}.tif"`.
    """
    if not windows or any(not scenes for scenes in windows.values()):
        raise PactError(
            f"phenophase_composite: every window needs >= 1 scene, got "
            f"{ {k: len(v) for k, v in windows.items()} }.",
            stage=_STAGE,
            reason_code="empty_phenophase_window",
        )
    dst_crs = str(cfg.features.dst_crs)
    # median each window via the existing (union-grid, per-band, row-tiled,
    # handle-releasing) path
    per_window = {name: seasonal_composite(scenes, cfg) for name, scenes in windows.items()}
    metas = {name: _scene_meta(p) for name, p in per_window.items()}
    single_band_names = metas[next(iter(metas))][0]
    height, width, transform = _union_grid([(m[2], m[3]) for m in metas.values()])
    # phenology-*shape* bands: successive differences between consecutive windows
    # for the core vegetation indices -- dpeak_ndvi = peak_ndvi - early_ndvi,
    # dlate_ndvi = late_ndvi - peak_ndvi, etc. The raw per-window stack lets an
    # RF *infer* the rise/fall, but on the T-109 pilot (~140 train points) it
    # overfits the wide stack instead; making the trajectory shape explicit is
    # what separates wheat (late, high peak, senesces hard) from mustard/gram
    # (earlier, lower, flatter). evi2/ndre1 alongside ndvi because ndvi
    # saturates at the Feb greenness peak in irrigated Haryana.
    wlist = list(windows)
    shape_pairs = [
        (band_i, w1, w2, f"d{w2}_{idx}")
        for w1, w2 in zip(wlist[:-1], wlist[1:], strict=True)
        for band_i, idx in enumerate(single_band_names)
        if idx in _SHAPE_INDICES
    ]
    out_names = [f"{w}_{b}" for w in windows for b in single_band_names] + [
        name for *_, name in shape_pairs
    ]

    all_inputs = [p for ps in windows.values() for p in ps]
    out_path = (
        get_paths(cfg).interim / "sentinel2_composite" / f"pheno_{hash_dataset(all_inputs)}.tif"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(f"{out_path.name}.{os.getpid()}.tmp")  # see optical chain.py
    with rasterio.open(
        tmp_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=len(out_names),
        dtype="float32",
        crs=dst_crs,
        transform=transform,
        nodata=np.nan,
        compress="deflate",
        predictor=3,
        interleave="band",
        bigtiff="YES",
    ) as dst:
        out_i = 0
        for wname in windows:
            wcomp = per_window[wname]
            for band_i in range(len(single_band_names)):
                band = _reproject_band(_read_band(wcomp, band_i), dst_crs, height, width, transform)
                dst.write(band.to_numpy().astype("float32"), out_i + 1)
                dst.set_band_description(out_i + 1, out_names[out_i])
                out_i += 1
        for band_i, w1, w2, name in shape_pairs:
            grid = (dst_crs, height, width, transform)
            a1 = _reproject_band(_read_band(per_window[w1], band_i), *grid)
            a2 = _reproject_band(_read_band(per_window[w2], band_i), *grid)
            dst.write((a2.to_numpy() - a1.to_numpy()).astype("float32"), out_i + 1)
            dst.set_band_description(out_i + 1, name)
            out_i += 1
    tmp_path.replace(out_path)
    for p in per_window.values():
        p.unlink(missing_ok=True)  # window composites are intermediate
    return out_path
