"""Optical masking — M05, ADR-0028, T-031.

Sentinel-2 L2A cloud/shadow/snow masking from the Scene Classification
Layer (SCL), plus two retained quality features (`cloud_proximity`,
`valid_fraction`) rather than silent pixel removal — `02-MODULES.md` M05:
"SCL mask is imperfect around thin cirrus [so] retain cloud_proximity and
valid_fraction as features so the model can learn to distrust marginal
observations."

**SCL class codes** (Sen2Cor L2A Scene Classification, ESA/CDSE's published
definition — `WebSearch`-confirmed, not guessed): 0 no_data,
1 saturated_or_defective, 2 topographic_shadow, 3 cloud_shadow,
4 vegetation, 5 not_vegetated, 6 water, 7 unclassified,
8 cloud_medium_probability, 9 cloud_high_probability, 10 thin_cirrus,
11 snow_or_ice. `scl_mask` excludes exactly the classes this module's own
spec names — "cloud, shadow, cirrus, snow, saturated" (1, 3, 8, 9, 10, 11)
— plus 0 (no data is never a valid observation). Classes 2, 5, 6, 7 are
real land-cover, left unmasked: not artifacts, and not in the module's
declared scope. The excluded-class list lives in
`configs/features/optical.yaml`'s `mask_scl_classes`, not hardcoded here.

`scl_mask`/`cloud_proximity` return boolean/float masks over the raster's
own grid — applying the mask to reflectance bands (`.where(~mask)`) is the
caller's job (`chain.py`, T-033), matching `preprocess_sar.calibrate`'s
established "return a flag, don't mutate the data" convention.
"""

from __future__ import annotations

import numpy as np
import rasterio.features
import rioxarray  # noqa: F401 — registers the `.rio` accessor
import xarray as xr
from omegaconf import DictConfig
from scipy import ndimage
from shapely.geometry.base import BaseGeometry

from pact.core.exceptions import DataContractViolation

_VALID_SCL_CODES = frozenset(range(12))  # Sen2Cor's full 0-11 code range


def scl_mask(scl: xr.DataArray, cfg: DictConfig) -> xr.DataArray:
    """Boolean invalid-pixel mask from Sentinel-2's Scene Classification Layer.

    Args:
        scl: SCL band, integer codes 0-11 (see module docstring). Any 2D grid.
        cfg: Composed config; reads `cfg.features.mask_scl_classes` (the SCL
            codes treated as invalid — `configs/features/optical.yaml`).

    Returns:
        Boolean, same shape as `scl`. `True` = invalid (masked) pixel.

    Raises:
        DataContractViolation: `scl` contains a code outside 0-11 — never
            silently treated as clean (ADR-0028).
    """
    codes = {int(c) for c in np.unique(scl.values)}
    bad = codes - _VALID_SCL_CODES
    if bad:
        raise DataContractViolation(
            f"SCL band contains code(s) outside the valid 0-11 range: {sorted(bad)}",
            stage="preprocess_optical",
            reason_code="invalid_scl_code",
        )
    excluded = list(cfg.features.mask_scl_classes)
    return scl.isin(excluded)


def cloud_proximity(mask: xr.DataArray, max_dist_px: int) -> xr.DataArray:
    """Per-pixel Euclidean distance (pixels) to the nearest masked (cloudy) pixel.

    A masked pixel itself has distance 0; distance grows with clearance from
    cloud, clipped at `max_dist_px` so a scene with no cloud at all doesn't
    produce an unbounded feature scale.

    Args:
        mask: Boolean, from `scl_mask` (or any invalid-pixel mask). `True` =
            masked.
        max_dist_px: Distance cap, pixels. Must be > 0.

    Returns:
        float32, same shape as `mask`, values in `[0, max_dist_px]`.

    Raises:
        ValueError: `max_dist_px <= 0`.
    """
    if max_dist_px <= 0:
        raise ValueError(f"max_dist_px must be > 0, got {max_dist_px}")
    if not mask.values.any():
        # distance_transform_edt is undefined with no background (masked)
        # pixel to measure to — an all-clear scene is simply "far from cloud
        # everywhere", i.e. the cap, not a crash or a fabricated NaN.
        dist = np.full(mask.shape, float(max_dist_px), dtype=np.float32)
    else:
        dist = ndimage.distance_transform_edt(~mask.values).astype(np.float32)
        dist = np.clip(dist, 0.0, float(max_dist_px))
    return xr.DataArray(dist, dims=mask.dims, coords=mask.coords)


def valid_fraction(mask: xr.DataArray, geom: BaseGeometry) -> float:
    """Fraction of `geom`'s pixels that are *not* masked.

    Args:
        mask: Boolean invalid-pixel mask (from `scl_mask`), on a
            `rioxarray`-georeferenced grid (`.rio.transform()` resolvable).
            `True` = masked/invalid.
        geom: Polygon in `mask`'s own CRS — caller's job to reproject,
            matching `preprocess_sar`'s "caller pre-aligns inputs" convention.

    Returns:
        `valid_pixel_count / total_pixel_count` within `geom`, in `[0, 1]`.

    Raises:
        DataContractViolation: `geom` does not overlap `mask`'s grid at all —
            0 pixels to compute a fraction over is a caller error, not a
            silently-coerced `0.0` (ADR-0028).
    """
    outside = rasterio.features.geometry_mask(
        [geom], out_shape=mask.shape, transform=mask.rio.transform(), invert=False
    )
    inside = ~outside
    n_inside = int(inside.sum())
    if n_inside == 0:
        raise DataContractViolation(
            "geom does not overlap mask's raster grid — 0 pixels inside.",
            stage="preprocess_optical",
            reason_code="geom_outside_raster",
        )
    n_valid = int((inside & ~mask.values).sum())
    return n_valid / n_inside
