# 02 — Module Specifications

Each module below states: **Responsibility**, **Inputs**, **Outputs**, **Public API**, **Key decisions (ADRs)**, **Failure modes**, **Required tests**.

Signatures are the contract. If implementation forces a change, that is a design change: record it in `PROGRESS.md` and update this file in the same commit.

---

## M01 — `core`

**Responsibility.** Cross-cutting primitives. Everything else imports from here; this imports from nothing in the project.

**Public API**

```python
# config.py
def load_config(overrides: list[str] | None = None) -> DictConfig: ...
def config_hash(cfg: DictConfig) -> str: ...          # stable 12-char hash

# paths.py
class Paths:                                           # all paths derived from cfg.paths.root
    raw: Path; interim: Path; processed: Path
    featurestore: Path; quarantine: Path; outputs: Path; runs: Path
def get_paths(cfg: DictConfig) -> Paths: ...

# seeds.py
def set_all_seeds(seed: int, deterministic: bool = True) -> None: ...
def seed_worker(worker_id: int) -> None: ...           # DataLoader worker seeding

# types.py  — typed aliases and enums used across modules
class Modality(StrEnum): SAR = "sar"; OPT = "opt"; MET = "met"
class SeverityLevel(IntEnum): ABSENT=0; TRACE=1; LOW=2; MODERATE=3; SEVERE=4
class PassDirection(StrEnum): ASCENDING="asc"; DESCENDING="desc"
class SplitRegime(StrEnum): R1="r1_random"; R2="r2_spatial"; R3="r3_temporal"; R4="r4_spatiotemporal"; R5="r5_hardtransfer"
class QualityFlag(IntEnum): CLEAN=0; PARTIAL=1; FALLBACK=2

# exceptions.py
class PactError(Exception): ...
class DataContractViolation(PactError): ...
class LeakageError(PactError): ...                     # raised by leakage guards
class QuarantineError(PactError): ...                  # record quarantined, pipeline continues
class MissingDataError(PactError): ...                 # never silently imputed — ADR-0028

# caching.py
def stage_is_stale(stage: str, inputs: list[Path], cfg: DictConfig) -> bool: ...
def write_stage_manifest(stage: str, inputs: list[Path], outputs: list[Path], cfg: DictConfig) -> None: ...

# manifest.py
def hash_file(p: Path) -> str: ...
def hash_dataset(paths: list[Path]) -> str: ...        # order-independent content hash
def git_commit() -> str: ...
def provenance_record(cfg: DictConfig) -> dict: ...    # config hash + data hash + commit + env

# logging.py
def get_logger(name: str) -> Logger: ...               # structured, run-id tagged
```

**Key decisions.** ADR-0001 (Python 3.11, uv), ADR-0022 (Hydra + MLflow), ADR-0023 (reproducibility), ADR-0026 (caching), ADR-0028 (failure policy).

**Failure modes.** Config hash unstable across dict ordering → use canonical YAML serialization. Path resolution differing between CLI and test → always derive from `cfg.paths.root`, never `os.getcwd()`.

**Required tests.** Config hash stability under key reordering; seed determinism across two runs of the same op; `stage_is_stale` correctly detects input, config, and code changes; provenance record contains all four identifiers.

---

## M02 — `groundtruth`

**Responsibility.** Turn ICAR-IIWBR newsletters into a structured, geocoded, severity-normalized, machine-readable surveillance dataset; build labelled bags with matched negatives. **This is the highest-value and highest-risk module in the project** — everything downstream is bounded by its output quality.

**Inputs.** ICAR-IIWBR Wheat Crop Health Newsletter PDFs (`data/raw/groundtruth/newsletters/`); RustTracker exports; administrative boundary shapefiles; state/KVK bulletins for non-rust stress labels.

**Outputs.** `SurveillanceRecord` table, `Bag` table, `NegativePool` table — contracts C-01, C-02, C-03.

**Public API**

```python
# collect.py — T-011
def discover_issues(cfg) -> list[dict]: ...              # scrape live pages + Wayback fallback
def parse_issue_metadata(url: str, link_text: str) -> dict: ...  # {issue_date, volume, season}
def download_issue(entry: dict, dest_dir: Path) -> dict: ...     # → one manifest row, checksummed
def collect_newsletters(cfg) -> pd.DataFrame: ...         # → source manifest, contract-free (raw stage)
def coverage_report(manifest: pd.DataFrame, season_start: int, season_end: int,
                    min_fraction: float, expected_per_season: int) -> dict: ...

# extract.py
def extract_newsletter(pdf: Path) -> list[RawObservation]: ...
#   T-116: one row per named district (prose section split on ; / , / "and",
#   clause fragments dropped) — was one ";"-joined blob per section; plus
#   per-row severity from a table's severity/ACI/reaction column, and a
#   next-sentence severity fallback when the rust sentence carries none.
def extract_all(dir: Path, cfg) -> pd.DataFrame: ...   # → raw observation table
def flag_low_confidence(df: pd.DataFrame) -> pd.DataFrame: ...  # needs manual review

# extract.py — T-016
def assign_validity_window(df: pd.DataFrame, manifest: pd.DataFrame,
                           cfg=None) -> pd.DataFrame: ...  # → + valid_from, valid_to, temporal_needs_review

# severity.py
SEVERITY_VOCAB: dict[str, SeverityLevel]               # documented mapping, ADR-0010
def normalize_severity(raw: str, cobb_pct: float | None, host_response: str | None
                       ) -> tuple[SeverityLevel, float]: ...   # (level, confidence)
def parse_modified_cobb(s: str) -> tuple[float | None, str | None]: ...

# boundaries.py — T-014
BOUNDARY_VINTAGE: dict[str, str]                       # source, commit, build date — recorded, single fixed vintage
REORGANIZATION_EVENTS: list[dict[str, str]]             # explicit, cited list of district reorganizations in the study period
def download_boundary(level: str, cfg, dest_dir: Path) -> Path: ...    # level: state | district | block
def load_boundaries(path: Path) -> gpd.GeoDataFrame: ...      # validates CRS + geometry validity, raises otherwise
def flag_reorganized_districts(cfg) -> pd.DataFrame: ...      # REORGANIZATION_EVENTS within cfg.data.seasons window
def acquire_boundaries(cfg) -> dict[str, gpd.GeoDataFrame]: ...  # {"state":..., "district":..., "block":...}

# geocode.py
_DISTRICT_ALIASES: dict[str, str]   # T-116: explicit, hand-verified newsletter→boundary name map
                                    # (Ropar→Rupnagar, …); exact lookup, not fuzzy. Plus a
                                    # last-token retry for "<village> <district>" blobs.
def geocode_survey_unit(state: str, district: str, block: str | None, village: str | None
                        ) -> tuple[Polygon, GeocodePrecision]: ...
def geocode_table(df: pd.DataFrame, boundaries: gpd.GeoDataFrame) -> gpd.GeoDataFrame: ...

# crosscheck.py
def crosscheck_rusttracker(records: gpd.GeoDataFrame, rt: pd.DataFrame) -> gpd.GeoDataFrame: ...
def agreement_report(records: gpd.GeoDataFrame) -> dict: ...

# corrections.py — T-127 (2026-10-07). Data table: configs/data/groundtruth_corrections.yaml
def load_corrections(path: Path) -> dict: ...                  # {"corrections": [...], "scope_annotations": [...]}
def apply_corrections(records: gpd.GeoDataFrame, spec: dict, boundaries: gpd.GeoDataFrame
                      ) -> tuple[gpd.GeoDataFrame, pd.DataFrame]: ...   # (corrected, quarantined)
#   fix: absolute `set` of state/rust_type/severity_raw; a state change is RE-GEOCODED and must
#   resolve to a clean district polygon or it raises; a flip to `none` gets severity 0 + relaxed pool.
#   quarantine: unrepairable labels removed WITH a reason_code (never silent, never guessed).
#   Selectors assert n_expected; every entry carries its verbatim source quote. Adds columns
#   `correction_id`, `scope_inferred` (bool|None) to the records; bags carry `scope_inferred`.

# negatives.py
def build_matched_negatives(positives: gpd.GeoDataFrame, all_records: gpd.GeoDataFrame,
                            cfg) -> gpd.GeoDataFrame: ...     # strict matching, ADR-0012
def build_relaxed_negatives(...) -> gpd.GeoDataFrame: ...     # reported separately
def matching_report(pos, neg) -> dict: ...                    # covariate balance table

# bags.py
def build_bags(records: gpd.GeoDataFrame, parcels: gpd.GeoDataFrame, cfg) -> pd.DataFrame: ...
def label_budget_report(bags: pd.DataFrame) -> dict: ...      # drives Gate G1
```

**Key decisions.** ADR-0010 (severity scale), ADR-0012 (matched negatives), ADR-0009 (bag formulation).

**Failure modes.**
- PDF text extraction fails or newsletters use tables/images → per-issue extraction confidence; low-confidence issues routed to a manual-review CSV rather than dropped.
- Severity vocabulary varies between issues → `SEVERITY_VOCAB` is explicit and versioned; unmapped terms raise, they do not default to ABSENT.
- District boundaries change between years → use a fixed boundary vintage, record it; flag districts affected by reorganization.
- **Absence of a report treated as absence of disease** → forbidden. Negatives must be explicitly "no rust observed", per ADR-0012.
- Temporal validity: a survey is informative over a window, not an instant → every record carries `valid_from` / `valid_to` (`assign_validity_window`, T-016). An implausible extracted `survey_date` (typo, stale reference) is never trusted as the anchor — falls back to the issue's own reporting month, flagged for review, same "flag anomalies, never guess" rule as geocoding.
- RustTracker.org (secondary ground truth) has no live or archived structured survey export obtainable (verified 2026-08-16: live site redirects to a CIMMYT WordPress signup screen; the most recent live Wayback capture's own "Survey Data" section was only an iframe onto a now-dead third-party widget, not native data) → `crosscheck_rusttracker`/`agreement_report` (T-017) are built and tested against a documented `rt` schema, and run against zero real matches until an export surfaces — recorded as a limitation (`PROGRESS.md`), never silently treated as a completed cross-check.
- Relative orbit (an ADR-0012 negative-matching criterion) isn't knowable at `SurveillanceRecord` scope — `SceneInventory` (C-04) is an M03 artifact not built until T-023+, after parcel/scene intersection. `build_matched_negatives` (T-018) matches on season, district, and reporting-window proximity only; `matching_report` records orbit/pass-direction balance as `None` (never fabricated) until a later task joins scene data in.
- **No structured, district-date resolution source of non-rust wheat stress events (lodging, terminal heat, aphid, nitrogen deficiency) is publicly available for the project's 2018-19–2025-26 span** (verified 2026-08-17, T-019: live-checked KVK sites/national portal, Punjab state agriculture department, IMD/GKMS Agromet Advisory Bulletins, girdawari/crop-damage-survey channels, data.gov.in, and the National Pest Surveillance System — each is either forward-looking-only, operationally real but not publicly published, event-driven and reported only via news, or postdates most of the study period). ADR-0027's rung-1 discriminating negative class is therefore **not built**; the finding is recorded as a limitation (feeds Gate G1 and T-103), not silently treated as attempted-and-succeeded — same "flag anomalies, never guess" precedent as the RustTracker finding above.

**Required tests.** Severity parser against a table of ≥30 real newsletter strings including modified-Cobb forms; unmapped severity term raises; geocode precision recorded and never silently upgraded; RustTracker cross-check never overwrites the primary label, matches only within a record's temporal window, and reports `None` (not a fabricated rate) when nothing matched; matched-negative sampler produces covariate-balanced pools (assert balance on the sowing-window proxy and district; orbit balance is reported as unavailable, not asserted, pending M03 scene data — T-018); bag construction never places one parcel in two bags for the same date.

---

## M03 — `acquisition`

**Responsibility.** Find, inventory, and download Sentinel-1/2 scenes; compute actual revisit statistics.

**Public API**

```python
# stac.py
def search_s1(aoi: Polygon, start: date, end: date, cfg) -> list[SceneMeta]: ...
def search_s2(aoi: Polygon, start: date, end: date, cfg) -> list[SceneMeta]: ...

# inventory.py
def build_inventory(scenes: list[SceneMeta]) -> pd.DataFrame: ...   # contract C-04
def filter_inventory(inv: pd.DataFrame, cfg) -> pd.DataFrame: ...   # orbit, mode, pol, cloud

# download.py
def download_scenes(inv: pd.DataFrame, dest: Path, cfg, *,
                    checkpoint: Callable[[pd.DataFrame], None] | None = None) -> pd.DataFrame: ...
    # resumable, checksummed. `checkpoint`, added live 2026-09-13 (PROGRESS.md
    # "Live incident"): called with the current partial inv after every scene,
    # not just once at the end -- this module still owns no disk I/O itself
    # (inventory.py's own precedent), the caller decides where it lands.

# revisit.py
def revisit_statistics(inv: pd.DataFrame, by: list[str]) -> pd.DataFrame: ...
def constellation_regime(d: date) -> str: ...   # "2sat_6day" | "1sat_12day" | "3sat_transition"
def revisit_report(inv: pd.DataFrame) -> dict: ...   # Gate G2 input; feeds decimation experiment

# gee.py — amendment 2026-09-05 (T-112). PROVISIONAL, Gate G3 pilot only
# (ADR-0003 amendment). Sunsets at G3 re-evaluation; not reachable from
# scripts/03_preprocess.py. Each ee.Image is one real acquisition — no
# server-side compositing/gap-fill (ADR-0008). S1_GRD is GEE's σ⁰≈γ⁰
# (recorded provisional deviation from ADR-0004).
def init_ee(cfg) -> None: ...   # ee.Initialize(project=cfg.gee.project); raises if unset
def fetch_optical_obs(parcels: gpd.GeoDataFrame, start: date, end: date, cfg) -> pd.DataFrame: ...
    # one row per (parcel_id, acquisition_time): 10 bands b02..b12 (mean 0-1) +
    # <band>_std, ndvi/ndvi_std/ndvi_p90_p10/ndre_std (within-parcel
    # heterogeneity of server-side indices), valid_pixel_frac, cloud_proximity_px.
    # No-coverage rows dropped + count logged (C-05 "absence of a row").
def fetch_sar_obs(parcels: gpd.GeoDataFrame, start: date, end: date, cfg) -> pd.DataFrame: ...
    # one row per (parcel_id, acquisition_time): gamma0_v{v,h}_db (mean) +
    # _std_db + _p90_p10_db, local_incidence_angle_deg, pass_direction, relative_orbit.
```

**Key decisions.** ADR-0003 (CDSE STAC over GEE; amended 2026-09-05 for a one-time GEE pilot exception), ADR-0026 (resumable caching).

**Failure modes.** CDSE rate limits and token expiry → exponential backoff, token refresh, resumable partial downloads with checksum verification. Scene present in catalogue but retrieval fails → quarantine with reason, continue. Mixing relative orbits within a district silently → orbit is a first-class inventory field and a stratification key (ADR-0012).

**Required tests.** Inventory schema contract; `constellation_regime` correct at every documented boundary date; download resumption after simulated interruption; revisit statistics on a synthetic inventory with known gaps.

---

## M04 — `preprocess_sar`

**Responsibility.** Sentinel-1 GRD → analysis-ready γ⁰ in a common CRS, terrain-flattened, angle-normalized.

**Chain (order is fixed):** apply orbit file → thermal noise removal → border noise removal → radiometric calibration to β⁰ → terrain flattening to γ⁰ using DEM → geocoding (Range-Doppler terrain correction) → dB conversion → incidence-angle normalization.

**Public API**

```python
# chain.py
def process_scene(scene: Path, dem: Path, cfg) -> Path: ...           # → interim GeoTIFF
def process_batch(inv: pd.DataFrame, cfg) -> pd.DataFrame: ...

# calibrate.py
def apply_orbit(...), def thermal_noise_removal(...), def calibrate_beta0(...)
# border_noise_mask — amendment 2026-08-18 (T-027): the chain description and
# T-027's own DoD both name "border noise removal" as a step; this stub never did.
def border_noise_mask(digital_number: Array) -> Array: ...   # bool mask, True = invalid margin

# dem.py — amendment 2026-08-18 (T-026): `terrain_flatten` below always took a
# `dem: Array` as a given input; nothing declared where that DEM comes from.
# amendment 2026-09-13 (Live incident): aoi: Polygon | MultiPolygon -- a
# scattered multi-district region's MultiPolygon is tiled per-part, not by
# the bbox of the whole union (was: 19 districts, Himachal Pradesh to
# Karnataka -> 209 tiles covering nearly all of India between them).
def tiles_for_aoi(aoi: Polygon | MultiPolygon) -> list[str]: ...  # 1x1deg Copernicus DEM tile ids
def detect_voids(dem: Array, nodata: float) -> Array: ...            # bool mask
def fill_voids(dem: Array, void_mask: Array, coarse_dem: Array) -> Array: ...  # same-shape fill
def acquire_dem(aoi: Polygon | MultiPolygon, dest: Path, cfg) -> DemResult: ...
    # DemResult: path, n_void_pixels, n_filled_pixels, quarantined_tiles

# terrain.py — amendment 2026-08-18 (T-028): `geom: Geometry` was never given a
# concrete shape, and neither function named a geocoding step even though the
# chain description and this task's own DoD both require one ("Output CRS
# recorded and consistent"). `SarGeometry`/`geocode` fill both gaps.
def terrain_flatten(beta0: Array, dem: Array, geom: Geometry) -> Array: ...   # → gamma0, dB
def layover_shadow_mask(dem: Array, geom: Geometry) -> Array: ...             # critical for hills
def geocode(raster: Array, geom: Geometry, dst_crs: str, resolution_m: float) -> Array: ...
    # SarGeometry: incidence_angle_deg, azimuth_spacing_m, range_spacing_m, gcp
# local_incidence_angle_deg — amendment 2026-08-18 (T-030): terrain_flatten
# computed theta_lia internally but never returned it; T-029's angle_norm and
# C-05's retained local_incidence_angle_deg feature both need it.
def local_incidence_angle_deg(dem: Array, geom: Geometry) -> Array: ...      # theta_lia, degrees

# speckle.py
# NOTE: no spatial speckle filter is applied at pixel level — ADR-0004.
# Speckle is suppressed by parcel-level aggregation in M08, which preserves
# within-parcel heterogeneity as a feature rather than smoothing it away.
def effective_looks(...) -> float: ...

# angle_norm.py
def normalize_incidence_angle(gamma0_db: Array, theta: Array, ref_theta: float,
                              n: float) -> Array: ...    # cosine-power correction
```

**Key decisions.** ADR-0004 (chain and tooling), and specifically the decision **not** to apply a pixel-level speckle filter — parcel aggregation is the despeckler, and the retained within-parcel standard deviation is a disease feature (patchiness). A Lee/Refined-Lee filter would destroy exactly the signal L5 depends on.

**Failure modes.** DEM voids → fill from a coarser DEM, flag affected parcels. Layover/shadow in the hills subset → mask and exclude, never silently include. Orbit file unavailable at processing time → retry window, then quarantine. Mixing ascending and descending without recording it → forbidden; pass direction is carried through to the feature store.

**Required tests.** Chain is deterministic given the same inputs; angle normalization is identity when θ equals reference; layover mask non-empty on a synthetic steep-terrain fixture; γ⁰ values fall in a physically plausible dB range for vegetated land, else raise.

---

## M05 — `preprocess_optical`

**Responsibility.** Sentinel-2 L2A → masked, resampled, index-augmented rasters.

**Public API**

```python
# masking.py
def scl_mask(scl: Array, cfg) -> Array: ...            # cloud, shadow, cirrus, snow, saturated
def cloud_proximity(mask: Array, max_dist_px: int) -> Array: ...   # distance-to-cloud feature
def valid_fraction(mask: Array, geom) -> float: ...

# indices.py  — every index documented with its formula and source
def ndvi(...), def evi2(...), def ndre(b_red_edge, b_nir), def redsi(...), def psri(...)
def ari(...), def cire(...), def ndwi(...), def ndmi(...)
INDEX_REGISTRY: dict[str, IndexSpec]                   # name → (bands, formula, valid range, source)

# chain.py
def process_scene(scene: Path, cfg) -> Path: ...
def process_batch(inv: pd.DataFrame, cfg) -> pd.DataFrame: ...

# composites.py
def seasonal_composite(scenes: list[Path], cfg) -> Path: ...
def phenophase_composite(windows: dict[str, list[Path]], cfg) -> Path: ...
# NOTE: composites are used ONLY for crop masking and parcel segmentation (M07).
# They are NEVER used as model input — ADR-0008 forbids temporal compositing
# in the modelling path.
# note 2026-09-04 (T-108): phenophase_composite stacks per-Rabi-window medians
# (early Nov–Dec / peak Jan–Feb / late Mar–Apr — cfg.features.phenophase_windows)
# into ONE multi-band GeoTIFF with window-prefixed band names (early_ndvi,
# peak_ndvi, …). This is the ADR-0006-faithful mask feature: a single seasonal
# median collapses the Rabi phenology trajectory that separates wheat from other
# green Rabi crops, and the T-107 pilot measured that directly (wheat-mask
# balanced accuracy ~0.5 on the median). Phenophase features lift within-district
# balanced accuracy to ~0.60 — a real improvement, still short of usable on the
# "wheat-dominant-default" T-038 labels; label strengthening is the other half.
# Empty window → that block stays NaN (never imputed — ADR-0008 / R7). Reuses
# seasonal_composite's union-grid / per-band handle-release path.
# note 2026-09-03 (T-107): composite grid is the UNION of all scenes' extents
# (snapped to the first scene's pixel origin), not the first scene's extent.
# The old "first scene is the reference grid" behaviour silently dropped
# everything the other scenes covered outside scene[0] — a district split
# across two adjacent MGRS tiles composited to whichever tile sorted first
# (T-107 pilot: Sirsa → northern third only). CRS check now applies to every
# scene, not just the first.
```

**Key decisions.** ADR-0005 (band resampling to 10 m), ADR-0008 (no compositing in the model path — note the deliberate, narrow exception above).

**Failure modes.** SCL mask is imperfect around thin cirrus → retain `cloud_proximity` and `valid_fraction` as features so the model can learn to distrust marginal observations. Index divide-by-zero → returns NaN with a flag, never 0. Bands at different native resolutions → resample explicitly and record the method; never rely on library defaults.

**Required tests.** Every index against hand-computed values on a 3×3 fixture; index valid ranges enforced; masking removes known-cloudy pixels in a labelled fixture; `valid_fraction` correct on a partially masked parcel.

---

## M06 — `meteo`

**Responsibility.** ERA5-Land → daily aggregates, GDD, and epidemiological conducive-hours.

**Public API**

```python
# ingest.py
def get_cds_credentials() -> str: ...                  # CDSAPI_KEY, never in code/config
def dewpoint_to_rh(t_c: xr.DataArray, td_c: xr.DataArray) -> xr.DataArray: ...  # T-035 addendum: split
    # out of to_daily so the DoD's "tested against reference values" has a standalone unit to test,
    # and so T-037's conducive.py can reuse it on hourly data directly.
def fetch_era5(aoi, start, end, cfg) -> Path: ...
def to_daily(hourly: xr.Dataset) -> xr.Dataset: ...    # Tmin/Tmax/Tmean, RHmean/RHmax, precip, wind

# gdd.py
def daily_gdd(tmean: Array, t_base: float = 0.0, t_cap: float = 30.0) -> Array: ...
def accumulate_gdd(daily: xr.DataArray, sowing_doy: Array) -> xr.DataArray: ...

# conducive.py
def conducive_hours(temp_hourly: Array, rh_hourly: Array,
                    t_lo: float = 8.0, t_hi: float = 15.0, rh_thresh: float = 90.0) -> Array: ...
def rolling_conducive(daily: xr.DataArray, windows_days: list[int]) -> xr.Dataset: ...
def cumulative_conducive_since(anchor_doy: Array, daily: xr.DataArray) -> xr.DataArray: ...
```

**Key decisions.** ADR-0007 (thermal time definition, `t_base=0`, `t_cap=30` for wheat). The conducive-hours window (8–15 °C with RH>90%) encodes stripe-rust infection epidemiology as structure rather than making the network rediscover it from scarce labels — this is a deliberate inductive bias and is ablated in A8.

**Failure modes.** ERA5-Land RH must be derived from dewpoint, not assumed present — implement and test the conversion. Grid cell coarser than a parcel → acceptable; record that met features are district-scale, not parcel-scale, and do not imply otherwise in the paper.

**Required tests.** GDD against hand-computed sequences including cap and base clipping; conducive-hours on a synthetic diurnal cycle with a known answer; dewpoint→RH conversion against reference values.

---

## M07 — `parcels`

**Responsibility.** Wheat mask, parcel polygons, geometry QC. **Fold-aware:** the mask classifier is refit per fold.

**Public API**

```python
# labels.py — amendment 2026-08-21 (T-038): assembling `labels` (below) was never
# specified anywhere in this module's original API; `fit_wheat_classifier` just
# took it as a given input. Q7/Q8 (`08-OPEN-QUESTIONS.md`), ADR-0006.
def assemble_worldcereal_labels(geoparquet_path: Path, districts: gpd.GeoDataFrame,
                                season: int, cfg) -> gpd.GeoDataFrame: ...
    # spatial-filters a WorldCereal scaled-final point table to `districts`,
    # maps Crop -> binary wheat-proxy label, tags label_source (C-15)
def assemble_worldcereal_raster_labels(raster_dir: Path, districts: gpd.GeoDataFrame,
                                       aez_ids: dict[str, str], cfg, n_per_class: int = 300,
                                       seed: int = 0) -> gpd.GeoDataFrame: ...
    # amendment 2026-09-04 (T-110, ADR-0006): real wheat-vs-everything-else labels
    # from WorldCereal's raw 10m AEZ rasters (wintercereals/temporarycrops,
    # classification + confidence), not the scaled-final point product's
    # Maize-only negative. positive=wintercereals==100; negative=
    # (temporarycrops==100 & wintercereals==0) | temporarycrops==0.
    # CONFIDENCE FILTER (>=90/100, both classification layers) IS A UNIFORM
    # POLICY: applied identically to every district in one call, never
    # per-district -- it filters the source's own uncertain/mixed pixels, not
    # a knob tuned to clear a bar only where a district underperforms.
    # season=2021 always (the raster's real vintage); a caller scoring these
    # points against a later season's composite records that temporal
    # transfer itself. See PROGRESS.md T-110 for the CV numbers this produced.
def sample_label_candidates(composite: Path, district: str, state: str, season: int,
                            cfg, n: int = 200, seed: int = 0) -> gpd.GeoDataFrame: ...
    # candidate points from a real composite, NDVI-stratified, label=None
    # for a human to fill in (Q8's manual-labelling fallback)
def split_holdout(labels: gpd.GeoDataFrame, holdout_frac: float,
                  seed: int) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]: ...
def write_label_manifest(rows: list[dict], path: Path) -> None: ...  # source per season

# cropmask.py
def fit_wheat_classifier(composite: Path, labels: gpd.GeoDataFrame,
                         fold_id: int, cfg) -> WheatClassifier: ...   # train-fold data only
    # `labels` (C-15) must carry an int `fold` column; fits on split!="holdout"
    # & fold!=fold_id. `sample_weight` from C-15 `label_confidence` (T-039 /
    # OBS-022): "low" rows down-weighted by cfg.cropmask.low_confidence_label_weight.
    # note 2026-09-04 (T-109): RF uses class_weight="balanced" (label sets are
    # ~35/65 wheat/non-wheat, balanced accuracy is the metric; multiplies with
    # the confidence sample_weight). On the G2 pilot, criterion-7 balanced
    # accuracy is ~0.6 (5-fold CV) with phenophase composites + these tweaks --
    # the ceiling is the claude_visual_review labels (not crop-type truth), not
    # the classifier or features. A single 30% holdout (n~60) is too noisy to
    # report; use k-fold CV.
def predict_wheat_mask(clf: WheatClassifier, composite: Path) -> Array: ...
    # int8 (h, w): 1 wheat, 0 non-wheat, -1 nodata (any NaN band) -- R7, flagged not imputed.
    # raises PactError if composite bands != clf.feature_bands.
def mask_accuracy_report(clf, composite, holdout) -> dict: ...   # pipeline metric, in the paper
    # amendment 2026-09-03 (T-039): takes `composite` -- scoring at holdout Points needs the
    # raster, same reason `fit_wheat_classifier` does. Groups by (district, season); reports
    # balanced accuracy (headline, ADR-0020) + accuracy + tp/tn/fp/fn per group and overall.

# segment.py
def segment_parcels(mask: Array, composite: Path, cfg) -> gpd.GeoDataFrame: ...
    # min area 0.2 ha. Returns the RAW geometry set only: parcel_id, geometry
    # (EPSG:4326), area_ha. Not contract C-06 -- wheat_prob, mask_fold_id,
    # elevation/slope, sowing/anchor cols and state/district/season are added
    # downstream (T-041 + scripts/04_build_parcels.py + M09); C-06 is the
    # enriched post-QC artifact.
    # note 2026-09-03 (T-040): method is (1) connected-component labelling of the
    # `mask == 1` pixels (+ one scipy binary_opening cleanup pass), then (2)
    # field-splitting within each contiguous block -- erode by
    # cfg.parcels.split_erosion_px, and where erosion breaks a component its
    # pieces seed a scipy.ndimage.watershed_ift over the composite spectral-
    # gradient magnitude so the cut follows the real reflectance boundary. A
    # component erosion doesn't break is kept whole (no boundary signal -> no
    # invented cut). split_erosion_px=0 disables (2). scipy-only, no new dep
    # (OBS-028 resolved). `cfg.seed` unused (no stochastic step).

# geometry_qc.py
def erode_edges(parcels: gpd.GeoDataFrame, px: int = 1) -> gpd.GeoDataFrame: ...
def filter_geometry(parcels: gpd.GeoDataFrame, cfg) -> gpd.GeoDataFrame: ...
    # min area, max elongation, validity, self-intersection
def qc_report(parcels: gpd.GeoDataFrame) -> dict: ...
    # note 2026-09-03 (T-041): operate on the raw geometry set (parcel_id,
    # geometry EPSG:4326, area_ha), same subset segment_parcels emits -- still
    # not C-06. erode_edges buffers inward by px * 10 m (cfg.parcels.erosion_px,
    # ADR-0005 "1-2 px") in local UTM, recomputes area_ha, drops (+ logs)
    # parcels eroded to empty / to a MultiPolygon. filter_geometry drops rows
    # with area_ha < cfg.parcels.min_area_ha, minimum-rotated-rectangle
    # elongation > cfg.parcels.max_elongation (8.0), or not is_valid (GEOS
    # validity subsumes self-intersection); logs the kept/dropped breakdown --
    # never silent (DoD). qc_report -> {n_parcels, n_invalid, area_ha{min,
    # median,max,total}, elongation{median,max}}, empty-safe, for the paper's
    # filtered-parcel table (scripts/04_build_parcels.py calls filter_geometry
    # then qc_report).
```

**Key decisions.** ADR-0005 (parcel = analysis unit; min 0.2 ha), ADR-0006 (masking approach).

**Failure modes.** **Mask error propagates directly into label noise** — a non-wheat parcel inside a rust-positive bag is a mislabelled instance. Report mask accuracy explicitly. Refitting the classifier per fold is mandatory; fitting once on all data is leakage (`tests/test_leakage.py` asserts this). Very small or elongated parcels give unstable statistics → filtered, with the filtered count reported.

**Required tests.** Segmentation produces no polygon below the minimum area; edge erosion reduces area monotonically; classifier fit is reproducible under a fixed seed; **leakage test asserting the classifier never sees non-train-fold labels**.

---

## M08 — `featurestore`

**Responsibility.** Per-parcel, per-acquisition zonal statistics → validated, partitioned Parquet.

**Public API**

```python
# zonal.py
def zonal_stats(raster: Path, parcels: gpd.GeoDataFrame, stats: list[str], cfg, *,
                band: int | str = 1,
                on_missing: Literal["raise", "skip"] = "raise") -> pd.DataFrame: ...
    # mean, median, std, p10, p90 — std and p90-p10 are FEATURES (patchiness), not diagnostics
    # amendment 2026-09-13 (Live incident, CDSE-native optical C-05 ingestion):
    # `band` selects a named/indexed band on a multi-band raster (was
    # always band 1); `on_missing="skip"` excludes a zero-coverage parcel
    # from the result instead of raising -- for per-scene ingestion, where
    # a real cloud-masked band ordinarily leaves some parcels uncovered in
    # that one acquisition (expected, not fatal). Default is unchanged
    # ("raise", band 1) -- every existing caller's contract is preserved.

def optical_obs_from_scene(scene_path: Path, parcels: gpd.GeoDataFrame, cfg, *,
                           state: str, district: str, season: int,
                           acquisition_time: datetime) -> pd.DataFrame: ...
    # amendment 2026-09-13: assembles C-05 modality="opt" rows from one
    # preprocess_optical.chain.process_scene output (named bands b02..b12 +
    # 10 precomputed indices + cloud_proximity_px map 1:1 via zonal_stats;
    # ndvi_std/ndre_std/ndvi_p90_p10 from ndvi's/ndre1's own distribution;
    # valid_pixel_frac from the ndvi band's coverage). tau_gdd and the 3
    # fold-aware residual columns stay null -- never computed at ingestion
    # (M09/M10's job). A parcel missing any required band for this scene is
    # dropped, not fabricated. SAR equivalent not yet built -- see
    # PROGRESS.md "CDSE-native optical C-05 ingestion".

# schema.py
PARCEL_OBS_SCHEMA: pa.Schema                            # contract C-05
SAR_FEATURES: list[str]                                 # 14 columns, see 05-DATA-CONTRACTS
OPT_FEATURES: list[str]                                 # 28 columns
MET_FEATURES: list[str]                                 # 9 columns

# writer.py
def write_parcel_obs(df: pd.DataFrame, paths: Paths) -> None: ...   # Hive-partitioned
# reader.py
def read_parcel_obs(paths: Paths, districts=None, seasons=None,
                    parcels=None) -> pd.DataFrame: ...  # partition-pruned
# validate.py
def validate_parcel_obs(df: pd.DataFrame) -> ValidationReport: ...
def assert_valid(df: pd.DataFrame) -> None: ...          # raises DataContractViolation
```

**Key decisions.** ADR-0014 (Parquet, Hive partitioning by state/district/season — the natural partitioning for fold-blocked reads).

**Failure modes.** Silent NaN propagation → validation asserts NaN only where the contract permits it, with an accompanying flag column. Column drift between writes → schema is a frozen constant, validated on every write. Partition explosion from too-fine partitioning → three levels only.

**Required tests.** Round-trip write/read preserves dtypes and values; validation catches every deliberate contract violation in a fixture set; partition pruning actually reduces bytes read; zonal statistics against hand-computed values on a 5×5 raster with a known polygon.

---

## M09 — `phenology`

**Responsibility.** Estimate sowing/heading, build the thermal-time axis. **Fold-aware.** This module implements **lever L2**.

**Public API**

```python
# curvefit.py
def fit_double_logistic(t: Array, ndvi: Array, cfg) -> CurveFit: ...
def extract_phenophases(fit: CurveFit) -> Phenophases: ...   # greenup, peak, senescence
    # note 2026-09-05 (T-046): standard double-logistic f(t) = vb + va*(sigmoid(m_s*(t-s))
    # - sigmoid(m_a*(t-a))), fit via scipy.optimize.curve_fit (no new dep) with
    # data-derived initial guess/bounds. Fit-quality gate (ADR-0025) sets
    # CurveFit.quality_ok/quality_reason from r2 >= cfg.phenology.min_r2 (default
    # 0.7, no ADR/literature value -- working default) plus parameter plausibility
    # (m_s, m_a > 0; s < a; va > 0); never raises on non-convergence or a degenerate
    # series, always returns a CurveFit for the caller to route on. extract_phenophases
    # raises PactError on a quality_ok=False fit rather than extracting from it --
    # peak is the argmax of the fitted curve on a fine grid, not the S/A midpoint.
    # amendment 2026-09-05 (T-047): CurveFit gained `s_stderr: float` -- the
    # green-up parameter's standard error from curve_fit's covariance (NaN if
    # non-convergent), the real per-fit uncertainty source for sowing.py below.

# sowing.py
def estimate_sowing_date(fit: CurveFit, gdd: xr.DataArray, cfg) -> tuple[date, float]: ...
    # back-project from greenup using emergence GDD requirement; returns (date, uncertainty_days)
    # note 2026-09-05 (T-047): greenup's day-of-year (fit.params.s) is matched by
    # date identity against gdd's time index (same convention as meteo.gdd's
    # _cumsum_since_doy/accumulate_gdd -- never a dayofyear>= comparison, for the
    # same Dec-Jan boundary correctness). Walks backward day-by-day accumulating
    # gdd (vectorized reversed-cumsum + first-crossing-index, since gdd>=0 always)
    # until cfg.phenology.emergence_gdd_requirement (Q16 default, core.constants.
    # GDD_EMERGENCE_REQUIREMENT_C=130.0, WebSearch-confirmed literature). Raises
    # PactError on a rejected fit or non-finite s_stderr; MissingDataError if
    # greenup isn't in gdd's index or there's insufficient pre-greenup GDD
    # history -- never fabricates an estimate (R7). uncertainty_days = fit.
    # s_stderr directly (first-order: a greenup-date shift shifts the
    # back-projected sowing date by the same amount).

# thermaltime.py
def thermal_time_axis(sowing: date, daily_gdd: xr.DataArray) -> pd.Series: ...   # τ(t)
def reindex_to_tau(obs: pd.DataFrame, tau: pd.Series) -> pd.DataFrame: ...
def analysis_window_tau(cfg) -> tuple[float, float]: ...   # first node → late grain fill, in GDD
    # note 2026-09-05 (T-048): thermal_time_axis reindexes meteo.gdd.accumulate_gdd's
    # output (sowing date -> day-of-year) onto a date-indexed pd.Series -- no
    # reimplementation of the accumulation itself (R2). reindex_to_tau matches by
    # normalized (time-of-day stripped) calendar date and raises MissingDataError
    # on any unmatched acquisition date rather than dropping it, which is what
    # makes "preserves observation count exactly" true by construction. Analysis
    # window bounds are cfg.phenology.analysis_window_{start,end}_gdd (Q15 default,
    # core.constants.ANALYSIS_WINDOW_{START,END}_GDD_C = 450.0/1200.0,
    # WebSearch-confirmed literature -- working default, revisit before Gate G3).

# fallback.py
def sar_phenology(vh_series: pd.DataFrame, cfg) -> CurveFit | None: ...   # fallback 1
def district_modal_sowing(district: str, season: int, cfg) -> date: ...   # fallback 2
def anchor_with_fallback(...) -> tuple[date, float, QualityFlag]: ...
    # note 2026-09-05 (T-049): sar_phenology reuses curvefit.fit_double_logistic on
    # vh_series's gamma0_vh_db column (day-of-year from acquisition_time, C-05
    # convention) -- same double-logistic form and fit-quality gate as the optical
    # step (R2); returns None (never raises) on too few points or a rejected fit,
    # so the ladder can always fall through. district_modal_sowing reads
    # already-anchored sowing_date_est/anchor_method from C-06's own declared path
    # (data/processed/parcels/parcels.parquet), excluding anchor_method=="district_
    # modal" rows (no modal-of-modal), and raises MissingDataError rather than
    # fabricating a default if the artifact or a match doesn't exist (R7). Real
    # signature: anchor_with_fallback(t_ndvi, ndvi, gdd, vh_series, district,
    # season, cfg) -> tuple[date, float, QualityFlag] -- tries optical fit +
    # sowing.estimate_sowing_date first (QualityFlag.CLEAN), falls through on a
    # PactError to sar_phenology + estimate_sowing_date (QualityFlag.PARTIAL), then
    # to district_modal_sowing (QualityFlag.FALLBACK, uncertainty_days=nan -- not
    # estimable at this tier, never fabricated). QualityFlag's existing int values
    # (core/types.py) already match C-05 quality_flag / C-06 anchor_quality's 0/1/2
    # encoding, so this return value directly is the DoD's "fed to the model as an
    # input feature" value -- no separate mapping function. Observed issue (not
    # fixed): district_modal_sowing's declared signature has no fold_id/train_mask,
    # so its cross-parcel district-season read isn't fold-gated as built --
    # flagged for review before Gate G2/G3 (PROGRESS.md T-049).
```

**Key decisions.** ADR-0007 (thermal time as the temporal axis), ADR-0025 (fallback ladder for cloud-gapped parcels).

**Failure modes.** Cloud-gapped optical series prevents curve fitting → fallback to SAR phenology (VH rises with canopy development), then district modal sowing with an **uncertainty flag fed to the model as an input feature**. Parcels using a fallback are **reported separately in results** — do not pool them silently. Poor fits (low R², implausible parameters) must be detected and routed to fallback, not accepted.

**Required tests.** Curve fit recovers known parameters from synthetic NDVI with added noise; fit quality gate rejects a deliberately bad series; thermal-time axis is monotonic; `reindex_to_tau` preserves observation count; fallback ladder triggers in the right order on constructed cases; `QualityFlag` propagates to the feature table.

---

## M10 — `references`

**Responsibility.** Peer and self reference residuals. **Fold-aware.** Implements **lever L5**.

**Public API**

```python
# neighbours.py
def build_neighbourhoods(parcels: gpd.GeoDataFrame, sowing: pd.Series, fold_id: int,
                         k: int = 30, max_km: float = 10.0, sow_tol_days: int = 10,
                         train_mask: Array) -> dict[int, list[int]]: ...
    # LEAKAGE CRITICAL: neighbours restricted to train-fold parcels only
    # note 2026-09-05 (T-050): real signature moves train_mask before the
    # defaulted tunables (build_neighbourhoods(parcels, sowing, fold_id,
    # train_mask, k=30, max_km=10.0, sow_tol_days=10)) -- the pseudocode order
    # above isn't valid Python (required arg after defaulted ones). Returns
    # dict[str, Neighbourhood] (parcel_id is str per C-06, not int); Neighbourhood
    # is a local NamedTuple (fold_id, neighbour_ids, n_neighbours,
    # max_distance_km, insufficient) that maps directly onto C-08's row shape.
    # Candidate eligibility (train_mask & not-self & real sowing date within
    # sow_tol_days) is computed BEFORE distance/ranking -- the LEAKAGE CRITICAL
    # invariant holds by construction, not a post-hoc filter. Distance is exact
    # WGS84 geodesic (pyproj.Geod on C-06's centroid_lon/centroid_lat), not the
    # codebase's usual estimate_utm_crs() reprojection -- the real study
    # districts cross UTM zones (43N Punjab/Haryana, 43N/44N Karnataka) and a
    # single-zone reprojection would distort distances near a zone boundary.
    # insufficient = n_neighbours < k (no separate k_min -- not ADR/Q-pinned,
    # k itself is the conservative threshold). A parcel with no sowing-date
    # entry gets no dict entry (can't evaluate ±sow_tol_days either way).
    # ponytail: O(n_train) per query parcel via vectorized pyproj calls, O(n^2)
    # total -- fine at per-fold parcel counts; swap for a KD-tree prefilter if
    # a fold ever grows past the thousands.

# peer.py
def peer_reference(obs: pd.DataFrame, neigh: dict, method: str = "healthy_quantile",
                   q: float = 0.75) -> pd.DataFrame: ...
    # method="median" | "healthy_quantile"; default is healthy_quantile per ADR-0013
def peer_residual(obs: pd.DataFrame, ref: pd.DataFrame, cols: list[str]) -> pd.DataFrame: ...
def prevalence_stratum(bag_id, records) -> str: ...    # "high" | "low" — for stratified reporting
    # note 2026-09-05 (T-051): `neigh` is real-typed `dict[str, neighbours.
    # Neighbourhood]` (T-050's own output, R2). `peer_reference` matches each
    # neighbour to its own nearest-tau_gdd row (no interpolation) then takes
    # quantile(0.5) ("median") or quantile(q) ("healthy_quantile") per feature
    # column across the matched values -- the generalization taken for
    # "quantile instead of median" where ADR-0013's prose doesn't fully pin the
    # mechanics; NaN where a parcel has no `neigh` entry or no neighbour has an
    # observation (C-05's own permitted-NaN case, never fabricated). `obs` is
    # pre-filtered to one modality by the caller. `peer_residual` is exactly
    # `obs[cols] - ref[cols]`, index-aligned -- `obs`'s own columns are read,
    # never mutated, so absolute features are retained by construction.
    # `prevalence_stratum(bag_id, records)` operates on C-02 Bag-shaped
    # `records` (bag_id/district/season/is_positive), a median split on the
    # bag's (district,season) is_positive rate -- the real owner of
    # `groundtruth/bags.py`'s own placeholder (`_prevalence_strata`, T-020's
    # docstring: "superseded once T-051 lands"). Observed issue (not fixed):
    # `bags.py` isn't rewired to call it yet -- `build_bags` computes its
    # stratum per row while constructing the C-02 table, before any table
    # exists for `prevalence_stratum`'s `records` argument to query; both
    # currently implement the same algorithm on equivalent data, so no wrong
    # numbers today, just duplicated logic (PROGRESS.md T-051).

# selfref.py
def fit_early_trajectory(obs: pd.DataFrame, tau_cutoff: float) -> TrajectoryFit: ...
def self_residual(obs: pd.DataFrame, fit: TrajectoryFit) -> pd.DataFrame: ...
    # note 2026-09-05 (T-052): `TrajectoryFit` is a local dataclass (tau_cutoff,
    # slopes/intercepts per feature column, feature_cols) -- degree-1 np.polyfit
    # per column against tau_gdd, fit on rows with tau_gdd <= tau_cutoff only (no
    # ADR pins a curve form beyond "early window is roughly linear growth").
    # `obs` is one parcel's own observations -- no cross-parcel read at all, so
    # unlike peer.py this carries no leakage risk by construction.
    # tau_cutoff default is `cfg.references.self_ref_tau_cutoff_gdd` ->
    # core.constants.SELF_REF_TAU_CUTOFF_GDD = 150.0, WebSearch-cited to real
    # wheat stripe/yellow rust latent-period literature (~10-14 days at Punjab
    # Rabi winter temperatures) -- no real anchored self-reference data exists
    # yet to validate against, working default, revisit before Gate G3.
```

**Key decisions.** ADR-0013 (reference normalization and contamination handling).

**Failure modes.**
- **Peer contamination during a regional epidemic** — if the whole neighbourhood is diseased the median reference is diseased and residuals collapse, blinding the model exactly when it matters. Mitigations, all mandatory: (a) healthy-quantile reference (75th percentile by NDVI) rather than median; (b) absolute features **always** retained alongside residuals; (c) results reported separately for high- and low-prevalence bags.
- **Neighbourhood leakage** — the single most dangerous leak in this project. A test parcel's features computed from training-fold parcels is subtle, real leakage. Guarded by an explicit `train_mask` argument and asserted in `tests/test_leakage.py`.
- Insufficient neighbours within the radius → raise or flag, never silently shrink k without recording it.

**Required tests.** Neighbourhood construction excludes non-train parcels (leakage test); residual is zero when a parcel equals its reference; healthy-quantile reference degrades more gracefully than median on a synthetic high-prevalence scenario; insufficient-neighbour case flags correctly.

---

## M11 — `datasets`

**Responsibility.** Assemble bags, tokenize observations, augment, collate. **Fold-aware.** Implements **lever L1** (availability masking) at the data level.

**Public API**

```python
# bagset.py
@dataclass
class BagSample:
    instances: list[TokenSequence]   # one per (capped) parcel in the bag
    label: int                       # severity 0–4 (C-02 label_severity)
    bag_id: str
    parcel_ids: list[str]            # aligned to `instances`, post instance-cap
    meta: dict                       # C-02 strata (district, season, prevalence_stratum,
                                     # has_fallback_anchor, negative_pool, is_positive) —
                                     # carried for T-094 stratified reporting, never a model input

class BagDataset(Dataset):
    def __init__(self, bags: pd.DataFrame, obs: pd.DataFrame, fold: Fold,
                 split: str, normalizer: Normalizer, cfg): ...
        # amendment 2026-09-07 (T-058): `fold` is the C-07 Fold object and `normalizer`
        # its C-16 artifact, both injected (matching fit_normalizer(obs, fold, cfg)).
        # No 06_build_splits.py wiring exists yet (OBS-032), so BagDataset does not
        # load them from disk — the caller passes make_splits()/fit_normalizer() outputs.
        # `split` selects fold.{train,val,test}_bag_ids. Instance cap (Q11: 64,
        # cfg.datasets.max_instances_per_bag) sampled by a seed rule keyed on
        # (bag_id, cfg.seed) only — identical at train and eval by construction.
    def __getitem__(self, i) -> BagSample: ...   # instances + bag label + metadata

# tokenize.py
def tokenize_parcel(obs: pd.DataFrame, cfg, normalizer: Normalizer) -> TokenSequence: ...
    # one token per (modality, acquisition); carries tau, modality, quality flag, availability.
    # amendment 2026-09-07 (T-115): applies the fold's Normalizer (M12) to the feature columns
    # before packing tensors — tau is NOT normalized. `normalizer` is the fold's C-16 artifact,
    # threaded from BagDataset.
def pad_and_mask(seqs: list[TokenSequence], max_len: int = 128) -> tuple[Tensor, Tensor]: ...
    # NO INTERPOLATION. Absent acquisitions are absent tokens with mask=False.

# augment.py
def speckle_perturb(sar: Tensor, looks: float, rng) -> Tensor: ...       # multiplicative gamma
def radiometric_jitter(x: Tensor, sigma_db: float, rng) -> Tensor: ...
    # speckle_perturb + radiometric_jitter act on RAW gamma0 in dB — applied to
    # observations BEFORE tokenize_parcel normalizes them, so NOT part of
    # augment_sequence (which acts on an already-normalized TokenSequence).
def temporal_subsample(seq: TokenSequence, keep_frac: float, rng) -> TokenSequence: ...
    # doubles as training-time exposure to sparse-revisit conditions
def tau_jitter(seq: TokenSequence, sigma_gdd: float = 30.0, rng) -> TokenSequence: ...
    # reflects sowing-date estimation error — one shared GDD offset for the whole
    # sequence (keeps tau monotonic within a modality)
def modality_dropout(seq: TokenSequence, p: float = 0.15, rng) -> TokenSequence: ...
def augment_sequence(seq: TokenSequence, split: str, cfg, rng) -> TokenSequence: ...
    # amendment 2026-09-07 (T-059): the split-gated orchestrator. Returns seq
    # unchanged for split != "train" or cfg.datasets.augment.enabled false; else
    # applies temporal_subsample → tau_jitter → modality_dropout. This is the
    # function the "no-op at eval" DoD test targets. Wired into the training loop
    # (T-084), which owns the per-epoch/per-worker rng.

# collate.py
def collate_bags(samples: list[BagSample]) -> BagBatch: ...   # ragged bags → padded + mask
```

**Key decisions.** ADR-0008 (no gap-filling), ADR-0009 (bag structure), ADR-0016 (token-level fusion). Feature normalization is **not** computed here — `tokenize_parcel` *applies* the fold's `Normalizer` (M12, C-16), which is injected into `BagDataset` alongside its `fold` (amendment 2026-09-07, T-115 / T-058).

**Failure modes.** Bags are variable-sized → padding plus mask, and every downstream reduction must respect the mask (a mean over padded entries is a silent bug). Very large bags → cap instances per bag with a documented sampling rule applied identically at train and eval. Augmentation applied at eval time → forbidden; assert `split == "train"`.

**Required tests.** No interpolation occurs anywhere in tokenization (assert token count equals real acquisition count); padding mask correct for ragged bags; the instance cap yields the identical parcel subset (same ids, same order) for a bag whether the dataset is built `split="train"` or `split="test"`; masked reductions equal unmasked reductions on unpadded input; augmentation is a no-op when `split != "train"`; augmentations are seed-reproducible; the applied `Normalizer` touches only `NORMALIZED_FEATURES` and leaves τ and every excluded column unchanged.

---

## M12 — `splits`

**Responsibility.** Generate the five split regimes; enforce leakage controls; compute the per-fold feature-normalization statistics (ADR-0018 control 6). Defines the fold structure everything else obeys. Every fitted statistic here uses **train-fold parcels only**, taken with an explicit train mask — same category as `references.build_neighbourhoods` and `parcels.fit_wheat_classifier`, not fold-consuming logic like `datasets`.

**Public API**

```python
# regimes.py
def make_splits(bags: pd.DataFrame, regime: SplitRegime, cfg) -> list[Fold]: ...
def r1_random(...), def r2_spatial(...), def r3_temporal(...)
def r4_spatiotemporal(...), def r5_hardtransfer(...)

# blocks.py
def spatial_blocks(bags: gpd.GeoDataFrame, level: str = "district") -> pd.Series: ...
def group_overlapping_windows(bags: pd.DataFrame) -> pd.Series: ...
    # same parcel-season overlapping windows share a group and never split across folds

# leakage.py
def assert_no_parcel_overlap(folds: list[Fold]) -> None: ...
def assert_no_group_split(folds: list[Fold]) -> None: ...
def assert_neighbourhoods_within_fold(neigh: dict, fold: Fold) -> None: ...
def assert_pseudolabels_in_domain(pl: pd.DataFrame, fold: Fold) -> None: ...
def leakage_audit(fold: Fold, artifacts: dict) -> AuditReport: ...   # run at every gate

# normalize.py  (amendment 2026-09-07, T-115 — ADR-0018 control 6)
NORMALIZED_FEATURES: dict[str, tuple[str, ...]]   # modality -> columns, frozen, derived from
                                                 # featurestore/schema.py minus the exclusions below
NORMALIZE_EXCLUDED: frozenset[str]               # asserted disjoint from NORMALIZED_FEATURES at import

@dataclass(frozen=True)
class Normalizer:                # C-16; persisted per (regime, fold)
    regime: str
    fold_id: int
    method: str                 # "robust" (median / IQR, default) | "zscore" (mean / std)
    center: dict[str, float]    # per column
    scale:  dict[str, float]    # per column; every value strictly > 0
    n_train_rows: int
    data_hash: str

def fit_normalizer(obs: pd.DataFrame, fold: Fold, cfg) -> Normalizer: ...
    # obs restricted to fold.train_parcel_ids BEFORE any statistic; per column over non-NaN values.
    # cfg.splits.normalize.method selects robust|zscore. Raises MissingDataError on empty train;
    # raises PactError (not LeakageError) on a zero-variance covered column — see failure modes.
def apply_normalizer(obs: pd.DataFrame, norm: Normalizer) -> pd.DataFrame: ...
    # (obs[col] - center[col]) / scale[col] for covered columns; all others pass through untouched;
    # NaN in -> NaN out (R7, never imputed).

# build.py  (T-118, closes OBS-032) — the split-build ORCHESTRATOR.
# CONTAINS ZERO NEW LEAKAGE-SENSITIVE LOGIC. Pure sequencing of the
# already-DONE, already-unit-tested functions above + make_splits/write_folds
# (T-053), build_neighbourhoods (T-050), peer_reference/peer_residual (T-051),
# leakage_audit (T-055). Nothing is fitted or computed inline — it calls,
# serialises, and audits. scripts/06_build_splits.py is the thin CLI.
def build_all_splits(bags, obs, parcels, cfg, paths, regimes=None
                     ) -> dict[str, list[AuditReport]]: ...
    # per regime: make_splits -> write_folds; per fold: fit_normalizer+write (C-16),
    # build_neighbourhoods(train_mask) -> C-08 + peer residual overlay (C-17),
    # leakage_audit -> splits/{regime}/leakage_audit.json. A regime make_splits
    # can't form (R5 with no hills; too few districts) -> [] , not fatal.
def merge_fold_overlay(obs: pd.DataFrame, overlay: pd.DataFrame) -> pd.DataFrame: ...
    # C-17 peer_resid_* columns replace the base frame's. TOTAL OR RAISES:
    # set(obs.obs_id) == set(overlay.obs_id) both ways, else PactError
    # (reason_code="overlay_obs_mismatch") — an unmerged row would carry the
    # wrong fold-agnostic residual into training.
def write_fold_overlay / load_fold_overlay / write_neighbourhoods(...): ...  # serialisers, no compute
```

**`build.py` scope — what it does NOT recompute per fold.** The per-fold wheat-mask refit is `04_build_parcels`'s job (already LODO-refit — control 4). Per-parcel phenology double-logistic fits are within-parcel → fold-independent by construction (control 5, first clause); `self_resid_ndvi` is within-parcel. So only `peer_resid_*` is fold-dependent and only it lands in the C-17 overlay. **Deferred (`ponytail:`):** the district-modal phenology *fallback*'s train-pool restriction — phenology-fallback-under-district-holdout is genuinely unsolved (a held-out district under R2/R4 has no train peers for a district modal). Revisited when T-117's real wheat-filtered fallback rate is known.

**Column scope (frozen 2026-09-07, operator-approved).** `NORMALIZED_FEATURES` covers the 42 continuous-magnitude feature columns (SAR 9 / optical 24 / met 9): SAR `gamma0_vv_db`, `gamma0_vh_db`, `vh_vv_ratio`, `rvi`, `dpsvi`, `gamma0_vv_std_db`, `gamma0_vh_std_db`, `gamma0_vv_p90_p10_db`, `local_incidence_angle_deg`; all 10 optical bands + all 10 indices + `ndvi_std`, `ndre_std`, `ndvi_p90_p10`, `cloud_proximity_px`; all 9 met features. **Excluded, by category:** `tau_gdd` and every positional/time column (τ drives Fourier PE and the GDD-equivalent attention windows — L2 — and must stay in physical GDD units); `pass_direction_code`, `relative_orbit` (nominal codes, not magnitudes — treated as categoricals in tokenization, an M11 concern); `layover_shadow_frac`, `valid_pixel_frac` (already [0,1]-bounded by definition); `peer_resid_*`, `self_resid_*` (already per-fold and already relative — ADR-0013; the residual's zero point is load-bearing and re-centering would move it. If mixed magnitudes later hurt the embedding the upgrade path is scale-only, no centering — not full standardization).

**Key decisions.** ADR-0018 (split regimes; leakage controls; control 6 = train-fold-only normalization stats). ADR-0017 (the reconstruction target in structured MAE pretraining is "per-feature standardized values" — the same `Normalizer`; clarified in that ADR 2026-09-07). ADR-0013 (why residuals are excluded from re-normalization).

**Failure modes.** The five documented leaks, all guarded: parcel appearing in two folds; overlapping windows from one parcel-season split across folds; peer neighbourhoods crossing fold boundaries; wheat mask or phenology fit once on all data; pseudo-labels drawn from held-out districts or seasons.
**Zero-variance covered column (`normalize.py`).** A normalized column whose train-fold slice has zero spread — IQR 0 under `robust`, std 0 under `zscore` — would divide by zero. `fit_normalizer` **raises `PactError`** (`reason_code="zero_variance_column"` — same plain-condition naming as `no_train_labels` / `insufficient_observations`; names the column and fold in the message) rather than substituting 1.0 or dropping the column silently: a constant feature in one fold's training data is a real data problem the operator must see. This is a named case with its own failing-fixture test (a fold where a covered column is constant across every train parcel), not just a dataclass invariant. A covered column with **no** non-NaN value in the train slice (a fold missing an entire modality's observations) raises `MissingDataError` (`reason_code="no_train_data_for_column"`) — same fail-loud principle, distinct condition.

**Required tests.** Each `assert_*` fails on a deliberately constructed violating fixture; folds are deterministic under a fixed seed; R4 test folds contain no district and no season present in the corresponding train fold; R5 train and test regions are disjoint. `fit_normalizer` computes its statistics from train-fold parcels only (leakage test — stats change iff a train parcel changes, never when a test parcel does); `NORMALIZED_FEATURES` and `NORMALIZE_EXCLUDED` partition exactly the schema feature columns with no overlap and nothing normalized that ADR-0013 already made relative; `apply_normalizer` leaves excluded columns byte-identical and NaN unimputed; **zero-variance train column → `fit_normalizer` raises `PactError` (dedicated fixture — a fold with a constant covered column — proving the raise fires).**

---

## M13 — `models`

**Responsibility.** Pure `nn.Module` definitions. No training loops, no optimizers, no data loading.

### `models/pact/` — the proposed model

```python
# embedding.py
class ModalityProjection(nn.Module):     # per-modality linear → d_model
class ThermalTimeEncoding(nn.Module):    # Fourier features on tau; F=32; CONTINUOUS in tau
class QualityEmbedding(nn.Module):       # clean / partial / fallback

# attention.py
class ContinuousTimeBias(nn.Module):     # 2-layer MLP: Δtau → per-head scalar bias    [L1]
class ModalityPairBias(nn.Module):
class MultiScaleAttention(nn.Module):    # 6 heads in 4 groups: short/medium/long/global
                                         # windows in GDD-equivalents, not days         [L2]

# encoder.py
class IntraModalBlock(nn.Module):        # stage A, 2 blocks per branch
class CrossModalBlock(nn.Module):        # stage B, 6 blocks, joint token sequence     [L1,L2]
class PACTEncoder(nn.Module):

# mil.py
class GatedAttentionMIL(nn.Module):      # Ilse et al. 2018                            [L3]
    # returns (bag_embedding, instance_attention) — attention IS the risk map

# heads.py
class CORNHead(nn.Module):               # rank-consistent ordinal, K-1=4 logits       [L4]
class BinaryHead(nn.Module):             # for ablation A4
class InstanceHead(nn.Module)
class ForecastHead(nn.Module)            # 14-day auxiliary
class ReconstructionHead(nn.Module)      # retained from pretraining

# model.py
class PACT(nn.Module):
    def forward(self, batch: BagBatch) -> PACTOutput: ...
    # PACTOutput: bag_logits, instance_logits, instance_attention,
    #             forecast_logits, recon, embeddings
```

### Pretraining model contract (T-074, written 2026-10-08; amended T-082)

`training.pretrain.pretrain` calls `model.pretrain_forward(...)` (or the module's own `forward` with this signature if it has no such method). `PACT.pretrain_forward` implements it:

```python
def pretrain_forward(self, features, modality, tau, quality, token_mask, hidden) -> PretrainOutput
# features  [B,T,28] float32  standardized (fold Normalizer); cells where hidden is True arrive ZEROED
# modality  [B,T]    int64    Modality codes (sar=0, opt=1, met=2)
# tau       [B,T]    float32  GDD since sowing (raw, never normalized)
# quality   [B,T]    int64    QualityFlag codes (added at T-082; the first version of the contract omitted it)
# token_mask[B,T]    bool     True = real token; padding must receive no attention
# hidden    [B,T,28] bool     True = hidden cell (a T-072 Mask); the model also zeroes it itself and
#                             receives it as a learned embedding (`hidden_proj`)
@dataclass PretrainOutput:        # defined in models/pact/model.py (models must not import training)
    recon       [B,T,28]  predicted standardized features of every token (absolute view)
    translation [B,T,28]  each token's features predicted from the OTHER modality's tokens only
    z_abs       [B,D]     parcel embedding, absolute view (residual columns zeroed)
    z_res       [B,D]     parcel embedding, residual-only view
```

`PACT` realises it with four encoder passes per step: (1) reconstruction on the absolute view; (2) one batched pass per translation direction in which only the source modality's features are visible AND only source tokens are attended as keys, so a target token's own features cannot reach its prediction (tested by perturbation); (3) a residual-columns-only pass for `z_res`. Residual columns are the `peer_resid_*` / `self_resid_*` slots (SAR 12-13, optical 25-27). Only the first `len(modality_features)` slots of a token are meaningful; the loss scores only each modality's `NORMALIZED_FEATURES` columns (`training.losses.target_cell_mask`). `linear_probe` takes a frozen `embed(BagSample) -> [D]` callable instead.

**Hyperparameters (ADR-0015):** `d_model=192`, depth 8 (2 intra + 6 cross), heads 6, FFN 4×, pre-LN, dropout 0.1, stochastic depth 0.1, max_len 128, ≈7.5M params.

### `models/benchmark_b6.py` — the comparator

```python
class BenchmarkB6(nn.Module):
    """RustMAE-class re-implementation. DELIBERATELY uses:
       - fixed-grid temporal resampling with linear gap-fill
       - relative frame-index positional encoding (day-offset since each
         bag's own window start, not an absolute calendar date — corrected
         2026-10-07, T-124)
       - hard label broadcast (no MIL), mean pooling
       - binary classification head
       - vanilla random-patch MAE pretraining
       - multi-scale attention over 3/7/14 CALENDAR-day windows
    These are not bugs. They are what B6 is. Do not 'improve' them.
    Parameter count matched to PACT within ±15% — ADR-0019."""
```

### `models/baselines.py` and `models/shortcut.py`

B1 NDVI threshold, B2 REDSI threshold, B3 XGBoost on temporal aggregates, B4 1D-CNN, B5 LSTM/GRU, B7 PACT optical-only, B8 PACT SAR-only. SC1 weather-only, SC2 geography-only, SC3 date-only, SC4 metadata-only.

### `models/registry.py`

`MODEL_REGISTRY: dict[str, Callable]` — name → constructor. A plain dict; no plugin system.

**Key decisions.** ADR-0011 (ordinal head), ADR-0015 (scale), ADR-0016 (token-level early fusion), ADR-0019 (benchmark fidelity and fairness).

**Failure modes.** Attention over padded tokens → every attention path must apply the availability mask; a missing mask silently attends to zeros. Continuous-time bias exploding at large Δτ → bounded MLP output, tested. Instance attention collapsing to uniform → entropy regularizer, and a test asserting non-uniformity on a discriminative fixture.

**Required tests.** Forward pass shapes for ragged bags; masked attention equals attention on truncated input; `ContinuousTimeBias` is smooth and bounded; CORN head output is rank-monotonic by construction (property test); B6 parameter count within ±15% of PACT; every registry entry constructs; PACT with all ablation flags set reduces exactly to B6-like behaviour (structural sanity check).

---

## M14 — `training`

**Responsibility.** Pretraining, fine-tuning, semi-supervised refinement, losses, masking strategies.

**Public API**

```python
# masking.py — Stage 0 structured masking [L6]
def random_token_mask(seq, rate=0.60, rng) -> Mask: ...
def date_block_mask(seq, rate=0.25, run_len=(1,3), rng) -> Mask: ...    # simulates cloud/gaps
def modality_mask(seq, rate=0.15, rng) -> Mask: ...                      # cross-modal inference
def spectral_group_mask(seq, rate=0.20, rng) -> Mask: ...
def compose_masks(...) -> Mask: ...

# losses.py
def corn_loss(logits, targets, K=5) -> Tensor: ...
def focal_loss(logits, targets, gamma=2.0, alpha=None) -> Tensor: ...
def consistency_loss(student, teacher, mask) -> Tensor: ...
def reconstruction_loss(pred, target, mask, modality) -> Tensor: ...   # masked MSE over hidden cells in the modality's NORMALIZED_FEATURES columns only (ADR-0017)
def cross_modal_pairs(seq, source, target, tol_gdd) -> tuple[Tensor, Tensor]: ...   # nearest-tau co-observed (src_idx, tgt_idx)
def cross_modal_translation_loss(pred, target, mask, target_modality) -> Tensor: ...   # mask: [P] pairs scored
def contrastive_loss(z_abs, z_res, temperature) -> Tensor: ...   # symmetric InfoNCE, absolute vs peer-residual view
def attention_smoothness(att, adjacency) -> Tensor: ...
def attention_entropy(att) -> Tensor: ...
def total_loss(out: PACTOutput, batch, cfg) -> tuple[Tensor, dict]: ...

# pretrain.py
def pretrain(cfg, fold, corpus, model, out_dir, *, resume=True, tracking_uri=None) -> PretrainResult: ...
    # model(features, modality, tau, token_mask, hidden) -> PretrainOutput(recon, translation, z_abs, z_res)  [B,T,d]/[B,D]
    # resumable (last.pt, atomic), MLflow-tracked, wall-clock recorded; warmup_cosine in schedulers.py
def build_pretrain_corpus(obs, bags, fold, normalizer, cfg) -> PretrainCorpus: ...   # T-071
def linear_probe(embed, fold, bags, obs, normalizer, cfg) -> dict: ...    # Gate G6 criterion; val bags only, frozen embed

# finetune.py
def finetune(cfg, fold, model, train, val, *, lr, weight_decay, epochs, seed, device='cpu', init=None) -> FinetuneResult: ...
    # train/val: BagSample lists; balanced bag sampler, AdamW + warm-up cosine, EMA (with warm-up) used for every evaluation,
    # early stop on val macro-F1, best EMA weights restored, train-split-only augmentation; benchmark guard first.
def predict_bags(model, samples, level, device='cpu', batch_size=8) -> pd.DataFrame: ...   # bag_id, label, p_ge, pred_severity
def layerwise_lr_groups(model, head_lr, decay=0.75, weight_decay=...) -> list[dict]: ...   # every parameter exactly once

# semisup.py
def mean_teacher_refine(cfg, fold: Fold, init: Path) -> Result: ...
def generate_pseudolabels(model, unlabelled, fold, cfg) -> pd.DataFrame: ...
    # LEAKAGE CRITICAL: restricted to districts and seasons in the train fold
```

**Loss weights (starting values, tuned on validation folds only):** CORN 1.0, focal-instance 0.3, consistency 0.5 (ramped over 20 epochs), reconstruction 0.1, forecast 0.2, smoothness 1e-3, entropy 1e-4.

**Schedules.** Pretrain: AdamW, lr 1.5e-4, 10-epoch warmup, cosine, batch 256, 300 epochs, wd 0.05. Finetune: layerwise LR decay 0.75, head 3e-4, backbone 3e-5, cosine, 60–100 epochs, batch 8–16 bags, early stop on val macro-F1 patience 15, EMA 0.999 for evaluation.

**Key decisions.** ADR-0017 (structured cross-modal pretraining), ADR-0011 (CORN), ADR-0021 (tuning budget parity with B6).

**Failure modes.** Pseudo-label leakage across folds (guarded and tested). Consistency weight ramped too fast destabilizing training. Class imbalance handled by naive oversampling — forbidden; use the balanced bag sampler, since duplicating parcels inflates apparent validation performance. Evaluating with non-EMA weights inconsistently across models.

**Required tests.** CORN loss is minimized at the correct ordinal target; focal reduces to CE at γ=0; masking strategies produce the requested rates within tolerance; pseudo-label domain restriction (leakage test); layerwise LR groups cover every parameter exactly once; a training step on a fixture reduces the loss.

---

## M15 — `evaluation`

**Responsibility.** Metrics, calibration, statistics. Operates on prediction arrays; does not import `models`.

**Public API**

```python
# metrics.py
def balanced_accuracy(y, yhat) -> float: ...           # PRIMARY
def macro_f1(...), def pr_auc(...), def roc_auc(...), def mcc(...)
def per_severity_recall(y, yhat, K=5) -> dict[int, float]: ...
def confusion(y, yhat, K) -> np.ndarray: ...
def generalization_gap(r1: float, r4: float) -> float: ...
METRIC_REGISTRY: dict[str, Callable]                   # pre-registered set only — ADR-0020

# calibration.py
def expected_calibration_error(p, y, bins=15) -> float: ...
def reliability_curve(p, y, bins=15) -> pd.DataFrame: ...
def threshold_sweep(p, y, metric) -> pd.DataFrame: ...  # report the curve, not just the point

# statistics.py
def mcnemar(y, pred_a, pred_b, correction=True) -> TestResult: ...
def paired_bootstrap_blocks(y, pred_a, pred_b, blocks, metric, n=10_000, seed=...) -> TestResult: ...
def delong(y, score_a, score_b) -> TestResult: ...
def holm_bonferroni(pvals: dict[str, float], alpha=0.05) -> dict[str, bool]: ...
def minimum_detectable_effect(n_test: int, discordant_rate: float, alpha=0.05) -> float: ...
    # MUST be reported alongside every significance test — ADR-0021

# aggregate.py
def aggregate_seeds(results: list[Result]) -> pd.DataFrame: ...   # mean ± sd, ≥5 seeds
def pool_paired_decisions(folds: list[Result]) -> pd.DataFrame: ...  # for powered McNemar
```

**Key decisions.** ADR-0020 (metric set — balanced accuracy primary, bare accuracy never headline), ADR-0021 (statistics and power).

**Failure modes.** Reporting a metric not in `METRIC_REGISTRY` → raises. Single-seed results reported as headline → `aggregate_seeds` raises below 5 seeds. Bootstrap resampling bags rather than blocks → inflates significance under spatial autocorrelation; the API takes `blocks` explicitly and has no bag-level fallback. Non-significant results reported as "no difference" when underpowered → `minimum_detectable_effect` is a required field of every `TestResult`.

**Required tests.** Every metric against hand-computed small cases; balanced accuracy handles a fully-absent class; McNemar against a reference implementation; bootstrap CI covers the truth at the nominal rate on synthetic data; `aggregate_seeds` raises with 4 seeds; MDE matches the table in the protocol document.

---

## M16 — `experiments`

**Responsibility.** Orchestrate the experimental matrix, ablations, audits, and the decimation study.

**Public API**

```python
# runner.py
def evaluate_pact_fold(bags, obs, fold, cfg, paths, *, seeds, label_fraction, device, eval_split='val', allow_test=False, best_params=None, init=None, model_name='pact') -> tuple[list[Result], dict]: ...
    # T-087: frozen C-16/C-17 from disk, calendar bag window, validation-only search (T-086, B6's budget), one fine-tune per seed;
    # the fold's TEST bags are built only for eval_split='test' AND allow_test=True. Helpers: subsample_train_bags, select_threshold.
def run_experiment(cfg) -> RunResult: ...              # one model × one regime × one seed
def run_matrix(cfg) -> pd.DataFrame: ...               # full matrix, resumable

# matrix.py
EXPERIMENT_MATRIX: list[ExperimentSpec]                # models × regimes × seeds, from protocol
def validate_matrix_complete(results) -> ValidationReport: ...

# ablation.py
ABLATIONS: dict[str, AblationSpec]                     # A1..A11, leave-one-out
ADDITIVE_SEQUENCE: list[str]                           # B6 → +L1 → +L2 → ... → B9
def run_leave_one_out(cfg) -> pd.DataFrame: ...
def run_additive(cfg) -> pd.DataFrame: ...
def interaction_term(loo: pd.DataFrame, additive: pd.DataFrame) -> float: ...
    # sum of individual deltas minus total delta — reported explicitly

# audit.py
def run_shortcut_baselines(cfg) -> pd.DataFrame: ...   # SC1..SC4
def audit_verdict(shortcut: pd.DataFrame, pact: float, margin: float = 3.0) -> AuditVerdict: ...
    # FAILS if SC1 >= PACT - margin: remote-sensing contribution unsupported
def attention_diagnostics(model, fold, cfg) -> dict: ...
    # does attention concentrate in the epidemic tau-window and on red-edge/heterogeneity features?

# decimation.py
def decimate_observations(obs: pd.DataFrame, target_days: int, rng) -> pd.DataFrame: ...
def run_decimation_study(cfg) -> pd.DataFrame: ...     # PACT vs B6 degradation curves
def degradation_slope(curve: pd.DataFrame) -> tuple[float, float]: ...  # slope, CI
```

**Key decisions.** ADR-0027 (audit gates the headline result), ADR-0019 (fairness protocol), ADR-0021 (pre-registration).

**Failure modes.** Matrix run partially and reported as complete → `validate_matrix_complete` must pass before any table is generated. Ablations reported selectively → Holm-Bonferroni across the whole family; the family is fixed in advance. Audit run after the headline result is written → forbidden by phase ordering.

**Required tests.** Matrix enumeration matches the protocol exactly; runner is resumable and idempotent; `audit_verdict` fails on a constructed shortcut-dominant case; decimation reduces observation counts to the target density; interaction term correct on synthetic deltas.

---

## M17 — `inference`

**Responsibility.** Produce risk maps with uncertainty and reliability masking.

**Public API**

```python
# predict.py
def predict_parcels(model, obs: pd.DataFrame, cfg) -> pd.DataFrame: ...
# uncertainty.py
def mc_dropout_uncertainty(model, batch, n=30) -> Tensor: ...
def ensemble_uncertainty(models: list, batch) -> Tensor: ...
# riskmap.py
def build_risk_map(preds: pd.DataFrame, parcels: gpd.GeoDataFrame, cfg) -> gpd.GeoDataFrame: ...
def reliability_mask(preds: pd.DataFrame, cfg) -> pd.Series: ...
    # masks parcels with fallback phenology anchoring or too few valid observations
def export_geotiff(rm: gpd.GeoDataFrame, path: Path) -> None: ...
def export_geopackage(rm: gpd.GeoDataFrame, path: Path) -> None: ...
```

**Key decisions.** Every exported map carries per-parcel uncertainty and an explicit reliability mask. **A risk map that does not say where it is unreliable is a liability, not a deliverable** — export raises if the mask is absent.

**Failure modes.** Exporting without uncertainty or reliability mask → raises. CRS mismatch on export → asserted.

**Required tests.** Export raises without uncertainty; reliability mask excludes fallback-anchored parcels; GeoTIFF round-trips with correct CRS and nodata.

---

## M18 — `reporting`

**Responsibility.** Generate every table and figure in the manuscript from results files. No manual transcription of numbers, ever.

**Public API**

```python
# tables.py
def table_main_results(results) -> pd.DataFrame: ...       # models × regimes, mean ± sd
def table_ablation(loo, additive) -> pd.DataFrame: ...
def table_severity_bands(results) -> pd.DataFrame: ...
def table_shortcut_audit(audit) -> pd.DataFrame: ...
def table_significance(tests) -> pd.DataFrame: ...          # includes MDE column
def to_latex(df, path) -> None: ...

# figures.py
def fig_decimation_curves(...), def fig_reliability(...), def fig_confusion(...)
def fig_attention_tau(...), def fig_lever_contributions(...), def fig_riskmap_example(...)

# export.py
def export_all(cfg) -> None: ...        # every table and figure, from results on disk
def provenance_appendix(cfg) -> str: ...  # config hashes, data hashes, commit, seeds
```

**Failure modes.** A number in the manuscript not traceable to a results file → forbidden. `export_all` must regenerate everything from disk with no manual steps.

**Required tests.** Every table function runs on a fixture results file; LaTeX export is valid; provenance appendix contains all four identifiers per run.
