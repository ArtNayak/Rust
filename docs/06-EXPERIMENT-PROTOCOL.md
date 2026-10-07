# 06 — Experiment Protocol (Pre-Registered)

**This document is frozen once any model result is observed** (end of Phase 5, tag `benchmark-locked`). After that point, changes are recorded as dated amendments in §12 — never edited in place.

---

## 1. Primary hypothesis

**Re-instated 2026-09-07 (Gate G1 fallback B, lighter parameters; `00-PROJECT-BRIEF.md` §9; ADR-0032, supersedes ADR-0031; see `PROGRESS.md` "Corpus review" + "T-116").** ADR-0031 had escalated to fallback C because the geolocatable positive-bag population looked un-constructible (~1 per district). Task T-116 fixed the label pipeline at source: the corpus now carries **150 positive observations at district precision (109 moderate-or-severe), across 80 districts, 117 (district, season) cells, 8 seasons.** That is enough for a real label-efficiency study under spatial and temporal holdout, so fallback B is back — with its design lightened to what the recovered corpus supports (R2/R3 not R4; three label fractions not five). Strict matched negatives remain 0 (ADR-0012's structural window — T-116 confirmed this is not an extraction gap); the relaxed pool + a covariate-balance report is the negative design.

> **H1 (label efficiency).** PACT (B9), trained on a fraction of the training label budget, reaches the re-implemented benchmark's (B6) full-label-budget balanced accuracy — non-inferior within 2 percentage points — using fewer labelled bags than B6, on the same data, splits, seeds, and tuning budget. Demonstrated **separately under spatial holdout (R2) and temporal holdout (R3)**.

**Label fractions tested:** **100%, 50%, 25%** of the training folds' labelled bags, sampled deterministically (`seed=42`), stratified by severity band and district. Both B6 and PACT are trained at every fraction; §7's fairness protocol applies at every fraction. *(Was {100,75,50,25,10}% under ADR-0029 — 25% of a ~120-bag training fold is ~30 bags, the smallest level that still trains the model and gives a stable estimate; 10% would be ~12.)*

**Headline regimes: R2 (GroupKFold by district) and R3 (leave-one-season-out)**, reported separately. **R4 (unseen district × unseen season) and R5 are exploratory** — reported with wide CIs where their fold cells are non-empty over the realized footprint, omitted with a recorded reason where they are not. *(R4's simultaneous holdout leaves single-digit test cells per fold at this corpus size; R2/R3 give ~20–30 test bags/fold, ~120–150 pooled.)*

**Success threshold:** the smallest tested fraction *f* at which PACT's balanced accuracy is **non-inferior** to B6's **100%-label** balanced accuracy — margin 2 percentage points, one-sided paired bootstrap over spatial blocks (§6, one-sided/margin form), under R2 and under R3. Report *f* for each. If no tested fraction reaches non-inferiority under a regime, report the full label-efficiency curve (accuracy vs. fraction, both models) for that regime — "underpowered is a result, never silently 'no difference'" (§6).

**Margin rationale.** 2 points is less than half the original ≥5-point superiority threshold — label efficiency means PACT gets *close* to B6's ceiling on fewer labels, not that it beats B6 outright. No `08-OPEN-QUESTIONS.md` default names this figure — judgement call, ADR-0029/ADR-0032.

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
| **H11** | PACT's advantage is not attributable to training-time data augmentation | A12 vs full |
| H10 | *(original primary claim, demoted 2026-08-18)* PACT (B9) achieves a higher balanced accuracy than B6 at the **full** label budget | Paired bootstrap + McNemar, two-sided, ≥5-point threshold, ≥5 seeds |

H8, H9, and H11 are elevated: H8 is a claim about the architecture rather than the dataset; H9 and H11 are validity preconditions for everything else — H9 that the advantage isn't a shortcut, H11 that it isn't just augmentation PACT gets and B6 doesn't (2026-10-05, ADR-0019 ambiguity-resolution log: RustMAE's supervised-training augmentation practice couldn't be confirmed from available full-text access, so B6 stays un-augmented per item 4's "resolve in B6's favour" — which makes this confound a live risk for PACT specifically, since PACT's own `datasets/augment.py` (T-059) exists and could get wired in). H10 rides on H1's own 100%-fraction run — reported as a bonus finding if it holds, with its MDE. The Holm–Bonferroni family (§6) is `{A1–A12, SC1–SC4, H8}`.

*(2026-09-07, ADR-0032: reverted the ADR-0031 restructure that made H2–H9 primary and H1 exploratory. H1 is primary again, H2–H10 secondary.)*
*(2026-10-05: added A12/H11 — PACT-with-augmentation-disabled — so a PACT-vs-B6 gain is attributable to the architectural levers (L1–L6) rather than to augmentation B6 structurally cannot have applied an equivalent of (see ADR-0019 ambiguity log). Added before the T-070 freeze; no model result of any kind has been observed yet (T-069's real budget has not launched).)*
*(2026-10-07, SUPERSEDES the line above: real Table 10 content confirmed (ADR-0019 ambiguity log) — B6 is no longer structurally un-augmented, it now carries a radiometric-jitter equivalent. A12/H11's purpose is unchanged (confound control so a PACT-vs-B6 gain is attributable to architecture, not an augmentation asymmetry), but A12 is redefined to "PACT restricted to only B6's jitter equivalent," not a blanket disable — see §8's A12 entry for the full redefinition and the dated §12 amendment row. T-069's real B6 results (pooled, 2026-10-06) were already observed before this change — disclosed in §12, not silently applied.)*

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
| **R2** | **GroupKFold by district** | **HEADLINE** — spatial generalization; H1 tested here *(2026-09-07, ADR-0032)* |
| **R3** | **Leave-one-season-out** | **HEADLINE** — temporal generalization; H1 tested here *(2026-09-07, ADR-0032)* |
| R4 | Unseen district × unseen season | **Exploratory** since 2026-09-07 (was the sole headline) — reported with wide CIs where fold cells are non-empty over the realized footprint, else omitted with a recorded reason. Single-digit test cells per fold at the current corpus size. |
| R5 | Train plains → test hills / brown-rust belt | Exploratory — deployment-difficulty upper bound |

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

**Headline balanced accuracy is computed on pooled predictions per (model, regime, seed), not
averaged across per-fold values (2026-10-06 amendment, §12).** Reason: on this corpus's smaller
folds, `balanced_accuracy` degenerates when a fold's test set is single-class or `n=1` (sklearn
computes recall only over classes present in `y_true`, so a single-class fold's score reduces to
that one class's recall — neither a meaningful "0.5 chance" reading nor comparable to a mixed-class
fold's score). Averaging such a fold in as an equal unit alongside a 9-bag mixed-class fold
distorts the regime-level number. Pooling first — concatenating every fold's test predictions
within a (model, regime, seed) via the existing `pool_paired_decisions` (§6, already used to pool
McNemar's paired decisions "for power") before computing `balanced_accuracy` once on the pooled set
— resolves this by construction whenever the regime as a whole has both classes represented (true
here), and is the same principle already governing this document's statistical tests, not a new
one. Applies identically to B6 and PACT (ADR-0019 fairness) and to every future benchmark model.

## 6. Statistical protocol

**Seeds:** ≥5 per model × regime × fold. Results reported as mean ± sd. **Single-seed results are never reported as headline numbers** — `aggregate_seeds` raises below 5.

**Tests:**

| Test | Use | Notes |
|---|---|---|
| McNemar (continuity-corrected) | Paired accuracy differences | On **pooled** paired decisions across folds, for power |
| Paired bootstrap, 10,000 resamples | Any metric difference | **Resamples spatial blocks, not bags** — bag-level resampling inflates significance under spatial autocorrelation. No bag-level fallback exists in the API. |
| DeLong | AUC differences | |
| Holm–Bonferroni | Across the ablation family | Family fixed in advance: {A1…A12, SC1…SC4, H8}. Running 12 ablations and reporting the significant ones is p-hacking. |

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
| A12 | PACT restricted to only B6's radiometric-jitter equivalent (`datasets/augment.py`'s `radiometric_jitter`, applied to SAR+optical channels only — not PACT's full augmentation suite) | — |

**A12, unlike A1–A11, is not a lever ablation** — it is a confound control (H11, §2), the same class as the shortcut audit (H9): it exists to attribute PACT's gain correctly, not to measure an architectural contribution. **Redefined 2026-10-07 (T-124, dated amendment, §12) — superseding the 2026-10-05 definition.** B6 is no longer un-augmented: real Table 10 content from the RustMAE paper, confirmed this date (ADR-0019's ambiguity log), showed a real "sample enhancement" (flip/rotation/color-jitter) ablation, and B6 now carries the applicable equivalent (`radiometric_jitter` on its SAR/optical channels — flip/rotation have no analogue over B6's scalar time-series representation, documented in ADR-0019, not silently dropped). A12 must therefore match PACT to **exactly that same narrow equivalent**, not a blanket "no augmentation" arm — otherwise A12 would no longer isolate the architectural levers; it would reintroduce the asymmetry it exists to close, just in the opposite direction (PACT handicapped below B6's real augmentation level instead of above it).

**Governing decision for T-084 (recorded now, pre-freeze, since no code to implement it exists yet):**

- **Role.** Augmentation (`datasets/augment.py`: `speckle_perturb`, `radiometric_jitter`, `temporal_subsample`, `tau_jitter`, `modality_dropout`) is used for PACT **as a regularizer**, and must be reported that way — never as a device that increases effective sample size. It is justified here specifically because the real corpus is tiny (24 bags, several folds with single-digit train splits), which is exactly the regime where a regularizer earns its keep, and because the primitives are physically motivated rather than generic noise: `speckle_perturb` matches real SAR multiplicative-noise statistics, `tau_jitter` mimics genuine sowing-date estimation error, `temporal_subsample` exposes the model to the sparse-revisit condition it must actually handle at inference. It is leakage-safe by construction (`augment_sequence` is split-gated — a no-op outside `split="train"` — and seed-reproducible, T-059).
- **Does not touch MDE or label scarcity.** A bag is still one label regardless of how many augmented views its instances get — augmentation creates no new independent samples. **Never report or imply that augmentation shrinks the minimum detectable effect or relieves label scarcity (§6); doing so would be a real overstatement a reviewer should catch.**
- **Confound control: A12/H11 (above).** This is why A12 was added before the freeze — without it, a PACT-vs-B6 gain with augmentation wired into only one model is inseparable from an augmentation effect rather than an architectural one.
- **Interaction with H8 (decimation study, §9) — see that section's own caveat below**, added the same day: `temporal_subsample` trains PACT on sparse revisit directly, which can inflate H8's flatter-degradation-curve finding independent of the continuous-time architecture itself.
- **Noise levels are tuned on validation folds only**, never on test — standard leakage discipline (§4), restated here because an over-strong augmentation setting can destroy genuine rust signal (subtle to begin with) rather than just regularizing it, so this isn't a free parameter to set casually.

**Additive sequence:** B6 → +L1 → +L2 → +L3 → +L4 → +L5 → +L6 → B9. Cumulative curve reported.

**Interaction term.** `Σ(individual leave-one-out deltas) − (total B6→B9 delta)`, reported explicitly. L2 and L5 both attack the phenology confound, so their combined gain will be less than the sum of their individual gains. Reporting the sum as if additive would be double-counting.

**Implementation constraint.** Every ablation is a **config flag**, never a code fork. `configs/ablation/A*.yaml`.

## 9. Revisit-decimation study (H8)

**Part 1 — observed-regime comparison.** Compare performance on seasons under the 2-satellite 6-day regime against seasons under the 1-satellite 12-day regime, controlling for district and severity distribution.

**Part 2 — controlled decimation.** Take 6-day-regime seasons; synthetically decimate acquisitions to simulate 12-day and 18-day sampling. Measure the accuracy degradation curve for PACT and B6.

**Reported outcome.** Degradation slope with CI for each model, and the difference in slopes with a CI. Hypothesis: PACT's curve is flatter, because B6 must fabricate values at missing times while PACT attends over fewer real tokens.

**Augmentation confound (2026-10-05).** If PACT's training uses `temporal_subsample` (§8's A12/H11 note, `datasets/augment.py`), it is directly trained on sparse-revisit exposure — which could make its degradation curve flatter *because it was trained for this condition*, not because the continuous-time architecture inherently handles sparse revisit better. That would muddy H8's own hypothesis (the claim is architectural, not "we trained for the test"). **Run H8 with `temporal_subsample` disabled for PACT as well** (a `configs/ablation/`-style flag, not a code fork, same as every other ablation here), or report both the augmented and unaugmented degradation curves side by side if both are already available from other runs — either way, H8's reported slope difference must not be confounded with training-time exposure to the exact condition being tested.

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
- **(Amendment 2026-09-15, OBS-034)** Per-fold-exact-mask vs. mask-precision-open parcels — the wheat
  mask is a real per-fold classifier only for R2/R4's held-out (test) district; R1/R3 folds and any
  train-district composite under R2/R4 still see the un-refit, held-out-district-inclusive mask. Every
  R1/R3 headline number, and every R2/R4 number's train-side contribution, carries this caveat —
  cross-reference `03-PHASES.md` P5 entry and `PROGRESS.md` OBS-034 in the same report. Same
  forward-visibility class as the fallback-anchored-parcels stratum above and the Ambala/2024 exclusion.
- **(Amendment 2026-09-17, OBS-039 follow-up)** B1/B2's `slice1_karnataka` real numbers are **"verified
  as strongly as the current evidence allows," not closed** — a scripted diff proved determinism of two
  independent post-OBS-039-fix runs, but no byte-level diff of the raw `ndvi`/`redsi` values against the
  pre-fix featurestore is possible, because the pre-fix partitions were overwritten by the rebuild before
  a snapshot was taken (see `WORKFLOW.md`'s new anti-pattern entry, added the same day so this doesn't
  recur). Every citation of B1/B2's real numbers carries this caveat until an independent, snapshot-backed
  rebuild supersedes it. Cross-reference `PROGRESS.md` OBS-039. Same forward-visibility class as the
  Ambala/2024 exclusion and the per-fold-mask stratum above.

## 12. Amendments

Any change after `benchmark-locked` is recorded here with date, reason, and whether results had been observed at the time.

| Date | Change | Reason | Results observed? |
|---|---|---|---|
| 2026-08-18 | §1 primary hypothesis reframed from head-to-head superiority (PACT > B6 by ≥5 pts) to label efficiency (PACT reaches B6's 100%-label balanced accuracy at a smaller label fraction, 2-pt non-inferiority margin, one-sided paired bootstrap). Original claim demoted to secondary **H10** (§2), unchanged in substance. | Gate G1 fallback B (`00-PROJECT-BRIEF.md` §9), invoked after fallback A (broaden geography, T-105) was genuinely executed and confirmed structurally unable to close the label-budget gap (0 matched negatives, unchanged). See ADR-0029, `PROGRESS.md` T-105/T-106. | **No** — Phase 5 (B6 training, Gate G5) has not started; no model result of any kind has been observed. |
| 2026-09-07 | §1 primary result **escalated from label efficiency (fallback B) to ablation-primary (fallback C)**: the primary family is now the leave-one-out ablations A1–A11 (H2–H7), the additive B6→B9 sequence + interaction term, the decimation study (H8), and the shortcut audit (H9), evaluated on R2/R3; R4/R5 become exploratory. H1 (label efficiency) and H10 (head-to-head) both demoted to exploratory — computed on the same runs, reported only if the realized bag count gives them power, always with MDE. §2 retitled "Hypothesis family" and restructured. | Gate G4 established that fallback B is un-constructible on this corpus: `build_bags` on real parcels → 1 bag in the pilot footprint; ≤116 moderate+ positives nationwide before parcel intersection; 0 strict matched negatives; R4 × 5-fold × 5-fraction at a 2-pt margin cannot be populated. See ADR-0031, `PROGRESS.md` "T-106 addendum" + "G4 evaluation". | **No** — Phase 5 has not started; no model result of any kind has been observed. |
| 2026-09-07 (later) | **Fallback C reverted; fallback B re-instated with lighter parameters** (ADR-0032, supersedes ADR-0031). §1 primary = H1 label efficiency again; §2 back to "Secondary hypotheses" with H2–H10 secondary. **Headline regimes R2 and R3 (not R4)**, tested separately; R4/R5 exploratory. **Label fractions {100, 50, 25}%** (was {100,75,50,25,10}). 2-pt non-inferiority margin unchanged. Negatives: relaxed pool + covariate-balance report (strict matched abandoned as structurally empty — ADR-0012's own relaxed-pool clause). | Task T-116 fixed the label pipeline at source (multi-district prose explode, district aliases, last-token geocoding, table-column severity): positives at district precision 37 → **150** (109 moderate+), across **80 districts / 117 (district,season) cells / 8 seasons** — enough for a real label-efficiency study under R2 and R3. Strict matched negatives still 0 (structural, confirmed). See ADR-0032, `PROGRESS.md` "Corpus review" + "T-116". | **No** — Phase 5 has not started; no model result of any kind has been observed. |
| 2026-09-15 | §11 Stratified reporting gains a new mandatory stratum: per-fold-exact-mask vs. mask-precision-open parcels (OBS-034). Not a change to the primary metric, split definition, threshold, or seed count — an added reporting requirement so every P5/P5+ result surfaces a known, documented data-quality gap rather than pooling over it silently, same doctrine as the existing fallback-anchored-parcels stratum. | Operator entered P5 (2026-09-15) with OBS-034 accepted as an open, forward-visible limitation rather than fixed first (the general per-`(regime,fold)` mask refit needs CDSE/SNAP composites across the full 19-district × 8-season production footprint — at the real, just-measured throughput this is weeks of compute, not something to fix before P5 entry). See `PROGRESS.md` OBS-034 and `03-PHASES.md` P5 entry. | **No** — Phase 5 is entered by this amendment; no model result has yet been produced under it. |
| 2026-09-17 | §11 gains a new mandatory stratum: B1/B2's real `slice1_karnataka` numbers carry a permanent "verified, not closed" disclosure — no byte-level pre/post diff was possible across the OBS-039 featurestore rebuild (pre-fix partitions overwritten before a snapshot existed). Not a change to primary metric, split definition, threshold, or seed count — a disclosure requirement, same doctrine as OBS-034's stratum. | OBS-039's fix required rebuilding the real featurestore; the operator asked, after the fact, whether the "byte-identical" claim was an actual diff or an inference — it was a real rerun plus a manual visual comparison against a transcript-only prior output, not a scripted diff, because the pre-fix files no longer existed to diff against. `WORKFLOW.md` gained a matching anti-pattern entry the same day so a future rebuild snapshots first. See `PROGRESS.md` OBS-039. | **Yes** — B1/B2's real numbers were already observed (T-065, then reconfirmed post-fix) before this amendment; the amendment adds a disclosure requirement about their verification strength, not a change to how they are computed, selected, or reported (R10 unaffected — no threshold, seed, or fold was touched to produce or flatter this result). |
| 2026-10-05 | §2 gains **H11** (PACT's advantage is not attributable to training-time data augmentation) and §8 gains **A12** (PACT with augmentation disabled), added to the Holm–Bonferroni family: `{A1–A11, SC1–SC4, H8}` → `{A1–A12, SC1–SC4, H8}`. Not a change to the primary metric, split definition, success threshold, or seed count — a new confound-control ablation, same class as H9's shortcut audit. | Operator asked (before the T-069 real-budget launch) whether B6 should get an equivalent to any augmentation RustMAE's paper describes. Checked the published paper (ADR-0019 ambiguity-resolution log, same date): full-text access blocked on all 3 available sources, so RustMAE's supervised-training augmentation practice could not be confirmed either way — B6 stays un-augmented per ADR-0019 item 4 ("resolve in B6's favour"). That leaves a real asymmetry risk: PACT has a tested, unused augmentation module (`datasets/augment.py`, T-059) that B6 structurally cannot have an equivalent of. A12/H11 exists so a future PACT-vs-B6 gain is attributable to the architectural levers, not to this asymmetry. See `PROGRESS.md` T-069, ADR-0019 (`docs/adr/04-experiment.md`). | **No** — Phase 5 has not started; T-069's real budget has not launched (only smoke-test-shaped budgets with placeholder metrics so far). |
| 2026-10-05 (later) | §8 gains a governing-decision note for T-084 (augmentation is a regularizer for PACT given the tiny corpus — 24 bags, several single-digit-train folds — never a device claimed to increase effective sample size or shrink the MDE/§6; noise levels tuned on validation folds only, never test). §9 (H8 decimation study) gains a caveat: if PACT's training uses `temporal_subsample`, H8 must be run with it disabled for PACT as well (or both curves reported), since training-time exposure to sparse revisit would confound the "architecture handles sparse revisit better" claim with "trained for the test." Not a change to the primary metric, split definition, threshold, or seed count — clarifying scope/reporting discipline around the A12/H11 addition above, same day. | Operator supplied the reasoning directly (why augmentation helps a tiny corpus as a regularizer; where it can mislead — doesn't add independent samples, confounds attribution without A12, muddies H8 specifically via `temporal_subsample`, can destroy subtle rust signal if over-tuned). Recorded verbatim as the governing decision now, since no code exists yet to apply it (T-084 unbuilt) — the record exists so T-084 doesn't have to re-derive this reasoning later. See `PROGRESS.md` T-069. | **No** — Phase 5 has not started; T-069's real budget launched the same day on a rented A40, but no result from it had been observed at the time this row was written. |
| 2026-10-06 | §5 gains a rule for how headline `balanced_accuracy` is computed: pooled across a regime's folds per (model, regime, seed) via `pool_paired_decisions`, then `balanced_accuracy` computed once on the pooled set — not averaged from per-fold values. Applies identically to B6 and PACT and every future model; not a change to the primary metric's identity (still balanced accuracy), the split definitions, the success threshold, or the seed count. | T-069's real B6 run (18 real folds) surfaced that 5/18 folds (28%) have a single-class or `n=1` test set, where per-fold `balanced_accuracy` is a degenerate or near-coin-flip number (sklearn scores only the class present in `y_true`) — averaging these folds in as equal units alongside large, mixed-class folds materially distorts the regime-level mean-of-fold-means number (e.g. R2 read 0.725±0.206 by naive fold-averaging vs. 0.583±0.042 pooled; R2's naive number was inflated specifically by the one `n=1` fold scoring a trivial 1.0). The pooled rule is not a new invention — it extends this document's own existing "pool across folds for power" principle (§6, already used for McNemar) from the significance test to the headline metric itself, decided on that principle alone and applied before seeing whether it helped or hurt either model. See `PROGRESS.md` T-069 ("Degenerate single-class test folds" finding) and `pact.evaluation.aggregate.pool_paired_decisions` (ADR-0021, pre-existing, unmodified). | **Yes** — B6's real numbers (T-069, 2026-10-06) were already observed, under both the old (naive fold-average) and new (pooled) methods, before this amendment was written; the pooled number is **lower** for R2 (0.583 vs. 0.725) and effectively flat for R3 (0.558 vs. 0.586) — the change was not selected because it favoured B6, and B6 itself was not retrained or tuned to produce either number. |
| 2026-10-07 | §8's A12 redefined from "PACT with training-time data augmentation disabled" to "PACT restricted to only B6's radiometric-jitter equivalent." §2/§9's H11/H8 text gains a superseding note. Not a change to the primary metric, split definitions, success threshold, or seed count — A12/H11's confound-control purpose is unchanged, only what the ablation arm consists of, because B6 itself is no longer un-augmented (see the ADR-0019 entry this amendment is paired with). | A fresh, operator-prompted search surfaced real, citable Table 10 content (RustMAE paper) that the 2026-10-05 entry's blocked full-text access could not confirm: a real "sample enhancement" (flip/rotation/color-jitter) ablation exists in the paper. B6 gains `radiometric_jitter` (T-059, already built, reused as-is) on its SAR/optical channels as the applicable equivalent of "color jittering" — flip/rotation have no analogue over B6's scalar-time-series representation (documented, not silently dropped, ADR-0019). With B6 no longer at zero augmentation, leaving A12 as a blanket "no augmentation" arm would reintroduce the exact asymmetry A12 exists to close, in the opposite direction. See `PROGRESS.md` T-124, ADR-0019 (`docs/adr/04-experiment.md`, same-dated entry). | **Yes** — B6's real T-069 results (pooled, 2026-10-06) were already observed before this decision; T-069 is being re-run with jitter-equipped B6 as its own dated, disclosed amendment (see `PROGRESS.md` T-124), not silently substituted for the existing numbers. |
| 2026-10-08 | **Narrow relaxation of the benchmark-before-PACT ordering** (`CLAUDE.md` section 3 constraint 2, ADR-0019): PACT *code* (M13 modules T-076 to T-079, their interfaces, unit tests on synthetic fixtures, a structural parameter-count check against B6) may be written before T-070 freezes B6. PACT *results* may not. Until `benchmark-locked` exists it is forbidden to: run PACT on any real fold, tune any PACT hyperparameter, make any PACT-vs-B6 comparison, or implement the A12 ablation config (it depends on B6's final jitter setup). B6, its config and its tuning budget are not touched. **Enforced, not promised:** every PACT training or evaluation entry point on real folds raises unless the git tag `benchmark-locked` exists (`core.manifest.require_benchmark_locked`, with a test that fails if the guard is removed). Not a change to the primary metric, split definitions, success threshold or seed count. | Time constraint (operator). **Disclosure for the paper:** PACT's code (T-071 to T-079) was written while B6 was not yet frozen; the B6 jitter-fix rerun (T-069 rerun) was still in flight. The control that matters for the bias concern is that no PACT number exists before the lock. | **Yes, for B6 and shortcut numbers only** (pre-jitter T-069 B6 results, SC2/SC3 audit numbers). **No PACT result of any kind** has been observed. |
| 2026-10-08 (later) | **Benchmark lock WAIVED by the operator** (supersedes the 'results may not' half of the 2026-10-08 code-before-freeze row above). PACT may now be trained and evaluated on real folds before T-070 freezes B6, without the git tag `benchmark-locked`. Implemented as an explicit, visible waiver, not a fake tag: `cfg.protocol.benchmark_lock_waiver` (non-empty string naming this amendment) is honoured by `core.manifest.require_benchmark_locked`, which logs a WARNING on every use; the guard still raises when the waiver is absent. **Conditions that stay in force:** (1) B6, its config, its tuning budget and its rerun are not touched or re-run in response to any PACT number; (2) PACT gets the same tuning budget as B6 (ADR-0021: 30 Optuna trials, 5 seeds, same folds, same pooled-prediction reporting rule of section 5); (3) hyperparameters are tuned on validation folds only, never on test; (4) every PACT run is reported, not the best one; (5) the primary metric, split definitions, success threshold and seed count are unchanged; (6) H10 and every PACT-vs-B6 statement is reported with its minimum detectable effect and carries the disclosure below. | Operator instruction (time). **Disclosure for the paper:** PACT was developed and its results observed while B6's jitter-fix rerun (T-069 rerun) and T-070 freeze were still open, so the benchmark-before-model bias control of `CLAUDE.md` section 3 constraint 2 / ADR-0019 does NOT hold for this study. Any 'PACT vs B6' result must say so. | **Yes, for B6 and shortcut numbers** (pre-jitter T-069, SC2/SC3). No PACT result had been observed when this amendment was written. |

---
| 2026-10-08 | **Corpus of record fixed (T-125 withdrawn, T-127 applied).** The primary corpus for every headline number is the **24-bag Karnataka corpus** (Dharwad, Belgaum, Gadag, Bagalkot; seasons 2019-2024; `label_binary` 12 positive / 12 negative, `is_positive` 13/11). Slice 2 (Maharashtra, 6 bags) is a **separate pool that is never trained on and appears in no fold**: it has 0 `label_binary` positives (its 4 positive bags are severity 2 = LOW, ADR-0010: 0 ABSENT, 1 TRACE, 2 LOW, 3 MODERATE, 4 SEVERE), so recall is undefined there and a merge would create a region shortcut. The slice1+slice2 merge draft (T-125) is withdrawn; the R2/R3 'merged primary' table in it never took effect. Labels were corrected by dated, source-quoted corrections (`configs/data/groundtruth_corrections.yaml`, 10 corrections, 57 records, 45 quarantined with reason codes; Belgaum/2020 TRACE -> explicit negative); bags gain `scope_inferred`. Folds regenerated once: R1 5, R2 4, R3 6, R4 3, R5 0 (no region set), **18/18 leakage audits PASS**. Two corrected-label candidate bags are excluded because the frozen feature store holds no rows for their parcels (a refetch moved the inputs of existing bags and was not adopted). | The corrections change which bags exist (24 -> 24, not the same 24) and one label. Stated here, not edited into section 1/4, because R8: the primary metric, split definitions, success threshold and seed count are NOT changed — only the corpus they are applied to is recorded. | **Yes** — pre-correction B6 (T-069 pre-jitter), SC2, SC3 had been observed; the corpus changes were made to fix verified source-text errors, not to change a result. |
| 2026-10-08 | **Shortcut-audit floor (T-126 landed).** (1) SC1/SC4 are registered as **B3-family CPU XGBoost models**; SC1 is weather-only and excludes every date-monotone column (`conducive_hours_cum`; `tau_gdd` and the `n_obs_*` counts never enter), SC4 keeps the `n_obs_*` counts. ADR-0027's table wording 'Weather + date only' for SC1 is recorded as a corrected discrepancy (weather-only is the intent; date is SC3's input). (2) **SC3 (date-only: `tau_start`, `tau_end`, day-of-year of the window; logistic regression, `C=1.0`, scaler fit on train only, no tuning) is the floor to beat.** Observed on the final corpus, pooled balanced accuracy (bag-bootstrap 95% CI): **R1 0.833 [0.67, 0.97], R2 0.792 [0.61, 0.94], R3 0.833 [0.67, 0.97], R4 0.875 [0.63, 1.0]**; SC1 0.46/0.54/0.42/0.38, SC2 0.54/0.42/0.42/0.38, SC4 0.67/0.46/0.50/0.38 — only SC3's interval excludes chance. For each headline regime (R2, R3) a model's 100%-label balanced accuracy must exceed SC3's on the same pooled decisions (paired comparison) before it is credited as detecting rust; a model that does not is reported as 'not distinguishable from, or below, the date shortcut' — B6 and PACT alike. This is in addition to section 1's criterion; it adds a gate, same class as the 2026-09-15 and 2026-10-05 additions. SC3's specification is frozen as stated. SC3 stays in the Holm-Bonferroni family. (3) **What the corpus supports (stated before freezing):** a *descriptive* claim — on this corpus the label is separable by acquisition window alone (every explicit negative comes from a December-to-early-January newsletter, every severity>=3 positive from a January-to-March one; 0 positive/negative pairs share a district-season within +-14 days; the matching report flags reporting-date SMD 1.67) — and a *null* claim — no sensor-, weather-, geography- or metadata-based probe tested (B1-B5, SC1, SC2, SC4 at R2/R3) is distinguishable from chance at n = 24. It does **not** support 'B6 or PACT detects wheat rust', 'PACT beats B6', or label efficiency (H1) unless the model clears the SC3 floor. H1/H10 stay testable and are reported as a positive result only above the floor; otherwise as 'not testable on this corpus'. (4) **H1's fraction design is not operable at this size, stated honestly:** a training fold holds 12-20 bags in R1-R3, so the 25% fraction is 3-5 bags; the label-efficiency curve is reported as measured ('underpowered is a result', section 6), with its MDE. | T-126 draft, landed on the operator's instruction to complete T-070 and Gate G5 (2026-10-08); the operator's separate line-by-line review of the draft text was not recorded. The floor is declared before any PACT number exists so it cannot be moved afterwards (R8/R10). | **Yes** — SC2/SC3/SC1/SC4 and B1-B6 on the final corpus observed before this row; **no PACT result exists** (no PACT run on any real fold at the time of this row). |
| 2026-10-08 | **Gate G5 — benchmark locked (PASS WITH CAVEAT); `benchmark-locked` tag.** What is frozen: B1-B6 on the 24-bag corpus, 18 folds (content hash `49ad36b7cde117ff`, bags sha256 `4484971d70dd...`), 5 seeds, B6 = 6,836,788 parameters (91% of PACT's 7.5M target; PACT must land within +-15%), B6 search = 30 Optuna trials per fold over `epochs` 10-100, `lr` 1e-4..1e-2, `weight_decay` 1e-6..1e-2 (architecture not tuned), radiometric jitter sigma 0.5 dB SAR / 0.01 reflectance on training batches only; pooled-prediction reporting (section 5). **B6 result of record (pooled balanced accuracy, bag-bootstrap 95% CI): R1 0.667 [0.46, 0.84], R2 0.458 [0.26, 0.67], R3 0.375 [0.19, 0.57], R4 0.625 [0.50, 0.88; 6 bags]**; seed-wise mean+-sd R1 0.658+-0.035, R2 0.492+-0.054, R3 0.467+-0.075. All R1-R3 intervals include chance, and **B6 is below the SC3 floor under R2 (diff -0.333, McNemar p = 0.027) and R3 (diff -0.458, McNemar p = 0.006); both stay significant under Holm over the two headline tests.** The lock records the benchmark, it does not certify detection. Criteria status, MDE (0.24-0.34 at pooled n = 24; 0.57-0.63 at R4's 6 bags; per-fold test sets of 1-9 bags carry no power) and the artifacts are in `docs/results/benchmark-locked/` and `PROGRESS.md` 'G5 evaluation'. **Caveats carried by the lock:** (a) G5 criterion 8 (production CDSE+SNAP store; OBS-029 resolved or ascending-only) is **NOT MET and waived by the operator** — the locked numbers are on the GEE pilot store and 97% of its SAR rows are descending-pass; any re-lock on a production store is a new amendment; (b) R5 forms no folds (no region set) and R4 is 6 test bags; (c) B6's per-fold winning hyperparameters were not persisted by the runner (budget enforced by `n_trials`, not logged per fold); (d) the B6 here is not comparable to the pre-jitter T-069 numbers (R2 0.725, R3 0.586 per-fold means) — corpus, jitter and folds all changed and no ablation separates them. | Completion of T-069 (rerun) and T-070 on the operator's instruction. | **Yes** (B1-B6 final-corpus results). **No PACT result existed at the tag.** |
| 2026-10-08 | **Relation to the two same-day waiver rows above.** The `benchmark-locked` tag now exists. As of its commit no PACT run on any real fold exists (`outputs/runs` empty; PACT work is synthetic-fixture code only), so the benchmark-before-model ordering of `CLAUDE.md` section 3 constraint 2 / ADR-0019 **holds as pre-registered for every PACT run started after the tag**; the 2026-10-08 (later) waiver is then unnecessary, and its 'does NOT hold' disclosure applies only to a PACT real-fold run that predates the tag, if one is ever found. Its conditions (B6 untouched, equal budget, validation-only tuning, report every run) remain in force regardless. | Keeps the bias control intact; no PACT real-fold result predates the lock. | No PACT result. |

## Appendix — Pre-Registration Checklist (complete at Gate G5)

- [x] Analysis unit, bag definition, and severity mapping frozen and documented  
  *Frozen 2026-10-08: ADR-0009 (bag) / ADR-0010 (severity, levels 0-4); C-02 documents `is_positive` (any severity) vs `label_binary` (>= 3, the model label); `scope_inferred` added 2026-10-08.*
- [x] Split regimes and fold assignments generated, written to disk, and hashed  
  *Frozen 2026-10-08: 18 folds (R1 5, R2 4, R3 6, R4 3, R5 0 — no region set) in `data/processed/splits/`; content hash `49ad36b7cde117ff`; every fold carries `data_hash`/`config_hash`; 18/18 leakage audits PASS.*
- [x] Negative-sampling matching criteria fixed; balance report produced  
  *Frozen 2026-10-08: Relaxed pool only (strict matched pool = 0, ADR-0012 window, structural); report `tables/negative_balance_report.json`: reporting-date SMD 1.67, flagged — the same confound SC3 measures.*
- [x] Primary metric declared: balanced accuracy under R2 and under R3  
  *Frozen 2026-10-08: Declared in section 1/5; pooled-prediction rule of 2026-10-06.*
- [x] Primary hypothesis and success threshold declared: label efficiency — non-inferior to B6's 100%-label balanced accuracy within 2 pts at the smallest tested fraction, fractions {100,50,25}%, one-sided paired bootstrap, separately under R2 and R3 (fallback B re-instated lighter 2026-09-07, §1, ADR-0032). Lever ablations H2–H9 and head-to-head H10 secondary.  
  *Frozen 2026-10-08: Declared (section 1), with the 2026-10-08 SC3-floor gate and the fraction-operability note.*
- [x] Hyperparameter search budget declared and identical for B6 and B9  
  *Frozen 2026-10-08: 30 Optuna trials per fold, 5 seeds (Q13/ADR-0021) for B6; PACT gets the same by pre-registration.*
- [x] Number of seeds declared: ≥5  
  *Frozen 2026-10-08: 5 seeds (1-5), every model.*
- [x] Multiple-comparison correction declared: Holm–Bonferroni over {A1–A12, SC1–SC4, H8}  
  *Frozen 2026-10-08: Declared; SC3 stays in the family.*
- [x] Minimum detectable effect computed for the actual label budget  
  *Frozen 2026-10-08: `tables/mde.csv`: 0.24-0.34 at pooled n = 24, 0.57-0.63 at R4 (6 bags); per-fold test sets of 1-9 bags carry no power. Computed for the actual bag budget, not the 120-bag planning figure.*
- [x] Fallback ladder for Gate G1 declared and, if triggered, invoked and recorded  
  *Frozen 2026-10-08: G1 fallback B (label efficiency, lighter) invoked and recorded (ADR-0032).*
- [x] Leakage-control checklist reviewed and signed off  
  *Frozen 2026-10-08: Reviewed: 18/18 per-fold audits PASS on the regenerated folds, T-055/T-056 suites pass. **Sign-off = the operator's instruction of 2026-10-08 to complete T-070; no separate sign-off was recorded.***
- [x] B6 ambiguity resolutions documented, all chosen in B6's favour  
  *Frozen 2026-10-08: ADR-0019 ambiguity log, resolutions in B6's favour (incl. the 2026-10-07 radiometric-jitter resolution).*
- [x] Metric registry frozen  
  *Frozen 2026-10-08: `METRIC_REGISTRY` is pinned by `tests/unit/evaluation/test_metrics.py`.*
- [x] This document committed and tagged `benchmark-locked`  
  *Frozen 2026-10-08: Committed and tagged `benchmark-locked` (2026-10-08) — see section 12.*
