# Data ADRs

---

## ADR-0003 — Copernicus Data Space STAC as the primary data source, not GEE

**Status:** Accepted · **Affects:** M03

**Context.** Sentinel-1/2 can be accessed via CDSE (raw products, we run the preprocessing) or Google Earth Engine (preprocessed, server-side). GEE is far faster to prototype with. But a deliverable is a **reusable, reproducible pipeline**, and GEE's preprocessing is a versioned black box that requires an account to reproduce.

**Decision.** CDSE STAC/OData is the primary source for the core pipeline. We run our own SAR chain. **Narrow exception:** GEE is permitted for rapid prototyping on a district subset in Phase 2 if SAR preprocessing throughput becomes the blocker, and any result derived from it is **explicitly marked provisional** and never reported as final.

**Alternatives rejected.**
- *GEE as primary* — reviewer cannot reproduce without an account; GEE's S1 preprocessing details change without notice; and we would lose control of the angle normalization and terrain flattening choices that ADR-0004 depends on.
- *AWS Open Data* — viable, but CDSE is authoritative and free with no egress cost.

**Consequences.** We own the SAR preprocessing, which is the critical path (ADR-0004). Accepted, because owning it is also what makes the pipeline a deliverable.

**Verification.** A live STAC query in Phase 0; scene inventory contract satisfied.

**Amendment (2026-09-05, T-112 — Gate G3 provisional pilot).** Gate G3 was evaluated FAIL: the P3 code (feature store, phenology, references) is complete and tested but had never run on data. The G2 pilot deleted every per-acquisition scene after compositing (interim teardown), and re-running the CDSE/SNAP acquisition + optical chain for the four pilot district-seasons is blocked by throughput and disk (8.6 GB free at evaluation time; the SNAP SAR chain is the standing throughput bottleneck, OBS-029). Phenology anchoring (ADR-0007) needs a real Sentinel-2 NDVI **series** per parcel, not the surviving composites.

The narrow exception above is **extended, once, for this one purpose:**

- **Scope:** the Gate G3 provisional pilot re-evaluation only — Ambala + Sirsa × Rabi 2023-24 / 2024-25.
- **Source:** `COPERNICUS/S2_SR_HARMONIZED` (optical) and `COPERNICUS/S1_GRD` (SAR) via `earthengine-api`, each image a real acquisition (no server-side compositing or gap-fill — ADR-0008 holds), reduced to parcel polygons server-side into per-parcel per-acquisition rows.
- **New dependency:** `earthengine-api` (+ Google auth), pinned in the lockfile. It exists solely for this exception.
- **Provisional marking:** every artifact and number derived from it carries the standard provisional marking and is superseded by the full fold-based CDSE/SNAP reruns once real P4 splits exist (T-053/T-054). GEE's S1 σ⁰≈γ⁰ approximation, its cloud masking, and its lack of a DEM-based layover/shadow mask are all recorded as provisional deviations from ADR-0004.
- **Sunset:** this exception ends the moment Gate G3 is re-evaluated. It does **not** authorize GEE for any future production P2/P3 run and does **not** make GEE a general optical source. Production optical and SAR preprocessing continue on the CDSE/SNAP chain per the original decision above.

**Verification (amendment).** `05_build_featurestore.py` writes a C-05-valid store from the GEE path; the G3 re-evaluation section in `PROGRESS.md` records every artifact as provisional; no GEE call path is reachable from `scripts/03_preprocess.py` (the production preprocessing entry point).

**Second amendment (2026-09-08, T-119 — fallback-B slice-1 build).** Gate G1's fallback B (label efficiency, ADR-0032) needs a real multi-bag dataset. T-117 built slice 1 (Dharwad/Bagalkot/Gadag × Rabi 2023-24 / 2024-25) through the CDSE composite path and got 4 bags — the corpus carries ~1 rust positive per (district, season) cell and the Karnataka positives are concentrated in Rabi 2016-17 … 2020-21, whose Sentinel-2 is the CDSE N0500-reprocessed vintage that tape-stages at ~20 min/scene (~2 days for the slice). The narrow exception is **extended a second time, for this one purpose:**

- **Scope:** the fallback-B slice-1 build — Dharwad + Bagalkot + Gadag × Rabi 2018-19 … 2024-25 (every season the T-038 wheat-mask labels cover for these districts; `configs/region/slice1_karnataka.yaml`).
- **Source:** `COPERNICUS/S2_SR_HARMONIZED` and `COPERNICUS/S1_GRD` via `earthengine-api` — per-parcel per-acquisition rows for the feature store exactly as the first amendment (no compositing there), **plus** a GEE **cloud-masked median seasonal composite** for the wheat mask and parcel segmentation only. Compositing for masking is what `preprocess_optical/composites.py` already does from CDSE — ADR-0008's "composites are M07-only, never a modelling input" is unchanged; this just sources that same masking composite from GEE. `gee_seasonal_composite` (`acquisition/gee.py`) exports it via the existing Drive-export path; `03_preprocess.py` gains a `--stage composite_gee` that writes the same `{district}_{season}.tif` the CDSE stage does.
- **Provisional marking:** unchanged from the first amendment — every artifact is superseded by the CDSE/SNAP production build (the standing Gate G5 criterion added 2026-09-07; slice builds never lock a P5 baseline number).
- **Sunset:** this exception ends when the CDSE/SNAP production feature store is built (G5). It does not make GEE a general optical source and does not authorize a GEE composite anywhere in the modelling path.

**Verification (second amendment).** `gee_seasonal_composite` writes a band-named GeoTIFF `04_build_parcels` reads unchanged; the `03_preprocess.py` `composite_gee` stage is the *only* GEE call path reachable from that script and it produces a masking artifact, not a modelling one — the composite is consumed solely by M07 (`fit_wheat_classifier` / `segment_parcels`); the feature store (`05_build_featurestore.py`) reads `05`'s per-acquisition GEE obs, never the composite, so no compositing reaches a modelling input. `tests/unit/test_import_rules.py` still confirms the modelling path (`datasets`/`models`/`training`) never imports `preprocess_optical.composites`, and nothing in that path imports `acquisition.gee`. `PROGRESS.md` T-119 records the bag count and every artifact as provisional.

**Third amendment (2026-09-20, T-121 — slice 1b, Belgaum).** Belgaum carries 22 district-precision positives in the real T-116 corpus (second only to Dharwad's 27, per `rank_districts`) but was excluded from the second amendment's named scope because it lacked per-season wheat-mask labels (T-038 covered only Dharwad/Bagalkot/Gadag; Belgaum had WorldCereal-2021 only) — recorded as an open blocker in T-117. T-121 closes that blocker with a `claude_visual_review` labeling pass (same 3-tier method as the Dharwad/Bagalkot/Gadag precedent, T-108/T-109). The named scope is a wording extension, not a new mechanism:

- **Scope:** the second amendment's scope, above, **plus Belgaum** — i.e. Dharwad + Bagalkot + Gadag + Belgaum × Rabi 2018-19 … 2024-25 (`configs/region/slice1b_belgaum.yaml`, run as a separate region config from `slice1_karnataka.yaml` until T-121 decides whether merging the two changes T-120's existing per-fold LODO rotation — if it does, that change is recorded explicitly in `PROGRESS.md`, not silently absorbed into an already-reported fold).
- **Source, provisional marking, sunset:** unchanged from the second amendment — same GEE paths, same G5 supersession, same "never a modelling input beyond the masking composite" boundary.

**Verification (third amendment).** Same verification surface as the second amendment (`test_import_rules.py`, the `composite_gee`-is-the-only-GEE-path property) — no new GEE call path is added, only a new named district reusing the existing one. `PROGRESS.md` T-121 records the Belgaum bag count and label provenance.

---

## ADR-0004 — SAR chain with terrain flattening and no pixel-level speckle filter

**Status:** Accepted · **Affects:** M04, M08

**Context.** The standard Sentinel-1 chain includes a spatial speckle filter (Lee, Refined Lee, or similar). But this project treats **within-parcel heterogeneity as a disease feature** — rust develops in patches, so the standard deviation and inter-percentile range of backscatter within a parcel carry signal. A spatial speckle filter destroys exactly that.

**Decision.** Chain, in fixed order: apply orbit file → thermal noise removal → border noise removal → radiometric calibration to β⁰ → terrain flattening to γ⁰ using the DEM → Range-Doppler terrain correction (geocoding) → dB conversion → incidence-angle normalization by cosine-power correction to a reference angle.

**No pixel-level speckle filter is applied.** Speckle is suppressed by parcel-level aggregation in M08 (mean and median over hundreds of pixels), which reduces variance without smoothing away the spatial pattern. The retained `*_std_db` and `*_p90_p10_db` columns are features.

γ⁰ (terrain-flattened) rather than σ⁰, because γ⁰ is less sensitive to local terrain — necessary for the hills generalization set.

Ascending and descending passes are **never mixed without recording it**; `pass_direction` and `relative_orbit` are carried to the feature store as covariates and stratification keys.

**Alternatives rejected.**
- *Refined Lee filtering* — destroys the heterogeneity signal that L5 depends on. This is the decision most likely to be second-guessed; it is deliberate.
- *σ⁰ without terrain flattening* — inadequate for the hills subset.
- *Skipping angle normalization* — incidence angle correlates with relative orbit, which correlates with acquisition geometry, which can correlate with sampling design. Unnormalized, this is a shortcut feature waiting to be exploited (see SC4).

**Consequences.** Parcels smaller than ~0.2 ha have too few pixels for stable statistics — hence the minimum area in ADR-0005. Layover/shadow must be masked in the hills, not silently included.

**Verification.** Angle normalization is identity at the reference angle; γ⁰ within a physically plausible dB range or raises; layover mask non-empty on a steep-terrain fixture.

---

## ADR-0005 — Parcel-season as the analysis unit; 0.2 ha minimum

**Status:** Accepted · **Affects:** M07, M08, M11

**Context.** The unit of analysis could be pixel, parcel, or district. Pixels are noisy under speckle and cannot be honestly labelled from village-level surveillance. Districts are too coarse to produce a useful map. Parcels are the unit a farmer and an extension officer actually think in.

**Decision.** The **parcel-season-window** is the analysis unit. A parcel is a contiguous wheat field polygon from segmentation of the wheat mask, minimum **0.2 ha** (~20 Sentinel-2 pixels at 10 m), with 1–2 pixel edge erosion. Per-parcel statistics are mean, median, std, p10, p90 — with std and p90−p10 retained as **features**, not diagnostics.

This decision is what makes MIL (ADR-0009) possible: parcels are the instances, survey units are the bags.

**Alternatives rejected.**
- *Pixel-level* — speckle-dominated; forces a per-pixel label the ground truth cannot support.
- *Fixed grid cells* — cuts across field boundaries, mixing managed units with different varieties and sowing dates, which breaks the phenology anchoring in ADR-0007.
- *District-level* — no map, and far too few samples.

**Consequences.** Segmentation quality bounds everything downstream — hence the geometry QC and the reported filtered-parcel count. Smallholder plots below 0.2 ha are excluded; this is a stated limitation, and it biases the study toward larger farms.

**Verification.** No polygon below the minimum area; segmentation deterministic under a fixed seed; erosion reduces area monotonically.

---

## ADR-0006 — Per-fold supervised wheat masking from Sentinel-2 phenology

**Status:** Accepted · **Affects:** M07

**Context.** Wheat must be separated from mustard, gram, and fallow. Wheat has a distinctive Rabi phenology curve that separates cleanly on a multi-date Sentinel-2 composite. But the mask classifier is a **fitted statistic** — fitting it once on all data and using it across folds is leakage.

**Decision.** A supervised classifier on a multi-date Sentinel-2 seasonal composite, **refit per fold on train-fold labels only**. `fit_wheat_classifier` takes `fold_id` as a required argument. Mask accuracy is reported per district-season as a pipeline metric in the paper. `mask_fold_id` is carried on every parcel record for after-the-fact leakage traceability.

**Alternatives rejected.**
- *Fit once on all data* — leakage; and it is the kind of leakage nobody notices because the mask feels like "preprocessing" rather than "modelling".
- *Public crop map only* — used where available and cross-checked, but coverage across all eight seasons and districts is not guaranteed.
- *Unsupervised clustering* — no accuracy guarantee, and no way to report mask quality.

**Consequences.** The mask is refit five times per regime, which costs compute. Accepted. Mask error propagates directly into label noise — a non-wheat parcel inside a rust-positive bag is a mislabelled instance — so mask accuracy is a reported number, not an internal detail.

**Verification.** Leakage test asserts the classifier never sees non-train-fold labels, and fails on a violating fixture.

**Amendment (2026-09-04, T-108/T-109/T-110).** The `claude_visual_review` label source (season = 2019-2025, all 5 invested districts) is a "green vs not-green" visual call, not real crop-type ground truth. T-108 (phenophase-window compositing) and T-109 (targeted 3-tier re-review + feature engineering) established this caps criterion-7 balanced accuracy at ~0.6 (5-fold CV) for Ambala/Sirsa regardless of feature or model work — a label ceiling, not a modelling problem (T-109 also caught and rejected a ~120-point trajectory-based relabel that scored 0.956 CV even on NDVI-free bands, i.e. was circular w.r.t. the classifier's own features).

For Ambala and Sirsa specifically, this is now fixed by sourcing real, independent crop-type ground truth: ESA WorldCereal 2021's raw 10m AEZ raster products (`wintercereals`/`temporarycrops`, classification + confidence bands; AEZ 25147 = Ambala, AEZ 34119 = Sirsa), sampled via `parcels.labels.assemble_worldcereal_raster_labels`. This breaks the ceiling directly: classification-only CV bal-acc 0.700–0.888 across the pilot's non-excluded district-seasons.

**Confidence filter is a uniform data-quality standard, not a per-district fix.** Every sampled pixel must clear `confidence >= 90` (0–100 scale) on both the `wintercereals` and `temporarycrops` confidence layers — applied identically to every district this source covers, in the same call, with no per-district parameter to relax it. This is stated as policy, not chosen post hoc to make an underperforming district pass: Ambala needed it (0.700→0.820 in 2023, 0.698→0.852 in 2024) and got it; Sirsa/2024 already cleared the ~0.75 bar unfiltered (0.841) and the filter still applies to it going forward, because the policy is "remove the source's own uncertain pixels everywhere it's used," not "only where the number is short." Sirsa/2023 remains excluded from criterion-7 on a separate, unrelated data-corruption/coverage issue.

This label source and confidence policy cover Ambala/Sirsa (Haryana) only — the only districts with a fetched WorldCereal AEZ raster pair. Dharwad/Bagalkot/Gadag (Karnataka) remain on `claude_visual_review` (3-tier hybrid) until/unless their AEZ rasters are similarly sourced; this is not silently generalized to them. Full numbers, the access-route resolution, and the real short-read bug this work also found (see ADR-0028's fail-loud principle applied to DEM/orbit-file caching) are in `PROGRESS.md` T-110.

**Amendment (2026-09-11, T-119 / Gate G4) — the mask under a held-out district (R2/R4).** The 2026-09-11 G4 re-evaluation confirmed the fold machinery does not leak *but* found the wheat mask is not actually refit per P4 fold: slice-1 fits one classifier per `(district, season)` on that cell's own C-15 label train-split and reuses it across all 16 folds. Under R2/R4 a held-out district has **zero same-district train parcels by construction**, so "refit on train-fold labels only" needs a stated rule for what its composite's mask is computed from. This amendment gives it, scoped narrowly to *provably train-only, not circular* — it is a leakage control, not a cross-district-generalization study.

**Rule.**
1. **One classifier per fold**, not per composite. For fold *k*, it is trained on every C-15 label whose `(district, season)` cell lies entirely on fold *k*'s train side — `split != "holdout"` C-15 rows in a cell that carries ≥1 fold-*k* train bag and 0 fold-*k* val/test bags. That single classifier segments **every** composite in the fold, held-out districts included. `mask_fold_id` records fold *k* on every parcel it produces.
2. **A held-out R2/R4 district's composite is segmented by that pooled train classifier** — trained on the other (train) districts, applied to the held-out one. This is the intended reading of "train-fold labels only" when the held-out district contributes none: the mask is a spatial *prior* on where wheat is, and a prior fit on other regions and applied to a new one is standard, not circular. The held-out district's C-15 labels are never seen.
3. **If a fold has no fully-train cell** (every cell mixes train and val/test bags, so no eligible C-15 labels), that fold's mask cannot be fit train-only → the fold is **not built** (logged, same disposition as an un-formable R5). Never fall back to an all-data fit.
4. Season is **not** additionally held out at mask-fit time. A coarse wheat/not-wheat phenology classifier trained on other districts' same-season labels does not encode the held-out season's *rust* state (what R3 protects), and excluding season too would empty most folds' training pools.

**Slice-1 provisional implementation.** Per-fold re-segmentation needs a per-fold GEE re-fetch of the feature store (16×), infeasible under the wheatrust-508121 quota. Slice-1 therefore keeps **one mask per `(district, season)`**, but retrains it **leave-one-district-out** (each district's composites segmented by a classifier trained on the other two Karnataka districts, all seasons) rather than within-district. This is **per-fold-exact for R2's held-out district and for R4** — the district whose parcels form the test set — which is the case that matters. It is *not* exact for R2/R4 *train*-district composites (their mask still sees the held-out district's labels), nor for R1/R3; that residual is a third-order geometry effect (C-15 wheat-mask labels never reach the model), recorded in `PROGRESS.md` T-119, and closed by the full per-fold re-segmentation in the CDSE/SNAP production build.

**Verification (amendment).** `mask_fold_id` on every parcel names the fold whose train pool produced it (for slice-1's LODO scheme, the excluded district); the leakage test is extended to assert the classifier for fold *k* saw no C-15 label from a fold-*k* val/test cell, and fails on a violating fixture; `PROGRESS.md` T-119 records the slice-1 residual and the production requirement.

---

## ADR-0007 — Thermal time (GDD since sowing) as the temporal axis

**Status:** Accepted · **Affects:** M06, M09, M13 · **Implements:** Lever L2

**Context.** Sowing dates in the Indo-Gangetic plains vary by four to six weeks across districts and years, and there is a strong west-to-east phenology gradient. Rust progression tracks crop growth stage and accumulated heat, not the Gregorian calendar. A model on a calendar axis compares a heading field in Punjab against a tillering field in eastern UP on the same date, and has to learn around that.

**Decision.** The temporal coordinate is

  τ(t) = Σ from sowing to t of max(0, min(T_mean, 30 °C) − 0 °C)

with `t_base = 0 °C` and `t_cap = 30 °C` for wheat. Every observation is re-indexed by τ. The analysis window is defined in τ (first node → late grain fill) so it covers the same physiological interval everywhere. Multi-scale attention windows are specified in **GDD-equivalents** corresponding to roughly 3, 7, and 14 days at typical late-Rabi temperatures.

Sowing date is estimated by fitting a double-logistic curve to the Sentinel-2 NDVI/EVI2 series, extracting green-up, and back-projecting via an emergence GDD requirement. An uncertainty in days is returned and carried forward.

**Alternatives rejected.**
- *Calendar days* — this is exactly what B6 does, and what L2 is testing against.
- *Days since sowing* — better than calendar, but ignores that a warm February advances the crop faster than a cool one. Retained in the feature store as `days_since_sowing` for inspection only, **never as a model input**.
- *Growth stage classification (Zadoks)* — would be ideal, but requires labels we do not have.

**Consequences.** Everything now depends on sowing-date estimation, which fails on cloud-gapped parcels — hence the fallback ladder in ADR-0025. τ is not comparable across crops, which is fine since this is wheat-only.

**Verification.** τ monotonic; `reindex_to_tau` preserves observation count exactly; analysis window covers the same physiological interval across districts (verified by comparing calendar spans); GDD tested against hand-computed sequences including base and cap clipping.

---

## ADR-0010 — Five-level ordinal severity scale from ICAR-IIWBR vocabulary

**Status:** Accepted · **Affects:** M02, M13 · **Implements:** Lever L4 (label side)

**Context.** ICAR-IIWBR newsletters report severity in varied forms across issues: descriptive terms, modified Cobb percentages with host-response letters, and occasionally free text. Collapsing all of this to rust/no-rust discards ordering information that the ordinal head (ADR-0011) can use.

**Decision.** A five-level ordinal scale: `0 ABSENT, 1 TRACE, 2 LOW, 3 MODERATE, 4 SEVERE`. Binary "moderate-or-above" is `severity_level >= 3`, used only at reporting time.

`SEVERITY_VOCAB` is an **explicit, versioned dictionary** from source vocabulary to level, documented and tested against ≥30 real newsletter strings. Modified Cobb percentage and host response are parsed and stored separately in addition to the mapped level. A parser confidence is recorded per record.

**An unmapped severity term raises. It never defaults to ABSENT.** Defaulting an unrecognized term to "no disease" would systematically manufacture false negatives.

**Alternatives rejected.**
- *Binary only* — discards the ordering; contradicts L4.
- *Continuous Cobb percentage regression* — not reported consistently enough across issues.
- *Fuzzy string matching to the vocabulary* — silently wrong on the cases that matter.

**Consequences.** The vocabulary must be extended as new phrasings are encountered, and each extension is a documented change. Levels 1 and 2 will be sparse; the primary claim is bounded to moderate-and-severe.

**Verification.** Parser tested against a table of ≥30 real strings; unmapped term raises.

**Vocabulary and mapping (T-013, `SEVERITY_VOCAB_VERSION = "1.0"`, `src/pact/groundtruth/severity.py`).** Filled in by T-013, as this ADR requires. Two source forms, both converging on the same 5-level scale:

- **Qualitative text** (`SEVERITY_VOCAB`): `nil → ABSENT`; `negligible, trace, very low → TRACE`; `low, mild, light → LOW`; `moderate → MODERATE`; `high, severe, very high, heavy → SEVERE`. A `"X to Y"` range (e.g. "moderate to high") takes the **more severe** of the two mapped terms — conservative under uncertainty, consistent with ADR-0012's "never under-report disease."
- **Modified-Cobb form** (percentage + optional host-response letter, e.g. `"40S"`, `"0.1 %"`, `"10S to 20S"`): classified via the standard **Coefficient of Infection** convention (Peterson, Campbell & Hannah 1948), `CI = cobb_pct × multiplier`, multiplier by host response `R=0.2, MR=0.4, MRMS=0.6, MS=0.8, S=1.0, HS=1.0` (no letter reported → multiplier 1.0, i.e. the plain unmodified percentage). Bins: `CI=0 → ABSENT`; `0<CI<5 → TRACE`; `5≤CI<20 → LOW`; `20≤CI<40 → MODERATE`; `CI≥40 → SEVERE` — chosen so the two source forms land on the same level for equivalent real severities. A two-endpoint range averages the percentages and takes the host-response letter of the larger endpoint.

No prior ADR or `08-OPEN-QUESTIONS.md` entry pinned the CI thresholds or multipliers; adopting the standard literature convention (cited above) rather than an arbitrary split was T-013's judgment call, recorded here per this ADR's own instruction rather than silently coded. Tested against 36 real strings drawn from the live newsletter corpus (`tests/unit/groundtruth/test_severity.py`), exceeding the 30-string floor and exercising all 5 levels.

---

## ADR-0012 — Matched negative sampling; absence of report is not absence of disease

**Status:** Accepted · **Affects:** M02 · **Gates:** SC4

**Context.** The choice of negatives determines the difficulty of the task, and it is the most common hidden source of inflated accuracy in this literature. If negatives come from different districts, different seasons, or different orbits than positives, the model learns geography or acquisition geometry and reports high accuracy for doing so.

**Decision.** Negatives are drawn under **strict matching**:

- Same season and same reporting window as the positive.
- Same district, or an adjacent district with similar agroclimatic classification.
- Estimated sowing window within ±10 days.
- Same Sentinel-1 relative orbit and pass direction where possible; where not possible, incidence angle is normalized and orbit is recorded as a covariate.
- **Explicitly reported "no rust observed" in the same or an adjacent newsletter issue.** Absence of a report is *not* evidence of absence of disease.

Where strictly matched negatives are insufficient, a second **relaxed** pool is built and **results are reported separately for both pools**, so the effect of matching on the headline number is visible.

A covariate balance report (contract C-03) is produced with standardized mean differences; |SMD| > 0.25 on any covariate is flagged.

**Alternatives rejected.**
- *All unreported field-dates as negatives* — the easiest way to manufacture a misleading number. Explicitly rejected.
- *Random negatives from other districts* — the model learns district, which SC2 would then expose.
- *Relaxed matching only* — inflates the headline; hence dual reporting.

**Consequences.** Fewer usable negatives, which tightens the Gate G1 label budget. The absolute accuracy number will be lower than an unmatched design would produce — and it will be real. **The reported number may be lower than published work that did not match. That is a feature of this study, not a deficiency, and must be stated in the paper.**

**Verification.** Balance report produced; SMD computed for every continuous covariate; SC4 (metadata-only) scoring above chance means the matching failed and the design must be fixed.

---

## ADR-0013 — Peer and self reference normalization with healthy-quantile reference

**Status:** Accepted · **Affects:** M10 · **Implements:** Lever L5

**Context.** Absolute backscatter and reflectance vary with atmosphere, calibration drift, weather, and phenological stage — none of which is disease. Comparing a parcel against its matched neighbours cancels all of these at once, because the neighbours experience them equally. It is the cheapest confound removal available.

**Decision.** Two residual views, both computed **per fold** with an explicit train mask:

1. **Peer reference.** For parcel *p* at thermal time τ, take the k=30 nearest parcels within 10 km whose estimated sowing date is within ±10 days. Compute the residual against the **75th-percentile-healthiest peers by NDVI**, not the median.
2. **Self reference.** Fit the parcel's own trajectory over the early, pre-symptomatic part of the window; the residual is the deviation of later observations from the extrapolated healthy trajectory.

**Absolute features are always retained alongside residuals.**

**The contamination problem, and why the quantile.** If rust is widespread across the whole neighbourhood, the peer *median* is itself diseased, the residual collapses toward zero, and the model goes blind exactly during a regional epidemic — the case that matters most. Three mandatory mitigations: (a) healthy-quantile reference rather than median; (b) absolute features always retained so an absolute channel remains; (c) results reported separately for high- and low-prevalence bags, since this failure mode is prevalence-dependent by construction.

**Alternatives rejected.**
- *Median reference* — the contamination failure above. Kept as an ablation option only.
- *Global normalization* — cancels calibration but not phenology or weather.
- *No referencing* — this is ablation A5.

**Consequences.** Neighbourhood construction is the subtlest leakage risk in the project: a test parcel's features computed from training-fold parcels is real leakage that no metric would reveal. Guarded by a required `train_mask` argument and asserted in `tests/test_leakage.py`.

**Verification.** Residual zero when a parcel equals its reference; healthy-quantile degrades more gracefully than median on a synthetic high-prevalence scenario; neighbourhood leakage test fails on a violating fixture.

---

## ADR-0025 — Phenology fallback ladder, and the fusion-vs-SAR-only config flag

**Status:** Accepted · **Affects:** M09, M13 · **Relates to:** Open question Q1

**Context, part 1 — fallbacks.** ADR-0007 makes everything depend on sowing-date estimation from optical phenology. Cloud-gapped parcels cannot be fitted. Silently accepting a bad fit is worse than admitting we do not know.

**Decision, part 1.** A three-step ladder:
1. **Optical fit** — double-logistic on Sentinel-2 NDVI/EVI2, subject to a fit-quality gate (R², parameter plausibility). Bad fits are rejected, not accepted.
   - **Amendment (2026-09-06, T-114).** "Parameter plausibility" includes the *back-projected sowing date* falling within `cfg.phenology.sowing_window` (Rabi window, default `10-01`…`01-31`, tunable; lenient alternative end `02-07`). The shape gate (`m_s>0, m_a>0, s<a, va>0`, R²) does not constrain the calendar date the fit implies; on the T-113 pilot 6.5% of optical fits were structurally valid but implied a Feb–Apr sowing date and were wrongly recorded as CLEAN. Both `anchor_with_fallback` (routes an implausible-date fit to the next rung) and `district_modal_sowing` (drops it from the modal pool) apply the check. Bounds set from the pilot's real optical-fit date distribution — see `PROGRESS.md` T-114.
2. **SAR fit** — VH backscatter rises with canopy development; fit phenology from the SAR series.
3. **District modal sowing** — the district-season modal sowing date, with an uncertainty flag.

`anchor_method` and `anchor_quality` are recorded per parcel. `quality_flag` is **fed to the model as an input feature**, so the model can learn to distrust fallback-anchored parcels. Fallback-anchored parcels are **reported separately in results and never pooled silently**. If the fallback rate exceeds 40% in a district-season, that district-season is excluded and the exclusion is recorded.

**Context, part 2 — the mentor directive.** The v3 proposal contains an unresolved contradiction: parts of it describe Sentinel-2 as a model input (fusion), and parts commit to SAR-only with Sentinel-2 used solely for validation. Both cannot be true, and the achievable accuracy ceiling differs substantially between them.

**Decision, part 2.** This is **a config flag, not a code fork.** `cfg.model.modalities` ∈ `{["sar","opt","met"], ["sar","met"]}`. Configuration B8 (PACT SAR-only) is a first-class member of the experimental matrix, so a SAR-only directive is a **supported fallback rather than a restart**.

**Default while unresolved:** fusion permitted (`["sar","opt","met"]`). Recorded as a default, not an assumption.

Note that under a strict SAR-only reading, Sentinel-2 use for **crop masking and phenology anchoring** would also need confirmation, since those are arguably "inputs". If that stricter reading is confirmed, masking falls back to a public crop map and anchoring falls back to steps 2–3 of the ladder above. This is why the ladder exists independent of the directive.

**Consequences.** Under SAR-only the primary signal channel is removed, the accuracy ceiling drops materially, and the appropriate primary claim becomes *"how far can SAR-only get, and where exactly does it fail relative to fusion?"* — a legitimate detection-limits study, but a different paper. The experimental matrix supports either outcome without rework.

**Verification.** Both modality configurations run end to end; fallback ladder triggers in the correct order on constructed cases; `quality_flag` reaches the feature table and the model input.

**Amendment (2026-09-11, T-119 / Gate G4) — the district-modal rung is train-pool-restricted per fold.** The G4 re-evaluation found the modal rung (step 3) is computed once, globally: `05._anchor_stage` takes the per-`(district, season)` mode over *every* CLEAN/PARTIAL direct fit in that cell — train, val and test parcels of every future fold pooled — and that value is carried unchanged into all 16 folds. Where a district spans train and test (R1, R3) a train parcel that fell to the modal rung got a sowing date influenced by test-parcel fits, and that date feeds the ±10-day peer-neighbour eligibility. This amendment restricts it, scoped to *provably train-only*.

**Rule.**
1. `district_modal_sowing` gains a `train_parcel_ids` argument. The modal for `(D, S)` is the mode of plausible (`sowing_date_plausible`), non-fallback `sowing_date_est` among **the fold's train-fold parcels** in that cell — never val/test parcels. Direct (optical/SAR) fits are within-parcel and so individually fold-independent; the only contamination was *which* parcels' fits enter the mode, and this fixes that.
2. **Held-out `(D, S)` cell with zero eligible train parcels** (R2/R4 held-out district; a sparse cell): fall back to the mode of plausible direct-fit sowing dates across **all the fold's train parcels in the same season *S*, any district**. Season is agronomically load-bearing for Rabi sowing (a ~6-week national window); district is the dispensable axis when the district itself is unavailable. This is a train-only prior applied to a held-out region — not circular.
3. **No eligible train direct fits in season *S* at all**: the parcel is left **unanchored** — `sowing_date_est = NaT`, `anchor_method = "unanchored"`, `quality_flag` records it, the bag instance is dropped downstream if it stays unanchored. Never a fabricated district default (R7).
4. The step-1 plausibility gate and the "no modal-of-modal" exclusion (T-114 amendment) are unchanged and apply to the train pool before the mode is taken.

**Where it runs.** Per fold, inside `splits.build` — it needs only `sowing_date_est` + `anchor_method` already on the parcel frame and the fold's `train_parcel_ids`; no re-fetch, no re-fit of the direct rungs. Cheap enough to do for real on slice-1 now (unlike the mask). The `05` global modal stays as the *pre-fold* provisional anchor that feeds `04`'s district-modal-plausibility gate; `splits.build` overrides it per fold for every parcel whose `anchor_method == "district_modal"`.

**Verification (amendment).** A leakage test asserts the fold-*k* modal for a cell is unchanged when a val/test parcel's direct fit changes and *does* move when a train parcel's does (same shape as the `fit_normalizer` train-restriction test); the empty-cell season fallback and the fully-empty-season `NaT` path each have a fixture; `PROGRESS.md` T-119 records the re-close of G4 criterion 8.
