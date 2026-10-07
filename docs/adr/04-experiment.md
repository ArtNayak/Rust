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

*(Role column amended 2026-09-07, ADR-0032: the label-scarce corpus supports R2 and R3 as the headline regimes; R4 and R5 are exploratory. The five regimes and all seven leakage controls are unchanged — only which regime carries the headline claim.)*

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

2. **B6 is deliberately built with the design choices it is meant to represent:** fixed-grid temporal resampling with linear gap-fill, relative frame-index positional encoding (day-offset since each bag's own window start, not an absolute calendar date — corrected 2026-10-07, T-124; see the ambiguity log below), hard label broadcast with mean pooling, binary classification head, vanilla random-patch MAE pretraining, multi-scale attention over 3/7/14 **calendar**-day windows. **These are not bugs and are never "improved".**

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

**Ambiguity resolutions log (item 4, "every ambiguity ... documented"):**

- **2026-10-05 — Supervised-training data augmentation.** Checked the published RustMAE paper (*iScience*, PMC13191279, DOI via S2589-0042(26)01041-2) for whether it applies data augmentation during supervised fine-tuning of the downstream warning model — the question that matters for B6, since `_train_b6` (T-069) currently applies none. **Full-text access blocked** on all three available sources (PMC: reCAPTCHA wall; Cell/iScience and ScienceDirect: HTTP 403) — the Methods/Training/Implementation sections could not be read. What was confirmed, from search-indexed abstract/summary text: the paper's **MAE pretraining** stage uses a "hybrid masking strategy" — 75% random uniform masking combined with NDVI-guided semantic masking favouring vegetation-dense regions. This is a *pretraining masking-ratio* detail (already a distinct, separately-tracked ambiguity — see the module docstring in `src/pact/models/benchmark_b6.py`, which resolves B6's own MAE pretraining to "vanilla random-patch," deliberately simpler than RustMAE's semantic-guided version, and which T-069 did not build at all — B6's `ReconstructionHead` remains structural/unexercised). It says nothing about **supervised-phase** augmentation (flips, noise/jitter, temporal subsampling, modality dropout, mixup), which is the actual question. No other search result, abstract, or snippet surfaced any supervised-training augmentation detail. **Resolution, in B6's favour per item 4:** since the paper's supervised-training augmentation practice is genuinely unconfirmed (not confirmed absent — a real access gap, recorded honestly rather than assumed), B6 stays un-augmented — adding unconfirmed augmentation would be inventing an advantage the source does not demonstrably describe, which is the opposite of resolving ambiguity in B6's favour. Revisit if the full paper text becomes accessible and states otherwise. See `PROGRESS.md` T-069 and `06-EXPERIMENT-PROTOCOL.md`'s new A12 ablation (added the same day, confound control for PACT's own augmentation module, `datasets/augment.py`, T-059 — unrelated to this finding but prompted by the same question).

- **2026-10-07 — SUPERSEDES the 2026-10-05 entry above. Real Table 10 content confirmed; B6 gains a real augmentation equivalent.** Operator-directed re-check, prompted by the operator's own reading of the paper's Table 10. A fresh search this time surfaced real, citable indexed content (not just the abstract) from the same two sources (PMC13191279, cell.com/iscience S2589-0042(26)01041-2): **Table 10 is an ablation of "sample enhancement" (random flipping, rotation, color jittering) vs. MAE pretraining** — baseline (no pretraining, no enhancement) 79.45% OA; sample enhancement alone 81.23% OA (+1.78); MAE pretraining alone 86.34% OA (+6.89); both combined (full RustMAE) 87.23% OA (+7.78). This is genuinely the **supervised-phase** augmentation the 2026-10-05 entry could not confirm — resolved now, not assumed. **This changes the ADR-0019 fairness requirement (item 4): B6 can no longer stay un-augmented; it needs the applicable equivalent of RustMAE's real recipe.**
  - **Flipping/rotation: confirmed real, confirmed structurally inapplicable to this codebase — not silently dropped, documented.** RustMAE's flip/rotation operate on 2D raster patches (its MAE pretraining and presumably its downstream encoder both consume image patches). B6 and PACT never do — both operate on per-parcel-instance *scalar feature time series* (`[N, I, T, d]`; ADR-0004/ADR-0008's modeling-path contract is time-series-of-engineered-features, not raster pixels, for the entire codebase). There is no 2D spatial grid at any point in B6's forward pass for a flip or rotation to act on. This is an architectural fact, not a missing feature — recorded honestly per the same standard as every other named ambiguity in this log.
  - **"Color jittering" → `radiometric_jitter`, a direct and justified translation, not an invented substitute.** RustMAE's "color jittering" perturbs per-channel pixel intensity in its 2D image representation. B6's channels are physical sensor-derived scalars (SAR γ⁰ in dB, optical surface reflectance in 0-1 units) with no RGB/HSV color space to jitter — the literal operation "perturb each channel's intensity by a small random amount" maps directly onto "add small random noise to each raw radiometric channel's value," which is exactly what `datasets/augment.py`'s **already-built, already-tested** `radiometric_jitter(x, sigma, rng)` does (plain additive Gaussian, T-059). Reused as-is for B6 (T-124) — applied to `SAR_FEATURES` (dB domain) and `OPT_FEATURES` (0-1 reflectance domain) with separate, physically-justified `sigma` values (Sentinel-1 γ⁰ absolute radiometric calibration uncertainty ≈0.5-1 dB; Sentinel-2 L2A surface reflectance absolute calibration uncertainty ≈5%, i.e. ≈0.01-0.02 in 0-1 units) — never to `MET_FEATURES` (ERA5-Land reanalysis is a derived meteorological product, not a raw sensor radiometric channel; "radiometric jitter" does not apply to it by the term's own definition, same "document why a lever doesn't apply" standard as flip/rotation above).
  - **Real scientific-integrity note, not minimized:** RustMAE's own ablation shows sample-enhancement's effect (+1.78 OA) is real but secondary to MAE pretraining (+6.89 OA) — B6's jitter equivalent should be expected to have a similarly modest, not dominant, effect on B6's own numbers; this amendment is a fairness-protocol correction (closing an asymmetry PACT's `datasets/augment.py` already created against un-augmented B6), not an attempt to inflate B6.
  - **Post-observation disclosure (R8/the T-069 pooled-aggregation amendment's own precedent):** B6's real T-069 results (pooled, 2026-10-06) were already observed before this decision. T-069 is being re-run under the jitter-equipped B6 as a dated amendment, not silently folded into the existing numbers. See `PROGRESS.md` T-124, `06-EXPERIMENT-PROTOCOL.md`'s A12 redefinition (same date).

- **2026-10-07 — Three further named ambiguities (operator-requested), same table, same "resolve in B6's favour if unconfirmed" convention:**
  - **Gap-fill.** RustMAE's own gap-handling strategy for its fixed-grid resampling is not confirmed from available indexed content (same access constraints as the augmentation entry above — full Methods text not reached). B6's existing choice (linear interpolation, `np.interp`, edge-constant beyond the observed range — see `parcel_calendar_series`) is the most information-preserving reasonable choice available without inventing an unstated mechanism, same resolution principle as the resampling-grid-step ambiguity already in `benchmark_b6.py`'s module docstring. Unconfirmed, not confirmed-absent; revisit if full text becomes accessible.
  - **Scale.** Whether RustMAE normalizes per-band, per-instance, or per-sequence (and over what statistics window) is not confirmed from available indexed content. B6's existing per-fold `Normalizer` (T-115, leakage-safe, train-fold-only statistics) is the already-adjudicated, leakage-safe choice this project uses everywhere — kept as B6's resolution, since relaxing a leakage control to chase an unconfirmed paper detail would violate R10, not resolve an ambiguity in B6's favour.
  - **Task window.** The exact calendar span RustMAE trains/evaluates its downstream warning model over (vs. B6's own `date_start`/`date_end` bag-window definition, ADR-0007/ADR-0009) is not confirmed from available indexed content. B6's existing window definition (the bag's own real season window, per this project's C-02 contract) is kept — the ambiguity is named and tracked here so a future full-text read can close it, not silently assumed equivalent.
  - All three: **unconfirmed, not confirmed-absent** — the same honest-gap standard as every prior entry in this log. None block T-124's radiometric-jitter work, which is independently confirmed above.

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

*(2026-10-07, CORRECTED DISCREPANCY — not a protocol change: the table above says SC1 is "Weather + date only"; `06-EXPERIMENT-PROTOCOL.md` §3/§10 and the implemented SC1 say **weather-only**. Weather-only is the intended definition — date is SC3's input, and SC1 carrying date would make it ≥ SC3 by construction, turning two audits into one. SC1 additionally excludes every date-monotone column (`conducive_hours_cum`, `tau_gdd`) and the `n_obs_*` acquisition counts; SC4 keeps the counts. SC1/SC4 are registered as B3-family CPU XGBoost models (`PROGRESS.md` T-126). The "Weather + date only" wording is left above unedited as the record of what was originally written.)*

**District ID handling.** The district embedding is **excluded from every headline configuration** and appears only in SC2. Including it under district-blocked evaluation would be incoherent; including it under a random split would be straightforwardly cheating.

**Attention diagnostics as validation, not decoration.** Attention must concentrate in the epidemic τ-window and on red-edge and heterogeneity features. If a high-accuracy model attends primarily to early-season observations or to metadata, that is shortcut evidence the metrics missed. Reported with an explicit pass/fail reading.

**The stress-specificity problem.** Rust is not the only stressor that degrades wheat canopy signal — terminal heat, lodging, nitrogen deficiency, aphids, water stress, and normal senescence all overlap. A model trained on rust-positive versus arbitrary-healthy controls learns "stressed wheat", not "rust", and reports high accuracy for doing so. Response, in order of preference:

1. **A discriminating negative class** built from state/KVK bulletins recording non-rust stress events. Separating rust from non-rust stress is a far stronger claim than separating rust from healthy, and would be the most publishable single result the project could produce.
2. **A stress-matched negative subset** — low-NDVI, non-rust-reported parcels — with accuracy reported separately on that harder subset.
3. **Explicit statement in limitations** that the model is validated to distinguish rust-reported from rust-unreported fields, and that specificity against other stressors is untested.

---

## ADR-0029 — Primary claim reframed to label efficiency (Gate G1 fallback B)

**Status:** Accepted · **Affects:** M15, M16, M18 · **Relates to:** ADR-0021 (this is exactly the "dated amendment before Gate G5" mechanism ADR-0021 itself establishes — not a supersession; ADR-0021's statistical machinery, seed count, and MDE requirements are unchanged and remain in force)

**Date:** 2026-08-18

**Context.** Gate G1 (label budget, critical) failed on the matched-negative criterion — 0 strict negatives vs 164 positives — because ADR-0012's simultaneous season + adjacent-district + sowing-window matching is genuinely narrow over the real corpus (`PROGRESS.md` T-021, OBS-005). `00-PROJECT-BRIEF.md` §9's fallback ladder was invoked: **(A) broaden geography**, chosen first per the ladder's own ordering. T-105 executed it for real, not just recorded it, and found it structurally unable to help: `build_matched_negatives` had no region filter to begin with — T-021's original FAIL already searched the full, unrestricted, nationwide corpus. A tolerance sweep against the real corpus (using the same helper functions the matching function calls) showed the true binding constraint is ADR-0012's ±10-day sowing-window tolerance against real newsletter reporting cadence (0 matches persist to 30 days tolerance; the first non-zero result is at 45 days) — a structural property of how ICAR-IIWBR newsletters report observations, not a fixable geography or extraction gap. Per T-105's own DoD, this triggers the ladder's next, harder rung.

**Decision.** Invoke fallback **(B)**: reframe the primary hypothesis from head-to-head superiority to **label efficiency**.

- New H1 (`06-EXPERIMENT-PROTOCOL.md` §1): PACT (B9), trained on a fraction of the training label budget, reaches B6's full-label-budget balanced accuracy under split regime R4 — non-inferior within a **2-point margin**, one-sided paired bootstrap over spatial blocks, at the smallest of {100%, 75%, 50%, 25%, 10%} tested label fractions.
- The original superiority claim (PACT > B6 by ≥5 points, two-sided, McNemar + paired bootstrap) is **demoted to secondary (H10 / SC-7), not deleted** — it costs nothing beyond H1's own 100%-fraction run, and is reported as a bonus finding if it holds.
- Every other element of the pre-registered protocol is unchanged: split regimes, fairness protocol (§7, now applied at every label fraction, not just 100%), seed count (≥5), MDE reporting, shortcut audit (H9/G8), ablation matrix (§8), Holm–Bonferroni family.

**Alternatives rejected.**
- *(C) Make the ablation study primary* — next rung on the ladder, weaker (wide CIs, no head-to-head claim at all). Available if (B) also turns out underpowered once real B6/PACT numbers exist, but (B) is a strictly stronger claim to attempt first and shares essentially all the same experimental infrastructure.
- *Loop fallback A again with a different heuristic* (e.g. relaxing ADR-0012's matching criteria instead of geography) — explicitly out of scope: relaxing a leakage/matching control to hit a target is exactly what `CLAUDE.md` R10 forbids ("never weaken a leakage control because it lowers the score" — the same principle extends to loosening a control to inflate a sample count). T-105's finding was that geography specifically cannot help; it did not investigate loosening the sowing-window tolerance, which is ADR-0012's own frozen decision and out of this ADR's scope to revisit.
- *A looser (e.g. 5-point) non-inferiority margin* — would make non-inferiority close to automatic and untestable; 2 points (under half the original superiority bar) keeps the claim meaningful.

**Consequences.** The project's headline claim is now "PACT is more label-efficient than B6," not "PACT is more accurate than B6." This is a different, still-publishable paper (per `00-PROJECT-BRIEF.md` §9's own framing of fallback B). Every downstream Phase 5–9 task that reads "the primary hypothesis" or "the primary success criterion" must read `06-EXPERIMENT-PROTOCOL.md` §1 / `00-PROJECT-BRIEF.md` §3, not assume the original superiority framing. T-063 (M15 statistics module) must implement the one-sided/margin form of `paired_bootstrap_blocks`, not just the two-sided form the rest of the document uses.

**Verification.** `06-EXPERIMENT-PROTOCOL.md` §12's amendment ledger records this change with date and "results observed: No" (R8 compliance — no model result existed at the time). `PROGRESS.md` T-105/T-106 record the real numbers that triggered it and the resolution.

**This must be attempted in Phase 2 (task T-019), not deferred to the write-up**, because option 1 requires label collection that cannot be retrofitted.

**Consequences.** The audit can invalidate the primary claim. That is the point. **If it does, the audit result becomes the paper's main finding** — a rigorous demonstration that a published-architecture-class model on this data is substantially learning weather or geography rather than crop signal is a genuine and useful contribution.

**Verification.** `audit_verdict` fails on a constructed shortcut-dominant case. All four SC models run across R1–R5 × ≥5 seeds. Attention diagnostics produce an explicit verdict, not a figure.

---

## ADR-0031 — Primary claim escalated from label efficiency to ablation-primary (Gate G1 fallback C)

**Status:** Accepted · **Affects:** M11, M12, M13, M15, M16, M18 · **Supersedes:** ADR-0029's choice of fallback rung (B → C); ADR-0029's context and its demotion of the head-to-head claim to secondary remain valid history. ADR-0021's statistical machinery, seed count, and MDE requirements are unchanged and remain in force.

**Date:** 2026-09-07

**Context.** ADR-0029 (2026-08-18) invoked `00-PROJECT-BRIEF.md` §9 fallback **B** — reframe the primary claim to label efficiency — after fallback A (broaden geography) was exhausted. B was enacted as a *claim* change (H1 rewritten, 5 label fractions, 2-pt non-inferiority margin under R4). It was not, and at the time could not be, checked against a real bag population: no real parcels or bags existed.

The Gate G4 evaluation (2026-09-07, `PROGRESS.md` "G4 evaluation" + "T-106 addendum") produced that check. Running `build_bags` against the real pilot parcel set (Ambala + Sirsa × 2023/2024) yields **1 bag**. Nationwide the corpus carries roughly one geolocatable rust observation per district, scattered across ~15 districts in 5 states, with **0 strict matched negatives** (structural — ADR-0012's joint season + adjacent-district + ±10-day window criterion; R10 forbids loosening it to inflate the count) and 145 relaxed negatives, none of which intersect the pilot parcels.

Fallback B's enacted design requires: headline regime R4 (unseen district × unseen season) at 5 folds; label fractions down to 10%; a one-sided paired bootstrap over spatial blocks at a 2-pt margin — which is *tighter* than the demoted 5-pt superiority test and therefore needs *more* statistical power; and §6's own target of ≥600 pooled labelled bags. The corpus is bounded above by 116 moderate+ positives nationwide *before* parcel intersection, and far fewer after geolocation — an order of magnitude short. **The reframe changed the claim's wording but not its binding constraint** (the number of geolocated positive bags spanning multiple districts and seasons), and the tighter margin marginally worsened it.

**Decision.** Invoke fallback **C**: the ablation study becomes the primary result.

- New primary family (`06-EXPERIMENT-PROTOCOL.md` §1/§2): the lever ablations **A1–A11 / H2–H7**, the additive sequence B6→+L1→…→+L6→B9 with the interaction term, the revisit-decimation study **H8**, and the shortcut audit **H9**. These are within-dataset, paired, model-variant comparisons — they do not require unseen-district generalization.
- Evaluation regimes for the headline family: **R2 (GroupKFold by district)** and **R3 (leave-one-season-out)**; R1 only with the standing "leakage-demonstration only" caveat. R4/R5 are reported as *exploratory* with wide CIs where their fold cells are non-empty, and omitted with a recorded reason where they are not.
- **H1 (label efficiency)** and **H10 (head-to-head superiority)** are both demoted to **exploratory** — reported only if the realized bag count supports them, always with the MDE stated, never as a headline.
- Every ablation delta is reported with its minimum detectable effect; a delta underpowered for a given lever is labelled **"underpowered"**, never "no effect" (§6, unchanged).
- Unchanged: split-regime *construction* and the seven leakage controls (§4), the fairness protocol (§7), seed count (≥5), the Holm–Bonferroni family (now `{A1–A11, SC1–SC4, H8}` as the primary family rather than a secondary one), the shortcut audit gating (G8), balanced accuracy as the primary metric.

**Concrete data requirement (records the target for the next data-engineering step).** A feature store + bags for the districts that carry the positives — **Haryana: Ambala, Sirsa; Karnataka: Dharwad, Bagalkot, Gadag** — across every labelled season available (2023–2025; 2020/2022 if labels + imagery permit). Target: every geolocatable moderate+ positive in those five districts (realistically 15–40 positive bags) plus a relaxed-negative pool of healthy-wheat parcels at ~1–2× the positive count, matched on district / season / orbit where possible. This is materially smaller than fallback B's requirement and is achievable within the already-planned CDSE/SNAP production build restricted to these five districts.

**Alternatives rejected.**
- *Keep fallback B and attempt it anyway* — the R4 × 5-fold × 5-fraction matrix cannot be populated from ≤40 geolocated positives; running it would produce a table of noise presented as a pre-registered test, which `CLAUDE.md` R10 forbids.
- *Loop fallback A again / loosen ADR-0012* — same R10 objection as in ADR-0029; already rejected there.
- *Synthetic bag population to unblock the pipeline* — considered for Gate G4 evidence and declined by the operator (`PROGRESS.md` "G4-evidence rerun" Blocked row, option 1). Synthetic labels cannot support a scientific claim; they are not a path to a primary result.
- *Wait for model numbers before escalating (ADR-0029's stated trigger for C)* — ADR-0029 contemplated B failing at the statistical stage. B fails here at the design stage: the test matrix is un-constructible regardless of what any model scores. Escalating now, before the full production feature-store build is aimed at a design that cannot be populated, is the "decide before wasted work" the operator directed.

**Consequences.** The paper's headline is now "a controlled attribution of where a phenology-anchored cross-modal transformer's performance on this task comes from, lever by lever, with honest CIs" — `00-PROJECT-BRIEF.md` §9's own framing of fallback C ("weakest, still valid"). Downstream: every Phase 5–9 task that reads "the primary hypothesis" reads `06-EXPERIMENT-PROTOCOL.md` §1/§2 as amended 2026-09-07. Gate G7 ("PACT beats B6 on validation") is recast as "the additive sequence and leave-one-out ablations are computed on validation folds with their interaction term" — beating B6 is no longer a gate condition. Gate G4's real-bag evidence requirement is scoped to what R2/R3 over the five-district footprint needs, not R4/R5 over a national set.

**Verification.** `06-EXPERIMENT-PROTOCOL.md` §12's amendment ledger records this with date and "results observed: No" (R8 — Phase 5 has not started). `PROGRESS.md` "T-106 addendum" records the real bag numbers that triggered it. A later reviewer can confirm the escalation was forced (not chosen to flatter a result) from the `build_bags`-on-real-parcels output showing 1 bag and the corpus's ≤116 nationwide moderate+ positive ceiling.

---

## ADR-0032 — Fallback B re-instated (lighter) after the T-116 corpus recovery

**Status:** Accepted · **Affects:** M11, M12, M13, M15, M16, M18 · **Supersedes:** ADR-0031 (the fallback-C escalation is reverted). ADR-0029 (fallback B, 2026-08-18) is back in force with the parameter changes recorded here. ADR-0021 unchanged.

**Date:** 2026-09-07

**Context.** ADR-0031 (2026-09-07) escalated to fallback C because the geolocatable positive-bag population was ~1 per district and fallback B's R4 x 5-fold x 5-fraction design could not be populated. Task **T-116** then fixed the label pipeline at source (multi-district prose explode, district-name aliases, last-token geocoding, per-row table severity): the corpus went from 264 to 372 positive observations, and **positives at district precision from 37 to 150 (109 moderate-or-severe), across 80 districts, 117 (district, season) cells, and 8 seasons** (`PROGRESS.md` "Corpus review" + "T-116"). The strict matched-negative pool is still 0 — that is ADR-0012's structural window, which T-116 confirmed is not an extraction gap (tripling the corpus did not move it). So Gate G1 still fails on the matched-negative criterion, and fallback B is still the right response — but it is now **well-grounded** rather than un-constructible.

**Decision.** Re-instate fallback **B** (label efficiency) as the primary claim, with parameters lightened to what the recovered corpus actually supports:

- **Headline regimes: R2 (GroupKFold by district) and R3 (leave-one-season-out)** — spatial and temporal generalization reported separately. **R4 (unseen district x unseen season simultaneously) and R5 are exploratory**, reported with wide CIs where their fold cells are non-empty. Rationale: 117 (district, season) cells across 80 districts gives R2/R3 solid 5-fold splits (~20-30 test bags/fold, ~120-150 pooled); R4's simultaneous holdout leaves per-fold test cells in the single digits.
- **Label fractions: {100, 50, 25}%** (was {100, 75, 50, 25, 10}). 25% of a ~120-bag training fold is ~30 bags — the smallest level that still trains a transformer and gives a stable balanced-accuracy estimate.
- **Non-inferiority margin: 2 percentage points**, one-sided paired bootstrap over spatial blocks — unchanged from ADR-0029.
- **Negatives: the relaxed pool + a mandatory covariate-balance report** (sowing window, orbit, district, season). The strict matched pool is abandoned as structurally empty — this is ADR-0012's own "relaxed-pool fallback ... where strict matching is not possible" clause, invoked explicitly, not a control being weakened to hit a number (R10): the balance report makes the residual imbalance visible rather than hidden.
- **H10 (head-to-head >=5 pts) and the lever ablations (H2-H9) revert to secondary** (their ADR-0029 status), computed on the same B6/B9 runs.

**Alternatives rejected.**
- *Stay on fallback C* — C is the weakest rung and was only reached because B looked un-constructible; T-116 removed that reason. The operator chose B with the recovered numbers in hand.
- *Keep B's original R4 / 5-fraction design* — the recovered corpus supports R2/R3 well but not a 5-fold R4 x 5-fraction matrix at a 2-pt margin; claiming it would produce underpowered cells reported as pre-registered tests.
- *Chase the strict matched pool further* — T-116 established it is structural (ADR-0012 window vs newsletter cadence), not fixable without loosening a frozen control (R10).

**Consequences.** The headline claim is "PACT is more label-efficient than B6, under spatial holdout (R2) and under temporal holdout (R3)". Gate G7 reverts to a PACT-vs-B6 validation comparison (label-efficiency curves on validation folds). The next data-engineering step is a feature-store + bags build for the ~20 districts that carry the positives (Karnataka N-belt, Maharashtra sugar belt, Punjab, HP, Rajasthan, MP scatter, Haryana) across the 8 seasons — bounded, and aimed by the corpus review rather than guessed.

**Verification.** `06-EXPERIMENT-PROTOCOL.md` §12 ledger records this with date and "results observed: No" (R8 — Phase 5 not started). `PROGRESS.md` "Corpus review" + "T-116" carry the real numbers (150 district-precision positives, 109 moderate+, 80 districts) a later reviewer can reproduce from `scripts/01_build_groundtruth.py` + a geocode pass.
