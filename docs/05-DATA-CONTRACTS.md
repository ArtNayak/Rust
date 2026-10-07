# 05 — Data Contracts

Every artifact crossing a module boundary has a contract. **Read the contract before reading or writing the artifact.** Validation is enforced in code (`featurestore/validate.py` and per-module validators), not by convention.

**Universal rules**

- Column names are `snake_case`. Units are in the name or the schema comment — always.
- All geometries carry an explicit CRS. Storage CRS is **EPSG:4326**; analysis CRS is the appropriate UTM zone (**EPSG:32643** for Punjab/Haryana), recorded per file.
- **NaN is permitted only where the contract says so, and always with a companion flag column.** Silent NaN is a defect (ADR-0028).
- Dates are `date`; timestamps are timezone-aware UTC `datetime`.
- Every table has a stable primary key. Duplicated keys raise.
- Adding a column is a contract change: update this file in the same commit.

---

## C-01 — `SurveillanceRecord`

Module M02. Format: GeoParquet. Path: `data/processed/groundtruth/surveillance_records.parquet`.

| Column | Type | Null? | Description |
|---|---|---|---|
| `record_id` | str | no | **PK.** `{issue_id}_{seq}` |
| `issue_id` | str | no | Newsletter issue identifier |
| `source` | str | no | `iiwbr` \| `rusttracker` \| `kvk` \| `state_dept` |
| `state` | str | no | |
| `district` | str | no | Normalized district name |
| `block` | str | yes | |
| `village` | str | yes | |
| `geometry` | Polygon | no | Survey unit boundary, EPSG:4326 |
| `geocode_precision` | enum | no | `village` \| `block` \| `district` \| `state` |
| `survey_date` | date | yes | As reported |
| `valid_from` | date | no | Start of temporal validity window |
| `valid_to` | date | no | End of temporal validity window |
| `season` | int | no | Rabi season start year (2018-19 → `2018`) |
| `rust_type` | enum | no | `yellow` \| `brown` \| `black` \| `mixed` \| `none` |
| `severity_raw` | str | yes | Verbatim text from source |
| `severity_level` | int | no | 0–4 per `SeverityLevel` |
| `severity_confidence` | float | no | 0–1, from the parser |
| `cobb_pct` | float | yes | Modified Cobb percentage where reported |
| `host_response` | str | yes | R/MR/MS/S where reported |
| `variety` | str | yes | |
| `extraction_confidence` | float | no | 0–1, per-issue |
| `needs_review` | bool | no | Routed to manual review |
| `rusttracker_matched` | bool | no | A RustTracker observation matched this record's district + temporal window (T-017) |
| `rusttracker_rust_type` | str | yes | RustTracker's reported rust type for the matched observation; never overwrites `rust_type` |
| `rusttracker_severity_level` | int | yes | RustTracker's reported severity, 0–4, for the matched observation; never overwrites `severity_level` |
| `rusttracker_survey_date` | date | yes | RustTracker's own survey date for the matched observation |
| `rusttracker_agrees` | bool | yes | `rust_type` and `severity_level` both equal the primary source's |

**Invariants.** `valid_from ≤ valid_to`. `severity_level == 0` iff `rust_type == 'none'`. Every `severity_raw` maps through `SEVERITY_VOCAB` or the record raises — **never defaults to 0**. `geocode_precision == 'district'` does not permit treating the centroid as a point observation. `rusttracker_agrees` is non-null iff `rusttracker_matched` is `True`.

---

## C-02 — `Bag`

Module M02. Format: Parquet. Path: `data/processed/groundtruth/bags.parquet`.

| Column | Type | Null? | Description |
|---|---|---|---|
| `bag_id` | str | no | **PK.** `{record_id}_{window_idx}` |
| `record_id` | str | no | FK → C-01 |
| `state`, `district` | str | no | Partition and blocking keys |
| `season` | int | no | Blocking key |
| `tau_start`, `tau_end` | float | no | Observation window in GDD |
| `date_start`, `date_end` | date | no | Calendar equivalent, for inspection only |
| `label_severity` | int | no | 0–4 |
| `label_binary` | bool | no | `label_severity >= 3` (moderate+) |
| `is_positive` | bool | no | `rust_type != "none"` — a rust record of **any** severity (TRACE/LOW included). **Not the model label** (that is `label_binary`); diverges from it for `label_severity` 1–2. Used only for R1 stratification and peer prevalence strata |
| `scope_inferred` | bool | yes | Audited explicit negations only: `true` = the negating sentence names no district and scope comes from a neighbouring survey sentence; `false` = it names the district; null = not audited (all positives). Source: `configs/data/groundtruth_corrections.yaml` `scope_annotations` (T-127) |
| `negative_pool` | enum | yes | `matched` \| `relaxed` \| null for positives |
| `n_instances` | int | no | Parcels in the bag; ≥1 |
| `parcel_ids` | list[str] | no | FK → C-06 |
| `group_id` | str | no | **Grouping key — bags sharing this never split across folds** |
| `prevalence_stratum` | enum | no | `high` \| `low` |
| `has_fallback_anchor` | bool | no | Any instance used fallback phenology |

**Invariants.** `n_instances == len(parcel_ids)`. No parcel appears in two bags with overlapping `[tau_start, tau_end]` for the same season. `label_binary == (label_severity >= 3)`. Every negative has a non-null `negative_pool`.

---

## C-03 — `NegativeMatchReport`

Module M02. Format: JSON. Path: `outputs/reports/negative_matching.json`.

Covariate balance between positive and negative pools for: sowing DOY (mean, sd, standardized mean difference), relative orbit distribution, pass direction distribution, district distribution, season distribution, observation-count distribution. Plus counts by pool and the strict-matching criteria actually achievable.

**Invariant.** Standardized mean difference reported for every continuous covariate. A |SMD| > 0.25 on any covariate is flagged in the report, not hidden.

**Note (T-018).** `relative_orbit`/`pass_direction` distributions are `None` until scene data (C-04) is joined in — `SurveillanceRecord` carries no orbit field, and `SceneInventory` isn't built until M03 (T-023+). "Sowing DOY" is a proxy (`valid_from` offset from the record's own Rabi-season Nov-1 start, `negatives.py`'s `_reporting_offset_days`) pending a real per-parcel sowing estimate (T-047). Both are recorded honestly, not fabricated.

---

## C-04 — `SceneInventory`

Module M03. Format: Parquet. Path: `data/raw/{sentinel1,sentinel2}/inventory.parquet`.

| Column | Type | Null? | Description |
|---|---|---|---|
| `scene_id` | str | no | **PK.** Provider product identifier |
| `platform` | str | no | `S1A` \| `S1C` \| `S1D` \| `S2A` \| `S2B` \| `S2C` |
| `sensor` | enum | no | `sar` \| `optical` |
| `acquisition_time` | datetime | no | UTC |
| `relative_orbit` | int | no | **Never dropped — a stratification key (ADR-0012)** |
| `pass_direction` | enum | yes | `asc` \| `desc`; SAR only |
| `mode` | str | yes | `IW`; SAR only |
| `polarizations` | list[str] | yes | `["VV","VH"]`; SAR only |
| `tile_id` | str | yes | MGRS tile; optical only |
| `cloud_cover_pct` | float | yes | Optical only |
| `footprint` | Polygon | no | EPSG:4326 |
| `constellation_regime` | str | no | `2sat_6day` \| `1sat_12day` \| `3sat_transition` \| `cd_6day` |
| `download_status` | enum | no | `pending` \| `done` \| `quarantined` |
| `checksum` | str | yes | Set once downloaded |
| `quarantine_reason` | str | yes | Set iff quarantined (download stage) |
| `sar_status` | enum | yes | `pending` \| `done` \| `quarantined`; M04. Null for optical rows and SAR rows not yet processed |
| `sar_output_path` | str | yes | M04 interim GeoTIFF path. Set iff `sar_status == 'done'` |
| `sar_quarantine_reason` | str | yes | M04 processing failure reason. Set iff `sar_status == 'quarantined'` |
| `opt_status` | enum | yes | `pending` \| `done` \| `quarantined`; M05. Null for SAR rows and optical rows not yet processed |
| `opt_output_path` | str | yes | M05 interim GeoTIFF path. Set iff `opt_status == 'done'` |
| `opt_quarantine_reason` | str | yes | M05 processing failure reason. Set iff `opt_status == 'quarantined'` |

**Invariant.** `constellation_regime` derived from `acquisition_time` via `constellation_regime()`, never hand-set. `quarantine_reason` non-null iff `download_status == 'quarantined'` (download stage, M03). `sar_output_path`/`sar_quarantine_reason` iff `sar_status` is `'done'`/`'quarantined'` respectively (SAR processing stage, M04); `opt_output_path`/`opt_quarantine_reason` iff `opt_status` is `'done'`/`'quarantined'` respectively (optical processing stage, M05) — a distinct `(status, output, reason)` triple per pipeline stage sharing this inventory, never conflated with the download stage's or each other's.

---

## C-05 — `ParcelObservation` (the central artifact)

Module M08. Format: Hive-partitioned Parquet.
Path: `data/featurestore/parcel_obs/state=<S>/district=<D>/season=<Y>/part-*.parquet`.

### Keys and metadata

| Column | Type | Null? | Description |
|---|---|---|---|
| `obs_id` | str | no | **PK.** `{parcel_id}_{modality}_{acquisition_time}` |
| `parcel_id` | str | no | FK → C-06 |
| `state`, `district`, `season` | str/str/int | no | Partition keys |
| `modality` | enum | no | `sar` \| `opt` \| `met` |
| `acquisition_time` | datetime | no | UTC |
| `tau_gdd` | float | yes | Thermal time since sowing; null before anchoring |
| `days_since_sowing` | int | yes | For inspection only — **never a model input** |
| `quality_flag` | int | no | 0 clean, 1 partial, 2 fallback-anchored |
| `is_available` | bool | no | **Always True in the store. Absence is absence of a row, not a row of nulls.** |

### SAR features (14) — `modality == 'sar'`

`gamma0_vv_db`, `gamma0_vh_db`, `vh_vv_ratio`, `rvi`, `dpsvi`, `gamma0_vv_std_db`, `gamma0_vh_std_db`, `gamma0_vv_p90_p10_db`, `local_incidence_angle_deg`, `pass_direction_code`, `relative_orbit`, `layover_shadow_frac`, `peer_resid_gamma0_vv_db`, `peer_resid_gamma0_vh_db`

### Optical features (28) — `modality == 'opt'`

Bands (10): `b02`, `b03`, `b04`, `b05`, `b06`, `b07`, `b08`, `b8a`, `b11`, `b12` — surface reflectance, scaled 0–1, float32
Indices (10): `ndvi`, `evi2`, `cire`, `ndre1`, `ndre2`, `redsi`, `psri`, `ari`, `ndwi`, `ndmi`
Heterogeneity (3): `ndvi_std`, `ndre_std`, `ndvi_p90_p10`
Quality (2): `valid_pixel_frac`, `cloud_proximity_px`
Residuals (3): `peer_resid_ndvi`, `peer_resid_ndre`, `self_resid_ndvi`

### Meteorological features (9) — `modality == 'met'`

`t_min_c`, `t_max_c`, `t_mean_c`, `rh_mean_pct`, `rh_max_pct`, `precip_mm`, `gdd_daily`, `conducive_hours`, `conducive_hours_cum`

**Invariants.**
- Column set is **frozen** in `featurestore/schema.py` and validated on every write.
- A row exists only for a real acquisition. **No interpolated, composited, or gap-filled row ever enters this store** (ADR-0008).
- NaN permitted only in: `tau_gdd` (pre-anchoring), residual columns (insufficient neighbours), `dpsvi`, and any index whose denominator was zero — each accompanied by `quality_flag > 0` or an explicit per-column flag.
- `gamma0_*_db` within [−35, 5] dB, else raises.
- Reflectance bands within [0, 1.6] (values above 1 occur for bright targets), else raises.
- `valid_pixel_frac` within [0, 1].
- Heterogeneity columns are **features**, never dropped as diagnostics.
- Meteorological rows are **district-scale**, not parcel-scale — the same values repeat across parcels in a district. This must be stated in the paper.

---

## C-06 — `Parcel`

Module M07. Format: GeoParquet. Path: `data/processed/parcels/parcels.parquet`.

| Column | Type | Null? | Description |
|---|---|---|---|
| `parcel_id` | str | no | **PK.** |
| `state`, `district`, `season` | str/str/int | no | |
| `geometry` | Polygon | no | Post-erosion, EPSG:4326 |
| `area_ha` | float | no | ≥ 0.2 |
| `centroid_lon`, `centroid_lat` | float | no | EPSG:4326 |
| `elevation_m`, `slope_deg` | float | no | From DEM |
| `wheat_prob` | float | no | Mask classifier confidence, 0–1 |
| `mask_fold_id` | int | no | **Which fold's classifier produced this** — leakage traceability |
| `sowing_date_est` | date | yes | From M09 |
| `sowing_uncertainty_days` | float | yes | |
| `heading_date_est` | date | yes | |
| `anchor_method` | enum | no | `optical_fit` \| `sar_fit` \| `district_modal` |
| `anchor_quality` | int | no | 0 clean, 1 partial, 2 fallback |
| `n_obs_sar`, `n_obs_opt` | int | no | Valid observation counts in the analysis window |

**Invariants.** `area_ha >= 0.2`. Geometry valid and non-self-intersecting. `anchor_quality == 2` iff `anchor_method == 'district_modal'`. `mask_fold_id` present so any leakage can be traced after the fact.

---

## C-07 — `Fold`

Module M12. Format: JSON. Path: `data/processed/splits/{regime}/fold_{k}.json`.

```json
{
  "regime": "r4_spatiotemporal",
  "fold_id": 0,
  "seed": 42,
  "train_bag_ids": ["..."],
  "val_bag_ids":   ["..."],
  "test_bag_ids":  ["..."],
  "train_districts": ["..."], "test_districts": ["..."],
  "train_seasons": [2018, 2019], "test_seasons": [2022],
  "train_parcel_ids": ["..."],
  "group_assignment": {"bag_id": "group_id"},
  "created_at": "...", "config_hash": "...", "data_hash": "..."
}
```

**Invariants.** Train / val / test bag sets are pairwise disjoint. No parcel appears in more than one of the three. No `group_id` spans two of the three. For R4: `train_districts ∩ test_districts == ∅` **and** `train_seasons ∩ test_seasons == ∅`. For R5: train and test regions fully disjoint. `train_parcel_ids` is present specifically so `references` and `parcels` can enforce the train mask.

---

## C-08 — `Neighbourhood`

Module M10. Format: Parquet. Path: `data/processed/references/{regime}/fold_{k}/neighbourhoods.parquet`.

| Column | Type | Description |
|---|---|---|
| `parcel_id` | str | **PK** (with `fold_id`) |
| `fold_id` | int | |
| `neighbour_ids` | list[str] | **All must be in `Fold.train_parcel_ids`** |
| `n_neighbours` | int | ≤ k=30 |
| `max_distance_km` | float | ≤ 10.0 |
| `insufficient` | bool | True when `n_neighbours < k_min` |

**Invariant — LEAKAGE CRITICAL.** `set(neighbour_ids) ⊆ set(Fold.train_parcel_ids)` for every row. Asserted in `tests/test_leakage.py`. This is the subtlest and most dangerous leak in the project.

---

## C-09 — `TokenSequence` (in-memory)

Module M11. Not persisted.

```python
@dataclass
class TokenSequence:
    features:  Tensor  # [n_tokens, d_max]  — zero-padded across modalities
    modality:  Tensor  # [n_tokens]         — Modality codes
    tau:       Tensor  # [n_tokens]         — thermal time, float
    quality:   Tensor  # [n_tokens]         — QualityFlag codes
    available: Tensor  # [n_tokens]         — bool; False only for PADDING
    parcel_id: str
```

**Invariants.** `n_tokens == number of real acquisitions` for this parcel — **no interpolation** (asserted in tests). `available` is False only for padding, never to mark a "missing observation" — missing observations are absent tokens, not present-but-flagged tokens. `tau` strictly increasing within a modality.

---

## C-10 — `BagBatch` (in-memory)

Module M11. Not persisted.

```python
@dataclass
class BagBatch:
    features:      Tensor  # [B, I, T, d]
    modality:      Tensor  # [B, I, T]
    tau:           Tensor  # [B, I, T]
    quality:       Tensor  # [B, I, T]
    token_mask:    Tensor  # [B, I, T]  bool — real tokens
    instance_mask: Tensor  # [B, I]     bool — real instances
    label:         Tensor  # [B]        int 0–4
    bag_id:        list[str]
    parcel_ids:    list[list[str]]
```

**Invariant.** Every reduction over `I` or `T` must apply the corresponding mask. A mean over padded entries is a silent bug — tested by `test_masked_reductions`.

---

## C-11 — `RunResult`

Modules M14/M16. Format: JSON. Path: `outputs/runs/{run_id}/result.json`.

```json
{
  "run_id": "...", "model": "pact", "regime": "r4_spatiotemporal",
  "fold_id": 0, "seed": 42, "ablation": null,
  "metrics": {"balanced_accuracy": 0.0, "macro_f1": 0.0, "pr_auc": 0.0,
              "roc_auc": 0.0, "mcc": 0.0, "ece": 0.0,
              "recall_by_severity": {"0":0.0,"1":0.0,"2":0.0,"3":0.0,"4":0.0}},
  "predictions_path": "...", "confusion": [[0]],
  "n_train": 0, "n_val": 0, "n_test": 0,
  "provenance": {"config_hash": "...", "data_hash": "...",
                 "git_commit": "...", "seed": 42, "env_hash": "..."},
  "wall_clock_s": 0, "param_count": 0
}
```

**Invariants.** Every metric key must exist in `METRIC_REGISTRY`. `provenance` complete — all five fields. `predictions_path` points to a per-bag prediction file so paired tests can be run later without retraining.

---

## C-12 — `Predictions`

Module M15/M16. Format: Parquet. Path: `outputs/runs/{run_id}/predictions.parquet`.

| Column | Type | Description |
|---|---|---|
| `bag_id` | str | **PK** |
| `y_true` | int | 0–4 |
| `y_pred` | int | 0–4 |
| `p_ge_1` … `p_ge_4` | float | CORN cumulative probabilities |
| `p_binary` | float | `p_ge_3` |
| `block_id` | str | **Spatial block — required for block-level paired bootstrap** |
| `prevalence_stratum` | enum | `high` \| `low` |
| `negative_pool` | enum | `matched` \| `relaxed` \| null |
| `has_fallback_anchor` | bool | |

**Invariant.** `block_id` present on every row — the paired bootstrap resamples blocks and has no bag-level fallback (ADR-0021).

---

## C-13 — `RiskMap`

Module M17. Format: GeoPackage + GeoTIFF. Path: `outputs/riskmaps/{district}_{season}.gpkg`.

| Column | Type | Description |
|---|---|---|
| `parcel_id` | str | **PK** |
| `geometry` | Polygon | |
| `p_moderate_plus` | float | Calibrated probability |
| `severity_pred` | int | 0–4 |
| `uncertainty` | float | MC-dropout or ensemble sd |
| `reliable` | bool | False for fallback anchoring or too few observations |
| `n_obs_sar`, `n_obs_opt` | int | |
| `anchor_method` | enum | |

**Invariant.** Export **raises** if `uncertainty` or `reliable` is absent. A risk map that does not say where it is unreliable is a liability, not a deliverable.

---

## C-14 — `StageManifest`

Module M01. Format: JSON. Path: `data/<stage>/.manifest.json`.

```json
{"stage": "...", "input_hash": "...", "config_hash": "...",
 "code_version": "...", "outputs": ["..."], "created_at": "...",
 "n_records": 0, "n_quarantined": 0}
```

**Invariant.** A stage re-runs iff any of `input_hash`, `config_hash`, or `code_version` differs from the manifest.

---

## C-15 — `WheatMaskLabel` (added T-038, amendment)

Module M07 (`parcels/labels.py`). Format: GeoParquet. Path: `data/processed/parcels/wheat_mask_labels/season={season}/labels.parquet`.

The wheat-mask classifier's **input** (training labels) — distinct from C-06 `Parcel`, which is the classifier's *output* (`wheat_prob`, post-fold).

| Column | Type | Null? | Description |
|---|---|---|---|
| `label_id` | str | no | **PK.** `{season}_{district}_{seq}` |
| `state`, `district`, `season` | str/str/int | no | `season` = Rabi start year (C-01 convention) |
| `geometry` | Point | no | EPSG:4326 |
| `label` | int8 | yes | `1` wheat(-proxy), `0` non-wheat. **Null iff `label_source="manual_pending"`** — an unfilled manual candidate, not a missing observation (R7: the null is the honest state, not an omission). |
| `label_source` | enum | no | `worldcereal_wintercereals_2021_scaled_v1` \| `manual_pending` \| `manual` \| `claude_visual_review` (amendment 2026-08-25, T-038: AI-assisted visual review by Claude, operator-authorized -- distinct from `manual`, which is reserved for an independent human reviewer; see `PROGRESS.md` T-038 for methodology) |
| `label_confidence_note` | str | yes | Free-text caveat, e.g. WorldCereal's cereals class combining wheat/barley/rye |
| `label_confidence` | enum | yes | `high` \| `low` (amendment 2026-09-02, T-039 / OBS-022). Structured, machine-readable companion to `label_confidence_note` — `fit_wheat_classifier` uses it as a real training `sample_weight` (`low` labels are down-weighted, never silently dropped). `low` = the Karnataka 3-tier-hybrid "flagged low-confidence wheat" calls (`label_source="claude_visual_review"` with a `label_confidence_note`); everything else, WorldCereal included, is `high`. |
| `crop_raw` | str | yes | Source's own class string where applicable (e.g. `"Winter Cereals"`, `"Maize"`) |
| `ndvi` | float | yes | Composite NDVI at the point, `manual_pending` candidates only |
| `split` | enum | yes | `train` \| `holdout`, set by `split_holdout`; null before splitting |

**Invariants.** `label` non-null iff `label_source != "manual_pending"`. `split` non-null only where `label` is non-null (never holdout an unlabelled row). `label_confidence` non-null iff `label` is non-null.

---

## C-16 — `Normalizer` (added T-115, amendment 2026-09-07)

Module M12 (`splits/normalize.py`). Format: JSON. Path: `data/processed/splits/{regime}/fold_{k}/normalizer.json`.

Per-fold feature-normalization statistics — ADR-0018 control 6 ("feature normalization statistics computed on the train fold only"). Fitted from **train-fold parcels only** by `fit_normalizer`; applied by `apply_normalizer` and by `tokenize_parcel` (M11).

```json
{
  "regime": "r4_spatiotemporal",
  "fold_id": 0,
  "method": "robust",
  "center": {"gamma0_vv_db": -12.4, "ndvi": 0.51, "...": 0.0},
  "scale":  {"gamma0_vv_db": 3.1,   "ndvi": 0.22, "...": 1.0},
  "n_train_rows": 184213,
  "data_hash": "..."
}
```

| Field | Type | Description |
|---|---|---|
| `regime`, `fold_id` | str / int | Which fold these statistics belong to |
| `method` | enum | `robust` (median centre, IQR scale — default) \| `zscore` (mean centre, std scale). From `cfg.splits.normalize.method` |
| `center` | dict[str, float] | Per-column location. Keys are exactly `NORMALIZED_FEATURES` (the 42 continuous-magnitude columns — see `02-MODULES.md` M12 "Column scope") |
| `scale` | dict[str, float] | Per-column spread. **Every value strictly > 0** — a zero-spread train column raises `PactError` at fit time, it is never stored |
| `n_train_rows` | int | Train-fold observation rows the statistics were computed from (`len` of the train-parcel slice; per-column non-NaN counts vary by modality) |
| `data_hash` | str | 12-char content hash of the train-fold observation slice, for provenance / staleness detection (matches the `Fold.data_hash` convention) |

**Invariants.** `set(center) == set(scale) == NORMALIZED_FEATURES`. No key appears in `NORMALIZE_EXCLUDED`; in particular no `peer_resid_*`, `self_resid_*`, `tau_gdd`, `pass_direction_code`, `relative_orbit`, `layover_shadow_frac`, or `valid_pixel_frac`. `min(scale.values()) > 0`. `method` ∈ {`robust`, `zscore`}. One file per (regime, fold); regenerated whenever the fold definition or `cfg.splits.normalize` changes (stale iff `data_hash` mismatches).

---

## C-17 — `FoldObservationOverlay` (added T-118, 2026-09-08)

Module M12 (`splits/build.py`). Format: Parquet. Path: `data/processed/splits/{regime}/fold_{k}/obs_overlay.parquet`.

The fold-dependent observation columns, kept out of the fold-agnostic C-05 feature store and merged back per fold by `datasets.BagDataset` via `merge_fold_overlay`. Only the **peer** residuals are fold-dependent — they are computed against `build_neighbourhoods`' train-mask-restricted peers (ADR-0013, control 3). Per-parcel phenology fits and `self_resid_ndvi` are within-parcel (fold-independent) and stay in C-05.

| Column | Type | Description |
|---|---|---|
| `obs_id` | str | **PK.** Matches C-05 `obs_id` exactly — one overlay row per feature-store row |
| `peer_resid_ndvi` | float | `ndvi` minus this fold's peer reference; NaN where the parcel had no train peers with an in-window observation (C-05's residual-NaN rule) |
| `peer_resid_ndre` | float | as above for `ndre1` |
| `peer_resid_gamma0_vv_db` | float | as above for `gamma0_vv_db` |
| `peer_resid_gamma0_vh_db` | float | as above for `gamma0_vh_db` |

**Invariants.** `set(obs_overlay['obs_id']) == set(C-05 feature-store['obs_id'])` for the same (region, seasons) slice — the merge is **total or `merge_fold_overlay` raises** `PactError(reason_code="overlay_obs_mismatch")`. One directory per (regime, fold), alongside `normalizer.json` (C-16). Regenerated whenever the fold definition changes.

Sibling artifact — **`data/processed/splits/{regime}/leakage_audit.json`**: the `list[AuditReport]` (regime / fold_id / passed / checks) `leakage_audit` produced for every fold of the regime. Not a cross-module contract — a Gate-G4 diagnostic (`03-PHASES.md` G4 criterion 9).

---

## Contract change procedure

1. Update the contract in this file.
2. Update the schema constant in code.
3. Update the validator.
4. Update every affected test.
5. Note the change in `PROGRESS.md`.
6. If artifacts already exist under the old contract, they are **invalid** — regenerate or version them. Never mix contract versions in one store.

All six steps in one commit.
