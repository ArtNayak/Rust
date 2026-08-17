# 06 — Experiment Protocol (Pre-Registered)

**This document is frozen once any model result is observed** (end of Phase 5, tag `benchmark-locked`). After that point, changes are recorded as dated amendments in §12 — never edited in place.

---

## 1. Primary hypothesis

**Reframed 2026-08-18 (Gate G1 fallback B, `00-PROJECT-BRIEF.md` §9; ADR-0029; see `PROGRESS.md` T-105/T-106).** Gate G1's label budget fails on the matched-negative criterion (0 strict negatives vs 164 positives) even after fallback A (broaden geography) was executed to its full mathematical extent — `build_matched_negatives` was already unrestricted/nationwide, and the binding constraint is ADR-0012's ±10-day sowing-window tolerance against real newsletter reporting cadence, a structural property of the corpus, not a fixable geography or extraction gap. The original head-to-head superiority claim is **demoted to a secondary hypothesis (H10, §2), not dropped** — the same B6/B9 training run answers both, so nothing already planned is lost.

> **H1 (label efficiency).** PACT (B9), trained on a fraction of the training label budget, reaches the re-implemented benchmark's (B6) full-label-budget balanced accuracy under split regime R4 (unseen district × unseen season) — i.e. PACT needs fewer labelled bags than B6 to reach B6's own ceiling performance, on the same data, splits, seeds, and tuning budget.

**Label fractions tested:** 100%, 75%, 50%, 25%, 10% of the R4 training folds' labelled bags, sampled deterministically (`seed=42`, matching fold generation's own convention), stratified by severity band and district so a smaller fraction isn't accidentally easier or harder than a larger one by composition. Both B6 and PACT are trained at every fraction — §7's fairness protocol applies at every fraction, not just 100%.

**Success threshold:** the smallest tested fraction *f* at which PACT's balanced accuracy is **non-inferior** to B6's **100%-label** balanced accuracy — margin 2 percentage points, one-sided paired bootstrap over spatial blocks (§6, reused in its one-sided/margin form). Report *f* as the headline label-efficiency number. If no tested fraction reaches non-inferiority, report the full label-efficiency curve (accuracy vs. fraction, both models) instead of a single number — the same "underpowered is a result, never silently 'no difference'" principle §6 already applies to every other significance test in this document.

**Margin rationale.** 2 points is less than half the original ≥5-point superiority threshold — "label efficiency" means PACT gets *close* to B6's ceiling on fewer labels, not that it beats B6 outright; a margin as loose as the original 5-point gap would make non-inferiority close to automatic and untestable. No ADR or `08-OPEN-QUESTIONS.md` default names this figure — recorded as a judgement call, ADR-0029.

**Directional prediction:** PACT reaches non-inferiority at a smaller *f* than B6 would need for its own curve to reach its 100%-label ceiling — B6 has no mechanism analogous to PACT's phenology anchoring (L2) or MIL formulation (L3) to make sparse labels count for more. A one-sided non-inferiority test is used per the margin above, not the two-sided convention used elsewhere in this document (§9's decimation study is the closest existing precedent for reporting a full curve alongside a single threshold number).

## 2. Secondary hypotheses

| ID | Hypothesis | Test |
|---|---|---|
| H2 (L1) | Irregular-sampling-native encoding beats fixed-grid resampling | A1 vs full, paired bootstrap |
| H3 (L2) | Thermal-time anchoring beats calendar anchoring | A2 vs full |
| H4 (L3) | MIL beats hard label broadcast | A3 vs full |
| H5 (L4) | Ordinal head beats binary head | A4 vs full |
| H6 (L5) | Reference residuals beat absolute features | A5 vs full |
| H7 (L6) | Structured MAE beats vanilla MAE, and both beat no pretraining | A6, A7 vs full |
| **H8** | PACT's accuracy degrades more slowly than B6's as revisit density drops | Decimation slope comparison, CIs |
| **H9** | PACT's advantage is not attributable to shortcut features | SC1–SC4 margin test |
| H10 | *(original primary claim, demoted 2026-08-18 — see §1)* PACT (B9) achieves a higher balanced accuracy than B6 at the **full** label budget | Paired bootstrap + McNemar, two-sided, ≥5-point threshold, ≥5 seeds — unchanged from the original H1 specification |

H8 and H9 are elevated: H8 is a claim about the architecture rather than the dataset and is arguably more transferable than H1; H9 is a validity precondition for everything else. **H10** is elevated too, in the other direction — it costs nothing beyond H1's own 100%-fraction run, and if it holds, the ≥5-point superiority result is reported as a bonus finding alongside the label-efficiency headline, not the other way around.

## 3. Models

| ID | Model | Role |
|---|---|---|
| B1 | NDVI threshold | Naive floor |
| B2 | REDSI threshold | Published-index floor |
| B3 | XGBoost on temporal aggregates | Strong classical baseline |
| B4 | 1D-CNN on resampled series | Standard deep baseline |
| B5 | LSTM/GRU on resampled series | Standard sequence baseline |
| **B6** | **RustMAE-class re-implementation** | **Primary comparator** |
| B7 | PACT, optical-only | Fusion contribution |
| B8 | PACT, SAR-only | Fusion contribution; fallback deliverable under a SAR-only directive |
| **B9** | **PACT (full)** | **Proposed model** |
| SC1 | Weather-only | Shortcut audit |
| SC2 | Geography-only (district + season) | Shortcut audit |
| SC3 | Date-only (τ + calendar) | Shortcut audit |
| SC4 | Metadata-only (orbit, angle, valid-pixel count, acquisition count) | Shortcut audit |

## 4. Split regimes

| ID | Construction | Role |
|---|---|---|
| R1 | Stratified random over bags | **Leakage demonstration only** — never a headline number |
| R2 | GroupKFold by district | Spatial generalization |
| R3 | Leave-one-season-out | Temporal generalization |
| **R4** | **Unseen district × unseen season** | **HEADLINE** |
| R5 | Train plains → test hills / brown-rust belt | Deployment-difficulty upper bound |

**Folds:** 5 per regime, generated deterministically from `seed=42`. Fold definitions written to disk and hashed before any training.

**Leakage controls (all mandatory, all tested):**
1. No parcel in more than one fold.
2. Overlapping windows from one parcel-season share a `group_id` and never split across folds.
3. Peer-reference neighbourhoods restricted to train-fold parcels.
4. Wheat-mask classifier refit per fold on train-fold labels only.
5. Phenology fits use only within-parcel information, or within-fold calibration.
6. Feature normalization statistics computed on the train fold only.
7. Pseudo-labels restricted to districts and seasons present in the train fold.

## 5. Metrics

**Primary:** balanced accuracy.

**Also reported for every model × regime:** macro-F1, PR-AUC, ROC-AUC, MCC, per-severity recall and precision (0–4), ECE, confusion matrix, false-positive and false-negative counts, generalization gap (R1 − R4).

**Bare accuracy is never a headline metric.** The class imbalance makes it meaningless. It may appear in an appendix table for comparability with published work, labelled as such.

**Registry.** Only metrics in `METRIC_REGISTRY` may be reported. Requesting anything else raises.

## 6. Statistical protocol

**Seeds:** ≥5 per model × regime × fold. Results reported as mean ± sd. **Single-seed results are never reported as headline numbers** — `aggregate_seeds` raises below 5.

**Tests:**

| Test | Use | Notes |
|---|---|---|
| McNemar (continuity-corrected) | Paired accuracy differences | On **pooled** paired decisions across folds, for power |
| Paired bootstrap, 10,000 resamples | Any metric difference | **Resamples spatial blocks, not bags** — bag-level resampling inflates significance under spatial autocorrelation. No bag-level fallback exists in the API. |
| DeLong | AUC differences | |
| Holm–Bonferroni | Across the ablation family | Family fixed in advance: {A1…A11, SC1…SC4, H8}. Running 11 ablations and reporting the significant ones is p-hacking. |

**Power.** McNemar reaches p<0.05 when (|b−c|−1)²/(b+c) > 3.84.

| Test bags | ≈ discordant pairs | Minimum detectable net gain |
|---|---|---|
| 100 | ~25 | ~11 pts |
| 200 | ~50 | ~8 pts |
| 400 | ~100 | ~5 pts |
| 800 (pooled over 5 folds) | ~200 | ~3.5 pts |

**Non-inferiority framing (H1, reframed 2026-08-18 — see §1).** H1's label-efficiency claim reuses the same paired bootstrap in its **one-sided, margin form** (non-inferior within 2 points) rather than the two-sided form used for every other comparison in this document, including H10. No new test class or function — a usage variant of `paired_bootstrap_blocks`, decided at pre-registration time so T-063 implements against a settled spec.

**Consequences, binding:**
- A single fold of ~150 test bags **cannot** detect a 5-point gain. Reporting one anyway is a false claim.
- Paired decisions are pooled across all folds; target ≥600 total labelled bags so pooled decisions reach ~800.
- **Minimum detectable effect is reported alongside every significance test.** A non-significant result at low power is reported as **"underpowered"**, never as "no difference".

## 7. Fairness protocol for the B6 comparison

Binding. Violating any item invalidates H1.

1. Identical data, parcels, folds, seeds for B6 and B9.
2. **Identical hyperparameter search budget** — same trial count, same search algorithm, same search-space dimensionality. A benchmark tuned less than the proposed model is not a benchmark.
3. B6 parameter count within ±15% of PACT's.
4. Every ambiguity in the published RustMAE description documented, with the resolution chosen **in B6's favour**.
5. B6 built and its results **locked and tagged before PACT is built** (Gate G5). This is a bias control.
6. Identical evaluation code path, identical EMA usage, identical threshold-selection procedure (on validation only).
7. B6's deliberate design choices — fixed-grid resampling, calendar encoding, hard label broadcast, binary head, vanilla MAE — are **not bugs and are never "fixed"**.

## 8. Ablation matrix

**Leave-one-out from full PACT (B9):**

| ID | Removed | Lever |
|---|---|---|
| A1 | Continuous-time bias → fixed-grid resample + linear fill | L1 |
| A2 | Thermal-time axis → calendar-day axis | L2 |
| A3 | MIL → hard label broadcast + mean pooling | L3 |
| A4 | Ordinal head → binary head | L4 |
| A5 | Residual features → absolute only | L5 |
| A6 | Structured masking → vanilla random-patch MAE | L6 |
| A7 | No pretraining at all | L6 |
| A8 | No meteorological branch | — |
| A9 | No within-parcel heterogeneity features | — |
| A10 | No Stage-2 semi-supervised refinement | — |
| A11 | No modality dropout | — |

**Additive sequence:** B6 → +L1 → +L2 → +L3 → +L4 → +L5 → +L6 → B9. Cumulative curve reported.

**Interaction term.** `Σ(individual leave-one-out deltas) − (total B6→B9 delta)`, reported explicitly. L2 and L5 both attack the phenology confound, so their combined gain will be less than the sum of their individual gains. Reporting the sum as if additive would be double-counting.

**Implementation constraint.** Every ablation is a **config flag**, never a code fork. `configs/ablation/A*.yaml`.

## 9. Revisit-decimation study (H8)

**Part 1 — observed-regime comparison.** Compare performance on seasons under the 2-satellite 6-day regime against seasons under the 1-satellite 12-day regime, controlling for district and severity distribution.

**Part 2 — controlled decimation.** Take 6-day-regime seasons; synthetically decimate acquisitions to simulate 12-day and 18-day sampling. Measure the accuracy degradation curve for PACT and B6.

**Reported outcome.** Degradation slope with CI for each model, and the difference in slopes with a CI. Hypothesis: PACT's curve is flatter, because B6 must fabricate values at missing times while PACT attends over fewer real tokens.

## 10. Shortcut audit (H9) — gates the headline result

Run **before** any headline result is written up (Gate G8).

| Model | Failure condition | Consequence |
|---|---|---|
| SC1 weather-only | SC1 ≥ PACT − 3 pts | **Remote-sensing contribution unsupported. This becomes the paper's main finding.** |
| SC2 geography-only | SC2 close to PACT | Split design inadequate — fix the splits |
| SC3 date-only | SC3 close to PACT | Model learned "late season ⇒ rust" |
| SC4 metadata-only | SC4 non-trivially above chance | **Sampling design broken — stop and fix.** Positives and negatives likely drawn from different orbits or cloud regimes |

**District ID handling.** The district embedding listed in the feature spec is **excluded from every headline configuration**. It appears only in SC2. Including it in a district-blocked evaluation would be incoherent; including it in a random-split evaluation would be cheating.

**Attention diagnostics.** Attention must concentrate in the epidemic τ-window and on red-edge / heterogeneity features. Concentration on metadata or early-season observations is shortcut evidence the numeric metrics missed. Reported with an explicit pass/fail reading.

## 11. Stratified reporting

Every headline result is additionally reported split by:

- Matched vs. relaxed negative pool
- High vs. low prevalence stratum (peer-reference contamination is prevalence-dependent by construction)
- Fallback-anchored vs. cleanly-anchored parcels — **never pooled silently**
- Severity band (per-band recall and precision)
- Rust type (yellow / brown), as an auxiliary breakdown

## 12. Amendments

Any change after `benchmark-locked` is recorded here with date, reason, and whether results had been observed at the time.

| Date | Change | Reason | Results observed? |
|---|---|---|---|
| 2026-08-18 | §1 primary hypothesis reframed from head-to-head superiority (PACT > B6 by ≥5 pts) to label efficiency (PACT reaches B6's 100%-label balanced accuracy at a smaller label fraction, 2-pt non-inferiority margin, one-sided paired bootstrap). Original claim demoted to secondary **H10** (§2), unchanged in substance. | Gate G1 fallback B (`00-PROJECT-BRIEF.md` §9), invoked after fallback A (broaden geography, T-105) was genuinely executed and confirmed structurally unable to close the label-budget gap (0 matched negatives, unchanged). See ADR-0029, `PROGRESS.md` T-105/T-106. | **No** — Phase 5 (B6 training, Gate G5) has not started; no model result of any kind has been observed. |

---

## Appendix — Pre-Registration Checklist (complete at Gate G5)

- [ ] Analysis unit, bag definition, and severity mapping frozen and documented
- [ ] Split regimes and fold assignments generated, written to disk, and hashed
- [ ] Negative-sampling matching criteria fixed; balance report produced
- [ ] Primary metric declared: balanced accuracy under R4
- [ ] Primary hypothesis and success threshold declared: label efficiency, non-inferior to B6 within 2 pts at the smallest tested label fraction (reframed 2026-08-18, §1; original ≥5-pts-over-B6 claim retained as secondary H10)
- [ ] Hyperparameter search budget declared and identical for B6 and B9
- [ ] Number of seeds declared: ≥5
- [ ] Multiple-comparison correction declared: Holm–Bonferroni over {A1–A11, SC1–SC4, H8}
- [ ] Minimum detectable effect computed for the actual label budget
- [ ] Fallback ladder for Gate G1 declared and, if triggered, invoked and recorded
- [ ] Leakage-control checklist reviewed and signed off
- [ ] B6 ambiguity resolutions documented, all chosen in B6's favour
- [ ] Metric registry frozen
- [ ] This document committed and tagged `benchmark-locked`
