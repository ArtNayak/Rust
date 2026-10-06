"""Parcel segmentation — M07, ADR-0005, T-040.

Turn a predicted wheat mask into parcel polygons. The **parcel-season** is the
analysis unit (ADR-0005): a contiguous wheat field polygon from segmentation of
the wheat mask, minimum 0.2 ha (~20 Sentinel-2 pixels at 10 m — below that,
per-parcel statistics are speckle-unstable, ADR-0004).

**Method.**

1. Connected-component labelling of the `mask == 1` pixels, after one
   `scipy.ndimage.binary_opening` cleanup pass (drops isolated speckle, breaks
   single-pixel bridges).
2. **Field-splitting within a contiguous block.** Adjacent fields with no
   non-wheat pixel between them label as one component in step 1. Each
   component is eroded by `cfg.parcels.split_erosion_px`; where erosion breaks
   it into pieces, those pieces seed a watershed (`scipy.ndimage.watershed_ift`)
   over the composite's spectral-gradient magnitude, so the split follows the
   real reflectance boundary between the fields rather than an arbitrary line.
   A component erosion does not break is kept whole — with no boundary signal
   we do not invent one (OBS-028). `split_erosion_px: 0` disables step 2
   (pure connected components).

`segment_parcels` returns the **raw** geometry set only (`parcel_id`,
`geometry`, `area_ha`). Edge erosion and geometry QC are T-041; `wheat_prob`,
`mask_fold_id`, elevation/slope, sowing/anchor columns and the
`state`/`district`/`season` keys of contract C-06 `Parcel` are added
downstream by T-041, `scripts/04_build_parcels.py` and M09. C-06 is the
enriched post-QC artifact, not this function's output.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import rasterio.features
from omegaconf import DictConfig
from scipy import ndimage
from shapely.geometry import shape

from pact.core.exceptions import PactError
from pact.core.logging import get_logger

_STAGE = "parcels"
_LOGGER = get_logger(__name__)

_M2_PER_HA = 10_000.0
_OUT_COLUMNS = ["parcel_id", "geometry", "area_ha"]


def _spectral_gradient_u8(stack: np.ndarray, wheat: np.ndarray) -> np.ndarray:
    """Per-band-normalised Sobel gradient magnitude, summed, scaled to uint8.

    `watershed_ift` floods from low values to high, so ridges of this array
    (reflectance boundaries between fields) become watershed lines. Pixels
    outside `wheat` are walled off at the maximum.
    """
    grad = np.zeros(wheat.shape, dtype=np.float64)
    for band in stack:
        b = np.where(np.isfinite(band), band, 0.0).astype(np.float64)
        std = b[wheat].std() if wheat.any() else 0.0
        b = ndimage.gaussian_filter(b / std if std > 0 else b, sigma=1.0)
        grad += np.hypot(
            ndimage.sobel(b, axis=0, mode="nearest"),
            ndimage.sobel(b, axis=1, mode="nearest"),
        )
    grad[~wheat] = grad.max()
    span = float(grad.max() - grad.min())
    if span == 0.0:
        return np.zeros(wheat.shape, dtype=np.uint8)
    return (255.0 * (grad - grad.min()) / span).astype(np.uint8)


def _segment_labels(wheat: np.ndarray, stack: np.ndarray, erosion_px: int) -> np.ndarray:
    """Int label array over `wheat`: connected components, then field-splitting."""
    base, n_base = ndimage.label(wheat)
    if erosion_px <= 0:
        return np.asarray(base)

    eroded = ndimage.binary_erosion(wheat, iterations=erosion_px)
    markers = np.zeros(wheat.shape, dtype=np.int32)
    next_id = 0
    # Work inside each component's own bounding box, not the full raster: a
    # real district mask has ~10^4-10^5 components, and `base == comp_id` +
    # `ndimage.label` over the whole (10^7-px) array per component is
    # O(n_components x raster) -- hours on real data, instant on the tiny
    # synthetic test fixtures that hid it (T-040).
    for comp_id, sl in enumerate(ndimage.find_objects(base), start=1):
        if sl is None:  # label id absent (can't happen for label() output, defensive)
            continue
        comp = base[sl] == comp_id
        sub, n_sub = ndimage.label(eroded[sl] & comp)
        window = markers[sl]
        if n_sub <= 1:  # erosion did not separate it — keep whole
            next_id += 1
            window[comp] = next_id
        else:  # seed each eroded piece; the watershed fills the necks
            for s in range(1, n_sub + 1):
                next_id += 1
                window[sub == s] = next_id

    if next_id == n_base:  # nothing split
        return np.asarray(base)

    ws = ndimage.watershed_ift(_spectral_gradient_u8(stack, wheat), markers)
    ws[~wheat] = 0
    return np.asarray(ws)


def segment_parcels(mask: np.ndarray, composite: Path, cfg: DictConfig) -> gpd.GeoDataFrame:
    """Segment a wheat mask into parcel polygons (ADR-0005, min 0.2 ha).

    Args:
        mask: `predict_wheat_mask` output — ``int8 (height, width)``, ``1``
            wheat, ``0`` non-wheat, ``-1`` nodata. Only ``== 1`` pixels become
            parcels; ``0`` and ``-1`` are both treated as "not wheat".
        composite: The composite `mask` was predicted from. Opened for its CRS
            and affine transform (to georeference the polygons), a grid-shape
            check, and — when `split_erosion_px > 0` — the band values, used as
            the spectral-gradient surface that field-splitting watersheds over.
        cfg: Composed config. Reads `cfg.parcels.min_area_ha` (0.2),
            `cfg.parcels.opening_iterations` (1) and `cfg.parcels.split_erosion_px`
            (2 — erosion depth that separates touching fields before the
            gradient watershed; 0 disables field-splitting). `cfg.seed` is
            deliberately unused — segmentation has no stochastic step; the
            output is a pure function of `mask` and the composite.

    Returns:
        A `GeoDataFrame` in the composite CRS (EPSG:4326) with columns
        ``parcel_id`` (str, ``f"{composite.stem}_{i:05d}"`` in raster scan
        order), ``geometry`` (Polygon), ``area_ha`` (float, computed in the
        local UTM CRS, always ``>= cfg.parcels.min_area_ha``). An all-non-wheat
        mask yields an empty frame with these columns and the composite CRS.

    Raises:
        PactError: `mask.shape` does not match the composite's ``(height,
            width)`` (`reason_code="mask_composite_shape_mismatch"`).
    """
    erosion_px = int(cfg.parcels.split_erosion_px)
    with rasterio.open(composite) as src:
        crs = src.crs
        transform = src.transform
        raster_shape = (src.height, src.width)
        if mask.shape != raster_shape:
            raise PactError(
                f"segment_parcels: mask shape {mask.shape} != composite grid "
                f"{raster_shape} ({composite}).",
                stage=_STAGE,
                record_id=str(composite),
                reason_code="mask_composite_shape_mismatch",
            )
        # float32, not float64: _spectral_gradient_u8 upcasts each band to
        # float64 itself, one band at a time, inside its own loop -- an
        # outer .astype(np.float64) here would just allocate a redundant
        # full-stack float64 copy (for a large district's 13-band composite,
        # several extra GB) before that loop ever runs. Bit-identical output,
        # half the peak memory for this read (T-122 perf finding, Pune/2021).
        stack = (
            src.read().astype(np.float32)
            if erosion_px > 0
            else np.empty((0, *raster_shape), dtype=np.float32)
        )

    min_area_ha = float(cfg.parcels.min_area_ha)
    wheat = mask == 1
    if int(cfg.parcels.opening_iterations) > 0:
        wheat = ndimage.binary_opening(wheat, iterations=int(cfg.parcels.opening_iterations))

    labels = _segment_labels(wheat, stack, erosion_px)
    polygons = [
        shape(geom)
        for geom, _ in rasterio.features.shapes(
            labels.astype(np.int32), mask=labels > 0, transform=transform, connectivity=4
        )
    ]

    if not polygons:
        return gpd.GeoDataFrame({c: [] for c in _OUT_COLUMNS}, geometry="geometry", crs=crs)

    gdf = gpd.GeoDataFrame(geometry=polygons, crs=crs)
    gdf["area_ha"] = gdf.geometry.to_crs(gdf.estimate_utm_crs()).area / _M2_PER_HA
    gdf = gdf[gdf["area_ha"] >= min_area_ha].reset_index(drop=True)
    gdf["parcel_id"] = [f"{composite.stem}_{i:05d}" for i in range(len(gdf))]

    _LOGGER.info("segmented %d parcels (>= %.2f ha) from %s", len(gdf), min_area_ha, composite)
    return gdf[_OUT_COLUMNS]
