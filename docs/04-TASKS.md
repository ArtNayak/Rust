# 04 — Task Breakdown

Every task has an **ID**, **module**, **dependencies**, **description**, **Definition of Done**, and **ADR references**. Work tasks in dependency order. Do not start a task whose dependencies are not `DONE` in `PROGRESS.md`.

**Universal DoD** — implied for every task, in addition to its specific DoD:
tests written and passing · `ruff` and `mypy` clean · no undeclared files created · data contracts honoured · `PROGRESS.md` updated with plan and actual · committed per `07-CONVENTIONS.md` · relevant checklist in `WORKFLOW.md` Step 5 run.

---

## Phase P0 — Foundation

### T-001 · Repository scaffolding · M01 · deps: —
Create the full directory tree from `01-ARCHITECTURE.md` §4 with `__init__.py` files, `.gitignore` (data/, outputs/, scratch/, `__pycache__`, `.ipynb_checkpoints`, `*.tif`, `*.parquet`, `*.pt`), `README.md`, `notebooks/README.md` stating that notebooks are never imported by `src/`.
**DoD:** Tree matches the architecture doc exactly, file for file. No extra files. `PROGRESS.md` initialized from the template in `07-CONVENTIONS.md`.
**ADR:** 0002

### T-002 · Environment and tooling · M01 · deps: T-001
`pyproject.toml` with pinned dependencies; `uv.lock`; `.pre-commit-config.yaml` with ruff (lint + format) and mypy; GitHub Actions (or equivalent) running tests, lint, and type-check.
**DoD:** `uv sync` reproduces the env from a clean checkout. Pre-commit hooks installed and passing. CI green.
**ADR:** 0001

### T-003 · Config system · M01 · deps: T-002
Hydra config tree per `01-ARCHITECTURE.md` §4. `load_config`, `config_hash` (canonical YAML serialization so hash is stable under key reordering).
**DoD:** Config composes from every group. Hash stable across reordering (tested). Overrides work from CLI.
**ADR:** 0022

### T-004 · Paths, logging, seeds · M01 · deps: T-003
`Paths` derived entirely from `cfg.paths.root` — never `os.getcwd()`. Structured logger tagged with run id. `set_all_seeds` covering Python, NumPy, Torch, CUDA; `seed_worker` for DataLoaders.
**DoD:** Two runs with the same seed produce byte-identical output on a stochastic fixture op. Paths resolve identically from CLI and pytest.
**ADR:** 0023

### T-005 · Types and exceptions · M01 · deps: T-003
All enums and typed aliases from `02-MODULES.md` M01. Exception hierarchy rooted at `PactError`.
**DoD:** Every enum in the module spec exists with the specified members. Exceptions carry structured context (stage, record id, reason code).
**ADR:** 0028

### T-006 · Caching and manifests · M01 · deps: T-004
`stage_is_stale`, `write_stage_manifest`, content hashing, `provenance_record` (config hash + data hash + git commit + env).
**DoD:** Staleness detected correctly on input change, config change, and code change; not triggered when nothing changed. Dataset hash is order-independent.
**ADR:** 0026, 0023

### T-007 · Test harness and fixture generator · M01 · deps: T-005
`tests/conftest.py`; `tests/fixtures/generate.py` producing small synthetic rasters, parcels, observation tables, and bags with a fixed seed.
**DoD:** Fixtures regenerate identically. Fixtures are small enough to commit (<5 MB total). No test touches the network.
**ADR:** 0024

### T-008 · Import-rule enforcement · M01 · deps: T-007
`tests/unit/test_import_rules.py` asserting the dependency rules in `01-ARCHITECTURE.md` §6.
**DoD:** Test fails when a deliberate violating import is introduced. All rules covered: core imports nothing; M02–M08 never import `splits`/`datasets`/`training`/`experiments`; `models` never imports `training`; `evaluation` never imports `models`; `src` never imports `notebooks`.
**ADR:** 0002

### T-009 · CDSE credentials and connectivity · M03 · deps: T-003
Register CDSE account; store credentials via environment variables (never committed); verify with a live STAC query.
**DoD:** Credentials load from env. Live query returns scenes for a test AOI. Failure to authenticate raises a clear, actionable error.
**ADR:** 0003

### T-010 · Mentor clarification (BLOCKING) · — · deps: —
Obtain a written answer to `08-OPEN-QUESTIONS.md` Q1: is Sentinel-2 permitted as a model input, or only for masking/phenology/validation?
**DoD:** Answer recorded in `PROGRESS.md` with date. If unanswered by end of P0, proceed on the default (fusion permitted) and record that decision explicitly.
**ADR:** 0025

**→ GATE G0**

---

## Phase P1 — Ground truth

### T-011 · Newsletter collection · M02 · deps: T-006
Collect all retrievable ICAR-IIWBR Wheat Crop Health Newsletters 2018–2026 into `data/raw/groundtruth/newsletters/` with a source manifest (issue date, volume, URL, retrieval date, checksum).
**DoD:** Manifest complete. Coverage gaps by season explicitly listed. No PDF present without a manifest entry.

### T-012 · Newsletter extractor · M02 · deps: T-011
`extract_newsletter` and `extract_all`. Per-issue extraction confidence. Low-confidence issues routed to a manual-review CSV rather than dropped.
**DoD:** Runs over the full corpus. Extraction confidence recorded per issue. Manual-review CSV produced. Tested against ≥5 issues with hand-verified expected output.

### T-013 · Severity normalization · M02 · deps: T-012
`SEVERITY_VOCAB` (explicit, versioned), `normalize_severity`, `parse_modified_cobb`.
**DoD:** Tested against ≥30 real newsletter severity strings including modified-Cobb forms with host-response letters. **An unmapped term raises; it never defaults to ABSENT.** Mapping documented in the ADR.
**ADR:** 0010

### T-014 · Administrative boundaries · M02 · deps: T-011
Acquire boundary shapefiles at state/district/block level from a single fixed vintage. Record the vintage. Flag districts affected by reorganization during the study period.
**DoD:** Boundaries load, are valid geometries, and are in a recorded CRS. Reorganization-affected districts listed.

### T-015 · Geocoding · M02 · deps: T-013, T-014
`geocode_survey_unit`, `geocode_table`, with `GeocodePrecision` recorded per record.
**DoD:** Every record carries a precision level. A district centroid is **never** treated as a point observation. Unmatched names go to a review list, not to a nearest-match guess.

### T-016 · Temporal validity windows · M02 · deps: T-015
Assign `valid_from` / `valid_to` per record rather than a single instant.
**DoD:** Every record has a window. Window derivation rule documented. Tested on issues with ambiguous survey dating.

### T-017 · RustTracker cross-check · M02 · deps: T-015
`crosscheck_rusttracker`, `agreement_report`.
**DoD:** Agreement rate computed per season and district. Disagreements listed with both sources' values. Cross-check never overwrites the primary label — it is recorded alongside.

### T-018 · Matched negative sampling · M02 · deps: T-016
`build_matched_negatives` (strict), `build_relaxed_negatives`, `matching_report`.
**DoD:** Strict pool satisfies every matching criterion in ADR-0012: same season, same/adjacent district, sowing window ±10 days, same relative orbit where possible, and **explicitly reported "no rust observed"**. Covariate balance table produced. Relaxed pool built and kept separate.
**ADR:** 0012
**Note (2026-08-17):** on the real corpus this task's own matching logic is correct but the strict pool is 0 — traced to T-012's extraction granularity, not this task (OBS-005). See T-104. Not a hard dependency (ADR-0012's relaxed-pool fallback already covers this case honestly); re-run `matching_report` after T-104 lands to see whether it changes.

### T-104 · Per-location extraction granularity · M02 · deps: T-012
Out-of-sequence ID — filed 2026-08-17 against an already-built phase (OBS-005). `extract_newsletter` currently emits one row per state-section per issue; `_districts_in` joins every district/village mentioned anywhere in that section into a single semicolon-joined field (e.g. `"Ambala; found 40S leaf rust incidence...; Hisar; Rohtak; Sonipat"`). Real newsletters routinely report several distinct districts/villages per state paragraph, and several issues carry the data at native per-location granularity already — structured tables (e.g. the Karnataka 26-row village table, the Madhya Pradesh 15-district table, dated multi-village Maharashtra tables) that `pdfplumber.extract_tables()` (already a dependency, no new one needed) can pull directly, keyed by district/village rather than collapsed by state. Extend `extract_newsletter`/`extract_all` to emit one row per district/location where the source structure supports it (table rows, clearly delimited per-location bullets/sentences); prose sections with no such structure keep today's best-effort one-row-per-section behavior, documented not silently dropped.
**DoD:** `district` is never a multi-district semicolon-joined blob when the source text/table actually distinguished separate locations. Tested against ≥3 real corpus issues with table-structured state sections (hand-verified expected row counts per table). `matching_report` (T-018) re-run against the refreshed corpus; the real strict/relaxed pool counts (whatever they turn out to be) are recorded honestly in `PROGRESS.md`, closing OBS-005 — this task's DoD is a correct extractor, not a target strict-pool size. No `05-DATA-CONTRACTS.md` schema change (row *count* changes, not the `district` field's type). No new ADR — same reasoning as T-012 (extraction heuristic is a reversible implementation detail); revisit if implementation turns out to require a genuine methodology decision.

### T-019 · Non-rust stress labels · M02 · deps: T-011
Search state agriculture department and KVK bulletins for recorded non-rust stress events (lodging, terminal heat, aphid, nitrogen deficiency) at district-date resolution.
**DoD:** Availability assessed and recorded. If usable, a `stressed_non_rust` class is built. If not, the finding is recorded and the limitation is registered for the write-up. **This cannot be retrofitted after P2 — it must be attempted now.**
**ADR:** 0027

### T-020 · Bag construction · M02 · deps: T-018
`build_bags` and `label_budget_report`. (Parcel intersection completes after T-041; build against a placeholder parcel set and re-run.)
**DoD:** Bags conform to contract C-02. No parcel in two bags for the same date. Budget report gives counts by severity, season, district, and negative pool.
**ADR:** 0009
**Note (2026-08-17):** see T-104 — worth re-running after it lands, since the strict negative pool it draws on is currently 0 for an extraction-granularity reason, not a matching-logic one.

### T-021 · Label budget analysis and MDE · M02 · deps: T-020
Compute minimum detectable effect for the actual bag count using `minimum_detectable_effect`; compare against the ≥5-point target.
**DoD:** MDE reported for per-fold and pooled test sizes. Gate G1 criteria evaluated explicitly with numbers. If failing, the fallback ladder decision is recorded with reasoning.
**ADR:** 0021

### T-105 · Broaden geography (fallback A execution) · M02 · deps: T-021
Out-of-sequence ID — filed 2026-08-17 against Gate G1's real FAIL (T-021: 0 matched negatives vs 164 positives, geography currently limited to Punjab/Haryana with `configs/region/primary.yaml` districts still `[]` — selection was never actually run). Execute `00-PROJECT-BRIEF.md` §9 fallback A, chosen over B/C by the operator on 2026-08-17: run Q2's data-driven district ranking (rust-observation count × S1 acquisition density × wheat area fraction) over the **full geocoded corpus**, not a Punjab/Haryana-only subset, and widen the primary region beyond Q2's original 3–5-district default until `build_matched_negatives`'s strict pool reaches ≥164 (the real positive count) or the ranking is exhausted. Re-run T-011 collection only if the widened district set needs newsletter coverage the current corpus lacks; otherwise T-011's corpus already covers it (geocoding just wasn't matching outside PB/HR). Re-run T-015 (geocode), T-018 (negatives), T-020 (bags), T-021 (MDE) against the widened set.
**DoD:** `configs/region/primary.yaml`'s `districts` populated from the ranking, with the ranking itself recorded (not just the final list). Gate G1 re-evaluated with real numbers; either it now passes, or a second, harder fallback decision (B/C) is recorded — this task does not get to loop fallback A indefinitely. `PROGRESS.md` updated with before/after G1 numbers.
**ADR:** none — same class as T-104 (implementation/scope decision, not a methodology one); the fallback ladder itself is `00-PROJECT-BRIEF.md` §9, already the governing decision.

### T-106 · Reframe primary claim to label efficiency (fallback B execution) · M16/M18 · deps: T-105
Out-of-sequence ID — filed 2026-08-18 against T-105's real result: fallback A (broaden geography), genuinely executed rather than merely recorded, leaves the matched-negative pool at 0 — `build_matched_negatives` was already unrestricted/nationwide, so no district selection can add candidate matches; the real bottleneck is ADR-0012's ±10-day sowing-window tolerance intersected with real newsletter reporting cadence, a structural property of the corpus, not a fixable extraction or geography gap. Gate G1 still fails on the matched-negative criterion. Operator chose `00-PROJECT-BRIEF.md` §9 fallback **(B)** over (C) on 2026-08-18 (see `PROGRESS.md` T-105 `## Blocked`): reframe the primary claim from "PACT beats B6 head-to-head" (H1) to **label efficiency** — PACT reaches B6's accuracy using a stated fraction of labels. Same code and data, different experimental framing. This task should: draft the reframed primary hypothesis and its statistical test as a **dated amendment** to `docs/06-EXPERIMENT-PROTOCOL.md` §12 (R8 permits this — no model result has been observed yet), update `docs/00-PROJECT-BRIEF.md`'s success criteria to match, and record whether H1 (head-to-head) is dropped or demoted to secondary.
**DoD:** `docs/06-EXPERIMENT-PROTOCOL.md` §12 amendment recorded with date and reasoning; primary hypothesis and its metric/test updated consistently across `00-PROJECT-BRIEF.md` and `06-EXPERIMENT-PROTOCOL.md`; `PROGRESS.md` records the reframing decision. Does not require re-running T-011–T-021 — the label budget itself (309 usable, 0 strict negatives) is unchanged; only the claim built on top of it changes.
**ADR:** ADR-0029 (fallback B, 2026-08-18) → ADR-0031 (escalated to fallback C, 2026-09-07, when B looked un-constructible) → **ADR-0032 (fallback B re-instated lighter, 2026-09-07)** after T-116 recovered the corpus (37→150 district-precision positives). Current protocol §1/§2 + brief §2/§3 describe lighter B: label efficiency, headline R2/R3, fractions {100,50,25}%. See `PROGRESS.md` "Corpus review" + "T-116" + "Fallback B re-instated".

### T-116 · Label-pipeline recovery (district precision + severity) · M02 · deps: T-012, T-013, T-015, T-104
Out-of-sequence ID — filed 2026-09-07, operator-directed, to test whether Gate G1's label starvation is fixable at source before fallback C is committed (see `PROGRESS.md` "Label-pipeline recovery investigation"). Real corpus: 264 positives, 250 geocode, but only **37 reach district precision** (213 stuck at state precision — a state polygon can't intersect specific parcels) and only 17 of those carry a severity string. Two levers:
- **Lever 1 — district-precision recovery.** `extract.py`: explode multi-location `district` strings (`;` / `,` / "and") into one row per candidate location, mirroring T-104's per-table-row pattern; drop clause-shaped tokens (rust/incidence/status/verb words, bare dates, >4-word blobs). `geocode.py`: an explicit `_DISTRICT_ALIASES` exact-lookup (newsletter name → boundary `shapeName`; same class as `severity.py`'s versioned `SEVERITY_VOCAB`, **not** fuzzy matching) for real name mismatches (Ropar→Rupnagar, Bagalkote→Bagalkot, Mehsana→Mahesana, SBS Nagar→Shahid Bhagat Singh Nagar, …), plus a district-level last-token fallback ("Byahatti Dharwad" → try "Dharwad").
- **Lever 2 — severity recovery** (OBS-010). `_find_severity` today only reads the rust mention's own sentence. Add: (a) read a severity/ACI/incidence column from the location tables that already yield per-row districts (T-104's documented ceiling); (b) check the sentence immediately after the rust sentence when it carries no rust term of its own.

**DoD:** `extract.py` explode + clause filter, `geocode.py` alias table + last-token fallback, severity table-column + next-sentence recovery — each with unit tests (including the DoD-style "one row per location", falsifiability on the clause filter, alias hit/miss, table-severity vs section-severity). Full pipeline re-run recorded in `PROGRESS.md` with before/after counts: positives at district precision, of those with severity, and the new district distribution. C-01 unchanged (`district`/`severity_raw` still nullable; more rows, no schema change). No regression in the 717-test suite. `08-OPEN-QUESTIONS.md` — none apply; alias entries are each verified against the real boundary layer and listed in the module.
**ADR:** none — same class as T-104/T-105 (extraction-heuristic + lookup-table choices, reversible, not a methodology decision). The fallback ladder (`00-PROJECT-BRIEF.md` §9) already governs; this task feeds the A/B-vs-C re-decision, it doesn't make it.

### T-117 · Feature-store + bags build for the fallback-B footprint · M03–M12 · deps: T-116, ADR-0032
Filed 2026-09-08. The fallback-B corpus (T-116) has 150 positive observations at district precision across 42 canonical districts / 8 seasons; the 19 districts with ≥2 positives cover 127/150. Build a real feature store + parcels + `bags.parquet` for that footprint so `make_splits` runs on real bags, then build `scripts/06_build_splits.py` (OBS-032) and re-evaluate Gate G4. Runs **per state-slice** (03_preprocess / 04_build_parcels key AOIs by bare district name + need per-season wheat-mask labels — the T-107 pilot pattern), slice 1 = Karnataka N-belt (`configs/region/slice1_karnataka.yaml`). Every artifact provisional (superseded by the Gate-G5 CDSE/SNAP production build).
**DoD:** per slice — real inventory + revisit report; composites; SAR chain run (γ⁰ plausible); wheat mask refit + accuracy report; parcels + QC; feature store validates C-05; `build_bags` produces a real multi-bag `bags.parquet`; counts recorded in `PROGRESS.md`. Then `06_build_splits.py` wires `make_splits → write_folds →` per-fold {mask/phenology/references/normalizer} and the leakage audit runs per regime → Gate G4 re-evaluation with real folds.
**Blocked on (operator):** CDSE credentials **or** GEE project auth (all of `scripts/02–05` needs one); Belgaum wheat-mask training labels; disk headroom on E:.
**ADR:** none new — feature-store/pipeline mechanics are settled (ADR-0003/0004/0005/0006/0008/0013); this is a footprint + execution task, same class as T-107.

### T-119 · GEE seasonal-composite export + open slice-1 seasons to 2018–2024 · M03 · deps: T-117, T-118
Filed 2026-09-08. T-117's slice 1 (Dharwad/Bagalkot/Gadag × {2023,2024}) yielded **4 bags** — the corpus carries ~1 positive per (district, season) cell and the Karnataka positives skew to Rabi 2016-17 … 2020-21. Reaching a multi-regime Gate G4 needs the older seasons, but pre-2023 CDSE S2 is the N0500-reprocessed vintage that tape-stages at ~20 min/scene (~2 days for the slice). **Option B (operator-chosen 2026-09-08):** add a GEE cloud-masked median seasonal composite for the wheat mask — every season becomes cheap, composites are small, and it reuses T-112's already-live-verified GEE plumbing. Composites are for masking/segmentation **only** (ADR-0008 holds — never modelling input); the per-parcel obs still come from `05`'s per-acquisition GEE fetch (no compositing there).
**DoD:** `acquisition/gee.py` gains `gee_seasonal_composite(bbox, start, end, cfg, dest)` — `S2_SR_HARMONIZED` SCL-masked median over the district AOI (13 named bands b02..b12+ndvi+ndre1+ndre2), exported via the existing Drive-export/poll/download path (multi-tile merge), written as a band-named GeoTIFF `04_build_parcels` consumes unchanged; `03_preprocess.py` gets a `--stage composite_gee`; `configs/region/slice1_karnataka.yaml` seasons → `[2018,2019,2020,2021,2022,2023,2024]` (every season the T-038 wheat-mask labels cover for these three districts). Live smoke check on one district-season recorded. Then re-run `04` (mask/segment/bags) → `05` → `06_build_splits.py` → Gate G4 with ≥ enough bags for real R2/R3.
**ADR:** **ADR-0003 second amendment** — extends the GEE exception's scope to the fallback-B slice-1 footprint (Dharwad/Bagalkot/Gadag × Rabi 2018-19 … 2024-25) and adds the masking-only GEE composite; every artifact still provisional, superseded by the CDSE/SNAP production build (the standing G5 criterion).

### T-120 · Per-fold wheat mask + train-pool-restricted district-modal sowing (G4 crit-8 close) · M07/M09/M12 · deps: T-119
Filed 2026-09-11. The 2026-09-11 G4 re-evaluation (`phase-4-gate-reeval`) is PASS WITH CAVEAT with a **split criterion 8**: `06`/`build.py` re-runs `fit_normalizer` and `build_neighbourhoods`/`peer_reference` per real P4 fold, but **not** `fit_wheat_classifier` or the district-modal sowing rung — those carry one `04`/`05` value into all 16 folds. Rules written first as **ADR-0006 third amendment** (mask under a held-out R2/R4 district) + **ADR-0025 second amendment** (modal rung train-pool-restricted per fold, same-season fallback for an empty held-out cell, `NaT` if the season is empty). Both scoped to *provably train-only, not circular* — leakage control, not a generalization project.
**DoD:**
- `phenology/fallback.py` `district_modal_sowing` gains `train_parcel_ids`; per-`(D,S)` mode over train parcels only; empty-cell → same-season train mode (any district); empty-season → `NaT` + `anchor_method="unanchored"` (R7). `splits/build.py` calls it per fold, overrides `sowing_date_est` for every `anchor_method == "district_modal"` parcel before `build_neighbourhoods`. Leakage test: fold-*k* modal unchanged when a val/test direct fit changes, moves when a train one does; empty-cell + empty-season fixtures.
- `parcels/cropmask.py` — `fit_wheat_classifier` already takes `fold_id` + a `fold` label column; slice-1 `04` retrains **leave-one-district-out** (each district's composites ← classifier on the other two) instead of within-district; `mask_fold_id` records the excluded district. Leakage test extended: fold-*k* classifier saw no C-15 label from a fold-*k* val/test cell, fails on a violating fixture.
- Re-run `04` (mask/segment/bags) → `05` (cached) → `06_build_splits.py` → **re-close G4 criterion 8** for real: all four controls (normalizer, references, mask, modal-sowing) demonstrated per fold. Update `PROGRESS.md` "G4 re-evaluation" — criterion 8 from SPLIT to PASS; re-tag.
**ADR:** ADR-0006 third amendment + ADR-0025 second amendment (both landed 2026-09-11, before implementation, per operator direction).
**Note:** full per-fold *re-segmentation* (per-fold parcel geometry + per-fold GEE re-fetch, 16×) stays deferred to the CDSE/SNAP production build — slice-1's LODO-by-district mask is per-fold-exact for R2's held-out district (the test set) and R4; the R2-train / R1 / R3 residual is a third-order geometry effect (C-15 labels never reach the model) and is recorded, not closed here.

### T-121 · Slice 1b: Belgaum wheat-mask visual review + feature-store/bags build · M07/M12 · deps: T-117, T-119, T-120
Filed 2026-09-20, operator-directed. Belgaum carries 22 district-precision positives (2nd-highest after Dharwad's 27, per `rank_districts` Q2 ranking on the real T-116 corpus) but was excluded from slice 1 (`configs/region/slice1_karnataka.yaml`) because it only has WorldCereal-2021 wheat-mask coverage, not the per-season `T-038` labels Dharwad/Bagalkot/Gadag have — the same blocker T-117 already recorded ("Blocked on (operator): ... Belgaum wheat-mask training labels"). This task closes that blocker for Belgaum specifically and reuses the existing slice-1 pipeline unchanged otherwise.
**DoD:**
- New `configs/region/slice1b_belgaum.yaml`, same shape as `slice1_karnataka.yaml` (single district: Belgaum; same season span the corpus + composite pipeline supports).
- `claude_visual_review` labeling pass for Belgaum, same 3-tier confidence method as the Dharwad/Bagalkot/Gadag precedent (T-108/T-109): confident non-wheat / flagged-low-confidence wheat / skip genuinely indistinguishable. Recorded in `season_manifest.csv` with `label_source="claude_visual_review"` provenance, same as existing entries.
- `03_preprocess.py --stage composite_gee` run for Belgaum (reuses T-119's `gee_seasonal_composite`, no code change expected).
- `04_build_parcels.py` (mask refit including Belgaum in the LODO rotation per T-120's per-fold scheme, segment, bags) → `05_build_featurestore.py` → `06_build_splits.py`, all `--region slice1b_belgaum` or a merged slice-1+1b region config (decide at implementation time whichever avoids duplicating the LODO fold logic; if the 4-district merge changes T-120's LODO folds, record it explicitly — do not silently fold Belgaum into R2/R4 sets already reported).
- Real bag count + per-district positive/moderate+ counts recorded in `PROGRESS.md`, same format as T-117/T-119.
**ADR:** ADR-0003 second amendment needs a **wording extension** (not a new amendment) — its named scope is currently "Dharwad/Bagalkot/Gadag"; add Belgaum to the named district list before the GEE composite stage runs on it, since the exception is scoped by name, not by state.

### T-122 · Scope (not build) Maharashtra wheat-belt expansion · M02/M07 · deps: T-116
Filed 2026-09-20, operator-directed, planning-only. `rank_districts` on the real T-116 corpus shows a second dense cluster outside Karnataka: Satara (10), Pune incl. Baramati (8, two raw district-string variants — needs canonicalization against the boundary polygon layer, not a fresh string merge), Nashik (5), Sangli (5), Kolhapur (3) = 31 district-precision positives across 5 Maharashtra districts, comparable to Karnataka's original 42-positive slice-1 footprint. Unlike Belgaum, **none** of this is inside any existing GEE-exception ADR scope and **no** wheat-mask labels (manual or WorldCereal) exist for any of these districts yet.
**DoD (scoping only — no pipeline run, no labeling):**
- Canonical district list resolved against the boundary polygon layer (`groundtruth/boundaries.py`), duplicate raw strings (`Baramati, Pune` vs `Pune`) reconciled or explicitly recorded as distinct sub-district entities if the polygon layer disagrees.
- WorldCereal 2021 raster coverage checked for these 5 districts (same source T-110 already used for Karnataka) — if it covers them, that's the fast path (fold-independent labels, no new visual-review task); if not, estimate the `claude_visual_review` labeling effort by analogy to T-108/T-109/T-121.
- Draft ADR-0003 amendment text extending the GEE exception to a named Maharashtra footprint, for operator review — not landed.
- A rough per-district-season compute/quota estimate using T-119's real Karnataka numbers as the basis, not a fresh guess.
- Written up in `PROGRESS.md` under this task ID; explicitly recommends whether to proceed, and with which subset, but does not execute.
**ADR:** none landed by this task — see DoD (draft only).

**→ GATE G1 (CRITICAL)**

---

## Phase P2 — Acquisition and preprocessing

### T-022 · STAC search · M03 · deps: T-009
`search_s1`, `search_s2` against CDSE.
**DoD:** Returns scenes for a test AOI and date range. Handles pagination. Rate limits and token expiry handled with backoff and refresh.
**ADR:** 0003

### T-023 · Scene inventory · M03 · deps: T-022
`build_inventory`, `filter_inventory`. Orbit, pass direction, mode, polarization, cloud cover are all first-class fields.
**DoD:** Inventory validates against contract C-04. Filtering is config-driven. Relative orbit is never dropped.

### T-024 · Revisit statistics · M03 · deps: T-023
`revisit_statistics`, `constellation_regime`, `revisit_report`.
**DoD:** `constellation_regime` correct at every documented boundary (2-sat 6-day pre-Dec 2021; 1-sat 12-day Dec 2021–May 2025; 2-sat restored; 3-sat transition Apr–Jun 2026; C/D final). Per-district-season observation-count distributions produced. **This report is a paper result and an input to the decimation study.**

### T-025 · Resumable downloader · M03 · deps: T-023
`download_scenes` with checksum verification, partial-download resumption, and quarantine on failure.
**DoD:** Resumes correctly after simulated interruption. Corrupt download detected by checksum and re-fetched. Failed scenes quarantined with a reason code, pipeline continues.
**ADR:** 0026, 0028

### T-026 · DEM acquisition · M04 · deps: T-022
Copernicus DEM 30 m for all AOIs; void detection and fill from a coarser source with affected areas flagged.
**DoD:** DEM covers every AOI. Voids identified and filled; filled regions flagged and propagated to parcel-level quality flags.

### T-027 · SAR chain: calibration · M04 · deps: T-025, T-026
Apply orbit file, thermal noise removal, border noise removal, radiometric calibration to β⁰.
**DoD:** Deterministic given identical inputs. Missing orbit file handled by retry window then quarantine.
**ADR:** 0004

### T-028 · SAR chain: terrain flattening and geocoding · M04 · deps: T-027
β⁰ → γ⁰ with DEM; Range-Doppler terrain correction; layover/shadow masking.
**DoD:** γ⁰ falls in a physically plausible dB range for vegetated land, else raises. Layover mask non-empty on a steep-terrain fixture. Output CRS recorded and consistent.

### T-029 · Incidence angle normalization · M04 · deps: T-028
Cosine-power correction to a reference angle.
**DoD:** Identity when θ equals reference (tested). Reference angle and exponent are config values with a documented source. Local incidence angle retained as a feature.

### T-030 · SAR batch runner · M04 · deps: T-029
`process_batch` with process-pool parallelism and manifest-based caching.
**DoD:** Resumable. Idempotent. Throughput measured and recorded (this is the critical path). Quarantined scenes reviewable.

### T-031 · Optical masking · M05 · deps: T-025
`scl_mask`, `cloud_proximity`, `valid_fraction`.
**DoD:** Removes known-cloudy pixels on a labelled fixture. `cloud_proximity` and `valid_fraction` produced as retained features so the model can learn to distrust marginal observations.

### T-032 · Optical indices · M05 · deps: T-031
`INDEX_REGISTRY` and every index in `02-MODULES.md` M05, each with formula, band list, valid range, and literature source.
**DoD:** **Every index tested against hand-computed values on a 3×3 fixture.** Divide-by-zero returns NaN with a flag, never 0. Values outside the valid range raise.

### T-033 · Optical batch runner · M05 · deps: T-032
`process_scene`, `process_batch`, explicit band resampling to 10 m with the method recorded.
**DoD:** Resampling method explicit, never a library default. Resumable and idempotent.
**ADR:** 0005

### T-034 · Seasonal composites · M05 · deps: T-033
`seasonal_composite`, **used only for crop masking and parcel segmentation**.
**DoD:** A module-level comment and a test assert composites never enter the modelling path.
**ADR:** 0008

### T-035 · ERA5-Land ingest · M06 · deps: T-006
`fetch_era5`, `to_daily`, including dewpoint→RH conversion.
**DoD:** Dewpoint→RH tested against reference values. Daily aggregates cover the full study period and AOI. Grid resolution recorded (met features are district-scale, not parcel-scale — this must be stated in the paper).

### T-036 · GDD computation · M06 · deps: T-035
`daily_gdd`, `accumulate_gdd` with `t_base=0`, `t_cap=30`.
**DoD:** Tested against hand-computed sequences including base and cap clipping. Parameters config-driven with a documented source.
**ADR:** 0007

### T-037 · Conducive-hours features · M06 · deps: T-035
`conducive_hours` (8–15 °C with RH>90%), `rolling_conducive`, `cumulative_conducive_since`.
**DoD:** Tested on a synthetic diurnal cycle with a known answer. Thresholds config-driven with an epidemiological source cited. **Ablated in A8** — registered as such.

### T-038 · Wheat mask training labels · M07 · deps: T-034
Assemble a small per-season labelled set for the wheat mask classifier (public crop map where available, else manual labelling).
**DoD:** Labels exist for every season. Source recorded per season. Held-out portion reserved for the accuracy report.
**ADR:** 0006

### T-039 · Wheat mask classifier (fold-aware) · M07 · deps: T-038
`fit_wheat_classifier(..., fold_id, ...)`, `predict_wheat_mask`, `mask_accuracy_report`.
**DoD:** **Signature takes `fold_id` and uses train-fold labels only.** Refit-per-fold path implemented and tested — not just refit-once. Accuracy reported per district-season (a paper metric). Leakage test asserts the classifier never sees non-train-fold labels.

### T-040 · Parcel segmentation · M07 · deps: T-039
`segment_parcels` on a multi-date composite, minimum 0.2 ha.
**DoD:** No polygon below the minimum area. Deterministic under a fixed seed. Parcel counts per district-season reported.
**ADR:** 0005

### T-041 · Geometry QC · M07 · deps: T-040
`erode_edges` (1–2 px), `filter_geometry` (area, elongation, validity, self-intersection), `qc_report`.
**DoD:** Erosion reduces area monotonically. Filtered parcel count reported, not silently dropped. All output geometries valid.

**→ GATE G2** · *(re-run T-020 bag construction against the real parcel set)*

### T-107 · Provisional Punjab/Haryana subset pilot (Gate G2 fallback b execution) · M03–M07 · deps: T-041, T-106
Out-of-sequence ID — filed 2026-09-03 against Gate G2's FAIL (see `PROGRESS.md` "G2 evaluation": P2 code complete, 7/10 criteria at zero real-data evidence). Operator chose `03-PHASES.md` §"Fallback if G2 fails" path **(b)** on 2026-09-03: run the real acquisition→preprocessing→parcel pipeline on a **provisional district subset**, scoped to **Punjab/Haryana primary districts only** (Ambala, Sirsa — the two P/H districts in `configs/region/primary.yaml`, both fully wheat-mask-labelled by T-038), for **two seasons (2023-24, 2024-25)**. Produce real artifacts for the seven currently-failing G2 criteria against this subset; **every artifact and number is marked provisional** and is superseded by the full fold-based reruns once real P4 splits exist (T-053/T-054). Criteria 7 & 8 (P4-gated) use a **provisional LODO 2-fold** split (fold 0: train Sirsa → predict Ambala; fold 1: train Ambala → predict Sirsa) assigned as a plain `fold` column on the label points — no `splits` (M12) import, M07 stays fold-agnostic-by-data. Criterion 4 (layover/shadow, hills subset): P/H is flat alluvial plain with no hills terrain; run `terrain.layover_shadow_mask` on the P/H DEM to prove the code path (expect ~0 layover pixels), record criterion 4 as **N/A-for-subset, deferred to a hills district at scale-up** — not PASS/FAIL for the pilot. New thin scripts `scripts/03_preprocess.py` and `scripts/04_build_parcels.py` (declared in `01-ARCHITECTURE.md` §4, no logic — glue over existing module entry points). Re-run T-020 bag construction against the real parcel set. Then re-evaluate G2 **against the subset** and record whether to scale to the remaining districts.
**DoD:** Real, provisional-marked artifacts on disk for criteria 1, 2, 3, 7, 8, 9 (and criterion 4 recorded N/A-for-subset with the flat-terrain mask run as evidence the path executes): scene inventory + coverage-gap note for Ambala/Sirsa × {2023-24, 2024-25}; revisit report with constellation regime labelled per season; ≥1 real S1 scene through the full chain with γ⁰ range reported and determinism re-confirmed on real data; wheat-mask balanced-accuracy table per district-season (provisional LODO folds); parcel set + `qc_report` + filtered-parcel count; quarantine directory reviewed with every reason code explained. T-020 bags rebuilt on real parcels. `PROGRESS.md` "G2 evaluation" updated with a dated "G2 re-evaluation (provisional subset)" section carrying every number. Commit re-tagged or a follow-up tag added. Does not enter P3.
**ADR:** none — same class as T-105 (scope/implementation decision under the `03-PHASES.md` fallback ladder, which is itself the governing decision); assess during the task whether the provisional-fold stand-in needs one (it is explicitly temporary and superseded by T-053/T-054, so likely a `PROGRESS.md` decision-log entry, not an ADR).

### T-108 · Gate G2 caveat: phenophase mask features (T-034/T-039 re-scope) · M05/M07 · deps: T-107
Out-of-sequence ID — filed 2026-09-03 against Gate G2's "PASS WITH CAVEAT" (criterion 7: wheat-mask balanced accuracy ~0.5 on the T-107 pilot; wheat/non-wheat label points not spectrally separable). Operator chose caveat-resolution path **(a)**, scoped narrowly: **before touching T-038's labels**, first test whether the diagnosed root cause — T-034's *single* seasonal nanmedian discards the Rabi phenology trajectory ADR-0006 explicitly relies on ("wheat has a distinctive Rabi phenology curve that separates cleanly on a multi-date composite") — is the whole problem. **Diagnostic gate first:** sample per-scene NDVI at the Ambala label points across 3 Rabi phenophase windows (early Nov–Dec / peak Jan–Feb / late Mar–Apr); if the *trajectory* separates wheat from non-wheat where the median did not, build it; if it is still near-chance, stop and escalate to real label sourcing. **If green:** add `phenophase_composite` to `preprocess_optical.composites` (partition scenes by Rabi window, nanmedian each, concatenate bands with window prefixes — reuses `seasonal_composite`'s union-grid / row-tile / handle machinery and all T-107 fixes), make `_decimate` window-aware, wire `scripts/03_preprocess.py` to build it, re-run the T-107 `mask` stage on the same Ambala/Sirsa pilot, and report the new balanced-accuracy table honestly next to the old one.
**DoD:** Diagnostic result recorded (NDVI trajectory separability at the label points, wheat vs non-wheat). If built: `phenophase_composite` implemented + unit-tested (windowing correct, band names prefixed, empty-window → NaN not imputed, deterministic); criterion-7 re-run on the Ambala/Sirsa pilot with the new multi-window composite; `PROGRESS.md` "G2 re-evaluation" updated with the new per-district-season balanced accuracy alongside the median-composite numbers; explicit statement of whether it clears a reasonable bar (→ P3 may proceed) or is still near-chance (→ label strengthening required). Full suite green. Does not enter P3 by itself — the operator reads the number and decides.
**ADR:** none proposed yet — this brings T-034's implementation in line with ADR-0006's *stated rationale* (the phenology curve), so likely a `PROGRESS.md` decision-log entry + a dated `02-MODULES.md` M05 note rather than a new ADR or an amendment; reassess if the change turns out to be larger than "median → windowed medians".

### T-109 · Gate G2 caveat: Ambala/Sirsa label quality upgrade (3-tier, phenophase basis) · M07 · deps: T-108
Out-of-sequence ID — filed 2026-09-04. T-108 showed phenophase mask features lift criterion-7 within-district balanced accuracy from ~0.49 to ~0.60 — real, but short of usable — because the other half of the root cause is the labels: the Ambala/Sirsa points are `claude_visual_review` **"Haryana wheat-dominant-default"** (every green-in-peak cropland point defaulted to wheat), effectively "green vs not-green", which no spectral feature set can separate. Operator chose caveat-resolution **(a)** in full: apply the **Karnataka 3-tier confidence method** (Dharwad/Bagalkot/Gadag precedent — confident non-wheat / flagged-low-confidence wheat where a real distinguishing signal exists / skip the genuinely indistinguishable) to **re-review** the existing Ambala/Sirsa label points, using the **T-108 phenophase composites** (per-window true-colour + NDVI trajectory: early Nov–Dec / peak Jan–Feb / late Mar–Apr) as the visual basis instead of the single median, cross-referenced with ESRI World Imagery for field geometry / permanent features. **Targeted quality upgrade of existing points, not a from-scratch re-label.** Scope: seasons 2023 + 2024 only (the pilot's 4 district-seasons); the other 6 Ambala/Sirsa seasons keep their T-038 labels until the full P4 re-run. Sirsa/2023 is data-corruption-degraded (2 MGRS tiles lost, T-108) — re-review the on-valid-pixel subset for completeness but **exclude it from the criterion-7 verdict**. Phenophase features stay in the pipeline regardless.
**DoD:** Every re-reviewed point in `data/processed/parcels/wheat_mask_labels/season={2023,2024}/labels.parquet` (Ambala + Sirsa rows) carries an updated `label` / `label_confidence` / `label_confidence_note`, C-15-clean (schema unchanged, 0 nulls except deliberate skips as `label=NaN` pending, holdout split preserved per point). Change log recorded: per district-season, how many labels flipped W↔NW, how many downgraded high→low, how many newly skipped, with the phenology reasoning categories. Criterion 7 re-run (`04_build_parcels.py --stage mask`) on the phenophase composites + upgraded labels; new per-district-season balanced accuracy reported in `PROGRESS.md` "G2 re-evaluation" next to both the T-107 median and the T-108 phenophase-with-old-labels numbers. Explicit statement whether it clears the ~0.75-on-≥3/4 bar (Sirsa/2023 excluded) → P3 may proceed, or not → next step. Full suite green. Does not enter P3 by itself — operator reads the number and decides.
**ADR:** none — ADR-0006 already prescribes per-fold supervised masking from phenology; this is a label-review-quality action within it. `label_source` stays `claude_visual_review` (operator-authorised AI review, same precedent as Ambala/2019 · Dharwad); provenance of the re-review in the `PROGRESS.md` task log + a `season_manifest.csv` note.

### T-110 · Gate G2 caveat: WorldCereal-2021 real crop-type labels for the Ambala/Sirsa wheat mask · M07 · deps: T-109
Out-of-sequence ID — filed 2026-09-04. T-108 + T-109 established that the `claude_visual_review` "green vs not-green" labels cap criterion-7 balanced accuracy at ~0.6 CV and that no feature/model/label-review work inside that source breaks the ceiling without circularity. Operator chose real crop-type label sourcing, **WorldCereal 2021, same districts** (accepts the ~2-season temporal transfer; rejects AgriFieldNet as a direct source — geographic-transfer confound, it covers UP/Rajasthan/Odisha/Bihar not Punjab/Haryana). **The point geoparquet the project already ingested (`world_cereals_scaled_final_all.geoparquet`, T-038 season 2021) is insufficient** — it is the WorldCereal *cereals-vs-maize model training points only* (3 classes globally: Winter Cereals / Spring Cereals / Maize; Ambala+Sirsa = 5,854 winter-cereal + 31 maize, zero mustard/gram/fallow/non-cropland), so it cannot build a wheat-vs-everything-else negative pool. Need the WorldCereal 2021 **raster products** for AEZ **25147** (Ambala) + **34119** (Sirsa): `tc-wintercereals/wintercereals` (classification + confidence) and `tc-annual/temporarycrops` (classification + confidence). Then sample a balanced label set: positive = `wintercereals==100`; negative = (`temporarycrops==100 & wintercereals==0`) [other Rabi crops] + (`temporarycrops==0`) [non-cropland]; ~200–400 pts/district, 30 % stratified holdout, new `label_source="worldcereal_wintercereals_2021_raster"`, into a distinct store (does NOT overwrite `season=2021/labels.parquet` — that is the cereals-vs-maize set used elsewhere). Wire `scripts/04_build_parcels.py` pilot path to use these labels for Ambala/Sirsa, sampling the 2023 + 2024 phenophase composites at the point locations; report criterion-7 5-fold CV. Quantify temporal transfer: fraction of 2021 winter-cereal points still showing winter-cereal phenology on the 2023 composite.
**Access route — operator input wanted (see PROGRESS):** (a) Zenodo 7875105 — full 4–25 GB ZIP per product, all 106 AEZs, heavy on 34 GB free disk; (b) GEE `ESA_WorldCereal_2021_MODELS_v100` — trivial clip+sample+export, needs `earthengine-api` + auth (new dep, ADR-worthy); (c) Terrascope per-AEZ GeoTIFF — lightest if the URL pattern checks out.
**DoD:** raster products for both AEZs on disk with provenance; balanced WorldCereal-derived label set written (C-15-clean, new `label_source`, own store); `assemble_worldcereal_labels` extended or a sibling sampler added (declared in `02-MODULES.md` first); criterion-7 5-fold CV reported for Ambala/2023, Ambala/2024, Sirsa/2024 on the WorldCereal labels next to the `claude_visual_review` numbers; temporal-transfer fraction recorded; explicit statement whether it clears ~0.75 → P3 may proceed, or not → next step. Full suite green. Does not enter P3 by itself.
**ADR:** if GEE access is chosen, a short ADR for the new dependency + the "WorldCereal raster as fold-independent wheat-mask label source, temporal transfer accepted" decision. Otherwise a `PROGRESS.md` decision-log entry + `02-MODULES.md` note.

**DONE 2026-09-05.** Zenodo route used (Terrascope UI-only, GEE not needed). `assemble_worldcereal_raster_labels` added to `parcels/labels.py`, declared in `02-MODULES.md`, 3 unit tests. Confidence filter (>=90/100 both classification layers) applied as a **uniform policy** to both Ambala and Sirsa — not per-district — documented as such in an ADR-0006 amendment (`docs/adr/02-data.md`). Merged into `wheat_mask_labels/season={2023,2024}/labels.parquet` (Ambala/Sirsa rows replaced, 600 each; Karnataka rows untouched; pre-change backups in `scratch/`). Real pipeline run (`04_build_parcels.py --stage mask`): within-district bal_acc 0.799/0.938/0.863/0.959 (Ambala/23, Sirsa/23, Ambala/24, Sirsa/24), LODO 0.754/0.981/0.712/0.929 — clears ~0.75 in every within-district cell and 3 of 4 LODO cells. Full details, the 5-fold CV numbers, and the confidence-filter before/after table: `PROGRESS.md` T-110.

### T-111 · Methodology sanity-check: phenology-shape features vs AgriFieldNet wheat/mustard ground truth · M07 · deps: T-109
Out-of-sequence ID — filed 2026-09-04. Independent confidence check for T-110, operator-requested: before trusting the phenology-shape-feature mask approach on WorldCereal-derived Ambala/Sirsa labels, validate the *method* against real field-level wheat-vs-mustard ground truth **in AgriFieldNet's own region** (UP/Rajasthan/Odisha/Bihar, Rabi ~2021-22, Sentinel-2-aligned; hosted on Source Cooperative after the Radiant MLHub sunset). Build a phenophase composite over an AgriFieldNet AOI for that Rabi season (reusing `scripts/03_preprocess.py` + `phenophase_composite`), sample the composite (incl. the T-109 Δ-shape bands) at AgriFieldNet field points, and test: can a classifier separate wheat from mustard/gram on the real labels? **Green** = balanced accuracy ≳ 0.75 (5-fold CV) → the phenology-shape method is sound, proceed to trust it on WorldCereal-Ambala/Sirsa. **Red** = still ~chance → the feature approach itself is insufficient (needs SAR, red-edge time-series, or a different design) and T-110's WorldCereal labels won't rescue it either.
**DoD:** AgriFieldNet subset + its Rabi-season phenophase composite on disk with provenance; wheat-vs-(mustard+gram) 5-fold CV balanced accuracy reported; explicit green/red verdict recorded in `PROGRESS.md` with the number. Scratch scripts fine (one-off validation, like the T-108 diagnostic); no `src/pact` change unless a reusable sampler is genuinely warranted. Does not gate P3 directly — it informs how much to trust T-110.
**ADR:** none — a diagnostic, not a pipeline change.
**CANCELLED 2026-09-04** — superseded by T-110's direct result (5-fold CV bal-acc 0.70–0.89 against real WorldCereal 2021 labels, in-region). See `PROGRESS.md` T-111.

---

## Phase P3 — Feature store, phenology, references

### T-042 · Feature store schema · M08 · deps: T-041
`PARCEL_OBS_SCHEMA` and the frozen `SAR_FEATURES` (14), `OPT_FEATURES` (28), `MET_FEATURES` (9) lists.
**DoD:** Matches contract C-05 exactly, column for column. Schema is a frozen constant validated on every write.
**ADR:** 0014

### T-043 · Zonal statistics · M08 · deps: T-042
`zonal_stats` producing mean, median, std, p10, p90. **std and p90−p10 are retained as features (patchiness), not diagnostics.**
**DoD:** Tested against hand-computed values on a 5×5 raster with a known polygon. Partial-pixel weighting used at parcel edges. Heterogeneity columns present in the output schema.

### T-044 · Feature store writer/reader · M08 · deps: T-043
Hive-partitioned Parquet by state/district/season; `write_parcel_obs`, `read_parcel_obs` with partition pruning.
**DoD:** Round-trip preserves dtypes and values. Partition pruning measurably reduces bytes read. Three partition levels only.
**ADR:** 0014

### T-045 · Feature store validation · M08 · deps: T-044
`validate_parcel_obs`, `assert_valid`.
**DoD:** Catches every deliberate contract violation in a fixture set. **NaN permitted only where the contract allows, and always accompanied by a flag column.** Raises `DataContractViolation` with the offending column and row count.

### T-046 · Phenology curve fitting · M09 · deps: T-045
`fit_double_logistic`, `extract_phenophases`, plus a fit-quality gate (R², parameter plausibility).
**DoD:** Recovers known parameters from synthetic NDVI with added noise. **Fit-quality gate rejects a deliberately bad series and routes it to fallback** — bad fits are never accepted.
**ADR:** 0007

### T-047 · Sowing date estimation · M09 · deps: T-046
`estimate_sowing_date` back-projecting from green-up via an emergence GDD requirement; returns an uncertainty in days.
**DoD:** Uncertainty returned and non-trivial. Validated against any available reference (district records, literature ranges) and the comparison recorded.

### T-048 · Thermal-time axis (L2) · M09 · deps: T-047, T-036
`thermal_time_axis`, `reindex_to_tau`, `analysis_window_tau`.
**DoD:** τ monotonic. `reindex_to_tau` preserves observation count exactly (no observation created or lost). Analysis window covers the same physiological interval across districts — verified by comparing calendar spans.
**ADR:** 0007

### T-049 · Phenology fallback ladder · M09 · deps: T-048
`sar_phenology`, `district_modal_sowing`, `anchor_with_fallback`, with `QualityFlag` propagation.
**DoD:** Fallbacks trigger in the correct order on constructed cases. `QualityFlag` reaches the feature table and is **fed to the model as an input feature**. Fallback rate reported per district-season.
**ADR:** 0025

### T-050 · Peer neighbourhoods (LEAKAGE CRITICAL) · M10 · deps: T-048
`build_neighbourhoods` with an explicit `train_mask`; k=30, ≤10 km, sowing ±10 days.
**DoD:** **Leakage test asserts neighbourhoods contain no non-train-fold parcel and fails on a violating fixture.** Insufficient-neighbour case flags rather than silently shrinking k.
**ADR:** 0013, 0018

### T-051 · Peer reference and residuals (L5) · M10 · deps: T-050
`peer_reference` with `method="healthy_quantile"` (q=0.75) as default, `peer_residual`, `prevalence_stratum`.
**DoD:** Residual is zero when a parcel equals its reference. **Healthy-quantile degrades more gracefully than median on a synthetic high-prevalence scenario** (tested). Absolute features retained alongside residuals — asserted in the schema.
**ADR:** 0013

### T-052 · Self reference · M10 · deps: T-048
`fit_early_trajectory`, `self_residual`.
**DoD:** Early-window cutoff is config-driven and documented. Residual zero for a parcel following its fitted trajectory.

**→ GATE G3**

### T-112 · GEE Sentinel-1/2 per-parcel fetch (Gate G3 pilot) · M03 · deps: T-052
Out-of-sequence ID — filed 2026-09-05 against Gate G3's FAIL (P3 code complete, no anchoring pass ever run; the G2 pilot deleted every per-acquisition scene, and re-running the CDSE/SNAP chain is blocked by throughput + disk). `src/pact/acquisition/gee.py` — `fetch_optical_obs` / `fetch_sar_obs` via `earthengine-api` batch-export tasks, one row per real acquisition (no compositing, ADR-0008). **PROVISIONAL, Gate G3 pilot only** (ADR-0003 amendment 2026-09-05; sunsets at G3 re-evaluation; not reachable from `scripts/03_preprocess.py`).
**DoD:** GEE fetch live-verified on real pilot parcels (real S2 phenology series + S1 γ⁰ in C-05 range); `01-ARCHITECTURE.md` / `02-MODULES.md` amended; `earthengine-api` pinned; tests mocked per ADR-0024.
**DONE 2026-09-05.** EE project `rust-507715` (operator-supplied). See `PROGRESS.md` T-112.
**ADR:** 0003 (amended).

### T-113 · Provisional Gate G3 pilot feature store + re-evaluation · M06/M08–M10 · deps: T-112
Out-of-sequence ID — filed 2026-09-05. `scripts/05_build_featurestore.py` builds the C-05 store for Ambala/Sirsa × Rabi 2023-24 / 2024-25 (3000-parcel sample — no GCS bucket for a full EE asset), so Gate G3 can be re-evaluated on real numbers. Stages: optical/sar (GEE) → meteo (existing CDS path) → anchor (fallback ladder + per-district-season fallback-rate report) → thermaltime → references (provisional single train mask) → write → validate. **Every artifact provisional**, superseded by the CDSE/SNAP + P4-fold rerun (T-053/T-054).
**DoD:** Feature store validates against C-05 for every partition; per-district-season fallback rate reported with the `03-PHASES.md` >40%-exclusion applied; all 9 G3 criteria re-walked with real numbers in `PROGRESS.md` "G3 re-evaluation"; `phase-3-gate` tag moved. Does not enter P4.
**DONE 2026-09-06.** 651,370 C-05 rows, 4 partitions VALID; Ambala/2024 excluded (51.9% fallback); 7/9 criteria PASS → **G3 PASS WITH CAVEAT**. 4 real M09/M08 bugs fixed. See `PROGRESS.md` "G3 re-evaluation".
**ADR:** 0003 (amended), 0007, 0013, 0014, 0025 — all pre-existing; the `min_r2` 0.7→0.5 calibration is recorded in `configs/config.yaml` + `PROGRESS.md` per the open-question process, not a new ADR.

---

## Phase P4 — Datasets and splits

### T-053 · Split regimes · M12 · deps: T-020, T-045
`make_splits` and all five regimes R1–R5.
**DoD:** Deterministic under a fixed seed. R4 test folds share no district and no season with train. R5 train/test regions fully disjoint. Fold definitions written to disk and hashed.
**ADR:** 0018

### T-054 · Blocking and grouping · M12 · deps: T-053
`spatial_blocks`, `group_overlapping_windows`.
**DoD:** Overlapping windows from one parcel-season always share a group and are never split across folds (tested on a constructed overlap case).

### T-055 · Leakage guards · M12 · deps: T-054
All `assert_*` functions and `leakage_audit`.
**DoD:** **Every guard fails on its own deliberately violating fixture.** A guard that never fails is not a guard — this must be demonstrated, not assumed.
**ADR:** 0018

### T-056 · Cross-cutting leakage test suite · M12 · deps: T-055, T-050, T-039
`tests/test_leakage.py` covering all five documented leaks: parcel in two folds; group split; neighbourhood crossing folds; mask/phenology fit once on all data; pseudo-labels from held-out domains.
**DoD:** All five covered, each with a violating fixture that the test catches. Runs in CI.

### T-115 · Per-fold feature normalization (ADR-0018 control 6) · M12 · deps: T-053, T-052
Out-of-sequence ID — filed 2026-09-07. Closes the G4-criterion-8 gap confirmed during T-053 planning: no module computed the per-fold feature-normalization statistics ADR-0018 control 6 and G4 criterion 8 both require. Depends on T-053 (fold definitions) **and** T-052 (self reference — the last M10 task, which transitively requires all of phenology M09 → references M10). This fixes the pipeline order in the task graph: phenology → references → **normalizer fit/apply** → tokenization (T-057). `fit_normalizer` excludes the residual columns, but they must already exist in the C-05 frame for the exclusion partition and the `apply_normalizer` pass-through to be tested against real data, and the normalizer conceptually sits downstream of references, not merely of fold existence. `src/pact/splits/normalize.py` — `NORMALIZED_FEATURES` / `NORMALIZE_EXCLUDED` (frozen, derived from `featurestore/schema.py` minus the operator-approved exclusions — see `02-MODULES.md` M12 "Column scope"), `Normalizer` (C-16), `fit_normalizer(obs, fold, cfg)` (median/IQR robust default, `zscore` config-selectable; train-fold parcels only, taken before any statistic), `apply_normalizer(obs, norm)` (excluded columns pass through untouched; NaN never imputed). `configs/config.yaml` gains `splits.normalize.method`. `scripts/06_build_splits.py` writes `normalizer.json` per fold alongside the fold definitions.
**DoD:** `fit_normalizer` statistics provably depend only on train-fold parcels (leakage test: stats move iff a train parcel changes, never a test parcel). `NORMALIZED_FEATURES` ∪ `NORMALIZE_EXCLUDED` partitions the schema feature columns exactly, no overlap; no `peer_resid_*` / `self_resid_*` / `tau_gdd` normalized. `apply_normalizer` leaves excluded columns byte-identical, NaN in → NaN out. **Zero-variance train column → `fit_normalizer` raises `PactError` (`reason_code="zero_variance_column"`), proven by a dedicated fixture (a fold with a constant covered column) — the raise must be shown to fire, not assumed.** `normalizer.json` validates against C-16. Full suite green; ruff/mypy/import-rules clean.
**ADR:** 0018 (control 6), 0017 (standardized reconstruction target), 0013 (residuals excluded)

### T-057 · Tokenization (L1) · M11 · deps: T-051, T-052, T-115
`tokenize_parcel`, `pad_and_mask`. One token per (modality, acquisition), carrying τ, modality, quality flag, availability. Consumes an already-`apply_normalizer`-ed observation frame (T-115) — `tokenize_parcel` takes the fold's `Normalizer` and applies it before packing tensors, so the feature channels the encoder sees are on the per-fold scale.
**DoD:** **Test asserts token count equals real acquisition count — no interpolation, no fabricated observations anywhere in the path.** Padding mask correct for ragged sequences. Token features are normalized with the fold's `Normalizer` and no other; τ is **not** normalized (stays in GDD units for the continuous positional encoding).
**ADR:** 0008, 0018

### T-058 · Bag dataset · M11 · deps: T-057, T-053
`BagDataset` returning instances, bag label, and metadata. Instance cap per bag with a documented sampling rule applied identically at train and eval. `fold` (C-07 object) and `normalizer` (C-16) are injected constructor arguments — no `06_build_splits.py` disk-load path exists yet (OBS-032).
**DoD:** Ragged bags handled. Instance cap rule identical across splits (tested — same ids, same order for a bag whether `split="train"` or `"test"`). Cap default 64 (Q11), keyed on `(bag_id, cfg.seed)` only. Fold and split are constructor arguments, not globals.
**ADR:** 0009

### T-059 · Augmentation · M11 · deps: T-058
`speckle_perturb`, `radiometric_jitter`, `temporal_subsample`, `tau_jitter`, `modality_dropout`.
**DoD:** **Verified no-op when `split != "train"`.** All augmentations seed-reproducible. Speckle perturbation statistically consistent with the effective number of looks.

### T-060 · Collation · M11 · deps: T-058
`collate_bags` for ragged bags.
**DoD:** **Masked reductions equal unmasked reductions on unpadded input** — a mean over padded entries is a silent bug and this test catches it.

**→ GATE G4 (CRITICAL)**

---

## Phase P5 — Baselines and benchmark

### T-061 · Metrics · M15 · deps: T-060
Every metric in `02-MODULES.md` M15; `METRIC_REGISTRY`.
**DoD:** Each tested against hand-computed small cases. Balanced accuracy handles a fully-absent class. **A metric not in the registry raises** when requested.
**ADR:** 0020

### T-062 · Calibration · M15 · deps: T-061
`expected_calibration_error`, `reliability_curve`, `threshold_sweep`.
**DoD:** ECE correct on a synthetic perfectly-calibrated set (≈0) and a miscalibrated set. Threshold sweep returns the full curve, not just the argmax.

### T-063 · Statistics · M15 · deps: T-061
`mcnemar`, `paired_bootstrap_blocks`, `delong`, `holm_bonferroni`, `minimum_detectable_effect`.
**DoD:** McNemar matches a reference implementation. Bootstrap CI achieves nominal coverage on synthetic data. **Bootstrap resamples blocks, with no bag-level fallback available.** `TestResult` includes MDE as a required field. MDE matches the table in `06-EXPERIMENT-PROTOCOL.md`.
**ADR:** 0021

### T-064 · Seed aggregation · M15 · deps: T-063
`aggregate_seeds`, `pool_paired_decisions`.
**DoD:** **Raises below 5 seeds.** Pooling produces paired decisions across folds correctly for a powered McNemar.

### T-065 · B1/B2 index baselines · M13 · deps: T-061
NDVI and REDSI threshold classifiers with thresholds fit on train folds only.
**DoD:** Thresholds fit per fold on training data. Evaluated across R1–R5 × ≥5 seeds.

### T-066 · B3 XGBoost baseline · M13 · deps: T-065
Temporal-aggregate features into gradient boosting.
**DoD:** Feature aggregation documented. Hyperparameter search under the standard budget. Evaluated across all regimes and seeds.

### T-067 · B4/B5 deep baselines · M13 · deps: T-066
1D-CNN and LSTM/GRU on regularly resampled per-parcel series.
**DoD:** Resampling documented (these baselines *do* resample — that is what they are). Evaluated across all regimes and seeds.

### T-068 · B6 benchmark re-implementation · M13 · deps: T-067
`BenchmarkB6` per `02-MODULES.md`: fixed-grid resampling with linear gap-fill, calendar positional encoding, hard label broadcast + mean pooling, binary head, vanilla random-patch MAE, 3/7/14 calendar-day multi-scale attention.
**DoD:** Faithful to the published description. **Every ambiguity documented with the resolution chosen in B6's favour.** Parameter count recorded. These are not bugs to fix — they are what B6 is.
**ADR:** 0019

### T-069 · B6 training and tuning · M13/M14 · deps: T-068
Full hyperparameter search under the declared budget (the same trial count PACT will receive).
**DoD:** Budget executed in full and recorded. Search space and algorithm documented. Results across R1–R5 × ≥5 seeds.
**ADR:** 0019

### T-070 · Pre-registration freeze · M16 · deps: T-069, T-064
Complete the pre-registration checklist in `06-EXPERIMENT-PROTOCOL.md` Appendix.
**DoD:** Every item checked. Committed and **tagged `benchmark-locked`**. Primary metric, splits, success threshold, seed count, tests, and correction method are now frozen.
**ADR:** 0021

**→ GATE G5 (CRITICAL)**

---

## Phase P6 — Pretraining

### T-071 · Unlabelled corpus · M14 · deps: T-057
Assemble ≥10⁵ parcel-seasons, fold-restricted, using input features only — no labels involved.
**DoD:** Corpus size verified. Fold restriction tested. No label column reachable from the pretraining path.

### T-072 · Structured masking (L6) · M14 · deps: T-071
`random_token_mask` (60%), `date_block_mask` (25%, runs 1–3), `modality_mask` (15%), `spectral_group_mask` (20%), `compose_masks`.
**DoD:** Each produces its target rate within tolerance (tested). Date-block masking produces contiguous runs, not scattered tokens.
**ADR:** 0017

### T-073 · Pretraining objectives · M14 · deps: T-072
Masked reconstruction, cross-modal translation (SAR→optical and optical→SAR at co-observed τ), contrastive term between absolute and residual views.
**DoD:** Each loss decreases on a fixture. Cross-modal translation predictions correlate with truth on held-out data.
**ADR:** 0017

### T-074 · Pretraining loop · M14 · deps: T-073
`pretrain` with the documented schedule (AdamW, lr 1.5e-4, warmup 10, cosine, batch 256, 300 epochs, wd 0.05).
**DoD:** Converges. Checkpoints resumable. Losses tracked in MLflow. Wall-clock recorded.

### T-075 · Linear probe · M14 · deps: T-074
`linear_probe` on a held-out validation fold.
**DoD (amended 2026-10-08, results observed: none for PACT):** `linear_probe` implemented and tested: frozen embeddings, scaler and classifier fit on train bags only, scored on val bags only, test bags never embedded, a falsifying fixture for each. The comparison against the from-scratch fine-tuned model and the Gate G6 evaluation are **split out to T-128** (they need T-084, which depends on this task; the original DoD was circular).

**→ GATE G6 is evaluated at T-128, not here.**

---

## Phase P7 — PACT training

### T-076 · Embeddings · M13 · deps: T-060
`ModalityProjection`, `ThermalTimeEncoding` (Fourier, F=32, continuous in τ), `QualityEmbedding`.
**DoD:** Thermal-time encoding is a continuous function of τ — defined at arbitrary irregular times, verified by evaluating at non-grid values. Shapes correct.
**ADR:** 0015

### T-077 · Continuous-time attention bias (L1) · M13 · deps: T-076
`ContinuousTimeBias` (2-layer MLP: Δτ → per-head scalar), `ModalityPairBias`.
**DoD:** **Smooth and bounded over the full Δτ range** (tested — an exploding bias at large gaps is a real failure mode). Per-head outputs distinct.
**ADR:** 0008

### T-078 · Multi-scale attention (L2) · M13 · deps: T-077
`MultiScaleAttention` — 6 heads in 4 groups (short/medium/long/global), windows in **GDD-equivalents**, availability mask applied.
**DoD:** **Masked attention equals attention on truncated input** (tested — a missing mask silently attends to zeros). Window boundaries in GDD, not days.

### T-079 · Encoder · M13 · deps: T-078
`IntraModalBlock` (×2 per branch), `CrossModalBlock` (×6, joint sequence), `PACTEncoder`, modality dropout p=0.15.
**DoD:** Forward pass correct for ragged bags. Parameter count ≈7.5M and **within ±15% of B6**. Pre-LN, dropout 0.1, stochastic depth 0.1 as specified.
**ADR:** 0015, 0016

### T-080 · Gated-attention MIL (L3) · M13 · deps: T-079
`GatedAttentionMIL` returning bag embedding and instance attention.
**DoD:** Attention sums to 1 over real instances only (padding excluded). **Non-uniform on a discriminative fixture** — collapse to uniform is a real failure mode and is tested for.
**ADR:** 0009

### T-081 · CORN ordinal head (L4) · M13 · deps: T-080
`CORNHead` (K−1=4 conditional logits), plus `BinaryHead` for ablation A4.
**DoD:** **Rank monotonicity holds by construction — verified as a property test over random inputs.** Binary head available and interchangeable via config.
**ADR:** 0011

### T-082 · Auxiliary heads · M13 · deps: T-081
`InstanceHead`, `ForecastHead` (14-day), `ReconstructionHead`.
**DoD:** Shapes correct. Each independently disableable via config for ablation.

### T-083 · Loss composition · M14 · deps: T-082
`corn_loss`, `focal_loss`, `consistency_loss`, `reconstruction_loss`, `cross_modal_translation_loss`, `attention_smoothness`, `attention_entropy`, `total_loss`.
**DoD:** CORN minimized at the correct ordinal target. Focal reduces to CE at γ=0. Weights from config with the documented starting values. `total_loss` returns a per-term breakdown for logging.
**ADR:** 0011

### T-084 · Fine-tuning loop · M14 · deps: T-083, T-075
`finetune`, `layerwise_lr_groups` (decay 0.75), EMA 0.999, early stop on val macro-F1 patience 15.
**DoD:** **LR groups cover every parameter exactly once** (tested). A training step reduces the loss on a fixture. EMA weights used for evaluation, consistently across all models.

### T-128 · Gate G6 comparison (probe vs from-scratch) · M14/M15 · deps: T-084, T-075, G6 amendment approved
Compare the T-075 linear probe against the T-084 from-scratch fine-tuned model (`finetune(init=None)`, same folds, seeds, tuning budget per ADR-0021) under the **approved** G6 amendment (see `PROGRESS.md`, DRAFT G6 amendment 2026-10-08). Report pooled-prediction balanced accuracies, the paired block-bootstrap CI of the difference, the SC3 floor comparison, and the minimum detectable effect.
**DoD:** Gate G6 criterion evaluated explicitly with numbers; outcome recorded as PASS, FAIL (L6 dropped, negative result reported) or UNMEASURABLE AT THIS n (an acceptable outcome; L6 stays untested). No test fold touched; the amendment is in `06-EXPERIMENT-PROTOCOL.md` section 12 before any number is seen.
**ADR:** 0017

### T-085 · Semi-supervised refinement · M14 · deps: T-084
`mean_teacher_refine`, `generate_pseudolabels` with domain restriction.
**DoD:** **Pseudo-labels confined to districts and seasons present in the train fold** — leakage test passes and fails on a violating fixture. Consistency weight ramped over 20 epochs.
**ADR:** 0018

### T-086 · PACT hyperparameter search · M14 · deps: T-085
Search under the budget **identical to B6's** (same trial count, same algorithm, same search-space size).
**DoD:** Budget recorded and equal to T-069's. Search on validation folds only — **no test-fold result observed.**
**ADR:** 0019

### T-087 · PACT validation evaluation · M15 · deps: T-086
Evaluate across R1–R5 on **validation folds**, ≥5 seeds.
**DoD:** Gate G7 evaluated explicitly with numbers. **Test folds remain unopened** — asserted by a check on the evaluation path.

**→ GATE G7**

---

## Phase P8 — Ablations and audit

### T-088 · Experiment runner · M16 · deps: T-087
`run_experiment`, `run_matrix`, resumable and idempotent.
**DoD:** Matrix enumeration matches the protocol exactly. Resumes correctly after interruption. `validate_matrix_complete` implemented.

### T-089 · Leave-one-out ablations · M16 · deps: T-088
A1–A11 per `06-EXPERIMENT-PROTOCOL.md`, ≥5 seeds each.
**DoD:** All 11 complete. Each ablation is a config flag, not a code fork. Per-lever delta with CI.

### T-090 · Additive ablation sequence · M16 · deps: T-089
B6 → +L1 → +L2 → +L3 → +L4 → +L5 → +L6 → B9.
**DoD:** Cumulative curve produced. `interaction_term` computed and **reported explicitly** — the gap between the sum of individual deltas and the total gap.

### T-091 · Revisit decimation study · M16 · deps: T-088, T-024
`decimate_observations`, `run_decimation_study`, `degradation_slope`. Both the observed-regime split and controlled decimation.
**DoD:** Decimation reaches target densities (tested). Degradation curves for PACT and B6 with slope CIs. Observed-regime comparison controls for district and severity distribution.

### T-092 · Shortcut baselines · M16 · deps: T-088
SC1 weather-only, SC2 geography-only, SC3 date-only, SC4 metadata-only.
**DoD:** All four evaluated across R1–R5 × ≥5 seeds. `audit_verdict` implemented and **failing on a constructed shortcut-dominant case**.
**ADR:** 0027

### T-093 · Attention diagnostics · M16 · deps: T-092
`attention_diagnostics` — does attention concentrate in the epidemic τ-window and on red-edge / heterogeneity features?
**DoD:** Reported with an explicit pass/fail reading, not as decoration. Concentration on metadata or early-season observations is flagged as shortcut evidence the metrics missed.
**ADR:** 0027

### T-094 · Stratified reporting · M16 · deps: T-092
Results split by: matched vs relaxed negatives; high vs low prevalence; fallback-anchored vs cleanly-anchored parcels; per severity band.
**DoD:** Every stratum reported. **Fallback-anchored parcels never pooled silently with cleanly-anchored ones.**

**→ GATE G8 (CRITICAL)**

---

## Phase P9 — Statistics, inference, reporting

### T-095 · Significance testing · M15 · deps: T-094
Run every pre-registered test; apply Holm–Bonferroni across the ablation family.
**DoD:** Correction applied across the whole pre-declared family. MDE reported alongside every test. **Non-significant results at low power labelled "underpowered", never "no difference".**
**ADR:** 0021

### T-096 · Calibration analysis · M15 · deps: T-095
ECE, reliability diagrams, threshold sweeps for PACT and B6.
**DoD:** Diagrams produced for both. Operating threshold selected on validation, with the sensitivity curve reported.

### T-097 · Prediction and uncertainty · M17 · deps: T-095
`predict_parcels`, `mc_dropout_uncertainty`, `ensemble_uncertainty`.
**DoD:** Uncertainty produced for every parcel. Method documented and config-selectable.

### T-098 · Risk map generation · M17 · deps: T-097
`build_risk_map`, `reliability_mask`, GeoTIFF and GeoPackage export.
**DoD:** **Export raises without uncertainty or reliability mask.** Reliability mask excludes fallback-anchored parcels and parcels with too few valid observations. CRS asserted on export.

### T-099 · Tables · M18 · deps: T-095
Every table function in `02-MODULES.md` M18, with LaTeX export.
**DoD:** Every table generated from results files on disk. **No number transcribed by hand.** Significance table includes an MDE column.

### T-100 · Figures · M18 · deps: T-099
Decimation curves, reliability diagrams, confusion matrices, attention-vs-τ, lever contributions, example risk map.
**DoD:** All generated from results files. Consistent style. Readable in greyscale.

### T-101 · Provenance appendix · M18 · deps: T-099
`provenance_appendix` — config hash, data hash, git commit, seeds for every run.
**DoD:** All four identifiers present for every run in the results package.

### T-102 · Reproduction script · M18 · deps: T-100, T-101
`scripts/reproduce_all.sh`.
**DoD:** **Runs end to end from a clean checkout.** Documented runtime and hardware requirements. Tested on a fresh environment.

### T-103 · Limitations section · M18 · deps: T-094
Written limitations covering: severity floor; stress non-specificity (§10.3 outcome); label granularity; revisit heterogeneity; fallback-anchored parcels; peer contamination during epidemics; met features being district-scale not parcel-scale; wheat mask error; and any case where PACT did not beat B6.
**DoD:** Every item addressed with the actual measured evidence, not generic hedging.

**→ GATE G9**

---

## Task dependency summary

```
P0: 001→002→003→004→005→006→007→008 ; 009 ; 010(blocking, parallel)
P1: 011→012→013→(014)→015→016→017→018→020→021→105 ; 019 (parallel, must not be deferred)
P2: 022→023→024 ; 023→025→(026)→027→028→029→030 ; 025→031→032→033→034
    035→036,037 ; 034→038→039→040→041
P3: 041→042→043→044→045→046→047→048→049 ; 048→050→051 ; 048→052
P4: 020,045→053→054→055→056 ; 051,052→057→058→059,060
P5: 060→061→062,063→064 ; 061→065→066→067→068→069→070
P6: 057→071→072→073→074→075 ; 084,075→128 (G6 comparison, evaluated in P7)
P7: 060→076→077→078→079→080→081→082→083→084→085→086→087
P8: 087→088→089→090 ; 088,024→091 ; 088→092→093,094
P9: 094→095→096,097→098 ; 095→099→100,101→102 ; 094→103
```
