"""Parcel segmentation — M07, ADR-0005, T-040.

Turn a predicted wheat mask into parcel polygons. The **parcel-season** is the
analysis unit (ADR-0005): a contiguous wheat field polygon from segmentation of
the wheat mask, minimum 0.2 ha (~20 Sentinel-2 pixels at 10 m — below that,
per-parcel statistics are speckle-unstable, ADR-0004).

**Method.** Connected-component labelling of the `mask == 1` pixels, with one
`scipy.ndimage.binary_opening` cleanup pass first (breaks single-pixel bridges
between adjacent fields, drops isolated speckle). ADR-0005's "segmentation of
the wheat mask" into "contiguous ... polygon[s]" is exactly a connected-
component operation. Splitting a *contiguous* wheat block into individual
agronomic fields by spectral similarity (superpixels / region growing on the
composite bands) would need a new dependency (`scikit-image`) and is not in
this task's DoD — see the Observed issue filed against T-040.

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


def segment_parcels(mask: np.ndarray, composite: Path, cfg: DictConfig) -> gpd.GeoDataFrame:
    """Segment a wheat mask into parcel polygons (ADR-0005, min 0.2 ha).

    Args:
        mask: `predict_wheat_mask` output — ``int8 (height, width)``, ``1``
            wheat, ``0`` non-wheat, ``-1`` nodata. Only ``== 1`` pixels become
            parcels; ``0`` and ``-1`` are both treated as "not wheat".
        composite: The composite `mask` was predicted from. Opened **only** for
            its CRS and affine transform (to georeference the polygons) and a
            grid-shape check — the band values are not read.
        cfg: Composed config. Reads `cfg.parcels.min_area_ha` (default 0.2) and
            `cfg.parcels.opening_iterations` (default 1). `cfg.seed` is
            deliberately unused — segmentation has no stochastic step; the
            output is a pure function of `mask` and the grid.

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

    min_area_ha = float(cfg.parcels.min_area_ha)
    wheat = mask == 1
    if int(cfg.parcels.opening_iterations) > 0:
        wheat = ndimage.binary_opening(wheat, iterations=int(cfg.parcels.opening_iterations))

    polygons = [
        shape(geom)
        for geom, _ in rasterio.features.shapes(
            wheat.astype(np.uint8), mask=wheat, transform=transform, connectivity=4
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
