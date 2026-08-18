"""Terrain flattening and geocoding — M04, ADR-0004, ADR-0028, T-028.

Fixed chain order (ADR-0004): ... → terrain flattening to γ⁰ using the DEM
→ Range-Doppler terrain correction (geocoding) → dB conversion →
incidence-angle normalization. This file covers the first two of those
plus the dB conversion (folded into `terrain_flatten`'s last line — a
one-line `10*log10`, no function of its own justified — so its output
matches T-029's declared `gamma0_db` input name directly). Incidence-angle
normalization itself is T-029.

**Scope decision (T-028, operator-approved, logged in PROGRESS.md):** full
orbit-based Range-Doppler simulation — parse the `.EOF` orbit file's state
vectors, convert the DEM to ECEF, backward-geocode per
`sarsen.apps.do_terrain_correction`/`sarsen.radiometry.compute_gamma_area`
— is **not** built here; it's a large, separate lift (no installed library
parses `.EOF` files) that doesn't fit this task. Instead, this module uses
Sentinel-1's own geolocation grid points (GCPs): `xarray_sentinel.sentinel1
.open_gcp_dataset` already carries a per-pixel ellipsoidal incidence angle
and lat/lon/height tie points, which is enough to (a) terrain-flatten via
the standard DEM-slope cosine-correction approximation of Small (2011)'s
full area-ratio method, and (b) geocode via GCP-based (thin-plate-spline)
reprojection — the same technique GDAL's `-gcp` georeferencing uses,
lighter than full orbit simulation.

`ponytail:` this is a documented simplification, not the full algorithm —
measurably less accurate on steep terrain (the hills-generalization set
ADR-0004 cares about). Upgrade path: swap `terrain_flatten`'s cosine
formula for `sarsen.radiometry.compute_gamma_area` and `geocode`'s GCP
warp for `sarsen.apps.do_terrain_correction`, once `.EOF` state-vector
parsing exists.

**Geometry frame.** All three functions work directly in `beta0`'s own
`(line, pixel)` grid: `line` = azimuth (along-track), `pixel` = ground
range (across-track, increasing *away* from the sensor — Sentinel-1 GRD's
standard convention). Working in this local frame means the radar look
direction is exactly the `+pixel` axis by construction — no satellite
heading or true-north conversion is needed anywhere in this module.

**Local incidence angle formula** (self-derived via the surface-normal /
look-vector dot product in this local azimuth-range-up frame; the general
shape — dependence on ellipsoidal incidence angle, terrain slope, and
look-relative aspect — matches Small (2011) "Flattening Gamma: Radiometric
Terrain Correction for SAR Imagery", `WebSearch`-confirmed):

    cos(θ_lia) = (∂h/∂x · sin θ_i + cos θ_i) / sqrt((∂h/∂x)² + (∂h/∂y)² + 1)

where `x` = ground-range distance (m, increasing away from the sensor),
`y` = azimuth distance (m), `θ_i` = ellipsoidal incidence angle (from the
GCP grid). On flat terrain (`∂h/∂x = ∂h/∂y = 0`) this reduces to
`θ_lia = θ_i`, the expected identity. Layover/shadow use the standard
range-direction-slope-vs-incidence-angle criteria (see `layover_shadow_mask`).

`terrain_flatten`/`layover_shadow_mask`/`geocode` all take pre-opened,
pre-aligned `xr.DataArray`/`xr.Dataset` inputs — caller's job to open and
align them (`dem` must already be resampled onto `beta0`'s `(line, pixel)`
grid), matching `calibrate.py`'s established "caller pre-aligns/pre-opens
inputs" convention.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import rioxarray  # noqa: F401 — registers the `.rio` accessor (needed below)
import xarray as xr
from rasterio.control import GroundControlPoint
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.warp import calculate_default_transform, reproject

from pact.core.exceptions import PactError

# Wheat/cropland γ0 VV commonly runs about -20..-10 dB across a season
# (WebSearch-confirmed against published Sentinel-1 wheat backscatter time
# series); this gate is deliberately wider than any single crop/polarization
# range — it exists to catch a broken chain (missed dB conversion, sign
# error, near-zero-cosine blowup), not to discriminate crop condition.
#
# T-030 live-verification follow-up made three amendments to this gate,
# chronological order below (each one's own comment cross-references the
# others by name, not position, since the fix each amendment made doesn't
# sit next to the amendment that came after it):
#
# Amendment 1 -- _MAX_NODATA_FRACTION (below). Amendment 2 --
# _MAX_OUT_OF_RANGE_FRACTION (below). Amendment 3 -- this constant,
# _GAMMA0_DB_MIN, -30 -> -35: T-028 set -30 from the WebSearch line above
# alone, never cross-checked against C-05's own contract
# (`05-DATA-CONTRACTS.md`), which had already declared `gamma0_*_db within
# [-35, 5] dB` from the start -- a plain code/contract misalignment. Surfaced
# when amendment 2's 1% bound, grounded only on VV, didn't hold for VH (the
# weaker cross-pol channel, naturally closer to the noise floor -- median
# -18.4dB vs VV's -11.9dB on the same real scene): 1.37% out-of-range at -30,
# but 0.37% at the contract's already-correct -35 (VV improves too, 0.077%
# -> 0.056%). No new polarization-aware parameter needed -- the code just
# had to catch up to the contract it was always supposed to match.
_GAMMA0_DB_MIN = -35.0
_GAMMA0_DB_MAX = 5.0

# Amendment 1 (2026-08-19), first amendment to T-028's gate: a real
# Sentinel-1 GRD swath is a rotated parallelogram inside its rectangular
# (line, pixel) array (satellite heading isn't aligned to the array's axes)
# -- even after cropping to the valid bounding box (chain._crop_to_valid),
# the box's own corner wedges stay NaN. Live-verified against a real IW
# scene: 0.11% NaN after cropping. T-028's original gate rejected on *any*
# non-finite pixel anywhere, with no exception -- correct against the small
# rectangular synthetic fixtures it was tested on, wrong against real,
# non-rectangular data (see ADR-0004's amendment and PROGRESS.md's T-030
# follow-up entry for the full reasoning). 5% is a generous bound above the
# observed 0.11% -- wide enough for a steeper rotation angle or a real
# partial dropout, still tight enough to catch a genuinely broken or
# mostly-empty chain.
_MAX_NODATA_FRACTION = 0.05

# Amendment 2 (2026-08-19), second amendment to T-028's gate: even among
# *finite* pixels, a real ~25x170 km swath is never 100% wheat/cropland -- a
# small fraction legitimately falls outside the plausible dB range (bright
# urban/built-up targets above +5 dB; water or radar shadow at the low end).
# T-028's gate rejected on *any* finite pixel out of range; grounded here
# against three independent real VV scenes (not just one -- a single
# observation could have been a fluke), same test AOI, measured at the -30
# bound in force at the time (amendment 3, above, later corrected that bound
# to -35 -- re-measuring these three at -35 only tightens the margin below,
# it doesn't change the conclusion):
#
#   scene                                        nodata%   out-of-range%
#   ..._20230215T130423..._B2F1_COG (the first)   0.113      0.077
#   ..._20230211T010004..._AB3C_COG                0.132      0.126
#   ..._20230122T130424..._0F68_COG                0.129      0.065
#
# All three medians cluster tightly (-11.85, -11.02, -10.96 dB), matching
# the literature range above almost exactly -- strong evidence the chain
# itself is correct and this is real land-cover variation, not a formula
# bug. Out-of-range fraction never exceeded 0.126% across the three. 1% is
# an ~8x margin above that observed max -- deliberately *tighter* than
# _MAX_NODATA_FRACTION's ~45x margin, since this is a data-quality check
# (should catch a chain that's subtly wrong across many pixels, not just
# grossly broken) rather than a geometry check (swath rotation is highly
# regular scene to scene). Confirmed still comfortably satisfied by VH too
# once amendment 3 corrected the range bound (0.37%, see that amendment's
# comment). Out-of-range pixels are never clamped into range or silently
# passed as if they were normal data -- `gamma0_range_flag` marks them so a
# downstream consumer (M08) can exclude or weight them explicitly
# (ADR-0028: flag, don't silently impute or discard).
_MAX_OUT_OF_RANGE_FRACTION = 0.01


@dataclass(frozen=True)
class SarGeometry:
    """Per-pixel radar geometry, sourced from the product's own geolocation
    grid points (GCPs) — see module docstring's scope decision.

    Attributes:
        incidence_angle_deg: Sparse `(line, pixel)`-indexed GCP grid (not
            yet interpolated onto `dem`'s full grid — each function does
            that internally, same idiom as `calibrate.py`'s LUT
            interpolation), ellipsoidal incidence angle, degrees. Caller's
            job to index it on `line`/`pixel` (e.g.
            `open_gcp_dataset(...)["incidenceAngle"].swap_dims(
            {"azimuth_time": "line", "slant_range_time": "pixel"})`) —
            `open_gcp_dataset`'s raw output carries `line`/`pixel` only as
            secondary coordinates on `azimuth_time`/`slant_range_time`.
        azimuth_spacing_m: Ground sample distance along `line`, metres.
        range_spacing_m: Ground sample distance along `pixel`, metres.
        gcp: Full geolocation grid (`line`, `pixel` -> `latitude`,
            `longitude`, `height`), as returned by
            `xarray_sentinel.sentinel1.open_gcp_dataset` — `geocode`'s tie
            points (reads `line`/`pixel` directly via `_gcps_from_dataset`,
            not the `.interp` path, so no swap needed here).
    """

    incidence_angle_deg: xr.DataArray
    azimuth_spacing_m: float
    range_spacing_m: float
    gcp: xr.Dataset


def _local_incidence_geometry(
    dem: xr.DataArray, geom: SarGeometry
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """`(cos(θ_lia), ∂h/∂x, θ_i)` on `dem`'s grid — shared by `terrain_flatten`
    and `layover_shadow_mask`, see module docstring for the formula.

    `float32` throughout: live-verified T-030, a real full-resolution scene
    (~420M pixels) crashed (`_ArrayMemoryError`, 3+ GiB for one intermediate)
    at the default `float64` this produces `geom.incidence_angle_deg`'s GCP
    array is `open_gcp_dataset`'s `np.full(..., np.nan)`, no dtype given, so
    it's `float64` by numpy's own default, not a deliberate choice anywhere
    upstream. dB-range backscatter has no use for `float64`'s extra
    precision; every other array in this chain (`beta0`, `dem`) is already
    `float32`.
    """
    theta_i = np.deg2rad(
        geom.incidence_angle_deg.interp(line=dem["line"], pixel=dem["pixel"])
        .to_numpy()
        .astype(np.float32)
    )
    dh_dy, dh_dx = np.gradient(
        dem.to_numpy().astype(np.float32), geom.azimuth_spacing_m, geom.range_spacing_m
    )
    denom = np.sqrt(dh_dx**2 + dh_dy**2 + 1.0)
    cos_lia = np.clip((dh_dx * np.sin(theta_i) + np.cos(theta_i)) / denom, -1.0, 1.0)
    return cos_lia, dh_dx, theta_i


def terrain_flatten(beta0: xr.DataArray, dem: xr.DataArray, geom: SarGeometry) -> xr.DataArray:
    """Radiometric terrain flattening: β⁰ → γ⁰, in dB.

    `γ0_linear = β0 · sin(θ_i) / cos(θ_lia)`, then `10·log10(γ0_linear)`
    (folds in ADR-0004's separate "dB conversion" step — see module
    docstring). `dem` must already be on `beta0`'s `(line, pixel)` grid
    (caller's job to resample/align, same convention as `calibrate.py`).

    Args:
        beta0: `calibrate_beta0`'s output, linear power, dims `(line, pixel)`.
        dem: Elevation, metres, same grid as `beta0`.
        geom: Per-pixel radar geometry (see `SarGeometry`).

    Returns:
        γ⁰, dB, same shape as `beta0`.

    Raises:
        PactError (`reason_code="gamma0_too_much_nodata"`): more than
            `_MAX_NODATA_FRACTION` of pixels are non-finite — more than a
            rotated real swath's corner wedges account for (see
            `_MAX_NODATA_FRACTION`'s amendment comment); a genuinely broken
            or mostly-empty chain, not real swath geometry.
        PactError (`reason_code="gamma0_implausible"`): among the *finite*
            pixels, more than `_MAX_OUT_OF_RANGE_FRACTION` fall outside
            `[-35, 5]` dB — a broken chain, not real land-cover variation
            (ADR-0028: fail loud, never impute; see
            `_MAX_OUT_OF_RANGE_FRACTION`'s amendment comment for the
            multi-scene grounding). Non-finite pixels (real swath-rotation
            nodata, bounded above) are excluded from this check, not
            silently treated as data — they stay non-finite in the output,
            same "NaN means no data" convention `geocode`'s `dst_nodata`
            already uses. Finite-but-out-of-range pixels, when under the
            bound, are **not** clamped or discarded either — they pass
            through at their real computed value; `gamma0_range_flag` marks
            them for a downstream consumer to act on explicitly. Deliberately
            **not** composed with `layover_shadow_mask` — excluding those
            pixels first is the caller's job (see module docstring).
    """
    cos_lia, _, theta_i = _local_incidence_geometry(dem, geom)
    gamma0_linear = beta0.to_numpy() * np.sin(theta_i) / cos_lia
    with np.errstate(divide="ignore", invalid="ignore"):
        gamma0_db = 10.0 * np.log10(gamma0_linear)

    finite = np.isfinite(gamma0_db)
    nodata_fraction = 1.0 - finite.mean()
    if nodata_fraction > _MAX_NODATA_FRACTION:
        raise PactError(
            f"{nodata_fraction:.1%} of gamma0 is non-finite, exceeding the "
            f"{_MAX_NODATA_FRACTION:.0%} bound for real swath-rotation nodata — "
            "broken chain, not real geometry.",
            stage="preprocess_sar",
            record_id=str(beta0.name or "beta0"),
            reason_code="gamma0_too_much_nodata",
        )
    n_finite = int(finite.sum())
    if n_finite:
        out_of_range = finite & ((gamma0_db < _GAMMA0_DB_MIN) | (gamma0_db > _GAMMA0_DB_MAX))
        out_of_range_fraction = out_of_range.sum() / n_finite
        if out_of_range_fraction > _MAX_OUT_OF_RANGE_FRACTION:
            raise PactError(
                f"{out_of_range_fraction:.1%} of finite gamma0 pixels fall outside "
                f"[{_GAMMA0_DB_MIN}, {_GAMMA0_DB_MAX}] dB, exceeding the "
                f"{_MAX_OUT_OF_RANGE_FRACTION:.0%} bound for real land-cover variation — "
                "broken chain, not a real reading.",
                stage="preprocess_sar",
                record_id=str(beta0.name or "beta0"),
                reason_code="gamma0_implausible",
            )

    result = xr.DataArray(gamma0_db.astype(np.float32), dims=beta0.dims, coords=beta0.coords)
    result.attrs["units"] = "dB, gamma0 (terrain-flattened)"
    return result


def gamma0_range_flag(gamma0_db: xr.DataArray) -> xr.DataArray:
    """Flag finite γ⁰ pixels outside the plausible `[-35, 5]` dB range.

    `terrain_flatten` tolerates a small *fraction* of these (real land-cover
    variation — bright urban targets, water, shadow — see
    `_MAX_OUT_OF_RANGE_FRACTION`'s amendment comment) rather than clamping or
    discarding them; this is the companion flag (ADR-0028: flag, don't
    silently impute) a downstream consumer (M08's parcel aggregation) uses to
    exclude or weight them explicitly. Non-finite (nodata) pixels are never
    flagged here — that's a different condition, already self-evident from
    the value itself.

    Args:
        gamma0_db: `terrain_flatten`'s output.

    Returns:
        Bool mask, same shape. `True` = finite but outside `[-35, 5]` dB.
    """
    values = gamma0_db.to_numpy()
    finite = np.isfinite(values)
    flagged = finite & ((values < _GAMMA0_DB_MIN) | (values > _GAMMA0_DB_MAX))
    return xr.DataArray(
        flagged, dims=gamma0_db.dims, coords=gamma0_db.coords, name="gamma0_range_flag"
    )


def local_incidence_angle_deg(dem: xr.DataArray, geom: SarGeometry) -> xr.DataArray:
    """Local incidence angle (θ_lia), degrees.

    Amendment 2026-08-18 (T-030): `terrain_flatten` computes θ_lia internally
    (via `_local_incidence_geometry`) but never returned it — T-029's
    `angle_norm.normalize_incidence_angle` needs it as its `theta` input, and
    C-05's retained `local_incidence_angle_deg` feature (T-029's own DoD) is
    this value, not the ellipsoidal θ_i. See module docstring's formula;
    reduces to θ_i on flat terrain.

    Args:
        dem: Elevation, metres, same `(line, pixel)` grid as `beta0`.
        geom: Per-pixel radar geometry (see `SarGeometry`).

    Returns:
        θ_lia, degrees, same shape as `dem`.
    """
    cos_lia, _, _ = _local_incidence_geometry(dem, geom)
    theta_lia_deg = np.rad2deg(np.arccos(cos_lia))
    return xr.DataArray(
        theta_lia_deg.astype(np.float32),
        dims=dem.dims,
        coords=dem.coords,
        name="local_incidence_angle_deg",
    )


def layover_shadow_mask(dem: xr.DataArray, geom: SarGeometry) -> xr.DataArray:
    """Flag layover and shadow pixels from DEM-derived local geometry.

    Layover: the range-facing slope angle (`arctan(∂h/∂x)`) meets or
    exceeds the ellipsoidal incidence angle — a front slope so steep it
    "outruns" the incidence angle, the standard SAR layover criterion.
    Shadow: `cos(θ_lia) <= 0` (local incidence angle ≥ 90°) — the surface
    faces away from or edge-on to the sensor.

    Args:
        dem: Elevation, metres, dims `(line, pixel)`.
        geom: Per-pixel radar geometry (see `SarGeometry`).

    Returns:
        Bool mask, same shape as `dem`. `True` = layover or shadow.
    """
    cos_lia, dh_dx, theta_i = _local_incidence_geometry(dem, geom)
    layover = np.arctan(dh_dx) >= theta_i
    shadow = cos_lia <= 0.0
    return xr.DataArray(layover | shadow, dims=dem.dims, coords=dem.coords, name="layover_shadow")


def _gcps_from_dataset(gcp: xr.Dataset) -> list[GroundControlPoint]:
    lines = gcp["line"].to_numpy()
    pixels = gcp["pixel"].to_numpy()
    lat = gcp["latitude"].to_numpy()
    lon = gcp["longitude"].to_numpy()
    height = gcp["height"].to_numpy()
    return [
        GroundControlPoint(
            row=float(lines[i]),
            col=float(pixels[j]),
            x=float(lon[i, j]),
            y=float(lat[i, j]),
            z=float(height[i, j]),
        )
        for i in range(len(lines))
        for j in range(len(pixels))
    ]


def geocode(
    raster: xr.DataArray, geom: SarGeometry, dst_crs: str, resolution_m: float
) -> xr.DataArray:
    """Reproject a `(line, pixel)` SAR-geometry raster onto a regular map
    grid, via GCP-based (thin-plate-spline) reprojection — see module
    docstring's scope decision (not full orbit-based Range-Doppler
    simulation).

    Args:
        raster: `(line, pixel)` SAR-geometry raster, e.g. `terrain_flatten`'s γ⁰.
        geom: `geom.gcp` supplies the `(line, pixel) -> (lon, lat, height)` tie points.
        dst_crs: Target CRS, e.g. `"EPSG:32643"` — must be projected (metres),
            since `resolution_m` is in target-CRS units.
        resolution_m: Output pixel size, target-CRS units.

    Returns:
        Geocoded raster, dims `(y, x)`, CRS recorded via `.rio.crs` —
        deterministic given identical inputs.
    """
    # GCP_TPS (thin-plate spline), not GDAL's default polynomial-order
    # auto-selection: with few, regularly-spaced GCPs (small fixtures, and
    # plausibly a real product's coarse geolocation grid too) the
    # auto-selected polynomial order can be numerically degenerate
    # ("Transform is not solvable") even though the point set is perfectly
    # good data — TPS has no such order-selection failure mode.
    gcps = _gcps_from_dataset(geom.gcp)
    src_crs = CRS.from_epsg(4326)
    dst_crs_obj = CRS.from_string(dst_crs)
    dst_transform, dst_width, dst_height = calculate_default_transform(
        src_crs,
        dst_crs_obj,
        raster.sizes["pixel"],
        raster.sizes["line"],
        gcps=gcps,
        resolution=resolution_m,
        SRC_METHOD="GCP_TPS",
    )
    destination = np.full((dst_height, dst_width), np.nan, dtype=np.float32)
    reproject(
        source=raster.to_numpy().astype(np.float32),
        destination=destination,
        src_crs=src_crs,
        gcps=gcps,
        dst_transform=dst_transform,
        dst_crs=dst_crs_obj,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
        SRC_METHOD="GCP_TPS",
    )
    result = xr.DataArray(destination, dims=("y", "x"), name=raster.name)
    result = result.rio.write_crs(dst_crs_obj)
    result.rio.write_transform(dst_transform, inplace=True)
    return result
