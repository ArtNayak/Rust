# 00 — Project Brief

## 1. What this is

**PACT** — Phenology-Anchored Cross-modal Transformer for wheat rust detection from Sentinel-1 SAR and Sentinel-2 optical time series over North Indian wheat belts.

A retrospective, software-only remote-sensing study. No field campaign, no hardware, no live season dependency, no satellite tasking. Everything is built on free archived data and India's existing institutional rust-surveillance records.

## 2. The scientific claim

> A SAR–optical fusion model that (a) ingests irregularly sampled observations natively, (b) anchors its temporal axis to crop phenology rather than the calendar, (c) learns under multiple-instance supervision matched to village-level label granularity, and (d) predicts ordinal severity rather than a binary class, **reaches the balanced accuracy of a state-of-the-art-equivalent spatiotemporal fusion transformer — trained on the same data under the same splits — using a stated smaller fraction of the training label budget, demonstrated separately under spatial holdout (unseen districts) and temporal holdout (unseen seasons).**

Everything in this repository exists to make that claim either true and demonstrated, or false and honestly reported.

**Re-instated 2026-09-07** (Gate G1 fallback B, lighter parameters, §9; ADR-0032, supersedes ADR-0031; `PROGRESS.md` "Corpus review" + "T-116"). Fallback B (label efficiency, ADR-0029) had briefly been escalated to fallback C (ablation-primary, ADR-0031) when the geolocatable positive-bag population looked un-constructible. Task T-116 fixed the label pipeline at source — positives at district precision went from 37 to **150 (109 moderate+), across 80 districts and 8 seasons** — restoring B as a real study. Its design is **lightened** to what that corpus supports: headline regimes R2/R3 (not R4), label fractions {100,50,25}%. The original head-to-head superiority claim stays secondary (§3 SC-7).

## 3. Success criteria

### Primary
**PACT (B9), trained on a fraction of the training label budget, reaches the re-implemented benchmark's (B6) full-label-budget balanced accuracy — non-inferior within 2 percentage points, one-sided paired bootstrap over spatial blocks, at the smallest of {100%, 50%, 25%} label fractions where this holds, across ≥5 seeds — demonstrated separately under R2 (GroupKFold by district) and R3 (leave-one-season-out).** (Fallback B, re-instated lighter 2026-09-07 — see `docs/06-EXPERIMENT-PROTOCOL.md` §1, ADR-0032. R4/R5 exploratory only, per corpus size.)

### Secondary
| ID | Criterion |
|---|---|
| SC-1 | Each of the six levers (L1–L6) has a measured individual contribution with a confidence interval (ablation matrix) |
| SC-2 | PACT's accuracy degradation under revisit decimation is significantly flatter than B6's |
| SC-3 | PACT beats all four shortcut baselines (SC1–SC4) by a stated margin |
| SC-4 | Per-severity-band recall reported for all bands; severity floor characterized |
| SC-5 | Generalization gap (R1 − R2, R1 − R3) reported as a headline number |
| SC-6 | Full pipeline reproduces from a clean checkout via one script |
| SC-7 | *(original primary, demoted 2026-08-18)* PACT (B9) exceeds B6 by ≥5 pts balanced accuracy at the full label budget (paired bootstrap + McNemar, ≥5 seeds) — reported as a bonus finding if it holds, with its MDE |

### Acceptable failure
If no tested label fraction reaches non-inferiority under R2 or R3, the project reports **the full label-efficiency curves** (balanced accuracy vs. fraction, both models, both regimes) with the MDE, plus the ablation matrix as the substantive result, and states plainly where the study was underpowered. Reached only after the full protocol runs — never by giving up early.

## 4. The six levers (what the accuracy gain is supposed to come from)

| ID | Lever | Mechanism | Ablation |
|---|---|---|---|
| **L1** | Irregular-sampling-native encoding | Continuous-time attention bias + availability masking; no gap-filling | A1: fixed-grid resample + linear fill |
| **L2** | Phenological (thermal-time) anchoring | Positional encoding on GDD-since-sowing; windows in GDD-equivalents | A2: calendar-day axis |
| **L3** | Multiple-instance learning | Gated-attention MIL over parcels within a survey unit | A3: hard label broadcast + mean pool |
| **L4** | Ordinal severity head | Rank-consistent CORN head over K=5 severity levels | A4: binary cross-entropy head |
| **L5** | Peer + self reference normalization | Residuals vs. matched-phenology neighbours and vs. own trajectory | A5: absolute features only |
| **L6** | Structured cross-modal MAE pretraining | Date-block + modality masking; cross-modal translation objective | A6: vanilla MAE; A7: no pretraining |

Levers are **hypotheses**, not features. A lever that shows no gain is a reportable negative result, not a bug to fix.

## 5. In scope

- Retrospective detection of **moderate-to-severe** wheat rust (yellow and brown) for Rabi seasons 2018-19 through 2025-26.
- North Indian wheat belt: Punjab and Haryana primary; Himachal/Uttarakhand foothills and MP/eastern UP as held-out generalization sets.
- Sentinel-1 GRD (IW, VV+VH), Sentinel-2 L2A, ERA5-Land meteorology, Copernicus DEM.
- Ground truth from ICAR-IIWBR Wheat Crop Health Newsletters, cross-checked with RustTracker.org.
- Severity-graded per-parcel risk maps with uncertainty and reliability masking.

## 6. Explicitly out of scope

Do not build these. Do not scope-creep into them. If a task seems to require one, stop and ask.

| Out of scope | Why |
|---|---|
| Pre-symptomatic / latent-period detection | C-band SAR and multispectral optics physically cannot support the claim |
| Hyperspectral (PRISMA/EnMAP/EMIT) | Deliberately removed in the v3 pivot; tasking-dependent and season-gated |
| Rust *type* discrimination as a primary claim | Type is an auxiliary label only |
| Forecasting as the headline task | A 14-day forecast head exists as a multi-task regularizer and secondary comparability point only |
| Yield-loss estimation | Different labels, different validation, different paper |
| Any hardware, IoT, or sensor node | v1 KrishiDrishti scope, abandoned |
| Web app, dashboard, mobile UI, farmer advisory delivery | Not a deliverable. Outputs are GeoTIFF/GeoPackage + figures |
| Real-time or operational deployment | Retrospective study only |
| Model serving, API, containerized inference service | Not a deliverable |
| Comparing our number to RustMAE's published 87.23% | Invalid comparison — see §7 |

## 7. Non-negotiable scientific constraints

1. **No cross-dataset comparison.** RustMAE's published 87.23% is 14-day *forecasting* on 1,847 Chinese samples. It is never placed head-to-head with a PACT detection number. The only valid comparator is B6, re-implemented and trained on our data.
2. **Benchmark first.** Phase 5 completes and B6's numbers are locked before Phase 7 begins.
3. **No gap-filling in PACT.** Interpolation exists only inside B6, where it is part of what B6 is.
4. **Fold-aware preprocessing.** Masks, phenology fits, neighbourhoods, normalization stats, and pseudo-labels are computed per fold from training data only.
5. **Balanced accuracy, not accuracy.**
6. **Shortcut audit before headline results.**
7. **Pre-registration is frozen** once any model result is observed.

## 8. Known hard constraints

| Constraint | Consequence |
|---|---|
| **Label scarcity** | Moderate+ positives plausibly 50–250. Gate G1 requires ≥300 bags with ≥80 moderate+. Below that, invoke the fallback ladder (§9). |
| **Statistical power** | With ~200 test bags per fold, minimum detectable net gain is ~8 points. Pooling paired decisions across folds to ~800 brings it to ~3.5. This is why ≥600 total bags matters. |
| **Sentinel-1 sampling heterogeneity** | 6-day (2-sat) pre-Dec 2021; 12-day (1-sat) Dec 2021 → May 2025; 6-day again after; further C/D transition mid-2026 with a 1-day shift. This is a real domain shift across seasons — and it is what makes L1 testable. |
| **Label granularity** | District/village, not pixel. Drives the MIL formulation (L3). |
| **Stress non-specificity** | Rust is not the only stressor degrading canopy signal. Must be addressed in Phase 2 label collection, not at write-up. |
| **SAR preprocessing throughput** | The real critical path, not GPU time. Budget 1–2 TB scratch, start acquisition day one. |

## 9. Fallback ladder (Gate G1)

If Phase 1 yields fewer than 300 usable bags or fewer than 80 moderate+:

| Order | Fallback | Effect on claim |
|---|---|---|
| **A** | Broaden geography to all rust-reporting Indian states | Claim unchanged; heterogeneity increases |
| **B** | Reframe primary claim to **label efficiency**: PACT reaches B6's accuracy using a stated fraction of labels | Different but publishable claim; same code, different experiment |
| **C** | Make the **ablation study** the primary result, with wide but honest CIs | Weakest, still valid |

Choose in order. Record the choice and the numbers that triggered it in `PROGRESS.md`.

**Invoked 2026-08-18.** Real Gate G1 numbers (309 usable bags, 116 moderate+, but 0 matched strict negatives vs 164 positives) triggered fallback A, which was executed for real (`PROGRESS.md` T-105) and found structurally unable to close the gap — the matching function was already unrestricted/nationwide, so no amount of geographic broadening could add candidates; the real constraint is ADR-0012's ±10-day sowing-window tolerance against actual newsletter reporting cadence. Escalated to **(B)** (`PROGRESS.md` T-106, ADR-0029): label-efficiency reframing.

**Escalated to (C) 2026-09-07, then reverted to (B) the same day.** The Gate G4 work (ADR-0031) escalated to fallback C after `build_bags` on the pilot parcels yielded 1 bag and the corpus looked structurally short. Task **T-116** then fixed the label pipeline at source (multi-district prose explode, district-name aliases, last-token geocoding, per-row table severity): positives at district precision went from 37 to **150 (109 moderate-or-severe), across 80 districts / 117 (district,season) cells / 8 seasons** (`PROGRESS.md` "Corpus review" + "T-116"). That makes fallback **(B)** — label efficiency — a real study again, so C is reverted (ADR-0032, supersedes ADR-0031). B's design is **lightened** to the recovered corpus: headline regimes R2/R3 (not R4), label fractions {100,50,25}%, relaxed negative pool + covariate-balance report (strict matched still 0 — structural, confirmed by T-116). §2/§3 above and `06-EXPERIMENT-PROTOCOL.md` §1/§2 reflect it. Fallback A is exhausted; C stays on the shelf below B if the lighter B also proves underpowered once real model numbers exist.

## 10. Deliverables

1. PACT implementation, reproducible from a clean checkout with one script.
2. Reusable Sentinel-1/2 → parcel → phenology-anchored feature-store pipeline for Indian agricultural districts.
3. **A structured, machine-readable ICAR-IIWBR rust-surveillance dataset** with normalized severity and geocoded survey units. This does not currently exist publicly and may be the most reused artifact.
4. The B6 re-implementation, released alongside, so the comparison is auditable.
5. Full results package: baselines × splits × seeds, ablation matrix with interaction analysis, revisit-decimation curves, shortcut audit, calibration diagrams, confusion matrices.
6. Severity-graded risk maps with per-parcel uncertainty and reliability masking.
7. Manuscript framed around the six lever hypotheses and their measured effects.

## 11. Timeline shape

16 weeks, 10 phases (P0–P9), 9 gates. See `docs/03-PHASES.md`. Phases overlap; the critical path runs through data acquisition, which starts in P0.

## 12. Reading order for a new session

`CLAUDE.md` → `WORKFLOW.md` → `PROGRESS.md` → this brief → `docs/03-PHASES.md` → `docs/04-TASKS.md` → the module spec for the task at hand.
