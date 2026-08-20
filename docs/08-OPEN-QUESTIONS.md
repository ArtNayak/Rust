# 08 — Open Questions and Defaults

**Purpose: minimize the questions Claude Code needs to ask.**

Every question here has a **pre-selected default**. Claude Code proceeds on the default, records it in `PROGRESS.md` under *Defaults taken without confirmation*, and continues. Only items marked **BLOCKING** stop work.

If a question arises that is not listed here, check the ADRs first — it is probably already decided. If it genuinely is not, add it here with a proposed default, take the default, and flag it.

---

## BLOCKING

### Q1 — Is Sentinel-2 permitted as a model input, or only for masking, phenology, and validation?
**Why blocking.** It changes the achievable accuracy ceiling substantially and determines which paper this is. The v3 proposal contradicts itself: the title, summary, objectives, and methodology describe SAR–optical *fusion*; §5.2 and the risk table commit to SAR-only with Sentinel-2 as a post-hoc validation check.

**Default while unresolved:** **fusion permitted** — `cfg.model.modalities = ["sar","opt","met"]`.

**Mitigation.** ADR-0025 makes this a **config flag, not a code fork**. Configuration B8 (PACT SAR-only) is a first-class member of the experimental matrix, so a SAR-only directive is a supported fallback rather than a restart.

**Note.** Under a strict SAR-only reading, Sentinel-2 use for crop masking and phenology anchoring would also need confirmation, since those are arguably "inputs". If confirmed, masking falls back to a public crop map and anchoring falls back to steps 2–3 of the ADR-0025 ladder.

**Action.** Obtain a one-line written answer from the mentor during P0 (task T-010). If unanswered by the end of P0, proceed on the default and record it.

---

## Non-blocking — proceed on the default

### Q2 — Which specific districts?
**Default.** Primary: 3–5 contiguous Punjab/Haryana districts selected in Phase 1 by ranking districts on (a) number of ICAR-IIWBR rust observations across 2018–2026, (b) Sentinel-1 acquisition density, (c) wheat area fraction. Generalization: 2 Himachal/Uttarakhand foothill districts and 2 MP or eastern-UP districts.
**Selection is data-driven in Phase 1, not chosen up front.** Record the ranking and the choice.

### Q3 — Which Rabi seasons?
**Default.** All seasons with retrievable newsletters, targeting **2018-19 → 2025-26** (eight seasons). This span deliberately covers both the 6-day and 12-day Sentinel-1 regimes, which is what makes the decimation study possible with real data. Drop any season whose newsletter coverage is below 50% of issues; record the drop.

### Q4 — GPU availability?
**Default.** Assume a single 16 GB GPU (T4/L4/RTX 4070 class), available in blocks of a few hours — i.e. Colab Pro or Kaggle. Model scale (ADR-0015) is chosen for this. **All training must checkpoint and resume**, since sessions can be interrupted. Budget ≈250 GPU-hours total.

### Q5 — Disk and scratch space?
**Default.** Assume 1–2 TB scratch available for raw and interim data. If less, process district-by-district and delete raw scenes after the feature store is written for that district — the feature store is small; the rasters are not. Record which raw scenes were deleted so they can be re-fetched.

### Q6 — SNAP available, or pure Python SAR chain?
**Default.** Attempt `pyroSAR` + SNAP `gpt` first (most complete chain). If SNAP is unavailable or fails to install, fall back to `sarsen` + `xarray-sentinel` for terrain flattening and geocoding. **Record which was used in the provenance record** — the two do not produce identical γ⁰ and results are not comparable across them. Do not mix within one study.

### Q7 — Public crop map for the wheat mask?
**Default.** Attempt to source one per season. If unavailable for a season, fall back to the supervised classifier of ADR-0006 with a manually labelled set of ~200 parcels for that season. Record the source per season; report mask accuracy either way.
**Update (T-038, 2026-08-21):** ESA WorldCereal's scaled-final 2021 product is a real, usable source for the 2021 season only (see `PROGRESS.md` T-038). Bhuvan (ISRO) was investigated as an alternative but has no scriptable public download API found this session — noted as a **possible future validation cross-check**, not a primary source.

### Q8 — How many manual labels for the wheat mask, if needed?
**Default.** ~200 parcels per season (~100 wheat, ~100 non-wheat), labelled from the seasonal composite plus the NDVI phenology curve. Hold out 30% for the accuracy report.

### Q9 — ERA5-Land or IMD gridded meteorology?
**Default.** **ERA5-Land** — globally consistent, hourly, freely accessible, and the same product across all districts. IMD gridded data is a cross-check for a subset if convenient, not the primary source. Record that met features are district-scale, not parcel-scale (contract C-05).

### Q10 — Which administrative boundary vintage?
**Default.** A single fixed vintage covering the full study period, chosen in Phase 1 and recorded. Districts affected by reorganization during 2018–2026 are flagged and, if the reorganization is material, excluded with the exclusion recorded.

### Q11 — Instance cap per bag?
**Default.** 64 instances. If a bag exceeds this, sample deterministically by seeded random selection, **applied identically at train and eval**. Record the cap and the fraction of bags affected.

### Q12 — Maximum token sequence length?
**Default.** 128 tokens per parcel-season. If a parcel exceeds it (unlikely at realistic revisit), truncate to the analysis window and record. Never pad beyond real acquisitions.

### Q13 — Hyperparameter search budget?
**Default.** **30 trials** per model, Optuna TPE, over the search space declared in the model config. **This budget is identical for B6 and B9** — this is binding (ADR-0019), not a preference.

### Q14 — Number of seeds?
**Default.** **5.** `aggregate_seeds` raises below this (ADR-0021). If compute permits, 10 — but 5 for every model or 10 for every model; never a mix, since that would give one model a variance advantage.

### Q15 — Where should the analysis window start and end in thermal time?
**Default.** Approximately first-node stage to late grain fill. Set initial bounds from wheat GDD literature in Phase 3, validate against observed NDVI curves, and record the final values in config. Do not hardcode calendar dates.

### Q16 — Emergence GDD requirement for sowing back-projection?
**Default.** Take a value from wheat phenology literature, put it in `core/constants.py` with the source cited, and treat it as a config value. Validate the resulting sowing estimates against any available district records (T-047) and adjust once, recording the adjustment.

### Q17 — Reference incidence angle and cosine exponent?
**Default.** Reference 38°, exponent n=2.0 (standard for vegetated surfaces). Both config values with source comments. Verify the normalization is identity at the reference angle.

### Q18 — Conducive-hours thresholds?
**Default.** 8–15 °C with RH > 90%, per stripe-rust infection epidemiology. Config values with a cited source. Ablated in A8, so if the thresholds are wrong the ablation will show it.

### Q19 — Uncertainty method for risk maps?
**Default.** **MC dropout, 30 passes.** A deep ensemble would be better calibrated but costs 5× training. If the seed runs already exist (they will — ≥5 seeds), reuse them as a free ensemble and report both.

### Q20 — What if non-rust stress labels turn out to be unavailable?
**Default.** Follow the ADR-0027 ladder: (1) discriminating negative class if labels exist; (2) stress-matched negative subset from low-NDVI non-rust-reported parcels; (3) explicit limitations statement. **Attempt (1) in Phase 2 (T-019) regardless** — it cannot be retrofitted after P2, and it would be the strongest single result the project could produce.

### Q21 — What if a district's Sentinel-1 coverage is inadequate?
**Default.** Substitute the next-ranked district from the Q2 ranking rather than accepting sparse coverage. Record the substitution and the coverage numbers that triggered it.

### Q22 — MLflow tracking backend?
**Default.** Local file store at `outputs/mlruns/`. No server, no cloud account, so the project reproduces offline.

### Q23 — What if PACT does not beat B6?
**Default.** **Do not add un-preregistered architecture to chase the number** (ADR-0021, `CLAUDE.md` R10). Run the full ablation and audit suite, and report which levers transferred and which did not, with the ablation table as the substantive result. Report the minimum detectable effect. This is an acceptable outcome (`00-PROJECT-BRIEF.md` §3).

### Q24 — What if the shortcut audit fails (SC1 ≈ PACT)?
**Default.** The audit result **becomes the paper's main finding**. A rigorous demonstration that a published-architecture-class model on this data is substantially learning weather or geography rather than crop signal is a genuine and useful contribution. Report it as such rather than trying to engineer around it.

### Q25 — Manuscript target venue?
**Default.** Not needed to build anything. Write results and figures venue-agnostically (`18-reporting`); formatting is a last-mile concern. Do not let this block any task.

---

## Defaults log

Copy this table into `PROGRESS.md` and append every time a default is taken.

| Question | Default taken | Date | Reversible? | Notes |
|---|---|---|---|---|
| | | | | |

---

## How to add a question

1. Add it here with a **proposed default** — a question without a default is an interruption, not a question.
2. Take the default.
3. Record it in `PROGRESS.md`.
4. Continue.

Only escalate to the user if the item is genuinely blocking: the default would be expensive to reverse **and** the choice materially changes the scientific claim.
