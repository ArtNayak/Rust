"""Cross-cutting numeric/policy constants that aren't config — M01.

Config (`configs/`) holds values a researcher might reasonably sweep or
override per run. This file holds values that never change with the
experiment — currently just HTTP retry policy for CDSE clients (M03's STAC
search/download, and M04's orbit-file lookup as of T-027), the SAR
incidence-angle normalization constants (M04, T-029), and the GDD
thermal-time and conducive-hours constants (M06, T-036/T-037).
"""

from __future__ import annotations

from urllib3.util.retry import Retry

# Q17 default (docs/08-OPEN-QUESTIONS.md): "Reference 38°, exponent n=2.0
# (standard for vegetated surfaces)". Cosine-power correction reference angle
# and exponent for `angle_norm.normalize_incidence_angle` — ADR-0004's
# "incidence-angle normalization" chain step.
REF_INCIDENCE_ANGLE_DEG = 38.0
INCIDENCE_ANGLE_EXPONENT = 2.0

# ADR-0007: thermal time tau(t) = sum(max(0, min(T_mean, t_cap) - t_base)),
# t_base=0C/t_cap=30C "for wheat" -- the ADR's own stated decision, the
# temporal axis lever L2 depends on. Passed explicitly to
# `meteo.gdd.daily_gdd`, same "caller-supplied, not read from config
# internally" convention as the incidence-angle pair above.
GDD_T_BASE_C = 0.0
GDD_T_CAP_C = 30.0

# Q18 default (docs/08-OPEN-QUESTIONS.md): "8-15C with RH > 90%, per
# stripe-rust infection epidemiology". WebSearch-confirmed against Chen, X.M.
# (2005) "Epidemiology and control of stripe rust [Puccinia striiformis f.
# sp. tritici] on wheat", Canadian Journal of Plant Pathology, and UC ANR
# extension guidance: optimal infection/sporulation ~10-15.5C (50-60F),
# pathogen active ~4-21C (40-70F), requiring several hours of free
# moisture/high humidity on the leaf surface. Passed explicitly to
# `meteo.conducive.conducive_hours`, same convention as the pairs above.
CONDUCIVE_T_LO_C = 8.0
CONDUCIVE_T_HI_C = 15.0
CONDUCIVE_RH_THRESHOLD_PCT = 90.0

# Standard remote-sensing NDVI interpretation ranges (USGS EROS; widely cited
# thresholds, not this project's own invention): <0.2 bare soil/water/built-up,
# 0.2-0.4 sparse/stressed vegetation, >0.4 dense healthy vegetation. Used by
# `parcels.labels.sample_label_candidates` to pick two visually distinguishable
# candidate pools -- T-038's live pilot (PROGRESS.md OBS-021) found a naive
# rank-based (bottom-half/top-half) split doesn't work in a densely-cultivated
# district: only ~4% of Ambala's real Rabi-season pixels are below 0.2, so a
# "bottom half" pool was still mostly cropland, just less peak-green,
# genuinely indistinguishable by eye from the "top half".
CANDIDATE_LOW_NDVI_THRESHOLD = 0.2
CANDIDATE_HIGH_NDVI_THRESHOLD = 0.5

# Q16 default (docs/08-OPEN-QUESTIONS.md): "value from wheat phenology
# literature ... source cited ... treat as a config value." Winter-wheat
# emergence GDD requirement, base 0C (matches this project's own
# GDD_T_BASE_C): WebSearch-confirmed agronomy extension guidance --
# ~80 GDD to germinate + ~50 GDD to emerge, ~130 GDD total. Used by
# `phenology.sowing.estimate_sowing_date` (T-047) as `cfg.phenology.
# emergence_gdd_requirement`'s default. No real per-parcel sowing records
# exist yet to adjust it against (Q16's "validate ... and adjust once");
# revisit once T-049/real anchoring data exists.
GDD_EMERGENCE_REQUIREMENT_C = 130.0

# Q15 default (docs/08-OPEN-QUESTIONS.md): "Approximately first-node stage to
# late grain fill. Set initial bounds from wheat GDD literature in Phase 3,
# validate against observed NDVI curves, and record the final values in
# config." Cumulative GDD since sowing, base 0C (matches GDD_T_BASE_C).
# WebSearch-confirmed agronomy sources: ~400-500 GDD sowing-to-jointing/
# first-node (Zadoks 31, ~100 GDD/leaf phyllochron to the 4-5 leaf stage
# jointing reaches), ~1330 GDD sowing-to-maturity (NDAWN's "~2400 GDD degF,
# base 32F" converted to Celsius-degree-days, /1.8) -- late grain fill sits
# somewhat before full maturity. No real anchored phenology-vs-GDD curves
# exist yet to validate against (same gap as GDD_EMERGENCE_REQUIREMENT_C);
# working defaults, revisit before Gate G3. Used by
# `phenology.thermaltime.analysis_window_tau` (T-048) as
# `cfg.phenology.analysis_window_{start,end}_gdd`'s defaults.
ANALYSIS_WINDOW_START_GDD_C = 450.0
ANALYSIS_WINDOW_END_GDD_C = 1200.0

# ADR-0013's self-reference: "fit the parcel's own trajectory over the early,
# pre-symptomatic part of the window." Cumulative GDD since sowing, base 0C
# (matches GDD_T_BASE_C). WebSearch-confirmed plant-pathology literature:
# wheat stripe/yellow rust's latent period (infection to visible symptoms) is
# commonly cited as 10-14 days at the ~10-15C mean temperatures typical of a
# Punjab Rabi winter (Frontiers 2026, fpls.2026.1812395; PMC9504906) -- the
# symptom-free window before rust becomes visible. ~14 days x ~10.7C mean
# ~= 150 GDD. No real anchored self-reference data exists yet to validate
# against (same gap as GDD_EMERGENCE_REQUIREMENT_C/ANALYSIS_WINDOW_*_GDD_C);
# working default, revisit before Gate G3. Used by
# `references.selfref.fit_early_trajectory` (T-052) as `cfg.references.
# self_ref_tau_cutoff_gdd`'s default.
SELF_REF_TAU_CUTOFF_GDD = 150.0

# CDSE's STAC API rate-limits per IP (observed live, 2026-08-18: a wide-window
# search returned HTTP 429 "WAF: Rate limit exceeded" on the second page).
# No documented quota is published, so this is a general-purpose HTTP retry
# policy, not a number sourced from CDSE docs: exponential backoff, retry on
# 429/5xx, and honour a `Retry-After` header if CDSE sends one.
#
# total=5/backoff_factor=1.0 (~31s max) was live-verified 2026-08-18 to
# recover an ISOLATED 429. It was NOT enough for SUSTAINED load: a real
# multi-district production search (2026-09-13, `region=primary`) hit
# repeated 429s across consecutive district-seasons' worth of paginated
# requests and exhausted the 31s budget (MaxRetryError: "too many 429 error
# responses"). This is a token-bucket-style WAF limit, not a hard per-request
# cap -- it recovers, just not within 31s under sustained request volume.
# total=8/backoff_factor=2.0 (~6m20s max if every retry escalates, almost
# always far less in practice since Retry-After is honoured when CDSE sends
# one) is the patience this batch job (unattended, no latency requirement --
# ADR-0026) can afford. A stricter per-request throttle was considered and
# rejected: this constant already gates every HTTP request through the
# shared session/StacApiIO (`stac.py::open_stac_client`, `download.py`,
# `preprocess_sar/{calibrate,dem}.py`) -- fixing it here fixes every caller,
# no new pacing mechanism needed.
STAC_RETRY_POLICY = Retry(
    total=8,
    backoff_factor=2.0,
    status_forcelist=(429, 500, 502, 503, 504),
    respect_retry_after_header=True,
    allowed_methods=frozenset({"GET", "POST"}),
)
