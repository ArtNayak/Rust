# Experiment ADRs

---

## ADR-0018 — Five split regimes with seven enforced leakage controls

**Status:** Accepted · **Affects:** M07, M09, M10, M12, M14

**Context.** Published comparable work reports accuracy dropping from 89.7% on same-year data to 72.7% under a cross-spatiotemporal test — a **17-point gap** that a same-season evaluation would never surface. A random split on this data would produce an impressive and meaningless number.

Separately, several of this pipeline's steps are *fitted statistics that feel like preprocessing*: the wheat mask classifier, phenology calibration, peer neighbourhoods, feature normalization. Fitting any of them once on all data is leakage, and it is the kind nobody notices because it does not look like modelling.

**Decision.** Five regimes, 5 folds each, deterministic from `seed=42`, definitions written to disk and hashed before any training:

| ID | Construction | Role |
|---|---|---|
| R1 | Stratified random over bags | **Leakage demonstration only** — reported to quantify inflation, never as a headline |
| R2 | GroupKFold by district | Spatial generalization |
| R3 | Leave-one-season-out | Temporal generalization |
| **R4** | **Unseen district × unseen season** | **HEADLINE** |
| R5 | Train plains → test hills / brown-rust belt | Deployment-difficulty upper bound |

**Seven leakage controls, all mandatory, all with a failing-fixture test:**

1. No parcel in more than one fold.
2. Overlapping windows from one parcel-season share a `group_id` and never split across folds.
3. **Peer-reference neighbourhoods restricted to train-fold parcels.** (The subtlest one — a test parcel's features computed from training parcels is real leakage that no metric reveals.)
4. Wheat-mask classifier refit per fold on train-fold labels only.
5. Phenology fits use only within-parcel information, or within-fold calibration.
6. Feature normalization statistics computed on the train fold only.
7. Pseudo-labels restricted to districts and seasons present in the train fold.

**On R1.** It is run deliberately, and reported **only** as a leakage demonstration — the R1 − R4 generalization gap is itself a headline result. Reporting R1 as performance would be the exact error the literature review criticizes.

**On R5.** The hills are held out entirely rather than mixed into training, because they are the hardest transfer case: different terrain, terrain-induced SAR geometry effects, different parcel sizes, different varieties. Performance there is a meaningful upper bound on deployment difficulty.

**Alternatives rejected.**
- *Random split only* — the error this project exists partly to demonstrate.
- *Spatial blocking only* — misses temporal drift across seasons and constellation regimes.
- *Nested CV* — statistically cleaner but computationally prohibitive at 280 runs.

**Consequences.** Fold-aware recomputation multiplies preprocessing cost by 5. Accepted — Gate G4 is critical and non-negotiable: **if the leakage audit fails, do not proceed.** Every result after that point would be worthless.

**Verification.** `tests/test_leakage.py` — every guard fails on its own deliberately violating fixture. A guard that never fails is not a guard.

---

## ADR-0019 — Benchmark re-implementation, built first, tuned equally

**Status:** Accepted · **Affects:** M13, M16 · **Gates:** G5

**Context.** The user's objective is to beat the closest published work. That work — RustMAE — reports 87.23% accuracy and 0.924 AUC on 1,847 samples from Shaanxi, Gansu, and Henan (2019–2024), for **14-day-ahead spread forecasting**.

Three facts make the published number unusable as a target:

1. **Different task.** RustMAE forecasts; PACT detects. Accuracy on a forecasting task and accuracy on a detection task are not comparable.
2. **Different dataset.** Class balance, label granularity, severity distribution, sampling density, and control selection all differ, and each moves reported accuracy by more than the architectural differences being tested.
3. Therefore a table placing "87.23%" next to a PACT number would be misleading, and a reviewer would say so.

**Decision.**

1. **Only a re-implementation is a valid comparator.** `BenchmarkB6` is a RustMAE-class architecture trained on *our* data, splits, seeds, and preprocessing. The published number never appears in a head-to-head table; it appears in the literature review with its task and dataset stated.

2. **B6 is deliberately built with the design choices it is meant to represent:** fixed-grid temporal resampling with linear gap-fill, calendar-day positional encoding, hard label broadcast with mean pooling, binary classification head, vanilla random-patch MAE pretraining, multi-scale attention over 3/7/14 **calendar**-day windows. **These are not bugs and are never "improved".**

3. **B6 is built and locked before PACT exists.** Phase 5 completes and its results are tagged `benchmark-locked` before Phase 7 begins. If PACT is built first, there is an unavoidable unconscious incentive to under-invest in the comparator. Locking B6's number first removes that incentive.

4. **Fairness protocol, binding:**
   - Identical data, parcels, folds, seeds.
   - **Identical hyperparameter search budget** — same trial count, same algorithm, same search-space dimensionality. A benchmark tuned less than the proposed model is not a benchmark.
   - Parameter counts within ±15%.
   - Every ambiguity in the published description documented, with the resolution chosen **in B6's favour**.
   - Identical evaluation code path, EMA usage, and threshold-selection procedure.

**Alternatives rejected.**
- *Compare against the published number* — invalid, and the central error to avoid.
- *Compare against a weaker generic baseline* — a straw man.
- *Build PACT first, then a benchmark* — bias hazard.

**Consequences.** Significant extra work implementing a model we expect to beat. That work *is* the scientific contribution — without it there is no claim, only a number.

**Verification.** Parameter count within ±15%; tuning budget recorded and equal; ambiguity resolutions documented; results tagged before PACT training begins.

---

## ADR-0020 — Balanced accuracy primary; bare accuracy never a headline

**Status:** Accepted · **Affects:** M15

**Context.** Moderate-and-severe positives will be a small minority of bags. A model predicting "no rust" for everything would score high on bare accuracy. Aggregate accuracy masks minority-class failure, and in disease detection the minority class is the case that matters.

**Decision.** **Balanced accuracy is the primary metric.** Reported alongside it for every model × regime: macro-F1, PR-AUC, ROC-AUC, MCC, per-severity recall and precision (0–4), ECE, confusion matrix, FP/FN counts, and the R1 − R4 generalization gap as a headline number in its own right.

**PR-AUC is preferred over ROC-AUC** under imbalance; ROC-AUC is reported too, for comparability with published work.

Only metrics in `METRIC_REGISTRY` may be reported — requesting anything else raises. Bare accuracy may appear in an appendix table for comparability, labelled as such, and never as a headline.

**Alternatives rejected.**
- *Accuracy* — meaningless at this imbalance.
- *F1 on the positive class alone* — threshold-dependent and ignores the negative class.
- *AUC alone* — threshold-free, but hides operating-point behaviour, which is what a risk map actually needs.

**Consequences.** The headline numbers will look lower than much published work. That is correct and must be stated: matched controls (ADR-0012) and blocked validation (ADR-0018) both make the task genuinely harder.

**Verification.** Each metric tested against hand-computed small cases; balanced accuracy handles a fully-absent class; unregistered metric requests raise.

---

## ADR-0021 — Pre-registration, block-level paired bootstrap, mandatory MDE reporting

**Status:** Accepted · **Affects:** M15, M16 · **Gates:** G5

**Context.** With a few hundred test bags, a 5-point accuracy difference is well within the range chance can produce. A project claiming an accuracy improvement without a power analysis is not making a scientific claim. And with 11 ablations plus 4 shortcut baselines, reporting the significant ones is p-hacking.

**Decision.**

1. **Pre-registration.** `06-EXPERIMENT-PROTOCOL.md` is frozen at Gate G5 (`benchmark-locked`). Primary metric, split definitions, success threshold, seed count, statistical tests, and the correction family are all fixed before any model result is observed. Later changes are dated amendments in §12, never in-place edits.

2. **Paired bootstrap resamples spatial blocks, not bags.** Bag-level resampling inflates significance under spatial autocorrelation — adjacent parcels in one district are not independent samples. The API takes `blocks` explicitly and **has no bag-level fallback**. `block_id` is a required column of the predictions contract (C-12) so this cannot be quietly bypassed.

3. **McNemar on pooled paired decisions across folds**, not per fold, for power.

4. **≥5 seeds.** Results are mean ± sd. `aggregate_seeds` **raises below 5 seeds**, so single-seed headline numbers are impossible by construction.

5. **Holm–Bonferroni** across the pre-declared family {A1–A11, SC1–SC4, H8}.

6. **Minimum detectable effect is a required field of every `TestResult`** and is reported alongside every significance test. Power table:

| Test bags | ≈ discordant | Min. detectable net gain |
|---|---|---|
| 100 | ~25 | ~11 pts |
| 200 | ~50 | ~8 pts |
| 400 | ~100 | ~5 pts |
| 800 (pooled) | ~200 | ~3.5 pts |

**Consequences, binding:**
- A single fold of ~150 test bags **cannot** detect a 5-point gain. Reporting one anyway would be a false claim.
- Hence the target of ≥600 total labelled bags (Gate G1) so pooled paired decisions reach ~800.
- **A non-significant result at low power is reported as "underpowered", never as "no difference".**

**Alternatives rejected.**
- *Unpaired t-test across seeds* — ignores that both models see identical test items; far less powerful.
- *Bag-level bootstrap* — inflates significance; explicitly unavailable in the API.
- *No correction* — p-hacking across 16 comparisons.

**Verification.** McNemar matches a reference implementation; bootstrap CI achieves nominal coverage on synthetic data; `aggregate_seeds` raises at 4 seeds; MDE values match the table above.

---

## ADR-0027 — Shortcut audit gates the headline result

**Status:** Accepted · **Affects:** M16 · **Gates:** G8

**Context.** A model can score well on this task without using the satellite signal at all. Three routes:

- **Epidemiology.** Weather features plus a district-level label let a model learn "conducive conditions ⇒ rust reported" without ever looking at crop state. Given that meteorological features are district-scale (C-05), this is a live risk.
- **Geography.** District identity plus season predicts rust reporting well, because some districts report rust most years.
- **Acquisition artifacts.** If positives and negatives were unknowingly drawn from different relative orbits or different cloud regimes, orbit and valid-pixel count become predictive of the label.

None of these would be caught by accuracy, AUC, or calibration. All three would produce a "successful" project that is scientifically empty.

**Decision.** Four shortcut baselines run **before** any headline result is written up. Gate G8 is critical.

| Model | Inputs | Failure condition | Consequence |
|---|---|---|---|
| SC1 | Weather + date only | SC1 ≥ PACT − 3 pts | **Remote-sensing contribution unsupported — this becomes the paper's main finding** |
| SC2 | District ID + season | Close to PACT | Split design inadequate — fix the splits |
| SC3 | τ + calendar date | Close to PACT | Model learned "late season ⇒ rust" |
| SC4 | Orbit, incidence angle, valid-pixel count, acquisition count | Non-trivially above chance | **Sampling design broken — stop and fix** (ADR-0012 matching failed) |

**District ID handling.** The district embedding is **excluded from every headline configuration** and appears only in SC2. Including it under district-blocked evaluation would be incoherent; including it under a random split would be straightforwardly cheating.

**Attention diagnostics as validation, not decoration.** Attention must concentrate in the epidemic τ-window and on red-edge and heterogeneity features. If a high-accuracy model attends primarily to early-season observations or to metadata, that is shortcut evidence the metrics missed. Reported with an explicit pass/fail reading.

**The stress-specificity problem.** Rust is not the only stressor that degrades wheat canopy signal — terminal heat, lodging, nitrogen deficiency, aphids, water stress, and normal senescence all overlap. A model trained on rust-positive versus arbitrary-healthy controls learns "stressed wheat", not "rust", and reports high accuracy for doing so. Response, in order of preference:

1. **A discriminating negative class** built from state/KVK bulletins recording non-rust stress events. Separating rust from non-rust stress is a far stronger claim than separating rust from healthy, and would be the most publishable single result the project could produce.
2. **A stress-matched negative subset** — low-NDVI, non-rust-reported parcels — with accuracy reported separately on that harder subset.
3. **Explicit statement in limitations** that the model is validated to distinguish rust-reported from rust-unreported fields, and that specificity against other stressors is untested.

**This must be attempted in Phase 2 (task T-019), not deferred to the write-up**, because option 1 requires label collection that cannot be retrofitted.

**Consequences.** The audit can invalidate the primary claim. That is the point. **If it does, the audit result becomes the paper's main finding** — a rigorous demonstration that a published-architecture-class model on this data is substantially learning weather or geography rather than crop signal is a genuine and useful contribution.

**Verification.** `audit_verdict` fails on a constructed shortcut-dominant case. All four SC models run across R1–R5 × ≥5 seeds. Attention diagnostics produce an explicit verdict, not a figure.
