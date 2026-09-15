# 03 — Phases and Gates

Ten phases, nine gates, sixteen weeks. Phases overlap where dependencies allow; the critical path runs through **data acquisition**, which starts in P0 and runs in the background for weeks.

A phase ends only when its gate has been **explicitly evaluated and recorded** in `PROGRESS.md` with actual numbers. A failed gate is not a reason to proceed anyway — each has a documented fallback.

---

## Overview

| Phase | Name | Weeks | Modules | Gate |
|---|---|---|---|---|
| **P0** | Foundation | 1 | M01 | G0 — Skeleton |
| **P1** | Ground truth | 1–3 | M02 | **G1 — Label budget (CRITICAL)** |
| **P2** | Acquisition & preprocessing | 2–6 | M03–M07 | G2 — Analysis-ready data |
| **P3** | Feature store, phenology, references | 5–8 | M08–M10 | G3 — Anchoring validated |
| **P4** | Datasets & splits | 7–9 | M11, M12 | **G4 — Leakage audit (CRITICAL)** |
| **P5** | Baselines & benchmark | 8–10 | M13, M15 | **G5 — B6 locked (CRITICAL)** |
| **P6** | Pretraining | 9–11 | M14 | G6 — Transfer confirmed |
| **P7** | PACT training | 10–13 | M13, M14 | G7 — PACT reaches B6's ceiling on fewer labels (validation, R2/R3; ADR-0032) |
| **P8** | Ablations & audit | 12–15 | M16 | **G8 — Shortcut audit (CRITICAL)** |
| **P9** | Statistics, inference, reporting | 14–16 | M15, M17, M18 | G9 — Reproduction |

Critical gates are those whose failure changes the project's claim rather than just its schedule.

---

## P0 — Foundation

**Weeks 1. Modules: M01.**

**Goal.** A repository that can hold the project: config, paths, logging, seeds, caching, manifests, test harness, CI. Plus resolve the blocking mentor question and start data acquisition running in the background.

**Entry.** None.

**Work.** Repo scaffolding per `01-ARCHITECTURE.md` §4; `pyproject.toml` + `uv.lock`; pre-commit (ruff, mypy); `core` module complete; test harness with synthetic fixture generator; CI running tests + lint + import-rule check; CDSE account and credentials; **obtain mentor clarification on the fusion-vs-SAR-only directive (`08-OPEN-QUESTIONS.md` Q1)**.

**Gate G0 — Skeleton**
- [ ] Repo structure matches `01-ARCHITECTURE.md` exactly; no undeclared files
- [ ] `uv sync` reproduces the environment from a clean checkout
- [ ] Test suite runs (may be near-empty) and CI is green
- [ ] `test_import_rules.py` passes — dependency direction enforced
- [ ] Config loads, hashes stably, and resolves all paths
- [ ] Seeds produce identical output across two runs
- [ ] CDSE credentials verified with a live test query
- [ ] Q1 answered, or the default (fusion permitted) recorded and proceeding

**Fallback if G0 fails.** None needed — G0 failing means P0 isn't finished. Do not proceed.

---

## P1 — Ground truth

**Weeks 1–3. Modules: M02.** *Runs in parallel with P2 acquisition.*

**Goal.** The structured surveillance dataset. This phase determines whether the project's primary claim is achievable at all.

**Entry.** G0 passed. Newsletter PDFs collected.

**Work.** Collect all retrievable ICAR-IIWBR newsletters 2018–2026; build the extractor; define and version `SEVERITY_VOCAB`; parse modified-Cobb notation; geocode survey units against a fixed boundary vintage; cross-check against RustTracker; build matched and relaxed negative pools; construct bags; **begin collecting non-rust stress labels** (KVK / state bulletins) — this cannot be retrofitted later; produce the label budget report.

**Gate G1 — Label budget (CRITICAL)**
- [ ] **≥300 usable bags total**
- [ ] **≥80 bags in the moderate-or-severe class**
- [ ] Matched negative pool ≥ positive count, with a covariate balance report (sowing window, orbit, district, season)
- [ ] Every record has geocode precision recorded
- [ ] Severity mapping documented; zero unmapped terms silently defaulted
- [ ] RustTracker agreement rate computed and reported
- [ ] Non-rust stress label availability assessed and recorded (feeds the §10.3 decision)
- [ ] Minimum detectable effect computed for the actual bag count

**Fallback if G1 fails.** Invoke the ladder from `00-PROJECT-BRIEF.md` §9, in order: **A** broaden geography → **B** reframe to a label-efficiency claim → **C** make the ablation study the primary result. Record which was invoked, the triggering numbers, and the revised primary claim.

---

## P2 — Acquisition and preprocessing

**Weeks 2–6. Modules: M03, M04, M05, M06, M07.**

**Goal.** Analysis-ready SAR, optical, meteorological rasters and parcel geometry.

**Entry.** G0 passed. (Does not wait on G1 — acquisition is the critical path and starts immediately.)

**Work.** STAC search and inventory; revisit statistics per district-season and constellation-regime classification; bulk download; full S1 chain (orbit → thermal noise → border noise → calibration → terrain flattening → geocoding → dB → angle normalization); S2 masking and index computation; ERA5-Land ingest with dewpoint→RH conversion, GDD and conducive-hours; seasonal composites **for masking and segmentation only**; wheat mask classifier (fold-aware) and parcel segmentation with geometry QC.

**Gate G2 — Analysis-ready data**
- [ ] Scene inventory complete for all target districts × seasons; coverage gaps documented
- [ ] Revisit report produced; constellation regime labelled per season; gaps quantified
- [ ] SAR chain deterministic and validated; γ⁰ in a physically plausible range
- [ ] Layover/shadow masks produced for the hills subset
- [ ] Optical masking validated; every index unit-tested against hand computation
- [ ] Meteorological features validated; GDD and conducive-hours tested
- [ ] Wheat mask accuracy reported per district-season (this is a paper metric)
- [ ] Parcel set produced; geometry QC report; count of filtered parcels recorded
- [ ] Quarantine directory reviewed; every reason code understood, none unexplained
- [ ] **Mask classifier refit-per-fold path implemented and tested** (not just refit-once)

**Fallback if G2 fails.** If a district's coverage is inadequate, substitute another district with documented outbreak history rather than accepting sparse coverage. If SAR preprocessing throughput is the blocker, use GEE-preprocessed S1 for a prototype subset while the full SNAP chain continues — **and record clearly that any result from the prototype subset is provisional**.

---

## P3 — Feature store, phenology, references

**Weeks 5–8. Modules: M08, M09, M10.**

**Goal.** The parcel observation table, the thermal-time axis, and the reference residuals. This phase implements levers **L2** and **L5**.

**Entry.** G2 passed (may start on a district subset).

**Work.** Zonal statistics including std and inter-percentile range as features; frozen schema and validation; Hive-partitioned Parquet writer/reader; double-logistic curve fitting; sowing and heading estimation with uncertainty; thermal-time axis and reindexing; the fallback ladder (SAR phenology → district modal sowing) with quality flags; peer neighbourhood construction with an explicit train mask; healthy-quantile peer reference; self reference from early trajectory; prevalence stratification.

**Gate G3 — Anchoring validated**
- [ ] Feature store validates against contract C-05 for every partition
- [ ] Column counts correct: 14 SAR, 28 optical, 9 meteorological
- [ ] Phenology fits succeed on ≥80% of parcels without fallback; fallback rate reported per district-season
- [ ] Sowing-date estimates validated against any available reference (district agriculture records, literature ranges)
- [ ] Thermal-time axis monotonic; analysis window covers the same physiological interval across districts
- [ ] Quality flags propagate to the feature table and are non-trivially distributed
- [ ] Peer neighbourhoods respect the train mask (leakage test passes)
- [ ] Healthy-quantile reference validated against median on a synthetic high-prevalence case
- [ ] Absolute features retained alongside residuals (asserted in the schema)

**Fallback if G3 fails.** If the fallback rate exceeds 40% in a district-season, exclude that district-season and record the exclusion. If sowing estimates are implausible, widen the fallback to district modal sowing for the whole district and mark the entire district as fallback-anchored — do not silently accept bad anchors.

---

## P4 — Datasets and splits

**Weeks 7–9. Modules: M11, M12.**

**Goal.** Bags, tokens, augmentation, and the five split regimes with leakage controls. Implements **L1** at the data level.

**Entry.** G1 and G3 passed.

**Work.** `BagDataset`; tokenization with availability masking and **no interpolation anywhere**; SAR-appropriate augmentation; ragged-bag collation; all five split regimes; grouping of overlapping windows; every `assert_*` leakage guard; the full leakage audit routine.

**Gate G4 — Leakage audit (CRITICAL)**
- [ ] All five split regimes generate deterministically under a fixed seed
- [ ] R4 test folds share no district and no season with their train folds
- [ ] R5 train and test regions are fully disjoint
- [ ] No parcel appears in two folds; no group is split across folds
- [ ] `tests/test_leakage.py` passes in full, and **every guard fails on its deliberately violating fixture** (a guard that never fails is not a guard)
- [ ] Tokenization asserts token count equals real acquisition count — no fabricated observations
- [ ] Augmentation is a verified no-op at eval time
- [ ] Fold-aware recomputation demonstrated end-to-end: mask, phenology, references, and normalization all refit per fold
- [ ] Leakage audit report produced for one full fold of each regime

**Fallback if G4 fails.** None. **Do not proceed.** Every result after this point is worthless if a leak exists. Fix the leak.

---

## P5 — Baselines and benchmark

**Weeks 8–10. Modules: M13 (partial), M15.**

**Goal.** All baselines including the B6 benchmark, evaluated and **locked**, before PACT exists.

**Entry.** G4 passed (2026-09-11, PASS WITH CAVEAT — `phase-4-gate-reeval`; T-119 build + T-120
criterion-8 re-close, same day). Two prerequisites were carried forward from G4; both are now
resolved to the operator's explicit satisfaction and **P5 is formally entered as of 2026-09-15**:

1. **CDSE/SNAP production feature store (optical path).** Built and validated end-to-end on a real
   subset (2 real CDSE-downloaded, checksum-verified, calibrated Ambala/2023 Sentinel-2 scenes → 6958
   real C-05 rows, `assert_valid` PASS, written to and read back from the real store — 3 real bugs
   found and fixed in the process: interim-GeoTIFF tiling, a `valid_pixel_frac` float-overshoot clip,
   and a hardcoded `quality_flag`). **Not yet run at the full 19-district × 8-season `region=primary`
   scale** — real, just-measured throughput (~10–13 min/scene calibration, ~27 min/scene zonal stats)
   puts a full-footprint run on the order of weeks of continuous compute, so scaling is deliberately
   deferred, not attempted blind. SAR and `met` modality ingestion through this same CDSE-native path
   are also not yet built. See `PROGRESS.md` "CDSE-native optical C-05 ingestion — small-subset
   validation" for the real numbers.
2. **A genuine per-`(regime, fold)` wheat-mask refit — accepted open (OBS-034), not fixed before entry.**
   District-modal sowing is **done** (T-120, ADR-0025 2nd amendment: `train_parcel_ids` + region-bounded
   fallback, live-verified on the real 16-fold run). The mask itself is per-fold-exact only for R2/R4's
   held-out (test) district — **not** for R1/R3 folds or a train-district composite under R2/R4, which
   still see the held-out district's C-15 labels — because the general refit needs the CDSE/SNAP store
   at full production scale (item 1, above), which is itself deferred. **Operator decision (2026-09-15):**
   document this precisely and enter P5 with it open, same forward-visibility class as the Ambala/2024
   anchor-fallback exclusion. Every R1/R3 headline result, and every R2/R4 result's train-side
   contribution, must carry this caveat — `06-EXPERIMENT-PROTOCOL.md` §11 amended (2026-09-15) to make
   this a mandatory stratified-reporting split, not a one-off footnote. See `PROGRESS.md` OBS-034 and
   "G4 re-evaluation" → "Fold-forward".

The zonal-stats/calibration throughput numbers above are logged as a separately-scoped future
optimization (vectorize `zonal_stats`, batch reads instead of one `rasterio` window per parcel per
stat call) — not started, not blocking P5 entry.

**(Correction, 2026-09-12.)** A third item — "a real R5 hard-transfer region set so all five regimes
form" — was listed here until this date but is not actually a P5 blocker: `06-EXPERIMENT-PROTOCOL.md`
§1 (re-instated 2026-09-07, ADR-0032) already states R4/R5 are exploratory and "reported with wide CIs
where their fold cells are non-empty over the realized footprint, **omitted with a recorded reason
where they are not**" — the zero-fold-cells case is explicitly anticipated and permitted by the frozen
protocol, not a gate failure. G5's "B1–B6 ... across R1–R5" criterion below is read consistently with
this: *attempted* for all five regimes, R4/R5 reported-or-omitted-with-reason per the protocol's own
terms. Removing this item is a doc correction, not a protocol change (R8/R10 — no primary metric,
split definition, or threshold moved).

**Work.** B1 NDVI threshold; B2 REDSI threshold; B3 XGBoost on temporal aggregates; B4 1D-CNN; B5 LSTM/GRU; **B6 RustMAE-class re-implementation** with fixed-grid resampling, calendar positional encoding, hard label broadcast, binary head, vanilla MAE, 3/7/14 calendar-day windows; the full metrics and statistics module; run every baseline across all five regimes × ≥5 seeds.

**Why this ordering.** Building the benchmark *before* the proposed model removes the unconscious incentive to under-invest in the comparator. This is a bias control, not scheduling convenience. See ADR-0019.

**Gate G5 — Benchmark locked (CRITICAL)**
- [ ] B1–B6 implemented and evaluated across R1–R5 × ≥5 seeds
- [ ] B6's hyperparameter search budget executed in full (same trial count PACT will get)
- [ ] B6 parameter count recorded; will be matched by PACT within ±15%
- [ ] Every ambiguity in the published RustMAE description documented, with the resolution chosen **in B6's favour**
- [ ] Results committed and **tagged `benchmark-locked`**; this tag is the reference point for every later comparison
- [ ] Metric registry frozen; `docs/06-EXPERIMENT-PROTOCOL.md` pre-registration checklist complete and committed
- [ ] Minimum detectable effect recorded for the actual test-fold sizes
- [ ] **(Amendment 2026-09-07)** The production feature store used to lock B1–B6 numbers is built from real CDSE + SNAP-preprocessed Sentinel-1/2 (not the GEE pilot store); OBS-029 (descending-orbit terrain flattening) is resolved, or the study is explicitly restricted to ascending passes with that restriction recorded. *Rationale: the G4-evidence rerun was permitted to use the GEE pilot store (P4 carried-forward constraint #2, amended) because leakage-audit criteria do not depend on the SAR source; this criterion moves the CDSE/SNAP requirement here so no baseline is locked on provisional features.*

**Fallback if G5 fails.** If B6 cannot be faithfully re-implemented from the published description, document precisely what is unspecified, implement the most favourable reasonable interpretation, and state the limitation prominently. Do not substitute a weaker architecture and call it the benchmark.

---

## P6 — Pretraining

**Weeks 9–11. Modules: M14.**

**Goal.** Stage 0 structured cross-modal MAE. Implements **L6**.

**Entry.** G4 passed. (Can overlap P5.)

**Work.** Assemble the unlabelled corpus (target ≥10⁵ parcel-seasons, no labels involved); implement the four masking strategies; masked reconstruction, cross-modal translation, and contrastive objectives; run pretraining; linear-probe evaluation.

**Gate G6 — Transfer confirmed**
- [ ] Unlabelled corpus ≥10⁵ parcel-seasons, restricted per fold
- [ ] All four masking strategies produce their target rates within tolerance
- [ ] Pretraining converges; reconstruction and translation losses tracked
- [ ] **Linear probe on a held-out validation fold beats the from-scratch fine-tuned model by a non-trivial margin**
- [ ] Cross-modal translation qualitatively sane (SAR→optical predictions correlate with truth)

**Fallback if G6 fails.** Drop L6, report the negative pretraining result explicitly, and proceed with L1–L5 — none of which depend on pretraining. This is a genuine finding worth a paragraph, not a setback to hide.

---

## P7 — PACT training

**Weeks 10–13. Modules: M13, M14.**

**Goal.** The full model, trained and validated. Implements **L1, L2, L3, L4**.

**Entry.** G5 and G6 passed (or G6's fallback invoked).

**Work.** PACT encoder: thermal-time embedding, continuous-time attention bias, multi-scale grouping in GDD-equivalents, intra-modal then cross-modal blocks, modality dropout; gated-attention MIL; CORN ordinal head; auxiliary instance, forecast, and reconstruction heads; composite loss; Stage 1 fine-tuning with layerwise LR decay and EMA; Stage 2 mean-teacher refinement with domain-restricted pseudo-labels; hyperparameter search under the **budget matched exactly to B6's**.

**Gate G7 — PACT reaches B6's ceiling on fewer labels, on validation**
*(Amended 2026-09-07, ADR-0032 / fallback B re-instated: the gate condition is label efficiency on validation folds under R2/R3, not head-to-head superiority. The ADR-0031 ablation-primary wording is reverted.)*
- [ ] PACT trains stably across all folds and ≥5 seeds
- [ ] Parameter count within ±15% of B6
- [ ] Tuning budget identical to B6's; recorded
- [ ] **On validation folds, under R2 and under R3: PACT at some tested label fraction < 100% is non-inferior (2 pts) to B6's 100%-label balanced accuracy** — or the full label-efficiency curve is reported with its MDE (validation only — test folds remain unopened)
- [ ] Instance attention is non-uniform and spatially coherent
- [ ] CORN head output verified rank-monotonic
- [ ] No test-fold result has been observed

**Fallback if G7 fails.** If no fraction reaches non-inferiority on validation, report the curves and pivot the substantive contribution to the ablation matrix (P8) — diagnose there, never by adding un-preregistered architecture to chase a number.

---

## P8 — Ablations and audit

**Weeks 12–15. Modules: M16.**

**Goal.** Attribute the gain, and prove it isn't a shortcut.

**Entry.** G7 evaluated (pass or fail — the ablations run either way).

**Work.** Leave-one-out ablations A1–A11; additive sequence B6 → +L1 → +L2 → +L3 → +L4 → +L5 → +L6 → B9; interaction term; the revisit-decimation study (observed-regime split and controlled decimation, PACT vs B6 degradation slopes); shortcut baselines SC1–SC4; attention diagnostics; prevalence-stratified and matched-vs-relaxed-negative reporting.

**Gate G8 — Shortcut audit (CRITICAL)**
- [ ] All 11 leave-one-out ablations complete, ≥5 seeds each
- [ ] Additive sequence complete; interaction term computed and reported
- [ ] Decimation study complete; degradation slopes with CIs for PACT and B6
- [ ] **SC1 (weather-only) does not reach PACT − 3 points.** If it does, the remote-sensing contribution is unsupported and must be reported as the headline finding
- [ ] **SC2, SC3, SC4 all substantially below PACT.** SC4 (metadata-only) scoring non-trivially means the sampling design is broken — stop and fix it
- [ ] Attention diagnostics: attention concentrates in the epidemic τ-window and on red-edge / heterogeneity features. If it concentrates on metadata or early-season observations, that is shortcut evidence the metrics missed
- [ ] Results reported separately for matched vs. relaxed negative pools
- [ ] Results reported separately for high- vs. low-prevalence bags, and for fallback-anchored parcels

**Fallback if G8 fails.** The audit result **becomes the paper's main finding**. A rigorous demonstration that a published-architecture-class model on this data is substantially learning weather or geography rather than crop signal is a genuine and useful contribution. Report it as such.

---

## P9 — Statistics, inference, reporting

**Weeks 14–16. Modules: M15, M17, M18.**

**Goal.** Significance testing, risk maps, and every manuscript artifact.

**Entry.** G8 passed or fallback invoked.

**Work.** McNemar on pooled paired decisions; paired bootstrap over spatial blocks; DeLong for AUC; Holm–Bonferroni across the ablation family; minimum detectable effect for every test; calibration and reliability diagrams; threshold sweeps; risk map generation with MC-dropout uncertainty and reliability masking; every table and figure generated from results files; provenance appendix; limitations section.

**Gate G9 — Reproduction**
- [ ] Every pre-registered test executed with correction applied
- [ ] **Every reported number traceable to a results file** — nothing transcribed by hand
- [ ] Minimum detectable effect reported alongside every significance test; non-significant results at low power labelled "underpowered", never "no difference"
- [ ] Risk maps export with uncertainty and reliability mask; export raises without them
- [ ] `scripts/reproduce_all.sh` runs end to end from a clean checkout
- [ ] Provenance appendix contains config hash, data hash, commit, and seeds for every run
- [ ] Limitations section covers: severity floor, stress non-specificity, label granularity, revisit heterogeneity, fallback-anchored parcels, peer contamination, and any case where PACT did not beat B6

---

## Gate summary

| Gate | Phase | Criticality | Failure consequence |
|---|---|---|---|
| G0 | P0 | Normal | Finish P0 |
| **G1** | P1 | **Critical** | Invoke fallback ladder; primary claim may change |
| G2 | P2 | Normal | Substitute districts or use prototype subset (marked provisional) |
| G3 | P3 | Normal | Exclude district-seasons; widen fallback anchoring |
| **G4** | P4 | **Critical** | **Do not proceed. Fix the leak.** |
| **G5** | P5 | **Critical** | Document B6 ambiguities; never substitute a weaker benchmark |
| G6 | P6 | Normal | Drop L6, report negative pretraining result |
| G7 | P7 | Normal | Diagnose via ablations; do not add un-preregistered components |
| **G8** | P8 | **Critical** | Audit result becomes the paper's main finding |
| G9 | P9 | Normal | Not done until it reproduces |
