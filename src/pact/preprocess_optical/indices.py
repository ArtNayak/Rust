"""Optical spectral indices — M05, ADR-0028, T-032.

Every index below is `WebSearch`-confirmed against its originating paper, not
guessed. Band choice: `ndvi`/`evi2` use Sentinel-2 B8 (842 nm, broad NIR —
their originating literature's own NIR band); `ndre1`/`ndre2`/`ndwi`/`ndmi`
use B8A (865 nm, narrow NIR — the literature source found for each of these
specifically pairs narrow NIR against a red-edge/SWIR band). Both are
resampled to a common 10 m grid regardless (ADR-0005), so neither choice
costs an extra resampling step.

**Formulas, bands, sources:**

- `ndvi`  = (B8-B4)/(B8+B4)                              — Rouse et al. 1974.
- `evi2`  = 2.5*(B8-B4)/(B8+2.4*B4+1)                     — Jiang et al. 2008,
  Remote Sensing of Environment 112(10). Valid range `[-1.04, 2.488]`
  (empirically-observed, not the naive `[-1,1]` NDVI-style bound).
- `ndre1` = (B8A-B5)/(B8A+B5)  — RE1, 705 nm              — NDRE (Barnes et al.
  2000) numbered-variant convention: NDRE*n* substitutes Sentinel-2's *n*-th
  red-edge channel for RE1.
- `ndre2` = (B8A-B6)/(B8A+B6)  — RE2, 740 nm              — same convention.
- `cire`  = (B7/B5)-1                                     — Gitelson et al.
  2003/2005; Clevers & Gitelson 2013 (S2/S3 red-edge retrieval).
- `redsi` = [40*(B7-B4) - 118*(B5-B4)] / (2*B4)           — Zheng et al. 2018,
  Sensors 18(3):868 ("New Spectral Index for Detecting Wheat Yellow Rust").
  Triangle-area index over B4 (red), B5 (RE1), B7 (RE3).
- `psri`  = (B4-B2)/B6                                    — Merzlyak et al.
  1999 (carotenoid/chlorophyll ratio, senescence).
- `ari`   = (1/B3)-(1/B5)                                 — Gitelson, Merzlyak
  & Chivkunova 2001 (anthocyanin content).
- `ndwi`  = (B3-B8A)/(B3+B8A)                              — McFeeters 1996.
- `ndmi`  = (B8A-B11)/(B8A+B11)                            — Gao 1996.

**Divide-by-zero.** `cire`/`redsi`/`psri`/`ari` are single-band-denominator
ratios (not the `(a-b)/(a+b)` normalized-difference form) — mathematically
unbounded as that band's reflectance approaches 0. No source found for these
four gives a hard numeric valid range (confirmed via their originating
papers, not just secondary summaries); inventing one would be an unsourced
guess, which ADR-0028 forbids. `INDEX_REGISTRY[name].valid_range` is `None`
for these four — only the shared divide-by-zero guard applies. The other six
are the `(a-b)/(a+b)` form, mathematically bounded to `[-1, 1]` for any
non-negative reflectance inputs (`evi2` is the one exception, see above).

Every formula routes its division through `_safe_div`, which returns NaN
(never 0) wherever the denominator is exactly 0 — the NaN value itself is
the "flag" (`result.isnull()`); DoD's own phrase, no second return channel.
`_mask_out_of_range` extends the same NaN-is-the-flag rule to a computed
value that falls outside its `valid_range`: real BOA reflectance can go
slightly negative at dark-target/shadow pixels (confirmed against real
Sentinel-2 data, T-038's live pilot — see `_mask_out_of_range`'s docstring
and `PROGRESS.md` OBS-018), which can push a near-zero denominator's ratio
outside its physical range. NaN, not a clip to the boundary — the ratio is
undefined there, not "very negative"/"very positive" (ADR-0028: "clipping
requires a recorded decision"; the recorded decision is NaN, not clipping).
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import xarray as xr

from pact.core.logging import get_logger

_LOGGER = get_logger(__name__)


class IndexSpec(NamedTuple):
    """Metadata entry for `INDEX_REGISTRY` — name -> (bands, formula, valid range, source)."""

    bands: tuple[str, ...]
    formula: str
    valid_range: tuple[float, float] | None
    source: str


def _safe_div(num: xr.DataArray, denom: xr.DataArray) -> xr.DataArray:
    """`num / denom`, with an exactly-zero denominator returning NaN, never 0."""
    with np.errstate(divide="ignore", invalid="ignore"):
        result = num / denom
    return xr.where(denom == 0, np.nan, result)


def _mask_out_of_range(
    value: xr.DataArray, valid_range: tuple[float, float] | None, name: str
) -> xr.DataArray:
    """NaN any finite `value` pixel falling outside `valid_range` — undefined, not clipped.

    Originally raised `DataContractViolation` and quarantined the whole scene
    (ADR-0028: "reflectance outside [0, 1.6]... all raise. Clipping requires
    a recorded decision."). T-038's live pilot (PROGRESS.md OBS-018) found
    this makes essentially every real Sentinel-2 scene unprocessable: real
    BOA reflectance legitimately goes slightly negative at dark-target/
    shadow pixels (a documented atmospheric-correction artifact, confirmed
    against real pixel data this session — B04 min -0.022, 4,539/117.6M
    NDVI pixels [0.004%] outside [-1,1] on one real scene), not a corrupted
    band as the pre-live-run assumption here previously read.

    Recorded decision (operator, T-038, 2026-08-21): NaN the affected
    pixels, not clip them to the boundary. A near-zero/negative denominator
    makes the ratio genuinely undefined, not "very negative" or "very
    positive" — clipping would assign a specific fabricated value to an
    undefined quantity. NaN is the existing convention for "no valid value
    here" (`_safe_div`'s exact-zero case, same NaN-is-the-flag rule this
    module's docstring already states) — this extends the same rule from
    "denominator exactly 0" to "ratio outside its physical range", not a new
    pattern. Logged (`_LOGGER.warning`), not silent (R7) — but no longer a
    per-scene quarantine over what is expected sensor/atmospheric noise, not
    scene-level corruption.

    Args:
        value: Computed index values.
        valid_range: `(lo, hi)`, or `None` for an index with no enforced
            range (see module docstring's "Divide-by-zero" section).
        name: Index name, for the log message only.

    Returns:
        `value` with out-of-range finite pixels replaced by NaN. Unchanged
        if `valid_range` is `None` or every finite pixel is already in range.
    """
    if valid_range is None:
        return value
    lo, hi = valid_range
    out_of_range = np.isfinite(value) & ((value < lo) | (value > hi))
    n_bad = int(out_of_range.sum())
    if n_bad:
        n_total = int(np.isfinite(value).sum())
        _LOGGER.warning(
            "%s: %d/%d finite pixel(s) outside valid range [%s, %s], set to NaN "
            "(undefined ratio, real atmospheric-correction noise -- see OBS-018).",
            name,
            n_bad,
            n_total,
            lo,
            hi,
        )
    return value.where(~out_of_range)


def ndvi(nir: xr.DataArray, red: xr.DataArray) -> xr.DataArray:
    """Normalized Difference Vegetation Index (Rouse et al. 1974). Bands: B8, B4."""
    value = _safe_div(nir - red, nir + red)
    return _mask_out_of_range(value, (-1.0, 1.0), "ndvi")


def evi2(nir: xr.DataArray, red: xr.DataArray) -> xr.DataArray:
    """Two-band EVI (Jiang et al. 2008). Bands: B8, B4."""
    value = _safe_div(2.5 * (nir - red), nir + 2.4 * red + 1)
    return _mask_out_of_range(value, (-1.04, 2.488), "evi2")


def ndre1(nir: xr.DataArray, re1: xr.DataArray) -> xr.DataArray:
    """NDRE, RE1=705nm (Barnes et al. 2000 numbering). Bands: B8A, B5."""
    value = _safe_div(nir - re1, nir + re1)
    return _mask_out_of_range(value, (-1.0, 1.0), "ndre1")


def ndre2(nir: xr.DataArray, re2: xr.DataArray) -> xr.DataArray:
    """NDRE, RE2=740nm (Barnes et al. 2000 numbering). Bands: B8A, B6."""
    value = _safe_div(nir - re2, nir + re2)
    return _mask_out_of_range(value, (-1.0, 1.0), "ndre2")


def cire(re3: xr.DataArray, re1: xr.DataArray) -> xr.DataArray:
    """Red-edge chlorophyll index (Gitelson et al. 2003/2005). Bands: B7, B5. Unbounded."""
    value = _safe_div(re3, re1) - 1
    return value


def redsi(re3: xr.DataArray, re1: xr.DataArray, red: xr.DataArray) -> xr.DataArray:
    """Red-Edge Disease Stress Index (Zheng et al. 2018). Bands: B7, B5, B4. Unbounded."""
    numerator = 40.0 * (re3 - red) - 118.0 * (re1 - red)
    value = _safe_div(numerator, 2.0 * red)
    return value


def psri(red: xr.DataArray, blue: xr.DataArray, re2: xr.DataArray) -> xr.DataArray:
    """Plant Senescence Reflectance Index (Merzlyak et al. 1999). Bands: B4, B2, B6. Unbounded."""
    value = _safe_div(red - blue, re2)
    return value


def ari(green: xr.DataArray, re1: xr.DataArray) -> xr.DataArray:
    """Anthocyanin Reflectance Index (Gitelson et al. 2001). Bands: B3, B5. Unbounded."""
    return _safe_div(xr.ones_like(green), green) - _safe_div(xr.ones_like(re1), re1)


def ndwi(green: xr.DataArray, nir_narrow: xr.DataArray) -> xr.DataArray:
    """McFeeters 1996 water index. Bands: B3, B8A."""
    value = _safe_div(green - nir_narrow, green + nir_narrow)
    return _mask_out_of_range(value, (-1.0, 1.0), "ndwi")


def ndmi(nir_narrow: xr.DataArray, swir1: xr.DataArray) -> xr.DataArray:
    """Gao 1996 moisture index. Bands: B8A, B11."""
    value = _safe_div(nir_narrow - swir1, nir_narrow + swir1)
    return _mask_out_of_range(value, (-1.0, 1.0), "ndmi")


INDEX_REGISTRY: dict[str, IndexSpec] = {
    "ndvi": IndexSpec(("B8", "B4"), "(B8-B4)/(B8+B4)", (-1.0, 1.0), "Rouse et al. 1974"),
    "evi2": IndexSpec(
        ("B8", "B4"), "2.5*(B8-B4)/(B8+2.4*B4+1)", (-1.04, 2.488), "Jiang et al. 2008, RSE 112(10)"
    ),
    "ndre1": IndexSpec(
        ("B8A", "B5"), "(B8A-B5)/(B8A+B5)", (-1.0, 1.0), "Barnes et al. 2000 (RE1=705nm)"
    ),
    "ndre2": IndexSpec(
        ("B8A", "B6"), "(B8A-B6)/(B8A+B6)", (-1.0, 1.0), "Barnes et al. 2000 (RE2=740nm)"
    ),
    "cire": IndexSpec(
        ("B7", "B5"), "(B7/B5)-1", None, "Gitelson et al. 2003/2005; Clevers & Gitelson 2013"
    ),
    "redsi": IndexSpec(
        ("B7", "B5", "B4"),
        "[40*(B7-B4)-118*(B5-B4)]/(2*B4)",
        None,
        "Zheng et al. 2018, Sensors 18(3):868",
    ),
    "psri": IndexSpec(("B4", "B2", "B6"), "(B4-B2)/B6", None, "Merzlyak et al. 1999"),
    "ari": IndexSpec(("B3", "B5"), "(1/B3)-(1/B5)", None, "Gitelson, Merzlyak & Chivkunova 2001"),
    "ndwi": IndexSpec(("B3", "B8A"), "(B3-B8A)/(B3+B8A)", (-1.0, 1.0), "McFeeters 1996"),
    "ndmi": IndexSpec(("B8A", "B11"), "(B8A-B11)/(B8A+B11)", (-1.0, 1.0), "Gao 1996"),
}
