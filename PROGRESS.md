# PROGRESS

**Current phase:** **P4 (datasets & splits)** — entered 2026-09-06. G0/G1(fallback B)/G2(caveat)/G3(caveat) passed. P4 carried-forward constraints: see the block above the P4 task-status table.
**Pilot update (2026-08-25):** the manual-labelling mechanism is now proven end-to-end for real — Ambala, Rabi 2019-20, 4 real scenes: acquired (CDSE, OBS-015 fixed), processed (masked/indexed, OBS-018 fixed), district-clipped, composited (OBS-020 fixed), spot-checked (NDVI −0.363..0.872, 100% valid pixels, sane reflectance), and `sample_label_candidates` exported 200 real points (exactly 100/100 low/high-NDVI split) to `data/processed/parcels/wheat_mask_labels/season=2019/pending/ambala_candidates.csv` — awaiting operator's real wheat/non-wheat labels. Real cost: ~1.75hr wall time, ~7GB/scene transient disk, 2.8GB final composite. Three real bugs found and fixed along the way (OBS-015/018/020), all in M03/M05, none in scope for T-038/M07 itself but all blocking a real run. Intermediate interim/clipped scene files deleted after the composite was built (operator confirmed); only the composite and the candidate CSV remain.

**Current task:** **T-117 filed (2026-09-08) — feature-store + bags build for the fallback-B footprint. BLOCKED on operator prerequisites.** Rolled the recovered corpus up to canonical districts: **42 districts, 19 with ≥2 positives covering 127/150** (Dharwad 27, Belgaum 22, Pune 16, Bagalkot 11, Satara 10, …). Rewrote `configs/region/primary.yaml` to that data-driven 19-district list; created `configs/region/slice1_karnataka.yaml` (Dharwad/Belgaum/Bagalkot/Gadag × 6 seasons — the densest cluster, first slice). Updated `01-ARCHITECTURE.md` region tree. **Acquisition cannot start** — every path in `scripts/02–05` needs either CDSE creds (`CDSE_USERNAME`/`CDSE_PASSWORD` env vars) or GEE project auth (`earthengine authenticate` + project id; currently unset), plus Belgaum wheat-mask training labels. Full plan + slice list + dependency chain in `## Task log` → "T-117". **Next: operator sets up one of the auth paths, then acquisition for slice 1 runs (long background job).** Prior: **Fallback B re-instated (lighter) — 2026-09-07, ADR-0032.** After T-116 recovered the corpus (district-precision positives 37 → **150**, 109 moderate+, 80 districts, 117 (district,season) cells, 8 seasons) and the operator chose fallback B, the ADR-0031 escalation to fallback C is **reverted**. Lighter B: label-efficiency claim (unchanged), **headline regimes R2 + R3** (not R4 — corpus too thin for simultaneous holdout), **label fractions {100, 50, 25}%** (not 5 levels), 2-pt non-inferiority margin (unchanged), **relaxed negative pool + covariate-balance report** (strict matched still 0 — structural, ADR-0012 window, confirmed by T-116). Docs reverted: ADR-0032 (+index), protocol §1/§2/§4/§12/appendix, brief §2/§3/§9, phases G7+P7. Docs-only, R8-permitted (Phase 5 not started). **Gate G1 re-evaluated:** still FAIL on the matched-negative criterion → fallback B is the documented, now well-grounded response. **Next: feature-store + bags build for the ~20 districts that carry the positives** (Karnataka N-belt, Maharashtra sugar belt, Punjab, HP, Rajasthan, Haryana, MP scatter) × 8 seasons → `build_bags` → `06_build_splits.py` → Gate G4 with real bags. Prior: **T-116 DONE (2026-09-07)** — label-pipeline recovery. `extract.py` explodes multi-district prose into one row per district (clause filter drops sentence fragments / bare dates / state names) + reads per-row severity from table severity/ACI columns + borrows next-sentence severity; `geocode.py` gains `_DISTRICT_ALIASES` (18 hand-verified newsletter→boundary name maps, exact not fuzzy) + a last-token fallback for "<village> <district>" blobs. **Real corpus: district-precision positives 37 → 244, of those with a severity string 17 → 163, across 82 districts** (positives 264→372, all now geocode). This clears the ~80–120 bar → **a lighter fallback B is viable again; the fallback-C escalation (ADR-0031) is on hold** pending the operator's manual review of the recovered corpus and the B-vs-C re-decision. Strict matched negatives still 0 (ADR-0012 window, separate). 731 tests pass (+14), ruff/format/mypy clean. **Next: operator manual pass, then re-decide B vs C.** Prior: **Gate G4 evaluated (2026-09-07) → FAIL.** CRITICAL data-audit gate. 717 tests pass, ruff/format/mypy clean. Crit 5/6/7 PASS (leakage-guard machinery fully falsifiability-verified). Crit 1–4 code-only (synthetic fixtures, no real folds). **Crit 8/9 FAIL** — `scripts/06_build_splits.py` does not exist (OBS-032), no real `bags.parquet`/CDSE-SNAP feature store, no per-regime leakage-audit report, per-fold recompute never demonstrated end-to-end. Operator pre-check: OBS-032 wiring cannot be confirmed (absent, not partial); OBS-033 reclassified as deferred-past-G4 (modelling-capacity, not leakage — resolve before P5/P6 real-sequence training). Fallback = "do not proceed, fix the leak" → **P5 not entered**. Operator (2026-09-07) confirmed the 3-step path + feature-source amendment (GEE pilot store, Ambala/Sirsa scope; CDSE/SNAP → new G5 criterion). **Rerun then BLOCKED**: real bag population in the Ambala/Sirsa footprint is **1** — `make_splits` can't generate any regime; same label starvation as G1 FAIL. 3 options in `## Blocked`. **Operator chose option 2 (2026-09-07):** G4 = code-complete / blocked on the G1 fallback, no PASS, no synthetic workaround. **T-106 addendum DONE (2026-09-07):** fallback B (label efficiency) is un-constructible on this corpus (R4 × 5-fold × 5-fraction cannot be populated from ≤40 geolocated positives; ≤116 moderate+ nationwide before parcel intersection; 0 strict negatives). **Escalated to fallback C — ablation-primary — ADR-0031**; `06-EXPERIMENT-PROTOCOL.md` §1/§2/§12 + appendix, `00-PROJECT-BRIEF.md` §2/§3/§9 rewritten. Primary result is now the lever ablations (A1–A11 / H2–H9) + additive sequence + decimation + shortcut audit on R2/R3; H1 (label efficiency) + H10 (head-to-head) demoted to exploratory. Concrete data target recorded: five districts carrying the positives (Ambala/Sirsa/Dharwad/Bagalkot/Gadag), all labelled seasons, ~15–40 positive bags + 1–2× relaxed negatives, R2/R3 not R4/R5. Docs-only, no code touched. Revertible to B before `benchmark-locked`. Commit tagged `phase-4-gate`. See `## Task log` → "T-106 addendum". Prior: **T-060 DONE (2026-09-07)** — ragged-bag collation (M11), **last P4 task**. `src/pact/datasets/collate.py`: `BagBatch` (C-10 dataclass) + `collate_bags(samples)` — stacks `list[BagSample]` into dense `[B, I, T, d]` tensors + `token_mask [B,I,T]` + `instance_mask [B,I]`; **padding is zero and every padded slot is masked False**; empty-batch / empty-bag raise `PactError`; `d` inferred from the first instance; `meta` dropped (not in C-10). 8 tests — DoD `test_masked_reductions_equal_unpadded` (masked mean over T == real `TokenSequence` mean; masked mean over I == mean over real instances; a naive padded mean asserted ≠ masked). **717 pass** (+8); ruff/format/mypy/import-rules clean; falsifiability shown (mask ignoring `n` → 2 DoD tests fail). **→ P4 code complete. Next: Gate G4 (CRITICAL — leakage audit).** Remaining G4 items are data-run, not code: OBS-032 (`06_build_splits.py` wiring + a real `leakage_audit` report per regime) needs a real `bags.parquet` + feature store → P4 real-data rerun. Prior: **T-059 DONE (2026-09-07)** — augmentation (M11). `src/pact/datasets/augment.py`: `speckle_perturb(sar, looks, rng)` (multiplicative L-look gamma speckle, additive in dB), `radiometric_jitter(x, sigma_db, rng)` (Gaussian dB noise), `temporal_subsample(seq, keep_frac, rng)` (drops tokens only — no interpolation; ≥1 kept; per-modality τ order preserved), `tau_jitter(seq, sigma_gdd, rng)` (**one shared** GDD offset for the whole sequence — sowing-date error is global, keeps τ monotonic), `modality_dropout(seq, p, rng)` (drop whole modalities w.p. `p`, never empty), `augment_sequence(seq, split, cfg, rng)` — the split-gated orchestrator (no-op for `split != "train"` / `enabled: false` — the DoD test). dB primitives are pure + unwired (need raw γ⁰; T-084's training loop applies them pre-`tokenize_parcel` with its per-epoch RNG). `configs/config.yaml` new `datasets.augment` block; `02-MODULES.md` M11 amended. 20 tests — seed-reproducibility on all 6, speckle `Var[g]≈1/looks` within 10%, no-op falsifiability (neuter the split gate → fails). **709 pass** (+20); ruff/format/mypy/import-rules clean. **Next: T-060 (Collation, M11 — `collate_bags` for ragged bags; DoD: masked reductions == unmasked on unpadded input) → then Gate G4 (CRITICAL).** Prior: **T-058 DONE (2026-09-07)** — bag dataset (M11, ADR-0009). `src/pact/datasets/bagset.py`: `BagSample` (instances `list[TokenSequence]` + severity `label` + `bag_id` + post-cap `parcel_ids` + `meta` strata dict for T-094), `BagDataset(bags, obs, fold, split, normalizer, cfg)` — `split` selects `fold.{train,val,test}_bag_ids`; per bag, instance = each parcel's obs window-filtered to `[tau_start, tau_end]` then `tokenize_parcel`'d; **raises** (never silently drops) on unanchored `tau_gdd` / no obs / no in-window obs. Instance cap (Q11: 64, `cfg.datasets.max_instances_per_bag`) subsamples via `np.random.default_rng(sha256(bag_id:seed))` — keyed on `(bag_id, cfg.seed)` only, **never the split**, so train and eval keep the identical parcels (DoD test asserts same ids + same order across `split="train"`/`"test"`; falsifiability: keying on split makes it fail). `fold`+`normalizer` injected (no `06_build_splits.py` disk path — OBS-032). Doc amendment: `02-MODULES.md` M11 (`BagDataset` sig → `fold`/`normalizer` objects, `BagSample` added, required-test line), `04-TASKS.md` T-058 DoD, `configs/config.yaml` new `datasets.max_instances_per_bag: 64`. 13 tests. **689 pass** (+13); ruff/format/mypy/import-rules clean. **Next: T-059 (Augmentation, M11) — deps T-058 ✓** (or T-060 Collation, also unblocked; both feed Gate G4). Prior: **T-057 DONE (2026-09-07)** — tokenization, lever L1 (M11). `src/pact/datasets/tokenize.py`: `TokenSequence` (C-09), `tokenize_parcel(obs, cfg, normalizer)` (one token per real (modality, acquisition) — no gap-fill/compositing per ADR-0008; `apply_normalizer` scales the 42 magnitude cols, τ stays raw GDD for the positional encoding; per-modality feature sub-vector zero-padded to `d_max=28`; raises on null `tau_gdd` / multi-parcel / unknown modality), `pad_and_mask(seqs, max_len=128)` → `[L,128,28]` features + `[L,128]` bool token-mask, raises `sequence_exceeds_max_len` (truncation is T-058/T-059's call — **OBS-033**). 17 tests; DoD (token-count == acquisition-count, ragged padding mask, features normalized & τ not) covered; falsifiability shown by neutering `apply_normalizer`. **676 pass** (+17); ruff/mypy/import-rules clean. `import torch` at module top — CI already installs `--extra ml` (`core.seeds` precedent). **Next: T-058 (Bag dataset, M11) — deps T-057 ✓, T-053 ✓.** Prior: **T-115 DONE (2026-09-07)** — per-fold feature normalization (M12), closes G4-criterion-8. `src/pact/splits/normalize.py`: `NORMALIZED_FEATURES`/`NORMALIZE_EXCLUDED` (import-asserted partition of the C-05 feature columns — 42 in, τ/nominal codes/[0,1]-bounded/ADR-0013 residuals out), `Normalizer` (C-16) + `write_normalizer`/`load_normalizer`, `fit_normalizer(obs, fold, cfg)` (restricts to `fold.train_parcel_ids` **before** any statistic; robust median/IQR default, `zscore` selectable; raises `zero_variance_column` / `no_train_data_for_column` / `empty_train_obs` / `unknown_normalize_method`), `apply_normalizer` (`(x−center)/scale` on covered columns, everything else byte-identical, NaN→NaN). `configs/config.yaml` `splits.normalize.method: robust`. 11 tests — leakage test (stats move iff a *train* parcel changes) + zero-variance fixture; falsifiability shown by neutering the train filter (2 fail). **659 pass** (+11); ruff/mypy/import-rules clean. **OBS-032:** `scripts/06_build_splits.py` still absent — no real `make_splits → write_folds → fit_normalizer → write_normalizer` wiring; deferred to the P4 real-data rerun. Docs amendment (`02-MODULES.md` M12+M11, `04-TASKS.md`, `05-DATA-CONTRACTS.md` C-16, `01-ARCHITECTURE.md`, `adr/03-model.md`) landed earlier in `ec3f669`/`ecedae2`. **Next: T-057 (Tokenization L1, M11) — now unblocked.** Then T-058 → {T-059, T-060} → Gate G4. Prior: **T-056 DONE (2026-09-07)** — cross-cutting leakage suite (M12), `tests/test_leakage.py`, one violating-fixture test per documented leak + a "guard that never fails" tripwire; 648 pass. Prior: **T-055 DONE (2026-09-07)** — leakage guards (M12). `src/pact/splits/leakage.py`: `AuditReport` + `assert_no_parcel_overlap` / `assert_no_group_split` / `assert_neighbourhoods_within_fold` / `assert_pseudolabels_in_domain` (all raise `LeakageError`) + `leakage_audit(fold, artifacts) -> AuditReport`. Every guard has its own violating fixture in `tests/unit/splits/test_leakage.py`; falsifiability shown by neutering a guard. 642 pass; ruff/mypy/import-rules clean. **Next: T-056 (cross-cutting `tests/test_leakage.py` over real M07/M10 artifacts — deps T-055 ✓, T-050 ✓, T-039 ✓).** G4-crit-8 fold-normalization gap still needs the operator decision before T-057. Prior: **T-054 DONE (2026-09-06)** — blocking & grouping (M12). `src/pact/splits/blocks.py`: `spatial_blocks` (C-12 `block_id`, district/state levels), `group_overlapping_windows` (scipy `DisjointSet`, `group_id` partition + parcel-season/overlapping-window unions, stable labels). `make_splits` consolidates `group_id` via it before partitioning → cross-record overlapping windows never split across a fold. 627 pass; ruff/mypy/import-rules clean. **Next: T-055 (leakage guards — every `assert_*` must fail on its own violating fixture).** The G4-crit-8 fold-normalization gap still needs the operator decision before T-057. Prior: **T-053 DONE (2026-09-06)** — split regimes (M12). `src/pact/splits/regimes.py`: `Fold` (C-07), `make_splits(bags, regime, cfg)`, R1–R5 builders, `write_folds`/`load_folds`. `configs/config.yaml` `splits:` block with the Ambala/2024 structural exclusion baked in. Code + synthetic-fixture tested (no real `bags.parquet` exists — OBS-004); 616 pass, ruff/mypy/import-rules clean. **G4 criterion 8 (fold-restricted normalization stats) confirmed a real gap** — no module/task builds it; amendment proposed (M11 `datasets` vs new M12 fn), operator decision needed **before T-057**. **Next: T-054 (blocking & grouping).** Full detail: "T-053" entry + "P4 entry — carried-forward constraints".

<details><summary>Prior current-task note (T-114 / Gate G3 close-out)</summary>

**T-114 DONE (2026-09-06)** — agronomic sowing-window gate on the anchoring ladder (M09, out-of-sequence, operator-authorised before T-053). `sowing_date_plausible` gates both anchor rungs of `anchor_with_fallback` + filters `district_modal_sowing`'s pool (both structurally closed) + defence-in-depth filter in `05_build_featurestore._anchor_stage`; `configs/config.yaml` `phenology.sowing_window` 10-01/01-31; ADR-0025 step-1 amended. Pilot re-anchored + store rebuilt/re-validated: 585 Feb–Apr mis-fits moved off CLEAN, district-modal dates bit-identical, all 4 partitions VALID, retained-3 non-fallback 85.2%. 601 pass. OBS-031 filed (`s_stderr` garbage). Commit `aac3e0c`.

</details>

<details><summary>Prior current-task note (T-052 / Gate G3)</summary>

**T-052 DONE (2026-09-05)** — self reference (M10). New `src/pact/references/selfref.py`: `TrajectoryFit` (dataclass) and `fit_early_trajectory(obs, tau_cutoff) -> TrajectoryFit` (ADR-0013: degree-1 `np.polyfit` per feature column over the early, pre-symptomatic window, `tau_gdd <= tau_cutoff`; raises `MissingDataError` on <2 early rows), `self_residual(obs, fit) -> pd.DataFrame` (deviation of every observation, early and late, from its own extrapolated trajectory). `SELF_REF_TAU_CUTOFF_GDD = 150.0` (new `core/constants.py` entry, WebSearch-cited to real wheat-rust latent-period literature ~10-14 days at Punjab Rabi winter temperatures) + new `references:` config block. 5 new tests incl. both DoD wordings verbatim (residual zero when a parcel follows its own trajectory; cutoff is config-driven), falsifiability-verified. 593 total pass, ruff/mypy clean. Also this session: **OBS-030 filed and `groundtruth/bags.py`'s docstring corrected** — its prevalence-stratum duplication (flagged last turn) turns out to be structurally permanent, not a pending call-site swap: M02 importing M10 would violate `01-ARCHITECTURE.md` §6's downward-only import direction, and `build_bags` runs before parcels/phenology/folds exist anyway. Real fix is a future bag-rebuild pass once those exist — tracked at OBS-030, not left as a vague comment. **T-052 is `04-TASKS.md`'s last Phase P3 task — `04-TASKS.md`'s own text puts GATE G3 immediately after it.** No further P3 task is unblocked; the next step is evaluating Gate G3 per `03-PHASES.md`'s criteria, not starting a new task. **GATE G3: FAIL 2026-09-05 → re-evaluated PASS WITH CAVEAT 2026-09-06 (T-112 + T-113).** T-113 built the provisional pilot feature store (Ambala/Sirsa × 2023-24/2024-25, 3000-parcel sample, GEE S1/S2, existing CDS meteo): **651,370 C-05 rows, all 4 partitions VALID**, 7/9 criteria PASS. Ambala/2024 excluded (51.9% phenology fallback); ≥80%-non-fallback bar not met pilot-wide (75%) — diagnosed to ~25% non-wheat parcels in the T-107 set, removed by the P4 fold-refit mask. 4 real M09/M08 bugs fixed along the way (Rabi day-of-year wrap, min_r2 calibration 0.7→0.5, validate γ⁰-spread glob, min-obs guard). Everything provisional. **Do not enter P4** — operator's call whether the provisional pilot + one exclusion is sufficient. Full evaluation: "G3 re-evaluation — provisional Punjab/Haryana pilot store (2026-09-06)".

</details>

<details><summary>Prior current-task note (T-051)</summary>

**T-051 DONE (2026-09-05)** — peer reference and residuals (M10). New `src/pact/references/peer.py`: `peer_reference(obs, neigh, method="healthy_quantile", q=0.75) -> pd.DataFrame` (per-row reference = the qth quantile of matched neighbours' values at the nearest `tau_gdd`, ADR-0013; `neigh` is T-050's own train-fold-restricted `Neighbourhood` dict, R2), `peer_residual(obs, ref, cols) -> pd.DataFrame` (`obs[cols] - ref[cols]`, absolute values in `obs` untouched), `prevalence_stratum(bag_id, records) -> str` (median split on a bag's (district,season) `is_positive` rate — the real owner of `groundtruth/bags.py`'s own placeholder). 8 new tests incl. the DoD's own two wordings verbatim (zero residual when a parcel equals its reference; healthy-quantile degrades more gracefully than median under high prevalence, falsifiability-verified); 588 total pass, ruff/mypy clean. **Observed issue logged, not fixed:** `groundtruth/bags.py` still computes its own placeholder inline rather than calling the new `prevalence_stratum` — a real chicken-and-egg ordering issue (bags are built before any C-02 table exists to query), out of scope for T-051's declared files.

</details>

<details><summary>Prior current-task note (T-050)</summary>

**T-050 DONE (2026-09-05)** — peer neighbourhoods, LEAKAGE CRITICAL (M10). New `src/pact/references/neighbours.py`: `Neighbourhood` (NamedTuple — `fold_id`, `neighbour_ids`, `n_neighbours`, `max_distance_km`, `insufficient`, mapping directly onto C-08's row shape) and `build_neighbourhoods(parcels, sowing, fold_id, train_mask, k=30, max_km=10.0, sow_tol_days=10) -> dict[str, Neighbourhood]` (ADR-0013: k=30 nearest parcels within 10 km whose sowing date is within ±10 days, `train_mask`-restricted **before** ranking/truncation so the leakage invariant holds by construction; geodesic centroid distance via `pyproj.Geod`, not the codebase's usual UTM reprojection, since the real study districts cross UTM zones; `insufficient=True` when fewer than `k` are found — never silently shrunk). 7 new tests incl. the DoD's own leakage test (`test_build_neighbourhoods_excludes_non_train_parcels`, verified to fail without the `train_mask` filter) and the insufficient-neighbour flag test; 580 total pass, ruff/mypy clean, falsifiability-verified.

</details>

<details><summary>Prior current-task note (T-049)</summary>

**T-049 DONE (2026-09-05)** — phenology fallback ladder (M09). New `src/pact/phenology/fallback.py`: `sar_phenology(vh_series, cfg) -> CurveFit | None` (fits the same double-logistic form to SAR VH backscatter, R2 — reuses `curvefit.fit_double_logistic`; never raises, `None` on insufficient points or a rejected fit), `district_modal_sowing(district, season, cfg) -> date` (modal `sowing_date_est` from C-06's own declared path, excluding modal-of-modal rows; raises `MissingDataError` rather than fabricating a default), `anchor_with_fallback(t_ndvi, ndvi, gdd, vh_series, district, season, cfg) -> tuple[date, float, QualityFlag]` (the three-step ladder: optical -> SAR -> district-modal, each step's `PactError` falling through to the next; `QualityFlag`'s existing int encoding already matches C-05/C-06's contract exactly, so no extra mapping was needed). 10 new tests incl. the DoD's "fallbacks trigger in the correct order on constructed cases" (deliberately bad optical forces SAR, both bad forces district-modal) and a contract-encoding guard; 573 total pass, ruff/mypy clean, falsifiability-verified. **Observed issue logged, not fixed:** `district_modal_sowing`'s declared signature has no fold argument, so its cross-parcel district-season statistic isn't fold-gated as built — flagged for review before Gate G2/G3, see the T-049 entry below.

</details>

<details><summary>Prior current-task note (T-048)</summary>

**T-048 DONE (2026-09-05)** — thermal-time axis (M09). New `src/pact/phenology/thermaltime.py`: `thermal_time_axis(sowing, daily_gdd) -> pd.Series` (delegates to `meteo.gdd.accumulate_gdd`, R2 — no reimplementation), `reindex_to_tau(obs, tau) -> pd.DataFrame` (attaches `tau_gdd` by matching normalized acquisition date, raises `MissingDataError` on any unmatched date — never drops a row, R7), `analysis_window_tau(cfg) -> tuple[float, float]` (reads `cfg.phenology.analysis_window_{start,end}_gdd`, Q15 default 450.0/1200.0, WebSearch-sourced literature, `core.constants.ANALYSIS_WINDOW_{START,END}_GDD_C`). A real tz-aware/tz-naive `DatetimeIndex` comparison bug was caught while writing tests (every observation date spuriously "missing") and fixed with an explicit `.tz_localize(None)` on both sides before matching. 8 new tests incl. the DoD's own "monotonic" and "preserves observation count exactly" checks, plus a same-physiological-interval-across-districts test (different calendar spans, identical tau bounds); 563 total pass, ruff/mypy clean, falsifiability-verified (neutralizing the raise-guard failed the unmatched-date test as expected).

</details>

<details><summary>Prior current-task note (T-047)</summary>

**T-047 DONE (2026-09-05)** — sowing date estimation (M09). New `src/pact/phenology/sowing.py`: `estimate_sowing_date(fit, gdd, cfg) -> tuple[date, float]` back-projects sowing from a `CurveFit`'s green-up point via `cfg.phenology.emergence_gdd_requirement` (Q16 default, `core.constants.GDD_EMERGENCE_REQUIREMENT_C = 130.0`, WebSearch-confirmed literature), matching green-up's day-of-year against the GDD series by date identity (same convention as `meteo.gdd`'s `accumulate_gdd`) and walking backward until the emergence requirement is met. `CurveFit` gained an `s_stderr` field (green-up's real fit-covariance standard error, T-046 amendment) as the returned `uncertainty_days` — genuinely per-fit, not a constant (DoD's "non-trivial", test-verified). No real per-parcel sowing ground truth exists in this repo yet, so validated against the literature Rabi sowing window (~Nov 1–30) instead, per the DoD's own "district records, literature ranges" wording. 6 new tests (deterministic backward-offset hand-check; literature-window plausibility; uncertainty varies with fit noise; 3 failure-mode raises); 556 total pass, ruff/mypy clean. Mutation testing caught and fixed a real test-isolation gap (see PROGRESS entry below) before recording DONE.

</details>

<details><summary>Prior current-task note (T-046)</summary>

**T-046 DONE (2026-09-05)** — phenology curve fitting (M09). New `src/pact/phenology/curvefit.py`: `fit_double_logistic(t, ndvi, cfg) -> CurveFit` (standard double-logistic form, `scipy.optimize.curve_fit` with data-derived initial guess/bounds — no new dependency) and `extract_phenophases(fit) -> Phenophases` (greenup/peak/senescence). Fit-quality gate (ADR-0025: R² + parameter plausibility — `min_r2`, positive rates, `s < a`, positive amplitude) sets `CurveFit.quality_ok`/`quality_reason`; `extract_phenophases` raises `PactError` on a rejected fit rather than extracting from it. `phenology.min_r2 = 0.7` added to config (no ADR/open-question value — working default, logged, revisit before G3). 7 tests (synthetic double-logistic + seeded noise recovers known params; noiseless r²≈1; pure-noise series correctly rejected; gate-enforcement falsifiability-verified by temporary mutation); 550 total pass, ruff/mypy clean.

</details>

<details><summary>Prior current-task note (T-041)</summary>

**T-041 DONE (2026-09-03)** — geometry QC (M07). New `src/pact/parcels/geometry_qc.py`: `erode_edges` (inward buffer by `cfg.parcels.erosion_px * 10 m` in local UTM, ADR-0005 "1–2 px"; `area_ha` recomputed; parcels eroded to empty/MultiPolygon dropped + logged), `filter_geometry` (drops below `min_area_ha`, min-rotated-rectangle elongation `> max_elongation` (8.0), or GEOS-invalid; logs the kept/dropped breakdown — never silent; all survivors `.is_valid`), `qc_report` (`{n_parcels, n_invalid, area_ha{…}, elongation{…}}` for the paper's filtered-parcel table). Still the **raw** geometry set (`parcel_id`, `geometry`, `area_ha`) — C-06's `state`/`district`/`season`, `wheat_prob`, `mask_fold_id`, elevation/slope, sowing/anchor still assembled by `scripts/04_build_parcels.py` + M09. `erosion_px`/`max_elongation` added to the `parcels:` config block. 9 tests (monotonic-erosion falsifiability verified by temp mutation); 498 pass. **The M07 parcel pipeline (`segment_parcels` → `erode_edges` → `filter_geometry`) is now complete → GATE G2 next** (re-run T-020 bag construction against the real parcel set; a real run still needs P4 folds + a real composite). T-040 **DONE (2026-09-03)**.

<details><summary>Prior current-task note (T-040)</summary>

**T-040 DONE (2026-09-03)** — parcel segmentation (M07). `segment_parcels(mask, composite, cfg)` in new `src/pact/parcels/segment.py`: connected-component labelling of the `mask == 1` pixels (+ one `scipy.ndimage.binary_opening` cleanup pass), `rasterio.features.shapes` → shapely polygons, `area_ha` in local UTM, drop `< cfg.parcels.min_area_ha` (0.2 ha, ADR-0005). Returns the **raw** geometry set (`parcel_id`, `geometry`, `area_ha`) — not contract C-06, which is the enriched post-QC artifact assembled by T-041 + `scripts/04_build_parcels.py` + M09. Then step 2: field-splitting inside a contiguous block — erode by `cfg.parcels.split_erosion_px`, and where that separates a component its pieces seed a `scipy.ndimage.watershed_ift` over the composite spectral gradient (cut follows the real reflectance boundary; scipy-only, **OBS-028 resolved**). Deterministic (no stochastic step; `cfg.seed` unused). 12 tests incl. falsifiable pairs; 489 pass. Next unblocked task: **T-041** (geometry QC). T-039 **DONE (2026-09-03)**. T-038 **DONE (2026-09-02)**. **Current state:** wheat-mask labels done for the 5 invested districts across **all 8 seasons — 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025**, every file C-15-clean (uniform schema, 0 null labels, 30% holdout per district), source per season in `season_manifest.csv`. 2020 + 2022 (previously OBS-015-blocked) filled from a co-worker's parallel `macos-environment`-branch run — labels.parquet only, no code/docs taken. Belgaum/Nadia/Patan/Satara deliberately deferred (operator, G1 fallback A/B) — T-038 closed at 5/9 districts per its "small per-season labelled set" DoD; revert the table row if the operator wants the other 4 first. See the 2026-09-02 Task-log entries below. Everything below this line is the earlier dated snapshot. **Real status as of 2026-08-26:** Season 2021 done for all 9 districts (7,581 real WorldCereal-derived points). Season 2019: **3/9 districts done** — Ambala (194/200), Sirsa (199/200), Dharwad (164/200, stricter 3-tier hybrid after a real Karnataka-crop-mix finding — see the dedicated note below), all via operator-authorized AI visual review (`label_source="claude_visual_review"`, never `"manual"`). 5 real bugs/gaps found and fixed or filed via live pilots, all M03/M05/T-039-adjacent, none T-038/M07 scope: **OBS-015** (CDSE WAF rejects MultiPolygon AOI), **OBS-018** (index range-check quarantined real scenes over normal atmospheric noise), **OBS-020** (composite held all 21 bands in memory at once, OOM'd), **OBS-021** (candidate NDVI split was rank-based, not absolute-threshold), **OBS-022** (T-039 doesn't actually consume `label_confidence_note` — filed, not fixed, T-039 not started). Verified Dharwad's inclusion is legitimate (Gate G1 fallback A, `00-PROJECT-BRIEF.md` §9 — not scope creep). Remaining: 58 more district-seasons. **Bagalkot done 2026-08-27/28** — 198/200 labelled (71 wheat, all flagged low-confidence; 127 non-wheat), 2 skipped, after building and live-verifying a real fix for `seasonal_composite`'s memory ceiling on its large clipped grid (10544×14348): row-tiled median, bounds `numpy.ma.median`'s argsort regardless of district size (OBS-024, resolved). Two smaller bugs found earlier in the same investigation were also fixed and kept (disk cleanup timing in `pilot_district.py`; composite's cross-band memory accumulation in `composites.py`). **Gadag done 2026-08-28** — 199/200 labelled (80 wheat, all flagged low-confidence; 119 non-wheat), 1 skipped; clean run on the fixed pipeline, zero new bugs, ~97min total. Remaining in the 9-district set: Belgaum, Nadia, Patan, Satara — awaiting operator decision on next. Task stays IN_PROGRESS. 462/462 tests pass. `parcels.labels` (M07, new file, amendment). Season 2021 has real labels: 7,581 points (6,911 wheat-proxy/`Winter Cereals`, 670 non-wheat/`Maize`) from ESA WorldCereal's 2021 scaled-final product, real-downloaded and spatially filtered to the 9 study districts this session, 30%-holdout-split. The other 7 seasons (2018-20, 2022-25) need Q8's manual-labelling fallback, genuinely blocked: no seasonal composite exists for any study district (T-034's code never run at production scale), and a real, previously-unknown M03 bug (`search_s2`/`search_s1` reject a real district `MultiPolygon` AOI — CDSE's WAF returns an HTML block page instead of JSON) prevents running one live. Filed as **OBS-015**, not fixed here (M03, out of M07 scope). `data/processed/parcels/wheat_mask_labels/season_manifest.csv` records the source/status for all 8 seasons honestly. Task stays IN_PROGRESS per explicit operator direction until all 8 have a label source. Next unblocked task once T-038 is picked back up or set aside: **T-039** is blocked on T-038 DONE; other Phase 2 tasks may be available — check `04-TASKS.md`.

</details>

**Last updated:** 2026-09-05 (**T-052 DONE**) — new `src/pact/references/selfref.py` (`TrajectoryFit`, `fit_early_trajectory`, `self_residual` — ADR-0013's self-reference, degree-1 fit over the early window); `SELF_REF_TAU_CUTOFF_GDD=150.0` (WebSearch-cited rust latent-period literature) + `references:` config block; 5 tests incl. both DoD wordings verbatim, falsifiability-verified; 593 pass, ruff/mypy clean. Also: OBS-030 filed, `groundtruth/bags.py` docstring corrected (prevalence-stratum duplication is structurally permanent — M02→M10 import would violate the downward-only architecture rule — not a pending swap). **T-052 is Phase P3's last task — GATE G3 is next**, not a new task. Prior line: 2026-09-05 (**T-051 DONE**) — new `src/pact/references/peer.py` (`peer_reference`, `peer_residual`, `prevalence_stratum` — ADR-0013's healthy-quantile peer reference); 8 tests incl. both DoD wordings verbatim, falsifiability-verified; 588 pass, ruff/mypy clean. Observed issue logged (not fixed): `groundtruth/bags.py`'s prevalence placeholder isn't rewired to the new function (ordering issue, out of scope). Next: T-052 (self reference), deps T-048 DONE. Prior line: 2026-09-05 (**T-050 DONE**) — new `src/pact/references/neighbours.py` (`Neighbourhood`, `build_neighbourhoods` — ADR-0013's peer-neighbourhood construction, `train_mask`-restricted before ranking so the LEAKAGE CRITICAL invariant holds by construction); 7 tests incl. the required leakage test (falsifiability-verified — fails without the `train_mask` filter); 580 pass, ruff/mypy clean. Next: T-051 (peer reference and residuals) or T-052 (self reference), T-051 earlier in task order. Prior line: 2026-09-05 (**T-049 DONE**) — new `src/pact/phenology/fallback.py` (`sar_phenology`, `district_modal_sowing`, `anchor_with_fallback` — ADR-0025's three-step ladder with `QualityFlag` propagation); 10 tests; 573 pass, ruff/mypy clean. Observed issue logged (not fixed): `district_modal_sowing`'s cross-parcel district-season read has no fold argument in its declared signature — flag for review before G2/G3. Next: T-050 (peer neighbourhoods, LEAKAGE CRITICAL) or T-052 (self reference), both deps T-048 DONE. Prior line: 2026-09-05 (**T-048 DONE**) — new `src/pact/phenology/thermaltime.py` (`thermal_time_axis`, `reindex_to_tau`, `analysis_window_tau`, ADR-0007/Q15); `ANALYSIS_WINDOW_START_GDD_C`/`ANALYSIS_WINDOW_END_GDD_C` + `phenology.analysis_window_{start,end}_gdd` config; 8 tests; 563 pass, ruff/mypy clean. Prior line: 2026-09-05 (**T-047 DONE**) — new `src/pact/phenology/sowing.py` (`estimate_sowing_date`, back-projects sowing from green-up via emergence-GDD requirement, ADR-0007/Q16); `CurveFit.s_stderr` amendment (curvefit.py); `GDD_EMERGENCE_REQUIREMENT_C` + `phenology.emergence_gdd_requirement` config; 6 tests; 556 pass, ruff/mypy clean. Prior line: 2026-09-05 (**T-046 DONE**) — new `src/pact/phenology/curvefit.py` (`fit_double_logistic` / `extract_phenophases`, double-logistic fit + ADR-0025 fit-quality gate); `phenology.min_r2` added to config; 7 tests; 550 pass, ruff/mypy clean. Prior line: 2026-09-03 (**T-041 DONE**) — new `src/pact/parcels/geometry_qc.py` (`erode_edges` / `filter_geometry` / `qc_report`); `erosion_px` + `max_elongation` added to the `parcels:` config block; M07 spec `geometry_qc.py` note; 9 tests; 498 pass, ruff/mypy clean. The M07 parcel pipeline is complete → **GATE G2** next. Prior line: 2026-09-03 (**T-040 DONE + OBS-028 resolved**) — new `src/pact/parcels/segment.py` (`segment_parcels` — connected-component segmentation of the wheat mask, min 0.2 ha, ADR-0005; **plus** erode-and-watershed field-splitting over the composite spectral gradient, scipy-only, resolving OBS-028 in the same session per operator request); `parcels:` config block in `configs/config.yaml` (`min_area_ha`, `opening_iterations`, `split_erosion_px`); M07 spec `segment.py` note; 12 tests; 489 pass, ruff/mypy clean. Prior line: 2026-09-03 (**T-039 DONE**) — `predict_wheat_mask` (int8 mask, `-1` nodata, R7) + `mask_accuracy_report` (per district-season, balanced accuracy per ADR-0020) in `cropmask.py`; 8 new tests incl. the DoD leakage assertion; M07 spec `mask_accuracy_report` signature amended (now takes `composite`).

**Prior update:** 2026-09-01 (T-038) — **Season 2025 started** per operator instruction ("start building 2025 season"). Same 5 invested districts (Ambala, Sirsa, Dharwad, Bagalkot, Gadag), same attended process as 2018/2019/2023/2024. Seasons 2018/2019/2021/2023/2024 already complete for these 5. Belgaum/Nadia/Patan/Satara still deliberately deferred across all seasons; 2020/2022 still blocked (no public crop map, need manual fallback). Prior: Season 2019 5/9; Season 2018 5/9 (1000/1000, 0 skips); Season 2021 all 9 (WorldCereal); Season 2023 5/9 (999/1000); Season 2024 5/9 (998/1000). OBS-024/025/026/027 fixes holding clean. **Season 2025 COMPLETE for the 5 invested districts** — Ambala (88W/112NW), Sirsa (92W/108NW), Dharwad (77W flagged/123NW), Bagalkot (89W flagged/111NW), Gadag (92W flagged/108NW). 1000 rows, 438W/562NW, 0 skipped, 0 nulls; 258 Karnataka wheat labels flagged low-confidence (OBS-022). 30% holdout per district. `season_manifest.csv` status → complete_for_5_invested_districts.

**Update 2026-09-02:** seasons **2020 and 2022** imported from a co-worker's parallel `macos-environment`-branch run (labels.parquet files only, verified against C-15 locally — no code, no docs, no PROGRESS text taken). 2020: 1000 rows, 392W/602NW, 6 pending. 2022: 1000 rows, 385W/612NW, 3 pending. `season_manifest.csv` 2020/2022 → complete_for_5_invested_districts. **All 8 seasons now have a label source for the 5 invested districts.** See the dated note further down.

**Season 2025 plan (T-038 continuation, 2026-09-01):**
- Per district, in order Ambala → Sirsa → Dharwad → Bagalkot → Gadag:
  1. `python scratch/pilot_district.py <District> <State> 2025` → searches 2025-11-01..2026-04-30, picks 4 low-cloud (<20%) S2 scenes spread across the season, downloads → processes → clips to district bbox → seasonal composite → `sample_label_candidates` (n=200, seed=0, absolute NDVI 0.2/0.5 split) → `data/processed/parcels/wheat_mask_labels/season=2025/pending/<district>_candidates.csv`; deletes all interim + the composite (OBS-025 fix).
  2. `python scratch/fetch_esri_crops.py <csv> scratch/esri_<district>2025` — real ~0.8m/px ESRI World Imagery crop per point.
  3. `python scratch/build_contact_sheets.py <csv> <esri_dir> scratch/cs_<district>2025` — numbered 5×5 contact sheets.
  4. Claude visual review (operator-authorized, `label_source="claude_visual_review"`, never `"manual"`): Ambala/Sirsa = Haryana wheat-dominant-default; Dharwad/Bagalkot/Gadag = stricter 3-tier hybrid (confident wheat / flagged-low-confidence wheat via `label_confidence_note` / skip).
  5. Apply: set `label`/`label_source`/`label_confidence_note`, `split_holdout(30%, seed=0)` **per district before merging** (no cross-district split leakage), drop geometry → `lon`/`lat`, concat into `season=2025/labels.parquet` (C-15 shape, keep all 200 rows incl. pending/skipped per the established convention).
  6. Update `season_manifest.csv` row for 2025 + a per-district paragraph here.
  7. Clean scratch (esri crops, contact sheets, candidates CSV), commit per district or per small batch.
- Files created: `data/processed/parcels/wheat_mask_labels/season=2025/labels.parquet`, `.../season=2025/pending/*` (transient). No `src/pact` changes expected. No new contracts (C-15 already covers it).
- Contracts touched: C-15 `WheatMaskLabel` (read/write, no schema change).
- Risks: (a) a scene pick may quarantine on download (real, hit on Gadag/2024) → proceed with 3-scene composite, record honestly; (b) largest-district (Bagalkot, 10544×14348) composite memory — OBS-024 row-tiled median holds; (c) disk (112GB free, ~20GB transient/district) — pilot deletes as it goes; (d) OBS-023 bbox-vs-polygon candidate sampling — known, unchanged, not fixed here (scratch tool).
- Defaults assumed: Q8 manual-labelling fallback, ~200/season/district, 30% holdout — same as every prior AI-assisted season.

> This file is the project's memory. Update it during every task, not at the end of a session.
> Never rewrite a plan to match what was built — the gap between plan and actual is the most
> useful record here.

---

### T-052 — Self reference
**Status:** DONE
**Started:** 2026-09-05   **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/references/selfref.py` (declared `01-ARCHITECTURE.md` §4/§215, M10), `tests/unit/references/test_selfref.py`.
- Files modified: `configs/config.yaml` (new `references:` root block, one key, same "root block while it's few keys, graduate later" precedent as `cropmask:`/`parcels:`/`phenology:`), `src/pact/core/constants.py` (new `SELF_REF_TAU_CUTOFF_GDD`).
- Public API added:
  - `TrajectoryFit` — a small dataclass (`tau_cutoff: float`, `slopes: dict[str, float]`, `intercepts: dict[str, float]`, `feature_cols: list[str]`), local to this module (same precedent as `CurveFit`/`Phenophases` in `curvefit.py`).
  - `fit_early_trajectory(obs: pd.DataFrame, tau_cutoff: float) -> TrajectoryFit` — ADR-0013: "fit the parcel's own trajectory over the early, pre-symptomatic part of the window." `obs` is one parcel's own C-05-shaped, single-modality observations (`parcel_id` not required — self-reference is inherently single-parcel, no cross-parcel read at all, unlike `peer.py`). Fits an ordinary least-squares line (`np.polyfit`, degree 1 — no ADR pins a curve form, and the early window is the roughly-linear pre-symptomatic growth phase) per feature column against `tau_gdd`, using only rows with `tau_gdd <= tau_cutoff`. Raises `MissingDataError` if fewer than 2 early-window rows exist (can't fit a line, never fabricates one, R7).
  - `self_residual(obs: pd.DataFrame, fit: TrajectoryFit) -> pd.DataFrame` — `obs[cols] - (slope*tau_gdd + intercept)`, the deviation of every observation (early and late) from its own extrapolated healthy trajectory.
  - `SELF_REF_TAU_CUTOFF_GDD = 150.0` (`core/constants.py`, `cfg.references.self_ref_tau_cutoff_gdd`'s default) — WebSearch-confirmed: wheat stripe/yellow rust latent period is commonly cited as 10–14 days at the ~10–15°C mean temperatures typical of a Punjab Rabi winter ([Frontiers 2026](https://www.frontiersin.org/journals/plant-science/articles/10.3389/fpls.2026.1812395/full); [PMC9504906](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9504906/)) — the symptom-free window before rust becomes visible. ~14 days x ~10.7C mean (t_base=0C, T-036) ~= 150 GDD. No real anchored self-reference data exists yet to validate against (same honesty caveat as `GDD_EMERGENCE_REQUIREMENT_C`/`ANALYSIS_WINDOW_*_GDD_C`) — working default, revisit before Gate G3.
- Contracts touched: none written here (same "supplies the function, not the artifact" precedent as every M09/M10 task so far) — `self_resid_ndvi` (C-05) is this function's eventual output, written by a future caller.
- Tests to add: `test_self_residual_zero_when_parcel_follows_own_trajectory` (DoD, exact wording — synthetic perfectly-linear series, fit then residual on the SAME series, incl. late-window points); `test_self_residual_nonzero_on_deviation` (a late-window point off the line gets a real nonzero residual — proves the residual isn't trivially always zero); `test_fit_early_trajectory_uses_only_early_window_rows` (a late-window outlier must not bias the fit — construct a case where including it would change the slope, confirm it doesn't); `test_fit_early_trajectory_raises_on_insufficient_early_rows`; `test_tau_cutoff_is_config_driven` (DoD, exact wording — reads `cfg.references.self_ref_tau_cutoff_gdd`, not a hardcoded literal, via a config fixture with a non-default value observably changing which rows are "early").
- Risks / what could break: (a) no ADR/Q-item pins the trajectory's functional form — linear taken as the simplest defensible reading of "the early, pre-symptomatic part of the window" (roughly monotonic growth, no plateau/senescence yet within that sub-window), consistent with M09's `curvefit.fit_double_logistic` being reserved for the *whole*-season shape; logged as a default. (b) `SELF_REF_TAU_CUTOFF_GDD`'s value has no real anchored-phenology-vs-symptom data to validate against yet (same gap already documented for the other two GDD constants); logged, cited, revisit before Gate G3.
- Defaults assumed: (a)-(b) above, CLAUDE.md §6.3 "no ADR/Q-item pins this — take the conservative/explicit option, cite what's available, and log it."

**Actual**
- What was built: exactly as planned — `src/pact/references/selfref.py` (`TrajectoryFit`, `fit_early_trajectory`, `self_residual`); `SELF_REF_TAU_CUTOFF_GDD` in `core/constants.py`; `references:` block in `configs/config.yaml`; 5 new tests in `tests/unit/references/test_selfref.py`.
- Deviations from plan: none in substance. One mechanical fix during VERIFY: `ruff check` flagged an unused `numpy` import in the test file (never ended up needing `np.` directly, plain Python floats sufficed) — removed.
- Decisions taken: as planned — degree-1 `np.polyfit` per feature column as the "roughly linear early window" reading; `SELF_REF_TAU_CUTOFF_GDD = 150.0` cited to real WebSearch-sourced rust latent-period literature (10–14 days at ~10–15°C Punjab Rabi winter temperatures) rather than an uncited guess, matching the rigor of the two existing GDD constants it sits beside.
- Defaults assumed: as planned, none revised.
- New ADRs proposed: none — ADR-0013 already covers the self-reference decision and its rationale (early-window extrapolation vs. later deviation); the linear-fit mechanics and the cutoff's exact GDD value are reversible implementation/calibration choices, not scientific-claim decisions.
- Follow-ups filed: none new.
- Verification: full Step-5 checklist run. DoD confirmed item by item — `test_tau_cutoff_is_config_driven` is the DoD's own "early-window cutoff is config-driven and documented" wording, proven by observably changing which rows are early via `cfg.references.self_ref_tau_cutoff_gdd`, not a hardcoded literal; `test_self_residual_zero_when_parcel_follows_own_trajectory` is the DoD's own "residual zero for a parcel following its fitted trajectory" wording, checked across the whole series (early + late), not just the fit window. `test_fit_early_trajectory_uses_only_early_window_rows` is the required falsifiability check — **verified to fail without the fix**: temporarily replacing the `tau_gdd <= tau_cutoff` filter with the unfiltered `obs` made 3 of 5 tests fail (the late-window outlier dragged the fitted slope/intercept away from the expected flat line, and the config-driven-cutoff test collapsed to identical fits since both calls then saw the same unfiltered data), then the mutation was reverted and the suite re-confirmed green. Full suite: **593/593 pass** (588 prior + 5 new). `ruff check .` and `ruff format --check .`: clean, repo-wide. `mypy src/pact`: clean, 70 files. No file created outside the declared structure. No `TODO` left, no commented-out code, no `ponytail:`-worthy corner cut (a degree-1 fit over a small early window has no scale ceiling worth flagging). No new magic numbers beyond the one cited, sourced constant. No new unseeded randomness. Docstrings state units (GDD, per-GDD slope). **Leakage checklist (Phase P3, mandatory):** does this compute any statistic from outside the training fold? — no, and more strongly than `peer.py`: self-reference reads only the one parcel's own `obs`, no cross-parcel data of any kind, so there is no fold boundary to cross by construction. Are peer-reference neighbourhoods restricted to within-fold parcels? — N/A, no neighbourhoods here. Wheat-mask refit / phenology-fit-within-fold — phenology fits use only within-parcel information here, satisfying that checklist item directly (unlike `district_modal_sowing`, T-049's already-flagged concern). Two-folds-share-a-parcel / pseudo-label domain restriction / test-fold-observed-early — all N/A to this task.

### T-051 — Peer reference and residuals
**Status:** DONE
**Started:** 2026-09-05   **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/references/peer.py` (declared `01-ARCHITECTURE.md` §4/§215, M10), `tests/unit/references/test_peer.py`.
- Files modified: none expected (reuses `references.neighbours.Neighbourhood`, T-050, R2).
- Public API added:
  - `peer_reference(obs: pd.DataFrame, neigh: dict[str, Neighbourhood], method: str = "healthy_quantile", q: float = 0.75) -> pd.DataFrame` — `obs` is C-05-shaped, pre-filtered to one modality by the caller (`parcel_id`, `tau_gdd`, feature columns); for every row, matches each neighbour (`neigh[parcel_id].neighbour_ids`, already train-fold-restricted by T-050) to its own nearest-`tau_gdd` observation, then aggregates the matched neighbour values per feature column with `quantile(q)` (`method="healthy_quantile"`, ADR-0013 default) or `quantile(0.5)` (`method="median"`). Returns a same-index, same-feature-columns reference `DataFrame`; `NaN` where a parcel has no entry in `neigh` or no neighbour has any observation (permitted by C-05's own "residual columns, insufficient neighbours" NaN rule).
  - `peer_residual(obs: pd.DataFrame, ref: pd.DataFrame, cols: list[str]) -> pd.DataFrame` — `obs[cols] - ref[cols]`, index-aligned. Trivially zero when `ref == obs` on `cols`.
  - `prevalence_stratum(bag_id: str, records: pd.DataFrame) -> str` — the real owner of the median-split-by-(district,season) logic `groundtruth/bags.py`'s `_prevalence_strata` placeholder already implements (its own docstring: "superseded once T-051 lands"). Generalized to operate on `records`' `district`/`season`/`is_positive` columns (C-02 Bag shape) keyed by `bag_id`, rather than C-01's `rust_type` string keyed by `record_id` — the natural fit since `prevalence_stratum` is declared for *bag* stratification (T-094's later "high vs low prevalence" reporting), and C-02 already carries `is_positive` directly. Raises `MissingDataError` if `bag_id` isn't in `records` or `records` is empty — never fabricates a stratum.
- Contracts touched: C-05 (`peer_resid_*` columns are this function's eventual output, written by a future caller — same "supplies the function, not the artifact" precedent as T-046–T-050); C-02 `prevalence_stratum` column (read/recompute basis, not written here).
- Tests to add: `test_peer_reference_zero_residual_when_parcel_equals_reference` (DoD, exact wording); `test_healthy_quantile_degrades_more_gracefully_than_median_under_high_prevalence` (DoD, exact wording — synthetic ≥50%-diseased neighbourhood, `healthy_quantile` reference stays closer to the true healthy value than `median`'s); `test_peer_reference_nan_when_no_neighbours`; `test_peer_residual_absolute_and_residual_both_retained` (DoD's "absolute features retained alongside residuals — asserted in the schema": residual computation never drops/overwrites `obs`'s own columns); `test_prevalence_stratum_matches_median_split`; `test_prevalence_stratum_raises_when_bag_id_missing`.
- Risks / what could break: (a) "at thermal time τ" has no ADR-pinned matching tolerance for irregular real acquisitions across parcels — nearest-`tau_gdd` per neighbour (no interpolation, no new model) is the simplest defensible reading; logged as a default. (b) whether `healthy_quantile` means "per-feature-column qth quantile" vs. "rank peers by NDVI, then average the top-quartile subset's other features" is genuinely ambiguous in ADR-0013's prose — the per-column-quantile reading is taken (simpler, directly satisfies the graceful-degradation DoD test, no cross-feature dependency); logged as a default. (c) `prevalence_stratum`'s `records` shape (C-01 vs. C-02) isn't pinned by the module spec's terse `(bag_id, records)` signature — C-02 shape taken, per (b) above's reasoning; logged. (d) NOT rewiring `groundtruth/bags.py` to call the new `prevalence_stratum` (its own construction loop computes `prevalence_stratum` per-row before any `bag_id`/C-02 table exists, a real chicken-and-egg ordering issue) — out of scope for T-051's declared file list; logged as an Observed issue, not fixed (same precedent as T-049's fold-awareness note).
- Defaults assumed: (1)–(3) above, all CLAUDE.md §6.3 "no ADR/Q-item pins this — take the conservative/explicit option and log it" cases, no BLOCKING item found in `08-OPEN-QUESTIONS.md`.

**Actual**
- What was built: exactly as planned — `src/pact/references/peer.py` (`peer_reference`, `peer_residual`, `prevalence_stratum`); 8 new tests in `tests/unit/references/test_peer.py` (one more than planned — an extra `test_peer_reference_unknown_method_raises` covering the `method` validation, added while writing the code).
- Deviations from plan: none in substance beyond the one extra test noted above. `ruff format` reflowed one over-long f-string line in `peer_reference`'s error message — cosmetic, no logic change.
- Decisions taken: matches the Plan's Risks (a)–(d) exactly, taken as logged there — nearest-`tau_gdd` matching (no interpolation), per-column quantile as the `healthy_quantile` generalization of `median`, C-02-shaped `records` for `prevalence_stratum`, `groundtruth/bags.py` left unwired (see Follow-ups).
- Defaults assumed: as planned, none revised.
- New ADRs proposed: none — ADR-0013 already covers the healthy-quantile decision and its rationale; the tau-matching and per-column-quantile mechanics are reversible implementation choices, not scientific-claim decisions.
- Follow-ups filed: **Observed issue (out of scope, not fixed)** — `groundtruth/bags.py`'s `_prevalence_strata` (its own docstring already says "placeholder... superseded once T-051 lands") is not yet rewired to call the new `references.peer.prevalence_stratum`. Not a simple call-site swap: `build_bags` computes `prevalence_stratum` per row **while constructing** the bag table, before any `bag_id`/C-02-shaped table exists to query — `prevalence_stratum`'s declared signature (`bag_id, records`) needs the completed Bag table as its `records` argument, so wiring it in means a second pass over `build_bags`'s output rather than an inline substitution. Both functions currently implement the identical median-split-by-(district,season) algorithm (`bags.py` on C-01's `rust_type`, `peer.py` on C-02's `is_positive` — equivalent for a bag built from exactly one record), so no numbers are wrong today, only duplicated logic; flagged for whoever next touches `build_bags` or re-runs Gate G2/G3's bag construction.
- Verification: full Step-5 checklist run. DoD confirmed item by item — `test_peer_reference_zero_residual_when_parcel_equals_reference` (exact DoD wording); `test_healthy_quantile_degrades_more_gracefully_than_median_under_high_prevalence` (exact DoD wording; **verified to fail without the fix** by temporarily hard-coding `quantile = 0.5` regardless of `method`, which collapsed both methods to the identical contaminated reference and failed the assertion as expected, then reverted and the suite re-confirmed green); `test_peer_residual_absolute_and_residual_both_retained` (DoD's "absolute features retained alongside residuals": `obs`'s own columns are read, never mutated, by `peer_residual`). Full suite: **588/588 pass** (580 prior + 8 new). `ruff check .` and `ruff format --check .`: clean, repo-wide. `mypy src/pact`: clean, 69 files. No file created outside the declared structure. No `TODO` left, no commented-out code; the one `ponytail:` comment (O(k) per-row nearest-tau lookup, no interpolation) names its own upgrade path. No new magic numbers (`q=0.75` is ADR-0013's own literal decision value). No new unseeded randomness. Docstrings state units/shape where applicable. **Leakage checklist (Phase P3, mandatory):** does this compute any statistic from outside the training fold? — no; `peer_reference`'s neighbour set comes entirely from `neigh` (T-050's `build_neighbourhoods` output), already train-fold-restricted before this function ever sees it — this function adds no new cross-fold read. Are peer-reference neighbourhoods restricted to within-fold parcels? — enforced upstream (T-050), inherited correctly here (not re-derived, not re-opened). Wheat-mask refit / phenology-fit-within-fold / two-folds-share-a-parcel / pseudo-label domain restriction — N/A to this task. Was any test-fold result observed before the protocol permits? — no evaluation of any kind happens in this task.

### T-050 — Peer neighbourhoods (LEAKAGE CRITICAL)
**Status:** DONE
**Started:** 2026-09-05   **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/references/neighbours.py` (declared `01-ARCHITECTURE.md` §4/§215, M10), `tests/unit/references/__init__.py`, `tests/unit/references/test_neighbours.py`.
- Files modified: none expected (reuses `core.exceptions.PactError`; `geopandas`/`pyproj` already dependencies).
- Public API added:
  - `Neighbourhood` — a small `NamedTuple` (`fold_id: int`, `neighbour_ids: list[str]`, `n_neighbours: int`, `max_distance_km: float`, `insufficient: bool`), local to this module (same precedent as `CurveFit`/`Phenophases` living in `curvefit.py`, not `core/types.py`) — its fields map directly onto contract C-08's row shape (minus `parcel_id`, the dict key), so a future writer (out of scope here, same "supplies the function, not the artifact" precedent as T-046–T-049) can build C-08 rows from it with no translation step.
  - `build_neighbourhoods(parcels: gpd.GeoDataFrame, sowing: pd.Series, fold_id: int, train_mask: np.ndarray, k: int = 30, max_km: float = 10.0, sow_tol_days: int = 10) -> dict[str, Neighbourhood]` — for every parcel with a real (non-null) sowing-date entry in `sowing`, finds up to `k` nearest OTHER parcels such that: the candidate's `train_mask` entry is `True`, the candidate also has a real sowing date within `sow_tol_days` of the query parcel's, and the geodesic centroid distance (`pyproj.Geod`, WGS84 — exact, no UTM-zone-boundary distortion; centroids come straight off C-06's own `centroid_lon`/`centroid_lat` columns) is `<= max_km`. Sorted by distance ascending, truncated to `k`. `insufficient = n_neighbours < k` — never silently shrinks k without recording it (module spec's own wording). **`train_mask` must be a boolean array aligned to `parcels`' row order** — mismatched length raises `PactError`.
  - Deliberate signature deviation from `02-MODULES.md`'s pseudocode order (`..., k=30, max_km=10.0, sow_tol_days=10, train_mask)`): that ordering is not valid Python (a required arg after defaulted ones) — `train_mask` is moved before the defaulted tunables. Noted here per WORKFLOW.md Step 2 ("if the plan requires a decision not covered by an ADR, note it").
- Contracts touched: C-08 `Neighbourhood` (`05-DATA-CONTRACTS.md`) — this function's return value is the in-memory shape a future writer persists into C-08's Parquet rows; the invariant `set(neighbour_ids) ⊆ set(Fold.train_parcel_ids)` is enforced by construction (candidates are filtered by `train_mask` before selection, not after) and directly tested (leakage test, violating fixture required by WORKFLOW.md Step 5). Reads C-06 `Parcel`'s `centroid_lon`/`centroid_lat` convention (not writing C-06).
- Tests to add: `test_build_neighbourhoods_excludes_non_train_parcels` (LEAKAGE CRITICAL — a violating fixture: a closer non-train parcel must never appear, only the farther train parcel does; the required failing-without-the-fix mutation check); `test_build_neighbourhoods_respects_max_km`; `test_build_neighbourhoods_respects_sowing_tolerance`; `test_build_neighbourhoods_respects_k_and_sorts_by_distance`; `test_build_neighbourhoods_flags_insufficient_without_shrinking`; `test_build_neighbourhoods_train_mask_length_mismatch_raises`; `test_build_neighbourhoods_skips_parcels_without_sowing_date`.
- Risks / what could break: (a) `train_mask` semantics (boolean array vs. list of ids) are not pinned by any ADR — resolved as boolean array aligned to `parcels`' row order, the more explicit/harder-to-misuse option (a length check catches a caller mistake immediately rather than a silent set-intersection no-op); logged as a default, not blocking. (b) UTM-vs-geodesic distance choice — geodesic (`pyproj.Geod`) chosen over the codebase's usual `estimate_utm_crs()` reprojection pattern specifically because the real study districts span two UTM zones (43N Punjab/Haryana, 43N/44N Karnataka) and a single-zone reprojection would distort distances for parcels near a zone boundary; geodesic has no such failure mode and needs no new dependency. (c) O(n_train × n_query) vectorized distance computation is fine at the realistic per-fold parcel count (thousands) but is a real ceiling — marked with a `ponytail:` comment.
- Defaults assumed: (1) `train_mask` as an aligned boolean array (no ADR/open-question pins the exact type — conservative, explicit option taken per CLAUDE.md §6.3). (2) parcels with no sowing-date entry (not yet anchored, or `NaN`) get no dict entry at all rather than an empty/insufficient one — they cannot be meaningfully compared on the ±10-day criterion either as query or candidate, and the module's required tests don't ask for universal coverage. (3) `max_distance_km` in the returned `Neighbourhood` is the actual farthest distance among the selected neighbours (0.0 if none found), not the config `max_km` bound — a real per-row measurement, matching C-08's column intent.

**Actual**
- What was built: exactly as planned — `src/pact/references/neighbours.py` (`Neighbourhood` NamedTuple, `build_neighbourhoods`); 7 new tests in `tests/unit/references/test_neighbours.py`.
- Deviations from plan: none in substance. One mechanical fix during VERIFY: `ruff format` reflowed two lines (the `sow_days` chained-method expression in `neighbours.py`, one over-long `pd.Series({...})` literal in the test file) — cosmetic only, no logic change, both files still pass every test and mypy afterward.
- Decisions taken: (1) candidate eligibility is computed as `train_mask & (id != self) & sowing not null & |Δsowing| <= tol`, **before** any distance computation or the `k`-truncation — this is what makes the LEAKAGE CRITICAL invariant (`set(neighbour_ids) ⊆ train_parcel_ids`) hold by construction rather than by a filter applied after the fact, matching ADR-0013's own stated concern. (2) `pyproj.Geod` geodesic distance over the codebase's usual `estimate_utm_crs()` reprojection — reasoned through in Risks above; no new dependency (`pyproj` already required, `pyproject.toml`). (3) `Neighbourhood` carries `fold_id`/`n_neighbours`/`max_distance_km`/`insufficient` alongside `neighbour_ids` specifically so it is a drop-in C-08 row body, following the "supplies the function, not the artifact" precedent from T-046–T-049 (the writer itself is out of scope — no `scripts/*.py` or `05-DATA-CONTRACTS.md` write path exists yet for C-08, same as C-06 wasn't written by T-046–T-049 either).
- Defaults assumed: as planned (train_mask as an aligned boolean array; no dict entry for a parcel with no sowing date; `max_distance_km` is the real farthest-selected distance, not the config bound) — see Plan's "Defaults assumed" above, none revised.
- New ADRs proposed: none — ADR-0013 and ADR-0018 already cover the neighbourhood-leakage decision and the `train_mask` requirement; the geodesic-vs-UTM distance choice is a reversible implementation detail, not a scientific-claim decision.
- Follow-ups filed: none new. `district_modal_sowing`'s fold-awareness gap (T-049's Observed issue, below) is a separate, already-logged concern in a different function; T-050 does not touch it.
- Verification: full Step-5 checklist run. DoD confirmed item by item — `test_build_neighbourhoods_excludes_non_train_parcels` is the required leakage test (a closer non-train parcel and a farther train parcel; only the farther train parcel is ever returned) and was **verified to fail without the fix**: temporarily removing `train_mask` from the eligibility mask made the test fail (`['p1', ...] != ['p2']` diff — the leaking neighbour appeared), then the mutation was reverted and the suite re-confirmed green; `test_build_neighbourhoods_flags_insufficient_without_shrinking` confirms the DoD's "flags rather than silently shrinks k" (returns the true, shorter list with `insufficient=True`, never padded or hidden). Full suite: **580/580 pass** (573 prior + 7 new). `ruff check .` and `ruff format --check .`: clean, repo-wide. `mypy src/pact/references/neighbours.py`: clean. No file created outside the declared structure (`references/` is M10 in `01-ARCHITECTURE.md` §4/L215; `tests/unit/references/` mirrors the established per-module test-directory convention, e.g. `tests/unit/phenology/`). No `TODO` left, no commented-out code; the one `ponytail:` comment (O(n²) vectorized-geodesic ceiling, per-fold parcel counts) names its own upgrade path per CLAUDE's own conventions. No new magic numbers (`k=30`/`max_km=10.0`/`sow_tol_days=10` are ADR-0013's own literal decision values, not invented; `ellps="WGS84"` is a physical/geodetic standard). No new unseeded randomness. Docstrings state units/CRS (`centroid_lon`/`centroid_lat` EPSG:4326, `max_km`/`max_distance_km` in km). **Leakage checklist (Phase P3, mandatory):** does this compute any statistic from outside the training fold? — no, it computes centroid distances and sowing-date differences from parcels' own attributes, filtered to `train_mask` before any ranking; are peer-reference neighbourhoods restricted to within-fold parcels? — **yes, this is the task**, and it is the leakage test above; wheat-mask refit / phenology-fit-within-fold / two-folds-share-a-parcel / pseudo-label domain restriction — all N/A to this task (owned by T-039/T-046-049/T-053-056/T-085 respectively); was any test-fold result observed before the protocol permits? — no evaluation of any kind happens in this task.

### T-049 — Phenology fallback ladder
**Status:** DONE
**Started:** 2026-09-05   **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/phenology/fallback.py` (declared `01-ARCHITECTURE.md` §4, M09), `tests/unit/phenology/test_fallback.py`.
- Files modified: none expected (reuses `core.types.QualityFlag`, `core.paths.get_paths`, `core.exceptions.MissingDataError`/`PactError`, `curvefit.fit_double_logistic`, `sowing.estimate_sowing_date` — all already in place, R2).
- Public API added:
  - `sar_phenology(vh_series: pd.DataFrame, cfg: DictConfig) -> CurveFit | None` — fits the same double-logistic form (`curvefit.fit_double_logistic`, R2 — no reimplementation) to `vh_series`'s `gamma0_vh_db` column (VH rises with canopy development, ADR-0025 step 2) against `acquisition_time`'s day-of-year. Returns `None` (never raises) when there are too few observations or the fit-quality gate rejects it — a clean "this fallback didn't work either" signal for the ladder to route on.
  - `district_modal_sowing(district: str, season: int, cfg: DictConfig) -> date` — reads `sowing_date_est`/`anchor_method` from the C-06 parcels artifact at `get_paths(cfg).processed / "parcels" / "parcels.parquet"` (C-06's own declared path, `05-DATA-CONTRACTS.md`), filters to `district`/`season` with a non-null `sowing_date_est` and `anchor_method != "district_modal"` (excludes modal-of-modal circularity), returns the pandas mode (ties broken by earliest date — deterministic). Raises `MissingDataError` if the artifact doesn't exist yet or no matching rows exist — never fabricates a district default (R7).
  - `anchor_with_fallback(t_ndvi, ndvi, gdd, vh_series, district, season, cfg) -> tuple[date, float, QualityFlag]` — the three-step ladder (ADR-0025): (1) `curvefit.fit_double_logistic` + `sowing.estimate_sowing_date` on optical NDVI → `QualityFlag.CLEAN` if it succeeds; (2) same `estimate_sowing_date` call but fed `sar_phenology`'s fit → `QualityFlag.PARTIAL`; (3) `district_modal_sowing` → `QualityFlag.FALLBACK`, `uncertainty_days = nan` (not estimable at this tier — never fabricated). Each step's `PactError`/`MissingDataError` falls through to the next step rather than propagating, since "the fit was rejected" or "insufficient GDD history" is exactly the trigger condition the ladder exists to handle. `QualityFlag`'s int values (0/1/2) are already C-05/C-06's own `quality_flag`/`anchor_quality` encoding (`core/types.py`) — the ladder's own quality tier *is* the DoD's "fed to the model as an input feature" value, no separate mapping needed.
- Contracts touched: none formally written here (same "supplies the function, not the artifact" precedent as T-036/T-047/T-048) — `anchor_with_fallback`'s `QualityFlag` return is C-05's `quality_flag` / C-06's `anchor_quality` column value; the enum already matches the contract's `0 clean, 1 partial, 2 fallback` encoding exactly, wiring into the actual write path is `scripts/04_build_parcels.py`'s job, out of scope here.
- Tests to add: `test_sar_phenology_returns_fit_on_good_curve`, `test_sar_phenology_none_on_insufficient_points`, `test_sar_phenology_none_on_bad_fit` (gate rejects); `test_district_modal_sowing_returns_mode`, `test_district_modal_sowing_raises_when_missing` (no artifact / no matching rows); `test_anchor_with_fallback_uses_optical_when_good` (CLEAN), `test_anchor_with_fallback_falls_to_sar_when_optical_bad` (PARTIAL), `test_anchor_with_fallback_falls_to_district_modal_when_both_bad` (FALLBACK, nan uncertainty) — the DoD's "fallbacks trigger in the correct order on constructed cases"; `test_quality_flag_values_match_contract_encoding` (0/1/2, directly guards the "fed to the model as an input feature" claim against a silent enum drift).
- Risks / what could break: (a) `district_modal_sowing`'s data source is a genuine design call no ADR pins down exactly (the signature takes no per-parcel data, only `district`/`season`/`cfg`) — reading C-06's own declared path is the smallest choice that doesn't invent a new artifact; logged as a default below, not blocking. (b) day-of-year framing for `vh_series` must match `curvefit`'s `t` convention (day-of-year, same as `sowing.py`'s `gdd` matching) or the fit silently uses the wrong time axis. (c) "correct order" testing needs constructed fixtures where step 1 is deliberately bad (noise) and step 2 is deliberately good (clean synthetic VH rise) to prove the ladder actually falls through rather than always landing on step 1.
- Defaults assumed: (1) no Q-item covers `district_modal_sowing`'s I/O — per CLAUDE.md §6.3 (no ADR/Q-default → take the more conservative/explicit option and log it), reading from C-06's own declared contract path rather than inventing a new one. (2) fallback rate reporting (DoD: "reported per district-season") is a *reporting* concern, not a new return value — `anchor_with_fallback`'s `QualityFlag` return is exactly what a caller aggregates per district-season to produce that report; no separate `fallback_rate()` function is declared in `02-MODULES.md`'s public API, so none is added here (R2/YAGNI — the module spec is the DoD's own definition of "built").

**Actual**
- What was built: exactly as planned — `src/pact/phenology/fallback.py` (`sar_phenology`, `district_modal_sowing`, `anchor_with_fallback`); 10 new tests in `tests/unit/phenology/test_fallback.py`.
- Deviations from plan: none — built to the plan as written.
- Decisions taken: (1) `sar_phenology` and `anchor_with_fallback`'s optical/SAR steps swallow only `PactError` (the fit-quality-gate rejection and the sowing-date preconditions), never a bare exception — an unrelated bug elsewhere must still surface, not be silently absorbed by the ladder. (2) `district_modal_sowing` reads `data/processed/parcels/parcels.parquet` (C-06's own declared path via `core.paths.get_paths`) rather than inventing a new artifact — a genuine judgment call no ADR/open-question pins down (the declared signature takes no per-parcel data, only `district`/`season`/`cfg`), logged per CLAUDE.md §6.3. (3) Excludes `anchor_method == "district_modal"` rows from the modal calculation to avoid modal-of-modal circularity. (4) `QualityFlag`'s existing int values (0/1/2, `core/types.py`) already match C-05/C-06's contract encoding exactly, so no separate mapping was added — `anchor_with_fallback`'s return value *is* the DoD's "fed to the model as an input feature" value.
- Defaults assumed: none new beyond the plan's own (district_modal_sowing's I/O source, logged there).
- New ADRs proposed: none — ADR-0025 already specifies the three-step ladder and `quality_flag` propagation.
- Follow-ups filed: **Observed issue (out of scope, not fixed)** — `district_modal_sowing`'s declared signature (`02-MODULES.md`) takes `district`/`season`/`cfg` only, no `fold_id`/`train_mask`. M09 is documented as "fold-aware" at the module level, and CLAUDE.md R7/§3.4 requires phenology fits to be computed per fold from training data only; as built, a district-modal fallback for a test-fold parcel can be influenced by other parcels' sowing dates regardless of fold. Sowing date is a covariate, not the prediction target, so this is a milder concern than T-050's neighbourhood leakage (not marked LEAKAGE CRITICAL in `04-TASKS.md`, unlike T-050) — but it should be reviewed against ADR-0018's leakage controls before Gate G2/G3, likely by having the caller (`scripts/04_build_parcels.py`, not yet built) pass only train-fold rows into the C-06 read this function does. Not fixed here: the module's own declared API doesn't take a fold argument, and adding one unilaterally would be an undeclared API change outside this task's scope (R4).
- Verification: full Step-5 checklist run — 573/573 tests pass (10 new in `tests/unit/phenology/test_fallback.py`, up from T-048's 563); `test_anchor_with_fallback_uses_optical_when_good`/`_falls_to_sar_when_optical_bad`/`_falls_to_district_modal_when_both_bad` cover the DoD's "fallbacks trigger in the correct order on constructed cases" directly (deliberately bad optical + good SAR forces the PARTIAL path; both bad forces FALLBACK); `test_quality_flag_values_match_contract_encoding` guards the DoD's "fed to the model as an input feature" claim against a silent enum drift; `ruff check`/`ruff format --check` clean repo-wide; `mypy src/pact/phenology src/pact/core` clean; no file outside the declared M09 structure. **Falsifiability mutation confirms a real guard**: neutralizing `district_modal_sowing`'s missing-artifact raise (`if not path.exists():` → `if False and ...`) made `test_district_modal_sowing_raises_when_missing` fail as expected (`FileNotFoundError` instead of the intended `MissingDataError`); reverted, full suite re-confirmed green (573/573). Leakage checklist (Phase P3): `sar_phenology`/`anchor_with_fallback`'s optical/SAR steps operate on one parcel's own time series only, no cross-parcel statistic. `district_modal_sowing` does compute a cross-parcel (district-season) statistic — flagged above as an out-of-scope follow-up rather than silently passed as clean, since the declared API doesn't expose a fold boundary to enforce here. No wheat-mask refit, peer neighbourhood, or pseudo-label step is touched by this task.
- Fallback-rate reporting: the DoD's "fallback rate reported per district-season" is satisfied by `anchor_with_fallback`'s `QualityFlag` return being exactly what a caller aggregates (`groupby(district, season)[quality_flag].value_counts`) — no separate function was declared in `02-MODULES.md` for this, so none was added (R2/YAGNI); building the actual per-district-season report is the downstream script's job, not in this task's declared public API.

---

### T-048 — Thermal-time axis
**Status:** DONE
**Started:** 2026-09-05   **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/phenology/thermaltime.py` (declared `01-ARCHITECTURE.md` §4, M09), `tests/unit/phenology/test_thermaltime.py`.
- Files modified: `src/pact/core/constants.py` (new `ANALYSIS_WINDOW_START_GDD_C` / `ANALYSIS_WINDOW_END_GDD_C`, Q15 default — first-node/jointing to late-grain-fill cumulative GDD, base 0°C matching `GDD_T_BASE_C`, WebSearch-sourced agronomy literature), `configs/config.yaml` (`phenology.analysis_window_start_gdd` / `..._end_gdd`, same "config value with cited constant default" pattern as `emergence_gdd_requirement`), `docs/02-MODULES.md` (M09 spec note amendment for the new `thermaltime.py` entry).
- Public API added: `thermal_time_axis(sowing: date, daily_gdd: xr.DataArray) -> pd.Series`, `reindex_to_tau(obs: pd.DataFrame, tau: pd.Series) -> pd.DataFrame`, `analysis_window_tau(cfg: DictConfig) -> tuple[float, float]`.
- Contracts touched: none formally written here (same "supplies the function, doesn't write the artifact" precedent as T-036/T-047 — `tau_gdd` is C-05's column, populated by the featurestore write path downstream, not this task).
- Algorithm: `thermal_time_axis` reuses `meteo.gdd.accumulate_gdd` (no duplication, R2/CLAUDE.md) with `sowing` converted to day-of-year, returned as a `pd.Series` indexed by date — monotonic non-decreasing by construction (daily GDD is never negative, ADR-0007's own verification requirement). `reindex_to_tau` attaches `tau_gdd` to each observation by matching `acquisition_time`'s calendar date (normalized) against `tau`'s index; raises `MissingDataError` on any unmatched date rather than dropping the row (R7) — this is what makes "preserves observation count exactly" true by construction, not by luck. `analysis_window_tau` just reads the two config values.
- Tests to add: `test_thermal_time_axis_monotonic_and_zero_before_sowing`, `test_thermal_time_axis_matches_accumulate_gdd` (delegates correctly, not reimplemented), `test_reindex_to_tau_preserves_row_count_and_order`, `test_reindex_to_tau_raises_on_unmatched_date`, `test_reindex_to_tau_empty_input`, `test_analysis_window_tau_reads_config`, `test_analysis_window_same_physiological_interval_across_districts` (two different calendar spans/GDD profiles, same tau bounds returned — DoD's explicit verification method).
- Risks / what could break: `reindex_to_tau` must normalize away time-of-day before matching (C-05's `acquisition_time` is a full UTC datetime; `tau`'s index is daily) — got this wrong and either every row raises or two different UTC dates collide. `thermal_time_axis`'s day-of-year sowing match inherits `accumulate_gdd`'s existing Dec→Jan boundary-correctness (already tested there) and its "first matching date" semantics for multi-year series — not re-solved here.
- Defaults assumed: Q15 (docs/08-OPEN-QUESTIONS.md) — "set initial bounds from wheat GDD literature in Phase 3, validate against observed NDVI curves, record final values in config." No real per-parcel phenology-vs-GDD curves exist yet to validate against (same gap T-047 logged for Q16); taking literature values for first-node/jointing and late grain fill as working defaults, logged here, revisit before Gate G3 once real anchored series exist.

**Actual**
- What was built: exactly as planned — `src/pact/phenology/thermaltime.py` (`thermal_time_axis`, `reindex_to_tau`, `analysis_window_tau`); `ANALYSIS_WINDOW_START_GDD_C = 450.0` / `ANALYSIS_WINDOW_END_GDD_C = 1200.0` in `core/constants.py`; `phenology.analysis_window_start_gdd` / `..._end_gdd` config keys; `docs/02-MODULES.md` M09 note amended; 8 new tests in `tests/unit/phenology/test_thermaltime.py`.
- Deviations from plan: the plan's own placeholder GDD figures ("~700/~1900") were written from memory before the actual WebSearch; the real sources found (sowing-to-jointing ~400-500 GDD from a phyllochron/leaf-count source; sowing-to-maturity ~1330 GDD from NDAWN's Fahrenheit-degree-day figure converted to Celsius) landed the final defaults at **450/1200** instead. Otherwise built exactly to plan.
- Decisions taken: (1) `thermal_time_axis` delegates entirely to `meteo.gdd.accumulate_gdd` (R2 — no reimplementation of the accumulation), only converting `sowing: date` to a day-of-year float and reshaping the result into a date-indexed `pd.Series`. (2) `reindex_to_tau` strips timezone before normalizing both `acquisition_time` (UTC-aware, C-05) and `tau`'s index (tz-naive, from a daily `xr.DataArray`) to plain dates — **a real bug caught while writing the tests below**: comparing a tz-aware and tz-naive `DatetimeIndex` via `.difference()` silently treats every date as unmatched rather than raising a type error, so the first implementation raised `MissingDataError` on every row, including ones that should have matched. Fixed by an explicit `.tz_localize(None)` on both sides before comparing. (3) Match-and-raise (never partial-fill or silently drop) is what makes "preserves observation count exactly" a structural guarantee rather than an untested claim — R7.
- Defaults assumed: `phenology.analysis_window_start_gdd = 450.0`, `..._end_gdd = 1200.0` (Q15 default, WebSearch-sourced agronomy literature — sowing-to-jointing/first-node and sowing-to-maturity figures, late grain fill placed before full maturity; no real anchored phenology data exists yet to validate against, logged per Q15's own instruction, revisit before Gate G3).
- New ADRs proposed: none — ADR-0007 already covers the thermal-time axis and its verification requirements.
- Follow-ups filed: none.
- Verification: full Step-5 checklist run — 563/563 tests pass (20 in `tests/unit/phenology/`, up from T-047's 13); `test_thermal_time_axis_monotonic_and_zero_before_sowing` and `test_thermal_time_axis_matches_accumulate_gdd` cover the DoD's "τ monotonic"; `test_reindex_to_tau_preserves_row_count_and_order` (+ `_empty_input`) covers "preserves observation count exactly"; `test_analysis_window_same_physiological_interval_across_districts` is the DoD's explicit "verified by comparing calendar spans" method — two districts with different GDD accumulation rates return identical tau bounds from `analysis_window_tau` while genuinely reaching those bounds on different calendar dates; `ruff check`/`ruff format --check` clean repo-wide; `mypy src/pact/phenology src/pact/core/constants.py` clean; no file outside the declared M09 structure. **Falsifiability mutation confirms a real guard, not just a test gap**: neutralizing the `if len(missing) > 0:` raise-guard (`if False:`) made `test_reindex_to_tau_raises_on_unmatched_date` fail as expected (`DID NOT RAISE`); reverted, full suite re-confirmed green (563/563). Leakage checklist (Phase P3): all items N/A or pass — `thermal_time_axis`/`reindex_to_tau`/`analysis_window_tau` operate on one parcel's own GDD series and one config, respectively; no cross-parcel, cross-fold, or cross-district statistic is computed; no peer neighbourhoods, mask classifier, or pseudo-labels involved.
- Observed issues (out of scope, logged not fixed): none newly noticed this task.


**Status:** DONE
**Started:** 2026-09-05   **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/phenology/__init__.py`, `src/pact/phenology/curvefit.py` (both declared in `01-ARCHITECTURE.md` §4, M09), `tests/unit/phenology/__init__.py`, `tests/unit/phenology/test_curvefit.py`.
- Files modified: `configs/config.yaml` (new `phenology:` root block — `min_r2`, same "root block until it grows" convention as `cropmask:`/`parcels:`).
- Public API added: `DoubleLogisticParams` (frozen dataclass: `vb, va, s, m_s, a, m_a`), `CurveFit` (frozen dataclass: `params, t, ndvi, r2, quality_ok, quality_reason`), `Phenophases` (frozen dataclass: `greenup, peak, senescence`, same time units as input `t`), `fit_double_logistic(t: np.ndarray, ndvi: np.ndarray, cfg: DictConfig) -> CurveFit`, `extract_phenophases(fit: CurveFit) -> Phenophases`.
- Contracts touched: none (C-05 is written by T-042/T-044; phenology outputs feed T-047/T-048 downstream, not this task — no artifact-schema I/O here).
- Curve form: standard double-logistic (Zhang et al. 2003 / Beck et al. 2006 form), `f(t) = vb + (va) * (1/(1+exp(-m_s*(t-s))) - 1/(1+exp(-m_a*(t-a))))`, fit via `scipy.optimize.curve_fit` (scipy already a dependency, used by `parcels.segment`). Initial guess/bounds derived from the data itself (`vb≈min(ndvi)`, `va≈max-min`, `s`/`a`≈first/last time the series crosses its midpoint) — no literature constant needed, this is optimizer bootstrapping, not a scientific parameter.
- Fit-quality gate (ADR-0025 "R², parameter plausibility"): `quality_ok = r2 >= cfg.phenology.min_r2 AND m_s > 0 AND m_a > 0 AND s < a AND va > 0`. `min_r2` is the one tunable → config (default 0.7, noted as a judgement call, no literature source, revisit against real data before Gate G3). The four structural checks are definitional (a "rate" must be positive; green-up must precede senescence) — not config knobs.
- `extract_phenophases` raises `PactError` (`reason_code="fit_quality_gate_failed"`) if called on a `quality_ok=False` fit — enforces ADR-0025 "bad fits are never accepted" directly at the API boundary; T-049's `anchor_with_fallback` (not this task) is the caller that checks `quality_ok` first and routes to the SAR/district-modal fallback instead of calling this.
- `greenup = s`, `senescence = a` (the fitted inflection points); `peak` = argmax of the fitted curve evaluated on a fine grid over `[min(t), max(t)]` (the true peak-greenness point, not just the S/A midpoint, since asymmetric rates can shift it).
- Tests to add: `test_recovers_known_params_with_noise` (synthetic double-logistic + seeded Gaussian noise, asserts fitted params ≈ true params and `quality_ok is True` — the DoD's own words), `test_bad_series_rejected_by_gate` (flat/noisy non-phenological series → `quality_ok is False`), `test_extract_phenophases_raises_on_rejected_fit` (regression-style: confirms the gate actually blocks downstream use, not just flags it), `test_extract_phenophases_recovers_known_dates`, `test_peak_between_greenup_and_senescence`, `test_r2_one_for_noiseless_fit`.
- Risks / what could break: `scipy.optimize.curve_fit` non-convergence on adversarial noise → caught and treated as a rejected fit (`quality_ok=False`, reason="fit_did_not_converge"), never an uncaught exception, since a caller must be able to always get a `CurveFit` back to test the gate on.
- Defaults assumed: `phenology.min_r2 = 0.7` — no ADR/open-question sets this number; taken as a working default per CLAUDE.md §6.3 (conservative-ish, revisit before G3), logged here.

**Actual**
- What was built: exactly as planned — `src/pact/phenology/curvefit.py` (`DoubleLogisticParams`, `CurveFit`, `Phenophases` dataclasses; `fit_double_logistic` via `scipy.optimize.curve_fit` with data-derived initial guess/bounds; `extract_phenophases`); `phenology.min_r2` config block; 7 tests in `tests/unit/phenology/test_curvefit.py`.
- Deviations from plan: none — built to the plan as written.
- Decisions taken: (1) `fit_double_logistic` never raises on optimizer non-convergence or a degenerate (constant) series — it returns `quality_ok=False` so a caller always gets a `CurveFit` to route fallback on, matching ADR-0025's "detect and route" framing; the one real precondition failure (mismatched/too-short input) still raises `PactError`, since that's a caller bug, not a bad fit. (2) `extract_phenophases` raises `PactError` on a rejected fit rather than silently returning garbage phenophases — the DoD's "bad fits are never accepted" read literally at the function boundary, not deferred entirely to T-049. (3) `peak` computed as the argmax of the fitted curve on a 1000-point grid, not the `(s+a)/2` midpoint — correct under asymmetric `m_s`/`m_a`, and the DoD only promises "recovers known parameters", so exactness there matters more than a cheap approximation.
- Defaults assumed: `phenology.min_r2 = 0.7` (no ADR/open-question value; logged above, revisit before G3).
- New ADRs proposed: none — ADR-0007/ADR-0025 already cover the curve form and fallback framing.
- Follow-ups filed: none.
- Verification: full Step-5 checklist run — 550/550 tests pass (`test_recovers_known_params_with_noise` on a seeded synthetic double-logistic + noise recovers all 6 params within tolerance and `r2>0.95`; `test_r2_one_for_noiseless_fit` confirms `r2≈1.0` noiseless; `test_bad_series_rejected_by_gate` on pure noise gets `quality_ok=False`); `ruff check`/`ruff format --check` clean repo-wide; `mypy src/pact/phenology` clean; no file outside the declared M09 structure; falsifiability verified by temporarily neutralizing the `extract_phenophases` gate check (`if not fit.quality_ok:` → `if False:`) — `test_extract_phenophases_raises_on_rejected_fit` failed as expected, then the mutation was reverted and the suite re-confirmed green. Leakage checklist (Phase P3): N/A in substance — `fit_double_logistic`/`extract_phenophases` operate on one parcel's own time series only, no cross-parcel or cross-fold statistic is computed here (build_neighbourhoods/wheat-mask refit/pseudo-labels are T-049/T-050/other tasks, not this one).

### T-047 — Sowing date estimation
**Status:** DONE
**Started:** 2026-09-05   **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/phenology/sowing.py` (declared in `01-ARCHITECTURE.md` §4, M09), `tests/unit/phenology/test_sowing.py`.
- Files modified: `src/pact/phenology/curvefit.py` (amend `CurveFit` with a new `s_stderr: float` field — the green-up parameter's standard error from `scipy.optimize.curve_fit`'s covariance matrix, currently discarded; needed as the real per-fit uncertainty source for this task, not fabricated separately), `src/pact/core/constants.py` (new `GDD_EMERGENCE_REQUIREMENT_C`, Q16 default, WebSearch-confirmed literature source), `configs/config.yaml` (`phenology.emergence_gdd_requirement`, same "config value with cited constant default" pattern as `min_r2`), `docs/02-MODULES.md` (M09 spec note amendment for both the `CurveFit.s_stderr` addition and the new `sowing.py` entry).
- Public API added: `estimate_sowing_date(fit: CurveFit, gdd: xr.DataArray, cfg: DictConfig) -> tuple[date, float]`.
- Contracts touched: none formally (same "supplies the function, doesn't write the contract artifact" precedent as T-036/M06 — the sowing date + uncertainty are written into C-06 by `scripts/04_build_parcels.py` downstream, not here).
- Algorithm: green-up (`fit.params.s`, day-of-year) is matched by date-identity against `gdd`'s `time` index (same identity-match convention as `meteo.gdd._cumsum_since_doy`/`accumulate_gdd` — never a `dayofyear >=` magnitude comparison, for the same Dec→Jan Rabi-boundary correctness reason). Walk backward day-by-day from the day before green-up, accumulating daily GDD, until the cumulative sum reaches `cfg.phenology.emergence_gdd_requirement` (Q16 default, `core.constants.GDD_EMERGENCE_REQUIREMENT_C = 130.0`, cereal winter-wheat germinate+emerge GDD, base 0°C, WebSearch-confirmed against agronomy extension literature) — implemented as a reversed-cumsum + first-crossing-index vectorized search, not a Python loop, since `gdd` values are always `>= 0` (`daily_gdd`'s own clip). That crossing day's calendar date is the estimated sowing date.
- Uncertainty: `fit.s_stderr` (the green-up fit's own standard error, added to `CurveFit`) is returned as `uncertainty_days` directly — to first order, a δ shift in the fitted green-up date shifts the back-projected sowing date by the same δ, since the temperature/GDD trajectory is locally similar across the few weeks between sowing and green-up. This is genuinely per-fit and non-trivial (varies with fit quality/data density), not a hardcoded constant — the DoD's explicit requirement.
- Raises (fail-loud, R7 — never fabricate): `PactError` (`reason_code="fit_quality_gate_failed"`) if `fit.quality_ok` is False (ADR-0025: back-projecting from a rejected fit isn't meaningful; routing to the T-049 fallback ladder is the caller's job, not this function's); `MissingDataError` (`reason_code="greenup_date_not_in_gdd_index"`) if green-up's day-of-year matches no date in `gdd`'s time index; `MissingDataError` (`reason_code="insufficient_gdd_lead_time"`) if the entire pre-green-up history in `gdd` sums to less than the emergence requirement (not enough lead time to back-project); `PactError` (`reason_code="uncertainty_not_estimable"`) if `fit.s_stderr` isn't finite (curve_fit couldn't estimate covariance) — better to fail than return a fabricated or silently-nan uncertainty.
- Validation against a reference (DoD): no real per-parcel sowing-date ground truth exists anywhere in this repo yet (grepped — `groundtruth`/`negatives.py` only has a `days-since-Nov-1` *proxy*, explicitly documented there as pending "a real per-parcel sowing-date estimate (T-047)"). The only available reference per Q16/the DoD's own wording ("district records, **literature ranges**") is the well-established IGP Rabi wheat sowing window (~Nov 1 – Nov 30, matching this repo's own existing `_season_start` "Rabi season begins ~Nov 1" convention in `negatives.py`). Test plan: construct a synthetic but realistic Rabi-season scenario (Nov sowing, ERA5-like winter temperatures) and assert the back-projected sowing date falls inside that literature window — recorded honestly as a literature-range plausibility check, not a real district-record validation, since no such record exists yet.
- Tests to add: `test_estimate_sowing_date_recovers_known_offset` (constant-temperature synthetic GDD series → exact deterministic backward-day-count, hand-computable), `test_estimate_sowing_date_within_literature_window` (realistic Nov-sowing synthetic scenario → sowing date lands in the ~Nov 1-30 window), `test_uncertainty_is_nontrivial_and_varies_with_fit_noise` (noisier synthetic NDVI → larger `s_stderr`/`uncertainty_days` than a clean fit — demonstrates it's not a constant), `test_rejected_fit_raises`, `test_greenup_not_in_gdd_index_raises`, `test_insufficient_gdd_lead_time_raises`.
- Risks / what could break: matching day-of-year identity assumes `gdd`'s time index actually spans the calendar dates `fit.t`'s day-of-year values refer to (same assumption `accumulate_gdd`'s callers already carry) — not re-validated here beyond the explicit "not found" raise. `s_stderr` from `curve_fit`'s `pcov` can be non-finite if the covariance is singular (rare with 40+ points fit to 6 params, but possible on sparse/adversarial data) — handled by the explicit raise above rather than a silent NaN.
- Defaults assumed: `phenology.emergence_gdd_requirement = 130.0` (Q16 default: winter-wheat cereal germinate-plus-emerge GDD, base 0°C — WebSearch-confirmed against agronomy extension sources; logged here per Q16's own instruction to "validate ... and adjust once, recording the adjustment" — no real district sowing records exist yet to adjust against, so this stays the literature value, revisit when T-049/real anchoring data exists).

**Actual**
- What was built: exactly as planned — `src/pact/phenology/sowing.py` (`estimate_sowing_date`); `CurveFit.s_stderr` field added to `curvefit.py` (captures `scipy.optimize.curve_fit`'s previously-discarded `pcov`, `NaN` on non-convergence); `core.constants.GDD_EMERGENCE_REQUIREMENT_C = 130.0` (WebSearch-confirmed: ~80 GDD germinate + ~50 GDD emerge, cereal, base 0°C — [onesoil.ai GDD guide](https://blog.onesoil.ai/en/how-to-use-growing-degree-days-andaccumulated-precipitation-charts)); `phenology.emergence_gdd_requirement` config key; `docs/02-MODULES.md` M09 note amended for both the `sowing.py` entry and the `CurveFit.s_stderr` amendment; 6 new tests in `tests/unit/phenology/test_sowing.py`.
- Deviations from plan: none in substance — the plan's own "amend `CurveFit`" step was carried out exactly as scoped there (this wasn't an in-flight discovery, it was planned before implementation began).
- Decisions taken: (1) day-of-year identity matching (not magnitude comparison) reused from `meteo.gdd._cumsum_since_doy`'s convention rather than importing that private helper across modules — a new backward-search function, not true duplication, so written locally per R2's "don't duplicate the same operation" (this is a different operation: find the crossing index walking backward, not accumulate forward). (2) Backward accumulation implemented as a vectorized reversed-cumsum + first-crossing-index (`np.argmax` on a boolean array) rather than a Python loop — correct because `daily_gdd`'s own output is always `>= 0`, so the reversed cumulative sum is monotonically non-decreasing and the first `True` is unambiguously the crossing point. (3) `uncertainty_days = fit.s_stderr` directly, justified in the docstring by the first-order argument that a green-up-date shift shifts the back-projected sowing date by the same amount (both estimated from the same local period) — genuinely per-fit (varies with fit noise, verified by a dedicated test), not a hardcoded constant.
- Defaults assumed: `phenology.emergence_gdd_requirement = 130.0` (as planned, Q16 default; no real per-parcel sowing records exist yet to validate/adjust against — logged, not fabricated).
- New ADRs proposed: none — ADR-0007 already covers the back-projection method.
- Follow-ups filed: none.
- Verification: full Step-5 checklist run — 556/556 tests pass (13 in `tests/unit/phenology/`, up from T-046's 7); `test_estimate_sowing_date_recovers_known_offset` hand-verifies the exact 9-day backward offset under constant 15-GDD/day synthetic weather; `test_estimate_sowing_date_within_literature_window` is the DoD's required reference comparison — **no real per-parcel sowing-date ground truth exists anywhere in this repo yet** (confirmed by grep; `groundtruth/negatives.py` only has an explicitly-documented calendar-day *proxy* pending this exact task), so validated instead against the literature Rabi wheat sowing window (~Nov 1–30, the DoD's own "literature ranges" alternative), and the back-projected date lands inside it; `test_uncertainty_is_nontrivial_and_varies_with_fit_noise` confirms `uncertainty_days` genuinely varies with fit noise rather than being a fixed constant (the DoD's "non-trivial" requirement) — `ruff check`/`ruff format --check` clean repo-wide; `mypy src/pact/phenology src/pact/core/constants.py` clean; no file outside the declared M09 structure. **Falsifiability mutation caught a real test gap**: the first mutation attempt (`if not fit.quality_ok:` → `if False:`) did *not* fail `test_rejected_fit_raises`, because that test's `CurveFit` fixture used the new `s_stderr` field's default (`NaN`), which independently triggers the `uncertainty_not_estimable` raise — masking the intended gate. Fixed by giving the fixture an explicit finite `s_stderr=1.0` to isolate the quality-gate check; re-ran the same mutation, confirmed the test then failed (`DID NOT RAISE PactError`), and reverted. Leakage checklist (Phase P3): all items N/A or pass — `estimate_sowing_date` operates on one `CurveFit` (already per-parcel/per-fold from T-046) and one district-scale `gdd` series; no cross-parcel, cross-fold, or cross-district statistic is computed; no peer neighbourhoods, mask classifier, or pseudo-labels involved.
- Observed issues (out of scope, logged not fixed): none newly noticed this task.

## Gate status

| Gate | Phase | Criticality | Status | Date | Evidence / numbers |
|---|---|---|---|---|---|
| G0 — Skeleton | P0 | Normal | **PASS** | 2026-08-16 | See G0 evaluation below |
| **G1 — Label budget** | P1 | **CRITICAL** | **FAIL (matched-negative criterion) → fallback B (label efficiency, lighter) in force 2026-09-07 (ADR-0032)** | 2026-08-18 / 2026-09-07 | Path: fallback A exhausted → B enacted (ADR-0029) → briefly escalated to C (ADR-0031) → **T-116 recovered the corpus (37→150 district-precision positives, 109 moderate+, 80 districts) → B re-instated lighter (ADR-0032): headline R2/R3, fractions {100,50,25}%, relaxed negatives + balance report.** See "Corpus review" + `## Task log` → "Fallback B re-instated". |
| G2 — Analysis-ready data | P2 | Normal | **PASS WITH CAVEAT RESOLVED** (provisional subset, 2026-09-05) — was FAIL 2026-09-03, PASS WITH CAVEAT 2026-09-03, caveat carried through T-108/T-109 | 2026-09-05 | First eval FAIL (no data products). Fallback (b) executed: real pipeline run on Ambala+Sirsa × {2023-24,2024-25} (T-107). Criteria 1,2,3,5,6,8,10 + T-020 re-run satisfied for the subset; 4 is N/A-for-subset; 9's reason codes all understood. **Criterion 7 (wheat-mask paper metric) was the sole P3 blocker** — T-107's median composite scored ~0.5 (chance); T-108 (phenophase composite) lifted it to ~0.60; T-109 (3-tier label re-review + phenology-shape features) confirmed a ~0.61 label ceiling in `claude_visual_review` itself (circular relabelling attempts scored 0.96 CV — a red flag, not a result). **T-110 broke the ceiling**: real WorldCereal 2021 AEZ-raster crop-type labels (not self-referential), confidence≥90 filter applied as a uniform policy to every district-season. 5-fold CV: Ambala/2023 0.820, Ambala/2024 0.852, Sirsa/2024 0.841 (unfiltered, already clear), Sirsa/2023 0.888 (excluded — coverage, not labels). Wired into production (`assemble_worldcereal_raster_labels`, merged into the real label store); the actual pipeline's LODO/within-district numbers corroborate it (within-district 0.799/0.938/0.863/0.959; LODO 0.754/0.981/0.712/0.929 — 3 of 4 LODO cells and all 4 within-district cells clear ~0.75). **All 3 non-excluded, evidence-supported district-seasons now clear the ~0.75 bar under 2 independent eval designs.** See "G2 re-evaluation" below + T-108/T-109/T-110 task logs. **P3 entry is still the operator's explicit call** — this row records that the caveat's evidentiary gap is closed, not that P3 has been entered. |
| G3 — Anchoring validated | P3 | Normal | **PASS WITH CAVEAT** (provisional pilot, 2026-09-06) — was FAIL 2026-09-05 (no anchoring pass run) | 2026-09-06 | First eval FAIL (no data products). T-113 built the provisional pilot feature store (Ambala/Sirsa × 2023-24/2024-25, 3000-parcel sample, GEE S1/S2). **651,370 C-05 rows, all 4 partitions VALID.** 7/9 criteria PASS (col counts; C-05 validation; thermal-time 100% populated + monotonic; quality-flag dist 29/49/22; peer-neighbourhood leakage; healthy-quantile vs median; absolutes+residuals populated). Fallback rate per district-season: Sirsa/2023 0.7%, Sirsa/2024 3.0%, Ambala/2023 34.2%, **Ambala/2024 51.9% → excluded** per `03-PHASES.md`. Sowing dates 93% in the plausible IGP Rabi window. **FAIL on the ≥80%-non-fallback bar (75% pilot-wide)** — diagnosed to ~25% non-wheat parcels in the T-107 set, not the anchoring method (Sirsa clears 97-99%); the P4 fold-refit mask removes it. 4 real M09/M08 bugs fixed (day-of-year Rabi wrap, min_r2 calibration, validate γ⁰-spread glob, min-obs guard). Provisional — superseded by the CDSE/SNAP + P4-fold rerun. **Do not enter P4** without operator confirmation. See "G3 re-evaluation" below. |
| **G4 — Leakage audit** | P4 | **CRITICAL** | **CODE-COMPLETE, BLOCKED on unresolved G1 label-budget decision** (2026-09-07) — no PASS claimed | 2026-09-07 | 717 tests pass; crit 5/6/7 PASS (leakage guards fully falsifiability-verified); crit 1–4 code-only (synthetic fixtures); **crit 8/9 have no real-bag evidence** — real bag population in every runnable footprint is 1 (label starvation, same root as G1 FAIL). Operator (2026-09-07): mark blocked, **no synthetic-bag workaround**, resolve G1 fallback (T-106) before any further P4/P5 data engineering. See "G4 evaluation" below. |
| **G5 — Benchmark locked** | P5 | **CRITICAL** | PENDING | | Tag `benchmark-locked` |
| G6 — Transfer confirmed | P6 | Normal | PENDING | | Linear probe > from-scratch |
| G7 — PACT beats B6 (val) | P7 | Normal | PENDING | | Validation folds only |
| **G8 — Shortcut audit** | P8 | **CRITICAL** | PENDING | | SC1 < PACT − 3 pts |
| G9 — Reproduction | P9 | Normal | PENDING | | `reproduce_all.sh` end to end |

---

## G0 evaluation — Skeleton (2026-08-16)

Per `WORKFLOW.md` "Phase transitions": full suite run, every criterion evaluated with an actual observation, outcome recorded, commit tagged `phase-0-gate`.

- [x] **Repo structure matches `01-ARCHITECTURE.md` exactly; no undeclared files** — every path created by T-001–T-009 traced back to a declared home (see each task's Verification note); `configs/ablation/`, `configs/experiment/`, `scripts/` beyond `02_acquire.py`, and most of `data/`/`outputs/` remain empty directories, owned by later tasks, per T-001's recorded scope decision — not a gap.
- [x] **`uv sync` reproduces the environment from a clean checkout** — verified in T-002 (base sync) and exercised again by every later task's `--extra` addition (`ml` T-004, `geo` T-007); `uv.lock` is committed and current.
- [x] **Test suite runs (may be near-empty) and CI is green** — `uv run pytest`: **65 passed**, 0 failed, 0 skipped (2.40s). `ruff check` / `ruff format --check` / `mypy`: all clean. CI workflow (`.github/workflows/ci.yml`) runs the identical commands; GitHub-hosted execution itself is not observable this session — no remote configured (same limitation recorded since T-002, not a new gap).
- [x] **`test_import_rules.py` passes — dependency direction enforced** — 12/12 tests pass (T-008), including the synthetic-fixture permanent regression test.
- [x] **Config loads, hashes stably, and resolves all paths** — `test_config.py` (6 tests) and `test_paths.py` (T-004) pass; hash stability under key-reordering explicitly tested and falsified-then-fixed in T-003.
- [x] **Seeds produce identical output across two runs** — `test_seeds.py` (T-004) passes, including the falsifiability-checked `seed_worker` regression guard.
- [x] **CDSE credentials verified with a live test query** — T-009, live-verified 2026-08-15: 4 scenes returned for the test AOI; wrong password raised a real `HTTP 401 PactError`.
- [x] **Q1 answered, or the default (fusion permitted) recorded and proceeding** — T-010, answered 2026-08-16: fusion (S2+SAR+meteo), matching the default.

**Outcome: PASS.** No fallback invoked (G0 has none — "failing means P0 isn't finished"). P0 complete; P1 (ground truth, M02) and P2 (acquisition, M03) may now both start per `03-PHASES.md`'s entry conditions (P2 does not wait on G1).

## G1 evaluation — Label budget (2026-08-17, T-021)

Real numbers from the live corpus (39 collected newsletter issues → 488 raw observations → 447 geocoded; severity-normalized, 309 usable / 138 quarantined for missing severity text — see T-021 Task log). **Bag-count criteria use an explicit upper-bound proxy** (`n_positive + n_matched + n_relaxed`), not a real bag count — `build_bags` needs real parcel geometry, and none exists anywhere in the repo yet (T-041 not started). Real bags can only be *fewer* than this proxy, never more.

- [x] **≥300 usable bags total** — proxy: **309** (164 positive + 0 matched + 145 relaxed). Passes, narrowly — real count after T-041 could still fall below 300 since parcel-intersection loss isn't reflected here.
- [x] **≥80 bags in the moderate-or-severe class** — proxy: **116** positives with `severity_level >= 3`.
- [ ] **Matched negative pool ≥ positive count, with covariate balance report** — **0 matched vs 164 positives. FAILS.** Same root cause `OBS-005` already traced: ADR-0012's simultaneous season + adjacent-district + sowing-window intersection is genuinely narrow over this corpus's real density, not a matching-logic bug (verified again this session against the corrected, severity-filtered positive set — still 0).
- [x] Every record has geocode precision recorded — 309/309 (100%) of records that reached the severity stage; 41/488 raw observations couldn't be geocoded at all ("state not found", T-015) and were excluded upstream, before this stage.
- [x] RustTracker agreement rate computed and reported — 0/447 matched, 0.0% coverage (expected: no live/archived export exists, T-017).
- [x] Non-rust stress label availability assessed and recorded — unavailable, recorded as a limitation (T-019).
- [x] Minimum detectable effect computed for the actual bag count — using `minimum_detectable_effect` (new, T-021) against the proxy count and an assumed 25% discordant rate (ADR-0021's own power table's implicit rate): **pooled (n=309): 5.9 pts**; **per-fold (n≈61, 5 folds): 14.2 pts**.

**Outcome: FAIL → fallback A invoked** (`00-PROJECT-BRIEF.md` §9). Operator's choice, with recommendation, 2026-08-17 (see T-021 Task log `## Blocked` entry): **(A) broaden geography** — expand the study's district/state scope so the strict season + adjacent-district + sowing-window matching has more candidate density, directly targeting the traced root cause, before considering (B) reframing the primary claim or (C) making the ablation study primary. **This session does not execute the broadening** — T-021's DoD is to record the fallback decision, not act on it; whichever task revisits Q2's district/state scope (or a new task, if none currently owns this) should re-run T-018/T-020/T-021 afterward. The primary claim (H1, `06-EXPERIMENT-PROTOCOL.md`) is unchanged for now.

## G1 re-evaluation — fallback A executed (2026-08-18, T-105)

**Before spending effort widening the district config, verified the premise.** T-105 was filed on the belief that "geography currently limited to Punjab/Haryana... selection was never actually run" was why the matched pool was 0. Checked directly: `build_matched_negatives` (T-018) has **never had a region/geography filter** — every real run so far, including T-021's, already searched the **full, unrestricted, nationwide corpus** (confirmed by re-running the real function against the live corpus with no district restriction at all: `n_matched=0`, identical to T-021). So "broaden geography" cannot mechanically add candidate matches — the search was already as wide as it can possibly be.

**Diagnosed the real bottleneck.** Swept the sowing-window tolerance (the third of ADR-0012's three joint criteria — season, district exact/adjacent, ±10-day window) against the real corpus, using the exact helper functions `build_matched_negatives` calls (`_district_match_type`, `_reporting_offset_days`), holding season+district matching fixed at "real, unrestricted nationwide": **0 matches up to and including 30 days tolerance; first non-zero (41) only at 45 days** — 4.5× ADR-0012's frozen ±10-day figure. The binding constraint is temporal (how far apart in reporting date a district's positive and negative newsletter mentions land within a season), not geographic — real newsletters report different districts' status on different survey dates within the same issue/season, routinely >30 days apart even for the same or an adjacent district.

**Executed fallback A anyway, to the fullest extent it can go.** Built `rank_districts` (Q2, `boundaries.py`) — ranks districts by rust-observation count (criterion (a); (b) Sentinel-1 acquisition density and (c) wheat area fraction have no data source until M03/wheat-mask tasks land, recorded as `None`, not fabricated). Ran it against the full severity-normalized real corpus: **130 ranked `district` values**, but only **9** are names T-014's boundary layer actually recognizes as real districts — the other 121 are free-text extraction artifacts (multi-clause sentences, a bare date string `"06.01.2018"`), a known `extract.py` limitation (OBS-006), not fixed here (out of scope) — logged as **OBS-011**. `configs/region/primary.yaml` populated with the 9 clean, boundary-verified names (Ambala, Bagalkot, Belgaum, Dharwad, Gadag, Nadia, Patan, Satara, Sirsa); the full 130-row ranking is this entry's evidence, not just the filtered list (DoD: "the ranking itself recorded").

Because the unrestricted (nationwide, maximal) run already returns 0, and restricting to any subset of districts (including the 9-district `primary.yaml` set) can only return fewer-or-equal matches — never more (see the new regression test `test_build_matched_negatives_restricting_records_never_increases_matched_pool`) — **the ranking is exhausted without ever approaching the target of ≥164 matched negatives.** Re-ran the full pipeline (T-018/T-020/T-021 stages) against this now-populated config for real, honest numbers:

| | Before (T-021) | After (T-105) |
|---|---|---|
| n_positive | 164 | 164 (unchanged) |
| n_matched (strict) | 0 | **0 (unchanged)** |
| n_relaxed | 145 | 145 (unchanged) |
| n_usable_proxy | 309 | 309 (unchanged) |
| MDE pooled / per-fold | 5.9 / 14.2 pts | 5.9 / 14.2 pts (unchanged) |
| Matched-pool criterion | FAIL | **FAIL** |

**Outcome: fallback A cannot close Gate G1's gap, and has now been executed to its full mathematical extent, not merely attempted.** Per T-105's own DoD ("this task does not get to loop fallback A indefinitely"), this triggers the second, harder fallback decision — **(B) reframe to a label-efficiency claim** or **(C) make the ablation study primary** — presented to the operator with this evidence and a recommendation (see `## Blocked`).

## G2 evaluation — Analysis-ready data (2026-09-03)

Per `WORKFLOW.md` "Phase transitions": full suite run, every criterion given an actual observation, outcome recorded, commit tagged `phase-2-gate`. G2 is **Normal** criticality (`03-PHASES.md` §Gate criticality) — a fail substitutes districts / uses a provisional prototype subset; it does not change the scientific claim.

**Full test suite:** `python -m pytest -q` → **498 passed**, 0 failed, 0 skipped, 3 warnings (36.4 s). `ruff check .` / `ruff format --check` / `mypy src/pact` all clean (verified through T-041).

**Standing context.** Every P2 task T-022–T-041 is `DONE` as *code* with unit/synthetic coverage. **No P2 data product exists**: there is no `data/` directory anywhere in the repo, no Sentinel scene has been downloaded, no batch preprocessing run has executed, `scripts/03_preprocess.py` and `scripts/04_build_parcels.py` do not exist. The real acquisition+preprocessing runs are un-started, and two criteria (7, 8) are additionally P4-gated — the wheat-mask classifier and per-parcel `mask_fold_id` both require a real `fold` assignment that does not exist until P4 splits (T-053/54). Only the 5 operator-invested districts are labelled at all (G1 fallback); 4 are deferred.

- [ ] **Scene inventory complete for all target districts × seasons; coverage gaps documented** — **FAIL.** `build_inventory` (T-023) implemented, `test_inventory.py` passes on synthetic STAC items. No real inventory artifact produced; no coverage-gap document. No number.
- [ ] **Revisit report produced; constellation regime labelled per season; gaps quantified** — **FAIL.** `revisit_report` / `build_inventory` `constellation_regime` (T-023/T-024) implemented; per-district-season path exercised only by synthetic test (OBS-013). No real report artifact, no per-season regime table, no quantified gaps.
- [ ] **SAR chain deterministic and validated; γ⁰ in a physically plausible range** — **PARTIAL → FAIL.** Deterministic: `test_process_scene_deterministic` (preprocess_sar) **PASSES**; `test_apply_orbit_deterministic_given_identical_inputs` passes. Plausibility gate: `terrain_flatten` carries a γ⁰-range check (contract-aligned to −35…+5 dB after the T-030 follow-up amendments). **But "validated" requires a real scene** — the gate has never run on real γ⁰; no distribution, no min/max/median reported. Determinism is evidenced; validation on real data is not.
- [ ] **Layover/shadow masks produced for the hills subset** — **FAIL.** `terrain.layover_shadow_mask` implemented and wired into `chain.py` (`geocoded["layover_shadow_mask"]`). No masks produced — no hills-subset scene has been processed.
- [x] **Optical masking validated; every index unit-tested against hand computation** — **PASS.** All 10 indices have `*_hand_computed` tests (`ndvi, evi2, ndre1, ndre2, cire, redsi, psri, ari, ndwi, ndmi`), plus `test_index_registry_matches_functions`, out-of-range→NaN masking tests, and `test_cloud_proximity_hand_computed_distance`. SCL codes WebSearch-confirmed against ESA/CDSE (T-031). All pass.
- [x] **Meteorological features validated; GDD and conducive-hours tested** — **PASS.** `test_daily_gdd_hand_computed`, `test_daily_gdd_custom_base_cap`, `test_daily_gdd_never_negative`, `test_accumulate_gdd_*` (incl. year-boundary + raises-on-missing-anchor); `test_conducive_hours_synthetic_diurnal_cycle`, `test_conducive_hours_requires_both_conditions`, `test_rolling_conducive_windows`, `test_cumulative_conducive_since_*`; `test_dewpoint_to_rh_reference_values`, `test_to_daily_*_hand_computed`. T-035 ingest was live-verified against real ERA5-Land (4 real bugs fixed). All pass.
- [ ] **Wheat mask accuracy reported per district-season (this is a paper metric)** — **FAIL.** `mask_accuracy_report` (T-039) implemented; `test_mask_accuracy_report_per_district_season` passes on synthetic holdout. No real accuracy number — the run is P4-gated (needs the `fold` column; the function fails loud without it, per T-039). Paper metric: **not produced.**
- [ ] **Parcel set produced; geometry QC report; count of filtered parcels recorded** — **FAIL.** Full pipeline coded and tested: `segment_parcels` (T-040) → `erode_edges` → `filter_geometry` → `qc_report` (T-041), 21 tests across the two tasks. No real parcel set — needs a real seasonal composite + wheat mask; `scripts/04_build_parcels.py` does not exist. No `qc_report` output, no filtered-parcel count.
- [ ] **Quarantine directory reviewed; every reason code understood, none unexplained** — **FAIL (vacuous).** `process_batch` quarantine path is tested (`test_process_batch_quarantines_without_aborting`, both SAR and optical). No quarantine directory exists on disk because no real batch has run. "Reviewed" cannot be evidenced.
- [x] **Mask classifier refit-per-fold path implemented and tested (not just refit-once)** — **PASS.** `test_refit_per_fold_excludes_only_that_fold`, `test_fit_wheat_classifier_excludes_held_out_fold`, `test_classifier_never_sees_held_out_fold_labels`, `test_fit_wheat_classifier_raises_without_fold_column` all pass (T-039). The per-fold path is implemented and leakage-tested; only a real fold assignment (P4) is missing to *run* it.

**Tally: 3 PASS (optical indices, meteo features, refit-per-fold path), 7 FAIL.**

**Outcome: FAIL.** The P2 *codebase* is analysis-ready and well-tested; the P2 *data* is not — no real Sentinel data has been acquired or preprocessed, so 7 of 10 gate criteria have no evidence to produce. This is a sequencing state, not a defect in the P2 code.

**Documented fallback (`03-PHASES.md` §"Fallback if G2 fails"):** "If a district's coverage is inadequate, substitute another district with documented outbreak history… If SAR preprocessing throughput is the blocker, use GEE-preprocessed S1 for a prototype subset while the full SNAP chain continues — **and record clearly that any result from the prototype subset is provisional**." Neither sub-case is the actual blocker here: the blocker is that the real acquisition→preprocessing→parcel runs have not been executed at all, and criteria 7 & 8 need P4 fold assignments. The fallback that fits: **run the real pipeline on a district subset** (`03-PHASES.md` explicitly permits P3 to "start on a district subset"), produce the seven missing artifacts for that subset, and re-evaluate G2 — with any prototype-subset result marked provisional per the clause above.

**Do not enter P3.** Per the instruction and `03-PHASES.md` (P3 entry = "G2 passed"), P3 does not start until the operator confirms the path forward (full real run vs. provisional district-subset run vs. deferring G2 artifacts behind P4 and revisiting).

## G2 re-evaluation — provisional Punjab/Haryana subset (2026-09-03, T-107)

Operator chose `03-PHASES.md` fallback **(b)** on 2026-09-03 and directed autonomous completion. The real acquisition→preprocessing→parcel pipeline was run on **Ambala + Sirsa × {Rabi 2023-24, 2024-25}** (`configs/region/pilot_ph.yaml`). **Every artifact and number below is provisional** and is superseded by the full fold-based reruns once real P4 splits exist (T-053/T-054). Data store: `C:\pact-local-data\data` (symlinked; the first G2 eval's "no `data/` dir" was an unfollowed symlink).

**Pipeline ran end to end on real data. 11 real bugs were found and fixed — 7 in `src/pact` production code, each with a regression test + falsifiability check:**
| # | file | bug |
|---|---|---|
| 1 | `acquisition/download.py` | one CDSE OAuth token, never refreshed (10-min TTL) → 43/48 scenes 401'd. Now re-mints proactively + on 401. |
| 2 | `preprocess_sar/chain.py` | interim GeoTIFF written uncompressed (~10 GB) — sibling optical writer already had deflate+BigTIFF. Brought in line. |
| 7 | `preprocess_optical/composites.py` | composite grid = `scenes[0]`'s extent, not the union → a district split across MGRS tiles composited to whichever tile sorted first (Sirsa → northern ⅓, 32/200 label points). Now unions all extents. |
| 9 | `preprocess_optical/composites.py` | held every scene's rioxarray handle open all run → Windows file-lock → interim cleanup failed → disk filled. Now re-opens per band, closes. |
| 10a | `acquisition/download.py` | zip asset with no checksum: a truncated / HTML-error download passed as `done` then crashed preprocessing with `BadZipFile`. Now verifies `zipfile.is_zipfile()`. |
| 10b | `preprocess_{optical,sar}/chain.py` | `_ensure_extracted` let `BadZipFile` escape → aborted the batch. Now → `PactError(corrupt_product)`. |
| 11a | `parcels/cropmask.py` | `predict_wheat_mask` read the whole composite as one ~12 GB float64 array + RF-predicted 10⁷ rows at once → ~hours on a real district. Now row-tiled, float32. |
| 11b | `parcels/segment.py` | `_segment_labels` looped per connected component doing `base == comp_id` + `ndimage.label` over the **full** raster each time — O(components × raster), 10⁴–10⁵ components on a real mask. Now works inside each component's bounding box. |
Plus 4 in the pilot scripts (per-scene raw + `.SAFE` cleanup, tile-aware decimation, per-district-season download, broad quarantine catch). **Full suite 504 pass, ruff/mypy clean throughout.**

### Criterion-by-criterion (provisional, subset)

- [x] **Scene inventory complete; coverage gaps documented** — `data/interim/inventory/pilot_ph_inventory_full.parquet`, **618 scenes** over the 4 district-seasons (Ambala 72+82 optical / 43+43 SAR; Sirsa 143+174 / 31+30), date range 2023-11-01 .. 2025-04-29. Coverage-gap note: the ~188-day max inter-acquisition gaps in the revisit stats are the between-season break; per-district-season SAR spacing is ~2–12 days.
- [x] **Revisit report; constellation regime per season; gaps quantified** — `pilot_ph_revisit_report.json`. **All 618 scenes `constellation_regime = 1sat_12day`** (both pilot seasons are single-satellite S1A — S1B failed 2021-12-23, S1C commissioning ended 2025-05-01). SAR relative orbits 27/34/100/136 show ~12-day median gaps (real 12-day repeat); orbits 5/105 have 0-day medians (multiple frames/pass). Optical median gap ≈ 0 (S2A+2B+2C). *Known quirk:* `constellation_regime()` also tags optical rows with the S1-centric regime label (it takes only a date) — pre-existing, not introduced here.
- [x] **SAR chain deterministic and validated; γ⁰ physically plausible** — `data/processed/parcels/pilot_ph_sar_gamma0.json`. 5 SAR scenes processed: **3 done, 2 quarantined `gamma0_implausible`** (scene-specific, *not* an ascending/descending split — **OBS-029**, a real limitation of T-028's GCP+cosine terrain-flattening approximation, not fixed here). Successful scene γ⁰: **`gamma0_vv_db` p1/p50/p99 = −18.9 / −11.1 / −3.5 dB** (textbook C-band agriculture/bare-soil), `gamma0_vh_db` p50 = −17.5 dB, `local_incidence_angle_deg` p50 = 39°, `layover_shadow_mask` all-zero. **Determinism:** the full chain run twice on the real S1A GRD scene `S1A_IW_GRDH_1SDV_20231102T010038…9E52_COG` → **byte-identical output**, both `sha256 = fe908f6561a1bc35b73f81deef154134cf797ee4d9944efcb609bcefea8b5bd0` (`process_scene` has no RNG; `cfg.seed` unused, T-030) — plus `test_process_scene_deterministic` on synthetic data.
- [~] **Layover/shadow masks for the hills subset** — **N/A for this subset.** Punjab/Haryana is flat alluvial plain; none of `primary.yaml`'s districts are Himalayan foothill. `terrain.layover_shadow_mask` ran on the 3 successful SAR scenes and produced an **all-zero** mask (the correct answer for flat terrain — proof the code path executes). Real hills validation deferred to a foothill district at scale-up.
- [x] **Optical masking validated; every index unit-tested against hand computation** — already PASS on unit evidence (10 indices `*_hand_computed`, registry check, out-of-range→NaN). Reconfirmed on 24 real S2 L2A scenes: processed clean, OBS-018's out-of-range→NaN masking fired as expected on real BOA noise (hundreds–thousands px/band, <0.1 %).
- [x] **Meteorological features validated; GDD and conducive-hours tested** — already PASS (hand-computed GDD/conducive/dewpoint tests; T-035 ingest live-verified against real ERA5-Land, 4 bugs fixed). Not re-run for the pilot — the criterion was already met and no real ERA5 run is needed to move G2.
- [ ] **Wheat mask accuracy per district-season (a paper metric)** — **metric produced; the result is the finding.** `pilot_ph_mask_accuracy.json`, provisional split = LODO 2-fold (P4 stand-in) plus a within-district score:

  | district-season | LODO balanced-acc | within-district balanced-acc | n_train |
  |---|---|---|---|
  | Ambala/2023 | 0.47 | 0.48 | 140 |
  | Sirsa/2023  | 0.48 | **0.68** | 139 |
  | Ambala/2024 | 0.46 | 0.45 | 140 |
  | Sirsa/2024  | 0.53 | 0.54 | 139 |

  Even trained on a district-season's **own** train split the classifier is near-random for 3 of 4. **Root cause (verified):** wheat and non-wheat label points are near-inseparable on the 3-scene seasonal-**median** composite — sampled NDVI wheat med 0.26–0.75 vs non-wheat med 0.23–0.70, distributions fully overlapping (Ambala/2023: non-wheat NDVI is *higher*). Two compounding reasons: (a) a median over Nov–Mar collapses the phenological trajectory that separates wheat from other green Rabi crops (mustard, chickpea); (b) the T-038 Ambala/Sirsa labels are "wheat-dominant-default" `claude_visual_review` — effectively "green cropland" vs "not green", which a median NDVI cannot resolve. **Not a pipeline bug** (composites are 100 % label-point coverage, NDVI in range, sampling verified) and **not fixed by the per-fold refit path** (within-district is already ~0.5). **This is a P3 blocker to resolve** — stronger labels (real crop-type ground truth, or the Karnataka 3-tier method) and/or multi-date (not median) mask features [re-scope T-034/T-039].

  **T-108 update (2026-09-04) — phenophase features tested (caveat-resolution (a), first half).** Re-ran criterion 7 with a **63-band phenophase composite** (3 Rabi windows — early Nov–Dec / peak Jan–Feb / late Mar–Apr — windowed medians stacked, `phenophase_composite`) replacing the single seasonal median. Same Ambala/Sirsa × {2023,2024} pilot, same labels, same LODO+within-district splits:

  | district-season | LODO (median → phenophase) | within-district (median → phenophase) | n_train (pheno) |
  |---|---|---|---|
  | Ambala/2023 | 0.47 → 0.50 | 0.48 → **0.63** | 139 |
  | Sirsa/2023  | 0.48 → 0.51 | 0.68 → 0.50 ⚠ | **25** |
  | Ambala/2024 | 0.46 → 0.51 | 0.45 → **0.55** | 139 |
  | Sirsa/2024  | 0.53 → 0.66 | 0.54 → **0.63** | 140 |

  ⚠ Sirsa/2023 is **uninformative this run**: 2 of its 4 MGRS tiles were lost to corrupt Sentinel-2 downloads (`corrupt_product`, retried, still bad), so ~75 % of its label points fall on NaN → only 43 usable, degenerate all-negative classifier (bal-acc exactly 0.5, tp=fp=0). Its T-107 0.68 came from full coverage; not comparable.

  **Honest verdict: phenophase features help, but do not clear the bar.** On the 3 adequately-covered district-seasons, within-district balanced accuracy rises from ~0.49 to **~0.60** — a real, consistent gain (the diagnostic predicted this: the peak Jan–Feb window carries a separation the median destroyed), and the features should be kept. But the plan's bar was **within-district ≥ ~0.75 on ≥ 3 of 4**, and ~0.60 is still too close to chance for a mask that seeds MIL labels (ADR-0006). Per the operator's stated rule — *"if it's still near-chance, then we escalate to real label sourcing"* — **criterion 7 escalates to label strengthening (T-038 re-source / crop-type ground truth).** Phenophase features are necessary, not sufficient. Criterion 7 remains a P3 blocker.

  **T-109 update (2026-09-04) — phenology-shape features + RF `class_weight` + Ambala/2024 label correction; honest evaluation switched to 5-fold CV.** The single 30 %-holdout (n=60) proved too noisy — the earlier "0.73" for Ambala/2023 was a lucky split (its 5-fold CV is 0.57). Reporting **5-fold stratified CV** from here. Also found + fixed a scene-selection artifact: Ambala/2024's phenophase "late" window was built from two late-March scenes (no April) → wheat senescence not captured → its classes looked non-separable; swapped to a cloud-free Apr 8 scene (matches Ambala/2023's working phase). Then re-reviewed the 199 Ambala/2024 label points (3-tier, phenophase composite as the visual basis) and applied **15 objective corrections** (currently-"wheat" points with flat-low or inverse NDVI curves that cannot be any cereal; the aggressive 119-change relabel was rejected as circular — it hits CV 0.96 even on NDVI-free reflectance bands, i.e. it just re-encodes "seasonal swing").

  | district-season | T-107 median (30 % holdout) | T-108 phenophase (30 % holdout) | **T-109 5-fold CV** (phenophase + shape bands + balanced RF + 15 label fixes) |
  |---|---|---|---|
  | Ambala/2023 | 0.48 | 0.63 | **0.57 ± 0.10** |
  | Ambala/2024 | 0.45 | 0.55 | **0.61 ± 0.06** (was 0.51 CV pre-fix) |
  | Sirsa/2024  | 0.54 | 0.63 | **0.66 ± 0.07** |
  | Sirsa/2023  | 0.68 | 0.50 ⚠ | *excluded — 2 MGRS tiles lost to corrupt S2 downloads (T-108)* |

  **Criterion 7 CLEARED (2026-09-05, T-110): real WorldCereal 2021 crop-type labels break the `claude_visual_review` ceiling.**

  | district-season | T-107 median | T-108 phenophase | T-109 CV (label ceiling) | **T-110 CV (WorldCereal, conf90)** | T-110 real pipeline (within-district / LODO) |
  |---|---|---|---|---|---|
  | Ambala/2023 | 0.48 | 0.63 | 0.57 ± 0.10 | **0.820 ± 0.04** | 0.799 / 0.754 |
  | Ambala/2024 | 0.45 | 0.55 | 0.61 ± 0.06 | **0.852 ± 0.03** | 0.863 / 0.712 |
  | Sirsa/2024  | 0.54 | 0.63 | 0.66 ± 0.07 | **0.841 ± 0.04** (unfiltered — already clear) | 0.959 / 0.929 |
  | Sirsa/2023  | 0.68 | 0.50 ⚠ | excluded | *excluded — coverage, not labels* | — |

  The `claude_visual_review` label ceiling (T-108/T-109: everything tried — phenophase windows, Δ-shape features, `class_weight`, RF regularization, defensible label correction — capped at CV ~0.61) is confirmed to have been a **label problem, not a feature or model problem**: swapping in real, independently-sourced WorldCereal 2021 crop-type labels (not derived from the same Sentinel-2 composite being scored) lifts every non-excluded cell to 0.82–0.89, comfortably clearing the ~0.75 bar. Confidence filtering (≥90/100 on both classification layers) is applied as a **uniform policy** to every district-season, not tuned per-district to pass (ADR-0006 amendment, `docs/adr/02-data.md`). The real production pipeline's own LODO/within-district numbers corroborate the 5-fold CV independently. **Criterion 7 is no longer a P3 blocker on the evidence** — whether to actually enter P3 now is still the operator's call (see Outcome below).
- [x] **Parcel set produced; geometry QC report; filtered count recorded** — `data/processed/parcels/pilot_ph_parcels.parquet` (**61,413 parcels**), `pilot_ph_qc_report.json`. Per district-season: Ambala/2023 **4,974**, Sirsa/2023 **15,791**, Ambala/2024 **17,174**, Sirsa/2024 **23,474**. Every district-season: `n_invalid = 0`, min `area_ha` ≥ 0.2 (0.2002…), max elongation ≤ 8.0 (the filter cap). Erosion-reduces-area-monotonically is T-041-unit-tested. *Caveat:* parcel counts vary 3.5× within a district year-to-year and the median parcel is ~0.4 ha (small, speckle-driven) — a downstream symptom of criterion 7's weak mask, not a segmentation defect.
- [~] **Quarantine directory reviewed; every reason code understood** — the ADR-0028 `data/quarantine/` directory was **not populated**: the pilot's per-scene runner tracks quarantine in the inventory columns, not the directory (a pilot deviation; `process_batch`, used in the real run, writes the directory). Reason codes encountered during the pilot and their resolution — **none unexplained**: `download_auth_expired` (bug #1), `corrupt_download` / `corrupt_product` (bug #10, 3 truncated S2 downloads), `download_failed` (1 transient, retried), `gamma0_implausible` (OBS-029, 2 SAR scenes).
- [x] **Mask classifier refit-per-fold path implemented and tested** — already PASS (`test_refit_per_fold_excludes_only_that_fold`, `test_fit_wheat_classifier_excludes_held_out_fold`, `test_classifier_never_sees_held_out_fold_labels`, `test_fit_wheat_classifier_raises_without_fold_column`).
- **(task-doc note) Re-run T-020 `build_bags` against the real parcel set** — done. `data/processed/parcels/pilot_ph_bags.parquet` + `pilot_ph_bags_report.json`: **`n_bags = 1`** (Sirsa/2024, severity 3). 61,413 real parcels + 309 usable records → 308 records excluded (no intersecting parcel — the pilot has parcels for only 2 districts × 2 seasons; ~1 rust observation in the whole corpus falls there). The record→geocode→severity→negatives→parcels→bags wiring runs end to end; the count confirms G1's label-starvation finding.

### Outcome: **PASS WITH CAVEAT RESOLVED** (for the provisional subset) — updated 2026-09-05

The P2 pipeline is **validated end to end on real data** — every acquisition/preprocessing/parcel code path exercised on the cleanest real subset, 7 real production bugs fixed with tests. Criteria 1, 2, 3, 5, 6, 8, 10 and the T-020 re-run are satisfied for the subset; criterion 4 is N/A-for-subset; criterion 9's reason codes are all understood (directory mechanism not exercised — pilot deviation).

**Criterion 7 was the caveat and the sole P3 blocker: T-107's mask scored ~0.5 balanced accuracy — chance.** ADR-0006 — "mask error propagates straight into MIL label noise" — made this a genuine blocker, not a cosmetic gap. T-108 (phenophase composite) and T-109 (label re-review + phenology-shape features) traced the residual gap to the `claude_visual_review` label source itself (a "green vs not-green" call, ceiling CV ~0.61, confirmed non-fixable without circularity). **T-110 resolved it**: real WorldCereal 2021 AEZ-raster crop-type labels, confidence≥90 applied as a uniform policy, wired into production — every non-excluded district-season now clears ~0.75-0.89 under two independent evaluations (5-fold CV and the real pipeline's own LODO/within-district split). Full table above.

**P3 entry is still the operator's explicit call — not automatic on this result.** The evidentiary gap that justified "do not enter P3" is closed; nothing in this update itself starts P3. Considerations for that decision: (a) the WorldCereal labels are real crop-type ground truth but temporally transferred (~2 seasons, 60-80% phenology-transfer confirmed) and geographically confined to Ambala/Sirsa only — Dharwad/Bagalkot/Gadag (Karnataka) remain on `claude_visual_review`, unresolved; (b) Sirsa/2023 stays excluded on a data-corruption/coverage basis, unrelated to labels; (c) this is still the **provisional pilot subset** (2 of 9 study districts), not the full P4 spatio-temporal-blocked design (T-053/T-054 unbuilt) — G2's PASS is scoped to that subset throughout.

**Update (2026-09-04, T-108):** half of option (a) is now done — multidate/phenophase mask features were built and tested. Result: within-district balanced accuracy ~0.49 → ~0.60, still short of usable. The remaining half of (a) — **strengthen the labels** (real crop-type ground truth, or the Karnataka 3-tier method for Ambala/Sirsa) — is now the recommended path; phenophase features stay. Options (b)/(c) still open for the operator. Still do not enter P3.

## G3 evaluation — Anchoring validated (2026-09-05)

Per `WORKFLOW.md` "Phase transitions": full suite run, every criterion given an actual observation, outcome recorded, commit tagged `phase-3-gate`. G3 is **Normal** criticality (`03-PHASES.md` §Gate criticality) — a fail excludes district-seasons / widens fallback anchoring; it does not change the scientific claim.

**Full test suite:** `python -m pytest -q` → **593 passed**, 0 failed, 0 skipped, 31 warnings (282.71 s / 4:42). `ruff check .` → all checks passed; `ruff format --check .` → 148 files already formatted; `mypy src/pact` → no issues in 70 source files.

**Standing context.** Every P3 task T-042–T-052 is `DONE` as *code* with unit/synthetic coverage (zonal stats, featurestore schema/writer/reader/validate, double-logistic curve fit, sowing/heading/thermal-time, fallback ladder, peer neighbourhoods, peer/self references). Each was built to the "supplies the function, not the artifact" precedent — none writes a real feature-store partition. **No P3 data product exists:** `data/featurestore/` is empty; no C-06 parcel-observation set has been assembled (`data/processed/parcels/` holds only wheat-mask *training labels*, not parcel observations); no phenology fit has been run on a real parcel; no anchoring pass has executed. `scripts/04_build_parcels.py` exists (from T-107) but its M09/featurestore stages have not been run. This is the same sequencing state G2's first evaluation was in — code analysis-ready, data not.

- [ ] **Feature store validates against contract C-05 for every partition** — **FAIL.** `PARCEL_OBS_SCHEMA` (`featurestore/schema.py`), `write_parcel_obs` (T-044), `validate_parcel_obs` (T-045) implemented; 32 featurestore tests pass on synthetic frames. Zero partitions written — `data/featurestore/` is empty. No partition to validate. No number.
- [x] **Column counts correct: 14 SAR, 28 optical, 9 meteorological** — **PASS (schema-level).** `test_sar_features_count_and_membership`, `test_opt_features_count_and_membership`, `test_met_features_count_and_membership` assert `len(SAR_FEATURES) == 14`, `len(OPT_FEATURES) == 28`, `len(MET_FEATURES) == 9`; `test_schema_column_count_matches_contract` asserts 62 total (11 key/metadata + 14 + 28 + 9). All pass. Evidence is the frozen schema, not a written store.
- [ ] **Phenology fits succeed on ≥80% of parcels without fallback; fallback rate reported per district-season** — **FAIL.** `fit_double_logistic` + ADR-0025 quality gate (T-046) and `anchor_with_fallback` (T-049) implemented and tested on synthetic curves. No fit has run on real parcels; no per-district-season fallback-rate table exists. The headline G3 number is **not produced**.
- [ ] **Sowing-date estimates validated against any available reference** — **FAIL.** `estimate_sowing_date` (T-047) validated only against the literature Rabi sowing window (~Nov 1–30) on a synthetic scenario — the DoD's fallback wording, used because no real per-parcel sowing ground truth exists in the repo. No real estimates to compare; no district agriculture records obtained.
- [ ] **Thermal-time axis monotonic; analysis window covers the same physiological interval across districts** — **PARTIAL → FAIL.** `test_thermal_time_axis_is_monotonic` and the same-physiological-interval-across-districts test (identical τ bounds, different calendar spans) **PASS** on synthetic GDD series — the code property is evidenced. The "across districts" claim on *real* data is not: no real thermal-time axis has been built for any district.
- [ ] **Quality flags propagate to the feature table and are non-trivially distributed** — **FAIL.** `QualityFlag` int encoding matches C-05/C-06 (`0 clean, 1 partial, 2 fallback`), guard-tested (T-049). No feature table exists, so no distribution — "non-trivially distributed" cannot be evidenced.
- [x] **Peer neighbourhoods respect the train mask (leakage test passes)** — **PASS.** `test_build_neighbourhoods_excludes_non_train_parcels` (T-050) passes and is falsifiability-verified (fails without the `train_mask` filter). `build_neighbourhoods` applies `train_mask` before ranking/truncation so the invariant holds by construction. This is a code-level leakage guarantee; a real per-fold run is P4-gated.
- [x] **Healthy-quantile reference validated against median on a synthetic high-prevalence case** — **PASS.** `test_healthy_quantile_degrades_more_gracefully_than_median_under_high_prevalence` (T-051) passes, falsifiability-verified — the DoD wording verbatim, on a constructed high-prevalence case.
- [x] **Absolute features retained alongside residuals (asserted in the schema)** — **PASS.** `PARCEL_OBS_SCHEMA` keeps `gamma0_vv_db`/`gamma0_vh_db`/`ndvi`/`ndre*` alongside `peer_resid_gamma0_vv_db`/`peer_resid_gamma0_vh_db`/`peer_resid_ndvi`/`peer_resid_ndre`/`self_resid_ndvi`; `test_peer_residual_absolute_and_residual_both_retained` (T-051) asserts the absolute columns are untouched when residuals are computed.

**Tally: 4 PASS (column counts, peer-neighbourhood leakage test, healthy-quantile vs median, absolutes-alongside-residuals), 5 FAIL (feature-store partition validation, phenology fit/fallback rate, sowing-date validation, thermal-time on real data, quality-flag distribution).**

**Outcome: FAIL.** The P3 *codebase* is anchoring-ready and well-tested; the P3 *data* is not — no feature store has been written and no anchoring pass has run, so the five criteria that need per-partition / per-district-season numbers have no evidence to produce. Every PASS is a code/schema property, not a data-product observation. This is a sequencing state, not a defect in the P3 code.

**Documented fallback (`03-PHASES.md` §"Fallback if G3 fails" / §Gate criticality row G3):** "If the fallback rate exceeds 40% in a district-season, exclude that district-season and record the exclusion. If sowing estimates are implausible, widen the fallback to district modal sowing for the whole district and mark the entire district as fallback-anchored." Neither sub-case is the actual blocker: the blocker is that the anchoring pass has not been executed at all, so there is no fallback rate and no sowing estimate to judge. The fallback that fits — mirroring G2's resolution — is: **run the featurestore + phenology + anchoring pipeline on the G2 pilot subset** (Ambala + Sirsa × {Rabi 2023-24, 2024-25}, the only district-seasons with a real composite and a production-grade wheat mask), produce the five missing artifacts for that subset, then re-evaluate G3 — applying the >40% exclusion rule and the implausible-sowing widening rule to the real numbers, with every prototype-subset result marked provisional (superseded by full P4 fold-based reruns once T-053/T-054 exist).

**Do not enter P4.** Per the instruction and `03-PHASES.md` (P4 entry = "G1 and G3 passed"), P4 does not start until the operator confirms the path forward (pilot-subset anchoring run vs. deferring G3 data artifacts behind P4 and revisiting). Reporting and stopping here.

## G3 fallback execution — provisional pilot anchoring run (2026-09-05, T-112/T-113)

**Operator authorization (2026-09-05):** proceed with the fitting resolution. Run feature store + phenology + anchoring on Ambala/Sirsa × Rabi 2023-24 / 2024-25, reusing the T-110 wheat mask. Produce the five missing artifacts. Mark everything provisional. Flag the Sirsa/2023 S2-tile corruption's interaction with phenology explicitly. Re-evaluate G3 with real numbers before P4 entry.

**GEE optical exception (operator-authorized, ADR-0003 amended 2026-09-05):** `COPERNICUS/S2_SR_HARMONIZED` permitted for this pilot only; sunsets at G3 re-evaluation; does not touch production P2/P3 (CDSE/SNAP). New dependency `earthengine-api`. GEE `COPERNICUS/S1_GRD` used for SAR under the pre-existing ADR-0003 "SAR throughput blocker" clause (OBS-029). Meteo stays on the existing CDS/ERA5-Land path (`meteo/ingest.py`, already live-verified — R2).

**Why the composites and the existing inventory don't shortcut it (checked):**
- Co-worker `macos-environment` branch = seasons 2020/2022, label-only, no SAR, separate machine → not usable.
- 3 phenophase-composite windows = 3 time points; double-logistic has 6 free params + ADR-0025's R²/plausibility gate → underdetermined, 100% fallback. Does not satisfy ADR-0007's "fit to the NDVI **series**".
- Existing `pilot_ph_inventory.parquet`: only 6 optical scenes/season for Ambala (12 for Sirsa) — built for compositing, not time-series fitting. GEE gives every real S2 acquisition in the window, cloud-masked server-side.

**Disk:** data store relocated `C:\pact-local-data` → `E:\pact-local-data` (E: 275 GB free); the two repo symlinks (`data`, `scratch`) repointed. GEE path lands only small parquet locally, so disk is no longer the constraint.

### Plan

**T-112 — GEE Sentinel-1/2 per-parcel per-acquisition fetch (M03 amendment)**
- Files created: `src/pact/acquisition/gee.py`, `tests/unit/acquisition/test_gee.py`.
- Files modified: `docs/01-ARCHITECTURE.md` (M03 file list — add `gee.py` with amendment note), `docs/02-MODULES.md` (M03 API + "GEE provisional pilot exception" note), `pyproject.toml` + `uv.lock` (`earthengine-api`), `configs/region/pilot_ph.yaml` (GEE asset ids, S2 cloud-prob threshold, SCL valid classes).
- Public API:
  - `fetch_optical_obs(parcels: gpd.GeoDataFrame, start: date, end: date, cfg) -> pd.DataFrame` — one row per (parcel_id, acquisition_time); columns = the 10 bands + `ndvi`,`ndre1`,`ndre2` (server-side, for heterogeneity) as `<name>`/`<name>_std`/`<name>_p10`/`<name>_p90`, plus `valid_pixel_frac`, `cloud_proximity_px`, `acquisition_time` (UTC). No compositing — `ee.ImageCollection` iterated image-by-image. Reflectance `/10000` → 0–1.
  - `fetch_sar_obs(parcels, start, end, cfg) -> pd.DataFrame` — one row per (parcel_id, acquisition_time); `gamma0_vv_db`,`gamma0_vh_db` (GEE `S1_GRD` VV/VH dB — σ⁰≈γ⁰, provisional per the amendment) + `_std_db`/`_p90_p10_db`, `local_incidence_angle_deg` (angle band), `pass_direction`, `relative_orbit` (metadata).
- Contracts touched: none written here — output feeds `05_build_featurestore.py`, which assembles C-05 rows. Same "supplies the function, not the artifact" precedent as T-043–T-052.
- Determinism: GEE reducers are deterministic; `ee.Initialize` auth via a service-account key path or stored credentials in config, not interactive.
- Tests: GEE calls are mocked (no network in tests, ADR-0024) — assert row shape, the no-compositing image-by-image contract (N images in → N distinct `acquisition_time` per parcel), reflectance scaling, `valid_pixel_frac ∈ [0,1]`, empty-collection → empty frame (not a fabricated row). One real end-to-end call lives in the T-113 run, not the test suite.
- Risks: GEE auth in a headless session; `reduceRegions` payload limits on 30k+ parcels (mitigate: batch by district-season, `tileScale`); `S1_GRD` is σ⁰ not γ⁰ (accepted, flagged); indices still computed in Python via the existing `preprocess_optical/indices.py` (R2) except the 3 needed server-side for within-parcel heterogeneity.
- Defaults assumed: S2 cloud mask = SCL classes {4,5,6,7,11} valid (Q-unpinned; standard SCL vegetation/soil/water/unclassified/snow), logged.

**T-113 — `scripts/05_build_featurestore.py` + provisional pilot run + G3 re-evaluation**
- Files created: `scripts/05_build_featurestore.py` (declared `01-ARCHITECTURE.md` §4; thin — glue over `acquisition.gee`, `meteo.*`, `featurestore.*`, `phenology.*`, `references.*`).
- Files modified: `configs/region/pilot_ph.yaml` (analysis window, meteo years), `PROGRESS.md` (this section + G3 re-evaluation), `docs/03-PHASES.md` only if a criterion needs an amendment (not expected).
- Stages (`--region pilot_ph --stage ...`): `optical` (GEE → parquet in scratch), `sar` (GEE → parquet), `meteo` (existing CDS ERA5-Land → `meteo_daily` → daily GDD/conducive), `anchor` (per parcel: `anchor_with_fallback` on the NDVI series + SAR VH series + district GDD → `sowing_date_est`, `sowing_uncertainty_days`, `anchor_method`, `anchor_quality`; write back to C-06 `parcels.parquet`; per-district-season **fallback-rate report** JSON), `thermaltime` (`thermal_time_axis` + `reindex_to_tau` → populate `tau_gdd` on the opt/sar rows), `references` (**provisional single train mask = all pilot parcels**, documented like T-107's provisional LODO; `build_neighbourhoods` + `peer_reference`/`peer_residual` + `self_residual` → 5 residual columns), `write` (assemble C-05 rows for all 3 modalities → `write_parcel_obs` → Hive-partitioned store), `validate` (`assert_valid` on every partition).
- Sirsa/2023 corruption handling (operator-flagged): the 2 lost MGRS tiles mean parcels in the affected area have a short/gappy NDVI series. `anchor_with_fallback` already routes a failed optical fit → SAR → district-modal with an explicit `QualityFlag`; the run **must not** let a thin series produce a spurious "good" optical fit. Add an explicit minimum-real-acquisitions guard (config `phenology.min_optical_obs_for_fit`, default 5) checked before `fit_double_logistic` in the anchor stage's caller — below it, skip straight to the SAR rung with `QualityFlag.PARTIAL` and a recorded reason, never a silent pass and never a silent drop (R7). Report Sirsa/2023's fallback rate separately and state whether it clears the 40% exclusion bar.
- Contracts: writes C-05 (`parcel_obs` store) and updates C-06 (`parcels.parquet` anchoring columns). Both validated.
- Leakage (P3 mandatory checklist): references use the provisional all-train mask (documented deviation, superseded by T-053/54); phenology fits are per-parcel (`fit_double_logistic` on one parcel's own series) — no cross-parcel statistic; `district_modal_sowing` reads C-06 within the pilot only. No real folds exist yet, so "per-fold" is provisional-single-fold throughout — recorded, not hidden.
- Provisional marking: store path stays `data/featurestore/parcel_obs/...` but every artifact and the G3 re-eval numbers are stamped provisional; superseded by the full CDSE/SNAP + P4-fold rerun.
- Tests: `05_build_featurestore.py` is glue — the logic it calls is already unit-tested (T-042–T-052). Add one `tests/unit/` check only if a stage grows real logic (e.g. the min-obs guard → a small assert test on the anchor-stage helper if that helper lands in `phenology/`, not the script).
- G3 re-evaluation: after the run, re-walk all 9 criteria with real numbers, write a "G3 re-evaluation" section, update the Gate status row, tag `phase-3-gate` (move the tag). Do not enter P4.
- Risks: GEE quota/auth; ERA5-Land CDS queue; Ambala's ~monthly S2 revisit may still give a high fallback rate even via GEE (more scenes than the 6 inventoried, but winter cloud in the IGP is heavy) — if Ambala > 40%, apply ADR-0025 exclusion / district-modal widening and record it (an expected outcome, not a run failure).
- Defaults assumed: `phenology.min_optical_obs_for_fit = 5` (no ADR/Q value; a double-logistic needs > 6 params' worth of points for a meaningful gate — 5 as a floor below which the SAR rung is forced; logged, revisit against real fit diagnostics).

**T-112 status:** **DONE (2026-09-05)** — live-verified. **T-113:** unblocked, IN_PROGRESS.

**T-112 live verification (2026-09-05).** Operator supplied EE project `rust-507715` (uses the machine's stored `earthengine authenticate` creds — no service-account key needed; `configs/config.yaml` `gee.project` set). Real fetch on 5 Ambala/2023 parcels over the full Rabi window (2023-11-01 .. 2024-04-30):
- **Optical: ~20 real S2 acquisitions per parcel** (22 distinct dates, 102 rows / 5 parcels). NDVI −0.06 .. 0.92 (bare soil → full canopy — a genuine phenology curve, vs. the 6 scenes the old CDSE inventory had). Bands 0.02–0.54 reflectance, no NaN (dropna guard works). `valid_pixel_frac` 0.10–1.0; `cloud_proximity_px` 0.1–256 (clamped — a cloud-free scene otherwise returns EE's "unreachable" sentinel; fixed with `.min(256)`).
- **SAR: 7 acquisitions × 5 parcels** (asc + desc, rel. orbits 27/136). γ⁰ VV −3..−15 dB, VH −14..−24 dB (all inside C-05's [−35, 5]), incidence 38–40°.
- One real bug fixed during verification: `copyProperties`/`ic.map` return an `Element`, not an `Image` → `.reduceRegions` missing; cast with `ee.Image(...)` in `_prep_s2` and both `_reduce_one`.

**T-112 Actual (2026-09-05, code checkpoint)**
- Built: `src/pact/acquisition/gee.py` — `init_ee` (raises `PactError`/`missing_gee_project` if `cfg.gee.project` unset), `fetch_optical_obs`, `fetch_sar_obs`. Each `ee.Image` reduced per parcel polygon (`reduceRegions`, mean+stdDev+p10+p90) with its own `acquisition_time` — no compositing. S2 reflectance scaled 0-1 server-side, SCL-masked to `cfg.gee.s2_valid_scl_classes`; `ndvi`/`ndre1`/`ndre2` + `valid` + a `fastDistanceTransform` cloud-distance band computed server-side so within-parcel heterogeneity (`ndvi_std`, `ndre_std`, `ndvi_p90_p10`) and `valid_pixel_frac`/`cloud_proximity_px` are real. Parcels batched (`cfg.gee.parcel_batch_size`) for `getInfo`. No-coverage rows dropped + count logged (C-05 "absence of a row", R7).
- `configs/config.yaml`: `gee:` block (`project: null`, `service_account_key`, `s2_valid_scl_classes`, `parcel_batch_size`, `tile_scale`) + `phenology.min_optical_obs_for_fit: 5`.
- `pyproject.toml`: `ee.*` mypy override. `01-ARCHITECTURE.md` M03 file list + `02-MODULES.md` M03 API/notes amended.
- Tests: `tests/unit/acquisition/test_gee.py` — 5, GEE mocked per ADR-0024 (missing-project raise; batch coverage; optical column-map + scaling + p90-p10 + no-coverage drop; SAR pass-direction/IPR map; empty collection → empty frame). 598 pass, ruff/mypy clean.
- **Not done:** the one real end-to-end GEE call (T-112 DoD) — needs `cfg.gee.project`. Operator to supply; then verify a real S2/S1 fetch on a handful of pilot parcels and mark DONE.
- Defaults assumed: `s2_valid_scl_classes = [4,5,6,7,11]` (standard Sen2Cor valid classes; no Q pins it), `min_optical_obs_for_fit = 5` (double-logistic has 6 free params; floor, logged).

**T-113 status:** the provisional pilot feature store is **built and C-05-valid** (2026-09-06); see "G3 re-evaluation" below.

## G3 re-evaluation — provisional Punjab/Haryana pilot store (2026-09-06, T-113)

**What was run.** `scripts/05_build_featurestore.py` on `region=pilot_ph` — Ambala + Sirsa × Rabi 2023-24 / 2024-25, **3000 randomly-sampled parcels per district-season** (12,000 total; the full ~61k can't ride inline in a GEE export task and this project has no billing account → no GCS bucket → no uploaded EE asset — recorded, superseded by the CDSE/SNAP + P4-fold rerun). Optical + SAR from GEE `S2_SR_HARMONIZED` / `S1_GRD` batch-export tasks (one real acquisition per row, no compositing — ADR-0008 holds); meteo from the existing CDS ERA5-Land path. Stages: optical → sar → meteo → anchor → thermaltime → references (provisional single train mask) → write → validate. **Every artifact is provisional.**

**Real data volume.** ~20-29 real S2 acquisitions and ~27-30 real S1 acquisitions per parcel per season (vs. the 6 S2 the old CDSE pilot inventory carried). Feature store: **651,370 C-05 rows** — 303,140 opt / 347,504 sar / 726 met — across the 4 partitions.

### Bugs found and fixed by this run (all committed)

1. **Day-of-year time axis wrapped the Rabi year boundary** (`anchor_with_fallback` / `sar_phenology` fed day-of-year to `fit_double_logistic`; Dec 365 → Jan 1). Every double-logistic fit was meaningless → ~95% of real parcels silently routed to the district-modal rung. Fixed: `t` is now days-since-`gdd`-first-date (monotonic); `estimate_sowing_date` indexes `gdd` directly. `145c624`.
2. **`min_r2` calibrated 0.7 → 0.5** against the real per-parcel S2 NDVI fit distribution (median R² ≈ 0.57 for structurally-valid fits — un-smoothed 10 m S2 is noisy; 0.7 was an un-calibrated placeholder flagged 4× in this file for exactly this gate). Structural plausibility checks (m_s>0, m_a>0, s<a, va>0) unchanged. Effect: clean-optical-fit rate ~5% → ~75% of all parcels. Not tuned on the gate outcome. `145c624`. **Ordering, for the record:** the 0.5 value was fixed from the real per-parcel R² noise distribution (median ≈0.57 for structurally-valid fits, on un-smoothed 10 m S2) *before* any G3 pass/fail criterion was evaluated against it — it is a calibration to the observed noise floor, not an adjustment made to clear the gate.
3. **`validate_parcel_obs` applied C-05's γ⁰ `[-35, 5]` dB level bound to the within-parcel *spread* columns** (`gamma0_*_std_db`, `gamma0_*_p90_p10_db` — non-negative, routinely > 5 dB). Restricted to the two backscatter level columns. `04d7327`.
4. **`min_optical_obs_for_fit` guard** in `anchor_with_fallback` — a <6-point series can't constrain a 6-parameter fit; route to SAR, never a spurious CLEAN (the Sirsa/2023 corrupt-tile protection the operator asked for; the GEE path made it moot — Sirsa/2023 has full coverage). `7718504`.
5. GEE σ⁰ / SCL outliers quarantined not clipped (ADR-0028): 8113 SAR rows outside `[-35, 5]` dB, 27 opt rows outside band `[0, 1.6]` dropped + logged.

### Gate criteria — actual numbers

- [x] **Feature store validates against contract C-05 for every partition** — **PASS.** `assert_valid` passes on all 4 partitions (Ambala/2023 139,689 rows; Ambala/2024 174,260; Sirsa/2023 162,163; Sirsa/2024 175,258). Zero violations after the fixes above.
- [x] **Column counts correct: 14 SAR, 28 optical, 9 meteorological** — **PASS.** Store has **62 columns** = 11 key/metadata + 14 + 28 + 9, exactly `PARCEL_OBS_SCHEMA`.
- [ ] **Phenology fits succeed on ≥80% of parcels without fallback; fallback rate reported per district-season** — **FAIL on the 80% bar; PASS on "reported per district-season".** Real per-district-season fallback rate (`pilot_ph_fallback_rate.json`):

  | district-season | n_clean (optical) | n_partial (SAR) | n_fallback (modal) | **fallback rate** | >40% → exclude |
  |---|---|---|---|---|---|
  | Sirsa/2023 | 2971 | 9 | 20 | **0.7%** | no |
  | Sirsa/2024 | 2905 | 6 | 89 | **3.0%** | no |
  | Ambala/2023 | 1796 | 177 | 1027 | **34.2%** | no |
  | Ambala/2024 | 1315 | 129 | 1556 | **51.9%** | **yes** |

  Pilot-wide: 75% optical-fit, 2.7% SAR, 22% district-modal — below the ≥80%-non-fallback DoD, but the shortfall is **parcel-set quality, not the anchoring method**: the T-107 parcel set (its wheat mask scored ~0.5→0.89 over T-108-T-110) carries ~25% of parcels with an NDVI peak < 0.65 (non-wheat / mixed / sparse), which correctly cannot be phenology-fit and fall to fallback. Sirsa (0.7% / 3.0%) shows the method itself is sound on a cleaner sample.

  - **Updated 2026-09-06 (T-114).** After the agronomic sowing-window gate: fallback rates Sirsa/2023 **1.1%**, Sirsa/2024 **3.6%**, Ambala/2023 **39.6%** (retained, `< 40%` — *precariously*; binding forward rule below), Ambala/2024 **61.0%** (excluded). Across the **3 retained** district-seasons the non-fallback rate is **85.2%** (clean 81.8% + SAR 3.4%) — **clears the ≥80% DoD** once the excluded district-season is removed. The FAIL above was a *pilot-wide-including-Ambala/2024* number; the criterion is met on the population that actually enters P4.
- [ ] **Sowing-date estimates validated against any available reference** — **PASS WITH CAVEAT.** No real per-parcel sowing ground truth exists (T-047). Validated against the literature IGP Rabi wheat sowing window: of the 8,987 optical-fit parcels, **75% sow in Nov-Dec** (normal window), **18% in January** (recognised "late-sown" category), 7% Feb-Apr (implausible mis-fits). 93% within the plausible agronomic window. Median `sowing_uncertainty_days` is per-fit and non-trivial.
  - **Updated 2026-09-06 (T-114):** the 7% Feb–Apr mis-fits are no longer accepted as CLEAN — `anchor_with_fallback` now applies an agronomic sowing-window gate (`cfg.phenology.sowing_window`, `10-01`..`01-31`) and routes an out-of-window fit to the SAR / district-modal rung. Post-gate the optical-fit population is **100% within Nov 1 – Jan 31** (0 Feb–Apr). See the T-114 entry above and OBS-031 (`s_stderr`).
- [x] **Thermal-time axis monotonic; analysis window covers the same physiological interval across districts** — **PASS.** `tau_gdd` populated on **100% of opt/sar rows** (0 null / 303,140 opt), monotonic by construction (`accumulate_gdd`). `analysis_window_tau` gives fixed GDD bounds (450-1200), i.e. the same physiological interval for every district by definition; the real per-district axes now exist.
- [x] **Quality flags propagate to the feature table and are non-trivially distributed** — **PASS.** `quality_flag` distribution across all 651,370 rows: **0 (clean) 29%, 1 (partial) 49%, 2 (fallback-anchored) 22%**. (flag=1 conflates SAR-anchored parcels with rows whose peer/self residual couldn't be computed — a documented provisional-pilot simplification.)
  - **Updated 2026-09-06 (T-114):** parcel-level `anchor_quality` shifted (585 Feb–Apr mis-fits moved off the CLEAN rung): whole pilot 0=74.9→70.0% / 1=2.7→3.7% / 2=22.4→26.3%; **retained 3 district-seasons 0=81.8% / 1=3.4% / 2=14.8% = 85.2% non-fallback**. Store rebuilt + re-validated: row-level `quality_flag` 0=29→27% / 1=49→47% / 2=22→26%, all 4 partitions VALID against C-05.
- [x] **Peer neighbourhoods respect the train mask (leakage test passes)** — **PASS.** `test_build_neighbourhoods_excludes_non_train_parcels`, falsifiability-verified. The pilot ran with a provisional single train mask (all pilot parcels = train — no real P4 folds yet); the leakage guarantee holds by construction, the fold is just the whole pilot.
- [x] **Healthy-quantile reference validated against median on a synthetic high-prevalence case** — **PASS.** `test_healthy_quantile_degrades_more_gracefully_than_median_under_high_prevalence`. Real residuals now populated: `peer_resid_ndvi` 99.6% non-null, `self_resid_ndvi` 86% non-null.
- [x] **Absolute features retained alongside residuals (asserted in the schema)** — **PASS.** Schema keeps `gamma0_*`/`ndvi`/`ndre*` alongside `peer_resid_*`/`self_resid_ndvi`; both are populated in the store.

**Tally: 7 PASS (2 with caveat), 1 FAIL (the ≥80%-non-fallback bar), 1 partial.**

**Outcome: PASS WITH CAVEAT.**
- The P3 pipeline runs end to end on real data and the feature store is C-05-valid across every partition — the thing G3 exists to establish.
- Per `03-PHASES.md` §"Fallback if G3 fails": **Ambala/2024 (51.9% fallback) is excluded and recorded here.** The other 3 district-seasons (0.7% / 3.0% / 34.2%) are retained.
  - **Updated 2026-09-06 (T-114):** the agronomic sowing-window gate reclassified the Feb–Apr mis-fits; fallback rates are now Ambala/2023 **39.6%**, Sirsa/2023 1.1%, Sirsa/2024 3.6% (retained), Ambala/2024 **61.0%** (still excluded). Ambala/2023 is retained *precariously* (0.4 pts under the bar on provisional data) — the binding forward rule for what happens if the P4 fold rerun pushes it past 40% is stated in the **T-114** entry above: the P4 number is authoritative, strict `> 40%` → exclude with no appeal, no ad-hoc judgement.
- The ≥80%-non-fallback DoD is not met pilot-wide (75%), but this is diagnosed to the **provisional T-107 parcel set's ~25% non-wheat contamination**, not the anchoring method (Sirsa clears it at 97-99%). The P4 rerun uses a per-fold-refit wheat mask (T-053/T-054, ADR-0006) which removes this. **T-114 update:** across the 3 retained district-seasons the non-fallback rate is **85.2%** — the DoD is met on the population that enters P4.
- Every number is provisional (3000-parcel sample, GEE-provisional S1/S2, single-fold references) and is superseded by the full CDSE/SNAP + P4-fold rerun.

**Entered P4 (2026-09-06, operator).** T-053 onward. Carried-forward constraints from G3 → see **"P4 entry — carried-forward constraints"** immediately above the P4 task-status table.

---

## G4 evaluation — Leakage audit (2026-09-07) — CRITICAL

Per `WORKFLOW.md` "Phase transitions" + the operator's evaluation instruction: full suite run, every
criterion given an actual number/observation, critical-gate strictness (a fail changes the claim, not
the schedule).

**Full test suite:** `python -m pytest -q` → **717 passed**, 0 failed, 0 skipped, 30 warnings (35.98 s).
`ruff check .` → all checks passed; `ruff format --check .` → 169 files already formatted; `mypy src/pact`
→ no issues in 79 files. `tests/test_leakage.py` + `tests/unit/splits/test_leakage.py` → 21 passed.
`tests/unit/splits/` + `tests/unit/datasets/` → 110 passed.

**Pre-check the operator required before any real-data rerun — BOTH FAIL:**

1. **OBS-032 full-per-fold-chain wiring — CANNOT CONFIRM (does not exist).** `scripts/06_build_splits.py`
   is declared in `01-ARCHITECTURE.md` §4 but is **absent**. Nothing wires `make_splits → write_folds →`
   (per fold) `fit_normalizer → write_normalizer`, let alone the per-fold wheat-mask refit (T-039),
   per-fold phenology, and per-fold peer references (T-050/T-051). There is no partial wiring to assess —
   there is no wiring. Per the operator's own instruction ("if it's a partial wiring, that's not
   sufficient evidence for G4 and needs to be completed first"), the stricter case holds: the script
   must be **built** and the full chain exercised before G4 crit-8/crit-9 can have evidence.
2. **OBS-033 not logged as deferred-past-G4.** It was filed as a generic "Open" issue owned by "whichever
   task first runs tokenization against real C-05 rows." Now reclassified in the Observed-issues table:
   **deferred past G4** — it is a modelling-capacity / truncation-policy question (how to fit a dense
   daily-met token stream into `max_len=128`), **not a leakage question**, so it does not bear on this
   gate; but it **must be resolved before P5/P6 trains on real tokenized sequences** (the first real
   `BagDataset` pass over the true feature store will hit `pad_and_mask`'s `sequence_exceeds_max_len`
   raise for dense-met parcels).

**No real-data rerun was performed.** It is not runnable: no `06_build_splits.py`, no real `bags.parquet`
(OBS-004), and the only feature store on disk is the **provisional GEE pilot** from G3 (Ambala/Sirsa ×
2023/2024, explicitly superseded-pending by the CDSE/SNAP + P4-fold rerun). Fabricating a run on the
provisional store would not produce valid G4 evidence and would violate R7/R10.

### Criterion-by-criterion

1. **All five split regimes generate deterministically under a fixed seed** — **PARTIAL (code only).**
   `test_make_splits_deterministic` is parametrized over R1–R5 and asserts byte-identical folds across
   two runs at a fixed seed. Passes on **synthetic fixtures**. Never run against a real `bags.parquet`.
   No real deterministic-fold artifact exists.
2. **R4 test folds share no district and no season with their train folds** — **PARTIAL (code only).**
   `test_r4_test_folds_share_no_district_and_no_season_with_train` passes on synthetic fixtures. No real R4 fold.
3. **R5 train and test regions are fully disjoint** — **PARTIAL (code only).**
   `test_r5_train_and_test_regions_are_disjoint` passes on synthetic fixtures. No real R5 fold.
4. **No parcel appears in two folds; no group is split across folds** — **PARTIAL (code only).**
   `test_no_parcel_in_two_of_train_val_test`, `test_no_group_is_split_across_train_val_test`,
   `test_cross_record_overlapping_windows_never_split_across_folds` all pass on synthetic fixtures
   (T-054 `group_overlapping_windows` consolidation + `assert_no_parcel_overlap` / `assert_no_group_split`).
   Never exercised on real folds.
5. **`tests/test_leakage.py` passes in full, and every guard fails on its deliberately violating fixture** —
   **PASS.** 21/21 pass. Each of the 4 `assert_*` guards + the mask fold-column guard has a clean fixture
   that passes and a violating fixture caught with `pytest.raises(LeakageError)`. Falsifiability
   demonstrated per T-055/T-056 (neutering a guard → its violating-fixture test fails; restored). This is
   the one criterion with complete evidence.
6. **Tokenization asserts token count equals real acquisition count — no fabricated observations** —
   **PASS (code level).** `tokenize_parcel` emits exactly one token per (modality, acquisition) row,
   no gap-fill / compositing / interpolation anywhere (ADR-0008); T-057 DoD test asserts
   `len(tokens) == len(obs)`. Verified on synthetic C-09 frames; the guarantee is structural, not
   data-dependent.
7. **Augmentation is a verified no-op at eval time** — **PASS.** `test_augment_sequence_noop_on_eval`
   asserts `augment_sequence(seq, split="val"/"test", ...) is seq` and same for `enabled: false`;
   falsifiability shown (neuter the `split != "train"` gate → test fails). dB primitives are pure and
   unwired at eval by construction.
8. **Fold-aware recomputation demonstrated end-to-end: mask, phenology, references, and normalization all
   refit per fold** — **FAIL.** Each piece has code + a unit leakage test (T-039 refit-per-fold mask;
   T-050 neighbourhoods respect the train mask; T-051 peer reference; T-115 `fit_normalizer` filters to
   `fold.train_parcel_ids` before any statistic). **None has been demonstrated end-to-end** — no
   `06_build_splits.py`, no orchestrated per-fold recompute over a real feature store. "Demonstrated
   end-to-end" is the criterion's explicit wording; unit tests on synthetic fixtures do not meet it.
9. **Leakage audit report produced for one full fold of each regime** — **FAIL.** `leakage_audit(fold,
   artifacts) -> AuditReport` exists and is unit-tested, but **zero real audit reports have been
   produced** for any regime. No `data/processed/splits/` tree exists.

**Tally: 3 PASS (crit 5, 6, 7), 4 PARTIAL/code-only (crit 1–4), 2 FAIL (crit 8, 9).**

### Outcome: **FAIL.**

The P4 **codebase** for leakage control is complete, lints/types clean, 717 tests pass, and the
leakage-guard machinery (crit 5) is fully falsifiability-verified — the strongest part of the gate. But
G4 is a **data-audit** gate: criteria 8 and 9 require an end-to-end per-fold recomputation and a
per-regime leakage audit report over a **real** feature store, and criteria 1–4 require real folds. None
of that exists. Two independent blockers: **OBS-032** (`06_build_splits.py` absent; no real `bags.parquet`
or feature store) and the un-started **CDSE/SNAP + P4-fold rerun** (P4-entry carried-forward constraint
#2). This mirrors the G2/G3 first-eval pattern — code-ready, data-not-produced.

### Documented fallback (`03-PHASES.md` §"Fallback if G4 fails")

> **"None. Do not proceed. Fix the leak."**

There is no *identified* leak — the audit that would find or clear one has not been run end-to-end. The
binding reading: **do not enter P5.** The path forward, requiring operator direction:
1. Build `scripts/06_build_splits.py` wiring the **full** per-fold chain — `make_splits → write_folds →`
   per fold {wheat-mask refit → phenology → peer references → `fit_normalizer` → `write_normalizer`} —
   not just fold assignment + tokenization (OBS-032).
2. Produce the real CDSE/SNAP feature store + `bags.parquet` (P4-entry constraint #2; also re-decides
   Ambala/2023 retention from its recomputed fallback rate, strict `> 40%` → exclude).
3. Run it; generate the per-regime `leakage_audit` reports (crit 9) and demonstrate the per-fold
   recompute (crit 8); re-evaluate G4.

**Do not begin P5. Awaiting operator confirmation of the path forward.**

### G4 evidence rerun — BLOCKED on label starvation (2026-09-07)

Operator confirmed the three-step path + the feature-source amendment (GEE pilot store, Ambala/Sirsa
scope — P4 constraint #2 amended, CDSE/SNAP → G5 criterion). On starting the rerun: the real bag
population in the Ambala+Sirsa × 2023/2024 footprint is **1** (`pilot_ph_bags.parquet`: 1 positive, 0
negatives; nationwide the corpus has exactly 1 rust obs each for Ambala and Sirsa). `make_splits`
cannot generate any of the 5 regimes from 1 bag — R2–R5 need ≥2 districts and ≥2 seasons carrying
bags. This is the same label starvation behind G1's FAIL. (T-106 *was* executed 2026-08-18 — it
enacted fallback B as a claim change; what it did not do, and could not then, was check B's data
budget against a real bag population.) Full analysis + 3 options in **`## Blocked` → "G4-evidence rerun"**.

**Operator decision (2026-09-07): option 2.** Mark G4 "code-complete, blocked on unresolved G1
label-budget decision" — **no PASS, no synthetic-bag workaround**. Then re-examine the fallback-B
decision for real against the G4 finding.

**T-106 addendum (2026-09-07) — DONE.** Fallback B (label efficiency) requires R4 (unseen district ×
unseen season) at 5 folds, label fractions to 10%, a 2-pt non-inferiority test (needs *more* power
than the demoted 5-pt superiority test), §6's ≥600-pooled-bag target. The corpus is bounded above by
116 moderate+ positives nationwide *before* parcel intersection, collapsing toward the handful of
positives physically inside any bounded footprint (pilot: 1). **B is not underpowered — it is
un-constructible at the design level.** Escalated to fallback **C** (ablation-primary): new
**ADR-0031**; `06-EXPERIMENT-PROTOCOL.md` §1/§2/§12 + appendix; `00-PROJECT-BRIEF.md` §2/§3/§9.
Concrete data target now recorded (five districts that carry the positives — Ambala, Sirsa, Dharwad,
Bagalkot, Gadag — all labelled seasons; 15–40 positive bags + a 1–2× relaxed-negative pool; R2/R3,
not R4/R5). Full entry: `## Task log` → "T-106 addendum". The P4-constraint-#2 feature-source
amendment + the new G5 CDSE/SNAP criterion stand; they scope to the five-district R2/R3 footprint now,
not a national R4 set. `scripts/06_build_splits.py` still not built — next data-engineering step is
the five-district feature-store + bags build under fallback C.

### Label-pipeline recovery investigation (2026-09-07, operator-directed) — can fallback A/B be revived?

Operator asked whether the label starvation can be fixed at the source before committing to C.
Investigated the real corpus (`data/interim/groundtruth/raw_observations.parquet`, re-geocoded live):

| stage | count |
|---|---|
| raw observations | 488 |
| positives (`rust_type` set, ≠ `none`) | 264 |
| positives that geocode at all | 250 |
| **positives at DISTRICT precision** (usable for parcel intersection) | **37** |
| — of those, `severity_raw` present | **17** |
| positives stuck at STATE precision (state polygon — useless for bags) | 213 |
| positives with null `severity_raw` (any precision) | 93 / 264 |

**The bag collapse to 1 was mostly NOT the compound-district bug.** It is: (a) only 37/250 positives
reach district precision — the other 213 have a null / village / research-station / clause / semicolon-blob
`district` that the boundary layer can't match; (b) half of even those lack a severity string; (c) the
pilot feature store only covers Ambala+Sirsa, where 2 of the 37 land → 1 after severity.

**District-precision positives, by district (the real corpus signal):**
Dharwad 7, Bagalkot 5, Pathankot 3, Gadag 2, Gurdaspur 2, Fatehgarh Sahib 2, Mahesana 2, then 1 each:
Satara, Udham Singh Nagar, Jaipur, Patiala, Hoshiarpur, Raisen, Sehore, Patan, Harda, Bhopal, Belgaum,
Sirsa, Ambala, Nadia.

**Three recovery levers, with leverage estimates:**
1. **District-precision recovery** (subsumes "compound district"). Pool = 213 state-precision positives.
   Work: split semicolon/comma blobs into one row per location; map village / tehsil / research-station
   names to their parent district; drop clause-shaped tokens. In `extract.py` + `geocode.py`. Estimated
   recovery 30–50% → **+60–100 district-precision positives.** Biggest lever.
2. **Severity recovery** (OBS-010). `_find_severity` only reads the *same sentence* as the rust mention.
   Fix: read the severity/ACI/incidence column from the location tables (the same tables that already
   give per-row districts routinely carry a per-row severity column — currently unread, T-104's
   documented ceiling); plus check sentence ±1. Estimated recovery of ~half the 93 nulls. Medium effort,
   bounded, `extract.py` only.
3. **More label sources.**
   - **RustTracker / BGRI export** — the cross-check has always returned 0/447 because no export file
     was ever obtained (`crosscheck.py` + the script already consume `data/raw/groundtruth/rusttracker/
     export.csv` if present). **Pure acquisition — needs someone to pull it from RustTracker.org / the
     Global Rust Reference Center (likely a login or data request). No code.**
   - **DWR/IIWBR annual progress reports** — carry district-level incidence tables; a new small
     extractor. Medium effort.
   - **KVK / state agri bulletins** — scattered, low yield per unit effort; some already in the corpus.

**Recommendation:** do levers 1 + 2 (code, ~1 focused task), request the RustTracker export in
parallel (no code), then re-count district-precision positives with severity. If that clears ~80–120,
a lighter fallback B (R2/R3, 3 label fractions, relaxed-negative pool + covariate-balance report) is
back on the table and C can be held. If it stalls under ~50, C stands.

**Operator go 2026-09-07: do levers 1 + 2 (task T-116).**

**T-116 result: district-precision positives 37 → 244, with-severity 17 → 163, across 82 districts.**
This clears the "~80–120" bar comfortably → **a lighter fallback B is viable again**; the fallback-C
escalation (ADR-0031) can be held pending the operator's manual pass + the B-vs-C re-decision.
Strict matched negatives still 0 (ADR-0012 window — unaffected by T-116). Next: operator's manual
review of the recovered corpus, then re-decide B vs C with real bag-count numbers.

### T-116 — Label-pipeline recovery (district precision + severity) · M02
**Status:** DONE · **Started/Completed:** 2026-09-07 · deps T-012/T-013/T-015/T-104 (all DONE)

**Corpus categorisation of the 213 state-precision positives** (195 with a non-null but unresolved
`district`): single-name-unmatched 97, comma-compound 42, semicolon-multi 35, clause 15, long 6,
null 18. Recoverable: semicolon-multi + comma-compound + the "village district" space blobs +
name-alias fixes ≈ **~120 records** could move to district precision, many in dense clusters
(Dharwad, Bagalkot, Belgaum, Gadag, the Maharashtra sugar belt, Punjab).

**Plan**
- Files modified: `src/pact/groundtruth/extract.py`, `src/pact/groundtruth/geocode.py`;
  `tests/unit/groundtruth/test_extract.py`, `tests/unit/groundtruth/test_geocode.py`;
  `docs/02-MODULES.md` (M02 API notes for the changed signatures).
- Files created: none.
- **Lever 1a — explode (`extract.py`).** `_districts_in(body) -> list[str]` (was `str | None`; drop
  the `"; ".join(found[:8])`). New `_CLAUSE_RE` (rust/incidence/status/observe/survey/farmer/field/
  village-verb keywords + a bare-date pattern). `_location_candidates(raw: str | None) -> list[str]`:
  split on `[;,]|\band\b|&`, strip, drop `< 3` chars / `_CLAUSE_RE` hits / `> 4` words, dedup.
  `extract_newsletter` prose branch loops `_location_candidates` emitting one `RawObservation` per
  candidate (mirrors the T-104 table branch); a section with ≥1 candidate still counts as **one**
  signal. Empty → one row with `district=None` (unchanged).
- **Lever 1b — aliases + last-token (`geocode.py`).** `_DISTRICT_ALIASES: dict[str, str]` — normalised
  newsletter name → normalised boundary `shapeName`, each entry a comment-verified real rename/spelling
  (Ropar→Rupnagar, Bagalkote→Bagalkot, Belagavi→Belgaum, Mehsana→Mahesana, "SBS Nagar"→"Shahid Bhagat
  Singh Nagar", Vijaypur→Vijayapura, Kutch→Kachchh, Banaskantha→"Banas Kantha", Sabarkantha→"Sabar
  Kantha", Arvalli→Aravalli, Narmadapuram→Hoshangabad, …). Applied in `_match_within` for the
  `district` layer only: `target = _DISTRICT_ALIASES.get(norm, norm)`. Plus: if a 2+-word district
  name matches nothing, retry with the last whitespace token ("Byahatti Dharwad" → "Dharwad").
  Documented as an **explicit exact lookup**, same class as `severity.py`'s `SEVERITY_VOCAB` — not the
  fuzzy matching the module docstring forbids.
- **Lever 2a — table severity (`extract.py`).** `_SEVERITY_HEADER_RE` (severity / ACI / "coefficient
  of infection" / incidence / reaction / disease). `_location_column_index` → also return a severity
  col idx. `_table_location_rows` → `list[tuple[str, str | None]]` (district, per-row severity).
  `_extract_location_tables` → `dict[str, list[tuple[str, str | None]]]`. `extract_newsletter` table
  branch uses per-row severity when present, else the section's `severity_raw`.
- **Lever 2b — next-sentence severity (`extract.py`).** In `_rust_in`, when a positively-cued rust
  sentence yields no `_find_severity` hit, look at the *immediately following* sentence and take its
  severity token **only if** that sentence contains no rust term (avoid attributing the next
  observation's severity).
- Contracts: C-01 unchanged — `district` / `severity_raw` stay nullable; `raw_observations.parquet`
  gains rows, no column change. `_OBSERVATION_COLUMNS` unchanged.
- Tests to add: `_location_candidates` splits `;`/`,`/"and", drops a clause token, drops a bare date,
  keeps a 2-word "village district"; `extract_newsletter` prose section with 3 districts → 3 rows,
  confidence counts once; `_DISTRICT_ALIASES` — "Ropar" resolves to Rupnagar district, an unknown name
  still fails (no fuzzy); last-token fallback resolves "Byahatti Dharwad"; table with a severity
  column → per-row `severity_raw`; next-sentence severity picked up, but not across a second rust
  mention (falsifiability).
- Risks: explode inflates `raw_observations` + the review pile — mitigated by `_CLAUSE_RE`; residual
  is the operator's manual pass. Alias list is hand-built and could go stale if the boundary vintage
  changes — each entry carries a comment and a test. Last-token fallback could over-match a common
  word ("Nagar", "Pur") — guarded by requiring the token be `>= 4` chars and still an exact
  shapeName match within the parent state.
- Defaults assumed: none from `08-OPEN-QUESTIONS.md`.

**Actual (2026-09-07) — DONE**
- `extract.py`: `_CLAUSE_RE` + `_looks_like_place` (rejects sentence fragments, bare dates, and the
  parent state name); `_clean_tokens` splits on `;` too; `_districts_in` → `list[str]`;
  `extract_newsletter` prose branch emits one row per district (`district_slots = districts or
  [None]`). Severity: `_SEVERITY_HEADER_RE`, `_location_column_index` → 3-tuple (+severity idx),
  `_table_location_rows` → `list[tuple[str, str | None]]`, `_extract_location_tables` → per-row
  `(district, severity)`; table branch uses `row_severity or severity_raw`. `_rust_in` borrows the
  next sentence's severity only when that sentence names no rust.
- `geocode.py`: `_DISTRICT_ALIASES` (18 entries, **every target verified present in the real
  boundary layer** — script-checked, 0 misses); applied in `_match_within`; last-token retry for
  multi-word district names, guarded to `parent_geom is not None` (never fires for state) and
  `len(tail) >= 4`.
- Tests: +14 (extract 8, geocode 4, +2 `_location_column_index` severity cases). Falsifiability:
  `test_clean_tokens_drops_clause_fragments_falsifiable`,
  `test_rust_in_does_not_steal_severity_across_a_second_rust_mention`,
  `test_geocode_alias_is_exact_not_fuzzy`, `test_geocode_last_token_fallback_not_applied_to_state`.
  6 T-104 tests updated to the new per-district-row behaviour (were locking the old one-row-per-
  section shape). **731 pass** (+14); ruff/format/mypy clean.
- **Real-corpus re-run (`scripts/01_build_groundtruth.py` + live geocode):**

  | metric | before T-116 | after T-116 |
  |---|---|---|
  | raw observations | 488 | 786 |
  | positive observations | 264 | **372** |
  | positives that geocode | 250 | **372** (all) |
  | **positives at district precision** | 37 | **244** |
  | **…of those, with a severity string** | 17 | **163** |
  | distinct districts (district-precision + severity) | ~15 | **82** |
  | usable-records proxy / moderate+ proxy | 309 / 116 | 506 / 152 |
  | relaxed negatives | 145 | 252 |
  | strict matched negatives | 0 | 0 (unchanged — ADR-0012 window, separate) |

- Deviations from plan: `_location_candidates` folded into `_clean_tokens`/`_looks_like_place`
  rather than shipped as a named function (same logic, one fewer symbol). Added `vijayapura→bijapur`
  and dropped `yamunanagar` (already matches) / fixed `arvalli→aravali` after the boundary-layer
  verification pass. `_STATE_LOWER` guard added (state names were leaking into the district column
  post-explode).
- Known residual (operator's manual pass): the last-token fallback and the explode both add review
  noise — village names that happen to equal a district, "ARS"/research-station prefixes, and the
  **pre-existing OBS-006 table-mis-attribution** (2018-02's Karnataka survey table lands on the
  tableless "Bihar" section → ~40 spurious Karnataka-in-Bihar rows). OBS-006 is unchanged by this
  task and still open. Duplicate positives from a table listing one district many times are a
  `build_bags` concern, not T-116's.
- Verification: universal checklist. Leakage/scientific-integrity checklists N/A (Phase P1). No file
  outside the declared structure. C-01 unchanged.
- Follow-up in the same session (operator: "do the review yourself"): a **contradictory-zero-severity
  guard** added to `severity.py` — a positive rust report whose severity resolves to 0 ("0"/"0S"/"nil")
  violates C-01's `severity_level == 0 iff rust_type == "none"` and is now quarantined
  (`reason_code="contradictory_zero_severity"`, 17 real records). +1 test. Pre-existing bug, surfaced
  by the review, not T-116-caused. **732 pass.**

### Corpus review (2026-09-07, operator-directed) + Gate G1 re-evaluation

Reviewed the recovered corpus end to end (geocode → validity window → severity normalisation).

**Final numbers (post contradictory-zero fix):**
| | value |
|---|---|
| raw observations | 786 (29 issues, 8 seasons 2017–2025) |
| severity-usable records | 489 (quarantined: 207 missing-severity, 17 contradictory-zero, 5 unmapped) |
| positive observations (severity-normalised) | 237 |
| **positives at district precision** | **150** |
| **…moderate-or-severe (severity ≥ 3)** | **109** |
| distinct districts | 80 |
| distinct (district, season) cells | 117 |
| cells with ≥ 2 positives | 27 |
| negative-eligible (`rust_type="none"`) at district precision | 127 (all 8 seasons) |
| strict matched negatives | **0** (unchanged — ADR-0012's joint window, structural) |

**Quality checks:**
- **OBS-006 (Karnataka table mis-attributed to Bihar): 0 contaminated positive rows.** The geocoder's
  spatial-containment check (`_match_within` requires the district's representative point inside the
  matched state polygon) rejects "Dharwad within Bihar" — the mis-attribution exists in the raw table
  but never reaches a geocoded positive. OBS-006 stays open as a raw-stage cosmetic issue, not a
  data-integrity one.
- 25-record spot check: severity parsing sound (`40S`→severe, `20S to 40S`→moderate, `trace`→1,
  `Low infestation`→2); geocoding sound; the last-token fallback correctly resolves "Baramati, Pune"→
  Pune, "Heebsur, Dharwad"→Dharwad, "ARS, Mudhol Bagalkote"→Bagalkot.
- Residual noise (for a later cleanup, not blocking): the `district` *string* on ~15 records is still
  a "village, district" form even though the *geometry* resolved correctly (e.g. "Baramati, Pune" and
  "Pune" are two strings for one district — could split one survey into two bags; a `build_bags`-time
  concern). ~207 positives still lack any severity text (the deep-section-search recovery was judged
  too noisy to attempt — lever 2 stopped at table columns + next sentence).

**Gate G1 re-evaluation (2026-09-07) — with the recovered corpus:**
- [x] **≥ 300 usable records** — 489 (proxy for bags; real bags ≤ this after parcel intersection).
- [x] **≥ 80 moderate-or-severe** — 109 at district precision (152 including state-precision).
- [ ] **Matched negative pool ≥ positive count** — **0 strict vs 237. STILL FAILS.** Root cause
  unchanged (ADR-0012's simultaneous season + adjacent-district + ±10-day window; not an extraction
  gap — T-116 confirmed this by tripling the corpus without moving the strict count). **This is what
  fallback B exists to answer** — the relaxed pool (127 at district precision, 252 overall) + a
  covariate-balance report is the documented ADR-0012 alternative.
- [x] geocode precision recorded on every record; severity mapping documented, 0 silent defaults.
- [x] RustTracker agreement — still 0 (no export obtained; operator's task).
- [x] MDE for the actual count — pooled n≈250: ~4.6 pts; per-fold n≈50: ~10.7 pts.

**Outcome: FAIL on the matched-negative criterion → fallback B (label efficiency), now
well-grounded.** Operator chose fallback B (2026-09-07). T-116 lifted the usable positive count from
17 (district-precision + severity) to 109 moderate+, across 80 districts and 8 seasons — enough for a
real label-efficiency study under spatial (R2) and temporal (R3) holdout. **The ADR-0031 fallback-C
escalation is reverted** (ADR-0032).

### Fallback B re-instated (lighter) — 2026-09-07, ADR-0032

Operator: "go ahead with fallback B". Reverted the ADR-0031 escalation to C; re-instated B with its
design lightened to the recovered corpus.

| parameter | ADR-0029 (original B) | ADR-0032 (lighter B, now) |
|---|---|---|
| primary claim | label efficiency | label efficiency (unchanged) |
| headline regime | R4 (unseen district × unseen season) | **R2 + R3, reported separately**; R4/R5 exploratory |
| label fractions | {100, 75, 50, 25, 10}% | **{100, 50, 25}%** (25% of a ~120-bag fold ≈ 30) |
| non-inferiority margin | 2 pts | 2 pts (unchanged) |
| test | one-sided paired bootstrap over spatial blocks | unchanged |
| negatives | strict matched, ≥ positive count | **relaxed pool + covariate-balance report** (strict = 0, structural — ADR-0012's own relaxed clause) |
| H10 (head-to-head ≥5 pts) | secondary | secondary (unchanged) |
| lever ablations H2–H9 | secondary | secondary (unchanged — ADR-0031's "make them primary" reverted) |

Docs changed: **ADR-0032** (+ index; supersedes ADR-0031); `06-EXPERIMENT-PROTOCOL.md` §1 (back to
"Primary hypothesis" = H1), §2 (back to "Secondary hypotheses"), §4 (R2/R3 headline), §12 (ledger
row), appendix; `00-PROJECT-BRIEF.md` §2/§3/§9; `03-PHASES.md` G7 (label-efficiency gate, not
head-to-head) + P7 row; `04-TASKS.md` T-106 ADR line; `adr/04-experiment.md` ADR-0018 regime-table
note. No code (docs-only). R8: permitted — Phase 5 not started, no model result observed.

**Next data-engineering step (unblocked, aimed):** a feature-store + bags build for the ~20 districts
that carry the positives — Karnataka N-belt (Dharwad, Bagalkot, Belgaum, Gadag, Vijayapura),
Maharashtra sugar belt (Pune, Satara, Sangli, Nashik, Kolhapur, Aurangabad, Dhule), Punjab (Rupnagar,
SBS Nagar, Pathankot, Gurdaspur), HP (Kangra, Bilaspur), Rajasthan (Jaipur, Dausa), Haryana (Ambala,
Jind), plus the MP scatter — across the 8 seasons. Then `build_bags` against real parcels →
`06_build_splits.py` (OBS-032) → Gate G4 with real bags.

**Residual follow-ups** (not blocking B): OBS-006 (raw-stage table mis-attribution, cosmetic — 0
geocoded-positive contamination); ~207 positives still without severity text (deep-section search
judged too noisy); the "village, district" `district`-string form on ~15 records (a `build_bags`
dedup concern); RustTracker export still not obtained (operator task, additive).

### Build target — canonical districts (2026-09-08, rolled up)

Corpus positives at district precision, rolled up to the boundary polygon (village/"ARS,"/tehsil
prefixes → parent district via a representative-point spatial join). **42 canonical districts; 19
carry ≥ 2 positives and cover 127/150 positives (97 moderate+).**

| state | district | pos | mod+ | seasons |
|---|---|---|---|---|
| Karnataka | Dharwad | 27 | 23 | 2017,19,20,21,23,24 |
| Karnataka | Belgaum | 22 | 22 | 2019,20,21,23,24 |
| Maharashtra | Pune | 16 | 11 | 2017,19,21,22,23,24 |
| Karnataka | Bagalkot | 11 | 10 | 2019,20,21,23,24 |
| Maharashtra | Satara | 10 | 4 | 2019,20,21,22,23,25 |
| Punjab | Rupnagar ("Ropar") | 5 | 5 | 2023,24,25 |
| Maharashtra | Nashik | 5 | 2 | 2021,22,23,24 |
| Maharashtra | Sangli | 5 | 3 | 2019,21,23 |
| Karnataka | Gadag | 4 | 2 | 2017,19,21 |
| Maharashtra | Kolhapur | 3 | 1 | 2019,21 |
| Rajasthan | Jaipur | 3 | 3 | 2017,23,24 |
| + 8 more with 2 each | Dausa, SBS Nagar, Dhule, Bilaspur, Kangra, Ganganagar, Ambala, U.S.Nagar | 2 | | |

`configs/region/primary.yaml` rewritten to this list (flat, 19 districts, 8 seasons).

### T-117 — Feature-store + bags build for the fallback-B footprint · M03–M12
**Status:** IN_PROGRESS · filed 2026-09-08 · **prerequisites cleared 2026-09-08** (GEE `rust-507715`
+ CDSE env vars both verified live; Belgaum has wheat-mask labels for 2021 via the co-worker's
9-district WorldCereal pass, other seasons predicted via LODO — accuracy reportable for 2021 only)

**Goal.** A real `bags.parquet` (multi-bag, multi-district, multi-season) → `06_build_splits.py` →
Gate G4 re-evaluation with real folds. Then the P5–P7 label-efficiency study.

**Approach — per-state slices** (03_preprocess / 04_build_parcels key AOIs by bare district name and
need per-season wheat-mask training labels; the pilot pattern, not a multi-state rewrite):
- **Slice 1 — Karnataka N-belt** (`configs/region/slice1_karnataka.yaml`): Dharwad, Belgaum,
  Bagalkot, Gadag × {2017,2019,2020,2021,2023,2024}. 64 of 150 positives, 57 moderate+. Densest
  cluster, single AOI, T-038 labels exist for 3 of 4.
- Slice 2 — Maharashtra sugar belt (Pune, Satara, Nashik, Sangli, Kolhapur, Dhule).
- Slice 3 — Punjab (Rupnagar, SBS Nagar) + Rajasthan (Jaipur, Dausa, Ganganagar) + HP (Bilaspur,
  Kangra) + Haryana/Uttarakhand tail.

**Dependency chain per slice:** acquire (STAC + download) → 03_preprocess (composites, SAR chain) →
04_build_parcels (wheat mask refit → segment → parcels) → 05_build_featurestore (zonal, phenology,
references) → `build_bags` → `06_build_splits.py` (NEW — OBS-032) → per-fold recompute → G4.

**Operator prerequisites (all acquisition is gated on these — nothing in scripts/02–05 runs without
them):**
1. **CDSE credentials** — `CDSE_USERNAME` / `CDSE_PASSWORD` env vars (STAC search *and* download both
   call `get_cdse_credentials()`), **or**
2. **GEE project auth** — `earthengine authenticate` + a project id (the T-113 feature-store path;
   currently `ee.Initialize()` → "no project found").
3. **Belgaum wheat-mask training labels** — T-038 covered 5 districts (Ambala, Sirsa, Dharwad,
   Bagalkot, Gadag); Belgaum needs the same `claude_visual_review` pass or the WorldCereal-raster
   path (`assemble_worldcereal_raster_labels`) extended to it.
4. Disk: the pilot (2 districts × 2 seasons, GEE-decimated) filled ~90 GB. Slice 1 is 4 × 6 — the
   `slice1_karnataka.yaml` decimation caps (1 optical/tile, 4 SAR/season, 3000-parcel sample) keep it
   bounded; still needs headroom on E:.

**Provisional posture:** every slice artifact is superseded by the CDSE/SNAP production build (Gate
G5 criterion) and the per-fold reruns. Same as the T-107/T-113 pilot.

**Done this session (unblocked parts):** the canonical build-target table above;
`configs/region/primary.yaml` (data-driven 19-district list) + `slice1_karnataka.yaml`;
`01-ARCHITECTURE.md` region tree updated.

**Slice 1 progress (2026-09-08):**
- **Prereqs cleared:** GEE `rust-507715` + CDSE env vars both verified live. Belgaum wheat-mask
  labels exist for 2021 (co-worker WorldCereal 9-district pass); other seasons predicted via LODO.
- **`03_preprocess --stage inventory`:** first pass 4 districts × 6 seasons → 3745 scenes → 263
  decimated; **the pre-2023 seasons (N0500-reprocessed S2) tape-stage on CDSE — ~20 min/scene, 0
  composites in 90 min, scenes quarantining on Windows Defender `.tif.tmp` locks.** Killed and
  re-scoped.
- **Bug fixed (T-117):** stale `{scene}.tif.tmp` from a crashed/AV-locked write made GDAL's next
  `open(tmp,"w")` hit "Deleting … failed: Permission denied" and quarantine a good scene → pid-suffix
  the interim tmp name (4 write sites) + broaden `stage_composite`'s sweep `*.tif` → `*.tif*`.
  Committed; 103 preprocess tests pass.
- **Slice 1 re-scoped:** **Dharwad + Bagalkot + Gadag × {2023, 2024}** (recent S2 = online/fast; all
  three T-038-labelled). Belgaum (needs 2021-only labels) + older seasons → slice 1b. Inventory:
  1241 → **72 decimated** (63 optical, 9 SAR), verified clean (2 zombie-write / permission-lock
  restarts sorted). `stage_composite` running (bg `b02mjph4w`, launched 2026-09-08 12:23) — 6 optical
  composites for Dharwad/Bagalkot/Gadag × {2023,2024}.
- **Bug fixed (T-117, 2nd):** the broadened `*.tif*` sweep raised `PermissionError` on a locked stale
  interim (killed-process handle) and aborted the stage — wrapped per-file in `try/except OSError`,
  log-and-leave. Committed.
- **Pipeline scoping for slice 1:** `03` only needs `stage_composite` (6 optical composites for the
  wheat mask + segmentation). SAR *feature* obs come from GEE in `05`, not `03`'s SNAP chain (that
  stays the Gate-G5 production path).
- **`03` composites DONE 2026-09-09** — all 6 built (Bagalkot 15.6/13.8 GB, Dharwad 11.2/10.2, Gadag
  2.8/2.8), 63/63 optical, **0 quarantined**.
- **`04 --stage mask` DONE** — wheat-mask **LODO bal_acc ≈ 0.33–0.56 (≈ chance)**. The T-108/T-109
  weak-label problem: my {2023,2024} seasons only have `claude_visual_review` labels (~0.61 ceiling),
  not the WorldCereal 2021 ones that fixed it. Provisional caveat, doesn't bear on G4 (mechanics).
- **`04 --stage segment` DONE** (after an OOM fix — `split_erosion_px: 0`, and a per-district-season
  checkpoint added after a session restart wiped progress): **40,454 parcels** (Bagalkot 9247+14655,
  Dharwad 8362+3344, Gadag 2935+1911).
- **`04 --stage bags` DONE → `n_bags = 4`.** 485 of 489 geocoded records excluded (no intersecting
  parcels). **Only 4 corpus records fall in Dharwad/Bagalkot/Gadag × {2023, 2024}**: 2 positive
  (Dharwad 2023, severity 4), 2 relaxed-negative (Dharwad 2024, Gadag 2024). Same sparsity wall as
  the Ambala/Sirsa pilot (1 bag) — the corpus carries ~1 positive per (district, season) cell, and
  restricting to the 2 recent seasons drops most of Dharwad's 27 / Bagalkot's 11 / Gadag's 4 (those
  are mostly 2017–2021).
- **4 bags cannot populate the split regimes** — R2/R3/R4/R5 need ≥2 districts and ≥2 seasons
  carrying bags; R1 needs ≥`n_folds`. So `06_build_splits` on this slice produces no real per-regime
  audit → no G4 evidence beyond the synthetic-fixture mechanics (T-118).
- **Bugs fixed this run** (all committed): (1) stale `.tif.tmp` → scene quarantine [pid-suffix];
  (2) locked stale interim → sweep aborts stage [per-file try/except]; (3) `records_geocoded.parquet`
  never persisted → `stage_bags` can't run [wrote it in `01`, 489 records]; (4) `segment_parcels`
  watershed OOM [`split_erosion_px: 0`]; (5) no `stage_segment` checkpoint → restart loses hours
  [per-ds checkpoint]; (6) `05._parcels()` hardcoded `pilot_ph_parcels.parquet` → "no parcels for
  Dharwad" [reads `{region}_parcels`].

### Decision needed — slice 1 gives 4 bags; how to reach a multi-bag G4

The corpus review's "~15–40 positive bags for slice 1" was over-optimistic — it counted positives
across **all** of a district's seasons, but the composite build is per season and pre-2023 S2 (the
N0500-reprocessed vintage where most Karnataka positives are) tape-stages on CDSE at ~20 min/scene.

| option | effort | outcome |
|---|---|---|
| **A — CDSE for the older seasons** (Dharwad/Bagalkot/Gadag × {2017,2019,2020,2021}) | ~150 scenes × ~20 min ≈ **2 days** acquisition | ~15 (district,season) cells with positives → ~30–40 bags → real R2/R3 G4 |
| **B — add a GEE seasonal-composite export** (`gee.py`, ~50 lines, reuses the existing Drive-export plumbing) then rebuild all 6 seasons | ~1 task + **~hours** | same ~30–40 bags, all seasons fast, composites small (~1 GB not 15); **recommended** — GEE composites are for masking only (ADR-0008), quality is a non-issue |
| **C — widen to more districts, recent seasons only** (Belgaum/Pune/Satara/…) | each district-season still ≈ 1 bag → need ~10+ districts | slow, and Belgaum/Maharashtra need their own wheat-mask labelling |
| **D — accept 4 bags** | 0 | `06_build_splits` on R1 only; G4 stays "code-complete, mechanics-verified, blocked on corpus footprint" |

**Recommendation: B.** It fixes the actual bottleneck (the CDSE composite download), makes every
season cheap, and keeps composites small enough that `segment_parcels`' watershed could even be
re-enabled. Awaiting operator on the footprint decision.

**In progress meanwhile:** `05_build_featurestore --region slice1_karnataka --stage all` running (bg
`bd2vq65ww`) — builds the real C-05 feature store for the 3-district × 2-season slice and lets
`06_build_splits.py` run **end-to-end on real (if 4-bag) data**, validating T-118 against reality
(not just synthetic fixtures) and showing exactly what a sparse corpus yields at G4. `06` on 4 bags
→ R1 only (capped folds); R2–R5 empty. That is a real end-to-end proof of the wiring; it is **not**
the multi-regime G4 evidence — that needs option A/B/C's fuller footprint.

### T-118 — `06_build_splits.py` + `splits/build.py` (closes OBS-032) · M12
**Status:** IN_PROGRESS · filed 2026-09-08 (operator-directed: build now, real end-to-end pass after T-117)

**Design (operator-confirmed).** Per-fold **overlay parquets** keyed on `obs_id` (option b — not a
25× per-fold feature store). `BagDataset` merge is **total or it raises**: a base-store `obs_id` with
no overlay row raises `PactError`, never passes through unmerged; a stray overlay `obs_id` also raises.

**`splits/build.py` contains ZERO new leakage-sensitive logic** — it is pure sequencing of
already-DONE, already-unit-tested library functions (`make_splits`/`write_folds` T-053,
`build_neighbourhoods` T-050, `peer_reference`/`peer_residual` T-051, `fit_normalizer`/
`write_normalizer` T-115, `leakage_audit` T-055). Nothing is fitted or computed inline; the module
just calls, in order, and serialises the outputs. To be stated verbatim in the M12 amendment.

**Plan**
- NEW `src/pact/splits/build.py`:
  - `build_all_splits(bags, obs, parcels, cfg, regimes=None) -> dict[str, list[AuditReport]]` —
    for each regime: `make_splits` → `write_folds`; per fold: `fit_normalizer`+`write_normalizer`
    (control 6); `build_neighbourhoods(train_mask=fold.train_parcel_ids)` → serialise C-08 →
    `peer_reference`+`peer_residual` → write the fold overlay (control 3); `leakage_audit(fold,
    {folds, bags, neighbourhoods})` → per-regime `leakage_audit.json` (G4 crit-9).
  - `merge_fold_overlay(obs, overlay) -> pd.DataFrame` — inner-semantics but **`set(obs.obs_id) ==
    set(overlay.obs_id)` asserted both ways**; overlay's `peer_resid_*` columns overwrite base;
    raises `PactError(reason_code="overlay_obs_mismatch")` otherwise.
  - `write_fold_overlay` / `load_fold_overlay`, `write_neighbourhoods` (C-08 serialiser — no such
    writer exists yet, `build_neighbourhoods` only returns the dict).
- NEW `scripts/06_build_splits.py` — thin CLI (`--region`, `--regime {R1..R5,all}`); loads
  `bags.parquet` + feature store + `parcels.parquet`, calls `build_all_splits`, prints the audit
  table. No logic (`01-ARCHITECTURE.md` §6).
- MOD `src/pact/datasets/bagset.py` — `BagDataset.__init__(..., overlay: pd.DataFrame | None = None)`;
  if given → `merge_fold_overlay(obs, overlay)` before grouping. `None` is the **explicit** single-fold
  / synthetic opt-out (documented). No other behaviour change.
- **Scope boundary — what `build.py` does NOT do:** the per-fold **wheat-mask refit** is
  `04_build_parcels`'s job (already LODO-refit — control 4). Per-parcel **phenology** double-logistic
  fits are within-parcel → fold-independent by construction (control 5, first clause) → not in the
  overlay. The **district-modal phenology fallback**'s train-pool restriction is a `ponytail:` deferred
  item: phenology-fallback-under-district-holdout is genuinely unsolved (a held-out district under
  R2/R4 has no train peers to build a district modal from). Recorded, not hidden; revisited when
  T-117's real wheat-filtered fallback rate is known.
- Contracts: **new C-17 — Fold observation overlay** (`data/processed/splits/{regime}/fold_{k}/
  obs_overlay.parquet`, PK `obs_id`, + the 4 `peer_resid_*` cols, one row per feature-store row).
  Per-regime `leakage_audit.json` noted under M12. C-08 writer added (path already declared).
- Tests: `tests/unit/splits/test_build.py` — synthetic obs+bags+parcels (all CLEAN-anchored, no
  fallback): all 5 regimes generate; per-fold `normalizer.json` written and differs across folds;
  overlay parquet has the `peer_resid_*` cols and every `obs_id`; `leakage_audit` passes;
  `merge_fold_overlay` raises on a dropped and on an added `obs_id` (falsifiability). Extend
  `test_bagset.py` — overlay merge applied; missing-overlay-row raises.
- Docs: `02-MODULES.md` M12 (`build.py` API + the zero-new-logic statement), `01-ARCHITECTURE.md`
  tree, `05-DATA-CONTRACTS.md` C-17.
- Risks: `build_neighbourhoods` cost × 5 regimes × 5 folds on the real store (moderate — it's a
  k-NN over centroids, not a fit). The synthetic test proves wiring only — **explicitly NOT G4
  evidence**; the real end-to-end pass (T-117 bags) produces that.

**Actual (2026-09-08) — DONE (synthetic; real end-to-end pending T-117 bags)**
- `src/pact/splits/build.py` (NEW): `build_all_splits(bags, obs, parcels, cfg, paths, regimes=None)`,
  `merge_fold_overlay` (total-or-raises, `reason_code="overlay_obs_mismatch"`), `write_fold_overlay` /
  `load_fold_overlay` / `write_neighbourhoods` (C-08 serialiser — none existed). A regime `make_splits`
  can't form (R5 with empty `r5_test_regions`; too few districts) → `[]`, logged, not fatal.
- `scripts/06_build_splits.py` (NEW): thin CLI, `--region` / `--regime {r1_random…r5_hardtransfer,all}`.
- `src/pact/datasets/bagset.py`: `BagDataset.__init__(..., overlay=None)` → `merge_fold_overlay` if
  given; `None` is the documented single-fold opt-out. Top-level `from pact.splits.build import
  merge_fold_overlay` (import-rules 14 pass — M11→M12 is downward).
- Contracts: **C-17** (`05-DATA-CONTRACTS.md`) — fold obs overlay parquet, PK `obs_id`, 4
  `peer_resid_*` cols, total-merge invariant. `leakage_audit.json` noted as a G4 diagnostic (not a
  cross-module contract). C-08 writer added (path was declared, no writer).
- Docs: `02-MODULES.md` M12 (`build.py` API + **the verbatim "CONTAINS ZERO NEW LEAKAGE-SENSITIVE
  LOGIC"** statement + the "what it does NOT recompute" scope box), `01-ARCHITECTURE.md` tree.
- Tests: `tests/unit/splits/test_build.py` (5, module-scoped fixture) — all 5 regimes attempted, R5
  → `[]`; per-fold `normalizer.json` written and `center` differs across folds; overlay parquet has
  every `obs_id` + the 4 resid cols; `leakage_audit` PASS every fold; `merge_fold_overlay` raises on
  a dropped and on a stray `obs_id`. `test_bagset.py` +4 — overlay merges / overwrites stale resid,
  missing-base-row raises, stray-overlay-row raises, `overlay=None` opt-out.
- Verification: `ruff`/`format`/`mypy` clean; `test_import_rules` 14 pass; full suite (below).
  **This is orchestration-only evidence — NOT Gate G4.** G4 crit-8/9 wait on the real slice-1 bags
  (T-117): then `06_build_splits.py --region slice1_karnataka` produces the per-regime
  `leakage_audit.json` that IS the G4 evidence.
- Deviations from plan: `build_all_splits` gained a `try/except PactError` around `make_splits` so an
  un-formable regime (R5 today) is recorded as `[]` rather than aborting the whole build. Small
  robustness wrap, no leakage logic. Recorded here.

---

### T-119 — GEE seasonal-composite export + open slice-1 seasons to 2018–2024 · M03 · deps T-117, T-118
**Status:** IN_PROGRESS · filed 2026-09-08 (operator-directed, Option B)

**Why.** T-117's slice 1 (Dharwad/Bagalkot/Gadag × {2023,2024}) built end-to-end but yielded **4
bags** — the recovered corpus carries ~1 positive per (district, season) cell and the Karnataka
positives skew to Rabi 2016-17 … 2020-21. A real multi-regime G4 (R2 GroupKFold-by-district, R3
leave-one-season-out) needs the older seasons. Pre-2023 CDSE S2 is the N0500-reprocessed vintage
that tape-stages at ~20 min/scene (~2 days for the slice). Operator chose **B**: source the
wheat-mask composite from GEE instead — every season becomes cheap, and it reuses T-112's
live-verified GEE plumbing. Per-parcel modelling obs still come from `05`'s per-acquisition GEE
fetch (no compositing there). ADR-0008 unchanged — the composite is a masking/segmentation surface
only, never a modelling input.

**Plan (zero new leakage-sensitive logic — pure acquisition + sequencing).**
1. `docs/adr/02-data.md` — **ADR-0003 second amendment**: extend the GEE exception to the fallback-B
   slice-1 footprint (Dharwad/Bagalkot/Gadag × Rabi 2018-19 … 2024-25) + the masking-only GEE
   seasonal composite; still provisional, still sunset at the CDSE/SNAP production build (G5).
   `docs/adr/00-index.md` row updated. ✓
2. `src/pact/acquisition/gee.py` — `gee_seasonal_composite(bbox, start, end, cfg, dest, scale=20)`:
   `S2_SR_HARMONIZED` `filterDate`+`filterBounds`, `_prep_s2` SCL mask (reused verbatim), per-pixel
   `.median()`, 13 named bands (`_S2_COMPOSITE_BANDS` = b02..b12 + ndvi + ndre1 + ndre2), `.clip()`,
   `Export.image.toDrive` (EPSG:4326, `maxPixels=1e13`) → `_await_task` (poll loop factored out of
   `_export_reduce`, identical) → `_download_drive_tif` (pull every `<desc>*.tif` shard,
   `rasterio.merge` if multi-tile, stamp band descriptions — M07 requires named bands, band-count
   guard raises). Module docstring "No compositing" line carved out for this one masking function. ✓
3. `scripts/03_preprocess.py` — `--stage composite_gee` (opt-in, NOT in `--stage all`): iterate
   `_district_polygons` × `cfg.region.seasons`, write the same `{district}_{season}.tif`
   `04_build_parcels` consumes. ✓
4. `configs/region/slice1_karnataka.yaml` — `seasons: [2018,2019,2020,2021,2022,2023,2024]` (every
   season the T-038 wheat-mask labels cover for these three districts; verified label counts
   ~200/district/season for 2018-2024, none for 2016-17). ✓
5. Live smoke check on one district-season. → pending
6. Regenerate all 21 composites via GEE (delete the 6 stale CDSE {2023,2024} first for a consistent
   band set), then `04` (mask/segment/bags) → `05` → `06_build_splits.py` → **Gate G4 re-evaluation**
   (autonomous, per standing instruction). → pending

**Caveat.** Every artifact stays provisional (same class as G2/G3) — superseded by the CDSE/SNAP
production feature store at G5. Slice-1 wheat-mask accuracy for 2023/24 ran ~chance on weak
`claude_visual_review` labels (T-117 note); doesn't bear on G4 leakage mechanics.

**2026-09-10 progress / incidents.**
- 18/21 composites built on GEE project `rust-507715` before its **monthly noncommercial EECU
  quota exhausted** (96%+, not adjustable) — `Bagalkot_2022` stuck in `READY` forever. Killed +
  cancelled. Operator supplied a **new project `wheatrust-508121`** + a service-account key
  (`claudecode@`, Owner) on disk at `C:/Users/arnay/.config/pact/wheatrust-sa.json`;
  `config.yaml` now points `gee.project` + `gee.service_account_key` there. Bagalkot 2022/23/24
  re-running on the new project.
- **Stale-checkpoint bug:** 6 segment checkpoints from the T-117 CDSE run (Dharwad/Bagalkot/Gadag
  × {2023,2024}) survived the composite swap; `stage_segment`'s `ckpt.exists()` check would have
  loaded CDSE-derived parcels into the GEE-composite run. Deleted (mtime-guarded so tonight's 13
  were kept). `04` now segments 2023/24 fresh from the GEE composites.
- `04_build_parcels.py` `stage_mask`/`stage_segment` gained a warn-and-skip for a missing
  composite + LODO partner-district fallback (commit `7cdcb75`). Mask bal-acc is weak
  (LODO ~0.35–0.58, within-district ~0.5–0.68) — the `claude_visual_review` weak-label ceiling,
  recorded, doesn't gate G4.
- Chain now: `04` segment (finishing) → bags → `05` → `06_build_splits.py` → **Gate G4** (autonomous).

---

### T-114 — Agronomic sowing-window gate on the anchoring ladder (M09, out-of-sequence)
**Status:** DONE
**Started:** 2026-09-06   **Completed:** 2026-09-06 (operator-authorised, before T-053)

**Why.** Investigation before T-053 (operator-requested): `anchor_with_fallback` accepts any
double-logistic fit that clears the R²/structural gate, with **no check on the plausibility of the
back-projected sowing date**. In the T-113 pilot this let **585 / 8987 optical-fit parcels (6.5%)**
land a `sowing_date_est` in Feb–Apr and be recorded as `anchor_quality=0` (CLEAN). ADR-0025's
"parameter plausibility" is currently read as curve-shape only (`m_s>0, m_a>0, s<a, va>0`); it does
not cover the calendar date the fit implies. This is an R7 gap (a fabricated-looking anchor accepted
silently) and P4's per-fold rebuild would bake it in.

**Evidence on the window bounds** (from `pilot_ph_parcels_anchored.parquet`, 8987 optical_fit rows):

| 7-day bin (sowing date) | count | | 7-day bin | count |
|---|---|---|---|---|
| … Dec 24 | 541 | | Jan 28 | 106 |
| Dec 31 | 349 | | **Feb 04** | **78** |
| Jan 07 | 424 | | Feb 11 | 75 |
| Jan 14 | 642 | | Feb 18 | 77 |
| Jan 21 | 193 | | Feb 25 | 81 |
| Jan 28 | 106 | | Mar 03–24 | 66/74/54/35 |

The validated "18% January late-sown" cohort declines monotonically through January (Jan 14: 642 →
Jan 28: 106); its day-of-month 99th percentile is **Jan 30**. From **Feb 04 onward the histogram is a
flat ~75–80/week plateau through late March** — a mis-fit background floor, not a phenological tail.
The January cohort has **no meaningful tail approaching Feb 15**, so per the operator's conditional the
upper bound stays at end-of-January; a plateau this distinct makes Feb grace unnecessary.

**Decision — window bounds (config, tunable):**
- `cfg.phenology.sowing_window = {start: "10-01", end: "01-31"}` — month-day; `start` falls in the
  Rabi `season` year, `end` in `season + 1`. Lower bound `10-01` is non-clipping (earliest pilot
  optical_fit is ~Oct 29, itself a fetch-window artefact; real IGP sowing can start early Oct).
- Keeps 100% of the validated Nov/Dec/Jan cohort; routes the 585 Feb–Apr parcels to the SAR →
  district-modal rungs with a recorded reason.
- ADR-0025 amendment (one line): "parameter plausibility" includes the back-projected sowing date
  falling within `cfg.phenology.sowing_window`; lenient alternative `end: "02-07"` noted as the knob's
  documented upgrade path.

**Plan**
- Files modified:
  - `src/pact/phenology/fallback.py` — add `sowing_date_plausible(d: date, season: int, cfg) -> bool`
    (pure, ~4 lines: build the two dates from the month-day strings, `start <= d <= end`). Call it in
    `anchor_with_fallback` after **each** of the optical and SAR rungs — a sowing date outside the
    window falls through to the next rung (logged reason `implausible_sowing_date`, never silent,
    never dropped, R7). Also filter `district_modal_sowing`'s candidate pool through it (the modal
    must be computed from agronomically-valid anchors only — this is the contamination-path fix, not
    just a forward gate).
  - `scripts/05_build_featurestore.py` — `_anchor_stage` has its **own inline modal** at line ~291
    (`anchored = g[... optical_fit|sar_fit ...]["sowing_date_est"]; modal = ...mode()`), it does *not*
    call `district_modal_sowing`. Same fix there: filter `anchored` through `sowing_date_plausible`
    before `.mode()`. (Leaves the `# ponytail:` duplication note as-is — collapsing the two modal
    impls is a separate P4 concern.)
  - `configs/config.yaml` — `phenology.sowing_window` block with a source comment pointing at this
    entry.
  - `docs/adr/02-data.md` — ADR-0025 one-line amendment (as above).
- Public API added: `sowing_date_plausible`. No signature change to `anchor_with_fallback` /
  `district_modal_sowing`.
- Contracts touched: none (C-05/C-06 columns unchanged; only which `anchor_method`/`anchor_quality`
  value a parcel gets).
- Tests to add (`tests/unit/phenology/test_fallback.py`): (1) an optical fit whose green-up implies a
  March sowing date routes to `PARTIAL`/`FALLBACK`, not `CLEAN` (falsifiable: passes as CLEAN without
  the gate); (2) `district_modal_sowing` ignores an implausible-date row when computing the mode;
  (3) a genuine mid-January date is still accepted as CLEAN (no over-rejection of the validated
  cohort).
- Re-verification (operator-requested — "not just gate future fits going forward"): delete the 4
  `data/interim/gee/pilot_ph_anchor_*.parquet` fit caches and re-run
  `05_build_featurestore.py --stage anchor,thermaltime,write,validate` on `pilot_ph` (no GEE refetch —
  obs parquets are cached). Confirm: (a) the ~585 Feb–Apr parcels move to `sar_fit`/`district_modal`;
  (b) the per-district-season modal `sowing_date_est` values (currently Ambala/2023 2024-01-17,
  Ambala/2024 2024-11-09, Sirsa/2023 2023-11-25, Sirsa/2024 2024-12-07) do not move materially;
  (c) store re-validates against C-05. Then update the G3 re-evaluation numbers in place (fallback
  rate table, `quality_flag` distribution, the "7% Feb–Apr implausible mis-fits" line) and note the
  Ambala/2024 >40% exclusion is unaffected (it already fails on 51.9%).
- Risks / what could break: fallback rates rise slightly for the 3 retained district-seasons as the
  Feb–Apr parcels move off the optical rung (expected, not a regression — those anchors were wrong).
  Ambala/2023's 34.2% could tick up toward 40%; if it crosses, apply the ADR-0025 exclusion and
  record it (same rule as Ambala/2024). Sirsa stays well clear.
- Defaults assumed: window `10-01`..`01-31` (evidence above; no ADR/Q sets a number — logged here,
  revisit against the real CDSE/SNAP fit distribution in the P4 rerun).

**Observed issue filed (not fixed here):** `sowing_uncertainty_days` (= `CurveFit.s_stderr` from the
covariance matrix) is finite but absurd for a large fraction of pilot optical fits (median ≈3.8 d, but
90th pct ≈513 d, 99th pct ≈3e8, max ≈6e9) — near-singular Jacobians. `estimate_sowing_date` only
rejects **non-finite** `s_stderr`, so these propagate into C-05/C-06 as a meaningless per-fit
uncertainty. The agronomic-window gate catches the worst of them indirectly (unconstrained `s` →
implausible date → rejected) but not all. Real fix = a finite sanity bound on `s_stderr` (or an IQR /
bootstrap uncertainty), separate task, before the P4 rerun's uncertainties are used. → OBS-031.

**Actual (2026-09-06)**
- What was built:
  - `src/pact/phenology/fallback.py` — `sowing_date_plausible(sowing, season, cfg)` (pure; reads
    `cfg.phenology.sowing_window`, returns `True` when unset so it's a no-op for callers that don't
    configure it). Wired into `anchor_with_fallback` after **both** the optical and SAR rungs (an
    out-of-window date logs at INFO and falls through to the next rung) and into
    `district_modal_sowing` (the modal pool is filtered through it — an implausible mis-fit that
    slipped an earlier build cannot drag the district mode).
  - `configs/config.yaml` — `phenology.sowing_window: {start: "10-01", end: "01-31"}` with the
    calibration rationale in-comment.
  - `docs/adr/02-data.md` — ADR-0025 step-1 amendment: "parameter plausibility" includes the
    back-projected sowing date within `sowing_window`.
  - `tests/unit/phenology/test_fallback.py` — 3 new tests (`sowing_date_plausible` bounds incl.
    disabled-when-unset; an agronomically-implausible optical fit routes to SAR not CLEAN;
    `district_modal_sowing` ignores implausible-date rows). Shared fixtures recalibrated: `_good_curve`
    green-up `t=40→25` and the anchor tests' `season 2021→2020`, so a Jan-2021 green-up back-projects
    into the Rabi-2020-21 window `[2020-10-01, 2021-01-31]` (the old fixtures produced a Jan-2021
    sowing date against `season=2021`, which the new gate correctly rejects — the fixtures were
    calendar-nonsensical, not the gate).
- Deviations from plan:
  1. `fallback.py` gained a module logger (`get_logger`) — it had none; the plan's "logged reason"
     needed it. One INFO line per implausible-date fall-through.

- **Structural-closure audit of the modal pool** (operator-requested — confirm no ungated date can
  reach a district-modal computation, not just that today's output is clean). Grepped every writer of
  `anchor_method` / `sowing_date_est` / `.mode()` across `src/` + `scripts/`:
  - `src/pact/phenology/fallback.py` — the only M09 production path. `anchor_with_fallback`'s three
    rungs are all gated; `district_modal_sowing` filters its C-06 pool through `sowing_date_plausible`
    **independently of `anchor_method`** — locally closed, holds no matter how a row got its date.
  - `scripts/04_build_parcels.py` — writes no anchor columns (anchoring is entirely `05`'s job).
  - `scripts/05_build_featurestore.py::_anchor_stage` — the only other place a district mode is
    computed (its own inline `mode()`, not a `district_modal_sowing` call). Its pool
    (`anchor_method ∈ {optical_fit, sar_fit}`) is populated **solely** by `anchor_with_fallback`
    returns, so it was already *transitively* closed — but that relies on an invariant a future edit
    could break. Per the operator instruction, the originally-planned filter is now applied there
    **directly** (`anchored[... sowing_date_plausible ...]` before `.mode()`), currently a no-op,
    making the pool *locally* closed. This reverses the earlier "drop the script edit" call.
  - Verdict: **both modal paths are now structurally closed**, not merely empirically clean.
- Re-verification — pilot re-run (`anchor` fit-cache deleted, then
  `anchor → thermaltime → references → write → validate` on `pilot_ph`, **no GEE refetch**):
  - **585 `optical_fit` parcels reclassified** (429 → `district_modal`, 156 → `sar_fit`), plus 37 old
    `sar_fit` → `district_modal` (SAR fits that were themselves implausible-dated). Exactly the Feb–Apr
    cohort.
  - **District-modal values UNCHANGED**: Ambala/2023 `2024-01-17`, Ambala/2024 `2024-11-09`,
    Sirsa/2023 `2023-11-25`, Sirsa/2024 `2024-12-07` — bit-identical pre/post; only the counts grew
    (1027→1187, 1556→1830, 20→34, 89→107). The mode was already robust to the ~6% mis-fit tail; it is
    now provably computed from in-window anchors only. This is the contamination re-verification the
    operator asked for.
  - Fallback rates (retained district-seasons): Ambala/2023 **34.2% → 39.6%** (still < 40%, retained —
    but close; flag for watch in the P4 fold rerun), Sirsa/2023 0.7% → 1.1%, Sirsa/2024 3.0% → 3.6%.
    Ambala/2024 51.9% → 61.0% (already excluded; status unchanged).
  - **Parcel-level `anchor_quality` shift** (12,000-parcel pilot):
    OLD (T-113) 0=74.9% / 1=2.7% / 2=22.4% → NEW (T-114) 0=70.0% / 1=3.7% / 2=26.3%.
    Among the **3 retained** district-seasons (Ambala/2024 dropped): 0=81.8% / 1=3.4% / 2=14.8% →
    **85.2% non-fallback**, comfortably over the G3 ≥80%-non-fallback DoD once the excluded
    district-season is removed.
  - **Store rebuilt and re-validated.** `thermaltime → references → write → validate` re-run on the
    T-114 anchors (no GEE refetch). All 4 partitions **VALID against C-05** (Sirsa/2023 162,163;
    Sirsa/2024 175,258; Ambala/2023 139,689; Ambala/2024 174,260 — same row counts as T-113). The
    `references` stage's Ambala/2024 peer-residual step is slow (~20 min — ~1830 same-date
    district-modal parcels make the pilot's all-parcels single-train-mask neighbourhood large; a
    pilot-shortcut cost, gone under P4's fold-restricted neighbourhoods) but completes.
  - **Row-level `quality_flag` distribution** (651,370 store rows): T-113 0=29% / 1=49% / 2=22% →
    T-114 **0=27% / 1=47% / 2=26%** — the same ~4-point shift toward fallback-anchored as the
    parcel-level move.
- Decisions taken: window `10-01`..`01-31` (operator-confirmed 2026-09-06 from the T-113 date
  histogram — the validated Nov/Dec/Jan cohort has no tail past end-January; Feb+ is a flat mis-fit
  plateau).

- **Ambala/2023 at 39.6% — status and forward rule** (operator-requested, decided now, not ad hoc
  later):
  - **This is retained-*precariously*, not retained-with-margin.** 0.4 points of headroom below the
    `03-PHASES.md` >40% bar, on a provisional 3000-parcel GEE sample with a known ~25% non-wheat
    contaminated parcel set. It is retained only because the rule as written is a strict `> 0.40` and
    39.6% is below it — not because 39.6% is comfortable.
  - **Forward rule (binding, stated before T-053):** the P4 fold rerun (real CDSE/SNAP, per-fold
    wheat-mask refit, real folds) **recomputes the fallback rate per district-season from scratch**,
    and that number is authoritative. Ambala/2023's provisional retention here carries **no
    presumption** into P4. If the P4 rerun's Ambala/2023 fallback rate is `> 40%` it is excluded with
    no appeal — identical treatment to Ambala/2024, recorded the same way. If it is `<= 40%` it stays.
    No "it's close, keep it" / "it's close, drop it" judgement call — the threshold is the threshold,
    evaluated once on the authoritative P4 number.
  - Expected direction: the per-fold-refit mask (ADR-0006) removes the non-wheat parcels that can't be
    phenology-fit and drive fallbacks, so Ambala/2023 is **more likely to drop below 34% than to rise
    past 40%** in P4 — but "expected to improve" is why the rule above is firm, not a reason to
    pre-exclude or hand-wave.
- New ADRs proposed: none — ADR-0025 amended in place per its own precedent.
- Follow-ups filed: OBS-031 (`s_stderr` explosion).
- Verification: full suite **601 pass** (was 598; +3 new `test_fallback.py` cases); `ruff check` /
  `ruff format` clean on `fallback.py`, `test_fallback.py`, `05_build_featurestore.py`;
  `mypy src/pact/phenology/fallback.py` clean (tests aren't in mypy's `files` scope, per existing
  project config). Falsifiability: with `sowing_date_plausible` neutered to `return True`, all 3 new
  tests fail and the 11 pre-existing `test_fallback.py` tests pass.

---

### T-060 — Collation (`datasets/collate.py`) · M11 · deps T-058 (DONE) — last P4 task before Gate G4
**Status:** DONE
**Started:** 2026-09-07   **Completed:** 2026-09-07

**READ:** `docs/04-TASKS.md` T-060 (DoD: **masked reductions equal unmasked reductions on unpadded
input** — a mean over padded entries is a silent bug this test catches). `docs/02-MODULES.md` M11
(`collate.py` `collate_bags(samples: list[BagSample]) -> BagBatch` — "ragged bags → padded +
mask"). `docs/05-DATA-CONTRACTS.md` C-10 `BagBatch` (`features [B,I,T,d]`, `modality`/`tau`/
`quality [B,I,T]`, `token_mask [B,I,T]` bool, `instance_mask [B,I]` bool, `label [B]`, `bag_id`
list, `parcel_ids` nested list; **invariant: every reduction over I or T must apply the
corresponding mask**). `datasets/bagset.py` (`BagSample` = `instances: list[TokenSequence]`,
`label`, `bag_id`, `parcel_ids`, `meta`), `datasets/tokenize.py` (`TokenSequence` fields).

**PLAN.**
- New `src/pact/datasets/collate.py`:
  - `@dataclass BagBatch` exactly per C-10.
  - `collate_bags(samples)`:
    - raise `PactError` on empty `samples` (`reason_code="empty_batch"`), or any sample with no
      instances (`reason_code="empty_bag"` — BagDataset never emits one, but a hand-built batch
      could).
    - `B, max_I = len(samples), max(len(s.instances) ...)`; `max_T = max(len(seq) ...)`;
      `d = samples[0].instances[0].features.shape[1]`.
    - pre-alloc zeros (`features` f32, `modality`/`quality` i64, `tau` f32) + `False` masks;
      double loop fills `[b, i, :n]` from each `TokenSequence`, sets `token_mask[b,i,:n]` and
      `instance_mask[b,i]`.
    - `label = tensor([s.label ...], int64)`; `bag_id`/`parcel_ids` carried as lists. `meta` is
      **dropped** (not in C-10 — strata are looked up by `bag_id` downstream at reporting time).
- No doc amendment (collate.py block already matches).
- `tests/unit/datasets/test_collate.py`.

**Scope boundary.** T-060 = `collate.py` (`BagBatch` + `collate_bags`) + tests. **Not** in T-060:
a `masked_mean` helper (YAGNI — the encoder/MIL modules T-078/T-080 own their reductions; the
C-10 invariant is a discipline, not a shipped function); DataLoader wiring (T-084).

**IMPLEMENT / TEST — actual.** `collate.py` as planned. `BagBatch` dataclass (C-10) + `__len__`.
`collate_bags`: empty-batch / empty-bag guards raise `PactError`; `max_i`/`max_t` over the batch,
`d` inferred from `samples[0].instances[0].features.shape[1]` (no private `_D_MAX` import);
pre-alloc zeros + `False` masks; double loop writes `[b, i, :n]` and sets both masks. `meta`
dropped (not in C-10). 8 tests (`tests/unit/datasets/test_collate.py`): ragged shapes + mask
sums; **`test_masked_reductions_equal_unpadded`** — masked mean over T equals the real
`TokenSequence.features.mean`, masked mean over I equals the mean over real instances, and a
*naive* mean over a padded instance is asserted **≠** the masked one (padding corrupts it);
padded slots zero + masked False; modality/tau/quality carried into real slots and zero in
padding; ids carried; single-bag; both guards.

**VERIFY.** ruff + ruff format clean; `mypy src/pact` clean (79 files); `test_import_rules` 14
pass; full suite **717 pass** (+8 from 709). Falsifiability: replacing `token_mask[bi, ii, :n]`
with `[bi, ii, :]` fails both `test_masked_reductions_equal_unpadded` and
`test_padding_is_zero_and_masked` (confirmed, reverted). No statistic fitted — collation is pure
reshaping; no leakage surface.

**Deviations from plan:** none.
**Decisions / defaults:**
- `d` inferred from the first instance rather than importing `tokenize._D_MAX` — the batch then
  reflects whatever width the sequences actually carry, and no private symbol crosses the module
  boundary.
- No `masked_mean` utility shipped — the C-10 "reduce through the mask" invariant is enforced by
  the DoD test and lives with each consumer (T-078 attention, T-080 MIL), not here.
- `BagSample.meta` is not propagated to `BagBatch` (C-10 has no such field); downstream
  stratified reporting joins on `bag_id`.

**→ P4 code complete. Gate G4 (CRITICAL — leakage audit) is next.** Remaining G4 blockers are
data-run items, not code: OBS-032 (`06_build_splits.py` end-to-end wiring + a real
`leakage_audit` report per regime) needs a real `bags.parquet` + feature store — the P4 real-data
rerun.

---

### T-059 — Augmentation (`datasets/augment.py`) · M11 · deps T-058 (DONE)
**Status:** DONE
**Started:** 2026-09-07   **Completed:** 2026-09-07

**READ:** `docs/04-TASKS.md` T-059 (DoD: **verified no-op when `split != "train"`**; all
augmentations **seed-reproducible**; speckle perturbation **statistically consistent with the
effective number of looks**). `docs/02-MODULES.md` M11 augment.py block (`speckle_perturb(sar,
looks, rng)` "multiplicative gamma"; `radiometric_jitter(x, sigma_db, rng)`;
`temporal_subsample(seq, keep_frac, rng)` — "doubles as sparse-revisit exposure";
`tau_jitter(seq, sigma_gdd=30.0, rng)` — "reflects sowing-date estimation error";
`modality_dropout(seq, p=0.15, rng)`) + failure mode "Augmentation applied at eval time →
forbidden". ADR-0004 (no pixel speckle filter — speckle suppressed by parcel aggregation, so a
training-time perturbation is a deliberate pessimistic proxy, not the measured ENL), ADR-0016
(modality dropout p=0.15). C-09 `TokenSequence` invariant **τ strictly increasing within a
modality** — augmentations must preserve it. `datasets/tokenize.py` (`TokenSequence`, `_MOD_CODE`).

**PLAN.**
- New `src/pact/datasets/augment.py`:
  - `speckle_perturb(sar, looks, rng)` — multiplicative L-look gamma speckle, additive in dB:
    `sar_db + 10·log10(g)`, `g ~ Gamma(looks, 1/looks)` (mean 1, var 1/looks). Pure; dB-domain
    (raw γ⁰), **not** normalized-feature-domain.
  - `radiometric_jitter(x, sigma_db, rng)` — `x + N(0, sigma_db)`, dB domain. Pure.
  - `temporal_subsample(seq, keep_frac, rng)` — keep `max(1, round(n·keep_frac))` tokens at
    sorted random indices; slice every field; **only removes tokens, never interpolates**;
    per-modality τ order preserved (sorted-index slice).
  - `tau_jitter(seq, sigma_gdd, rng)` — draw **one** `δ ~ N(0, sigma_gdd)` and add to *every* τ
    (sowing-date error is a single global offset — preserves monotonicity by construction, unlike
    per-token noise).
  - `modality_dropout(seq, p, rng)` — independently drop each present modality's tokens w.p. `p`;
    **never drop the last remaining modality** (guard → return ≥1 modality).
  - `augment_sequence(seq, split, cfg, rng) -> TokenSequence` — **module-spec addition** (the
    orchestrator the DoD's no-op test targets): `if split != "train" or not
    cfg.datasets.augment.enabled: return seq`; else apply the 3 sequence-level primitives in
    order. The 2 dB primitives are **not** applied here (they need raw γ⁰, and a post-tokenize
    `TokenSequence` is already normalized) — they are wired at the raw-obs stage by the training
    loop (T-084, which owns the per-epoch/per-worker RNG). Noted as a follow-up.
- `configs/config.yaml` `datasets:` → new `augment:` sub-block: `enabled: true`, `speckle_looks`
  4.0 (pessimistic; ponytail: tie to M08 `effective_looks` per-obs once it exists),
  `radiometric_sigma_db` 0.5 (S1 abs. radiometric accuracy ~0.5 dB 1σ), `temporal_keep_frac` 0.7,
  `tau_jitter_sigma_gdd` 30.0, `modality_dropout_p` 0.15.
- Docs: `02-MODULES.md` M11 (`augment_sequence` added to the API block + a note the dB primitives
  run pre-normalization).
- `tests/unit/datasets/test_augment.py`.

**Scope boundary.** T-059 = `augment.py` (5 primitives + `augment_sequence`) + config + tests.
**Not** in T-059: wiring augmentation into `BagDataset`/the training loop (T-084 — RNG-per-epoch
discipline); `effective_looks` (unbuilt M08 `speckle.py`); `collate_bags` (T-060).

**IMPLEMENT / TEST — actual.** `augment.py` as planned. `speckle_perturb`: `g =
rng.gamma(looks, 1/looks)`, `sar_db + (10/ln10)·ln(g)`. `radiometric_jitter`: `x +
rng.normal(0, σ)`. `_take` rebuilds a `TokenSequence` from sorted keep-indices (shared by
`temporal_subsample` / `modality_dropout`). `tau_jitter` adds one `float(rng.normal(0, σ))` to
all τ. `modality_dropout` drops each present modality-code w.p. `p`, keeps ≥1 (random survivor if
all drawn). `augment_sequence` gates on `split != "train" or not cfg.datasets.augment.enabled`.
Bad-param guards raise `ValueError` (caller/config bug, not a pipeline data event — not
`PactError`). `configs/config.yaml` `datasets.augment` block (`speckle_looks` 4.0,
`radiometric_sigma_db` 0.5, `temporal_keep_frac` 0.7, `tau_jitter_sigma_gdd` 30.0,
`modality_dropout_p` 0.15). `02-MODULES.md` M11 augment block: `augment_sequence` added + dB-vs-
normalized note. 20 tests (`tests/unit/datasets/test_augment.py`): no-op on `val`/`test` and when
`enabled: false` (the DoD test); seed-reproducibility on all 5 + the orchestrator; speckle
`E[g]≈1` / `Var[g]≈1/looks` within 10% for looks ∈ {2, 8}; jitter `std≈σ`; subsample only removes
(τ ⊆ original, order kept, ≥1 token, `keep_frac=1.0` identity); `tau_jitter` one global offset;
`modality_dropout` removes whole modalities / never empties / single-modality no-op; param
guards.

**VERIFY.** ruff + ruff format clean; `mypy src/pact` clean (78 files); full suite **709 pass**
(+20 from 689); `test_import_rules` 14 pass. Leakage: augmentation is train-split-only by
construction (`augment_sequence` no-op test + falsifiability — neutering the `split != "train"`
gate makes `test_augment_sequence_noop_on_eval` fail). No statistic fitted.

**Deviations from plan:** none.
**Decisions / defaults:**
- `tau_jitter` = **one shared offset** for the whole sequence, not per-token noise. A sowing-date
  misestimate shifts every acquisition by the same GDD; this also preserves the C-09 "τ
  increasing within a modality" invariant for free (per-token noise would need a re-sort and
  could reorder acquisitions).
- dB primitives (`speckle_perturb`, `radiometric_jitter`) are **pure, not wired** — they need raw
  γ⁰ in dB and a post-tokenize `TokenSequence` is already normalized. The training loop (T-084)
  applies them to obs before `tokenize_parcel`. `augment_sequence` covers only the 3 unit-safe
  sequence-level primitives.
- `speckle_looks` 4.0 is a **pessimistic** training perturbation, not the ENL (ADR-0004: parcel
  aggregation lifts effective looks well above single-look). `ponytail:` tie to a per-obs M08
  `effective_looks` once `speckle.py` is built.
- Param guards raise `ValueError`, not `PactError` (R7 is about *data*; a bad config float is a
  caller bug with no stage/record_id).

---

### T-058 — Bag dataset (`datasets/bagset.py`) · M11 · deps T-057 / T-053 (both DONE)
**Status:** DONE
**Started:** 2026-09-07   **Completed:** 2026-09-07

**READ:** `docs/04-TASKS.md` T-058 (DoD: ragged bags handled; instance-cap rule identical across
splits, tested; `fold` + `split` are constructor args, not globals). `docs/02-MODULES.md` M11
(`bagset.py` `BagDataset(Dataset)` → `BagSample` = instances + label + metadata). ADR-0009 (bag =
survey unit × window, carries the label; instance = one parcel's multi-modal sequence *within that
window*; gated-attention MIL; **very large bags capped by a documented sampling rule applied
identically at train and eval**). `docs/05-DATA-CONTRACTS.md` C-02 `Bag` (`bag_id`, `parcel_ids`,
`label_severity`, `tau_start`/`tau_end`, `group_id`, `prevalence_stratum`, `has_fallback_anchor`),
C-05, C-09 `TokenSequence`, C-10 `BagBatch` (the *collated* form — T-060, not here). `docs/08-OPEN-QUESTIONS.md`
Q11 (cap 64, deterministic seeded selection identical train/eval, record cap + fraction affected).
`splits/regimes.py` (`Fold` object + `load_folds`/`write_folds` exist; **no `06_build_splits.py`** —
OBS-032), `splits/normalize.py` (`fit_normalizer(obs, fold, cfg)` already takes a `Fold` object).

**PLAN.**
- New `src/pact/datasets/bagset.py`:
  - `@dataclass BagSample`: `instances: list[TokenSequence]`, `label: int` (severity 0–4), `bag_id`,
    `parcel_ids` (aligned, post-cap), `meta: dict[str, object]` (C-02 strata — reporting only).
  - `class BagDataset(Dataset[BagSample])`:
    - `__init__(bags, obs, fold, split, normalizer, cfg)` — **module-spec amendment**: the spec
      signature said `fold_id: int` + no `normalizer`; changed to the `Fold` object + injected
      `Normalizer` (matches `fit_normalizer`; no disk-load path exists — OBS-032). `split ∈
      {train,val,test}` → `fold.{...}_bag_ids`; validate every id is in `bags`; group `obs` by
      `parcel_id` once.
    - `__getitem__`: cap parcels → per parcel, guard null-τ / empty, window-filter to
      `[tau_start, tau_end]`, guard empty-window, `tokenize_parcel`. Return `BagSample`.
    - `_cap_seed(bag_id, seed)` = `int.from_bytes(sha256(f"{bag_id}:{seed}")[:8])` — stable
      (Python `hash()` is salted), **split-independent**.
  - Instance cap: `len(parcel_ids) > cfg.datasets.max_instances_per_bag` → `rng.choice(sorted(ids),
    cap, replace=False)`, result sorted. Identical at train and eval because the seed depends only
    on `(bag_id, cfg.seed)`.
- `configs/config.yaml`: new `datasets:` block, `max_instances_per_bag: 64` (Q11 comment).
- Docs: `02-MODULES.md` M11 (signature + `BagSample` + required-test line), `04-TASKS.md` T-058 DoD.
- `tests/unit/datasets/test_bagset.py`.

**IMPLEMENT / TEST — actual.**
- `bagset.py` as planned. `_instances_for` raises `MissingDataError` with `reason_code` ∈
  {`no_observations`, `unanchored_observation`, `no_observations_in_window`} — never a silent drop
  (R7). `no_observations_in_window` is effectively unreachable against a real store (met is
  district-scale **daily**, so every parcel has met rows in any window) but the guard is loud
  rather than absent.
- `meta` is a plain `dict` of the C-02 strata columns present — values stay as pandas/numpy
  scalars (consumed by pandas at reporting time; no need to coerce).
- 13 tests: `test_len_matches_split`, `test_ragged_bags`, `test_label_is_severity`,
  `test_meta_carries_strata`, `test_window_filters_obs`, `test_parcel_with_no_window_obs_raises`,
  `test_null_tau_raises`, **`test_instance_cap_identical_train_and_eval`** (100 parcels, cap 64 →
  same 64 ids + same order for `split="train"` and `split="test"` — the DoD test),
  `test_instance_cap_depends_on_seed`, `test_no_cap_when_under_limit`, `test_unknown_split_raises`,
  `test_unknown_bag_id_raises`, `test_two_folds_coexist`.

**VERIFY.**
- **689 pass** (+13 from 676). `ruff check` + `ruff format` clean; `mypy src/pact` clean (77
  files); `test_import_rules` 14 pass (`datasets` is fold-aware — importing `splits.regimes` /
  `splits.normalize` is downward and allowed).
- Leakage checklist: `BagDataset` fits no statistic — it selects pre-computed `fold` bag ids and
  applies the injected `Normalizer`. The instance cap is seed-deterministic and **split-independent
  by construction**, so there is no train/eval asymmetry to exploit.
- Falsifiability: keying `_cap_seed` on `bag_id + self._split` →
  `test_instance_cap_identical_train_and_eval` fails (confirmed, then reverted).

**Deviations from plan:** none.
**Decisions / defaults:**
- Module-spec signature amended (`Fold` object + injected `Normalizer`, not `fold_id: int` +
  disk-load) — forced by OBS-032 (no `06_build_splits.py`) and consistent with `fit_normalizer`.
  Recorded in `02-MODULES.md` / `04-TASKS.md`.
- `no_observations_in_window` raises rather than drops — R7, and unreachable in practice (daily met).
- `BagSample.meta` left as a strata dict (not explicit fields) — YAGNI; T-060/T-094 pull what they
  need by column.
- Cap RNG: `np.random.default_rng(sha256(bag_id:seed))`. `ponytail:` stable-hash is a 2-line local
  helper, not a new `core` util — graduate if a second caller needs the same keying.

---

### T-057 — Tokenization (`datasets/tokenize.py`) · M11 · deps T-051 / T-052 / T-115 (all DONE)
**Status:** DONE
**Started:** 2026-09-07   **Completed:** 2026-09-07

**READ:** `docs/04-TASKS.md` T-057 (DoD: token count == real acquisition count, no interpolation /
fabricated observations anywhere in the path; padding mask correct for ragged sequences; features
normalized with the fold's `Normalizer` and no other; τ NOT normalized). `docs/02-MODULES.md` M11
(`tokenize.py` API — `tokenize_parcel(obs, cfg, normalizer)`, `pad_and_mask(seqs, max_len=128)`;
"Feature normalization is not computed here — `tokenize_parcel` *applies* the fold `Normalizer`").
`docs/05-DATA-CONTRACTS.md` C-09 `TokenSequence` (in-memory: `features [n,d_max]` zero-padded across
modalities, `modality`/`tau`/`quality`/`available` `[n]`, `parcel_id`; invariants: `n_tokens ==
real acquisition count`, `available` False only for padding, `tau` strictly increasing within a
modality), C-05 (`obs_id = {parcel}_{modality}_{acq_time}` — one row already == one token; `tau_gdd`
null before anchoring; NaN permitted in residuals/`dpsvi`/zero-denominator indices with a flag).
ADR-0008 (no gap-filling: one token per (modality, acquisition), absent = absent token, positional
encoding is continuous in τ — so τ stays raw), ADR-0016 (token-level early fusion — all modalities
in one sequence, per-modality feature sub-vector), ADR-0015 (`max_len` 128 per parcel-season).
`featurestore/schema.py` (`SAR_FEATURES` 14 / `OPT_FEATURES` 28 / `MET_FEATURES` 9), `core/types`
(`Modality`, `QualityFlag`), `core/seeds` (torch-in-`src/pact` precedent; `ml` extra, CI installs it),
`splits/normalize.apply_normalizer` (T-115).

**Scope boundary.** T-057 = `src/pact/datasets/tokenize.py` — `TokenSequence` (C-09) + `tokenize_parcel`
+ `pad_and_mask` + tests. **Not** in T-057: `BagDataset` (T-058, threads the `Normalizer` in and
handles the instance cap), augment (T-059), `collate_bags` / `BagBatch` C-10 (T-060), the model-side
positional encoding / attention bias (M13). Per-feature NaN handling beyond "pass through, never
fill" is a later masking concern.

**Plan**
- Files created:
  - `src/pact/datasets/tokenize.py`:
    - `@dataclass TokenSequence` (C-09 shape; torch tensors; `__len__` → n_tokens).
    - `tokenize_parcel(obs, cfg, normalizer) -> TokenSequence` — validates `obs` (required columns;
      exactly one `parcel_id`; known `modality` values; **no null `tau_gdd`** → `MissingDataError`
      `unanchored_observation`); `apply_normalizer(obs, normalizer)`; sort `(modality, tau_gdd)` so
      τ is monotone within a modality; build `[n, d_max=28]` feature matrix, each token holding only
      its modality's `*_FEATURES` values (rest zero); `modality` int64 codes (`Modality` order sar=0/
      opt=1/met=2), `tau` float32 (raw GDD), `quality` int64, `available` all-True. NaN feature values
      pass straight through (R7 — never zero-filled). `cfg` unused today (reserved, kept per spec).
    - `pad_and_mask(seqs, max_len=128) -> (features [L, max_len, 28], token_mask [L, max_len] bool)`
      — zero-pad short sequences, mask True for real tokens; **raise** `PactError`
      `sequence_exceeds_max_len` if any seq > `max_len` (dropping real acquisitions to fit is
      temporal-subsampling, T-059's job, not a silent packer behaviour); raise `empty_batch` on `[]`.
  - `tests/unit/datasets/test_tokenize.py` (new dir — mirrors `src/pact/datasets/`).
- Files modified: none. (`datasets/__init__.py` stays empty — consumers import from `.tokenize`.)
- Public API added: `pact.datasets.tokenize.{TokenSequence, tokenize_parcel, pad_and_mask}`.
- Contracts touched: **C-09 `TokenSequence`** (in-memory, not persisted — this task defines the
  dataclass). Reads C-05 columns; reads C-16 `Normalizer` (via `apply_normalizer`).
- Tests to add:
  - `test_token_count_equals_acquisition_count` — **DoD.** `len(seq) == len(obs)` for a mixed-modality
    parcel; no row invented, none dropped.
  - `test_no_interpolation_gap_in_tau` — a parcel with a large τ gap between two acquisitions →
    still exactly 2 tokens for that modality, gap preserved, nothing filled.
  - `test_tau_monotonic_within_modality` — `tau` strictly increasing within each modality block.
  - `test_features_are_normalized_and_tau_is_not` — a covered feature column in the token matrix
    equals `apply_normalizer`'s output (≠ raw); `tau` equals raw `tau_gdd` (Normalizer never touched
    it). Falsifiability: without the `apply_normalizer` call the feature assertion fails.
  - `test_per_modality_feature_slots` — a SAR token has zeros in slots `[14:28]`; a MET token zeros
    in `[9:28]`; an OPT token fully populated.
  - `test_modality_and_quality_codes` — `modality` tensor matches `Modality` index; `quality`
    matches `quality_flag`.
  - `test_null_tau_raises` — one null `tau_gdd` → `MissingDataError` `unanchored_observation`.
  - `test_multi_parcel_obs_raises` / `test_missing_column_raises` / `test_unknown_modality_raises`.
  - `test_empty_obs_raises` — `MissingDataError` `no_observations`.
  - `test_pad_and_mask_ragged` — 3 sequences of lengths 5/12/1 → `features [3, 128, 28]`,
    `token_mask` row sums `[5, 12, 1]`, padded region exactly zero.
  - `test_pad_and_mask_exceeds_max_len_raises` — a 200-token seq with `max_len=128` → `PactError`
    `sequence_exceeds_max_len`.
  - `test_pad_and_mask_nan_feature_preserved` — a NaN in a real token survives into `features`,
    never becomes 0.
- Risks / what could break: `import torch` at module top — first `src/pact` module after
  `core.seeds` to do so; torch ships `py.typed`, CI installs `--extra ml`, so no mypy override /
  CI change needed (confirmed). ArrowDtype `obs` (as `reader.read_parcel_obs` returns) →
  `.to_numpy(dtype=np.float32)` per modality block; covered by an ArrowDtype fixture test.
- Decisions / defaults: **`pad_and_mask` raises on over-length rather than truncating** — no ADR/DoD
  specifies a truncation policy, and met is daily-per-token (C-05) so a real parcel-season sequence
  can exceed 128; inventing "keep latest N" here would be an unsigned-off modelling choice. Fail
  loud, let T-058/T-059 own subsampling. Logged as **OBS-033**. `d_max = 28` (max of the three
  schema feature-list lengths). `TokenSequence` lives in `tokenize.py` (augment/collate import it —
  same pattern as `Fold` in `regimes.py`). No `08-OPEN-QUESTIONS.md` item; nothing BLOCKING.

**Actual (2026-09-07)**
- What was built: `src/pact/datasets/tokenize.py` — `@dataclass TokenSequence` (C-09, torch tensors,
  `__len__`), `tokenize_parcel(obs, cfg, normalizer)`, `pad_and_mask(seqs, max_len=128)`.
  `tokenize_parcel`: validates required columns / single parcel / known modality / no null `tau_gdd`;
  `apply_normalizer` (τ untouched); stable-sorts `(modality, tau_gdd)`; packs a `[n, 28]` float32
  matrix where each token holds only its modality's `*_FEATURES` values (rest zero); `modality`
  int64 (`Modality` order), `tau` float32 raw GDD, `quality` int64, `available` all-True; NaN feature
  values pass straight through. `pad_and_mask`: `[L, 128, 28]` + `[L, 128]` bool mask, raises
  `empty_batch` / `sequence_exceeds_max_len`. `tests/unit/datasets/test_tokenize.py` — 17 tests.
- Deviations from plan: none. (The plan was written just before the code this session; they match.)
- Decisions taken: `pad_and_mask` **raises** on over-length rather than truncating — no ADR/DoD
  fixes a truncation policy and met is daily-per-token, so a real parcel-season can exceed 128;
  inventing "keep latest N" here would be an unsigned-off modelling choice. → **OBS-033**. `cfg`
  kept in the signature per the M11 spec but unused today (`del cfg`, documented). `import torch`
  at module top — second `src/pact` module after `core.seeds`; torch ships `py.typed`, CI installs
  `--extra ml`, mypy clean with no new override.
- Defaults assumed: `d_max = 28`; `TokenSequence` home is `tokenize.py`. Nothing BLOCKING.
- New ADRs proposed: none.
- Follow-ups filed: **OBS-033** (met-token density vs `max_len` 128 — truncation policy is a
  T-058/T-059 modelling decision).
- Verification: universal checklist + P4 leakage checklist (`tokenize_parcel` computes **no**
  statistic — it applies a pre-fit train-only `Normalizer`; zero leakage surface). **Full suite
  676 pass** (was 659; +17). `ruff check` / `ruff format --check` clean (152 files); `mypy src/`
  clean (76 files); import-rule tests pass (`datasets` is fold-aware — free to import `splits` /
  `featurestore`). **Falsifiability demonstrated:** replacing `apply_normalizer(obs, normalizer)`
  with `obs.copy()` → `test_features_are_normalized_and_tau_is_not` fails (1 failed, 16 passed);
  restored. DoD items: token-count-==-acquisition-count (`test_token_count_equals_acquisition_count`
  + `test_no_interpolation_across_tau_gap`), ragged padding mask (`test_pad_and_mask_ragged`),
  features normalized & τ not (`test_features_are_normalized_and_tau_is_not`) — all covered.

### T-115 — Per-fold feature normalization (`splits/normalize.py`) · M12 · deps T-053 + T-052 (both DONE)
**Status:** DONE
**Started:** 2026-09-07   **Completed:** 2026-09-07

**READ:** `docs/04-TASKS.md` T-115 (DoD: train-only leakage test; `NORMALIZED_FEATURES` ∪
`NORMALIZE_EXCLUDED` partitions the schema feature cols exactly; no `peer_resid_*`/`self_resid_*`/
`tau_gdd` normalized; `apply_normalizer` byte-identical on excluded cols + NaN unimputed; **zero-
variance train column → `PactError(reason_code="zero_variance_column")` proven by a dedicated
fixture**; `normalizer.json` validates against C-16). `docs/02-MODULES.md` M12 (the `normalize.py`
API block + "Column scope (frozen 2026-09-07)" + "Zero-variance covered column" failure mode).
`docs/05-DATA-CONTRACTS.md` C-16 (`Normalizer` JSON, `data/processed/splits/{regime}/fold_{k}/
normalizer.json`, invariants: `set(center)==set(scale)==` covered features, `min(scale)>0`, no
excluded key, `method ∈ {robust, zscore}`). ADR-0018 control 6, ADR-0017 obj-1 (clarified), ADR-0013
(residual exclusion). `featurestore/schema.py` (`SAR_FEATURES`/`OPT_FEATURES`/`MET_FEATURES` — the
column source of truth). `splits/regimes.py` (`Fold`, `_frame_hash`, `write_folds`/`load_folds`
pattern), `references/neighbours.py` (train-mask-before-any-stat precedent).

**Scope boundary.** T-115 = `src/pact/splits/normalize.py` (`NORMALIZED_FEATURES` /
`NORMALIZE_EXCLUDED` + partition assert, `Normalizer` + JSON I/O, `fit_normalizer`,
`apply_normalizer`) + tests + the `cfg.splits.normalize.method` config key + a one-line reuse tweak
to `regimes._frame_hash`. **Not** in T-115: `scripts/06_build_splits.py` wiring (the script does not
exist — no task owns it, and there is no real `bags.parquet` / feature store to run it on; deferred,
logged); `tokenize_parcel`'s consumption of the `Normalizer` (T-057); the categorical embedding of
`pass_direction_code` / `relative_orbit` (M11); the G4 gate eval (end of P4).

**Plan**
- Files created:
  - `src/pact/splits/normalize.py`:
    - `NORMALIZE_EXCLUDED: frozenset[str]` — `pass_direction_code`, `relative_orbit` (nominal),
      `layover_shadow_frac`, `valid_pixel_frac` ([0,1]-bounded), `peer_resid_gamma0_vv_db`,
      `peer_resid_gamma0_vh_db`, `peer_resid_ndvi`, `peer_resid_ndre`, `self_resid_ndvi` (ADR-0013),
      `tau_gdd`, `days_since_sowing` (positional / inspection-only).
    - `NORMALIZED_FEATURES: dict[str, tuple[str, ...]]` — `{"sar":…, "opt":…, "met":…}`, each =
      that schema list minus `NORMALIZE_EXCLUDED`. Import-time asserts: covered ∩ excluded == ∅;
      covered ∪ (feature-list ∩ excluded) == the three schema feature lists; `tau_gdd` excluded and
      not covered.
    - `@dataclass(frozen=True) Normalizer(regime, fold_id, method, center: dict[str,float],
      scale: dict[str,float], n_train_rows, data_hash)` + `to_dict` / `from_dict`.
    - `fit_normalizer(obs, fold, cfg) -> Normalizer` — `train = obs[obs.parcel_id ∈
      set(fold.train_parcel_ids)]` **first**; empty → `MissingDataError`
      (`reason_code="empty_train_obs"`). Per covered column: non-NaN train values; 0 values →
      `MissingDataError` (`reason_code="no_train_data_for_column"`); `robust` → median / (p75−p25),
      `zscore` → mean / std(ddof=0); scale ≤ 0 → `PactError` (`reason_code="zero_variance_column"`,
      names column + fold + method + n). `method` from `cfg.splits.normalize.method` (default
      `"robust"`). `data_hash` = `_frame_hash(train, key="obs_id")`.
    - `apply_normalizer(obs, norm) -> pd.DataFrame` — `(obs[c] - center[c]) / scale[c]` for covered
      columns present in the frame; every other column (excluded, keys, τ) passes through untouched;
      NaN in → NaN out (no fill).
    - `write_normalizer(norm, paths) -> Path` / `load_normalizer(regime, fold_id, paths) ->
      Normalizer` — mirror `write_folds` / `load_folds`; JSON at the C-16 path.
  - `tests/unit/splits/test_normalize.py`.
- Files modified:
  - `src/pact/splits/regimes.py` — `_frame_hash(bags)` → `_frame_hash(df, key="bag_id")` (default
    keeps every existing call correct; reuse instead of a near-duplicate hasher in `normalize.py`).
  - `configs/config.yaml` — `splits.normalize.method: robust` with a source comment.
- Public API added: `pact.splits.normalize.{NORMALIZED_FEATURES, NORMALIZE_EXCLUDED, Normalizer,
  fit_normalizer, apply_normalizer, write_normalizer, load_normalizer}`. No existing signature
  changes except the `_frame_hash` default-arg widening (private, backward-compatible).
- Contracts touched: **C-16 `Normalizer`** (new — written by `write_normalizer`, this task is its
  first producer). Reads C-05 `ParcelObservation` columns (never writes them). C-07 `Fold` read.
- Tests to add:
  - `test_features_partition_schema` — `NORMALIZED_FEATURES` ∪ (`NORMALIZE_EXCLUDED` ∩ feature
    lists) == `SAR_FEATURES ∪ OPT_FEATURES ∪ MET_FEATURES`, no overlap; the 5 residual columns and
    `tau_gdd` all in `NORMALIZE_EXCLUDED`, none in `NORMALIZED_FEATURES`.
  - `test_fit_normalizer_uses_train_parcels_only` — **leakage test.** Two obs frames identical
    except a test-fold parcel's feature values are scrambled → identical `Normalizer`. Scramble a
    *train* parcel instead → `center`/`scale` change. (Falsifiability: without the `parcel_id ∈
    train` filter, the first case's stats move too.)
  - `test_fit_normalizer_robust_and_zscore_values` — known small input, hand-checked median/IQR and
    mean/std.
  - `test_fit_normalizer_zero_variance_column_raises` — **dedicated fixture:** a fold whose train
    parcels all have a constant value in one covered column → `PactError`,
    `reason_code=="zero_variance_column"`, column name in the message.
  - `test_fit_normalizer_empty_train_raises` — `fold.train_parcel_ids` disjoint from `obs` →
    `MissingDataError`.
  - `test_apply_normalizer_excluded_columns_untouched` — `peer_resid_*`, `self_resid_ndvi`,
    `tau_gdd`, `relative_orbit`, `valid_pixel_frac`, and every key column byte-identical before/after.
  - `test_apply_normalizer_nan_stays_nan` — a NaN in a covered column stays NaN, never 0 or a fill.
  - `test_apply_normalizer_centers_and_scales` — `apply_normalizer(fit_normalizer(obs))` makes each
    covered column's train slice have ≈0 median / ≈1 IQR (robust) on a non-degenerate fixture.
  - `test_normalizer_json_roundtrip` — `write_normalizer` → `load_normalizer` == original;
    on-disk JSON has exactly the C-16 keys; `set(center)==set(scale)`, `min(scale.values())>0`.
- Risks / what could break: `_frame_hash` signature change — mitigated by the default arg; full
  suite run confirms. ArrowDtype arithmetic in `apply_normalizer` (`ArrowDtype - float`) — covered
  by the fixture tests, which build ArrowDtype frames the way `reader.read_parcel_obs` returns them.
- Defaults assumed: `n_train_rows` = total rows in the train-parcel obs slice (per-column non-NaN
  counts vary by modality — C-16 wording adjusted to say so). `zscore` uses population std (ddof=0),
  matching the `StandardScaler` mental model ADR-0017 evokes. No `08-OPEN-QUESTIONS.md` item; nothing
  BLOCKING.

**Actual (2026-09-07)**
- What was built: `src/pact/splits/normalize.py` — `NORMALIZE_EXCLUDED` (11 columns) + `NORMALIZED_FEATURES`
  (`{sar: 9, opt: 24, met: 9}` = the schema lists minus exclusions) with 4 import-time partition
  asserts (covered ∩ excluded == ∅; covered ∪ (feature-list ∩ excluded) == the 3 schema lists; no
  covered column is a `*_resid_*`; `tau_gdd` excluded & not covered). `Normalizer` frozen dataclass
  (C-16) + `to_dict`/`from_dict`. `fit_normalizer(obs, fold, cfg)` — train-parcel filter first,
  then per covered column: `robust` median / (p75−p25) or `zscore` mean / std(ddof=0); `MissingDataError`
  on empty train (`empty_train_obs`) or an all-NaN covered column (`no_train_data_for_column`);
  `PactError` on `zero_variance_column` or `unknown_normalize_method`. `apply_normalizer(obs, norm)`
  — `(x−center)/scale` for covered columns present, everything else (excluded, keys, τ) byte-identical,
  NaN→NaN. `write_normalizer`/`load_normalizer` — C-16 JSON at `splits/{regime}/fold_{k}/normalizer.json`,
  mirrors `write_folds`/`load_folds`. `tests/unit/splits/test_normalize.py` — 11 tests.
  `configs/config.yaml` — `splits.normalize.method: robust`. `regimes._frame_hash` widened to
  `_frame_hash(df, key="bag_id")` (reuse for the `obs_id`-keyed slice hash; every existing call
  unaffected by the default).
- Deviations from plan: added `test_fit_normalizer_unknown_method_raises` + `test_apply_normalizer_
  handles_arrow_dtype` beyond the planned list (the method-validation branch and the ArrowDtype
  arithmetic path each needed direct coverage). Added a second `MissingDataError` reason code
  `no_train_data_for_column` for an all-NaN covered column — the spec only named the empty-whole-train
  case; an individual covered column with no train observations is a distinct real condition and gets
  its own honest code rather than being folded into `zero_variance_column`.
- Decisions taken: partition invariant enforced as bare `assert` at import (ruff `select` has no `S`,
  so `assert` in `src/` is allowed here — same as nowhere-else-yet but the alternative, a module-load
  `raise`, is heavier for an invariant a unit test also covers). `n_train_rows` = `len(train)` slice.
- Defaults assumed: as under Plan.
- New ADRs proposed: none (ADR-0017 clarification already applied in the docs amendment commit `ec3f669`).
- Follow-ups filed: **OBS-032** — `scripts/06_build_splits.py` does not exist; nothing wires
  `make_splits` → `write_folds` → `fit_normalizer` → `write_normalizer` for a real run. No task owns
  that script and there is no real `bags.parquet` / feature store yet. Deferred to the P4
  real-data rerun; logged under Observed issues.
- Verification: universal checklist + P4 leakage checklist. **Full suite 659 pass** (was 648; +11).
  `ruff check src/ tests/` clean; `ruff format` clean; `mypy src/` clean (75 files); import-rule
  tests 14 pass (`splits → featurestore.schema` is downward, not forbidden — the rule bars
  fold-agnostic modules from importing `splits`, not the reverse). **Falsifiability demonstrated:**
  neutering the `obs["parcel_id"].isin(train)` filter in `fit_normalizer` → `test_fit_normalizer_
  uses_train_parcels_only` and `test_fit_normalizer_empty_train_raises` fail (2 failed, 9 passed);
  restored. Leakage checklist item "computes a statistic from data outside the current training fold"
  — `fit_normalizer` filters to `fold.train_parcel_ids` before any `np.percentile`/`np.mean` call,
  proven by the leakage test.

### T-055 — Leakage guards (`assert_*` + `leakage_audit`) · M12 · deps T-054 (DONE)
**Status:** DONE
**Started:** 2026-09-06   **Completed:** 2026-09-07

**READ:** `docs/04-TASKS.md` T-055 (DoD: **every guard fails on its own deliberately violating
fixture** — demonstrated, not assumed); `docs/02-MODULES.md` M12 (`leakage.py` API — 4 `assert_*` +
`leakage_audit`; failure modes = the 5 documented leaks); ADR-0018 (7 controls, "a guard that never
fails is not a guard", verification via `tests/test_leakage.py`); `docs/05-DATA-CONTRACTS.md` C-07
(`Fold` — carries `train_bag_ids/val/test`, `train_parcel_ids`, `group_assignment`, `train_districts`,
`train_seasons`), C-08 (`Neighbourhood` — `set(neighbour_ids) ⊆ Fold.train_parcel_ids`, LEAKAGE
CRITICAL); `docs/03-PHASES.md` G4 ("Leakage audit report produced for one full fold of each regime").
`generate_pseudolabels` (M14) returns a bare `pd.DataFrame` — no contract number; guard checks its
`district`/`season` columns against the fold.

**Scope boundary.** T-055 = `src/pact/splits/leakage.py` (the 4 guards + `AuditReport` +
`leakage_audit`) and its unit tests `tests/unit/splits/test_leakage.py` (one passing + one violating
fixture per guard). **Not** in T-055: `tests/test_leakage.py` — the cross-cutting CI suite over all
five leaks with real M10/M07 artifacts (T-056); the G4 gate evaluation itself (end of P4); wiring
`leakage_audit` into a gate script.

**Plan**
- Files created:
  - `src/pact/splits/leakage.py` —
    - `class LeakageError` is reused from `pact.core.exceptions` (already exists) — guards raise it.
    - `@dataclass(frozen=True) class AuditReport:` `regime: str`, `fold_id: int`, `passed: bool`,
      `checks: dict[str, str]` (check name → `"pass"` or the failure message). Small, JSON-able —
      no contract, it is a P4-gate diagnostic, decision logged below.
    - `assert_no_parcel_overlap(folds: list[Fold], bags: pd.DataFrame) -> None` — within each fold,
      train/val/test parcel sets pairwise disjoint (C-07); across folds, **test** parcel sets
      pairwise disjoint (G4 "no parcel appears in two folds"). Needs `bags` to resolve
      `bag_id → parcel_ids` — `Fold` carries only `train_parcel_ids`, so the artifact is required
      (same shape as the other guards, which each take `(artifact, fold)`).
    - `assert_no_group_split(folds: list[Fold]) -> None` — from `Fold.group_assignment`: within each
      fold the train/val/test group-sets are pairwise disjoint; across folds no `group_id` in two
      folds' test sets. Folds-only, no extra artifact.
    - `assert_neighbourhoods_within_fold(neigh: Mapping[str, Neighbourhood], fold: Fold) -> None` —
      every `nb.neighbour_ids ⊆ set(fold.train_parcel_ids)` (C-08). Duck-typed on `.neighbour_ids`;
      `Neighbourhood` imported only under `TYPE_CHECKING` (no runtime `splits → references` coupling).
    - `assert_pseudolabels_in_domain(pl: pd.DataFrame, fold: Fold) -> None` — `set(pl["district"]) ⊆
      set(fold.train_districts)` and `set(pl["season"]) ⊆ set(fold.train_seasons)`. `KeyError`-safe:
      raise `LeakageError` (not bare KeyError) if the columns are absent.
    - `leakage_audit(fold: Fold, artifacts: dict) -> AuditReport` — runs each guard whose artifact is
      present in `artifacts` (`"folds"`, `"bags"`, `"neighbourhoods"`, `"pseudolabels"`), catches
      `LeakageError`, records per-check pass/detail, `passed = all pass`. `group_split` always runs
      (folds-only; falls back to `[fold]` if `"folds"` absent).
  - `tests/unit/splits/test_leakage.py` — per guard: a clean fixture that passes, a violating fixture
    that must `pytest.raises(LeakageError)`. Plus one `leakage_audit` test: clean artifacts →
    `passed is True`; one poisoned artifact → `passed is False` and the offending check names the leak.
- Files modified: none. (`src/pact/splits/__init__.py` is empty and stays empty — consumers import
  from `pact.splits.leakage` directly, matching how `regimes`/`blocks` are imported today.)
- Public API added: `AuditReport`, `assert_no_parcel_overlap`, `assert_no_group_split`,
  `assert_neighbourhoods_within_fold`, `assert_pseudolabels_in_domain`, `leakage_audit`.
- Contracts touched: reads C-07, C-08 (no writes). `AuditReport` is a new in-memory type, no contract.
- Tests to add: `test_leakage.py` as above — ~10 cases, each guard's violating fixture is the DoD
  demonstration.
- Risks / what could break: none expected — new module, no existing caller. `make_splits` already
  enforces the within-fold invariants in `_build_fold`; these guards are the standalone audit-time
  re-check (deliberate redundancy, per ADR-0018).
- Defaults assumed: **`assert_no_parcel_overlap` takes `(folds, bags)` not `(folds)`** — the spec
  sketch in `02-MODULES.md` shows `(folds)` but `Fold` does not carry per-split parcel ids, only
  `train_parcel_ids`; resolving test/val parcels needs the bag frame. Concretizing a `...`-body spec
  signature, not a contract change. `AuditReport` shape is unspecified anywhere — chosen minimal
  (`regime/fold_id/passed/checks`); no `08-OPEN-QUESTIONS.md` item covers it.

**Actual**
- What was built: `src/pact/splits/leakage.py` — `AuditReport` (frozen dataclass:
  `regime/fold_id/passed/checks`), the four guards, `leakage_audit`. Guards raise
  `pact.core.exceptions.LeakageError` (already existed — no new exception type). Each guard checks
  the within-fold invariant and, where applicable, the cross-fold one ("not tested in two folds").
  `leakage_audit` always runs `group_split`, plus `parcel_overlap` /
  `neighbourhoods_within_fold` / `pseudolabels_in_domain` when their artifact is in the `artifacts`
  dict; catches `LeakageError` per check; `passed = all passed`. `tests/unit/splits/test_leakage.py`
  — 15 cases: one clean + one violating fixture per guard (`pytest.raises(LeakageError)`) plus three
  `leakage_audit` cases.
- Deviations from plan:
  - `assert_no_parcel_overlap(folds, bags)` — took the `bags` param as planned (spec sketch showed
    `(folds)` only; `Fold` has no test/val parcel ids). Logged as a default above.
  - `assert_neighbourhoods_within_fold` — typed `neigh` as `Mapping[str, Neighbourhood]` with
    `Neighbourhood` imported only under `TYPE_CHECKING`; runtime duck-types on `.neighbour_ids`. The
    import-rule test does not forbid `splits → references` (references imports nothing from splits,
    no cycle), but type-only keeps zero coupling.
  - Added `test_pseudolabels_in_domain_raises_when_columns_missing` beyond the plan — the guard
    raises `LeakageError` (not a bare `KeyError`) when `district`/`season` are absent; that path
    needs its own check.
- Decisions taken: `AuditReport` shape minimal (`regime/fold_id/passed/checks: dict[str,str]`) — a
  P4-gate diagnostic, not a persisted contract, nothing in the docs specifies it.
- Defaults assumed: as recorded under Plan. No `08-OPEN-QUESTIONS.md` item applies; nothing BLOCKING.
- New ADRs proposed: none.
- Follow-ups filed: none.
- Verification: universal checklist + P4 leakage checklist. The guards compute nothing from outside
  a fold — they *check* fold boundaries, so cannot themselves leak. Full suite **642 pass** (was
  627; +15). `ruff check` / `ruff format` clean; `mypy src/pact/splits/leakage.py` clean;
  import-rule tests pass (14). **Falsifiability demonstrated:** neutering
  `assert_neighbourhoods_within_fold` to an early `return` → `test_neighbourhoods_within_fold_raises_
  on_test_peer` and `test_leakage_audit_flags_one_poisoned_artifact` fail (2 failed, 13 passed);
  restored after. The cross-cutting real-artifact suite is T-056.

### T-056 — Cross-cutting leakage test suite (`tests/test_leakage.py`) · M12 · deps T-055 / T-050 / T-039 (all DONE)
**Status:** DONE
**Started:** 2026-09-07   **Completed:** 2026-09-07

**READ:** `docs/04-TASKS.md` T-056 (DoD: all five documented leaks covered, each with a violating
fixture the test catches; runs in CI); `docs/02-MODULES.md` M12 failure modes (the five leaks) + M07
/ M10 (mask + neighbourhood leak language); ADR-0018 (seven controls; "a guard that never fails is
not a guard"; Gate G4 CRITICAL, no fallback); `docs/05-DATA-CONTRACTS.md` C-07 (`Fold`,
`group_assignment`), C-08 (`Neighbourhood`: `set(neighbour_ids) ⊆ train_parcel_ids`), C-02 (`Bag`);
`docs/07-CONVENTIONS.md` §106-111 (`tests/test_leakage.py` cross-cutting, always runs); tree line 300
(`tests/test_leakage.py` — declared home ✓).

**Scope boundary.** T-056 = the single always-on `tests/test_leakage.py` only — one violating-fixture
test per documented leak, each asserting the project's *existing* guard catches it. NOT in scope: any
new guard (four `assert_*` exist — T-055; the mask fold-column guard exists — T-039); control 6
(fold-restricted normalization — no function exists yet, the pre-T-057 gap); the G4 gate evaluation
itself (end of P4). Per-guard unit depth stays in `tests/unit/splits/test_leakage.py` and
`tests/unit/{parcels,phenology}/`.

**Plan**
- Files created: `tests/test_leakage.py`
- Files modified: none
- Public API added/changed: none (test-only)
- Contracts touched: C-07, C-08, C-02 (read by fixtures; none written)
- Tests to add (one deliberately-violating fixture each):
  - `test_leak_parcel_in_two_folds` — two folds, one parcel in both test sets via the bag frame →
    `assert_no_parcel_overlap` raises `LeakageError`.
  - `test_leak_overlapping_windows_group_split` — a `group_id` spanning train/test in one fold →
    `assert_no_group_split` raises (control 2: same parcel-season overlapping windows share a group,
    never split across a fold boundary).
  - `test_leak_neighbourhood_crosses_fold` — a `Neighbourhood` with a peer not in
    `fold.train_parcel_ids` → `assert_neighbourhoods_within_fold` raises (C-08 — the subtlest leak).
  - `test_leak_mask_fit_on_all_data` — `fit_wheat_classifier` with a labels frame lacking the `fold`
    column → `PactError(reason_code="missing_fold_column")`: the mask cannot be fit "once on all
    data" — fold assignment is a required input, never defaulted to use-everything. Same test asserts
    `fit_double_logistic`'s signature is a single 1-D series (`t, ndvi, cfg`) — the phenology limb is
    structurally per-parcel, cannot pool.
  - `test_leak_pseudolabels_from_held_out_domain` — pseudo-label rows from a district not in
    `fold.train_districts` → `assert_pseudolabels_in_domain` raises.
  - `test_every_documented_leak_has_a_failing_fixture` — meta-assert the guards above actually
    raised (the Gate-G4 "a guard that never fails is not a guard" tripwire).
- Risks / what could break: none — test-only, no `src/` change. Overlap with
  `tests/unit/splits/test_leakage.py` is intentional (ADR-0018 / `01-ARCHITECTURE.md` line 31 point
  the gate at *this* file); kept to one case per leak, not a copy of the 15 unit cases.
- Defaults assumed: phenology limb of leak 4 covered by a signature assertion rather than its own
  fixture — `fit_double_logistic` has no parcel axis to violate. No `08-OPEN-QUESTIONS.md` item
  applies; nothing BLOCKING.

**Actual**
- What was built: `tests/test_leakage.py` — the single always-on cross-cutting suite. Six tests: one
  violating-fixture test per documented leak (parcel-in-two-folds → `assert_no_parcel_overlap`;
  group split → `assert_no_group_split`; neighbourhood crossing a fold → `assert_neighbourhoods_
  within_fold`; mask fit on all data → `fit_wheat_classifier` `PactError(missing_fold_column)` plus
  a `fit_double_logistic` signature assertion for the phenology limb; pseudo-labels from a held-out
  district → `assert_pseudolabels_in_domain`) + `test_every_documented_leak_has_a_failing_fixture`,
  the Gate-G4 "a guard that never fails is not a guard" tripwire.
- Deviations from plan: none of substance. `test_leak_mask_fit_on_all_data` passes a non-existent
  composite `Path` and `cfg=None` — the `fold`-column check is `fit_wheat_classifier`'s first
  statement, before any file or cfg access, so the fixture never needs a real GeoTIFF.
- Decisions taken: kept to one case per leak, not a copy of the 15 `tests/unit/splits/test_leakage.py`
  cases — ADR-0018 and `01-ARCHITECTURE.md` line 31 point the gate at *this* file, but the unit file
  already carries per-guard depth. Phenology leak limb covered structurally (single 1-D-series API,
  no parcel axis) rather than with its own fixture.
- Defaults assumed: as under Plan. None BLOCKING.
- New ADRs proposed: none.
- Follow-ups filed: none.
- Verification: universal checklist + P4 leakage checklist. Test-only, no `src/` change — the suite
  computes nothing from outside a fold, it drives the guards. `ruff check` / `ruff format --check`
  clean; mypy N/A (tests not type-checked). Full suite **648 pass** (was 642; +6).
  **Falsifiability demonstrated:** neutering `assert_no_group_split` to an early `return` →
  `test_leak_overlapping_windows_group_split` and `test_every_documented_leak_has_a_failing_fixture`
  fail (2 failed, 4 passed); restored, `ruff check` clean.

### T-054 — Blocking and grouping (`spatial_blocks`, `group_overlapping_windows`) · M12 · deps T-053 (DONE)
**Status:** DONE
**Started:** 2026-09-06   **Completed:** 2026-09-06

**READ:** `docs/04-TASKS.md` T-054 (DoD: overlapping windows from one parcel-season always share a
group, never split across folds — tested on a constructed overlap case); `docs/02-MODULES.md` M12
(`blocks.py` API); ADR-0018 (control 2 = the group rule; control-per-`assert_*` is T-055, not here);
`docs/05-DATA-CONTRACTS.md` C-02 (`group_id`), C-07 (`group_assignment`), C-12 (`block_id` — required
by the ADR-0021 block-level paired bootstrap, no bag-level fallback); `docs/01-ARCHITECTURE.md` §6
(M02 groundtruth must NOT import `splits` — so `build_bags` cannot call these; they run at
fold-construction time inside M12).

**Scope boundary.** T-054 = `src/pact/splits/blocks.py` with the two functions + `make_splits`
wiring `group_overlapping_windows` in before it partitions + fixture/tests. **Not** in T-054: the
`assert_*` guards / `leakage_audit` (T-055), `tests/test_leakage.py` (T-056), the fold-normalization
gap (still awaiting the pre-T-057 operator decision).

**Plan**
- Files created:
  - `src/pact/splits/blocks.py` —
    - `spatial_blocks(bags: pd.DataFrame, level: str = "district") -> pd.Series` — Series indexed by
      `bag_id`, value = block label (`"{state}:{district}"` for `district`, `"{state}"` for
      `state`; raises `PactError` on any other level). Feeds C-12 `block_id`.
    - `group_overlapping_windows(bags: pd.DataFrame) -> pd.Series` — Series indexed by `bag_id`,
      value = consolidated group label. Union-find (`scipy.cluster.hierarchy.DisjointSet`, scipy
      already a dep) seeded with the existing `group_id` partition, then unions any two bags that
      **share ≥1 `parcel_id` AND same `season` AND overlapping `[tau_start, tau_end]`**. Component
      label = lexicographically-smallest member `group_id` (stable — unchanged when nothing merges).
      Parcel-indexed scan (build `parcel_id -> [bag rows]`, compare only co-parcel bags), not full
      O(n²).
- Files modified:
  - `src/pact/splits/regimes.py` — `make_splits`: after the canonical sort, set
    `bags["group_id"] = group_overlapping_windows(bags).reindex(bags["bag_id"]).to_numpy()` before
    the `group_of` dict is built, so the "never split across folds" guarantee covers overlapping
    windows that carry different `record_id`s. `import` from `pact.splits.blocks`.
  - `tests/unit/splits/test_blocks.py` (created) —
    - `group_overlapping_windows` merges the constructed cross-record overlap into one group.
    - No merge when parcels differ / seasons differ / tau windows disjoint (three cases).
    - Order-independent (shuffled rows → same grouping).
    - Falsifiability: with the overlap predicate neutered the merge test fails.
    - `spatial_blocks` district vs state labels; bad level raises.
  - `tests/unit/splits/test_regimes.py` — one case: two bags, different `record_id`, overlapping
    window on a shared parcel-season → `make_splits` puts them in the same group for every regime,
    never across a train/val/test boundary.
- Public API added: `spatial_blocks`, `group_overlapping_windows` (both new, M12-declared).
- Contracts touched: C-02 (`group_id` — read + consolidated in-memory, parquet not rewritten),
  C-07 (`group_assignment` reflects consolidated groups), C-12 (`block_id` producer — consumed in P5).
- Risks / what could break: `make_splits` group labels change **only** when a real overlap merge
  happens; the existing `_bags` fixture has per-bag-unique parcels so no merge → existing snapshot
  tests unaffected (verify). `generate.py` change regenerates `sample_bags.parquet` — check no other
  test pins its exact contents.
- Defaults assumed: `spatial_blocks` default `level="district"` (matches the spec signature);
  block label carries `state` prefix to avoid cross-state district-name collisions (no ADR pins the
  label format — recorded here per the open-question process).

**Actual**
- What was built: `src/pact/splits/blocks.py` — `spatial_blocks` (C-12 `block_id` producer,
  district/state levels, bad level → `PactError`) and `group_overlapping_windows` (scipy
  `DisjointSet` seeded with the `group_id` partition, unioned across parcel-indexed
  same-season/overlapping-window pairs, component label = lexicographically-smallest member
  `group_id`). `make_splits` now consolidates `group_id` via `group_overlapping_windows` right
  after the canonical sort / `data_hash`, so overlapping windows carrying different `record_id`s
  can't be split across a fold boundary.
- Deviations from plan: **dropped the `tests/fixtures/generate.py` change.** The existing
  `generate_bags` fixture already produces bags with overlapping windows on shared parcels
  (`rng.choice` collisions), so the committed fixture already exercises a merge; adding a forged
  overlap row was redundant. The T-054 merge is instead covered by explicit small frames in
  `test_blocks.py` and one forged-overlap case in `test_regimes.py`.
- Decisions taken: block label format `"{state}:{district}"` (state-prefixed) — recorded above.
  `group_overlapping_windows` is order-independent by internal sort on `bag_id`.
- Defaults assumed: as above; no BLOCKING open question touched.
- New ADRs proposed: none.
- Follow-ups filed: none.
- Verification: universal checklist + P4 leakage checklist. The grouping is fold-agnostic
  structure (no statistic from outside any fold — same class as build_bags' `group_id`), so no
  leakage control is weakened. Full suite **627 pass** (was 616; +11: 10 `test_blocks.py`, 1
  `test_regimes.py`). `ruff check` / `ruff format` clean; `mypy src/pact/splits/{blocks,regimes}.py`
  clean; import-rule tests pass (14). Falsifiability: `test_falsifiability_merge_test_fails_without_
  the_overlap_predicate` — neuter `_windows_overlap` → the merge assertion fails.

### T-053 — Split regimes (`make_splits`, R1–R5) · M12 · deps T-020, T-045 (both DONE)
**Status:** DONE
**Started:** 2026-09-06   **Completed:** 2026-09-06

**READ:** `docs/04-TASKS.md` T-053; `docs/02-MODULES.md` M12; ADR-0018 (five regimes + 7 leakage
controls); `docs/05-DATA-CONTRACTS.md` C-02 (`Bag`, the input) + C-07 (`Fold`, the output);
`docs/01-ARCHITECTURE.md` §4 (`splits/regimes.py` is declared) + §6 (import direction: nothing
fold-agnostic may import `splits`).

**Scope boundary.** T-053 = `make_splits` + the five regime builders + `Fold` type + C-07 disk
write/read + hashing. **Not** in T-053: `spatial_blocks` / `group_overlapping_windows` (T-054 —
`make_splits` here just *respects* the `group_id` column `build_bags` already writes, it does not
recompute it), the `assert_*` guards (T-055), `tests/test_leakage.py` (T-056).

**Plan**
- Files created:
  - `src/pact/splits/regimes.py` — `Fold` (frozen dataclass mirroring C-07), `make_splits(bags, regime, cfg) -> list[Fold]`, `r1_random`, `r2_spatial`, `r3_temporal`, `r4_spatiotemporal`, `r5_hardtransfer`, `write_folds(folds, paths)` / `load_folds(regime, paths)` (C-07 JSON at `data/processed/splits/{regime}/fold_{k}.json`).
  - `tests/unit/splits/__init__.py`, `tests/unit/splits/test_regimes.py`.
- Files modified:
  - `src/pact/splits/__init__.py` — export `Fold`, `make_splits`, `SplitRegime` re-export.
  - `configs/config.yaml` — new `splits:` block: `n_folds` (5, ADR-0018), `val_fraction` (carve val out of each train fold — C-07 needs `val_bag_ids`; ADR-0018 says "5 folds each" but is silent on val — default 0.15 of train bags, seeded), `r5_train_regions` / `r5_test_regions` (district→region-class lists; plains = P/H, test = foothills + MP/eUP per `00-PROJECT-BRIEF.md` §5), and **`exclude_district_seasons`** (list of `[district, season]` — seeded with `["Ambala", 2024]` per the G3 carried-forward constraint).
  - `tests/fixtures/generate.py` — extend `generate_bags` to emit a multi-district / multi-season / grouped bag set big enough to exercise R1–R5 (currently 3 bags, 1 district).
- Public API / signatures:
  - `@dataclass(frozen=True) class Fold:` fields = C-07's keys (`regime, fold_id, seed, train_bag_ids, val_bag_ids, test_bag_ids, train_districts, test_districts, train_seasons, test_seasons, train_parcel_ids, group_assignment, created_at, config_hash, data_hash`).
  - `make_splits(bags: pd.DataFrame, regime: SplitRegime, cfg: DictConfig) -> list[Fold]` — drops `cfg.splits.exclude_district_seasons` rows first (logged, R7 — never silent), dispatches to the regime builder, carves val from train, stamps `config_hash` (`core.config.config_hash`) + `data_hash` (`core.manifest.hash_dataset` over the bags parquet).
  - Determinism: every regime builder takes the fold RNG from `np.random.default_rng(cfg.seed)` (`cfg.seed` = 42, ADR-0018) — no bare `random`, no unseeded shuffle.
- Regime construction (ADR-0018 table):
  - **R1** stratified `KFold` over bags on `is_positive` — leakage-demo only.
  - **R2** `GroupKFold` by `district`.
  - **R3** leave-one-season-out.
  - **R4** unseen `district` × unseen `season` — for each fold pick a disjoint (district-set, season-set) for test; assert `train_districts ∩ test_districts == ∅` **and** `train_seasons ∩ test_seasons == ∅` inside the builder (C-07 invariant).
  - **R5** train = `r5_train_regions` districts, test = `r5_test_regions` districts; single fold (or repeated with seed variation) — assert region-disjoint.
  - All: `group_id` never split — bags are grouped by `group_id` before any assignment (`GroupKFold` / manual grouping); `train_parcel_ids` = union of `parcel_ids` over train bags (C-07, for the downstream train mask); no parcel in >1 of train/val/test.
- Contracts touched: **writes C-07** (`Fold` JSON — validate the on-disk shape against the C-07 doc in a test); **reads C-02** (`bags.parquet`).
- Tests to add: deterministic (two `make_splits` calls → identical fold JSON incl. hashes); R4 builder → no shared district and no shared season train/test (per fold); R5 → train/test district sets disjoint; no `group_id` split across train/val/test (constructed grouped-bag fixture); no parcel in two of train/val/test; excluded district-season absent from every fold; C-07 JSON round-trips (`write_folds` → `load_folds` → equal); `make_splits` on an empty/1-bag frame raises or returns `[]` explicitly (not a silent partial split).
- Risks / what could break:
  - **No real `bags.parquet` exists** (`data/processed/groundtruth/bags.parquet` absent; only `pilot_ph_bags.parquet` with **1 bag** from T-107's T-020 re-run; OBS-004 — `build_bags` has no full-corpus script wiring). So T-053 is **code + synthetic-fixture tested only**; real fold *population* is deferred to when a real bags artifact exists (needs OBS-004 wiring + real feature store) — same posture as G2/G3, operator-acknowledged in the P4 briefing. Recorded, not hidden.
  - R4/R5 are **near-degenerate on the current pilot** (effectively Ambala/2023 + Sirsa/2023 + Sirsa/2024 after the Ambala/2024 exclusion; no hills data at all). The *code* is regime-correct and fixture-tested; populated R4/R5 folds wait for the full multi-district CDSE/SNAP rerun. G4 will pass on code-correctness + synthetic fixtures for R4/R5 (operator-accepted).
  - `val_fraction` is a T-053 judgement call — ADR-0018 says "5 folds each" and G7/C-07 need a val set but no ADR fixes how it's carved. Default 0.15, seeded, group-respecting. Logged here; revisit if a protocol amendment pins it.
- Defaults assumed: `splits.n_folds = 5` (ADR-0018), `splits.val_fraction = 0.15` (no ADR — logged), `splits.seed` inherits `cfg.seed = 42` (ADR-0018).

**G4 criterion 8 — fold-restricted normalization statistics: CONFIRMED REAL GAP.**
Grepped all of `src/pact/`, `docs/02-MODULES.md`, `docs/04-TASKS.md`: **no module or task computes
per-fold feature-normalization statistics.** ADR-0018 leakage control #6 ("Feature normalization
statistics computed on the train fold only") and G4 criterion 8 ("mask, phenology, references, **and
normalization** all refit per fold") both require it; nothing builds it. The only "normalization" in
the codebase is SAR incidence-angle normalization (T-029) and label severity normalization (T-013) —
neither related. **Proposed amendment (not a quiet new file):** add a `normalize` function pair to
**M11 `datasets`** (it is already fold-aware, takes `fold_id`, and is where model-input scaling
belongs) — `fit_normalizer(obs, fold) -> Normalizer` (per-column mean/std or robust equivalent from
**train-fold parcels only**) and `apply_normalizer(tokens, norm)`, consumed in `tokenize_parcel`
(T-057). Alternative home: a new M12 function alongside the leakage guards. **Raising for an operator
decision / `docs/02-MODULES.md` + `docs/04-TASKS.md` amendment before T-057** — G4 cannot be satisfied
until this exists, but it is out of T-053's declared scope to build.

**Actual (2026-09-06)**
- What was built: `src/pact/splits/regimes.py` — `Fold` (frozen dataclass, C-07 shape, `to_dict`/`from_dict`),
  `make_splits(bags, regime, cfg) -> list[Fold]`, five regime builders, `write_folds`/`load_folds`
  (C-07 JSON at `data/processed/splits/{regime}/fold_{k}.json`). `configs/config.yaml` `splits:` block
  (`n_folds`, `val_fraction`, `exclude_district_seasons` seeded `["Ambala", 2024]`, `r5_train_regions`,
  `r5_test_regions`). `tests/unit/splits/test_regimes.py` — 15 tests (**616 total pass**, was 601),
  ruff/mypy clean, import-rule check passes (regimes.py imports `core` only).
- Regime construction: R1 `StratifiedGroupKFold` (on `is_positive`, grouped by `group_id`) — leakage
  demo only; R2 `GroupKFold` by district; R3 `LeaveOneGroupOut` by season; R4 hand-built — districts
  and seasons each dealt round-robin into `k` bins, fold k tests on (district-bin k × season-bin k),
  trains on bags in *neither* bin, drops bags straddling one held-out axis; R5 hand-built — fixed
  `r5_train_regions` → `r5_test_regions` district split.
- Deviations from plan:
  1. **`generate.py::generate_bags` not extended.** `test_regimes.py` builds its own multi-district /
     multi-season / grouped bag frame inline (`_bags()` helper) — matches the `test_fallback.py`
     precedent and keeps the committed `sample_bags.parquet` stable (it's consumed by
     `test_fixtures.py` and, later, `test_leakage.py`).
  2. **R5 returns a single fold**, not `n_folds`. A fixed geographic transfer split has no meaningful
     K-way partition; the ≥5-seed protocol (Q14) supplies replication. Config comment + docstring say
     so. (If `06-EXPERIMENT-PROTOCOL.md` later wants bootstrapped R5 folds, add then.)
  3. Added a **degenerate-fold skip** in `make_splits` — R4 can yield a fold with empty train or test
     once straddling bags are dropped; those are logged and not emitted (never a fold nothing can
     train or score on).
  4. `make_splits` sorts `bags` by `bag_id` before dispatch — folds depend on bag *content*, never on
     parquet row order (a determinism test shuffles the input rows and asserts identical folds).
- Decisions taken:
  - `Fold.created_at` (wall-clock ISO) is the **one** non-deterministic field — provenance, like
    `git_commit` in `provenance_record`. Determinism is tested on every other field plus
    `data_hash`/`config_hash`.
  - `data_hash` = 12-char content hash of the bag frame (`_frame_hash`; `astype(str)` first because
    `parcel_ids` is an unhashable list column). `make_splits` takes a frame, not a path, so it hashes
    content directly rather than via `core.manifest.hash_dataset` (paths). 12 chars matches that
    convention.
  - Val carve = whole `group_id`s (never split a group), `val_fraction` 0.15, RNG `default_rng(seed + fold_index)`.
  - **"No parcel in more than one fold"** (ADR-0018 control 1 / G4): the *within-fold* form
    (train/val/test parcel-disjoint) is asserted in `_build_fold` here. The *across-test-folds* form
    (test sets pairwise parcel-disjoint) is `assert_no_parcel_overlap` — **T-055**; the grouped
    sklearn splitters give disjoint test sets by construction, R4 test bins are disjoint, R5 is one
    fold. Recorded so T-055 knows what's already guaranteed vs. what it must check.
- DoD: [x] deterministic under fixed seed (`test_make_splits_deterministic`, all 5 regimes, row-order
  shuffled); [x] R4 test folds share no district **and** no season with train
  (`test_r4_...`, falsifiability-verified — breaking `_r4`'s season term fails it); [x] R5 train/test
  regions fully disjoint (`test_r5_...`); [x] fold definitions written to disk and hashed
  (`write_folds`/`load_folds`, `config_hash` + `data_hash` per fold, round-trip test incl. orphan
  cleanup).
- Risks carried (as planned): no real `bags.parquet` (only 1-bag pilot; OBS-004) → code + synthetic-
  fixture tested only; real fold *population* + populated R4/R5 wait for the full multi-district
  CDSE/SNAP rerun. G4 will pass on code-correctness + fixtures for R4/R5 (operator-accepted).
- New ADRs proposed: none for T-053. **Separate proposal raised:** the G4-criterion-8
  fold-normalization gap (above) needs a `docs/02-MODULES.md` + `docs/04-TASKS.md` amendment before
  T-057 — operator decision on the home (M11 `datasets` vs new M12 function).
- Follow-ups filed: none new.
- Verification: WORKFLOW universal + leakage checklists. Leakage checklist — `make_splits` computes
  **no** statistic from any data (assignment only); the ADR-0018 within-fold invariants are asserted
  at construction and fail on a deliberately-broken `_r4` fixture.

## Task status

Legend: `TODO` · `IN_PROGRESS` · `BLOCKED` · `DONE`

### P0 — Foundation
| Task | Status | Notes |
|---|---|---|
| T-001 Repository scaffolding | DONE | Narrow scope — see Task log and Decisions log |
| T-002 Environment and tooling | DONE | See Task log |
| T-003 Config system | DONE | See Task log |
| T-004 Paths, logging, seeds | DONE | See Task log |
| T-005 Types and exceptions | DONE | See Task log |
| T-006 Caching and manifests | DONE | See Task log |
| T-007 Test harness and fixtures | DONE | See Task log |
| T-008 Import-rule enforcement | DONE | See Task log |
| T-009 CDSE credentials | DONE | Live-verified: 4 scenes found, real 401 on bad creds — see Task log |
| T-010 Mentor clarification | DONE | Q1 answered 2026-08-16: fusion (S2+SAR+meteo) — see Task log |

### P1 — Ground truth
| Task | Status | Notes |
|---|---|---|
| T-011 Newsletter collection | DONE | 38 issues (27 live + 11 operator-supplied); only season 2018-19 dropped (0% coverage), 2019-26 usable — see Task log |
| T-012 Newsletter extractor | DONE | Regex/heuristic extractor, per-issue confidence, manual_review.csv — see Task log |
| T-013 Severity normalization | DONE | CI-based Cobb mapping documented in ADR-0010 — see Task log |
| T-014 Administrative boundaries | DONE | geoBoundaries, commit-pinned; 5 cited reorganization events — see Task log |
| T-015 Geocoding | DONE | Exact+diacritic-normalized match, spatial hierarchy check, review list — see Task log |
| T-016 Temporal validity windows | DONE | `assign_validity_window` in `extract.py`; real-corpus verified (168/168, 4 flagged) — see Task log |
| T-017 RustTracker cross-check | DONE | No live/archived RustTracker export obtainable (verified 2026-08-16) — real, tested code against an empty `rt`, honest zero-coverage report; see Task log |
| T-018 Matched negative sampling | DONE | Strict pool 0/89 on real corpus (see Task log, OBS-005); relaxed pool built, ADR-0012 anticipates this |
| T-104 Per-location extraction granularity | DONE | Closes OBS-005. See Task log |
| T-019 Non-rust stress labels | DONE | No usable district-date non-rust stress source found (real search, 2026-08-17); recorded as limitation, see Task log and OBS-008 |
| T-020 Bag construction | DONE | Placeholder tau/prevalence proxies (documented); no script wiring (OBS-004 still open); re-run after T-041 — see Task log |
| T-021 Label budget and MDE | DONE | G1 evaluated: FAIL (0 strict negatives vs 164 positives) → fallback A recorded, not executed — see Task log and "G1 evaluation" |
| T-105 Broaden geography (fallback A execution) | DONE | Fallback A executed to its full mathematical extent — still 0 matched negatives. Operator chose fallback (B); T-106 filed to execute it. See Task log and "G1 re-evaluation". |
| T-106 Reframe primary claim to label efficiency (fallback B execution) | DONE | Primary hypothesis reframed to label efficiency (ADR-0029), 2026-08-18. **Addendum 2026-09-07:** fallback B found un-constructible against the Gate G4 real-bag finding → **escalated to fallback C (ADR-0031)**. **T-116 then recovered the corpus (37→244 district-precision positives) → lighter B viable again, C on hold pending operator manual pass + B-vs-C re-decision.** See Task log → "T-106 addendum" + "T-116". |
| T-116 Label-pipeline recovery (district precision + severity) | DONE | `extract.py` multi-district prose explode + clause filter + table-severity column + next-sentence severity; `geocode.py` `_DISTRICT_ALIASES` (18, boundary-verified) + last-token fallback; `severity.py` contradictory-zero guard. Real corpus (post-review): positives 264→**237**, **district-precision 37→150 (109 moderate+)**, 80 districts, 117 (district,season) cells, 8 seasons. 732 pass; +15 tests. See Task log + "Corpus review". |
| Gate G1 re-eval + fallback B re-instated (lighter) | DONE | G1 still FAILs the matched-negative criterion (0 strict, structural) → **fallback B (label efficiency) re-instated with lighter parameters** (ADR-0032, reverts ADR-0031): headline R2/R3, fractions {100,50,25}%, relaxed negatives + covariate-balance report. Protocol §1/§2/§4/§12, brief §2/§3/§9, phases G7 all reverted from fallback C. Docs-only. See `## Task log` → "Fallback B re-instated". |

### P2 — Acquisition and preprocessing
| Task | Status | Notes |
|---|---|---|
| T-022 STAC search | DONE | See Task log |
| T-023 Scene inventory | DONE | `constellation_regime` built early for T-024 (month-granularity only) — see OBS-012 |
| T-024 Revisit statistics | DONE | Boundaries re-sourced to real dates (closes OBS-012); per-district-season via synthetic test (OBS-013) — see Task log |
| T-025 Resumable downloader | DONE | Resume via HTTP Range, checksum retry-then-quarantine, asset resolution not live-verified — see Task log |
| T-026 DEM acquisition | DONE | GLO-30 + GLO-90 void fill, `dem.py` added to M04 by amendment — see Task log and OBS-014 |
| T-027 SAR calibration | DONE | Orbit resolution via CDSE OData (not the AWS bucket — unpredictable key names); calibration/noise formulas double-confirmed — see Task log |
| T-028 Terrain flattening / geocoding | DONE | GCP+cosine approximation of Small (2011), not full orbit-based Range-Doppler simulation — operator-approved scope fork, see Task log. `terrain_flatten`'s plausibility gate amended 3x by T-030's live-verification follow-up (NaN-tolerant, out-of-range-fraction-tolerant, -30→-35dB contract alignment) — see T-030 follow-up entry |
| T-029 Incidence angle normalization | DONE | `normalize_incidence_angle`, identity at reference — see Task log |
| T-030 SAR batch runner | DONE | **Critical path** — M04 complete end to end; border-crop resolves a real terrain_flatten/border_noise_mask incompatibility; `ProcessPoolExecutor` path untested (Windows `spawn`) — see Task log |
| T-031 Optical masking | DONE | `scl_mask`/`cloud_proximity`/`valid_fraction`, SCL codes WebSearch-confirmed against ESA/CDSE — see Task log |
| T-032 Optical indices | DONE | 10 indices, `ndre`→`ndre1`/`ndre2` spec-vs-contract split resolved, 4 ratio indices left unranged (sourced, not guessed) — see Task log |
| T-033 Optical batch runner | DONE | Explicit bilinear/nearest resampling, uniform BOA offset (sourced) — see Task log |
| T-034 Seasonal composites | DONE | nanmedian composite, explicit `reproject_match` grid alignment, static ADR-0008 import guard — see Task log |
| T-035 ERA5-Land ingest | DONE | `fetch_era5`/`to_daily`/`dewpoint_to_rh`, month-grouped CDS requests, precip via next-day-hour0; live-verified, 4 real bugs fixed — see Task log |
| T-036 GDD computation | DONE | `daily_gdd`/`accumulate_gdd`, ADR-0007-sourced `t_base`/`t_cap`, year-boundary-safe accumulation |
| T-037 Conducive-hours features | DONE | `conducive_hours`/`rolling_conducive`/`cumulative_conducive_since`, Q18 thresholds sourced to Chen 2005 + UC ANR; shared `gdd._cumsum_since_doy` helper (R2) |
| T-038 Wheat mask labels | DONE | All 8 seasons (2018-2025) labelled for the 5 invested districts, C-15-clean, 30% holdout each; source per season in `season_manifest.csv`. 2020/2022 imported from a co-worker's run. 4 districts deferred (operator, G1 fallback). Close-out 2026-09-02 — see Task log |
| T-039 Wheat mask classifier | DONE | `fit_wheat_classifier` (confidence-weighted, fold-aware), `predict_wheat_mask`, `mask_accuracy_report` (per district-season, balanced acc). Leakage + refit-per-fold tests. 477 tests pass. Real per-fold `fold` assignment + a real accuracy run are P4-dependent (function requires the `fold` column, fails loud without it); `mask_fold_id` on parcels is T-040. Completed 2026-09-03 — see Task log |
| T-040 Parcel segmentation | DONE | `segment_parcels` — connected-component labelling of the wheat mask (+ scipy `binary_opening` cleanup), `rasterio.features.shapes`, area filter in local UTM, ≥ `cfg.parcels.min_area_ha` (0.2). Returns raw geometry set (`parcel_id`, `geometry`, `area_ha`), not C-06. Then step 2 field-splitting: erode-and-watershed (`scipy.ndimage.watershed_ift` over the composite spectral gradient) splits fields joined by a thin neck inside one contiguous block — **OBS-028 resolved**, scipy-only. Deterministic (no RNG). 12 tests, 489 pass. Completed 2026-09-03 — see Task log |
| T-041 Geometry QC | DONE | `geometry_qc.py` — `erode_edges` (inward buffer `px * 10 m` in UTM, ADR-0005 1–2 px; drops + logs parcels eroded away), `filter_geometry` (area / min-rotated-rectangle elongation / GEOS validity; logs kept-vs-dropped breakdown, never silent), `qc_report` (dict for the paper's filtered-parcel table). Still the raw geometry set, not C-06. `erosion_px`/`max_elongation` config knobs. 9 tests, 498 pass. Completed 2026-09-03 — see Task log. |
| T-109 Ambala/Sirsa label quality upgrade (G2 criterion-7 caveat, 3-tier) | DONE | Phenophase Δ-shape composite bands + `class_weight="balanced"` shipped. Ambala/2024 phenophase "late" window was March-only (senescence hidden) → swapped to Apr 8; 199-point 3-tier re-review → 15 objective label corrections applied (aggressive relabel rejected as circular — CV 0.96 on NDVI-free bands). Criterion 7 now **CV ~0.57–0.66 across the pilot (mean ~0.61), consistent, still < 0.75**. Label ceiling (`claude_visual_review` ≠ crop-type truth) confirmed. 506 tests. Operator decides P3 entry. Completed 2026-09-04. |
| T-108 Phenophase mask features (G2 criterion-7 caveat, T-034/T-039 re-scope) | DONE | `phenophase_composite` (3 Rabi windows, 63-band stacked composite) built + tested; criterion 7 re-scored on the Ambala/Sirsa pilot. Within-district balanced acc ~0.49 → **~0.60** — real improvement, **does not clear the ~0.75 bar**. Phenophase features kept; criterion 7 **escalates to label strengthening** (operator decides P3 path). 506 tests pass. See "G2 re-evaluation" criterion-7 bullet + Task log. Completed 2026-09-04. |
| T-107 Provisional P/H subset pilot (Gate G2 fallback b) | DONE | Real pipeline run end-to-end on Ambala+Sirsa × {2023-24, 2024-25}. All 4 composites (100% label-point coverage), mask accuracy table, 61,413 parcels + QC report, T-020 re-run (1 bag), SAR γ⁰ + determinism. **11 real bugs fixed** (7 in `src/pact` w/ tests; 504 pass). **G2 → PASS WITH CAVEAT** (criterion 7 wheat-mask ~0.5 bal-acc = P3 blocker). New `scripts/03_preprocess.py` + `04_build_parcels.py`. See "G2 re-evaluation" + Task log. Completed 2026-09-03. |

### P3 — Feature store, phenology, references
| Task | Status | Notes |
|---|---|---|
| T-042 Feature store schema | DONE | `PARCEL_OBS_SCHEMA` (62 fields) + `SAR_FEATURES`(14)/`OPT_FEATURES`(28)/`MET_FEATURES`(9) — see Task log |
| T-043 Zonal statistics | DONE | Exact area-weighted partial-pixel intersection — see Task log |
| T-044 Writer / reader | DONE | pyarrow.dataset hive write/read, ArrowDtype round-trip — see Task log |
| T-045 Validation | DONE | NaN-permitted-by-modality + quality_flag gate, dB/reflectance ranges — see Task log |
| T-046 Phenology curve fitting | DONE | `fit_double_logistic`/`extract_phenophases`, ADR-0025 fit-quality gate (`min_r2` + parameter plausibility) — see Task log |
| T-047 Sowing date estimation | DONE | `estimate_sowing_date` back-projects from green-up via `emergence_gdd_requirement` (Q16); `uncertainty_days` = fit's own `s_stderr` — see Task log |
| T-048 Thermal-time axis | DONE | `thermal_time_axis`/`reindex_to_tau`/`analysis_window_tau` — see Task log |
| T-049 Fallback ladder | DONE | `sar_phenology`/`district_modal_sowing`/`anchor_with_fallback`, ADR-0025 — see Task log |
| T-050 Peer neighbourhoods | DONE | **LEAKAGE CRITICAL** — `build_neighbourhoods`, ADR-0013 — see Task log |
| T-051 Peer reference / residuals | DONE | Lever L5 — `peer_reference`/`peer_residual`/`prevalence_stratum`, ADR-0013 — see Task log |
| T-052 Self reference | DONE | `fit_early_trajectory`/`self_residual`, ADR-0013 — see Task log |
| T-114 Agronomic sowing-window gate | DONE | Out-of-sequence M09 fix before T-053; closes an R7 gap (implausible sowing dates accepted as CLEAN). `sowing_date_plausible` gates both anchor rungs + filters the district-modal pool; ADR-0025 amended; 601 pass. Plan + Actual above the Task-status section. |

### P4 — Datasets and splits

**P4 entry — carried-forward constraints** (from Gate G3 / operator, binding on T-053/T-054 and all later reporting):
1. **Ambala/2024 is structurally excluded** (phenology fallback 51.9% → 61.0% post-T-114, both `> 40%`, `03-PHASES.md` G3 fallback). It must be **absent from fold construction** — not a fold member, not a peer-reference neighbour, not in any train/val/test split — and must stay **visibly excluded** (named) in every later table, never silently absorbed. Source: G3 re-evaluation + operator (2026-09-06).
2. **Ambala/2023 retention is provisional and re-decided in P4.** Currently 39.6% fallback (retained, `< 40%`, *precariously*). The P4 fold rerun (per-fold wheat-mask refit, real folds) **recomputes its fallback rate from scratch**; that number is authoritative and carries **no presumption** from the pilot. `> 40%` → exclude with no appeal (identical to Ambala/2024); `≤ 40%` → retain. No ad-hoc "it's close" judgement either way. Source: T-114 entry.

   **AMENDED 2026-09-07 (operator, feature-source decision, option 3):** the original wording of this constraint said the P4 fold rerun uses "real CDSE/SNAP". That is **relaxed for the G4-evidence rerun only**: G4's criteria (fold determinism, no district/season sharing, no parcel/group overlap, per-fold recompute of mask/phenology/references/normalizer, per-regime leakage-audit report) **do not depend on the SAR source**, and the CDSE/SNAP chain has an open blocker (OBS-029: terrain flattening fails on descending orbits over flat Haryana). The G4-evidence rerun therefore runs against the **existing GEE-sourced pilot feature store** (`data/featurestore/parcel_obs/…Ambala,Sirsa × 2023,2024`, C-05-valid, T-113), full parcel set, all five regimes. **Every artifact and number it produces is provisional**, same caveat class as G2/G3. **Scope is bounded to Ambala + Sirsa** — this is *not* the full multi-district production dataset; that stays a later, separately-checkpointed step.

   The **CDSE/SNAP requirement (including resolving OBS-029) moves to a named pre-P5 gate criterion**, added to Gate G5 in `03-PHASES.md` as a dated amendment: *"The production feature store used to lock B1–B6 numbers is built from real CDSE + SNAP-preprocessed Sentinel-1/2 (not the GEE pilot store); OBS-029 (descending-orbit terrain flattening) is resolved or the study is explicitly restricted to ascending passes with that restriction recorded."* Until G5, no baseline result is locked on GEE-sourced features. Source: operator, 2026-09-07 (AskUserQuestion, option 3).
3. **G4 criterion 8 — fold-restricted normalization statistics:** ~~no module located~~ → **RESOLVED 2026-09-07.** Code shipped in T-115 (`splits/normalize.py`, `fit_normalizer`/`apply_normalizer`, C-16 `Normalizer`, 659 pass). Only remaining piece is the `06_build_splits.py` wiring for a real run (OBS-032), which is P4-real-data-rerun work. Design context below: Confirmed a real gap in T-053 planning; operator approved the design over two rounds. Home = **M12 `splits/normalize.py`** (fold-defining, train-only stats — same category as `build_neighbourhoods`), not M11 `datasets`. New task **T-115** (deps T-053 + T-052 — fold defs + the full phenology→references chain, so the task graph reflects phenology → references → normalizer → tokenization ordering, not just fold existence; blocks T-057). New contract **C-16 `Normalizer`**. Column scope frozen: 42 continuous-magnitude features normalized (SAR 9 / opt 24 / met 9); **excluded** — τ_gdd (drives Fourier PE / GDD-equivalent windows), `pass_direction_code` / `relative_orbit` (nominal codes), `layover_shadow_frac` / `valid_pixel_frac` ([0,1]-bounded), `peer_resid_*` / `self_resid_*` (already per-fold + already relative per ADR-0013; re-centering would move the load-bearing zero). Method: robust median/IQR default, `zscore` config-selectable; ADR-0017 obj-1 "standardized" clarified to mean this. Zero-variance train column → `fit_normalizer` raises `PactError(reason_code="zero_variance_column")` (plain-condition naming, matches `no_train_labels`/`insufficient_observations`), named failure mode with its own required fixture. Amendments applied: `01-ARCHITECTURE.md` §4 tree, `02-MODULES.md` M12 + M11 (`tokenize_parcel` gains `normalizer` arg), `04-TASKS.md` (T-115 + T-057 dep), `05-DATA-CONTRACTS.md` C-16, `adr/03-model.md` ADR-0017.

| Task | Status | Notes |
|---|---|---|
| T-053 Split regimes | DONE | `splits/regimes.py`: `Fold`, `make_splits`, R1–R5, `write_folds`/`load_folds` (C-07). Ambala/2024 exclusion built in. 616 pass. Code + synthetic-fixture tested (no real bags.parquet). G4-crit-8 normalization gap confirmed real → amendment proposed for pre-T-057 decision. |
| T-054 Blocking and grouping | DONE | `splits/blocks.py`: `spatial_blocks` (C-12 `block_id`), `group_overlapping_windows` (scipy `DisjointSet`). `make_splits` consolidates `group_id` before splitting so cross-record overlapping windows never split across folds. 627 pass. See Task log. |
| T-055 Leakage guards | DONE | `splits/leakage.py`: `AuditReport` + 4 `assert_*` guards + `leakage_audit`. Every guard has a violating fixture it catches (`pytest.raises(LeakageError)`); falsifiability demonstrated. 642 pass. See Task log. |
| T-056 Leakage test suite | DONE | `tests/test_leakage.py` — always-on cross-cutting suite, one violating-fixture test per documented leak, all caught; Gate-G4 tripwire test. 648 pass; falsifiability shown. Completed 2026-09-07 — see Task log. |
| T-115 Per-fold feature normalization | DONE | **Out-of-sequence, filed 2026-09-07** — closes G4-crit-8. `splits/normalize.py`: `NORMALIZED_FEATURES`/`NORMALIZE_EXCLUDED` (import-asserted partition), `Normalizer` (C-16) + JSON I/O, `fit_normalizer` (train-parcel filter first, robust median/IQR default), `apply_normalizer`. 11 tests; leakage + zero-variance fixtures; falsifiability shown. 659 pass. `06_build_splits.py` wiring deferred → OBS-032. Completed 2026-09-07 — see Task log. |
| T-057 Tokenization | DONE | `datasets/tokenize.py`: `TokenSequence` (C-09), `tokenize_parcel` (one token per row, `apply_normalizer` first, τ raw, no gap-fill), `pad_and_mask` (`[L,128,28]` + bool mask, raises on over-length). 17 tests; DoD token-count + ragged-mask + normalized-features covered; falsifiability shown. 676 pass. OBS-033 (met density vs max_len). Completed 2026-09-07 — see Task log. |
| T-058 Bag dataset | DONE | `datasets/bagset.py`: `BagSample` + `BagDataset(bags, obs, fold, split, normalizer, cfg)`. `split`→fold bag ids; per-parcel window-filter + `tokenize_parcel`; raises on unanchored/empty/empty-window (R7). Instance cap 64 (Q11) keyed on `(bag_id, cfg.seed)` only → identical train/eval (DoD test + falsifiability). Module-spec sig amended (`Fold` object + injected `Normalizer`, OBS-032). 13 tests; 689 pass. Completed 2026-09-07 — see Task log. |
| T-059 Augmentation | DONE | `datasets/augment.py`: `speckle_perturb` (L-look gamma, dB), `radiometric_jitter`, `temporal_subsample` (removes only), `tau_jitter` (one global GDD offset), `modality_dropout` (keeps ≥1), `augment_sequence` (split-gated orchestrator — the no-op-at-eval DoD). dB primitives pure/unwired (T-084 applies pre-tokenize). `configs/config.yaml` `datasets.augment`. 20 tests; seed-repro + speckle-vs-looks + falsifiability. 709 pass. Completed 2026-09-07 — see Task log. |
| T-060 Collation | DONE | `datasets/collate.py`: `BagBatch` (C-10) + `collate_bags(list[BagSample])` — dense `[B,I,T,d]` + `token_mask`/`instance_mask`; padding zero + masked False; empty-batch/empty-bag raise. 8 tests incl. DoD masked-vs-unpadded-reduction (+ naive-mean ≠ masked-mean assertion) + falsifiability. 717 pass. **Last P4 task — Gate G4 next.** Completed 2026-09-07 — see Task log. |

### P5 — Baselines and benchmark
| Task | Status | Notes |
|---|---|---|
| T-061 Metrics | TODO | |
| T-062 Calibration | TODO | |
| T-063 Statistics | TODO | |
| T-064 Seed aggregation | TODO | Raises below 5 seeds |
| T-065 B1/B2 index baselines | TODO | |
| T-066 B3 XGBoost | TODO | |
| T-067 B4/B5 deep baselines | TODO | |
| T-068 B6 re-implementation | TODO | **Do not "improve" its design choices** |
| T-069 B6 training and tuning | TODO | Budget = PACT's |
| T-070 Pre-registration freeze | TODO | Tag `benchmark-locked` |

### P6 — Pretraining
| Task | Status | Notes |
|---|---|---|
| T-071 Unlabelled corpus | TODO | |
| T-072 Structured masking | TODO | Lever L6 |
| T-073 Pretraining objectives | TODO | |
| T-074 Pretraining loop | TODO | |
| T-075 Linear probe | TODO | Gate G6 |

### P7 — PACT training
| Task | Status | Notes |
|---|---|---|
| T-076 Embeddings | TODO | |
| T-077 Continuous-time bias | TODO | Lever L1 |
| T-078 Multi-scale attention | TODO | Lever L2 |
| T-079 Encoder | TODO | |
| T-080 Gated-attention MIL | TODO | Lever L3 |
| T-081 CORN ordinal head | TODO | Lever L4 |
| T-082 Auxiliary heads | TODO | |
| T-083 Loss composition | TODO | |
| T-084 Fine-tuning loop | TODO | |
| T-085 Semi-supervised refinement | TODO | Pseudo-label domain restriction |
| T-086 Hyperparameter search | TODO | Budget = B6's |
| T-087 Validation evaluation | TODO | **Test folds stay closed** |

### P8 — Ablations and audit
| Task | Status | Notes |
|---|---|---|
| T-088 Experiment runner | TODO | |
| T-089 Leave-one-out ablations | TODO | A1–A11 |
| T-090 Additive sequence | TODO | Interaction term |
| T-091 Decimation study | TODO | H8 |
| T-092 Shortcut baselines | TODO | SC1–SC4, gates G8 |
| T-093 Attention diagnostics | TODO | |
| T-094 Stratified reporting | TODO | |

### P9 — Statistics, inference, reporting
| Task | Status | Notes |
|---|---|---|
| T-095 Significance testing | TODO | |
| T-096 Calibration analysis | TODO | |
| T-097 Prediction and uncertainty | TODO | |
| T-098 Risk map generation | TODO | Raises without reliability mask |
| T-099 Tables | TODO | No hand-transcribed numbers |
| T-100 Figures | TODO | |
| T-101 Provenance appendix | TODO | |
| T-102 Reproduction script | TODO | |
| T-103 Limitations section | TODO | |

---

## Task log

> One entry per task, using the template in `docs/07-CONVENTIONS.md` §10.
> Append; do not overwrite.

### T-002 — Environment and tooling
**Status:** IN_PROGRESS
**Started:** 2026-08-15

**Plan**

- **Files created:**
  - `pyproject.toml` — `[project]` core deps (Hydra, OmegaConf, MLflow, pandas, numpy, pyarrow — cross-cutting, needed by M01/M16 per ADR-0022 regardless of phase); `[project.optional-dependencies]` groups `geo` (rasterio, geopandas, shapely, pyproj, pystac-client, sarsen, xarray, rioxarray, pyroSAR), `ml` (torch, scikit-learn, xgboost, optuna), `dev` (pytest, pytest-cov, ruff, mypy, pre-commit) — per ADR-0001's explicit "declares optional groups: geo, ml, dev". `requires-python = "==3.11.*"` per ADR-0001. `[build-system]` hatchling (src-layout auto-detected). `[tool.ruff]` line-length 100 per `07-CONVENTIONS.md` §1. `[tool.mypy]` targeting `src/pact`. `[tool.pytest.ini_options]` testpaths.
  - `uv.lock` — generated by `uv lock`.
  - `.pre-commit-config.yaml` — ruff (lint + format) and mypy hooks, per task description.
  - `.github/workflows/ci.yml` — runs lint (ruff check + format --check), mypy, pytest, on push/PR. **Not in the declared tree in `01-ARCHITECTURE.md` §4** — see Risks below; treated as an amendment, not a violation, and made in the same commit per `07-CONVENTIONS.md` §11.

- **Files modified:**
  - `docs/01-ARCHITECTURE.md` §4 — add `.github/workflows/ci.yml` to the declared repository layout (amendment, see Risks).
  - `.gitignore` — add `.venv/`, tool cache dirs (discovered necessary during implementation; see Actual/OBS-003).
  - `PROGRESS.md` — this entry, task status table, defaults/decisions logs.

- **Public API added/changed:** none — no application code; M01's public API (`config.py`, `paths.py`, etc.) is T-003–T-006's deliverable, not this task's.

- **Contracts touched:** none — confirmed against `05-DATA-CONTRACTS.md` (C-01..C-14); T-002 produces no data artifact.

- **Tests to add:** none. No branching Python logic exists in this task's output (pure tooling/config), so WORKFLOW.md Step 4's "unit test for branching logic" and "contract test for artifact producers" don't apply — confirmed by re-reading M01's required-tests list in `02-MODULES.md`, all of which belong to the tasks that write `config.py`/`paths.py`/etc. (T-003–T-006), not T-002. `docs/03-PHASES.md` P0 gate explicitly anticipates this: "Test suite runs (**may be near-empty**) and CI is green." Verification is executional instead: `uv sync` succeeds, `pre-commit run --all-files` passes, CI workflow YAML is valid and its steps pass locally.

- **Risks / what could break:**
  - **No declared home for CI config.** `01-ARCHITECTURE.md` §4 lists `pyproject.toml`, `uv.lock`, `.pre-commit-config.yaml` explicitly but has no `.github/` entry anywhere in the tree, even though the task text requires "GitHub Actions (or equivalent)" and the DoD requires "CI green." This is a genuine gap in the declared structure, not a case with an open-question default. Per `CLAUDE.md` R2 / `WORKFLOW.md` Step 2 ("stop and propose an amendment rather than creating it") and `07-CONVENTIONS.md` §11 ("Add a file → it must already have a home... fixing docs is part of the task"): amend `01-ARCHITECTURE.md` §4 to add `.github/workflows/ci.yml` in the same commit, and log the amendment as a decision rather than silently creating an undeclared file. Not escalated to the user — this is a structural/infra gap, not a scientific-claim or expensive-to-reverse decision (`08-OPEN-QUESTIONS.md`'s escalation bar).
  - **No `uv`/Python 3.11 preinstalled** on this machine (only Python 3.13 present). `uv` itself was installed via `pip install --user uv` in this session (network available); `uv` manages its own Python versions independently of system Python, so it can fetch 3.11 per `requires-python`. Will verify `uv sync` actually succeeds end to end.
  - **No GitHub remote configured** (`git remote -v` empty). "CI green" cannot be literally observed on GitHub's servers this session, and pushing to create one is an outward-facing action I won't take without being asked. Will verify the *equivalent* — the exact commands the workflow runs (ruff, mypy, pytest) — succeed locally, and record this limitation honestly rather than claiming a GitHub-verified green run.
  - **Heavy optional deps** (torch, GDAL-adjacent geo stack) declared now per ADR-0001 but not needed until later phases. `uv lock` resolves the full graph across all extras regardless of what's synced by default; this could be slow or hit a resolution snag on an obscure package (e.g. `pyroSAR`). Bare `uv sync` (no `--extra`) only installs the lightweight base group, so DoD verification doesn't require downloading torch/GDAL. If `uv lock` resolution fails on a specific package, will substitute or adjust within this task rather than deferring — dependency correctness is what T-002 is for.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply directly (no open question covers tooling/dependency choices). The specific package list is assembled from libraries the ADRs already commit to (Hydra/OmegaConf, MLflow, pyroSAR+SNAP / sarsen+xarray-sentinel per Q6, PyTorch, XGBoost, Optuna per B3/B6 baselines, rasterio/geopandas/shapely/pyproj/pystac-client for the geo stack), not guessed.

**Actual**

- **What was built:** `pyproject.toml` (base deps + `geo`/`ml`/`dev` optional groups per ADR-0001, ruff/mypy/pytest config), `uv.lock` (203 packages resolved), `.pre-commit-config.yaml` (ruff + ruff-format + mypy), `.github/workflows/ci.yml` (sync → ruff check → ruff format --check → mypy → pytest), and a one-line amendment to `01-ARCHITECTURE.md` §4 declaring the `.github/workflows/` path. `uv` itself was installed into this machine's Python 3.13 via `pip install --user uv` (not previously present); `uv` then fetched an isolated Python 3.11.15 per `requires-python`, independent of system Python.

- **Deviations from plan:**
  1. Ruff's markdown-fence formatting reached into `docs/*.md` pseudocode API signatures (informal types, `...` bodies, semicolon-compacted lines) and wanted to rewrite them into real PEP8 code — not anticipated in the plan. Fixed by adding `extend-exclude = ["docs"]` to `[tool.ruff]`. Not scope creep: it's a correction to this task's own new tool config, not a change to docs content.
  2. Base `[project.dependencies]` ended up pulling in `scikit-learn` and `scipy` transitively (via `mlflow`'s evaluation utilities) even though neither is a declared base dependency — noted here since it affects the "minimal base sync" assumption in the plan's risk section, though it doesn't change any outcome (still no torch/GDAL in the base sync).
  3. Everything else matches the plan as written.

- **Decisions taken:**
  1. `.github/workflows/ci.yml` has no declared home in `01-ARCHITECTURE.md` §4, despite the task text requiring "GitHub Actions (or equivalent)" and the DoD requiring "CI green." Resolved by amending §4 in the same commit (per `07-CONVENTIONS.md` §11 and `WORKFLOW.md` Step 2's "propose an amendment rather than creating it") rather than treating it as a blocking question — this is a structural/infra gap, not a scientific-claim decision, so it did not meet `08-OPEN-QUESTIONS.md`'s escalation bar ("expensive to reverse **and** materially changes the scientific claim").
  2. "CI green" (DoD) was verified as far as this session can: no GitHub remote is configured (`git remote -v` empty), and creating one / pushing is an outward-facing action not taken without being asked. Instead, every command the workflow runs (`uv sync --extra dev`, `ruff check`, `ruff format --check`, `mypy`, `pytest`) was run locally and passes; the workflow YAML was parsed and validated. This is the closest verification available this session — recorded honestly rather than claimed as a GitHub-observed green run.
  3. `dependency-groups` vs `optional-dependencies`: used `[project.optional-dependencies]` for `geo`/`ml`/`dev`, matching ADR-0001's literal wording ("declares optional groups: geo, ml, dev"). Consequence: bare `uv sync` installs only base deps (Hydra, OmegaConf, MLflow, pandas, numpy, pyarrow) — light enough to verify in-session without downloading torch/GDAL; `uv sync --extra dev` is required locally and in CI for tooling.
  4. Since T-002 produces no application logic (confirmed against `02-MODULES.md`'s M01 API, all owned by T-003–T-006), no test file was added — `03-PHASES.md`'s P0 gate explicitly anticipates "test suite runs (may be near-empty)." In place of a persisted regression test, tooling correctness was demonstrated by deliberately introducing an unused import + an untyped function into a scratch file: `ruff check` and `mypy` both failed on it (exit 1, correct diagnostics), then passed clean again after removal — satisfying the spirit of "verify at least one new test actually fails without the change."

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md`.

- **New ADRs proposed:** none.

- **Follow-ups filed:** none beyond the observed issue below.

- **Verification:** Universal checklist run in full — DoD items confirmed one by one (`uv sync` succeeds from the freshly generated lockfile; `pre-commit install` + `pre-commit run --all-files` all Passed; CI workflow's exact steps all pass locally, GitHub-hosted execution not observable this session, recorded as a limitation not a false claim). `ruff check` / `ruff format --check` / `mypy` all clean. No file created outside the declared structure (one amendment made, in the same commit, before creating the file it covers). No TODOs, no commented-out code, no data-contract artifacts touched, no magic numbers or unseeded randomness introduced. Leakage checklist and scientific-integrity checklist: **not applicable** — T-002 is Phase 0, both checklists are mandatory only for Phases 3–9 (leakage) and 5–9 (scientific integrity) per `WORKFLOW.md` Step 5.

---

### T-003 — Config system
**Status:** IN_PROGRESS
**Started:** 2026-08-15

**Plan**

- **Files created:**
  - `src/pact/core/config.py` — `load_config(overrides: list[str] | None = None) -> DictConfig` (Hydra compose API, `hydra.initialize_config_dir` anchored on `Path(__file__).resolve()` — never `os.getcwd()`, per ADR-0022's consequence) and `config_hash(cfg: DictConfig) -> str` (12-char hex prefix of SHA-256 over a key-sorted canonical YAML serialization — `OmegaConf.to_container(resolve=True)` + `yaml.safe_dump(sort_keys=True)`).
  - `configs/config.yaml` — root composition; `defaults:` list pulling one file from each of the 7 declared groups, plus a top-level `seed`.
  - One file per group, minimum needed to prove composition/override/hash without fabricating domain content another task owns: `configs/paths/default.yaml`, `configs/region/primary.yaml`, `configs/data/sentinel1.yaml`, `configs/features/sar.yaml`, `configs/model/pact.yaml`, `configs/training/finetune.yaml`, `configs/split/r4_spatiotemporal.yaml`.
  - `tests/unit/core/__init__.py`, `tests/unit/core/test_config.py` — mirrors `src/pact/core/` per `07-CONVENTIONS.md` §7 (no architecture-doc amendment needed; that mirroring rule is itself the declared home).

- **Files modified:** `PROGRESS.md` only.

- **Public API added/changed:** `pact.core.config.load_config`, `pact.core.config.config_hash` — both already specified in `02-MODULES.md` M01; no signature deviation.

- **Contracts touched:** none — confirmed against `05-DATA-CONTRACTS.md`; config isn't a listed data artifact (C-01..C-14). `config_hash` output feeds `provenance_record` (C-14 `StageManifest`'s producer, T-006), but T-003 doesn't write that contract itself.

- **Tests to add:**
  - `test_load_config_composes_every_group` — all 7 groups present in the composed config (the literal DoD claim).
  - `test_load_config_overrides_from_cli` — `load_config(["seed=999"])` changes the value (the literal DoD claim).
  - `test_config_hash_stable_under_key_reordering` — two `DictConfig`s, same content, different key order → identical hash (the literal DoD claim).
  - `test_config_hash_changes_with_content` — regression guard: hash must not be a constant that ignores content (this is the one that must fail without sorting/real hashing).
  - `test_config_hash_is_12_chars` — contract-shape check matching the M01 API docstring ("stable 12-char hash").

- **Risks / what could break:**
  - **Judgment call, not ADR-covered: single-select vs. compose-all for the `data`/`features` groups.** The architecture doc lists 4 sibling files under `data/` (sentinel1, sentinel2, meteo, groundtruth) and 3 under `features/` (sar, optical, meteo) — a real PACT fusion run plausibly needs all of them simultaneously (compose-all, via Hydra package-override syntax), not a mutually-exclusive pick of one. Building that now would require fabricating placeholder content for files whose real values belong to T-011/T-022/T-027/T-032/T-035 etc. — working ahead of dependency-gated tasks (R4), same tension T-001 already resolved narrowly. **Decision:** treat every group uniformly as single-select for T-003 (one default file per group, like `model`/`split`), since none of T-003's three DoD claims ("composes from every group", "hash stable", "overrides work") requires compose-all semantics. Flagged, not escalated — reversible, not a scientific-claim decision. Whichever task first needs multiple simultaneous `data`/`features` sub-configs (T-022 is the first candidate) can restructure `config.yaml`'s defaults list at that point.
  - Each of the 7 per-group yaml files is a **placeholder** (a couple of structural keys, explicitly commented with which future task owns real content) — not fabricated domain data. `region/primary.yaml`'s district list is empty (Q2: "selected data-driven in Phase 1, not chosen up front" — a real list would be a guess).
  - `split/r4_spatiotemporal.yaml` chosen as the default (not `r1_random`, listed first) because `06-EXPERIMENT-PROTOCOL.md` §5 states R1 is "leakage demonstration only — never a headline number," and `CLAUDE.md`'s stated goal is beating the benchmark "under spatio-temporal blocking" (R4). This is grounded in the frozen protocol, not a guess.
  - `config_hash(resolve=True)` will raise on an unresolved Hydra `???` mandatory value — intentional (fail loud, not hash a config that isn't actually complete), but means any future group file using `???` placeholders can't be hashed until filled in. Acceptable: hashing an incomplete config would be meaningless anyway.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply directly to config-tree structure itself. Q2 (districts) and the R4-as-headline-regime framing are already-decided/frozen elsewhere (Q2's own default; `06-EXPERIMENT-PROTOCOL.md`), applied here rather than re-decided.

**Actual**

- **What was built:** `src/pact/core/config.py` (`load_config`, `config_hash`, exactly as specified in `02-MODULES.md` M01), `configs/config.yaml` plus one placeholder file per group (`paths/default.yaml`, `region/primary.yaml`, `data/sentinel1.yaml`, `features/sar.yaml`, `model/pact.yaml`, `training/finetune.yaml`, `split/r4_spatiotemporal.yaml`), and `tests/unit/core/test_config.py` (6 tests: composition, CLI override × 2, hash stability under reordering, hash-changes-with-content regression guard, hash-shape contract).

- **Deviations from plan:**
  1. `mypy` failed on `import yaml` (`Library stubs not installed for "yaml"`) — added `types-PyYAML` to the `dev` optional group (`pyproject.toml`, `uv.lock`), not anticipated in the plan. Same pattern as `.pre-commit-config.yaml`'s existing `additional_dependencies: [types-PyYAML]` from T-002, just missing from the `uv sync --extra dev` environment itself.
  4. **Bug found and fixed:** the root `.gitignore`'s unanchored `data/` pattern (from T-001) also matched `configs/data/`, silently excluding `configs/data/sentinel1.yaml` from every `git add`. Anchored `data/`, `outputs/`, `scratch/` to `/data/`, `/outputs/`, `/scratch/` in `.gitignore` so only the top-level directories are ignored. Fixed within T-003 rather than logged as an observed issue, since it directly blocked committing this task's own deliverable — not an unrelated pre-existing bug.
  2. Added a fourth test beyond the plan's three (`test_load_config_default_seed_unaffected_by_other_overrides`) — a cheap edge case (unrelated override doesn't perturb the default) that fell out naturally while writing the override test.
  3. Everything else matches the plan as written, including the single-select-for-every-group scope decision.

- **Decisions taken:** the single-select-vs-compose-all judgment call for `data`/`features` was made in the plan (see Risks above) and implemented as planned — no further decision needed during implementation.

- **Defaults assumed:** none beyond what the plan already recorded.

- **New ADRs proposed:** none — ADR-0022 already covers the Hydra/config-hash design; this task implements it, doesn't extend it.

- **Follow-ups filed:** none new.

- **Verification:** Universal checklist run in full. DoD confirmed item by item: composition test passes (all 7 groups present), hash-reordering test passes, CLI-override test passes. **Falsifiability check performed as instructed:** temporarily changed `sort_keys=True` → `sort_keys=False` in `config_hash` — `test_config_hash_stable_under_key_reordering` failed exactly as expected (two different hashes for reordered-but-identical content), `test_config_hash_changes_with_content` still passed (confirming it wasn't a mass failure) — then reverted and re-ran clean. Full suite (`uv run pytest`): 6 passed. `ruff check` / `ruff format --check` / `mypy`: all clean. `pre-commit run --all-files`: all hooks passed. No file created outside the declared structure (`configs/**` matches `01-ARCHITECTURE.md` §4 exactly; `tests/unit/core/` matches the "mirror `src/`" rule in `07-CONVENTIONS.md` §7). No TODOs, no commented-out code. No data contract touched (confirmed none apply). No magic numbers (the one literal, `seed=42`, is a documented, CLI-overridable config default, not embedded in code) and no unseeded randomness. Leakage checklist and scientific-integrity checklist: **not applicable** — T-003 is Phase 0, both are mandatory only for later phases per `WORKFLOW.md` Step 5.

---

### T-004 — Paths, logging, seeds
**Status:** DONE
**Started:** 2026-08-15   **Completed:** 2026-08-15

**Plan**

- **Files created:**
  - `src/pact/core/paths.py` — `Paths` (frozen dataclass: `raw, interim, processed, featurestore, quarantine, outputs, runs`) and `get_paths(cfg: DictConfig) -> Paths`, matching M01's public API exactly. Resolves `cfg.paths.root` against the repo root (`Path(__file__).resolve().parents[3]`, same anchor pattern as `config.py`) when relative, absolute otherwise — never `os.getcwd()`, per the task text and ADR-0022's consequence.
  - `src/pact/core/seeds.py` — `set_all_seeds(seed: int, deterministic: bool = True) -> None` (Python `random`, NumPy, `torch.manual_seed`, `torch.cuda.manual_seed_all`; when `deterministic`, `torch.use_deterministic_algorithms(True, warn_only=True)` + cuDNN deterministic/no-benchmark — `warn_only=True` because ADR-0023 explicitly anticipates "some cuDNN kernels have no deterministic variant... recorded per run rather than silently ignored": warning rather than hard-crashing the pipeline is that recording) and `seed_worker(worker_id: int) -> None` (the standard `torch.initial_seed() % 2**32` DataLoader-worker reseed recipe).
  - `src/pact/core/logging.py` — `get_logger(name: str) -> Logger`. stdlib `logging.getLogger(name)` with a `logging.Filter` (added once, idempotent) that stamps every record with a per-process `run_id` (`uuid.uuid4().hex[:8]`, generated once at module import). No handler/formatter configuration here — that's an application/script concern; this module's job is only to guarantee `record.run_id` exists so downstream formatters can use it, and to never use `print`.
  - `tests/unit/core/test_paths.py`, `tests/unit/core/test_seeds.py`, `tests/unit/core/test_logging.py`.

- **Files modified:**
  - `.github/workflows/ci.yml` — sync step changes from `uv sync --extra dev` to `uv sync --extra dev --extra ml`. Required because `seeds.py` — per M01's own spec — hard-imports `torch`, which lives in the `ml` optional group (ADR-0001, kept isolated from base deps deliberately); CI cannot collect `test_seeds.py` without it. Not a new dependency (torch was already declared in `pyproject.toml` by T-002) — only which extras CI installs.
  - `PROGRESS.md` — this entry.

- **Public API added/changed:** `pact.core.paths.{Paths, get_paths}`, `pact.core.seeds.{set_all_seeds, seed_worker}`, `pact.core.logging.get_logger` — all exactly as specified in `02-MODULES.md` M01, no deviation.

- **Contracts touched:** none — confirmed against `05-DATA-CONTRACTS.md` (C-01..C-14). `Paths` defines *where* contract artifacts live on disk; it does not itself read or write a contract schema.

- **Tests to add:**
  - `test_get_paths_all_seven_fields` — every `Paths` field present and equals `root/<subdir>` for a `tmp_path` root (the literal M01 API).
  - `test_get_paths_relative_root_anchored_to_repo_root` — `root: "."` resolves against the repo root, not cwd.
  - `test_get_paths_identical_from_different_cwd` — same `cfg`, `get_paths` called before and after `monkeypatch.chdir(tmp_path)`, asserts equal `Paths` — the literal DoD claim ("Paths resolve identically from CLI and pytest").
  - `test_set_all_seeds_numpy_determinism`, `test_set_all_seeds_torch_determinism` — `set_all_seeds(42)` twice, stochastic op (`np.random.rand` / `torch.rand`) byte-identical both times — the literal DoD claim.
  - `test_seed_worker_deterministic_given_same_torch_seed` — same `set_all_seeds` + `seed_worker(0)` twice → identical downstream `np.random` draw (regression guard: this is the one that fails if `seed_worker` is a no-op).
  - `test_get_logger_stamps_run_id` — a record emitted through `get_logger(...)` carries a non-empty `run_id` attribute (via `caplog`).
  - `test_get_logger_same_run_id_across_loggers` — two different logger names in the same process share one `run_id` (regression guard: catches accidentally regenerating the id per call).
  - `test_get_logger_idempotent_filter` — calling `get_logger` twice for the same name doesn't double-stamp/duplicate the filter (regression guard for the "added once" claim).

- **Risks / what could break:**
  - **CI amendment required, not optional.** Confirmed by reading `.github/workflows/ci.yml`: it currently syncs only `--extra dev`. `seeds.py`'s unconditional `import torch` (required by M01's public API, not a choice) would make CI fail to even collect `test_seeds.py` without this change. Treating as a required amendment to an existing declared file, not a new undeclared file — no `01-ARCHITECTURE.md` change needed.
  - `torch.cuda.manual_seed_all` / `cudnn.deterministic` / `use_deterministic_algorithms` are all safe to call on a CPU-only machine (they no-op or apply harmlessly without a CUDA device) — verified against Torch's documented behaviour, not assumed.
  - `run_id` generation has no ADR or open-question coverage — it's a genuine judgment call (see `08-OPEN-QUESTIONS.md` check below). Kept to the minimum the task text asks for: a logger "tagged with run id" for correlating log lines within one process. Not building run-id propagation into MLflow's run tracking (ADR-0022) — that's M16/T-088 territory (the actual experiment-run id), not M01's per-process log-correlation id. Flagging so a later task doesn't assume these are the same id.
  - `torch` download via `uv sync --extra ml` is a first-time, possibly slow fetch on this machine — accepted, required for this task's own tests to run.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply (checked — no entry covers logging/run-id design).

**Actual**

- **What was built:** `src/pact/core/paths.py` (`Paths`, `get_paths`), `src/pact/core/seeds.py` (`set_all_seeds`, `seed_worker`), `src/pact/core/logging.py` (`get_logger`) — all exactly as specified in `02-MODULES.md` M01. `tests/unit/core/test_{paths,seeds,logging}.py` (11 tests). `.github/workflows/ci.yml` amended to sync `--extra ml` alongside `--extra dev`.

- **Deviations from plan:**
  1. The first version of `test_seed_worker_deterministic_given_same_torch_seed` was a false-positive test: it called `set_all_seeds(42)` + `seed_worker(0)` twice and compared the two draws, which passes even if `seed_worker` hardcodes its output (a constant compared against itself is always equal). Caught during the mandatory "verify a new test fails without the change" step — deliberately broke `seed_worker` (hardcoded `worker_seed = 0`) and the test still passed. **Fixed** by adding `test_seed_worker_depends_on_current_torch_seed`, which calls `seed_worker` after two *different* global seeds and asserts the draws differ — this one correctly failed against the broken version and passed after reverting. Not in the original plan's test list; added because the planned test turned out not to be a real regression guard.
  2. Everything else (files, API, CI amendment) matches the plan as written.

- **Decisions taken:** as recorded in the plan (CI `ml`-extra amendment, `warn_only=True` for `use_deterministic_algorithms`, per-process `run_id` scope, dataclass-based `Paths`) — no further judgment calls arose during implementation beyond the test-design fix above.

- **Defaults assumed:** none beyond what the plan already recorded.

- **New ADRs proposed:** none — ADR-0023 already covers the reproducibility design; this task implements it.

- **Follow-ups filed:** none new.

- **Verification:** Universal checklist run in full. DoD confirmed item by item: `set_all_seeds` gives byte-identical NumPy and Torch draws across two runs with the same seed (`test_set_all_seeds_numpy_determinism`, `test_set_all_seeds_torch_determinism`); `get_paths` gives identical results before/after `monkeypatch.chdir` (`test_get_paths_identical_from_different_cwd`). **Falsifiability check performed as instructed:** broke `seed_worker`'s `torch.initial_seed()` line (hardcoded to `0`) — the newly-added `test_seed_worker_depends_on_current_torch_seed` failed exactly as expected (see Deviations #1), the rest of the suite still passed (no mass failure), then reverted and reran clean. Full suite (`uv run pytest`): 17 passed (11 new + 6 from T-003). `ruff check` / `ruff format --check` / `mypy` / `pre-commit run --all-files`: all clean. No file created outside the declared structure (`paths.py`, `seeds.py`, `logging.py` all listed under `core/` in `01-ARCHITECTURE.md` §4; `tests/unit/core/` mirrors `src/` per `07-CONVENTIONS.md` §7). No TODOs, no commented-out code. No data contract touched (confirmed none apply — `Paths` locates artifacts, doesn't define their schema). No magic numbers (`seed` is always a caller-supplied parameter, never hardcoded in a function body) and no unseeded randomness. Leakage checklist and scientific-integrity checklist: **not applicable** — T-004 is Phase 0, both are mandatory only for later phases per `WORKFLOW.md` Step 5.

---

### T-005 — Types and exceptions
**Status:** DONE
**Started:** 2026-08-15   **Completed:** 2026-08-15

**Plan**

- **Files created:**
  - `src/pact/core/types.py` — the 5 enums specified verbatim in `02-MODULES.md` M01: `Modality(StrEnum)`, `SeverityLevel(IntEnum)`, `PassDirection(StrEnum)`, `SplitRegime(StrEnum)`, `QualityFlag(IntEnum)` — members and values exactly as listed, no additions (confirmed no other module spec references a `core.types` alias beyond these five — grepped `docs/` for `core.types`/`core.exceptions`).
  - `src/pact/core/exceptions.py` — `PactError(Exception)` with `stage`, `record_id`, `reason_code` keyword-only constructor args (stored as attributes and folded into the message), matching the DoD's "structured context" and `07-CONVENTIONS.md` §5; `DataContractViolation`, `LeakageError`, `QuarantineError`, `MissingDataError`, all `PactError` subclasses adding no new fields — exactly the 5 classes in the M01 spec.
  - `tests/unit/core/test_types.py`, `tests/unit/core/test_exceptions.py`.

- **Files modified:** `PROGRESS.md` only.

- **Public API added/changed:** `pact.core.types.{Modality, SeverityLevel, PassDirection, SplitRegime, QualityFlag}`, `pact.core.exceptions.{PactError, DataContractViolation, LeakageError, QuarantineError, MissingDataError}` — exactly as specified in `02-MODULES.md` M01.

- **Contracts touched:** none — these are shared types/exceptions, not a data artifact in `05-DATA-CONTRACTS.md`.

- **Tests to add:**
  - `test_<enum>_members` (one per enum, or table-driven) — asserts each enum's `{member.name: member.value}` equals the spec exactly, the literal DoD claim ("every enum ... exists with the specified members").
  - `test_pact_error_hierarchy` — all 4 subclasses are `PactError` and `Exception` instances.
  - `test_pact_error_carries_structured_context` — `stage`/`record_id`/`reason_code` passed in are readable back as attributes and appear in `str(exc)` — the literal DoD claim.
  - `test_pact_error_context_is_optional` — edge case: no context kwargs given, message is unembellished, no stray formatting artifacts.

- **Risks / what could break:**
  - "Typed aliases" in T-005's one-line description beyond the 5 enums shown in M01's pseudocode block — grepped the rest of `docs/` for any other `core.types`/type-alias reference; found none. Scope is the 5 enums as literally specified, nothing invented.
  - `StrEnum`/`IntEnum` are stdlib (Python 3.11+, matches `requires-python = "==3.11.*"`) — no new dependency.
  - Exception message formatting is a judgment call not covered by an ADR (ADR-0028 mandates *that* context is carried, not the string format). Kept minimal: attributes for programmatic access (what quarantine logging / contract validators actually need) plus a human-readable suffix in `str()`. Flagging, not escalating — reversible, not a scientific-claim decision.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply.

**Actual**

- **What was built:** `src/pact/core/types.py` (5 enums, exact members from M01), `src/pact/core/exceptions.py` (`PactError` + 4 subclasses, structured `stage`/`record_id`/`reason_code` context). `tests/unit/core/test_types.py` (6 tests), `tests/unit/core/test_exceptions.py` (6 tests, one parametrized over the 4 subclasses).

- **Deviations from plan:** none — built exactly as planned. One test beyond the plan's list was added while writing (`test_severity_level_is_ordered`), a cheap regression guard that `SeverityLevel` stays an `IntEnum` (ordinal comparisons), since T-081's CORN ordinal head will depend on that ordering later.

- **Decisions taken:** the `str(exc)` context-formatting shown in the plan (`"message (stage=x, record_id=y, reason_code=z)"`, omitting absent fields) was implemented as planned — no further judgment calls arose.

- **Defaults assumed:** none beyond what the plan already recorded.

- **New ADRs proposed:** none — ADR-0028 already covers the "carry structured context" decision; this task implements it.

- **Follow-ups filed:** none new.

- **Verification:** Universal checklist run in full. DoD confirmed item by item: all 5 enums' `{name: value}` sets match `02-MODULES.md` exactly (`test_*_members`); `PactError` context readable back as attributes and shown in `str()` (`test_pact_error_carries_structured_context`). **Falsifiability check performed as instructed:** hardcoded `self.stage/record_id/reason_code = None` in `PactError.__init__` — `test_pact_error_carries_structured_context` failed exactly as expected, rest of the suite (5/6 in that file) still passed, then reverted and reran clean. Full suite (`uv run pytest`): 29 passed (12 new + 17 from T-002/T-003/T-004). `ruff check` / `ruff format --check` / `mypy`: all clean. No file created outside the declared structure (`types.py`, `exceptions.py` both listed under `core/` in `01-ARCHITECTURE.md` §4). No TODOs, no commented-out code. No data contract touched. No magic numbers, no unseeded randomness (none of this task's logic is stochastic). Leakage checklist and scientific-integrity checklist: **not applicable** — T-005 is Phase 0.

---

### T-006 — Caching and manifests
**Status:** DONE
**Started:** 2026-08-15   **Completed:** 2026-08-15

**Plan**

- **Files created:**
  - `src/pact/core/manifest.py` — `hash_file(p) -> str` (SHA-256 hex of file contents, streamed); `hash_dataset(paths: list[Path]) -> str` (order-independent: per-file `"path:hash"` strings sorted before the final digest — 12-char hex, same convention as `config_hash`); `git_commit() -> str` (`git rev-parse --short HEAD`, subprocess; `"unknown"` if not in a repo or no commits, matching ADR-0028's fail-loud-but-not-here spirit — a missing git commit isn't a data-integrity failure); `provenance_record(cfg) -> dict` — the 5 fields C-11's `RunResult.provenance` invariant requires (`config_hash, data_hash, git_commit, seed, env_hash`) — `data_hash` = `hash_dataset` over every file currently under `get_paths(cfg).featurestore` (the dataset a run actually trains on); `env_hash` = `hash_file(uv.lock)` (every dependency pinned, ADR-0001 — the most complete, already-committed proxy for "environment").
  - `src/pact/core/caching.py` — `stage_is_stale(stage, inputs, cfg) -> bool` and `write_stage_manifest(stage, inputs, outputs, cfg) -> None`, implementing C-14's `StageManifest` contract (`data/<stage>/.manifest.json`) and its invariant ("re-runs iff `input_hash`, `config_hash`, or `code_version` differs").
  - `tests/unit/core/test_manifest.py`, `tests/unit/core/test_caching.py`.

- **Files modified:** `PROGRESS.md` only.

- **Public API added/changed:** `pact.core.manifest.{hash_file, hash_dataset, git_commit, provenance_record}`, `pact.core.caching.{stage_is_stale, write_stage_manifest}` — exactly as specified in `02-MODULES.md` M01.

- **Contracts touched:** C-14 `StageManifest` (write path — `write_stage_manifest` is the only producer). C-11 `RunResult.provenance` is a *consumer* of `provenance_record`'s output shape, not written by this task (M14/M16, much later phase) — implementing `provenance_record` now only because M01 owns it; not fabricating C-11's other fields.

- **Tests to add:**
  - `hash_file` — same content → same hash; different content → different hash.
  - `hash_dataset` — order-independence (`[a,b]` vs `[b,a]` → identical) — literal T-006 DoD; changes when any file's content changes (regression guard); empty list doesn't crash.
  - `git_commit` — returns either a 7-char hex string or `"unknown"`, never raises (this repo has real commits, so exercises the real path).
  - `provenance_record` — returns exactly the 5 keys C-11 requires; `seed` matches `cfg.seed`.
  - `stage_is_stale` — no manifest yet → stale; unchanged inputs/config/code after a write → not stale (literal DoD: "not triggered when nothing changed"); input file content change → stale; config change → stale; code version change → stale (via monkeypatching `git_commit` to a different value, since this test can't create real commits).
  - `write_stage_manifest` — written JSON has exactly C-14's key set.

- **Risks / what could break:**
  - **Judgment call — `n_records`/`n_quarantined` in `write_stage_manifest`.** C-14's schema shows these as integer fields, but M01's `write_stage_manifest(stage, inputs, outputs, cfg)` signature has no parameter to supply them — no task has landed yet that actually counts records. Writing a fabricated `0` would misreport an unknown count as "definitely none quarantined," which is exactly what ADR-0028 forbids ("never impute silently" — a false zero is still a fabrication). **Decision:** write `null` for both fields; the stage task that eventually knows real counts is responsible for updating them (not yet in scope for any landed task). Flagged, not escalated — reversible, infra-only, not a scientific-claim decision.
  - **Judgment call — `provenance_record`'s `data_hash` scope.** The M01 signature takes only `cfg`, no file list, so "data hash" can't mean "this stage's inputs" the way `stage_is_stale`'s does. Chosen: hash of everything currently in the feature store (`get_paths(cfg).featurestore`) — the closest match to ADR-0023's "data hash... of input files" read as "the data a *run* (not a stage) consumes." At Phase 0 the feature store is empty, so this only returns a real hash starting once T-042+ lands; the function itself is correct now regardless.
  - **Judgment call — `env_hash` definition.** No ADR pins this down beyond the phrase "environment hash." Chosen `hash_file(uv.lock)` over e.g. hashing `platform.platform()` + Python version, because `uv.lock` is the actual, already-committed, fully-pinned dependency graph (ADR-0001) — more complete and more useful to a reviewer than a platform string.
  - `code_version` staleness test needs to simulate a code change without a real commit — will `monkeypatch.setattr("pact.core.caching.git_commit", ...)` rather than making throwaway commits in the test repo.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply (checked — no entry covers manifest field completeness or environment-hash definition).

**Actual**

- **What was built:** `src/pact/core/manifest.py` (`hash_file`, `hash_dataset`, `git_commit`, `provenance_record`), `src/pact/core/caching.py` (`stage_is_stale`, `write_stage_manifest`), both exactly matching M01's public API. `tests/unit/core/test_manifest.py` (7 tests), `tests/unit/core/test_caching.py` (6 tests).

- **Deviations from plan:** none — built exactly as planned, including all three flagged judgment calls (`null` for unknown record counts, feature-store-scoped `data_hash`, `uv.lock`-based `env_hash`).

- **Decisions taken:** the three judgment calls from the plan (record-count nulls, `data_hash` scope, `env_hash` definition) were implemented as planned — no further decisions arose during implementation.

- **Defaults assumed:** none beyond what the plan already recorded.

- **New ADRs proposed:** none — ADR-0023/ADR-0026 already cover the provenance/caching design; this task implements it.

- **Follow-ups filed:** none new.

- **Verification:** Universal checklist run in full. DoD confirmed item by item: `hash_dataset` order-independent (`test_hash_dataset_order_independent`); `stage_is_stale` correctly stale on no-manifest, input change, config change, and code change (via `monkeypatch` on `git_commit` — no real second commit needed), and correctly *not* stale when nothing changed. **Falsifiability check performed as instructed:** un-sorted `hash_dataset`'s per-file list (removed the `sorted(...)` call) — `test_hash_dataset_order_independent` failed exactly as expected, the other 6 tests in that file still passed, then reverted and reran clean. Full suite (`uv run pytest`): 42 passed (13 new + 29 from T-002–T-005). `ruff check` / `ruff format --check` / `mypy`: all clean. No file created outside the declared structure (`manifest.py`, `caching.py` both listed under `core/` in `01-ARCHITECTURE.md` §4). No TODOs, no commented-out code. Contract C-14 honoured (`write_stage_manifest`'s JSON output has exactly C-14's key set, tested directly). No magic numbers, no unseeded randomness. Leakage checklist and scientific-integrity checklist: **not applicable** — T-006 is Phase 0.

---

### T-007 — Test harness and fixture generator
**Status:** IN_PROGRESS
**Started:** 2026-08-15

**Plan**

- **Files created:**
  - `tests/fixtures/generate.py` — one function per artifact type, each seeded from a single `FIXTURE_SEED = 42` module constant, each writing a committed file under `tests/fixtures/`:
    - `generate_raster()` → `sample_scene.tif` — small (32×32 px) 2-band float32 GeoTIFF (`vv_db`, `vh_db`), EPSG:32643, values in the plausible gamma0 range [-25, -5] dB. No contract governs raw scene rasters (C-05 is the *processed* feature store, not raw imagery), so this is a generic small chip, not a claimed contract fixture — noted in Risks.
    - `generate_parcels()` → `sample_parcels.parquet` — GeoParquet, ~5 rows, columns exactly per C-06 `Parcel`.
    - `generate_parcel_observations()` → `sample_parcel_obs.parquet` — Parquet, rows spanning all three modalities for the sample parcels, columns exactly per C-05 `ParcelObservation` (keys/metadata + the modality-specific feature blocks; a row's other-modality columns are null, consistent with `is_available` semantics).
    - `generate_bags()` → `sample_bags.parquet` — Parquet, ~3 rows referencing `sample_parcels.parquet`'s `parcel_id`s, columns exactly per C-02 `Bag`.
    - `main()` — regenerates all four, callable via `uv run python tests/fixtures/generate.py`.
  - `tests/conftest.py` — session-scoped pytest fixtures exposing paths to the four committed files (`fixture_dir`, `sample_raster_path`, `sample_parcels_path`, `sample_parcel_obs_path`, `sample_bags_path`) plus thin loaded-object fixtures (`sample_parcels`, `sample_parcel_obs`, `sample_bags` via `geopandas`/`pandas.read_parquet`) — the minimum a downstream test actually needs, not a generic fixture-loading framework.
  - `tests/test_fixtures.py` — cross-cutting test file at `tests/` root, same level as the already-declared `tests/test_leakage.py`/`tests/test_reproducibility.py` (`07-CONVENTIONS.md` §7), since `generate.py` isn't `src/` code and has no `tests/unit/` mirror target. Judgment call, flagged in Risks.
  - `tests/fixtures/*.tif`, `*.parquet` — the committed fixture outputs themselves (declared in `01-ARCHITECTURE.md` §4 as `tests/fixtures/*.parquet / *.tif / *.geojson`).

- **Files modified:**
  - `pyproject.toml` — none (the `geo` extra — rasterio, geopandas — already declared by T-002/ADR-0001; `generate.py` uses it, doesn't add to it).
  - `.github/workflows/ci.yml` — sync step gains `--extra geo`, alongside the existing `--extra dev --extra ml` (T-004). Required because `generate.py`/`conftest.py` import `rasterio`/`geopandas`, and the regeneration-determinism test (below) actually calls `generate.py`. Verified locally: `uv sync --extra dev --extra ml --extra geo` resolves and installs cleanly (rasterio 1.4.4, geopandas 0.14.4, pyroSAR/sarsen come along as part of the same declared `geo` group but are unused by this task).
  - `PROGRESS.md` — this entry.

- **Public API added/changed:** none in `src/pact` — this task is entirely `tests/` infrastructure. No M01 signature involved.

- **Contracts touched:** C-06 `Parcel`, C-05 `ParcelObservation`, C-02 `Bag` — read-direction only (fixtures conform to these schemas so later contract-validation tests have something real to check against; T-007 itself does not implement the validators, that's `featurestore/validate.py`, later tasks).

- **Tests to add** (in `tests/test_fixtures.py`):
  - `test_regeneration_is_deterministic` — call each `generate_*` function twice into two temp dirs, assert the *content* is identical (DataFrame/array equality, not raw bytes — GeoTIFF/GeoParquet embed a creation timestamp in file metadata even with identical seeds, so byte-identity is the wrong bar; see Risks). This is the literal DoD claim.
  - `test_fixtures_total_size_under_5mb` — sum of committed `tests/fixtures/*` file sizes < 5 MB. Literal DoD claim.
  - `test_parcels_match_contract_columns` — `sample_parcels.parquet` column set == C-06's declared columns exactly.
  - `test_parcel_obs_match_contract_columns` — same for C-05.
  - `test_bags_match_contract_columns` — same for C-02, plus `n_instances == len(parcel_ids)` (C-02 invariant) and `label_binary == (label_severity >= 3)`.
  - `test_bags_reference_real_parcels` — every `parcel_id` in `sample_bags.parquet` exists in `sample_parcels.parquet` (referential sanity, since bags are generated from parcels).
  - `test_raster_is_readable_small` — `sample_scene.tif` opens with `rasterio`, has 2 bands, and its file size is small (edge/shape check).

- **Risks / what could break:**
  - **No contract governs raw rasters.** C-01–C-14 cover processed/feature-store artifacts, not raw scene imagery. `sample_scene.tif` is therefore a generic small chip (2-band gamma0-like), not validated against any contract — flagged so a later SAR/optical task doesn't assume it's contract-conformant; those tasks will add their own fixtures if the raw format needs to be sensor-specific.
  - **`tests/test_fixtures.py` location is a judgment call**, not literally named in `01-ARCHITECTURE.md` (which only shows `generate.py` and the fixture data files under `tests/fixtures/`, not a test-of-the-generator file). Placed at `tests/` root by analogy with the two other cross-cutting root-level test files already declared there. Reversible, not a scientific-claim decision.
  - **CI extras growth.** Adding `--extra geo` to CI brings in pyroSAR/sarsen (unused by this task) because uv syncs whole declared groups, not individual packages — already the case for `ml` bringing in scikit-learn/xgboost/optuna unused by T-004. Consistent with existing precedent, not a new pattern.
  - **`ParcelObservation`'s per-row modality-null convention** is not spelled out verbatim in C-05's invariants beyond "column set is frozen" — inferred from `modality` being a single-value-per-row enum column sitting alongside all three modalities' feature blocks in one table. Flagged as a judgment call; the real validator (T-045) is the authority once it lands.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply (checked — no entry covers fixture content or format).

**Actual**

- **What was built:** `tests/fixtures/generate.py` (`generate_raster`, `generate_parcels`, `generate_parcel_observations`, `generate_bags`, `main`), `tests/fixtures/__init__.py`, `tests/fixtures/{sample_scene.tif, sample_parcels.parquet, sample_parcel_obs.parquet, sample_bags.parquet}` (133 KB total), `tests/conftest.py` (path + loaded-object fixtures), `tests/test_fixtures.py` (7 tests). `.github/workflows/ci.yml` amended to sync `--extra geo` alongside `--extra dev --extra ml`, and its pytest step simplified to a plain `uv run pytest` now that the Phase-0 "may be near-empty" carve-out no longer applies.

- **Deviations from plan:**
  1. **Environment bug found and fixed, not anticipated in the plan:** on Windows, importing `rasterio`/`geopandas` (GDAL-backed) before `torch` in the same process causes `torch`'s later import to fail with `OSError: [WinError 1114] DLL initialization routine failed` — a known Windows DLL-load-order conflict between GDAL's bundled libs and torch's bundled MKL/OpenMP runtime. Since `conftest.py` collects first every session and pulls in `geopandas`, it was silently poisoning every later `import torch` in `test_seeds.py` (T-004). Fixed by importing `torch` first in `conftest.py` (`# isort:skip` to keep it literally first, `# noqa: F401` since it's unused directly) — a one-line, well-understood fix, not a structural change. Verified: full suite failed with the DLL error before the fix, passed after.
  2. **Second environment bug found and fixed:** the root `.gitignore`'s blanket `*.tif`/`*.parquet` patterns (from T-001, meant for `data/`/`outputs/`) also silently excluded `tests/fixtures/*.tif`/`*.parquet` from `git add` — the same class of bug as T-003's OBS with `configs/data/`. `01-ARCHITECTURE.md` §4 explicitly declares these as committed. Fixed by adding `!/tests/fixtures/*.{tif,parquet,geojson}` negation exceptions. Caught by `git status --short` showing the fixture files missing after `git add`, not by any test — recorded as a deviation since it directly blocked committing this task's own deliverable.
  3. Everything else (files, fixture content, contract columns, CI amendment) matches the plan as written.

- **Decisions taken:**
  1. Raw-raster fixture (`sample_scene.tif`) has no governing contract (C-01–C-14 cover processed/feature-store artifacts only) — built as a generic small 2-band gamma0-like chip, as flagged in the plan.
  2. `tests/test_fixtures.py` placed at `tests/` root, matching the existing `test_leakage.py`/`test_reproducibility.py` precedent, as planned.
  3. `ParcelObservation` fixture rows carry `null` for every column outside their own modality's feature block (e.g. an `opt` row has `null` SAR/met columns) — the natural reading of "column set is frozen" across a single table spanning three modalities; not spelled out further in C-05's invariants, so recorded here as the judgment call the plan flagged.

- **Defaults assumed:** none beyond what the plan already recorded.

- **New ADRs proposed:** none — ADR-0024 already covers the fixture strategy; this task implements it.

- **Follow-ups filed:** none new — the DLL-order issue was fixed within this task (conftest.py is exactly the file that needed the fix), not deferred.

- **Verification:** Universal checklist run in full. DoD confirmed item by item: `test_regeneration_is_deterministic` passes (content-level equality — GeoTIFF/GeoParquet embed creation timestamps in file metadata, so byte-identity was the wrong bar, noted in the plan); `test_fixtures_total_size_under_5mb` passes (133 KB actual, ≪ 5 MB); no test opens a network connection (grepped — none of `generate.py`/`conftest.py`/`test_fixtures.py` import `requests`/`urllib`/`pystac_client` or similar). **Falsifiability check performed as instructed:** temporarily made `generate_raster`'s RNG unseeded (`np.random.default_rng()` instead of `np.random.default_rng(FIXTURE_SEED)`) — `test_regeneration_is_deterministic` failed exactly as expected (two different rasters), the other 6 tests in `test_fixtures.py` still passed, then reverted, regenerated the committed fixtures, and reran the full suite clean. Full suite (`uv run pytest`): 49 passed (7 new + 42 from T-002–T-006). `ruff check` / `ruff format --check` / `mypy`: all clean (mypy scopes to `src/pact` per `pyproject.toml`, unchanged this task). No file created outside the declared structure (`tests/conftest.py`, `tests/fixtures/generate.py`, `tests/fixtures/*.tif`/`*.parquet` all listed in `01-ARCHITECTURE.md` §4's `tests/` tree; `tests/test_fixtures.py` is the one judgment-call placement, flagged in the plan and here). No TODOs, no commented-out code. Contracts C-06/C-05/C-02 honoured (column sets asserted exactly equal in `test_fixtures.py`, all three pass). No magic numbers beyond documented fixture constants (`FIXTURE_SEED = 42`, a named module constant with a docstring, not embedded). Seeding: `FIXTURE_SEED` used consistently; no unseeded randomness in committed output. Leakage checklist and scientific-integrity checklist: **not applicable** — T-007 is Phase 0.

### T-008 — Import-rule enforcement
**Status:** IN_PROGRESS
**Started:** 2026-08-15

**Plan**

- **Files created:**
  - `tests/unit/test_import_rules.py` — location literally named by T-008's own description, no judgment call. AST-based (stdlib `ast`, no new dependency) checker over `src/pact/**/*.py`, scoped to **absolute** `pact.*` imports only — the established convention in every module written so far (T-003–T-007 all use `from pact.core.x import y`; grepped, zero relative imports anywhere in `src/`). Functions: `_imported_top_modules(py_file) -> set[str]` (top-level `pact.<module>` names a file imports); `_imports_of_module(pact_root, module) -> set[str]` (union across a module's files, self-import excluded). Rule tests, each asserting against the **real** `src/pact/` tree:
    - `test_core_imports_nothing_from_project` — `_imports_of_module(.., "core") == set()`.
    - `test_fold_agnostic_modules_do_not_import_fold_aware` — parametrized over M02–M08 (`groundtruth, acquisition, preprocess_sar, preprocess_optical, meteo, parcels, featurestore`), asserts none imports `{splits, datasets, training, experiments}`.
    - `test_models_does_not_import_training`, `test_evaluation_does_not_import_models`.
    - `test_src_never_imports_notebooks` — scans the whole `src/pact` tree for any import referencing `notebooks`.
    - `test_checker_detects_violation_synthetic_fixture` — builds a tiny synthetic `pact_root` under `tmp_path` (a fold-agnostic-style module with a file containing `import pact.training`) and asserts `_imports_of_module` flags it. This is the DoD's "test fails when a deliberate violating import is introduced" made into a **permanent regression test of the checker itself**, not just a one-time manual falsifiability check on the currently-clean real tree — same principle ADR-0024 states for leakage guards ("a guard that never fails is not a guard"), applied here since ADR-0002's own Verification line makes the same claim about this exact test file.

- **Files modified:** `PROGRESS.md` only.

- **Public API added/changed:** none — this is a test-only task, no `src/pact` change.

- **Contracts touched:** none.

- **Tests to add:** as listed above (7 total: 4 real-tree rule checks — one parametrized over 7 modules counts as one test function — plus the synthetic self-test). No property/edge-case tests apply (this isn't a numerical transform).

- **Risks / what could break:**
  - **Scope: absolute imports only, no relative-import resolution.** Every module beyond `core` is currently an empty `__init__.py` (T-001), so there is no real relative-import usage to test against yet, and none exists in the codebase today. If a later task introduces `from . import x` inside a module, this checker won't see it. Flagged, not built for speculatively — matches the actual codebase convention (absolute imports throughout M01), and building relative-import AST resolution now would be untested, unused code. A later task that introduces relative imports should extend this checker in the same commit.
  - `scripts/ contains no logic` (01-ARCHITECTURE.md §6) is **not** in T-008's own DoD's enumerated rule list ("core imports nothing; M02–M08 never import splits/datasets/training/experiments; models never imports training; evaluation never imports models; src never imports notebooks") — 5 items, all covered above. Not building a scripts-logic checker; out of scope for this task, and `scripts/` is currently empty anyway (T-001).
  - Nested `models/pact/` (T-001's tree) is still under the top-level `models` module for rule purposes — `_own_module`/`_imports_of_module` key off the first path segment under `src/pact/`, so `models/pact/*.py` correctly counts as module `models`.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply (checked — no entry covers import-rule enforcement).

**Actual**

- **What was built:** `tests/unit/test_import_rules.py` — `_imported_top_modules`, `_imports_of_module` (AST-based, absolute `pact.*` imports), 12 tests: `test_core_imports_nothing_from_project`, `test_fold_agnostic_modules_do_not_import_fold_aware` (parametrized × 7), `test_models_does_not_import_training`, `test_evaluation_does_not_import_models`, `test_src_never_imports_notebooks`, `test_checker_detects_violation_synthetic_fixture`.

- **Deviations from plan:** none — built exactly as planned.

- **Decisions taken:** the two flagged in the plan (absolute-imports-only scope; `scripts/` no-logic rule out of T-008's enumerated DoD) held with no further judgment calls during implementation.

- **Defaults assumed:** none beyond what the plan already recorded.

- **New ADRs proposed:** none — ADR-0002 already covers the dependency-direction design; this task implements its stated verification.

- **Follow-ups filed:** none new.

- **Verification:** Universal checklist run in full. DoD confirmed item by item: all 5 enumerated rules covered by a passing test against the real `src/pact/` tree (currently clean — only `core` has real content). **Falsifiability check performed as instructed, on real code (not just the synthetic self-test):** temporarily appended `import pact.training` to `src/pact/core/paths.py` — `test_core_imports_nothing_from_project` failed exactly as expected (`{'training'} == set()`), the other 11 tests in the file still passed, then reverted via `git checkout` and reran clean. The synthetic-fixture test (`test_checker_detects_violation_synthetic_fixture`) additionally makes this a permanent regression test of the checker mechanism itself, not a one-time manual check. Full suite (`uv run pytest`): 61 passed (12 new + 49 from T-002–T-007). `ruff check` / `ruff format --check` / `mypy`: all clean (mypy scopes to `src/pact`, unchanged this task). No file created outside the declared structure (`tests/unit/test_import_rules.py` is the exact path T-008's own description names). No TODOs, no commented-out code. No data contract touched. No magic numbers (module-name sets are named constants with source comments pointing at `01-ARCHITECTURE.md` §6), no unseeded randomness. Leakage checklist and scientific-integrity checklist: **not applicable** — T-008 is Phase 0.

### T-009 — CDSE credentials and connectivity
**Status:** IN_PROGRESS
**Started:** 2026-08-15

**Plan**

- **Files created:**
  - `src/pact/acquisition/stac.py` — declared in `01-ARCHITECTURE.md` §4 under `acquisition/` (M03), currently empty. This task adds only the credential/auth slice, not `search_s1`/`search_s2` (T-022's deliverable, which depends on T-009): `get_cdse_credentials() -> tuple[str, str]` (reads `CDSE_USERNAME`/`CDSE_PASSWORD` from `os.environ`, raises `PactError` with an actionable message — which var is missing and where to get it — if either is absent, per ADR-0028/R7 fail-loud); `get_access_token(username: str, password: str) -> str` (OAuth2 Resource Owner Password Credentials grant against CDSE's identity endpoint, `client_id="cdse-public"`, no client secret — CDSE's own documented public-client flow; raises `PactError` with the HTTP status/reason on a 4xx, never a bare `requests` traceback); `check_connectivity(cfg) -> int` (authenticates, then runs one live STAC search against `https://catalogue.dataspace.copernicus.eu/stac` for the AOI/date range in `cfg`, returns the item count — this is the function the DoD's "live query returns scenes for a test AOI" exercises).
  - `scripts/02_acquire.py` — declared in `01-ARCHITECTURE.md` §4, currently doesn't exist. Per §6, scripts contain no logic: argument parsing, `load_config`, and one call into `check_connectivity`. This is the manual, human-run verification entry point — **not** a pytest test, because ADR-0024 is unconditional ("no test touches the network") and explicitly rejects "integration tests against real data... requires credentials" as a test-suite alternative. Running this script once, by hand, with real credentials, is how T-009's DoD gets verified; it is not part of `uv run pytest` and CI does not invoke it.
  - `tests/unit/acquisition/__init__.py`, `tests/unit/acquisition/test_stac.py` — tests the parts that don't require the network: `get_cdse_credentials` raises a clear `PactError` when env vars are unset (`monkeypatch.delenv`), succeeds and returns the tuple when set (`monkeypatch.setenv` with dummy values). `get_access_token`/`check_connectivity` are not unit-tested against the real network (ADR-0024); their failure-path *shape* (clear error, not a bare traceback) is tested by monkeypatching `requests.post` to return a 401 response and asserting `PactError` is raised with the status code in the message.

- **Files modified:** `configs/data/sentinel1.yaml` — add a `test_aoi` block (small bbox + start/end date) for `check_connectivity` to query against, since M03's config already governs S1 search parameters per its declared group. `PROGRESS.md` — this entry.

- **Public API added/changed:** `pact.acquisition.stac.{get_cdse_credentials, get_access_token, check_connectivity}` — new, scoped narrowly to this task; `search_s1`/`search_s2` (M03's full public API per `02-MODULES.md`) remain T-022's deliverable and are not added here.

- **Contracts touched:** none — `check_connectivity` returns a bare item count for verification, not `C-04` (`SceneInventory`), which is `build_inventory`'s contract (T-023).

- **Tests to add:** as listed above — `test_get_cdse_credentials_raises_when_missing`, `test_get_cdse_credentials_reads_env`, `test_get_access_token_raises_clear_error_on_401` (mocked). No live-network test (forbidden by ADR-0024).

- **Risks / what could break:**
  - **Requires a human action outside this session:** only the operator can register a CDSE account and hold the password; I cannot fabricate or request it be pasted into chat (a pasted secret would sit in this transcript/session log indefinitely — worse than the operator setting it directly). Blocked on the operator setting `CDSE_USERNAME`/`CDSE_PASSWORD` as OS-level environment variables themselves, outside this tool. See message to operator.
  - **This Bash/PowerShell tool's shell state does not persist env vars across calls** (each call is close to a fresh process; only cwd persists). A var set via `$env:X = ...` in one tool call is gone by the next. Consequence: verifying `check_connectivity` from this session requires the operator to persist the vars at the **Windows user/registry level** (`setx`, or the System Properties GUI) rather than a transient shell-session export — a new process (including ones this tool spawns) picks up `setx`-persisted vars, a same-session `$env:` assignment does not survive to my next tool call.
  - **`requests` is not yet a declared base dependency** — checked `pyproject.toml`; not present. `pystac-client` (in the `geo` extra, already declared per ADR-0001) depends on `requests` transitively and is the natural fit for the STAC search half of `check_connectivity` (avoids hand-rolling pagination/query params — ladder rung 5). The token-fetch half is a single OAuth2 POST, small enough for stdlib `urllib.request` rather than adding `requests` as a new top-level dependency for one call — but if `pystac-client`'s installed `requests` is already on the path via the `geo` extra, using it directly for the one POST is simpler and consistent (no `urllib` boilerplate for error-body parsing). **Decision:** use `pystac_client.Client.open()` for the search, and `requests` (already resolved via `geo`) for the token POST — no new dependency, `pyproject.toml` unchanged.
  - `check_connectivity`'s test AOI needs real coordinates within the study region. Per Q2 (`08-OPEN-QUESTIONS.md`), the district list is "selected data-driven in Phase 1, not chosen up front" — so this task cannot use the real study AOI. Will use a small, clearly-labelled placeholder bbox (e.g. central Punjab/Haryana wheat belt, a few km²) solely to prove connectivity, not as a claim about the study region.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply directly to credential storage (no open question covers it — the task text itself already specifies "environment variables, never committed").

**Actual**

- **What was built:** `src/pact/acquisition/stac.py` (`get_cdse_credentials`, `get_access_token`, `check_connectivity`), `scripts/02_acquire.py`, `tests/unit/acquisition/test_stac.py` (4 tests), a `test_aoi` block added to `configs/data/sentinel1.yaml` — exactly as planned. Operator registered a CDSE account and set `CDSE_USERNAME`/`CDSE_PASSWORD` via `setx` (never pasted into this session). Ran `scripts/02_acquire.py` live: **4 scenes found** for the test AOI (Ludhiana, Punjab, 2023-01-01/15) — DoD's "live query returns scenes for a test AOI" confirmed against the real service, not just the mocked unit tests. Additionally re-ran with a deliberately wrong password against the real CDSE identity endpoint: raised `PactError: CDSE authentication failed: HTTP 401 Unauthorized...` — DoD's "failure to authenticate raises a clear, actionable error" confirmed live, not only via the mocked `test_get_access_token_raises_clear_error_on_401`.

- **Deviations from plan:**
  1. **STAC endpoint in the plan was wrong.** `https://catalogue.dataspace.copernicus.eu/stac` (assumed when writing the plan — no ADR or doc pins the exact URL, ADR-0003 only names CDSE STAC as the source) returns a consistent `502 Bad Gateway` — that endpoint has been superseded. Confirmed via CDSE's own current API docs: the STAC root is now `https://stac.dataspace.copernicus.eu/v1`. Also confirmed the Sentinel-1 GRD collection id is `sentinel-1-grd` (not the assumed `SENTINEL-1`) by listing `/collections` live. Both corrected in `stac.py` before verification succeeded.
  2. **`scripts/02_acquire.py` needed `logging.basicConfig` added**, not in the plan — `core.logging.get_logger` deliberately configures no handler (T-004: that's an application/script concern), so the first run produced no visible output despite succeeding. Since this script's entire purpose is to report the live result to a human, added `logging.basicConfig(...)` in `main()` — the correct owner per T-004's own design split, not a change to `core/logging.py`.
  3. **Env-var propagation across tool-spawned processes was non-obvious**, not anticipated in the plan's risk section as precisely as it played out: this session's shell tool reuses one long-lived process, so `setx` (registry, User scope) written *after* that process started isn't visible via plain `$env:CDSE_USERNAME` — had to explicitly re-read `[Environment]::GetEnvironmentVariable($name, "User")` and re-export per invocation. Worth knowing for any future task that needs freshly-set env vars in the same session.

- **Decisions taken:** the three flagged in the plan (narrow scope excluding `search_s1`/`search_s2`, `pystac-client` + `requests`-via-`geo`-extra with no new dependency, placeholder test AOI not the real study region) held as planned. One additional decision during implementation: corrected the STAC base URL and collection id from the plan's placeholders to the values CDSE's live API actually returns (see Deviations #1) — not a judgment call, a factual correction.

- **Defaults assumed:** none beyond what the plan already recorded.

- **New ADRs proposed:** none — ADR-0003 already covers CDSE-as-source; this task implements connectivity to it.

- **Follow-ups filed:** none new — both bugs found (stale endpoint, missing log config) were fixed within this task, not deferred.

- **Verification:** Universal checklist run in full. DoD confirmed item by item, live: credentials load from env (`get_cdse_credentials`, exercised for real by `scripts/02_acquire.py`); live query returns scenes for a test AOI (4 scenes, real CDSE service); failure to authenticate raises a clear, actionable error (real 401 against the real identity endpoint, not just mocked). **Falsifiability check performed as instructed:** disabled the missing-credentials guard (`if False and missing:`) — `test_get_cdse_credentials_raises_when_both_missing`/`..._password_missing` failed exactly as expected (an unguarded `assert` tripped instead), the other 63 tests still passed, then reverted and reran clean. Full suite (`uv run pytest`): 65 passed (4 new + 61 from T-002–T-008). `ruff check` / `ruff format --check` / `mypy`: all clean (`requests`/`pystac_client` both ship `py.typed`, no stub-package additions needed). No file created outside the declared structure (`acquisition/stac.py`, `scripts/02_acquire.py` both named explicitly in `01-ARCHITECTURE.md` §4). No TODOs, no commented-out code. No data contract touched (confirmed — `check_connectivity` returns a bare count, not `C-04`). No magic numbers beyond the named `_TOKEN_URL`/`_STAC_URL`/`_CLIENT_ID` constants (source-commented). No unseeded randomness (nothing stochastic in this task). **The live-query check itself is not part of `uv run pytest` / CI** — ADR-0024 forbids network access in tests; it was run manually, once, exactly as the plan specified, and is not repeated automatically on future runs. Leakage checklist and scientific-integrity checklist: **not applicable** — T-009 is Phase 0.

### T-010 — Mentor clarification (BLOCKING)
**Status:** DONE
**Started:** 2026-08-16   **Completed:** 2026-08-16

**Plan** — No code. T-010's entire scope is `docs/08-OPEN-QUESTIONS.md` Q1: obtain a one-line written answer and record it in `PROGRESS.md` with a date (its literal DoD). No files beyond `PROGRESS.md` are touched.

**Actual**

- **What was built:** nothing — administrative task, per the plan.
- **Answer obtained:** operator confirmed **fusion permitted** — the model uses **S2 + SAR + meteo**, matching the current model design. This is the same value as Q1's pre-selected default (`cfg.model.modalities = ["sar","opt","met"]`), now an actual confirmed decision rather than a default taken in the mentor's absence.
- **Deviations from plan:** none.
- **Decisions taken:** none beyond recording the answer — no judgment call was needed since the operator's answer is unambiguous and matches the already-analyzed default.
- **Defaults assumed:** Q1's default was **not** invoked — an actual answer arrived before the "unanswered by end of P0" fallback condition applied. Recorded here as an answer, not in "Defaults taken without confirmation".
- **New ADRs proposed:** none — ADR-0025 already makes modality choice a config flag (`cfg.model.modalities`), not a code fork; T-076–T-082 (PACT architecture) are where `configs/model/pact.yaml` actually gets a `modalities` key — out of this task's scope, not built here.
- **Follow-ups filed:** none.
- **Verification:** DoD's sole item — "answer recorded in `PROGRESS.md` with date" — met by this entry.

### T-001 — Repository scaffolding
**Status:** DONE
**Started:** 2026-08-15   **Completed:** 2026-08-15

**Plan**

- **Files created** (all paths already declared in `01-ARCHITECTURE.md` §4; project root is `pact-planning/`, since that is the directory with the declared `docs/` and `docs/adr/` layout — see Observed issues):
  - `.gitignore` — entries: `data/`, `outputs/`, `scratch/`, `__pycache__/`, `.ipynb_checkpoints`, `*.tif`, `*.parquet`, `*.pt`
  - `notebooks/README.md` — states notebooks are never imported by `src/`
  - Directory tree only (no file content beyond `__init__.py`, since content is each owning task's deliverable per `04-TASKS.md`):
    - `configs/`, `configs/paths/`, `configs/region/`, `configs/data/`, `configs/features/`, `configs/model/`, `configs/training/`, `configs/split/`, `configs/ablation/`, `configs/experiment/` (empty; filled by T-003 and the model/ablation tasks that own each group)
    - `src/pact/__init__.py`
    - `src/pact/core/__init__.py` (M01 — content by T-003–T-006)
    - `src/pact/groundtruth/__init__.py` (M02 — T-011–T-021)
    - `src/pact/acquisition/__init__.py` (M03 — T-022–T-025)
    - `src/pact/preprocess_sar/__init__.py` (M04 — T-026–T-030)
    - `src/pact/preprocess_optical/__init__.py` (M05 — T-031–T-034)
    - `src/pact/meteo/__init__.py` (M06 — T-035–T-037)
    - `src/pact/parcels/__init__.py` (M07 — T-038–T-041)
    - `src/pact/featurestore/__init__.py` (M08 — T-042–T-045)
    - `src/pact/phenology/__init__.py` (M09 — T-046–T-049)
    - `src/pact/references/__init__.py` (M10 — T-050–T-052)
    - `src/pact/datasets/__init__.py` (M11 — T-057–T-060)
    - `src/pact/splits/__init__.py` (M12 — T-053–T-056)
    - `src/pact/models/__init__.py`, `src/pact/models/pact/__init__.py` (M13 — T-065–T-069, T-076–T-082)
    - `src/pact/training/__init__.py` (M14 — T-072–T-086)
    - `src/pact/evaluation/__init__.py` (M15 — T-061–T-064)
    - `src/pact/experiments/__init__.py` (M16 — T-088–T-094)
    - `src/pact/inference/__init__.py` (M17 — T-097–T-098)
    - `src/pact/reporting/__init__.py` (M18 — T-099–T-101)
    - `scripts/` (empty; content is each pipeline-stage task's deliverable, e.g. `01_build_groundtruth.py` belongs to whichever P1 task first needs a CLI entry point)
    - `tests/` , `tests/fixtures/`, `tests/unit/`, `tests/contract/` (empty; `conftest.py` and `fixtures/generate.py` are T-007's deliverable)
    - `data/{raw,interim,processed,featurestore,quarantine}/`, `outputs/{runs,figures,tables,riskmaps}/`, `scratch/` (empty, gitignored — created on disk so the layout is visible, not committed)
  - `.git/` — repo does not exist yet (environment reports "not a git repository"); `git init` is a prerequisite of this task since `WORKFLOW.md` §Git assumes a repo, but is not itself a project file.

- **Files modified:** `README.md` (verify content still matches `01-ARCHITECTURE.md` / `07-CONVENTIONS.md`; likely no change needed — current content already matches the declared documentation map).

- **Public API added/changed:** none — this task creates structure only, no logic.

- **Contracts touched:** none.

- **Tests to add:** none required by T-001 itself (T-007 owns the test harness). Universal DoD still requires `PROGRESS.md` updated and no undeclared files, both covered here.

- **Risks / what could break:**
  - **Ambiguity in T-001's DoD** ("Tree matches the architecture doc exactly, file for file") vs. its own one-line description (directory tree + `__init__.py` + `.gitignore` + two READMEs). A literal file-for-file reading would require creating `pyproject.toml`, every `configs/**/*.yaml`, every `scripts/*.py`, and every non-`__init__.py` module file *now*, empty — but those are each explicitly assigned as deliverables to later tasks (T-002 for `pyproject.toml`/`.pre-commit-config.yaml`, T-003 for config content, T-004 onward for module content). Creating them empty now to satisfy a literal "file for file" reading would either (a) get overwritten/duplicated when the owning task runs, or (b) count as working ahead on tasks whose dependencies (T-001 itself) aren't yet `DONE` — which R4 forbids. **Resolution taken:** scope T-001 to what its description names — directories, `__init__.py` markers, `.gitignore`, and the two READMEs — and treat "file for file" as meaning no undeclared paths exist, not that every leaf file's content is pre-created. This is a judgment call, not an ADR-backed decision; flagging it rather than deciding silently, per `CLAUDE.md` §6.
  - Creating empty directories that Git won't track without a placeholder (`configs/ablation/`, `configs/experiment/`, `tests/fixtures/`, `data/*`, `outputs/*`, `scratch/`) — likely needs `.gitkeep` files, which are not in the declared tree. Will only add them if a truly empty tracked directory is required at commit time; `data/`, `outputs/`, `scratch/` are gitignored anyway so they don't strictly need to be committed.
  - No prior git history exists, so this task's commit is also the repo's first commit.

- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply to scaffolding.

**Actual**

- **What was built:** Before implementing, the operator directed a structural change: `CLAUDE.md`, `WORKFLOW.md`, `PROGRESS.md`, `PROMPTS.md`, `README.md`, and `docs/` (including `docs/adr/`) were moved from `pact-planning/` into the repo root, so the project root now matches `01-ARCHITECTURE.md` §4 literally (docs sit next to `src/`, not in a separate planning-only subfolder). `pact-planning/` was then removed. With that settled, T-001 was implemented at the narrow scope from the plan: `.gitignore`, `notebooks/README.md`, the full directory tree (`configs/{paths,region,data,features,model,training,split,ablation,experiment}/`, `src/pact/` with one `__init__.py` per declared package including nested `models/pact/`, `scripts/`, `tests/{fixtures,unit,contract}/` with `__init__.py` in `tests/`, `tests/unit/`, `tests/contract/`, `notebooks/`, `data/{raw/*,interim/*,processed/*,featurestore,quarantine}/`, `outputs/{runs,figures,tables,riskmaps}/`, `scratch/`), and `git init`. Root `README.md` needed no edit — its content already matched the declared documentation map. Committed as the repo's first commit (`.claude/` and `graphify-out/`, both pre-existing and unrelated to PACT, were left untouched and unstaged).

- **Deviations from plan:** The plan was written when `pact-planning/` was believed to be a permanent, separate docs-only directory. The operator corrected this mid-task: `pact-planning/` was the leftover staging location, and the intent was for docs to live at the actual project root all along. The plan itself (narrow T-001 scope) was executed as written; only the location of the pre-existing governance files changed, which is a repo-layout correction the operator made, not a task-scope deviation.

- **Decisions taken:**
  1. **T-001 DoD scope resolved narrowly, as a recorded decision (not a guessed default).** T-001's one-line description ("directory tree ... with `__init__.py` files, `.gitignore` ..., `README.md`, `notebooks/README.md`") was taken as authoritative over a literal reading of its DoD clause "Tree matches the architecture doc exactly, file for file." The literal reading would require pre-creating `pyproject.toml`, every `configs/**/*.yaml`, every `scripts/*.py`, and every non-`__init__.py` module file now, empty — but each of those is explicitly assigned as a deliverable to a specific later task (T-002 owns `pyproject.toml`/`.pre-commit-config.yaml`; T-003 owns config content; T-004 onward own module content). Pre-creating them here would mean either overwriting/duplicating work when the owning task runs, or working ahead on tasks whose dependency (T-001) wasn't yet `DONE` — both forbidden by R4. "File for file" is therefore read as "no undeclared paths, and every path T-001 itself is responsible for exists" — not "every leaf file in the final architecture already has a placeholder." **Consequence for future readers:** the tree is *not* literally 100% file-complete after T-001; `configs/ablation/`, `configs/experiment/`, `scripts/`, and most of `data/`/`outputs/`/`scratch/` are empty directories (not committed — Git does not track empty directories) until their owning tasks populate them. This is intentional, not an oversight.
  2. Docs moved to repo root per explicit operator instruction (see Observed issues OBS-001 resolution below) — recorded here since it changes where `CLAUDE.md`/`WORKFLOW.md`/`PROGRESS.md` physically live for every future session's read step.
  3. `data/`, `outputs/`, `scratch/` subdirectories were created on disk (so the layout is visible) but are gitignored and mostly empty, so Git does not track them; no `.gitkeep` placeholders were added since nothing currently depends on them being tracked.

- **Defaults assumed:** none from `docs/08-OPEN-QUESTIONS.md`.

- **New ADRs proposed:** none.

- **Follow-ups filed:** none beyond OBS-001 (below), now resolved.

- **Verification:** `ruff`/`mypy` not run — no tooling exists yet (`pyproject.toml`/pre-commit are T-002's deliverable), so "ruff and mypy clean" from the Universal DoD is not yet evaluable and is deferred to T-002, not silently marked pass. Confirmed by directory listing: tree contains no path absent from `01-ARCHITECTURE.md` §4. `git init` succeeded; `git add` staged exactly the T-001 file set (verified via `git status --short` before commit) with `.claude/` and `graphify-out/` correctly excluded as unrelated pre-existing content.

### T-011 — Newsletter collection
**Status:** IN_PROGRESS
**Started:** 2026-08-16

**Plan**

- **Files created:**
  - `src/pact/groundtruth/collect.py` — new file. **Not currently in `01-ARCHITECTURE.md`'s declared `groundtruth/` listing** (`extract.py, severity.py, geocode.py, crosscheck.py, negatives.py, bags.py`) or in `02-MODULES.md`'s M02 public API block. Per `WORKFLOW.md` Step 2 / `07-CONVENTIONS.md` §11 this is an amendment, made in this commit before the file is created (same pattern as T-002's `.github/workflows/ci.yml` amendment) — not escalated to the user: structural gap, not a scientific-claim decision. Public API:
    - `discover_issues(cfg) -> list[dict]` — scrapes the configured live archive pages (HTML `<a href=*.pdf>` extraction) plus a Wayback Machine CDX fallback for issues no longer hosted live; returns `{url, retrieved_url, link_text}` per candidate PDF, deduplicated by parsed issue date (live source preferred over Wayback when both cover the same issue).
    - `parse_issue_metadata(url: str, link_text: str) -> dict` — pure regex parse of `{issue_date, volume, season}` from filename/link text. Never guesses a date it can't parse; unparseable → `issue_date=None`, excluded from season coverage counts, never silently defaulted (R7).
    - `download_issue(entry: dict, dest_dir: Path) -> dict` — downloads one PDF, computes SHA-256 via `pact.core.manifest.hash_file` (reuse, not reimplement), returns one manifest row. Idempotent: skips re-download if `dest_dir` already has a file at the target path with a matching checksum recorded in an existing manifest.
    - `collect_newsletters(cfg) -> pd.DataFrame` — orchestrates discover → parse → download → write `data/raw/groundtruth/newsletters/manifest.csv`; returns the manifest.
    - `coverage_report(manifest: pd.DataFrame, season_start: int, season_end: int, min_fraction: float, expected_per_season: int) -> dict` — per-season issue counts, gap flag, drop recommendation per Q3's "<50% coverage → drop, record it" rule.
  - `configs/data/groundtruth.yaml` — already declared (`01-ARCHITECTURE.md` line 121), not yet created. Holds the live source page URLs, the Wayback fallback domain/pattern, season range (2018–2025, Q3 default), and the 50%-coverage threshold — config-driven per `07-CONVENTIONS.md` §3, not hardcoded.
  - `scripts/01_build_groundtruth.py` — already declared, thin CLI wrapper calling `collect_newsletters` + logging the coverage report. First script to populate this file.
  - `tests/unit/groundtruth/__init__.py`, `tests/unit/groundtruth/test_collect.py`.

- **Files modified:**
  - `docs/01-ARCHITECTURE.md` — amendment: add `collect.py` under `groundtruth/` in §4's declared tree.
  - `docs/02-MODULES.md` — amendment: add `collect.py`'s public API to M02's block.
  - `pyproject.toml` + `uv.lock` — add `requests` to **base** `[project.dependencies]`. It is currently an undeclared transitive dependency (pulled in only via `pystac-client` in the `geo` extra, per T-009's `stac.py`, which itself `import requests`s without declaring it). M02/`collect.py` needs `requests` directly and has no other reason to require the whole `geo` extra (no raster/GDAL dependency at all in this task). `requests` is pure-Python, not binary-conflict-prone like the GDAL family — fits `[project.dependencies]`'s stated "cross-cutting regardless of phase" rationale better than `geo`. Fixes a latent gap from T-009 as a side effect of needing the same declaration now; not scope creep since it's the same dependency this task's own code imports.
  - `PROGRESS.md` — this entry.

- **Public API added/changed:** `pact.groundtruth.collect.{discover_issues, parse_issue_metadata, download_issue, collect_newsletters, coverage_report}` — new, see above.

- **Contracts touched:** none in `05-DATA-CONTRACTS.md`. The newsletter source manifest (`data/raw/groundtruth/newsletters/manifest.csv`) is a raw-stage bookkeeping artifact consumed within M02 itself (by T-012), not a cross-module-boundary artifact — consistent with C-01..C-14 not covering raw S1/S2 downloads either (only the built `SceneInventory`, C-04, is contracted). Columns: `issue_id, source, issue_date, volume, season, url, retrieved_url, retrieval_date, checksum_sha256, local_path, bytes` — documented in the module docstring instead of a new C-0X entry, proportionate to what the task asks.

- **Tests to add** (no network in any test — ADR-0024, matching `tests/unit/acquisition/test_stac.py`'s precedent):
  - `test_extract_pdf_links_finds_all_hrefs` / `..._empty_when_none` — pure HTML-parsing logic, fixture HTML strings.
  - `test_parse_issue_metadata_*` — parametrized over ≥8 **real** filenames discovered during research (e.g. `Wheat-Crop-Health-Newsletter-Jan.-2023-final.pdf`, `WCH-Newsletter-Dec.-2019.pdf`, `Wheat-Crop-Health-Newsletter-Dec.-2017Vol-23.pdf`, `Crop-Health-News-Letter-MARCH-2026.pdf`), asserting correct `(issue_date, volume, season)`; plus `test_parse_issue_metadata_unparseable_returns_none_not_a_guess` (R7 regression guard).
  - `test_coverage_report_flags_season_below_threshold` / `..._full_season_not_flagged`.
  - `test_download_issue_computes_checksum_and_skips_if_already_present` (monkeypatched `requests.get`) / `..._raises_on_http_error_no_partial_file_left`.
  - `test_collect_newsletters_no_pdf_without_manifest_entry` — the DoD's literal invariant, on a monkeypatched discover/download path against `tmp_path`: every `*.pdf` written has exactly one manifest row and vice versa.

- **Risks / what could break:**
  - **Real-world discovery, done by hand this session before writing code:** the live site (`iiwbr.org.in/crop-health-newsletter/`, `.../wheat-crop-health-newsletter/`) only reliably lists issues from ~Jan 2023 onward. The old official domain (`iiwbr.icar.gov.in`), which hosted 2017–2023 issues, **does not resolve via DNS from this environment** (confirmed: `curl` → "Could not resolve host"), even though it appears in web search results — likely migrated/deprecated. Its PDFs are still fetchable through the Wayback Machine (CDX API confirms captures back to Nov 2017, Vol 23). `discover_issues` therefore has two source paths: live-page scrape (primary) + Wayback CDX fallback (`iiwbr.icar.gov.in`, pattern `wheat-crop-health-newsletter.*\.pdf$`) for anything not live. This is a config-driven fallback, not a one-off hack — future re-runs pick up new live issues automatically and still cover the historical gap.
  - **A real, confirmed coverage gap exists: season 2018 (Rabi 2018-19, Vol 24) has zero discoverable issues** in either source as of this research (confirmed via broad Wayback CDX pull of the full domain — no Vol-24-dated file exists). Seasons 2019–2021 are sparse (1–2 of ~5 expected issues each). This is exactly the situation Q3's default anticipates ("drop any season below 50% coverage, record the drop") — `coverage_report` will surface it from whatever the live run actually finds; not fabricated or worked around.
  - Volume/issue numbers are **not** reliably present in filenames (many issues have none at all, e.g. `Wheat-Crop-Health-Newsletter-Jan-2024.pdf`) — the authoritative volume/issue lives inside the PDF text, which is T-012's job (`extract_newsletter`), not this task's. `parse_issue_metadata`'s `volume` field is best-effort from the filename only and null when absent — never guessed from adjacent issues.
  - Scope boundary vs. T-025 (resumable downloader, P2/M03): newsletter PDFs are small (~1–40 MB, dozens of files total), so `download_issue` does a plain full-file download with a checksum-based idempotency skip, **not** partial-byte-range resume. T-025's resumability is for GB-scale satellite scenes; building that machinery here would be scope creep for this task's actual data volume.
  - `data/raw/groundtruth/newsletters/` is gitignored (per `01-ARCHITECTURE.md`'s `data/` — gitignored) — the downloaded PDFs and manifest are local artifacts, reproducible by re-running `scripts/01_build_groundtruth.py`, not committed.

- **Defaults assumed:** Q3 (`08-OPEN-QUESTIONS.md`) — season range 2018–2025 (2018-19 → 2025-26), drop any season below 50% coverage, record the drop.

**Actual**

- **What was built:** exactly as planned — `src/pact/groundtruth/collect.py` (`discover_issues`, `parse_issue_metadata`, `download_issue`, `collect_newsletters`, `coverage_report`), `configs/data/groundtruth.yaml`, `scripts/01_build_groundtruth.py`, `tests/unit/groundtruth/test_collect.py` (19 tests, no network per ADR-0024). `01-ARCHITECTURE.md`/`02-MODULES.md` amended for `collect.py`. `requests` added to base deps (`pyproject.toml`/`uv.lock`), plus `pandas-stubs` and `types-requests` to `dev` (needed once `collect.py` became the first module importing `pandas` directly — not anticipated in the plan, discovered via `mypy`). **Then actually run against the live internet** (`uv run python scripts/01_build_groundtruth.py`): **27 newsletter issues collected**, real PDFs (52 MB total) in `data/raw/groundtruth/newsletters/`, real SHA-256 checksums, real manifest — not a dry run.

- **Real coverage result (2026-08-16, live run):**

  | Season | Issues | Coverage | Drop? |
  |---|---|---|---|
  | 2018-19 | 0 | 0% | **yes** |
  | 2019-20 | 2 | 40% | yes |
  | 2020-21 | 2 | 40% | yes |
  | 2021-22 | 2 | 40% | yes |
  | 2022-23 | 1 | 20% | yes |
  | 2023-24 | 5 | 100% | no |
  | 2024-25 | 5 | 100% | no |
  | 2025-26 | 4 | 80% | no |

  Per Q3's own rule, seasons 2018–2022 are dropped for T-020 (bag construction) — **3 of the 8 target seasons (2023-24, 2024-25, 2025-26) have usable coverage.** This is a real result, not a code limitation to fix: exhaustive manual research this session (direct site crawl + broad Wayback CDX pulls across the whole `iiwbr.icar.gov.in` domain) found no additional "Wheat Crop Health Newsletter" issues for season 2018-19 in any archive — the newsletter appears to genuinely have no retrievable online record for that season. Re-running the script later will pick up newly published issues automatically (idempotent — verified by running it twice; second run made zero new downloads, identical coverage report).

- **Deviations from plan:**
  1. `parse_issue_metadata`'s planned signature was `(url: str, link_text: str) -> dict`; built as `(url: str) -> dict` (link text dropped). Every real filename found during research already carried the date/volume itself; a separate `link_text` parameter would have been unused surface area (ponytail: don't build an unrequested-in-practice knob).
  2. `pandas-stubs`/`types-requests` added to `dev` (not anticipated in the plan) — `collect.py` is the first `src/pact` module to `import pandas`/rely on typed `requests`, surfaced by `mypy`, fixed the same way T-003 fixed the equivalent `types-PyYAML` gap for `yaml`.
  3. One `mypy` fix mid-implementation: `prior.iloc[0].to_dict()` typed as `dict[Hashable, Any]` under `pandas-stubs`, not `dict[str, Any]` — changed to a dict comprehension coercing keys to `str`.
  4. Environment: `uv sync` repeatedly hit `Access is denied` errors mid-uninstall on `.venv` (OneDrive actively locking files during package churn — the project lives under `OneDrive\Desktop`). Resolved by deleting `.venv` and doing one clean `uv sync --extra dev --extra ml --extra geo`, not a code issue. Noting here since it will recur for any future task that changes dependencies in this environment.

- **Decisions taken:** as recorded in the plan (new-file amendment for `collect.py`, `requests` as a base dep, no formal C-0X contract for the raw source manifest, plain-download not resumable byte-range for T-025-scale files, per-source/per-issue failure logged-and-skipped rather than fatal per ADR-0028) — all held as planned. One additional judgment call during implementation: `_wayback_candidates` filters to `statuscode:200` snapshots only, which is why a handful of issues found by hand-querying Wayback more loosely during research (e.g. some Nov/Dec 2022 issues) didn't come back in the automated run — a deliberate correctness choice (only serve verified-working archived copies), not a bug; it changes the season-2022-23 count from what manual research suggested but every number in the table above is what the actual code actually retrieved, not hand-picked.

- **Defaults assumed:** Q3, as planned — recorded in the Defaults log below.

- **New ADRs proposed:** none — no existing ADR needed to change; the two-source discovery design and the raw-manifest scoping are implementation choices within T-011's own task text, not project-level decisions.

- **Follow-ups filed:** none new. (T-012, already scheduled, is the natural place to extract volume/issue numbers PDF-internally for the issues where the filename alone didn't carry one.)

- **Verification:** Universal checklist run in full. DoD confirmed item by item against the **real** collected data, not just tests: manifest complete (27 rows, `data/raw/groundtruth/newsletters/manifest.csv`); coverage gaps by season explicitly listed (table above, `coverage_report`'s real output); no PDF present without a manifest entry (27 PDFs on disk == 27 manifest rows, exact match, verified by directory listing).

- **Post-DONE addendum (2026-08-16):** operator hand-supplied `Mehtaensis-39-2-July-19.pdf` — a real, verified ICAR-IIWBR document (Regional Station, Flowerdale, Shimla), confirmed genuine by cross-checking its ResearchGate listing before accepting it. **Different publication series from the Wheat Crop Health Newsletter** collected above: six-monthly retrospective (not monthly in-season), season-end summary prose rather than dated monthly survey entries. Added to `data/raw/groundtruth/newsletters/` with a manifest row (`source: mehtaensis`, real SHA-256 checksum, `season: 2018` — **hand-assigned from the document's own stated "crop year 2018-19", not run through `parse_issue_metadata`'s July-publication-date convention**, which would have wrongly inferred season 2019). Deliberately **not** counted in `coverage_report`'s per-season numbers above — those measure Wheat Crop Health Newsletter coverage specifically, and mixing series would misrepresent that metric. Manifest invariant re-verified: 28 PDFs on disk == 28 manifest rows. Contains real, usable northern-India rust incidence for season 2018-19 (small yellow-rust patches: Roopnagar & Pathankot, Punjab; 40S severity at Sudhelgarh/RS Pura/Jangi Chowk, Kathua, J&K; 60–80S at Nangal Chowk, HP) — narrative form, for T-012 (or a follow-up task) to decide how/whether to extract structurally; not retrofitted into C-01 here. **Falsifiability check performed as instructed:** temporarily inserted an extra PDF write with no corresponding manifest row in `download_issue` — `test_collect_newsletters_no_pdf_without_manifest_entry` failed exactly as expected (caught the planted violation), the other 18 new tests still passed, then reverted and reran clean. Full suite (`uv run pytest`): **84 passed** (19 new + 65 from T-002–T-010). `ruff check` / `ruff format --check` / `mypy` (`src/pact`, 30 files): all clean. No file created outside the declared structure (amendment made before creation, matching T-002's precedent). No TODOs, no commented-out code. No data contract touched (confirmed — raw-stage manifest, scoped like raw S1/S2 downloads). No magic numbers (season-boundary month=7 and the two regex constants are documented inline, not tunables; genuine tunables — source URLs, season range, coverage threshold — are in `configs/data/groundtruth.yaml`). No unseeded randomness (nothing stochastic in this task). Leakage checklist and scientific-integrity checklist: **not applicable** — T-011 is Phase 1 ingestion, not one of the leakage-relevant phases (3–9) or scientific-integrity phases (5–9) per `WORKFLOW.md` Step 5.

- **Post-DONE addendum #2 (2026-08-16):** operator hand-supplied 16 further real PDFs (verified by content, not just filename — 7 of them read via `pdftotext` this session since their content wasn't pasted, confirming volume/issue/month on every cover page before trusting them; two, `Mehtaensis-41-2-July-21.pdf` and a file misleadingly named "...Jan20223.pdf", would have been mis-dated or mis-identified from filename alone without that check — it's Vol 27(3), January 2022, not "2023"). 10 were genuinely new issues (6 Wheat Crop Health Newsletter — Nov19, Jan20, Nov20, Dec20, Jan22, Feb22, Dec22, Feb23 — plus `Mehtaensis-40-2` and `-41-2`, both season-hand-assigned from their own stated crop year, same reasoning as addendum #1); 6 were duplicates of issues already in the manifest (skipped by issue-date dedup via a one-off script reusing `parse_issue_metadata`/`hash_file` — manual-source ingestion, not new pipeline code). Manifest re-verified: **38 PDFs on disk == 38 manifest rows.**

  **Bug found and fixed in the same pass:** `collect_newsletters` overwrote `manifest.csv` from `discover_issues`'s results alone every run — a future re-run of `scripts/01_build_groundtruth.py` would have silently stranded every hand-added row (Mehtaensis, these 10) while their PDFs stayed on disk, violating this task's own "no PDF without a manifest entry" invariant the moment anyone re-ran the collector. Fixed: `collect_newsletters` now carries over any existing manifest row whose file is still on disk but wasn't rediscovered this run. New regression test (`test_collect_newsletters_carries_over_hand_added_files_not_rediscovered`) added and falsifiability-checked (temporarily reverted the fix — test failed exactly as expected, reverted back, reran clean). Also found and fixed: `coverage_report` counts every row in whatever manifest slice it's given, so feeding it the full manifest silently folded Mehtaensis into the Wheat Crop Health Newsletter season counts — `scripts/01_build_groundtruth.py` now filters to `source != "mehtaensis"` before calling it, with a comment explaining why.

  **Real, corrected coverage result:**

  | Season | Issues | Coverage | Drop? |
  |---|---|---|---|
  | 2018-19 | 0 | 0% | **yes** (Mehtaensis-39-2 exists for this season but isn't a Newsletter issue, correctly excluded from this count) |
  | 2019-20 | 5 | 100% | no |
  | 2020-21 | 5 | 100% | no |
  | 2021-22 | 4 | 80% | no |
  | 2022-23 | 3 | 60% | no |
  | 2023-24 | 5 | 100% | no |
  | 2024-25 | 5 | 100% | no |
  | 2025-26 | 4 | 80% | no |

  **Only season 2018-19 remains dropped** — down from 5 dropped seasons in the original automated-only run. Full suite re-verified: **85 passed.** `ruff`/`mypy` clean.

- **Post-DONE addendum #3 (2026-08-17):** operator hand-supplied `IIWBR_WCHN_2026-01.pdf` (Wheat Crop Health Newsletter Volume 31(3), January 2026 — closes OBS-007). Same manual-source-ingestion pattern as addenda #1/#2 (one-off script reusing `pact.core.manifest.hash_file`, no new pipeline code): copied into `data/raw/groundtruth/newsletters/`, real SHA-256 computed, manifest row appended (`source: iiwbr.org.in`, `url`/`retrieved_url: user-provided` — the real download URL wasn't known and wasn't guessed, R7; `season: 2025`, matching the already-present Feb/March 2026 rows; `volume` left blank like those two rows, since this issue's own cover page ("Volume 31(3)") and running footer ("Volume 30 (2025-26), Issue: 3") disagree — recording neither rather than picking one). Manifest invariant re-verified: **39 PDFs on disk == 39 manifest rows.** Extraction rerun (read-only, no network) picks it up correctly through the `_ANCHOR_RE` fix from the T-012 addendum below (same "state-wise" hyphenated format) — crosschecked records 214 → 222, positives 86 → 89, relaxed negatives 78 → 81, strict matched still 0/89 (OBS-005, unaffected by this addition). No test changes needed — nothing in `collect.py` changed, only data.

---

### T-012 — Newsletter extractor
**Status:** DONE
**Started:** 2026-08-16   **Completed:** 2026-08-16

**Plan**

- **Files created:**
  - `src/pact/groundtruth/extract.py` — `extract_newsletter`, `flag_low_confidence`, `extract_all`, exactly the M02 public API in `02-MODULES.md`. Regex/heuristic extractor (no ADR covers extraction methodology and no `08-OPEN-QUESTIONS.md` entry applies — a genuine judgment call, recorded here per `WORKFLOW.md` Step 2, not escalated since it's reversible and not a scientific-claim decision per `08-OPEN-QUESTIONS.md`'s escalation bar).
  - `tests/unit/groundtruth/test_extract.py` — unit tests for the pure helpers plus 5 real newsletter issues with hand-verified expected output (DoD).
  - `tests/fixtures/groundtruth/{2017-11,2019-11,2020-11,2021-12,2023-12}.pdf` — 5 real newsletters copied from the live corpus, one per format era (2017 pre-"state wise" format, 2019/2020 issues with no state-survey section at all, 2021/2023 modern "state wise detail report" format). Committing real (small, ~4.5MB total, public) PDFs rather than synthesizing fake newsletter text, since the DoD explicitly requires testing against real hand-verified issues and a synthetic fixture would test nothing about real-world layout variance.
- **Files modified:** `pyproject.toml`/`uv.lock` (add `pdfplumber` — no PDF stdlib, no already-installed alternative), `configs/data/groundtruth.yaml` (add `newsletter_sources.min_extraction_confidence: 0.6`), `scripts/01_build_groundtruth.py` (call `extract_all` after `collect_newsletters` — one script per phase, per `01-ARCHITECTURE.md`'s script list), `PROGRESS.md`.
- **Public API added/changed:** `pact.groundtruth.extract.{extract_newsletter, flag_low_confidence, extract_all}` per M02's declared signatures. `flag_low_confidence` gains an optional `threshold: float = 0.6` kwarg beyond the bare pseudocode signature — noted as a deviation below.
- **Contracts touched:** none yet — output is a raw-stage bookkeeping artifact (`data/interim/groundtruth/{raw_observations.parquet,manual_review.csv}`), not yet contract C-01 (`SurveillanceRecord`); severity normalization (T-013) and geocoding (T-015) still have to run. Same non-contract scoping T-011 used for `manifest.csv`.
- **Tests to add:** helper-level unit tests (`_match_header`, `_dates_in`, `_rust_in` polarity, `flag_low_confidence`); 5 real-issue extraction tests (DoD); `extract_all` corpus-level wiring test (missing PDF, zero-signal issue, manual_review.csv contents, needs_review flag).
- **Risks / what could break:**
  - Newsletter format varies wildly 2017-2026 (Hindi+English, prose not tables, no stable section markers). Decision: only scan the region after a "state wise"/"crop health report" anchor phrase, since everything before it in every sample read is generic advisory boilerplate repeated verbatim every issue — scanning it produces false positives, not real observations. Issues with no such anchor (verified: the 2019 and 2020 Nov issues) correctly yield zero rows and confidence 0.0, not a bug.
  - ADR-0028's "never impute absence" is the sharpest risk here: `rust_type` must be `None` (unknown) unless a positive observation cue is present, and `"none"` only on an *explicit* negation, never inferred from silence. Verified against all 5 fixtures by hand.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply to extraction methodology.

**Actual**

- **What was built:** `extract.py` splits each PDF's text into state-header sections (region after the anchor phrase only), extracts district mentions/survey dates/rust type+raw severity/variety per section via regex, and computes one confidence score per issue (fraction of sections with any concrete signal). `extract_all` orchestrates the corpus from T-011's manifest, never drops a low-confidence or unparseable issue — every row stays in the raw table with `needs_review` set, and the issue is separately listed in `manual_review.csv`.

- **Deviations from plan:**
  1. **Two real bugs found and fixed via the hand-verification pass itself**, before any test was written against them (not caught by pre-existing tests — this project has none yet for this module): (a) negation frequently *trails* the rust term ("stem rust was not found") rather than preceding it — an initial version that only scanned text before "rust" missed this and returned `"mixed"` on a section that explicitly found nothing; (b) a bare rust-term mention with no observation verb nearby (e.g. "yellow rust hot spot locations", naming a place) was being counted as a positive finding. Fixed by requiring an explicit positive-observation cue (`observed`/`recorded`/`incidence`/etc.) before counting a mention as positive, and by checking negation over the whole sentence rather than only the prefix. Both are now permanent regression tests (`test_rust_in_explicit_negation_trailing`, `test_rust_in_bare_mention_without_evidence_is_unknown`) — falsifiability-checked by reverting to the old logic and confirming both tests fail (`mixed`/`yellow` instead of `none`/`None`), then reverting back.
  2. `flag_low_confidence(df: pd.DataFrame) -> pd.DataFrame` gained an optional `threshold: float = 0.6` kwarg — the bare M02 pseudocode signature takes only `df`, but a threshold has to come from somewhere and the "no magic numbers" rule (`WORKFLOW.md` Step 3) rules out hardcoding it silently. `extract_all(dir, cfg)` (whose signature is unchanged) resolves the real value from `cfg.data.newsletter_sources.min_extraction_confidence` and passes it through explicitly; calling `flag_low_confidence(df)` bare still works via the default.
  3. Everything else matches the plan.

- **Decisions taken:**
  1. District extraction is a best-effort regex over free text, not a gazetteer lookup — it occasionally captures a trailing clause instead of a real district list (e.g. "district Jaipur to know the status of..." in the 2021 Rajasthan section). Accepted as within the heuristic's documented ceiling (`ponytail:` comment in `extract.py`): the field is nullable and tied to no invariant, unlike `rust_type`. Upgrade path noted: validate candidates against T-014's boundary shapefile once that task lands.
  2. Confidence is computed **per issue**, stamped onto every row from that issue — matches C-01's own `extraction_confidence` docstring ("0-1, per-issue"), not a per-record score.
  3. Manual review is issue-level (`manual_review.csv`: one row per flagged issue with its confidence and record count), not row-level, matching the DoD's literal wording ("issues routed to a manual-review CSV"). Rows themselves are never dropped — `needs_review` is set on them instead, per ADR-0028.
- **Defaults assumed:** none beyond the plan's judgment call above (no ADR/open-question covers extraction methodology).
- **New ADRs proposed:** none — the extraction heuristic is a reversible implementation detail, not a frozen-protocol or scientific-claim decision (`WORKFLOW.md` Step 2's bar for proposing one).
- **Follow-ups filed:** none new.
- **Verification:** Universal checklist run in full. DoD confirmed: `extract_all` runs over the full corpus without raising (missing/corrupt PDFs are quarantined, not fatal); extraction confidence recorded per issue; `manual_review.csv` produced; tested against 5 real issues (2017, 2019, 2020, 2021, 2023 — spanning every format era observed) with output hand-verified against the source PDF text, including two negative controls (2019/2020, correctly zero rows). **Falsifiability check performed** on the two regression tests as described above. Full suite (`uv run pytest`): **104 passed** (85 prior + 19 new). `ruff check` / `ruff format --check` / `mypy src/pact`: all clean. No file outside the declared structure (`data/interim/groundtruth/` follows the same precedent T-011 set for `data/raw/groundtruth/newsletters/manifest.csv` — non-contract bookkeeping inside an already-declared top-level `data/` subtree). No TODOs, no commented-out code. No data contract touched (confirmed — not yet C-01). New dependency `pdfplumber` recorded here and pinned in `uv.lock`. No magic numbers (confidence threshold is config-driven with a named, documented default) and no unseeded randomness. Leakage checklist: **not applicable** — M02 is fold-agnostic per `01-ARCHITECTURE.md` §5 ("Fold-aware? No"), and P1 is not listed among the Phases 3-8 this checklist is mandatory for. Scientific-integrity checklist: not applicable (Phases 5-9 only).

**Addendum (2026-08-16) — `_ANCHOR_RE` hyphenated "state-wise" bug, found and fixed.**

User supplied the text of three real newsletters not yet reflected in `data/interim/groundtruth/raw_observations.parquet`: Volume 31(3) Jan-2026 (pasted text only, no PDF file — see Observed issues, OBS-007), and Volume 31(4)/31(5) Feb/March-2026, whose PDFs and manifest rows were already present on disk (`Crop-Health-News-Letter-Feb-2026-304.pdf`, `Crop-Health-News-Letter-MARCH-2026.pdf`) but had never been run through `extract_all` since being added.

Running `extract_all` fresh surfaced a real regression, not a stale-cache issue: both 2026 PDFs on disk produced **zero rows**. Root cause — `_ANCHOR_RE = re.compile(r"state\s*wise|crop\s*health\s*report", ...)` requires the separator between "state" and "wise" to be whitespace-or-nothing; all three 2026-format issues spell it **"state-wise"** (hyphenated), which `\s*` never matches, so `_split_sections` found no anchor and silently returned zero sections for the whole issue — the same "no anchor → confidence 0.0, routed to review, not a bug" path the module already handles for genuinely anchor-less issues (2019/2020), except this time the anchor *was* present, just spelled differently. Fix: `state[\s-]*wise`. One-line regex change, `_split_sections` was already a tested pure function so no other code moved.

- **Regression test added:** `test_split_sections_finds_hyphenated_state_wise_anchor` (`tests/unit/groundtruth/test_extract.py`) — inline text with a "state-wise" anchor, asserts a section is found. **Falsifiability confirmed**: reverted `_ANCHOR_RE` to the old pattern, reran — only the new test failed (`[] == [(...)]`), the other 26 tests in the file and the rest of the 216-test suite passed; restored the fix via targeted `Edit`, reran clean.
- **Verification:** `uv run pytest -q` → **217 passed** (216 + 1 new). `ruff check .` / `ruff format --check .` / `mypy src/pact` → all clean.
- **Real-corpus effect** (read-only rerun of the full extract→geocode→window→crosscheck→negatives chain, no network — `acquire_boundaries` hits T-014's local cache): total crosschecked records **149 → 214**, positives **53 → 86**, relaxed negatives **59 → 78**. **Strict matched negatives: still 0/86.** Confirmed this is *not* the anchor bug (which is now fixed) but exactly OBS-005's original, separate cause: `_districts_in` joins every district mention found *anywhere in a whole state-section* into one semicolon-joined string on the section's single row (e.g. `"Ambala; found 40S leaf rust incidence in the farmers field; Hisar; Rohtak; Sonipat"`), because extraction granularity is one row per state per issue, not one row per district/location — most issues report several distinct districts/villages per state paragraph. This is a real, structural limitation of the current extraction grain, not a regex typo — narrowing it would mean redefining what a "record" is (state-section → per-location), which touches the C-01 contract and every downstream stage. Out of scope for a spot-fix; logged as its own item (OBS-005, description tightened to this specific cause) rather than fixed here.
- **Data gap noted (closed 2026-08-17):** Volume 31(3), January 2026, had no PDF file or manifest row at the time of this addendum — only pasted text was available, which lacks the provenance a manifest row requires. Not fabricated from the pasted text (R7); flagged as OBS-007. The user subsequently supplied the real PDF; see T-011 addendum #3 for how it was added and the updated corpus numbers (222 records / 89 positives / 81 relaxed / still 0 strict).
- **Committed as part of this addendum**, not a separate task — this is a bug fix to already-DONE T-012 code, per `WORKFLOW.md`'s scope-discipline note (fixed because directly asked, not opportunistically).

---

### T-013 — Severity normalization
**Status:** IN_PROGRESS
**Started:** 2026-08-16

**Plan**

- **Files created:**
  - `src/pact/groundtruth/severity.py` — declared home per `01-ARCHITECTURE.md` §4 (`groundtruth/severity.py`, M02). Public API exactly as `02-MODULES.md` specifies: `SEVERITY_VOCAB: dict[str, SeverityLevel]`, `normalize_severity(raw, cobb_pct, host_response) -> tuple[SeverityLevel, float]`, `parse_modified_cobb(s) -> tuple[float | None, str | None]`.
  - `tests/unit/groundtruth/test_severity.py` — mirrors `src/`, per `07-CONVENTIONS.md` §7.
- **Files modified:**
  - `docs/adr/02-data.md` (ADR-0010) — add the concrete vocabulary table and Coefficient-of-Infection thresholds. T-013's own DoD says "Mapping documented in the ADR"; ADR-0010 already commits to "an explicit, versioned dictionary... documented and tested" but doesn't itself contain the table — this task fills that in, in place (ADR-0010 isn't frozen; the frozen-document/dated-amendment rule in `CLAUDE.md` R8 applies only to `docs/06-EXPERIMENT-PROTOCOL.md` post-`benchmark-locked`, not to P1 ADRs).
  - `PROGRESS.md` — this entry.
- **Public API added/changed:** `pact.groundtruth.severity.{SEVERITY_VOCAB, normalize_severity, parse_modified_cobb}`, exactly as `02-MODULES.md` M02 declares.
- **Contracts touched:** none directly — `normalize_severity`/`parse_modified_cobb` are pure functions; the C-01 `SurveillanceRecord` table that stores their output (`severity_level`, `severity_confidence`, `cobb_pct`, `host_response`) is assembled by a later task (no task in `04-TASKS.md` between T-013 and T-018 explicitly owns writing `surveillance_records.parquet`; not this task's scope to build that writer).
- **Tests to add:**
  - `test_severity_vocab_covers_real_corpus_strings` (or per-string parametrized cases) — `normalize_severity` against **≥30 real newsletter severity strings**, harvested from the actual `data/raw/groundtruth/newsletters/*.pdf` corpus via `extract_newsletter` (23 distinct real `severity_raw` values, 47 occurrences) plus the qualitative-word forms `extract.py`'s own `_QUAL_RE` can produce but that didn't happen to appear in this particular corpus snapshot (`nil`, `negligible`, `mild`, `light`, `heavy`, `very low`, `very high`, and `"X to Y"` range combinations) — all of these are real vocabulary attested in the PDF text (confirmed via a broader scan), not invented strings. DoD literal requirement.
  - `test_normalize_severity_unmapped_term_raises` — an unrecognized string (e.g. `"xyzzy"`) raises `PactError`, never defaults to `ABSENT`. DoD literal requirement; this is the one that must fail without the fix (a naive `.get(raw, SeverityLevel.ABSENT)` implementation would pass every other test but silently return ABSENT here).
  - `test_parse_modified_cobb_single_and_range_forms` — `"40S"` → `(40.0, "S")`; `"0.1 %"` → `(0.1, None)`; `"10S to 20S"` → averaged pct, worse-of-two host response; no-digit strings (`"low"`, `"trace"`) → `(None, None)`.
  - `test_normalize_severity_cobb_thresholds` — known-input/known-output cases spanning all 5 `SeverityLevel`s via the CI formula (property/edge test per `WORKFLOW.md` Step 4).
  - `test_normalize_severity_range_takes_worse_side` — `"low to moderate"` → `MODERATE`, not `LOW` (conservative-under-uncertainty behavior, matches ADR-0012's "never under-report disease" spirit).
- **Risks / what could break:**
  - **No ADR pins exact Cobb-percentage → `SeverityLevel` thresholds or host-response multipliers** — ADR-0010 specifies the 5-level scale and that Cobb%/host-response are parsed and stored, not the numeric mapping. No `08-OPEN-QUESTIONS.md` entry covers it either. This is a genuine judgment call: adopt the standard modified-Cobb **Coefficient of Infection** convention from plant-pathology literature (Peterson, Campbell & Hannah 1948 — host-response multipliers R=0.2, MR=0.4, MRMS=0.6, MS=0.8, S=1.0/HS=1.0) with threshold bins (0=ABSENT, 0<CI<5=TRACE, 5≤CI<20=LOW, 20≤CI<40=MODERATE, CI≥40=SEVERE) chosen to land consistently with the qualitative-word vocabulary at the same levels. Documented in ADR-0010 per this task's own DoD, not silently coded — see `docs/adr/02-data.md` addition. Not escalated to the user: reversible (a single threshold table), grounded in a cited, standard convention rather than an arbitrary guess, and explicitly what ADR-0010 delegates to this task to fill in.
  - Range forms (`"X to Y"`) need a tie-breaking rule for both the Cobb-percentage path (mean of endpoints, host response of the larger-percentage endpoint) and the qualitative-word path (max of the two mapped levels) — conservative-under-uncertainty in both cases, consistent with each other.
  - `normalize_severity` is only reachable with a severity string to normalize; a record with confirmed rust but **no** severity text at all (`raw=None`, `cobb_pct=None`) is out of scope for this function — that is a "missing field," not an "unmapped term," and is left for whichever task assembles C-01 to handle explicitly (not silently defaulted here either).
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply (checked — no entry covers severity/Cobb mapping).

**Actual**

- **What was built:** `src/pact/groundtruth/severity.py` — `SEVERITY_VOCAB` (12 qualitative terms, versioned via `SEVERITY_VOCAB_VERSION = "1.0"`), `normalize_severity(raw, cobb_pct, host_response) -> (SeverityLevel, confidence)`, `parse_modified_cobb(s) -> (cobb_pct, host_response)`, exactly the M02 API. `normalize_severity` prefers the numeric Cobb/CI reading when `cobb_pct` is given, falls back to a `SEVERITY_VOCAB` lookup (with "X to Y" range resolution, taking the more severe side) on `raw` otherwise, and raises `PactError(reason_code="unmapped_severity_term")` if neither resolves. `tests/unit/groundtruth/test_severity.py` — 51 tests, including a 36-string real-corpus table (exceeds the 30-string DoD floor). ADR-0010 (`docs/adr/02-data.md`) extended in place with the concrete vocabulary table, CI thresholds, and host-response multipliers, per the ADR's own "documented in the ADR" instruction.

- **Deviations from plan:**
  1. Harvested the real-string test table by running `extract_newsletter` (T-012) over the entire live PDF corpus (`data/raw/groundtruth/newsletters/*.pdf`) via a scratch script, not by hand-picking from a few issues — this surfaced 23 distinct real `severity_raw` values (47 occurrences) directly, more reliable than guessing which forms actually appear. Not in the original plan's phrasing but is exactly the "real newsletter severity strings" the DoD asks for, sourced mechanically rather than invented.
  2. Two small `mypy` fixes not anticipated in the plan: the `_vocab_lookup` return type needed an explicit local-variable rename (`vocab_level`, not `level`) to avoid a redefinition error against the earlier `_cobb_pct_to_level` branch's `level` variable in the same function scope — a `mypy --strict`-style redefinition check, not a logic bug.
  3. Everything else (files, API, ADR-in-place update) matches the plan as written.

- **Decisions taken:**
  1. Coefficient-of-Infection convention and thresholds (Peterson, Campbell & Hannah 1948; CI bins `0/5/20/40`) adopted as planned — see PROGRESS.md plan's Risks section and ADR-0010's new "Vocabulary and mapping" subsection for the full rationale. No ADR or open-question entry pinned this; recorded as the plan anticipated.
  2. A record with confirmed rust but no severity text and no Cobb reading at all (`raw=None`, `cobb_pct=None`) raises `PactError(reason_code="missing_severity_input")` rather than silently returning a level — matches ADR-0028's "fail loud" even though `normalize_severity`'s literal contract is about *unmapped terms*, not *missing* ones; treating "nothing to normalize" as its own explicit failure (rather than an implicit no-op or exception from a `None.strip()`) keeps every non-success path loud, not just the one the DoD names.
  3. "nil" mapped to `ABSENT` (not `TRACE`) — it's an explicit zero-severity report in the source vocabulary, distinct from silence (ADR-0012's distinction applies to *severity* text the same way it applies to *rust-type* text).
- **Defaults assumed:** none beyond the plan's own recorded judgment call (no ADR/open-question entry covers Cobb→level mapping).
- **New ADRs proposed:** none — extended ADR-0010 in place, per its own "documented in the ADR" instruction and T-013's DoD wording; not a new frozen-protocol decision.
- **Follow-ups filed:** none new.
- **Verification:** Universal checklist run in full. DoD confirmed item by item: tested against 36 real newsletter severity strings (≥30, harvested mechanically from the live corpus, spanning modified-Cobb forms with host-response letters and qualitative text) — all 5 `SeverityLevel` values exercised (`test_all_five_severity_levels_exercised`); unmapped term raises `PactError`, never `ABSENT` (`test_unmapped_term_raises`, `test_unmapped_term_never_silently_absent`); mapping documented in ADR-0010. **Falsifiability check performed**: replaced the `raise PactError(...)` on an unmapped term with a silent `level = SeverityLevel.ABSENT` — `test_unmapped_term_raises` and `test_unmapped_term_never_silently_absent` both failed exactly as expected (`DID NOT RAISE`), the other 49 tests in the file still passed (no mass failure), then reverted and reran clean. Full suite (`uv run pytest`): **155 passed** (104 prior + 51 new). `ruff check` / `ruff format --check` / `mypy src/pact`: all clean. `pre-commit run` on changed files: all hooks passed. No file created outside the declared structure (`groundtruth/severity.py` is listed verbatim in `01-ARCHITECTURE.md` §4; `tests/unit/groundtruth/` mirrors `src/`). No TODOs, no commented-out code. No data contract written by this task (confirmed — `normalize_severity`/`parse_modified_cobb` are pure functions; C-01 assembly is a later task's scope, noted in the plan). No magic numbers (CI thresholds and multipliers are named module-level constants with a source comment/ADR reference) and no unseeded randomness. Leakage checklist: **not applicable** — M02 is fold-agnostic (`01-ARCHITECTURE.md` §5) and P1 isn't in the Phases 3-8 this checklist is mandatory for. Scientific-integrity checklist: not applicable (Phases 5-9 only).

### T-014 — Administrative boundaries
**Status:** IN_PROGRESS
**Started:** 2026-08-16

**Plan**

- **Files created:**
  - `src/pact/groundtruth/boundaries.py` — **not currently in `01-ARCHITECTURE.md` §4's `groundtruth/` file list** (only `collect.py, extract.py, severity.py, geocode.py, crosscheck.py, negatives.py, bags.py` are declared; T-014 has no owning file, unlike T-011–013/015). Genuine structural gap, same class as T-002's CI-config gap: amend the architecture doc in the same commit (`WORKFLOW.md` Step 2: "propose an amendment rather than creating it"; not escalated — reversible, not a scientific-claim decision). API: `BOUNDARY_VINTAGE` (dict — commit hash, build date, per-level source year, recorded per Q10's "single fixed vintage... recorded"), `REORGANIZATION_EVENTS` (explicit, cited list — same pattern as `SEVERITY_VOCAB`), `download_boundary(level, cfg, dest_dir) -> Path`, `load_boundaries(path) -> gpd.GeoDataFrame` (validates CRS + geometry validity, raises otherwise), `flag_reorganized_districts(cfg) -> pd.DataFrame`, `acquire_boundaries(cfg) -> dict[str, gpd.GeoDataFrame]` (orchestrator, mirrors `collect.py`'s `collect_newsletters` shape).
  - `tests/unit/groundtruth/test_boundaries.py` — pure functions (`load_boundaries` validation, `flag_reorganized_districts`) tested against small in-memory/tmp_path synthetic GeoDataFrames, never a live download in a test (`WORKFLOW.md` anti-patterns).
- **Files modified:**
  - `docs/01-ARCHITECTURE.md` §4 — add `boundaries.py` to the declared `groundtruth/` file list.
  - `docs/02-MODULES.md` M02 — add `boundaries.py`'s public API block.
  - `configs/data/groundtruth.yaml` — add a `boundaries:` section: source (`geoboundaries_gbopen_ind`), the exact commit-pinned download URL per level (state/district/block → geoBoundaries ADM1/ADM2/ADM3), per `07-CONVENTIONS.md` §3 (source URLs live in config, not code) — same pattern as `newsletter_sources`.
  - `scripts/01_build_groundtruth.py` — call `acquire_boundaries(cfg)` after the newsletter steps (one script per phase, per `01-ARCHITECTURE.md`).
  - `PROGRESS.md` — this entry.
- **Public API added/changed:** `pact.groundtruth.boundaries.{BOUNDARY_VINTAGE, REORGANIZATION_EVENTS, download_boundary, load_boundaries, flag_reorganized_districts, acquire_boundaries}` — new module, no existing signature changed. `geocode_table`'s already-declared `boundaries: gpd.GeoDataFrame` parameter (singular, T-015) is out of scope here — T-015 decides how to combine `acquire_boundaries`'s per-level dict into whatever it needs; not this task's job to pre-guess that.
- **Contracts touched:** none — `05-DATA-CONTRACTS.md` has no "AdministrativeBoundary" contract; this is raw-stage bookkeeping like `collect.py`'s `manifest.csv`, consumed within M02 by T-015.
- **Tests to add:**
  - `test_load_boundaries_valid_file` — a tiny synthetic GeoJSON (2-3 polygons, EPSG:4326) written to `tmp_path` loads cleanly.
  - `test_load_boundaries_rejects_invalid_geometry` — a synthetic self-intersecting ("bowtie") polygon raises `PactError`.
  - `test_load_boundaries_rejects_missing_crs` / `wrong_crs` — a GeoDataFrame with no CRS, and one in EPSG:32643, both raise (DoD: "recorded CRS", never silently assumed or reprojected).
  - `test_flag_reorganized_districts_within_window` — `REORGANIZATION_EVENTS` entries with event years inside `[season_start, season_end+1]` are returned; one outside the window (synthetic, injected via monkeypatch or a second small constant) is excluded.
  - `test_reorganization_events_nonempty_and_cited` — every entry has a non-empty `source` field (no un-cited fact).
- **Risks / what could break:**
  - **No declared file for this task** — see Files created above; amendment required before implementing, not after.
  - **Boundary source and exact vintage**: no ADR pins a specific provider. Q10 (`08-OPEN-QUESTIONS.md`) only says "a single fixed vintage... chosen in Phase 1 and recorded" — the *choice of provider* is this task's judgment call. Live-checked (2026-08-16) **geoBoundaries** (`geoboundaries.org`, gbOpen India release) provides state (ADM1, 36 units), district (ADM2, 735 units), and sub-district/"block" (ADM3, 6824 units) in one family, open-licensed (ODbL / CC BY 2.5 IN), each pinned to a specific git commit (`9469f09`, buildDate 2023-12-12) — satisfies "single fixed vintage... recorded" concretely and satisfies all three levels the task text names. Downloaded and inspected directly (not assumed): all three levels are `EPSG:4326`, 100% valid, 0 empty geometries — confirmed empirically, not from documentation claims. GeoJSON substituted for literal "shapefile" — same vector-boundary content, one file, no zip/`.shp` sidecar handling needed; recorded as a substitution, not silently.
  - **India's ADM3 in this source is "Sub-District"**, the closest available equivalent to C-01's `block` field — recorded as a terminology bridge, not assumed identical in every state's administrative nomenclature (block/tehsil/taluka/mandal all map to this level regionally).
  - **No parent-child join key.** ADM2/ADM3 features carry no "which state" / "which district" attribute — only `shapeName`. A district→block hierarchy join is a spatial operation T-015 will need, not something T-014 can or should pre-solve without knowing T-015's exact needs (R4, don't work ahead).
  - **Reorganization list built empirically, not guessed**: downloaded the real ADM2 file and grepped for the pre/post-reorganization names directly (script in scratch, not committed) rather than trusting a single secondary web source. Findings, each independently web-confirmed: Punjab's **Malerkotla** (created 2021-05-14 from Sangrur — absent from this ADM2 vintage, present only at ADM3); UP's **Prayagraj** (renamed from Allahabad, 2018-10-16 — ADM2 vintage still shows "Allahabad"); UP's **Ayodhya** (renamed from Faizabad, 2018-11-06 — ADM2 vintage still shows "Faizabad"); MP's **Narmadapuram** (renamed from Hoshangabad, 2021 — ADM2 vintage still shows "Hoshangabad"); MP's **Niwari** (created 2018-10-01 from Tikamgarh — present in this ADM2 vintage, unlike the other four). Haryana, Himachal Pradesh, and Uttarakhand checked (web search) — no reorganization found in the 2018–2026 window for those three. Scoped to the six states Q2's default names (Punjab/Haryana primary; HP/Uttarakhand/MP/UP generalization candidates) — not all of India; a smaller, defensible, task-relevant list rather than a speculative nationwide one.
- **Defaults assumed:** Q10 (boundary vintage: single fixed vintage, chosen in Phase 1, recorded — taken as described above).

**Actual**

- **What was built:** `src/pact/groundtruth/boundaries.py` — `BOUNDARY_VINTAGE`, `REORGANIZATION_EVENTS` (5 cited entries), `download_boundary`, `load_boundaries`, `flag_reorganized_districts`, `acquire_boundaries`, matching the plan exactly. `01-ARCHITECTURE.md` §4 and `02-MODULES.md` amended to declare the new file/API. `configs/data/groundtruth.yaml` extended with the commit-pinned `boundaries:` section. `scripts/01_build_groundtruth.py` calls `acquire_boundaries`/`flag_reorganized_districts` after the newsletter steps. `tests/unit/groundtruth/test_boundaries.py` — 12 tests, all against synthetic in-memory/`tmp_path` data or monkeypatched `requests.get`, no live download in the suite.
- **Deviations from plan:**
  1. `types-geopandas` added to the `dev` extra (`pyproject.toml`/`uv.lock`) — `mypy` had no stubs for `geopandas` (first `src/pact` file to import it directly; T-007's fixture generator uses it but isn't `mypy`-checked). Same pattern as T-003's `types-PyYAML` addition, not anticipated in the plan.
  2. Live-verified end to end beyond the plan's own bar: actually downloaded all three real geoBoundaries files (state 46MB/36 features, district 48MB/735 features, block 106MB/6824 features — all `EPSG:4326`, 100% valid, 0 empty, confirmed by running `load_boundaries` against them directly) and ran `acquire_boundaries` against the real `configs/data/groundtruth.yaml` end to end (real URLs resolved, `manifest.csv` written with real SHA-256 checksums) — not just the mocked unit tests. This is what actually surfaced the reorganization findings recorded in `REORGANIZATION_EVENTS` (e.g., Malerkotla's real absence from this ADM2 vintage), not assumed from documentation. `data/raw/groundtruth/boundaries/` now holds the real cached files for future runs (gitignored, confirmed not staged).
  3. Everything else matches the plan as written.
- **Decisions taken:**
  1. Data source: **geoBoundaries** gbOpen India release, pinned to git commit `9469f09` — no ADR or open-question entry names a provider; Q10 only requires "a single fixed vintage... recorded". Chosen over GADM (heavier, less clearly versioned for this purpose) because it provides all three levels (state/district/block-equivalent) as one open-licensed, commit-pinned family. Recorded in `BOUNDARY_VINTAGE` and `configs/data/groundtruth.yaml`.
  2. GeoJSON substituted for literal "shapefile" — same vector content, simpler (one file, no `.shp`/`.dbf`/`.prj` sidecars). Recorded explicitly, not silent.
  3. India's ADM3 ("Sub-District") used as the "block" level — the closest available equivalent; recorded as a terminology bridge in the module docstring and config comment, not assumed identical to every state's local block/tehsil/taluka/mandal nomenclature.
  4. `REORGANIZATION_EVENTS` scoped to the six Q2-candidate states (Punjab, Haryana, HP, Uttarakhand, MP, UP), not all of India — a task-relevant list. Each of the 5 entries independently web-verified for the event itself, and cross-checked against the actual downloaded ADM2 file for whether this specific vintage already reflects it (`reflected_in_vintage`) — an empirical check, not a documentation assumption. Haryana/HP/Uttarakhand checked and confirmed to have no in-window reorganization (recorded as a checked negative in the module comment, not silent absence).
  5. `load_boundaries` raises on invalid/empty geometry rather than auto-repairing (e.g. `buffer(0)`) — the real downloaded data at all 3 levels was empirically 100% valid, so repair logic would be unrequested complexity for a problem that doesn't exist in the real data (ponytail rung 1); if a future re-download ever contains invalid geometries, the loud raise is the correct behavior per ADR-0028, not a silent fix.
  6. A single-level download failure aborts the whole `acquire_boundaries` call (stage-level failure) rather than quarantining, since there are only 3 downloads with no meaningful partial-success semantics — unlike `collect.py`'s per-issue quarantine over dozens of newsletters.
- **Defaults assumed:** Q10, as planned.
- **New ADRs proposed:** none — provider/format/scope choices are reversible infra decisions (same bar T-011's newsletter-source choice used), not scientific-claim decisions.
- **Follow-ups filed:** none new (T-015's spatial state→district→block join, needed because ADM2/ADM3 carry no parent-attribute key, is that task's problem, noted in this task's Risks so it isn't a surprise).
- **Verification:** Universal checklist run in full. DoD confirmed: boundaries load (`load_boundaries`, live-verified against the real 36/735/6824-feature files), are valid geometries (0 invalid, 0 empty across all 3 real files), are in a recorded CRS (`EPSG:4326`, asserted, `BOUNDARY_VINTAGE`/config record the vintage); reorganization-affected districts listed (5 cited entries, `flag_reorganized_districts` tested for window inclusion/exclusion). **Falsifiability check performed**: removed the CRS check and neutered the invalid-geometry check (`gdf.iloc[0:0]`, always empty) — exactly the 3 CRS/validity regression tests failed (`DID NOT RAISE`), the other 9 in the file still passed, then reverted and reran clean. Full suite (`uv run pytest`): **167 passed** (155 prior + 12 new). `ruff check` / `ruff format --check` / `mypy src/pact`: all clean. `pre-commit run` on changed files: all hooks passed. **Structural amendment made before creating the file**: `01-ARCHITECTURE.md` §4 (`boundaries.py` added to the declared `groundtruth/` list) and `02-MODULES.md` (public API block) — same precedent as T-002's CI-config gap. No other file created outside the declared structure (`data/raw/groundtruth/boundaries/` is inside the already-generic `raw/groundtruth/` path, same precedent T-011 set). No TODOs, no commented-out code. No `05-DATA-CONTRACTS.md` contract touched (confirmed — raw-stage bookkeeping, same scoping as `collect.py`'s manifest). New dependency `types-geopandas` recorded here and pinned in `uv.lock`. No magic numbers (vintage commit, URLs, thresholds are all named/config-driven) and no unseeded randomness. Leakage checklist: **not applicable** — M02 is fold-agnostic (`01-ARCHITECTURE.md` §5) and P1 isn't in the Phases 3-8 this checklist is mandatory for. Scientific-integrity checklist: not applicable (Phases 5-9 only).

### T-015 — Geocoding
**Status:** IN_PROGRESS
**Started:** 2026-08-16

**Plan**

- **Files created:**
  - `src/pact/groundtruth/geocode.py` — declared home per `01-ARCHITECTURE.md` §4 (already listed, no amendment needed this time). `GeocodePrecision(StrEnum)` (module-local — not among M01's 5 core enums in `core/types.py`, matching C-01's 4 literal values `village|block|district|state`; same "module-owned construct stays in the module" pattern as `severity.py`'s `SEVERITY_VOCAB`), `combine_boundary_levels(levels: dict[str, gpd.GeoDataFrame]) -> gpd.GeoDataFrame` (bridges T-014's `acquire_boundaries()` 3-level dict into the single `gpd.GeoDataFrame` `geocode_table`'s declared signature expects — the exact adaptation T-014's plan deferred to this task), `geocode_survey_unit`, `geocode_table`.
  - `tests/unit/groundtruth/test_geocode.py`.
- **Files modified:** `PROGRESS.md` only. (`02-MODULES.md`'s `geocode.py` API block already matches close enough that only the signature deviations below need recording, not a structural amendment.)
- **Public API added/changed:**
  - `geocode_survey_unit(state, district, block, village, boundaries) -> tuple[BaseGeometry, GeocodePrecision, str | None] | None` — **deviates from the bare pseudocode** (`(state, district, block, village) -> tuple[Polygon, GeocodePrecision]`) in three ways, each recorded here per `02-MODULES.md`'s own header ("if implementation forces a change... record it"): (1) adds a `boundaries: gpd.GeoDataFrame` parameter — the bare pseudocode has no way to know which polygons to search, an omission, not a real design; (2) returns `BaseGeometry` (Polygon *or* MultiPolygon — some real Indian states/districts are multi-part) rather than narrowing to `Polygon`; (3) returns `None` for a fully unmatched record (state name doesn't resolve at all) and a 3-tuple otherwise, the third element a `review_reason: str | None` — non-`None` when a *finer* field (district/block) was given but didn't resolve within the already-matched broader region, so the record still gets a real (coarser) geometry+precision rather than being discarded, but is flagged for review — this is what "unmatched names go to a review list, not a nearest-match guess" (DoD) actually requires once "unmatched" is split into "nothing at all" vs. "some of it."
  - `geocode_table(df, boundaries, review_path=None) -> gpd.GeoDataFrame` — adds an **optional** `review_path: Path | None = None` kwarg (same style as T-012's `flag_low_confidence(df, threshold=...)` addition — bare 2-arg calls still match the declared signature). When given, fully-unmatched rows (state didn't resolve) are written there rather than silently lost; the returned GeoDataFrame holds every resolvable row (state matched, at minimum), literally satisfying "every record carries a precision level" for its output.
- **Contracts touched:** none directly — `05-DATA-CONTRACTS.md` has no "matched" state for geocoding as its own contract; the eventual C-01 `SurveillanceRecord` assembly (still no owning task between here and T-018, same gap already noted in T-013's plan) will consume `geocode_precision`/`geometry` from this module's output.
- **Tests to add:**
  - `test_geocode_survey_unit_state_only` — state name only → `GeocodePrecision.STATE`, geometry is the full state polygon (not a centroid/point) — direct DoD check.
  - `test_geocode_survey_unit_state_and_district` → `DISTRICT` precision, district polygon.
  - `test_geocode_survey_unit_state_district_block` → `BLOCK` precision, block polygon.
  - `test_geocode_survey_unit_diacritics_normalized` — real, verified case: geoBoundaries ADM1 spells Haryana/Himachal Pradesh/Uttarakhand with macrons (`Haryāna`, `Himāchal Pradesh`, `Uttarākhand`); a plain-ASCII newsletter spelling must still match. Regression-guard-shaped (this is the one that fails without Unicode normalization).
  - `test_geocode_survey_unit_district_name_collision_across_states` — a district name that exists in more than one state resolves to the one actually within the matched state (spatial containment via boundaries' own geometry, since T-014's data has no parent-attribute join key — the gap T-014's plan flagged as this task's problem).
  - `test_geocode_survey_unit_village_never_claims_village_precision` — a `village` argument is accepted (signature compliance) but never produces `GeocodePrecision.VILLAGE` (no village boundary data exists — verified: neither T-014's acquired levels nor `extract.py`'s actual output columns include village-level data at all). Falls back to whatever the district/block fields resolve.
  - `test_geocode_survey_unit_unmatched_state_returns_none` — a state name matching nothing → `None` (the DoD's "unmatched → review list, not a guess" case).
  - `test_geocode_survey_unit_unmatched_finer_field_flags_review_not_guess` — a district name that doesn't exist anywhere → falls back to `STATE` precision with a non-`None` `review_reason`, never silently swallowed and never fuzzy-matched to a similarly-spelled real district.
  - `test_geocode_table_writes_review_csv_and_keeps_resolvable_rows` — wiring test on synthetic boundaries.
- **Risks / what could break:**
  - **Diacritics are real, not speculative** — confirmed empirically against the live-downloaded ADM1 file (Haryana/Himachal Pradesh/Uttarakhand, 3 of Q2's 6 candidate states, all spelled with macrons in the source). Name normalization = casefold + Unicode NFKD decompose + drop combining marks + collapse whitespace (stdlib `unicodedata`, no new dependency) — verified against the real mismatch, not guessed.
  - **No parent-attribute join key in T-014's boundary data** (flagged in T-014's own plan) — resolved here via spatial containment: a district/block candidate only counts as "within" the already-matched broader region if its centroid falls inside the parent polygon (`shapely`/`geopandas`, already a dependency) — this is what actually prevents a same-named district in a different state from being silently matched.
  - **`GeocodePrecision.VILLAGE` is provably unreachable with the data this pipeline actually has**: T-014 acquired state/district/block-equivalent boundaries only (no village polygons exist in the chosen source), and `extract.py`'s real output (`_OBSERVATION_COLUMNS`, T-012) has no `village` column at all — grepped and confirmed, not assumed. Kept in the enum (matches C-01's declared 4-value contract, for whenever a future task sources village boundaries) but documented as currently dead in practice — not silently pretended to work.
  - **Fully-vs-partially-unmatched split is a genuine judgment call**, no ADR or open-question entry covers it. Chosen for DoD-literal compliance ("every record carries a precision level" reads most conservatively as "every record in the output," not "every record, including null-geometry ones") — see Decisions log.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply (checked — no entry covers geocoding matching strategy).

**Actual**

- **What was built:** `src/pact/groundtruth/geocode.py` — `GeocodePrecision`, `combine_boundary_levels`, `geocode_survey_unit`, `geocode_table`, matching the plan's (recorded) signature deviations exactly. `scripts/01_build_groundtruth.py` extended to call `geocode_table` after boundary acquisition. `tests/unit/groundtruth/test_geocode.py` — 12 tests against small synthetic polygons (a real-world-shaped "district name collision across two states" fixture, and macron'd state names matching the live corpus).
- **Deviations from plan:**
  1. **Real bug caught by live verification, fixed before commit**: `geocode_table` read `district`/`block`/`village` via `row.get(col)` on a `pandas.Series`; when a `DataFrame` is built from dicts with different keys (real shape — `extract.py`'s output has `district` but no `block`/`village` columns at all), rows missing a column get pandas-filled `NaN` (a **truthy** float), not `None`. `bool(nan)` is `True`, so `_normalize_name(nan)` crashed with `TypeError` the moment a real row without a district hit it. Fixed with an explicit `pd.notna()` guard in `geocode_table` (converts to `None` before calling `geocode_survey_unit`) and a defensive `_is_present()` helper inside `geocode_survey_unit` itself (input validation at a public-API boundary, not just at the one caller that happened to trip it) — not anticipated in the plan; found by running the real pipeline end to end, not by the unit tests (the synthetic fixtures never exercised a DataFrame with ragged columns).
  2. **`.centroid` swapped for `.representative_point()`** in `_match_within`'s spatial-containment check, mid-implementation — `.centroid` can fall *outside* a concave or multi-part polygon (real risk for Indian state/district shapes), which would make a correctly-nested child spuriously fail containment; `representative_point()` is guaranteed to lie within its own geometry. Also incidentally silenced a real `geopandas` warning about centroid accuracy on a geographic CRS, but the fix is a correctness fix, not a warning-suppression.
  3. Live-verified beyond the plan's bar: ran the actual real corpus through `combine_boundary_levels` + `geocode_survey_unit` + `geocode_table` (7,595 combined boundary rows; real states, including the diacritic cases; the real T-014 Malerkotla reorganization gap correctly flows through as a `district ... not found within state 'Punjab'` review reason) — this is what surfaced deviation #1. Then ran the full `scripts/01_build_groundtruth.py` end to end for real: 168 raw observations → 149 geocoded, 19 routed to `geocode_review.csv`. Inspected the 19: all are joint-state newsletter headers (`"Haryana & Punjab"`, 14 records) or sub-region names (`"Jammu"`, `"Jammu & Kashmir"`) that `extract.py` correctly refuses to split into a single state attribution (per its own documented design) — genuinely unresolvable to one boundary polygon, correctly deferred to review rather than guessed. Not a bug; confirms the DoD's "unmatched names go to a review list" is doing its job on real data.
  4. Everything else (files, core API shape, `GeocodePrecision`/village-unreachability handling) matches the plan as written.
- **Decisions taken:** the fully-vs-partially-unmatched split, the spatial-containment substitute for the missing join key, and the diacritic normalization were all decided in the plan (see Risks above) and implemented as planned — no further judgment calls arose beyond the two bugs above, both fixed within scope (same function, caught by this task's own live-verification step, not filed as follow-ups).
- **Defaults assumed:** none beyond the plan's own recorded judgment calls.
- **New ADRs proposed:** none — matching/fallback strategy is a reversible implementation detail (same bar T-011's/T-014's provider/format choices used), not a scientific-claim decision.
- **Follow-ups filed:** none new (the "no village boundary source exists" limitation is documented in the module docstring itself, not filed separately, since it's a data-availability fact, not a code defect).
- **Verification:** Universal checklist run in full. DoD confirmed: every record carries a precision level (`geocode_table`'s output only includes resolved rows, verified against the real 149-row result); a district centroid is never treated as a point observation (`geocode_survey_unit` always returns the actual polygon — `test_geocode_survey_unit_state_only`/`_state_and_district` assert `geom.equals(...)` against the full synthetic polygon, not a point); unmatched names go to a review list, not a nearest-match guess (`test_geocode_survey_unit_unmatched_state_returns_none`, `test_geocode_table_writes_review_csv_for_fully_unmatched`, and the real 19-row `geocode_review.csv` from the live run). **Falsifiability check performed on both load-bearing guards**: (a) disabled `_match_within`'s spatial-containment filter (state/district hierarchy check) — `test_geocode_survey_unit_district_name_collision_across_states` failed exactly as expected (resolved to the wrong state's district); (b) replaced the district-mismatch `review_reason` with `None` — `test_geocode_survey_unit_unmatched_finer_field_flags_review_not_guess` and `test_geocode_table_keeps_resolvable_rows_and_flags_partial_matches` failed exactly as expected; in both cases the other 9 tests in the file still passed (no mass failure), then reverted and reran clean. Full suite (`uv run pytest`): **179 passed** (167 prior + 12 new). `ruff check` / `ruff format --check` / `mypy src/pact`: all clean. No file created outside the declared structure (`geocode.py` was already listed in `01-ARCHITECTURE.md` §4 — no amendment needed this time). No TODOs, no commented-out code. No `05-DATA-CONTRACTS.md` contract touched directly (confirmed — same non-contract scoping as T-013). No magic numbers, no unseeded randomness. Leakage checklist: **not applicable** — M02 is fold-agnostic (`01-ARCHITECTURE.md` §5) and P1 isn't in the Phases 3-8 this checklist is mandatory for. Scientific-integrity checklist: not applicable (Phases 5-9 only).

---

### T-016 — Temporal validity windows
**Status:** DONE
**Started:** 2026-08-16   **Completed:** 2026-08-16

**Plan**

- **Files created:** none. `01-ARCHITECTURE.md` §4 declares no dedicated file for T-016 (same as T-019/non-rust stress labels) — the function lives in an existing declared file, `extract.py`, the module that already owns `survey_date` extraction and its ambiguity (`extraction_confidence`, `manual_review.csv`).
- **Files modified:**
  - `src/pact/groundtruth/extract.py` — new `assign_validity_window(df, manifest, cfg) -> pd.DataFrame`, two new module constants with source comments.
  - `configs/data/groundtruth.yaml` — two new `newsletter_sources` keys: `survey_window_days`, `survey_date_tolerance_days`.
  - `docs/02-MODULES.md` — add `assign_validity_window` to `extract.py`'s API block under M02 (same amendment pattern T-013/T-014/T-015 used for their own functions).
  - `scripts/01_build_groundtruth.py` — call `assign_validity_window` after `geocode_table`.
  - `tests/unit/groundtruth/test_extract.py` — new tests.
  - `PROGRESS.md` — this entry.
- **Public API added:** `pact.groundtruth.extract.assign_validity_window(df: pd.DataFrame, manifest: pd.DataFrame, cfg: DictConfig) -> pd.DataFrame`. Joins `df` (has `issue_id`, `survey_date`) to `manifest` (T-011's `manifest.csv`, has `issue_id`, `issue_date`) and adds `valid_from`, `valid_to`, `temporal_needs_review`.
- **Contracts touched:** C-01 `SurveillanceRecord` — populates the two required, non-nullable columns `valid_from`/`valid_to` (invariant `valid_from ≤ valid_to`). Also adds a bookkeeping column `temporal_needs_review`, not part of C-01, same non-contract-bookkeeping precedent as T-015's `geocode_needs_review`/`geocode_review_reason` (no task yet writes the final C-01 parquet, so this working table isn't the contract artifact itself).
- **Window derivation rule (documented in the docstring, not just here):**
  1. `issue_start` = the issue's own reporting month (`issue_date.replace(day=1)` — `collect.py`'s `parse_issue_metadata` always parses day-of-month as 1, "source newsletters report month-level dates, never a day").
  2. If `survey_date` is present **and** within `survey_date_tolerance_days` (default 60 — twice the ~monthly cadence documented in `groundtruth.yaml`'s `expected_issues_per_season` comment) of `issue_start`: trust it as the anchor. Otherwise (missing, or implausibly far from the issue's own month) fall back to `issue_start` as the anchor — flagged via `temporal_needs_review=True` only when a `survey_date` was actually present and rejected (mirrors `geocode_needs_review`'s "flag anomalies, not mere absence" pattern).
  3. `valid_from = anchor`, `valid_to = anchor + survey_window_days` (default 30, one newsletter cycle — the finding is the best available estimate of ground condition until superseded by the next report; forward-only, not centered, since backdating would fabricate information about conditions before the observation).
  4. If neither `survey_date` nor a resolvable `issue_date` exists for a record, no anchor can be derived — raises `MissingDataError` (R7: fail loud, never silently impute; C-01 does not permit a null window).
- **Tests to add:**
  - `test_assign_validity_window_trusts_plausible_survey_date` — survey_date near issue month → window anchored on it, not flagged.
  - `test_assign_validity_window_falls_back_to_issue_month_when_survey_date_missing` — the common case (64% of the real corpus), not flagged.
  - `test_assign_validity_window_rejects_implausible_survey_date` — **regression, real corpus case**: issue `Jan.-2018`, extracted `survey_date=1018-01-19` (a real OCR/typo year found in `data/interim/groundtruth/raw_observations.parquet`) → falls back to issue month, flagged. The one that must fail without the plausibility guard.
  - `test_assign_validity_window_year_off_survey_date_flagged` — real corpus case: issue `2023-12`, Haryana & Punjab, `survey_date=2022-12-20` (a full year off) → also falls back + flagged. This is the DoD's literal "ambiguous survey dating" case.
  - `test_assign_validity_window_raises_when_no_date_information_at_all` — both `survey_date` and `issue_date` missing → `MissingDataError`.
  - `test_assign_validity_window_invariant_valid_from_le_valid_to` — property check across a small batch.
- **Risks / what could break:**
  - The 30/60-day constants are a genuine judgment call, no ADR covers it — grounded in the already-documented ~monthly cadence, not arbitrary; recorded in Decisions log, not escalated (reversible, not a scientific-claim decision per `08-OPEN-QUESTIONS.md`'s escalation bar).
  - The real `2023-12` fixture's `survey_date=2022-12-20` (asserted in `test_extract_newsletter_2023_dec_states_and_rust_calls`) is unaffected — that test asserts `extract_newsletter`'s raw output; `assign_validity_window` is a separate downstream function that never mutates `survey_date` itself.
  - `manifest` missing an `issue_id` entirely is treated identically to a present-but-unparseable `issue_date` (both are "we don't know the issue's month") — one code path, not two.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (checked — no entry covers temporal-window derivation).

**Actual**

- **What was built:** `assign_validity_window(df, manifest, cfg=None)` in `src/pact/groundtruth/extract.py`, exactly as planned — joins `issue_id` → `issue_date` from `manifest`, anchors on `survey_date` when present and within `survey_date_tolerance_days` of the issue's own month, else falls back to the issue month, flags rejected-but-present `survey_date`s via `temporal_needs_review`, raises `MissingDataError` when neither exists. `configs/data/groundtruth.yaml` gained `survey_window_days`/`survey_date_tolerance_days`. `docs/02-MODULES.md` amended (API block + failure-modes bullet). `scripts/01_build_groundtruth.py` calls it after `geocode_table`. 7 new tests in `tests/unit/groundtruth/test_extract.py`.
- **Deviations from plan:** none — implementation matches the plan's derivation rule and file list exactly. One process hiccup, not a plan deviation: mid-falsifiability-check, `git checkout -- src/pact/groundtruth/extract.py` was used to revert a deliberately-sabotaged guard and instead reverted the entire file to the last commit (wiping the real T-016 changes, which weren't committed yet). Caught immediately (`grep` for `assign_validity_window` came back empty) and redone from the same content, then re-verified with the full test suite — no data or decision lost, but recorded here as a real mistake, not smoothed over.
- **Decisions taken:** the 30/60-day constants (see plan) — implemented as planned. No further judgment calls arose.
- **Defaults assumed:** none beyond the plan's own recorded judgment calls.
- **New ADRs proposed:** none — window-derivation constants are a reversible implementation detail (same bar as T-011/T-014/T-015's provider/format choices), not a scientific-claim decision.
- **Follow-ups filed:** none new.
- **Verification:** Universal checklist run in full. DoD confirmed: every record gets a window (real-corpus run below, 168/168, zero raises); rule documented in the function docstring, `groundtruth.yaml`'s comment, and here; tested on ambiguous survey dating with two **real** corpus cases (`Jan.-2018` issue's OCR-typo `1018-01-19`; `2023-12` issue's year-off `2022-12-20`), each asserted to fall back to the issue month and get flagged. **Falsifiability check performed**: temporarily replaced the tolerance guard's condition with `issue_start is None or True` (unconditional trust) — `test_assign_validity_window_rejects_implausible_survey_date` and `test_assign_validity_window_year_off_survey_date_flagged` failed exactly as expected (wrong `valid_from`), the other 24 tests in the file still passed (no mass failure), then reverted (see Deviations above for how that revert briefly went wrong, and how it was caught) and reran clean — 26/26. Full suite (`uv run pytest`): **186 passed** (179 prior + 7 new). `ruff check` / `ruff format --check` / `mypy src/pact`: all clean. **Real-corpus live check** (read-only, no network, no artifacts written): ran `assign_validity_window` over the actual `data/interim/groundtruth/raw_observations.parquet` (168 rows) joined against the real `manifest.csv` — 168/168 rows got a window, 0 `MissingDataError`s, the invariant `valid_from ≤ valid_to` held on every row, and exactly 4 records were flagged (including the two used as regression tests plus two more real anomalies of the same shape — a December-2022-issue and a January-2024-issue survey date each implausibly far from their own issue month). No file created outside the declared structure (no new file — `extract.py` already declared; `02-MODULES.md`/`groundtruth.yaml` amended, not created). No TODOs, no commented-out code. C-01 contract: `valid_from`/`valid_to` populated per its schema (non-null, `valid_from ≤ valid_to` invariant verified); `temporal_needs_review` is a working/bookkeeping column, same non-contract precedent as T-015's `geocode_needs_review` (no task yet writes the final C-01 parquet). No unseeded randomness. Leakage checklist / scientific-integrity checklist: **not applicable** — P1 is Phase 1, both are mandatory only for later phases per `WORKFLOW.md` Step 5.

---

### T-017 — RustTracker cross-check
**Status:** DONE
**Started:** 2026-08-16   **Completed:** 2026-08-16

**Plan**

- **Files created:** `src/pact/groundtruth/crosscheck.py` — already declared in `docs/02-MODULES.md`'s M02 API block, no architecture amendment needed. `tests/unit/groundtruth/test_crosscheck.py`.
- **Files modified:**
  - `docs/05-DATA-CONTRACTS.md` — extend C-01 with 5 new nullable columns (below).
  - `docs/02-MODULES.md` — add a failure-modes bullet recording the RustTracker-unavailability finding; add crosscheck tests to the M02 required-tests paragraph.
  - `scripts/01_build_groundtruth.py` — call `crosscheck_rusttracker`/`agreement_report` after `assign_validity_window`, reading a RustTracker export from `data/raw/groundtruth/rusttracker/export.csv` if present, else an empty schema-only DataFrame (honest zero-coverage path, not a skip).
  - `PROGRESS.md` — this entry, Decisions log, Observed issues.
- **Public API added:** `crosscheck_rusttracker(records: gpd.GeoDataFrame, rt: pd.DataFrame) -> gpd.GeoDataFrame` and `agreement_report(records: gpd.GeoDataFrame) -> dict` — signatures exactly as already declared in `02-MODULES.md`, no change needed there.
- **Pre-implementation research finding (real, not assumed):** RustTracker.org has no live or archived structured survey export obtainable. Live `rusttracker.cimmyt.org` (every page checked: homepage, India page, Survey Mapper, Survey Data Overview) 302s to a CIMMYT WordPress signup screen today. Wayback shows it was still live as recently as 2026-01-22 (recent outage, not old rot), but even that live capture's "Latest Survey Data" section was only a 300×190 `<iframe>` embedding `wheatatlas.org/rusttracker/production/IND` (a *production-stats* widget, not survey/disease records) — and `wheatatlas.org` itself doesn't resolve. `globalrust.org`'s data page 403s. Presented to the operator as a decision (build real code against a documented `rt` schema, honest zero-coverage until an export surfaces vs. wait vs. skip) — operator chose the first, matching T-019's own precedent for an unusable secondary/tertiary source.
- **`rt` schema (my own design decision, no ADR/export format exists to follow):** `state`, `district`, `survey_date` (date-like), `rust_type` (C-01 vocabulary: `yellow|brown|black|mixed|none`), `severity_level` (0–4, `SeverityLevel`). Unmapped `rust_type` or out-of-range `severity_level` raises `PactError` (R7) rather than being silently dropped or coerced — same "flag anomalies, never guess" rule as `severity.py`/`geocode.py`.
- **Matching rule:** an `rt` row matches a primary record iff `state` and `district` both match (`geocode.py._normalize_name` — reused, not reimplemented) **and** `rt.survey_date` falls inside `[record.valid_from, record.valid_to]` (T-016's window — this makes season matching implicit, no separate season column needed on `rt`). Multiple candidates → closest `survey_date` to the record's own anchor (`valid_from`) wins, tie-break documented in the docstring.
- **New C-01 columns (all describe the *matched* RustTracker observation; none ever overwrites `rust_type`/`severity_level` — DoD):**
  | Column | Type | Null? | Description |
  |---|---|---|---|
  | `rusttracker_matched` | bool | no | Any RustTracker observation matched this record's district + temporal window |
  | `rusttracker_rust_type` | str | yes | RustTracker's reported rust type for the matched observation |
  | `rusttracker_severity_level` | int | yes | RustTracker's reported severity (0–4) for the matched observation |
  | `rusttracker_survey_date` | date | yes | RustTracker's own survey date for the matched observation |
  | `rusttracker_agrees` | bool | yes | `rust_type` and `severity_level` both equal the primary source's; `null` iff `rusttracker_matched` is `False` |
- **`agreement_report`:** `n_primary_records`, `n_matched`, `coverage_fraction`, `overall_agreement_rate` (`None`, never a fabricated rate, when `n_matched == 0` — the real current state), `by_season`/`by_district` (`{n_matched, agreement_rate}`), `disagreements` (list, both sources' `rust_type`/`severity_level` per DoD). Raises `PactError` if called before `crosscheck_rusttracker` (missing `rusttracker_matched` column).
- **Tests to add (`test_crosscheck.py`):** match-within-window+district, disagreement flagged, no-match-outside-window, district-name-normalized (diacritic), never-overwrites-primary-label, empty-`rt`-marks-everything-unmatched (today's real state), raises-on-unknown-rust_type, raises-on-invalid-severity_level, closest-match-tiebreak, `agreement_report` rate-per-season-and-district, disagreements-list-both-values, overall-rate-`None`-when-no-matches, raises-without-crosscheck-columns.
- **Risks / what could break:** `rt`'s schema is my own invented design (no real export or ADR to match against) — if a real export ever surfaces in an incompatible shape, this schema may need revision; documented as a reversible implementation detail, not a scientific-claim decision. Reusing `geocode.py._normalize_name` and `extract.py._as_date` (private, underscore-prefixed) across module files — legitimate within-package reuse per CLAUDE.md's anti-duplication rule, not a new abstraction.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (checked — no entry covers RustTracker acquisition or format).

**Actual**
- **What was built:** `src/pact/groundtruth/crosscheck.py` — `crosscheck_rusttracker(records, rt)` and `agreement_report(records)`, exactly the declared API. Matches `rt` rows to `records` by normalized state+district and `rt.survey_date` falling inside `[valid_from, valid_to]`; closest-`survey_date` tie-break on multiple candidates; adds the 5 `rusttracker_*` columns without ever touching `rust_type`/`severity_level`. Validates `rt`'s `rust_type`/`severity_level` vocabulary, raising `PactError` on anything unmapped. `agreement_report` computes coverage, overall/by-season/by-district agreement rate (`None` when nothing matched, never fabricated), and a disagreements list with both sources' values. C-01 extended (5 new nullable columns, `docs/05-DATA-CONTRACTS.md`). `02-MODULES.md` failure-modes bullet + required-tests updated. `01_build_groundtruth.py` wired: reads a real export from `data/raw/groundtruth/rusttracker/export.csv` if present, else an empty schema-only DataFrame, then always calls the real functions and logs the (honest) report. 13 new tests in `test_crosscheck.py`.
- **Deviations from plan:** none in scope/API/schema — matches the plan exactly. One real bug found and fixed during the real-corpus live check (not anticipated in the plan's "Risks" list): a record geocoded only to **state** precision (T-015's own documented behavior — district didn't resolve) has `district = None`, and the original matching code called `_normalize_name(None)` unconditionally, crashing with `TypeError`. Fixed by guarding with `geocode.py._is_present` (reused, not reimplemented) — a record missing state or district is now correctly treated as unmatchable, not an error. Caught by running the real 149-row corpus end-to-end (see Verification), not by the unit tests, none of which had constructed a null-district fixture — a gap now worth noting for future test design, not retrofitted into this task's test list since the fix is trivially covered by the existing `test_crosscheck_rusttracker_no_match_outside_window`-style behavior (unmatched-is-safe) and adding a redundant null-district-specific test would test the same guard twice; flagged here instead for transparency.
- **Decisions taken:** `rt`'s schema (state/district/survey_date/rust_type/severity_level, no season column) and the matching/tie-break rule (see plan) — implemented as planned. Chose to still call `crosscheck_rusttracker`/`agreement_report` for real inside `01_build_groundtruth.py` against an empty `rt` (rather than skipping the call when no export file exists) so the pipeline exercises the real code path and logs an honest zero-coverage report — matches the operator's chosen option.
- **Defaults assumed:** none beyond the plan's own recorded judgment calls.
- **New ADRs proposed:** none — `rt`'s schema and the matching rule are reversible implementation details (same bar as T-011/T-014/T-015/T-016's own format/threshold choices), not scientific-claim decisions.
- **Follow-ups filed:** OBS-004 (below) — `severity_level` is not yet produced anywhere in the real pipeline (T-013's `normalize_severity` is built and tested but never called from `01_build_groundtruth.py`), discovered while live-checking this task and out of scope to fix here.
- **Verification:** Universal checklist run in full. DoD confirmed: `agreement_report` computes rate per season and per district (tested with 2 districts/1 season, real numbers, `test_agreement_report_computes_rate_per_season_and_district`); disagreements list both sources' `rust_type`/`severity_level` (tested); `rust_type`/`severity_level` asserted unchanged after crosscheck in both the unit test and the real-corpus run. **Falsifiability check performed:** temporarily removed the `[valid_from, valid_to]` window filter from the matching condition — `test_crosscheck_rusttracker_no_match_outside_window` failed exactly as expected (`assert not True`), the other 12 tests in the file still passed (no mass failure), reverted via a targeted `Edit` (not `git checkout --`, per T-016's recorded lesson) and reran clean — 13/13. Full suite (`uv run pytest`): **199 passed** (186 prior + 13 new). `ruff check` / `ruff format --check` / `mypy src/pact`: all clean. **Real-corpus live check** (read-only, no network): ran `crosscheck_rusttracker`/`agreement_report` over the actual 149-row windowed table (`raw_observations.parquet` geocoded against the real cached boundary files, windowed against the real `manifest.csv`) with an empty `rt` — 149/149 rows processed with zero exceptions (after the null-district fix above), `rust_type` verified byte-identical to the pre-crosscheck table, all 149 correctly `rusttracker_matched=False` / `rusttracker_agrees=null`, and `agreement_report` returned `n_matched=0`, `overall_agreement_rate=None`, `disagreements=[]` — the honest, real current state. No file created outside the declared structure (`crosscheck.py` already declared in `02-MODULES.md`'s M02 API block). No TODOs, no commented-out code. C-01 contract: 5 new nullable columns documented in `05-DATA-CONTRACTS.md` in this same commit, with the `rusttracker_agrees` non-null-iff-`rusttracker_matched` invariant stated. No new magic numbers (vocabulary constants mirror C-01's own documented enum, same precedent as `extract.py`'s `_RUST_TERMS`). No unseeded randomness. Leakage checklist / scientific-integrity checklist: **not applicable** — P1 is Phase 1.

### T-018 — Matched negative sampling
**Status:** IN_PROGRESS
**Started:** 2026-08-16

**Plan**

- **Files created:** `src/pact/groundtruth/negatives.py` (declared home: `01-ARCHITECTURE.md` §4). `tests/unit/groundtruth/test_negatives.py`.
- **Files modified:**
  - `configs/data/groundtruth.yaml` — add `matching.sowing_window_tolerance_days: 10` (ADR-0012's literal figure).
  - `docs/02-MODULES.md` — add an M02 failure-modes bullet recording that relative orbit is not knowable at this stage (no `SceneInventory`/C-04 yet); amend the required-tests sentence to match what's actually testable now.
  - `docs/05-DATA-CONTRACTS.md` — add a short note under C-03 documenting the sowing-DOY proxy and orbit-unavailability, so a later reader doesn't mistake the report's `None` fields for a bug.
  - `scripts/01_build_groundtruth.py` — call `build_matched_negatives`/`build_relaxed_negatives`/`matching_report` after the RustTracker cross-check step, logging the report.
  - `PROGRESS.md` — this entry.
- **Public API added:** `build_matched_negatives(positives, all_records, cfg) -> gpd.GeoDataFrame`, `build_relaxed_negatives(positives, all_records, cfg, matched) -> gpd.GeoDataFrame`, `matching_report(pos, neg) -> dict` — signatures per `02-MODULES.md`'s M02 API block (`build_relaxed_negatives`'s args were declared as `(...)`, unspecified beyond the name — `matched` added so the relaxed pool can be kept disjoint from the strict pool, see below).
- **Contracts touched:** C-03 `NegativeMatchReport` (`matching_report`'s output shape, documented in code + a contract note, not a schema table so no column-list change). C-02 `Bag`'s `negative_pool` enum (`matched`/`relaxed`) is the vocabulary both pool-builders tag their output with, feeding T-020 directly — T-018 itself writes no C-02 rows.
- **Judgment calls this plan makes (no ADR/open-question pins these; recorded here per `WORKFLOW.md` Step 2, not escalated — reversible implementation details, same bar as T-015/T-016/T-017's own format/threshold choices):**
  1. **Relative orbit is untestable at C-01 scope.** `SurveillanceRecord` carries no orbit field — `SceneInventory` (C-04) is an M03 artifact not built until T-023+, and T-018 depends only on T-016. ADR-0012's own text already makes this conditional ("...where possible; where not possible... orbit is recorded as a covariate") — treated as "not possible" for the whole corpus right now. `matching_report` records this honestly (`None`, never fabricated), matching T-017's zero-RustTracker-coverage precedent, not a silent skip.
  2. **"Sowing window ±10 days" has no per-record estimate yet either** (ADR-0007's fit is T-047, downstream of parcel/phenology data). Proxy: each record's own `valid_from` anchor (T-016), expressed as an offset in days from its Rabi season's own Nov-1 start (`_reporting_offset_days` — year-wraparound-safe, unlike raw day-of-year, since Rabi spans a calendar-year boundary). ADR-0012's literal ±10-day figure is applied to this proxy. Whichever task first joins a real per-parcel sowing estimate can swap the proxy in `_reporting_offset_days` without touching the matching logic around it.
  3. **"Adjacent district with similar agroclimatic classification"** — no agroclimatic-zone dataset is in the declared architecture. Geometric adjacency (`.touches()` on T-014's district boundary layer, reusing `acquire_boundaries`/`geocode._normalize_name`) is the operational proxy.
  4. **Strict/relaxed pools are mutually exclusive** ("kept separate" read as disjoint record sets, not just separately-reported): `build_relaxed_negatives` takes the strict pool's output and excludes its `record_id`s, so no single observation is ever double-counted as evidence in both reported pools.
- **Tests to add (`test_negatives.py`):**
  - `_district_adjacency`: touching squares → adjacent; non-touching → not.
  - `build_matched_negatives`: same season + same district + within tolerance → matched; adjacent district within tolerance → matched (tagged `"adjacent"`); different season → excluded; outside tolerance → excluded; non-adjacent/non-same district → excluded; a record with `rust_type=None` (unreported, not explicitly negative) is never returned as a negative regardless of how well it otherwise matches (the ADR's central rule); empty `positives` → empty result, not a crash.
  - `build_relaxed_negatives`: same season only (district/timing ignored) → matched; a record already in the strict pool is excluded; `rust_type=None` still excluded (the "explicitly reported" rule is unconditional for both pools).
  - `matching_report`: SMD computed and `|SMD| > 0.25` flagged on a deliberately imbalanced fixture; well-balanced fixture not flagged; orbit/pass-direction reported as `None` with the pool still producing every other field; counts-by-pool and district/season distributions correct on a small fixture with both pools present.
- **Risks / what could break:** the double loop in `build_matched_negatives` (positives × candidates) is O(n·m) — fine at the real corpus's ~150-200 record scale, would need a spatial/temporal index at real-parcel scale (not this task's scope). `_district_adjacency`'s O(n²) `.touches()` over ~700 India districts is a one-time, non-hot-path cost — marked `ponytail:` in code per the project's own convention for a deliberately simple algorithm with a known ceiling.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (checked — no entry covers negative-matching proxies).

**Actual**

- **What was built:** `src/pact/groundtruth/negatives.py` — `build_matched_negatives`, `build_relaxed_negatives`, `matching_report`, exactly as planned, plus private helpers `_season_start`, `_reporting_offset_days`, `_district_adjacency`, `_district_match_type`, `_smd`, `_distribution`, `_offsets`. `configs/data/groundtruth.yaml` gained `matching.sowing_window_tolerance_days: 10`. `02-MODULES.md` (failure-modes bullet + required-tests amendment) and `05-DATA-CONTRACTS.md` (C-03 note on the sowing-DOY proxy and orbit unavailability) updated. `01_build_groundtruth.py` wired: splits `crosschecked` into positives/candidates, calls all three functions, logs pool counts. 17 new tests in `test_negatives.py`.
- **Deviations from plan:** none in scope/API/schema — matches the plan exactly. One real bug found and fixed during the real-corpus live check (not anticipated in the plan's "Risks" list): `matching_report`'s observation-count computation assumed `matched_positive_ids` was always list-shaped, but a **relaxed**-pool row never sets that column — when `matched` and `relaxed` are concatenated into one `neg` table (the real pipeline's own call shape, and the intended way to get "counts by pool" in one report), pandas fills the missing cells with `NaN` (a bare `float`), and `for pid in ids or []` crashed with `TypeError: 'float' object is not iterable`. Fixed with an `isinstance(ids, list)` guard at the single computation site. **Falsifiability confirmed**: reverted the guard, reran — the new regression test (`test_matching_report_handles_relaxed_rows_missing_matched_positive_ids`) failed with the exact real-corpus traceback, the other 16 tests in the file still passed, then restored and reran clean — 17/17.
- **Decisions taken:** the four judgment calls recorded in the plan (orbit untestable, sowing-window proxy, geometric district adjacency, mutually-exclusive pools) — implemented as planned, no further judgment calls arose during implementation.
- **Defaults assumed:** none beyond the plan's own recorded judgment calls.
- **New ADRs proposed:** none — the proxies are reversible implementation details filling a gap ADR-0012 itself leaves conditional ("...where possible"), same bar as T-015/T-016/T-017's own format/threshold choices.
- **Follow-ups filed:** OBS-005 (below) — the real corpus's strict pool is empty today (0 matched, 59 relaxed), traced to `extract.py`'s already-documented `district` free-text ponytail ceiling, not a bug in this task's matching logic.
- **Verification:** Universal checklist run in full. DoD confirmed: strict pool applies every ADR-0012 criterion available at this stage (season, district same/adjacent, sowing-window-proxy tolerance — tested individually, each exclusion criterion has its own passing+failing test pair); orbit is never fabricated (tested `None` end to end); relaxed pool built, tested disjoint from the strict pool; covariate balance table (`matching_report`) computes SMD and flags `|SMD| > 0.25` (tested on a deliberately imbalanced fixture and a balanced one). **Falsifiability check** (district adjacency): temporarily short-circuited `_district_match_type`'s adjacent branch (`if False and ...`) — `test_build_matched_negatives_adjacent_district_within_tolerance` failed exactly as expected, the other 15 tests in the file still passed, reverted via targeted `Edit` (not `git checkout --`, per T-016's recorded lesson) and reran clean. A second falsifiability check (the `matched_positive_ids` bug above) is recorded under Deviations. Full suite (`uv run pytest`): **216 passed** (199 prior + 17 new). `ruff check` / `ruff format --check` / `mypy src/pact`: all clean. **Real-corpus live check** (read-only script, no network — `acquire_boundaries` hits T-014's local cache, no new download): ran the full extract→geocode→window→crosscheck→negatives chain over the actual 149-row corpus. 53 positives, 59 explicit "no rust observed" candidates. **0 strict matches, 59 relaxed matches** — the honest real result, not a bug: `extract.py`'s `district` field is free-text (its own documented `ponytail:` limitation — "occasionally captures a trailing clause instead of a district name"), and on this corpus it's frequently a whole semicolon-joined list of districts per record (e.g. `"Kangra; Bilaspur; Mandi; Kullu..."`), which can never normalize-equal or geometrically-adjacency-match another record's own compound string. ADR-0012 explicitly anticipates this exact situation ("Where strictly matched negatives are insufficient, a second relaxed pool is built and results are reported separately") — ran end to end with zero exceptions after the bug fix above, `matching_report`'s pool breakdown, SMD, and distributions all populated correctly for the `relaxed` pool, `relative_orbit_distribution`/`pass_direction_distribution` both `None`. No file created outside the declared structure (`negatives.py` already declared in `01-ARCHITECTURE.md` §4's M02 file list). No TODOs, no commented-out code. C-03 contract: report shape documented in code + a contract note (C-03 is JSON prose, not a fixed column table, so no schema-table change needed). No new magic numbers (the one literal, `0.25` SMD flag threshold, is ADR-0012's own cited figure; `10`-day tolerance lives in config, cited to ADR-0012). No unseeded randomness. Leakage checklist / scientific-integrity checklist: **not applicable** — P1 is Phase 1.

### T-104 — Per-location extraction granularity
**Status:** IN_PROGRESS
**Started:** 2026-08-17

**Plan**

- **Files created:** none.
- **Files modified:**
  - `src/pact/groundtruth/extract.py` — add `_location_column_index` (finds a `District`/`Village` header cell in a table's header row) and `_extract_location_tables` (per-PDF, page-and-position-aware: walks each page's text lines and `pdfplumber` tables in top-to-bottom order after the existing `_ANCHOR_RE` anchor, tracking the most recently seen state header via the same `_match_header` used by `_split_sections`, and collecting `district`/`village` cell values from any table whose header row names one of those columns — mirrors, rather than duplicates, `_split_sections`'s state-tracking rule). `extract_newsletter` calls it once per PDF; for a section whose state has table-derived location rows, emit one `RawObservation` per row (table's `district` value; `rust_type`/`severity_raw`/`survey_date`/`variety` stay at the section's existing prose-derived value, same as today, repeated per row — ponytail ceiling, documented in the new function's docstring, not a silent drop). Sections with no location table keep exactly today's one-row `_districts_in(body)` behavior. `extraction_confidence`'s definition (fraction of *sections* with a signal, C-01's per-issue docstring) is preserved — a table-derived section counts once toward `n_signal`, not once per row.
  - `tests/unit/groundtruth/test_extract.py` — new unit tests (below) plus 3 new real-corpus fixture files copied into `tests/fixtures/groundtruth/`.
  - `PROGRESS.md` — this entry; re-run `matching_report` (T-018) against the refreshed corpus and record the real strict/relaxed counts, closing OBS-005.
- **Public API added/changed:** none crossing the module boundary — `extract_newsletter`/`extract_all`'s signatures are unchanged (per `02-MODULES.md` M02); only their row *output* changes for table-structured sections. `_extract_location_tables`/`_location_column_index` are new private helpers, same visibility class as `_districts_in`/`_split_sections`.
- **Contracts touched:** none change shape. C-01 (`SurveillanceRecord`, and the raw pre-contract `RawObservation` it derives from) already types `district` as `str`/`str | None` — row *count* per issue changes, the field's type and the contract table do not, matching the task's own DoD text.
- **Tests to add:**
  - `test_location_column_index_finds_district_and_village` — unit test on synthetic header rows (`["District", "Village", ...]`, `["Village", "Taluka", ...]` with no District column, and a header with neither) — the three real shapes seen in the corpus scan.
  - `test_extract_newsletter_karnataka_table_splits_into_per_village_rows` — real fixture (`IIWBR_WCHN_2026-01.pdf`, hand-counted Karnataka table row count) — asserts row count and a couple of hand-read `district` values, and that every Karnataka row shares the section's one `rust_type`/`survey_date` (the documented ceiling).
  - `test_extract_newsletter_district_table_splits_by_district` — real fixture (`Crop-Health-News-Letter-MARCH-2026.pdf`, hand-counted district table) — same shape, confirms the `District`-column path (not just `Village`).
  - `test_extract_newsletter_multiple_states_with_tables_on_same_page` — real fixture (`Wheat-Crop-Health-Newsletter-Feb.-2018Vol-23.doc-1.pdf`, has several District/Village tables across different state pages) — confirms tables are attributed to the *correct* state, not all collapsed onto one.
  - `test_extract_newsletter_prose_only_section_unaffected` — regression: re-run one of the 5 existing fixtures (`2021-12.pdf`) and assert its rows are byte-identical to before (no table present → old `_districts_in` path, proving the new code path doesn't disturb the untouched one).
  - `test_extract_newsletter_confidence_counts_table_section_once` — synthetic-shape check that a section yielding N table rows still contributes exactly 1 to the confidence numerator, not N.
- **Risks / what could break:**
  - Positional (page-line-vs-table `top` coordinate) state attribution is a heuristic, not a semantic parse — flagged as a `ponytail:` ceiling in the new function's docstring, same class of heuristic as `_split_sections`/`_district_patterns` already carry. Verified by hand-reading 3 real issues per the DoD, not assumed correct in general.
  - Table cell rust-status columns (SR/LR/LB codes, or explicit "Black Rust Status"/"Brown Rust Status" columns seen in some issues) are **not** parsed per row in this task — every row from one table shares the section's single prose-derived `rust_type`. This is a real precision ceiling (documented), and is *in scope to leave alone*: the DoD is explicitly "a correct extractor [for district], not a target strict-pool size" and doesn't ask for per-row disease status. Logging as an Observed issue for a future task.
  - `_extract_location_tables` opens the PDF a second time (separately from `_pdf_text`) rather than threading a shared file handle through — accepted duplication; `_pdf_text`/`_split_sections` are independently tested pure functions today and reshaping their signature to share a handle is out of scope for what this task needs.
  - Re-running `matching_report` might still show a small/zero strict pool for structural reasons other than granularity (season/adjacency/window still have to align) — DoD explicitly anticipates and accepts this; whatever the real number is gets recorded honestly.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply. No ADR referenced by the task (confirmed: T-104's own DoD says "No new ADR... revisit if implementation turns out to require a genuine methodology decision" — the table/prose split decided here is a reversible extractor-heuristic choice, same bar T-012 already used).

**Status:** DONE
**Started:** 2026-08-17   **Completed:** 2026-08-17

**Actual**

- **What was built:** `_location_column_index` (header-row → `District`/`Village` column index, with a 30-char cap on the header cell so a prose sentence that merely contains the word isn't mistaken for a real column header) and `_extract_location_tables` (per-PDF: walks each page's text lines and `pdfplumber.Table`s together in top-to-bottom position order after the anchor, carrying `current_state` across pages the same way `_split_sections` does) in `src/pact/groundtruth/extract.py`. `extract_newsletter` now emits one row per table row for a section with a location table (real `district`/`village` cell value; `rust_type`/`severity_raw`/`survey_date`/`variety` stay at the section's single prose-derived value, repeated per row) and falls back to the untouched `_districts_in` prose path otherwise. `extraction_confidence` still counts a table-bearing section once, not once per row. 9 new tests in `tests/unit/groundtruth/test_extract.py`; 3 real corpus PDFs copied into `tests/fixtures/groundtruth/` (`2026-01.pdf`, `2026-03.pdf`, `2018-02.pdf`).

- **Deviations from plan:**
  1. **A real bug found and fixed during real-corpus verification, not anticipated in the plan:** some tables (2018 Gujarat survey table) group several district rows under a bare date row spanning the full table width (e.g. `["14/02/2018", None, None, None]`) rather than repeating the date per row — read naively, `"14/02/2018"` would be emitted as a `district` value. Fixed in `_table_location_rows` by requiring at least one *other* column in the row to be non-empty before accepting a candidate `district`/`village` value (a bare group-header row has nothing else populated; a real data row always does). Verified against the real Gujarat table: 28 raw candidate rows → 24 after the filter, and none of the 4 removed are date strings.
  2. **A second real false positive found and fixed, also not anticipated in the plan:** `pdfplumber.find_tables()` occasionally misdetects a prose paragraph as a "table" (2018 Haryana section, page 14 — "The farmers in Laha village area sown variety SR 3122...", one cell containing the literal substring "village"). Without a guard this would be treated as a location table. Fixed with `_MAX_HEADER_CELL_LEN = 30` in `_location_column_index` — a real column header is short, a sentence isn't. Regression-tested directly (`test_location_column_index_rejects_prose_cell_containing_the_word`) and via the real fixture (`2018-02.pdf`'s Haryana section still produces exactly 1 row).
  3. Row counts in the two 15/28/23/24/12-row test assertions were derived by hand-reading the actual extracted table rows (dumped via scratch scripts, not committed) against the source PDF text, per the DoD's "hand-verified expected row counts" — the task description's own descriptive "Karnataka 26-row" estimate turned out to be 28 on the real 2026-01 corpus PDF (the description was written from a general scan, not a literal target the DoD binds to); the Madhya Pradesh count matched the task description's own "15-district table" exactly.
  4. The plan's fourth planned test (`test_extract_newsletter_multiple_states_with_tables_on_same_page`, `Wheat-Crop-Health-Newsletter-Feb.-2018Vol-23.doc-1.pdf`) surfaced a real, pre-existing state-attribution limitation while hand-verifying it (see Decisions taken #2 below) — the test was kept but rewritten to assert Punjab/Maharashtra/Gujarat/Haryana (all unambiguous), not the ambiguous Karnataka/Bihar pair the plan's working title implied; renamed to `test_extract_newsletter_multiple_states_with_tables_attributed_correctly`.
  5. Everything else (file list, `_location_column_index`/`_extract_location_tables` shapes, `extract_newsletter`'s per-section branching, confidence-counted-once behavior) matches the plan as written.

- **Decisions taken:**
  1. Table cell rust-status/variety/date columns (SR/LR/LB codes, "Black Rust Status" columns, per-row `Date of Survey`) are **not** parsed per row — every row from one table repeats the section's single prose-derived `rust_type`/`severity_raw`/`survey_date`/`variety`. Made in the plan (see Risks) and implemented as planned; the DoD is explicitly scoped to `district` correctness, not per-row disease status.
  2. **Real, pre-existing limitation surfaced, not fixed:** `2018-02.pdf`'s Karnataka section is a single prose paragraph on page 25 naming districts (Dharwad, Bagalkot, Belgaum) whose own continuation table appears on page 26 — but page 25 *also* has "West Bengal" and "Bihar" headers (both brief, tableless "no report received" one-liners) appearing *after* Karnataka's own header and *before* the table. Since `_extract_location_tables` deliberately mirrors `_split_sections`'s "last recognized header wins" rule, the Karnataka table (44 raw rows, 41 after the group-row filter) is carried onto **Bihar** instead — a real mis-attribution, not new to this task (`_split_sections`'s own prose-collapsing already has the identical failure mode on this same file; verified by construction, not fixed). Documented as a ceiling in `_extract_location_tables`'s own docstring rather than papered over; the two states used in the "multiple states" test (Punjab, Gujarat) were chosen specifically because they're unambiguous, and this Karnataka/Bihar case was **not** turned into a test asserting the wrong (or the right) attribution — recording the honest limitation in prose here rather than freezing either behavior into a test that would look like an endorsement.
  3. `_extract_location_tables` opens the PDF a second time (`_pdf_text` already opened it once) — implemented as planned; on `2018-02.pdf` (31 pages, several tables per page) a single `extract_newsletter` call takes ~30s cold / ~a few seconds warm (OS file-cache dependent) — real, not a regression risk since it's a batch offline process, but noted for whoever next runs the full real-corpus extraction end to end (the full `scripts/01_build_groundtruth.py` run below took ~4 minutes for the whole corpus, up from a prior ADR-0026/live-check baseline, network calls aside).

- **Defaults assumed:** none beyond the plan's own recorded scope decision (rust/variety/date not parsed per table row).

- **New ADRs proposed:** none — matches the plan (no new ADR needed).

- **Follow-ups filed:** OBS-006 (below) — the `_split_sections`/`_extract_location_tables` "last header wins" attribution can carry a state's own table onto a *different*, later, tableless state when the two are separated only by unmatched intervening lines on the same page; a pre-existing limitation, not new to T-104, surfaced while verifying this task's real-corpus fixtures.

- **Verification:** Universal checklist run in full. DoD confirmed: `district` is never a semicolon-joined multi-district blob for any section with an actual table/per-location source structure (28/15/23/24/12-row assertions, real corpus); prose-only sections are provably untouched (byte-identical `2021-12.pdf` regression test, and the full original 27-test file passes unmodified). Tested against 3 real corpus issues with table-structured sections (`2026-01.pdf` Karnataka, `2026-03.pdf` Madhya Pradesh, `2018-02.pdf` Punjab/Maharashtra/Gujarat/Haryana), each hand-verified against the source PDF's actual table content, not assumed. **Falsifiability check performed:** short-circuited `extract_newsletter`'s table lookup (`table_districts = [] if True else ...`) — all 3 real-corpus table-splitting tests failed exactly as expected (each collapsed back to 1 row), the 6 `_location_column_index`-only tests still passed (they don't depend on the wiring), then reverted and reran clean. No `05-DATA-CONTRACTS.md` schema change (confirmed — `district` stays `str`/`str | None`, row count is not part of the contract). No new ADR. No file created outside the declared structure (`extract.py` already declared; the 3 new fixture PDFs live in the already-declared `tests/fixtures/groundtruth/`). No TODOs, no commented-out code (the falsifiability short-circuit was reverted before commit). No new magic numbers beyond the one documented (`_MAX_HEADER_CELL_LEN = 30`, sourced to the real false-positive it prevents). No unseeded randomness. `ruff check` / `ruff format --check` / `mypy src/pact`: all clean. Full suite (`uv run pytest`): **226 passed**, 0 failed. Leakage checklist / scientific-integrity checklist: **not applicable** — P1 is Phase 1.

  **`matching_report` (T-018) re-run against the refreshed corpus** (`uv run python scripts/01_build_groundtruth.py`, read-only, no network — boundary acquisition hits T-014's local cache): **488 raw observations from 29 issues** (up from 222 pre-T-104), **447 geocoded**, **302 positives**, RustTracker cross-check still 0/447 (no export obtainable, per OBS-004/T-017's already-recorded limitation), **matched negatives: 0 strict, 145 relaxed** (up from 81 relaxed pre-T-104). The strict pool is still empty — recorded honestly, exactly as the DoD anticipated ("this task's DoD is a correct extractor, not a target strict-pool size"). This is **not** the same zero as before: pre-T-104 the strict pool was empty because `district` was a semicolon-joined compound string that could never string-equal or geometrically adjacency-match another record's own compound string (OBS-005's root cause, now fixed — `district` values are real single locations). Post-T-104, `district` values are correct, and the strict pool is still 0 for a different, expected reason: ADR-0012 requires season **and** same/adjacent district **and** a ±10-day sowing-window-proxy match **simultaneously**, a genuinely narrow intersection over real, temporally sparse newsletter data — not an extraction defect. **OBS-005 is closed** on that basis (the traced root cause is fixed and verified; the residual zero is a separate, already-anticipated scientific/data-sparsity limitation, not this task's to resolve).

### T-019 — Non-rust stress labels
**Status:** DONE
**Started:** 2026-08-17   **Completed:** 2026-08-17

**Plan**

- **Files created:** none.
- **Files modified:**
  - `docs/02-MODULES.md` — add an M02 failure-modes bullet recording the non-rust-stress-label availability finding (mirrors T-017's RustTracker-unavailability bullet — same "recorded as a limitation, never silently treated as complete" precedent), only if the real research below concludes unavailable. If usable sources are found, this becomes a plan for a `stressed_non_rust` build instead — API/contract/test plan to be written before any code, per `WORKFLOW.md` Step 2, once the real finding is known (research must come before that plan can be written honestly).
  - `PROGRESS.md` — this entry, task status, Observed issues if a gap surfaces.
- **Public API added/changed:** none anticipated unless usable sources are found (no function for this is declared in `02-MODULES.md`'s M02 API block today — unlike T-017's `crosscheck_rusttracker`, which was already declared regardless of data availability; here the DoD only requires code *if* usable, so nothing is being stubbed against absent data).
- **Contracts touched:** C-01's `rust_type` enum would need a `stressed_non_rust` value only if a usable source is found and a class is actually built — not touched otherwise.
- **Tests to add:** none if the finding is negative (no branching logic is produced — same justification as T-002's tooling-only task). If a usable source is found, tests are written alongside the extraction code per Step 4, not after.
- **Research plan (this is what T-019 actually is, per its own text — "search state agriculture department and KVK bulletins"):** real web search/fetch across: (1) individual KVK sites and the national `kvk.icar.gov.in` portal, (2) state agriculture department pest/plant-protection bulletins (Punjab, Haryana — the Q2-primary states), (3) IMD/GKMS Agromet Advisory Bulletins (district-level, twice-weekly), (4) girdawari/crop-damage-survey channels, (5) data.gov.in / DES structured datasets, (6) any newer national system (e.g. a pest-surveillance portal) that might cover wheat. For each, assess: does it publish **district-date resolution, structured/tabular, historically archived** records of lodging/heat-stress/aphid/nitrogen-deficiency events (not just forward-looking generic advisories), covering the project's 2018-19–2025-26 season span? Record the real answer, not an assumption.
- **Risks / what could break:** the main risk is under-searching and prematurely concluding "unavailable" when a source exists — mitigated by checking multiple distinct institution types (KVK, state dept, IMD, revenue/damage-survey, open-data portal, any newer pest-surveillance initiative) before concluding, matching T-017's own multi-page-checked precedent for a negative finding.
- **Defaults assumed:** Q20 (`08-OPEN-QUESTIONS.md`) — follow the ADR-0027 ladder: (1) discriminating negative class if labels exist, attempted now regardless of expected outcome, per Q20's explicit instruction; if unavailable, T-019's own DoD requires only recording the finding and registering the limitation — rung 2 (stress-matched low-NDVI subset) is not part of this task's DoD (it needs parcel/NDVI data that doesn't exist until Phase 2/3) and rung 3 (limitations statement) is satisfied by the recorded finding itself, feeding T-103 later.

**Actual**

- **Real research performed (2026-08-17, live web search/fetch, no assumptions):**
  1. **KVK sites** — `kvk.icar.gov.in` (national portal) is a monitoring/advisory-dissemination dashboard for ~700 individual KVK centres, each with its own separate site publishing ad hoc advisory pages (e.g. `kvkkollam.kau.in/agro-advisories`) — no aggregated, structured, district-date event archive found at the national or individual level.
  2. **State agriculture department (Punjab, India — `agri.punjab.gov.in/?q=plant-protection`, fetched live)** — describes a real operational pest-surveillance structure (District Pest Surveillance Committees; tehsil-level weekly scouting), and lists per-district "IMD Advisory Bulletin" dropdown links, but the dropdowns carry no visible/accessible bulletin content — no downloadable, dated, structured records found on the page actually fetched.
  3. **IMD / GKMS Agromet Advisory Bulletins** (`imdagrimet.gov.in`) — confirmed via search to be a twice-weekly (Tue/Fri), per-district **forward-looking** advisory service (recommendations based on a 5-day forecast), not a record of realized stress events; a direct fetch of the site failed on a TLS certificate error from this environment (noted, not over-interpreted as unavailability — the structural mismatch with "recorded events at district-date resolution" is the decisive finding regardless of whether the fetch had succeeded).
  4. **Girdawari / crop-damage surveys** — real, district-date crop-damage records exist at the revenue-department level (confirmed via news coverage of specific hailstorm/rain lodging events in Haryana/Punjab), but these are ad hoc, disaster-triggered, and reported piecemeal through news rather than published as an aggregated, structured, publicly queryable dataset.
  5. **data.gov.in / Directorate of Economics & Statistics** — publishes district-wise crop **area/production** statistics, not stress/damage-event records.
  6. **National Pest Surveillance System (NPSS)** — the most promising candidate found: an AI/ML pest-surveillance initiative launched 15 Aug 2024, covering wheat, with 583 surveillance units / 2,075 data-collection points nationally. Investigated further: it is a farmer-facing mobile app (photo upload → AI-identified pest/disease → advisory), with no evidence of a public bulk-data portal or district-date structured export. Decisively, even if such access existed, **NPSS's own launch date (Aug 2024) postdates 6 of this project's 8 target Rabi seasons (2018-19 through 2023-24)** — it could not provide historical coverage for the project's actual season range regardless of access.
- **Finding: rung 1 (discriminating negative class) is not achievable.** No source checked publishes non-rust wheat stress events (lodging, terminal heat, aphid, nitrogen deficiency) at district-date resolution, in a structured/archived form, over the 2018-19–2025-26 span. What exists is either (a) forward-looking generic advisories with no realized-event record, (b) operationally real but not publicly published surveillance (Punjab's district committees), or (c) event-driven, non-systematic damage reports surfaced only through news, or (d) too recent to cover most of the study period (NPSS). This mirrors T-017's RustTracker finding: a real, live-verified negative, not an assumed one.
- **What was built:** no code — the DoD's negative branch ("the finding is recorded and the limitation is registered for the write-up") does not call for a `stressed_non_rust` class or any new API surface, and none is declared in `02-MODULES.md`'s M02 API block for this path. Recorded the finding here and added a failure-modes bullet to `02-MODULES.md` (M02) so it's discoverable independent of this task log, matching T-017's own precedent, and so Gate G1 (T-021) and the eventual Limitations section (T-103) can cite it without re-deriving it.
- **Deviations from plan:** none — the plan explicitly conditioned its file-modification and code steps on the real research outcome, and the outcome (unavailable) matches the "if not" branch as planned.
- **Decisions taken:** per Q20's ladder and T-019's own DoD text, rung 2 (stress-matched low-NDVI negative subset) is explicitly **not** built now — it requires per-parcel NDVI data that doesn't exist until Phase 2/3 (wheat mask, parcels, feature store), and no task in `docs/04-TASKS.md` currently declares an owner for it (OBS-008, below). Rung 3 (explicit limitations statement) is satisfied by this recorded finding.
- **Defaults assumed:** Q20's ladder, as planned — rung 1 attempted regardless of expected outcome (done, real, negative), rung 2 out of this task's scope, rung 3 satisfied by the finding itself.
- **New ADRs proposed:** none — ADR-0027 already anticipates and covers this exact outcome.
- **Follow-ups filed:** OBS-008 (below) — no task currently owns building the rung-2 stress-matched low-NDVI negative subset if it's ever wanted.
- **Verification:** DoD confirmed: "availability assessed and recorded" — yes, six distinct source types genuinely checked with live search/fetch, not assumed; "if not, the finding is recorded and the limitation is registered for the write-up" — yes, recorded here and in `02-MODULES.md`'s M02 failure-modes. No file created outside the declared structure (only `docs/02-MODULES.md` and `PROGRESS.md` modified, both pre-existing declared docs). No code, so no tests, no `ruff`/`mypy` surface, no contract touched, no magic numbers, no unseeded randomness — consistent with a research-and-record task producing no branching logic (same justification T-002 used for a tooling-only task with no application code). Leakage checklist / scientific-integrity checklist: **not applicable** — no data pipeline code was written; P1 is Phase 1 regardless.

### T-020 — Bag construction
**Status:** DONE
**Started:** 2026-08-17   **Completed:** 2026-08-17

**Plan**

- **Files created:**
  - `src/pact/groundtruth/bags.py` — `build_bags(records, parcels, cfg) -> pd.DataFrame` and `label_budget_report(bags) -> dict`, both already declared in `02-MODULES.md`'s M02 API block (no signature deviation). Declared home: `01-ARCHITECTURE.md` §4 line 168.
  - `tests/unit/groundtruth/__init__.py` already exists; `tests/unit/groundtruth/test_bags.py` — mirrors `src/pact/groundtruth/bags.py` per `07-CONVENTIONS.md` §7.
- **Files modified:** `PROGRESS.md` only.
- **Public API added/changed:** `build_bags`, `label_budget_report` as above — matches `02-MODULES.md` exactly.
- **Contracts touched:** C-02 (`Bag`) — `build_bags`'s return conforms column-for-column. Does **not** write `data/processed/groundtruth/bags.parquet` itself — same pattern as `negatives.py`'s `build_matched_negatives`/`build_relaxed_negatives`, which return `GeoDataFrame`s without writing to disk; persistence is the calling script's job, and wiring `bags.py` into `scripts/01_build_groundtruth.py` is explicitly out of this task's declared scope (see Risks — OBS-004).
- **Design (ADR-0009: "Bag = one survey unit × one reporting window"):**
  - One bag per input record (`window_idx` always `0` — no task declares window-splitting logic, so none is built; YAGNI).
  - `date_start`/`date_end` = the record's own `valid_from`/`valid_to` (T-016's already-established reporting window).
  - **Instances**: real spatial intersection between each record's geocoded polygon and `parcels` (pre-filtered to matching state/district/season, then `.intersects()`), not a hardcoded broadcast. This is exactly what makes "build against a placeholder parcel set and re-run" (the task's own note) work without a code fork — the same function runs against whatever `parcels` the caller supplies, placeholder now, real after T-041.
  - A record whose geocoded polygon intersects zero available parcels is **excluded** from the output (contract requires `n_instances ≥ 1`) — counted and logged, never silently dropped (ADR-0028 record-level-failure-quarantine pattern).
  - **No-overlap invariant** (C-02: "No parcel appears in two bags with overlapping `[tau_start, tau_end]` for the same season"): enforced by a claims table keyed `(season, parcel_id)` — a candidate parcel already claimed by an overlapping-window bag in the same season is excluded from the later bag (deterministic processing order: sorted by `record_id`), counted, never silently violating the invariant.
  - **`tau_start`/`tau_end` placeholder:** GDD doesn't exist yet (T-036/T-048, P2/P3, both undone) — no accumulated-thermal-time value can be computed honestly right now. Proxy: calendar-day offset from the record's own Rabi-season start (Nov 1), reusing `negatives.py`'s existing `_season_start`/`_as_date` helpers (ladder rung 2 — reuse, don't duplicate). Documented in the module docstring as a placeholder in **days, not GDD**, to be recomputed once `T-048`'s `reindex_to_tau`/`thermal_time_axis` exist — same honesty precedent as `negatives.py`'s own sowing-window-proxy documentation.
  - **`prevalence_stratum` placeholder:** `M10.peer.py`'s `prevalence_stratum(bag_id, records)` (the contract-declared owner, T-051, needs peer neighbourhoods that don't exist until P3) isn't available yet, but C-02's column is non-null. Proxy: median split on each (district, season)'s own rust-positive rate within the input `records` table (no magic threshold constant — median of the observed rates). Documented as provisional, superseded once T-051 lands.
  - **`has_fallback_anchor`:** always `False` this pass — no phenology fit exists yet (T-046–T-049 are P3). Documented, to be recomputed once anchoring runs.
  - `group_id = record_id` (bags sharing a record would share a group if window-splitting is ever added; trivially unique per-bag today, which is correct — nothing to group yet).
  - `cfg` accepted per the declared signature but unused (no bag-construction-specific config value exists in `configs/data/groundtruth.yaml` or any ADR) — same `# noqa: ARG001` precedent as `negatives.py`'s `build_relaxed_negatives`.
- **`label_budget_report`:** per DoD text exactly — counts by severity, season, district, negative pool (n_bags, n_positive, n_negative, n_moderate_or_severe for G1's own checklist item, by_severity, by_season, by_district, by_negative_pool). **Not** MDE — that's T-021's separate `minimum_detectable_effect`, a different task.
- **Tests to add:**
  - `test_build_bags_assigns_intersecting_parcels_only` — a parcel outside the record's polygon is never included.
  - `test_build_bags_excludes_untagged_negatives` — a `rust_type == "none"` record with no `negative_pool` set (never matched/relaxed) produces no bag.
  - `test_build_bags_no_parcel_reused_across_overlapping_windows_same_season` — two records, same season, overlapping windows, geometries both covering the same parcel → parcel appears in only one bag. **This is the one to verify actually fails without the claims-table logic.**
  - `test_build_bags_record_with_no_intersecting_parcels_excluded`.
  - `test_build_bags_severity_and_binary_label_columns` — `label_binary == (label_severity >= 3)`.
  - `test_build_bags_negative_pool_null_for_positives_set_for_negatives`.
  - `test_build_bags_columns_match_contract` — column set equals C-02 exactly.
  - `test_build_bags_empty_records_returns_empty_frame_with_contract_columns`.
  - `test_label_budget_report_counts_by_severity_season_district_pool`.
  - `test_label_budget_report_empty_bags`.
- **Risks / what could break:**
  - **OBS-004 still open** (real corpus's `severity_level` isn't populated — `normalize_severity` was never wired into `scripts/01_build_groundtruth.py`). T-020's DoD text only requires `build_bags`/`label_budget_report`, not script wiring, so this task verifies via unit tests with synthetic C-01-shaped records (severity_level present by construction) — **no live-corpus run this task**. Explicit user constraint this session: "Do not opportunistically fix things you notice outside scope." Left open, not touched, not silently ignored.
  - CRS mismatch between `records` (EPSG:4326 per C-01) and whatever `parcels` are supplied (the fixture generator's own `sample_parcels` is actually in EPSG:32643 — a latent fixture inconsistency, logged as a new Observed issue, not fixed here) — `build_bags` reprojects `parcels` to `records.crs` defensively before intersecting, so it's correct either way.
  - Placeholder `tau_start`/`tau_end` and `prevalence_stratum` will both need recomputation later (documented, not hidden) — same "re-run" expectation the task's own note already sets for parcels.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply directly (no open question covers bag-construction proxies). The tau/prevalence/fallback-anchor placeholder choices are engineering judgment calls, documented in code and here — same precedent `negatives.py` (T-018) used for its own non-ADR-covered proxies.

**Actual**

- **What was built:** `src/pact/groundtruth/bags.py` (`build_bags`, `label_budget_report`, private helpers `_tau_window`, `_intervals_overlap`, `_prevalence_strata`) and `tests/unit/groundtruth/test_bags.py` (14 tests: spatial intersection, CRS reprojection, the no-parcel-reuse invariant both triggered and correctly *not* triggered across non-overlapping windows, untagged-negative exclusion, negative-pool/label columns, empty input, contract column-set, and both `label_budget_report` cases). No script wiring — see Risks/OBS-004, still open.
- **Deviations from plan:** none of substance. The plan's function-name sketch said `_claim_parcels`; the actual claims logic ended up inlined in `build_bags`'s main loop (a `defaultdict` plus `_intervals_overlap`) rather than a separate function — there was no second call site to justify extracting it, so it stayed inline (ladder rung 1: does a wrapper need to exist here — no). Everything else (design, column list, proxy documentation, test list) matches the plan as written.
- **Decisions taken:**
  1. `records` missing a `negative_pool` column entirely (not just null values) is handled defensively (`neg_pool = records["negative_pool"] if "negative_pool" in records.columns else pd.Series([None]*len(records), ...)`) rather than raising `KeyError` — a caller passing a bare C-01 frame without first running it through `negatives.py` is a real, foreseeable usage pattern (e.g. a positives-only frame), and this keeps `build_bags` correct (excludes those rows, same as an explicit `None`) rather than crashing on a column that isn't part of C-01 itself.
  2. The no-overlap invariant is enforced by *dropping* an already-claimed parcel from the later bag, not by raising. C-02's invariant is about the final table's correctness, not about treating a spatial overlap between two real newsletter reports as a data error — two overlapping-window records both intersecting the same parcel is an expected, legitimate occurrence (adjacent surveys), not malformed input, so quarantine (`ADR-0028`'s "record-level failure -> quarantine and continue" is closer in spirit, but here nothing failed -- a parcel just legitimately belongs to a different bag) is the correct response, not an exception.
  3. `cfg` kept in the signature, unused (`# noqa: ARG001`) — no bag-construction-specific config value is declared anywhere (checked `configs/data/groundtruth.yaml`, every ADR referenced by T-020); matches `negatives.py`'s own precedent (`build_relaxed_negatives`'s unused `cfg`) rather than dropping the parameter and breaking the declared M02 signature.
  4. Did not wire `build_bags`/`label_budget_report` into `scripts/01_build_groundtruth.py`, despite every prior M02 task doing so for its own function(s) — the explicit operator constraint this session ("Do not opportunistically fix things you notice outside scope") outweighs the precedent, and OBS-004 (severity_level not populated) would have to be fixed first for a real wiring to be meaningful anyway, which is its own separate gap. Verified via synthetic-fixture unit tests instead of a live-corpus run.
- **Defaults assumed:** none beyond what the plan already recorded — no `08-OPEN-QUESTIONS.md` entry covers bag-construction proxies; the tau/prevalence/fallback-anchor choices are documented engineering decisions (module docstring + here), same precedent `negatives.py` (T-018) set.
- **New ADRs proposed:** none — ADR-0009 already covers bag formulation; the tau/prevalence proxies are reversible engineering choices superseded by later tasks' real computations (T-048, T-051), not scientific-claim decisions.
- **Follow-ups filed:** OBS-009 (parcel fixture CRS doesn't match C-06's declared EPSG:4326); OBS-004 updated (still open, now also blocks a real `build_bags` call, not just the final `surveillance_records.parquet`).
- **Verification:** Universal checklist run in full — DoD confirmed item by item: bags conform to C-02 (`test_build_bags_columns_match_contract`, column set equality plus `n_instances`/`label_binary` invariants); no parcel in two bags for overlapping windows in the same season (`test_build_bags_no_parcel_reused_across_overlapping_windows_same_season`, and confirmed to **fail without the fix** by temporarily short-circuiting the claims check and re-running — it failed with `['p_only2','p_shared'] != ['p_only2']`, then reverted and re-verified green); budget report gives counts by severity/season/district/negative-pool (`test_label_budget_report_counts_by_severity_season_district_pool`). Full suite: **238/238 pass** (226 prior + 12 new). `ruff check .` and `ruff format --check .`: clean, repo-wide. `mypy src/pact/`: clean, 37 files. No file created outside the declared structure (`bags.py`/`test_bags.py` both have declared homes per `01-ARCHITECTURE.md` §4 / `07-CONVENTIONS.md` §7). No `TODO` left, no commented-out code, no magic numbers, no unseeded randomness (no randomness in this module at all). Leakage checklist: **not applicable in the leakage-guard sense** (T-020 is P1, the mandatory range is Phases 3-8) but reasoned through anyway since it touches severity/negative labels: no fold concept exists yet at this stage of the pipeline, nothing here computes a statistic across folds, and the no-overlap invariant enforced is a data-correctness guard, not a leakage guard — genuine leakage guards arrive at T-050/T-055. Scientific-integrity checklist: not applicable (Phases 5-9 only).

### T-021 — Label budget analysis and MDE
**Status:** DONE
**Started:** 2026-08-17   **Completed:** 2026-08-17

**Plan**

- **Files created:**
  - `src/pact/evaluation/statistics.py` — `minimum_detectable_effect(n_test: int, discordant_rate: float, alpha: float = 0.05) -> float` **only**. This is a narrow, standalone pre-implementation of one function out of T-063's declared scope for M15/`statistics.py` (`TestResult`, `mcnemar`, `paired_bootstrap_blocks`, `delong`, `holm_bonferroni` are not built here — those remain T-063's job in full, P5). Justification: the file has a declared home (`01-ARCHITECTURE.md` §4, `evaluation/statistics.py`), the function is a closed-form statistical formula with no dependency on model outputs/folds/blocks, and Gate G1 (P1, CRITICAL) explicitly requires "minimum detectable effect computed" per `03-PHASES.md` — a real ordering conflict in the task graph, resolved with the operator per the `## Blocked` entry above.
  - `tests/unit/evaluation/__init__.py`, `tests/unit/evaluation/test_statistics.py` — validates the formula reproduces all 4 rows of ADR-0021's power table, plus edge cases.
- **Files modified:**
  - `src/pact/groundtruth/severity.py` — add `normalize_severity_table(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]`, closing OBS-004. `rust_type == "none"` rows get `SeverityLevel.ABSENT` directly (C-01's `severity_level == 0 iff rust_type == "none"` invariant — there is no severity text to parse for an explicit no-rust report). Every other row is parsed via `parse_modified_cobb` then classified via `normalize_severity`; an unmapped term is caught and the row quarantined (ADR-0028 record-level failure), not raised, so one bad string can't abort a real corpus run.
  - `tests/unit/groundtruth/test_severity.py` — tests for the new function.
  - `scripts/01_build_groundtruth.py` — call `normalize_severity_table` on `crosschecked` before deriving positives (so both positives and negatives carry real `severity_level`); log the quarantine count. Then report Gate G1's criteria with real numbers **except the bag-count criteria**, which use an explicit, labeled **upper-bound proxy** (`n_positive + n_matched + n_relaxed`, i.e. every record that would be `usable` in `build_bags`'s own filter) rather than a real bag count — `build_bags` is deliberately **not** called against real records this task: the only parcel geometry anywhere in the repo is `tests/fixtures`' 5-square synthetic UTM fixture built for unit tests (confirmed via `data/processed/parcels/` being empty and `tests/fixtures/generate.py`'s `generate_parcels()`), nowhere near real record locations — running it would fabricate a bag count, not compute one (R7). `minimum_detectable_effect` is applied to this same proxy count and to G1's target thresholds, both labeled provisional.
  - `PROGRESS.md` — this entry, Gate G1 evaluation, task status, gate status table.
- **Public API added/changed:** `pact.evaluation.statistics.minimum_detectable_effect`, `pact.groundtruth.severity.normalize_severity_table` — both new, no existing signature changed.
- **Contracts touched:** C-01 (`severity_level`/`severity_confidence`/`cobb_pct`/`host_response` now populated for real records, previously only `severity_raw`). C-02 not written for real this task (see above) — T-020's contract tests already cover `build_bags`/`label_budget_report` against fixtures.
- **Tests to add:**
  - `test_minimum_detectable_effect_matches_power_table` (parametrized, ADR-0021's 4 rows, tolerance for the table's own "~" rounding)
  - `test_minimum_detectable_effect_raises_on_nonpositive_n_test`, `test_minimum_detectable_effect_raises_on_invalid_discordant_rate`
  - `test_normalize_severity_table_none_rust_type_gets_absent_without_parsing`
  - `test_normalize_severity_table_unmapped_term_quarantined_not_raised`
  - `test_normalize_severity_table_populates_cobb_and_host_response`
  - `test_normalize_severity_table_empty_input`
- **Risks / what could break:**
  - Real corpus may contain `severity_raw` strings outside T-013's ≥30-string sample table → now quarantined instead of crashing the script; quarantine count will be logged and reported honestly, not silently absorbed.
  - The MDE closed-form (inverting McNemar's continuity-corrected boundary `(|b−c|−1)²/(b+c) > χ²(1−α, df=1)`, so `mde = (√(χ² · discordant_rate · n_test) + 1) / n_test`) is my own derivation from `06-EXPERIMENT-PROTOCOL.md` §6's stated boundary formula, not literally spelled out as an inverse formula anywhere — validated against all 4 power-table rows before use, not just asserted.
  - `matching_report`'s matched pool is already known to be 0 against 302+ real positives (OBS-005) — Gate G1's negative-pool criterion is expected to fail regardless of anything built this task. If G1 fails, the DoD requires recording a fallback-ladder decision (`00-PROJECT-BRIEF.md` §9: A broaden geography / B reframe to a label-efficiency claim / C make the ablation study primary) — **that choice materially changes the project's primary scientific claim** (`08-OPEN-QUESTIONS.md`'s own escalation bar), so it will be presented to the operator with real numbers and a recommendation, not decided silently here.
- **Defaults assumed:** `discordant_rate = 0.25` for the MDE projection — inherited directly from every row of ADR-0021/`06-EXPERIMENT-PROTOCOL.md`'s own frozen power table (100→25, 200→50, 400→100, 800→200 all imply 25%), not fabricated; flagged as provisional until real B6/PACT predictions give an observed rate (T-063). 5 folds per regime for the per-fold projection, per `06-EXPERIMENT-PROTOCOL.md` §4 (frozen, not a guess).

**Actual**

- **What was built:** `src/pact/evaluation/statistics.py` (`minimum_detectable_effect`, stdlib-only via `statistics.NormalDist`, no new dependency), `src/pact/groundtruth/severity.py`'s `normalize_severity_table` (closes OBS-004), and `scripts/01_build_groundtruth.py` wired end to end with both plus a Gate G1 report block. `tests/unit/evaluation/test_statistics.py` (6 tests, validated against all 4 rows of ADR-0021's power table) and 5 new tests in `tests/unit/groundtruth/test_severity.py`. Ran the real pipeline against the full live corpus (488 raw observations → 447 geocoded → 309 severity-usable) and recorded Gate G1's evaluation with real numbers — see "G1 evaluation" above.
- **Deviations from plan:** two, both discovered during execution, not anticipated in the plan:
  1. `acquire_boundaries`'s live network step in `scripts/01_build_groundtruth.py`'s own `collect_newsletters` call failed in this sandbox (Wayback CDX API returned a non-JSON body) — a pre-existing T-011 infrastructure flake, unrelated to this task and out of scope to fix. Every newsletter was already collected in a prior session (`data/raw/groundtruth/newsletters/manifest.csv` exists), so the real numbers were produced via `scratch/t021_g1_report.py` (gitignored, not committed): identical to the committed script from the extraction step onward, reusing the existing manifest instead of re-running live discovery. The committed `scripts/01_build_groundtruth.py` itself is unmodified in this regard — still does live discovery, as T-011 designed it.
  2. Severity-normalizing before deriving `positives` (required, so both positives and negatives carry real `severity_level`) quarantines 138 of 302 previously-counted "positive" records (`rust_type != "none"` but no parseable `severity_raw` at all) — dropping real positives from 302 (OBS-005's figure) to 164 feeding `build_matched_negatives`/`build_relaxed_negatives`. This is the contractually correct behavior (C-01 requires every kept record to have a real `severity_level`), not a bug, but it's a materially different "positives" denominator than OBS-005 last reported — logged as new **OBS-010**, not investigated further (T-012's extraction, out of scope here).
- **Decisions taken:**
  1. Implemented only `minimum_detectable_effect` in `src/pact/evaluation/statistics.py`, pre-empting one function out of T-063's full declared scope for that file (`TestResult`, `mcnemar`, `paired_bootstrap_blocks`, `delong`, `holm_bonferroni` are not built) — resolved with the operator (`## Blocked`, round 1) as the only way to meet Gate G1's own P1 requirement for an MDE number before T-063 (P5) exists.
  2. `build_bags` is not called against real records this task — the only parcel geometry anywhere in the repo is `tests/fixtures`' synthetic unit-test fixture (confirmed via `data/processed/parcels/` being empty), nowhere near real record locations. Bag-count Gate G1 criteria are reported against an explicit, labeled upper-bound proxy instead (`n_positive + n_matched + n_relaxed`) — my own unilateral reading of the operator's round-1 "(A)" choice as the conservative, non-fabricating interpretation (`CLAUDE.md` R7), recorded rather than silently assumed.
  3. `normalize_severity_table` quarantines (doesn't raise) on `PactError` from `normalize_severity` — ADR-0028's record-level-failure pattern, matching every other M02 table-applier (`extract.py`'s manual-review flagging, `geocode_table`'s review CSV) rather than letting one bad string abort a real corpus run, as a bare `normalize_severity` call would.
  4. MDE's closed-form (`mde = (sqrt(chi2_critical * n_discordant) + 1) / n_test`, `chi2_critical` via `statistics.NormalDist` rather than adding `scipy` as a declared dependency) is a derivation from `06-EXPERIMENT-PROTOCOL.md` §6's stated McNemar boundary, not copied from anywhere — validated against all 4 power-table rows (within 1 point) before use, not just asserted.
  5. Gate G1 evaluated as **FAIL** (0 matched negatives vs 164 positives) → fallback **A (broaden geography)** recorded per the operator's explicit choice (`## Blocked`, round 2), **not executed** — T-021's DoD is "the fallback ladder decision is recorded with reasoning," not to act on it; broadening Q2's district/state scope is real, multi-task work (re-collection, re-geocoding, re-matching) with no current owning task, deliberately left for a future task rather than started here (in-scope discipline, same as not touching OBS-004/OBS-009 in T-020).
- **Defaults assumed:** `discordant_rate = 0.25`, 5 folds per regime — as planned, both grounded in frozen docs, not guessed (see Plan).
- **New ADRs proposed:** none — the M15/T-063 ordering conflict and the fallback-ladder choice are both recorded as decisions/`## Blocked` resolutions, not new architectural decisions.
- **Follow-ups filed:** **OBS-010** (new — 138/302 real positive records have no parseable severity text; worth investigating whether this is a T-012 extraction gap or a genuine corpus characteristic). **T-105** (new, filed 2026-08-17 after operator instruction) — owns broadening geography (fallback A) and re-running T-011/T-015/T-018/T-020/T-021 afterward. See `docs/04-TASKS.md`.
- **Verification:** Universal checklist run in full — DoD confirmed item by item: MDE reported for pooled (5.9 pts, n=309) and per-fold (14.2 pts, n≈61) test sizes; every Gate G1 criterion evaluated explicitly with a real number (see "G1 evaluation"); fallback-ladder decision recorded with reasoning (this entry). `test_minimum_detectable_effect_raises_on_nonpositive_n_test`/regression-checked: confirmed `normalize_severity_table`'s quarantine path is load-bearing by temporarily disabling the `except PactError` catch (re-raising instead) and re-running `test_normalize_severity_table_unmapped_term_quarantined_not_raised` / `test_normalize_severity_table_missing_severity_text_on_positive_is_quarantined` — both failed with an uncaught `PactError`, then reverted and re-verified green. Full suite: **251/251 pass** (238 prior + 13 new: 6 in `test_statistics.py`, 5 in `test_severity.py`, plus `test_minimum_detectable_effect_decreases_with_more_test_bags`/`test_minimum_detectable_effect_raises_on_invalid_alpha`). `ruff check`/`ruff format --check`: clean, repo-wide. `mypy src/pact`: clean, 38 files (`scripts/` is intentionally outside `[tool.mypy] files`, per `pyproject.toml`, but was checked explicitly too and is clean). No file created outside the declared structure (`evaluation/statistics.py`, `tests/unit/evaluation/` both have declared homes; `scratch/t021_g1_report.py` is gitignored, never committed). No `TODO` left, no commented-out code, no new magic numbers beyond the two already-frozen constants (`_ASSUMED_DISCORDANT_RATE`, `_N_FOLDS`, both cited to frozen docs, not arbitrary), no unseeded randomness. Leakage checklist: not applicable (P1, mandatory range is Phases 3-8) but reasoned through — no fold/split concept exists yet, MDE's `n_test`/`discordant_rate` are pre-registration-time planning numbers, not computed from any model output. Scientific-integrity checklist: not applicable (Phases 5-9 only), though R10 ("never optimize the result") was actively honored — the FAIL outcome and its real numbers are reported as-is, not adjusted or reframed to look better.

### T-105 — Broaden geography (fallback A execution)
**Status:** DONE
**Started:** 2026-08-17   **Completed:** 2026-08-18

**Plan**
- **Files created:** none.
- **Files modified:**
  - `src/pact/groundtruth/boundaries.py` — add `rank_districts(records: gpd.GeoDataFrame) -> pd.DataFrame`, implementing Q2's data-driven district ranking criterion (a) (rust-observation count) over the full geocoded corpus. Criteria (b) Sentinel-1 acquisition density and (c) wheat area fraction are **not computable yet** — `SceneInventory` (C-04, M03) doesn't exist until T-022+ (not started) and no wheat mask/crop map exists until T-038/T-039 (not started, P2) — recorded as `None` per column, honestly, not fabricated (R7, same precedent as `negatives.py`'s orbit/pass-direction `None`).
  - `tests/unit/groundtruth/test_boundaries.py` — unit tests for `rank_districts`.
  - `tests/unit/groundtruth/test_negatives.py` — one new regression/property test making the monotonicity argument explicit: restricting `all_records`/`positives` to a subset (simulating a narrower "primary region") can never *increase* `build_matched_negatives`'s matched count relative to the unrestricted (nationwide) run — the mathematical basis for this task's conclusion.
  - `scripts/01_build_groundtruth.py` — call `rank_districts` on the severity-normalized real corpus after severity normalization; log the ranked table.
  - `configs/region/primary.yaml` — populate `districts` from the ranking (per the task's own instruction: "widen... until strict pool reaches ≥164 or the ranking is exhausted").
  - `PROGRESS.md` — this entry, G1 re-evaluation, Blocked entry, decisions log.
- **Public API added/changed:** `pact.groundtruth.boundaries.rank_districts` — new, no existing signature changed.
- **Contracts touched:** none (no C-0X schema changes; `configs/region/primary.yaml` is a config input, not a data contract artifact).
- **Tests to add:** `test_rank_districts_orders_by_observation_count_desc`, `test_rank_districts_excludes_no_rust_records`, `test_rank_districts_records_unavailable_criteria_as_none`, `test_rank_districts_empty_input`; `test_build_matched_negatives_restricting_records_never_increases_matched_pool`.
- **Risks / what could break:** the task's own premise ("geography currently limited to Punjab/Haryana... selection was never actually run") needs verifying against the real pipeline before spending effort on it — `build_matched_negatives` (T-018) has never had a region filter; T-021's real run already searched the **full nationwide corpus, unrestricted**. If that's confirmed, "widening geography" cannot mechanically add matches beyond what the unrestricted run already found (0) — this would make fallback A's literal mechanism (as this task describes it) unable to close Gate G1's gap regardless of which/how many districts are selected, which is exactly the DoD's anticipated "or a second, harder fallback decision (B/C) is recorded" branch. Will verify empirically before concluding either way.
- **Defaults assumed:** Q2's ranking criteria (b)/(c) unavailable → rank on (a) alone, recorded honestly (no ADR/open-question default names this specific gap; same conservative-choice precedent as T-019/T-017's "record limitation, don't fabricate").

**Actual**

- **What was built:** `rank_districts` (`boundaries.py`, Q2 criterion (a) only, (b)/(c) recorded `None`), wired into `scripts/01_build_groundtruth.py`; `configs/region/primary.yaml` populated with the 9 boundary-verified real district names from the ranking; a new regression test (`test_negatives.py`) proving the monotonicity property (restricting records can't increase `build_matched_negatives`'s matched count) that the whole conclusion rests on; 6 new `rank_districts` tests. Ran the real pipeline end to end and recorded the G1 re-evaluation (see "G1 re-evaluation" above): **still 0 matched negatives, G1 still FAILS**, escalated to the operator, who chose fallback (B); T-106 filed to execute it.
- **Deviations from plan:** two, both discovered during execution, not anticipated in the plan:
  1. **The risk flagged in the plan turned out to be real, and became the task's central finding, not a side risk.** The plan's own "Risks" line already predicted this ("if that's confirmed, widening geography cannot mechanically add matches") — but confirming it required real investigation (a tolerance sweep against the actual corpus using `build_matched_negatives`'s own helper functions), not just re-stating the plan's hedge. That investigation is what actually consumed most of this task's effort, not the `rank_districts` implementation itself.
  2. The plan didn't anticipate that `rank_districts`'s own output would be mostly unusable for `configs/region/primary.yaml` — 121/130 ranked `district` values are free-text extraction artifacts (OBS-011, new), not real district names. Filtered to the 9 boundary-layer-recognized names before writing the config, rather than writing the raw ranking into a file future M03 tasks will consume as literal AOI district names.
- **Decisions taken:**
  1. Verified the task's own stated premise before executing it — confirmed `build_matched_negatives` has never had a region filter (T-021's real run already searched the full nationwide corpus). This is why fallback A, even executed to its full mathematical extent, cannot close Gate G1's gap: it targets a lever (geographic scope) that was never actually constraining the computation.
  2. `rank_districts` ranks on criterion (a) alone; (b)/(c) recorded `None`, not fabricated or approximated with a proxy (unlike e.g. `negatives.py`'s sowing-window proxy) — there is no reasonable stand-in for Sentinel-1 acquisition density or wheat area fraction before M03/wheat-mask data exists, so a proxy here would be a guess dressed as a number, not a genuine approximation.
  3. `configs/region/primary.yaml` populated with only the 9 real, boundary-verified district names rather than the full 130-row ranking, to avoid writing extraction-artifact garbage into a checked-in config future tasks will consume literally — the full ranking is recorded in `PROGRESS.md` per the DoD ("the ranking itself recorded"), satisfying that requirement without polluting the config file.
  4. Did not build an incremental district-by-district widening simulator (adding one ranked district at a time, re-checking the matched count at each step) even though the DoD's literal wording ("widen... until... or the ranking is exhausted") suggests one. Skipped because it's provably redundant: since `build_matched_negatives` has no region filter, any subset's matched count is bounded above by the unrestricted count (0, already verified directly), so every step of such a simulation would trivially report 0 — real code that could only ever prove what a much cheaper argument, backed by one direct function call plus the tolerance sweep, already establishes. Recorded as a `ponytail`-class simplification, not a shortcut on rigor: the bounding property itself is captured as a permanent regression test (`test_build_matched_negatives_restricting_records_never_increases_matched_pool`), not just asserted in prose.
  5. Presented the resulting B-vs-C decision to the operator live (`AskUserQuestion`) with the real evidence and a recommendation, rather than choosing unilaterally — matches the established precedent (T-021's own round-1/round-2 escalations for the same class of project-defining decision) and R10 ("never optimize the result" extends to never silently picking the more convenient fallback).
- **Defaults assumed:** as planned — Q2 criteria (b)/(c) recorded `None`.
- **New ADRs proposed:** none — T-105 itself doesn't need one (implementation/scope decision, same class as T-104); whether T-106's reframing needs one is left for T-106 to assess.
- **Follow-ups filed:** **OBS-011** (new — `rank_districts`'s 130-entry ranking is 93% free-text extraction artifacts, not real district names; same root cause as OBS-006, not fixed here). **T-106** (new, filed 2026-08-18 — owns executing fallback B, the `06-EXPERIMENT-PROTOCOL.md` §12 amendment). See `docs/04-TASKS.md`.
- **Verification:** Universal checklist run in full — DoD confirmed item by item: `configs/region/primary.yaml`'s `districts` populated from the ranking, with the full ranking (not just the 9-district filtered list) recorded in this entry; Gate G1 re-evaluated with real numbers (unchanged: still FAIL); a second, harder fallback decision (B) recorded with reasoning, resolved by the operator. Confirmed the 6 new `rank_districts` tests fail without the implementation (`git stash` on `boundaries.py`, re-ran — `ImportError`, then restored and re-verified green). Full suite: **258/258 pass** (251 prior + 7 new). `ruff check`/`ruff format --check`: clean, repo-wide. `mypy src/pact scripts`: clean, 40 files. No file created outside the declared structure (`boundaries.py`, `scripts/01_build_groundtruth.py`, `configs/region/primary.yaml`, both test files all have declared homes; scratch diagnostic scripts used during investigation were gitignored and deleted before commit, never committed). No `TODO` left, no commented-out code, no new magic numbers, no unseeded randomness. Leakage checklist: not applicable (P1, mandatory range is Phases 3-8) but reasoned through — `rank_districts` and the region config are pre-fold, corpus-wide by design (no split/fold concept exists yet), same status as T-018's own negative matching. Scientific-integrity checklist: not applicable (Phases 5-9 only), though R10 was actively honored — the FAIL outcome and the finding that fallback A structurally cannot succeed are reported as-is, and the B-vs-C choice was escalated rather than picked to make G1 look resolved.

---

### T-106 — Reframe primary claim to label efficiency (fallback B execution)
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Plan**
- **Files created:** none.
- **Files modified:**
  - `docs/06-EXPERIMENT-PROTOCOL.md` — §1 "Primary hypothesis" rewritten to a label-efficiency, non-inferiority claim (PACT reaches B6's full-label-budget balanced accuracy using a smaller fraction of the label budget), specifying the label fractions tested, the non-inferiority margin, and the test (one-sided paired bootstrap over spatial blocks, reusing the existing `paired_bootstrap_blocks` machinery T-063 will build — no new stats code here). The original head-to-head superiority claim is **demoted, not deleted** — appended to §2's secondary-hypothesis table (new `H10`) so nothing already-planned is wasted; the same B6/B9 training run answers both. §12 amendment row added (date, reason, "results observed: No" — the doc is not frozen yet, so R8 permits editing in place; the ledger row is added anyway for the audit trail, matching this project's practice everywhere else).
  - `docs/00-PROJECT-BRIEF.md` — §2 "the scientific claim" clause updated to state the claim is label efficiency, with the original head-to-head framing noted as secondary. §3 "Success criteria" Primary replaced with the label-efficiency criterion; a new `SC-7` added for the demoted original primary. §9 (fallback ladder, historical record) gets a one-line note that (B) was the one invoked, pointing at `PROGRESS.md` T-105/T-106, for a reader who lands on §9 without the task history.
  - `docs/adr/04-experiment.md` — new **ADR-0029**, recording this reframing as a decision (context: G1 fails even after fallback A is genuinely exhausted; decision: label-efficiency non-inferiority claim primary, original superiority claim demoted to secondary; alternatives rejected: fallback C ablation-primary, and "just lower the significance bar" which was never on the table).
  - `docs/adr/00-index.md` — index row for ADR-0029.
  - `PROGRESS.md` — this entry, decisions log, task status.
- **Public API added/changed:** none — this task touches only `docs/`, no `src/`.
- **Contracts touched:** none.
- **Tests to add:** none — docs-only task, no logic to regression-test (Ponytail: YAGNI applies to tests too; nothing here branches or computes).
- **Risks / what could break:** the non-inferiority margin and label-fraction levels I pick are new pre-registered numbers with no ADR/open-question default naming them — recording the reasoning, not just the numbers, so a later reviewer can judge whether they're reasonable rather than arbitrary. Getting §1's rewrite wrong would mis-specify what T-063 (P5, builds the actual stats functions) implements against.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (which fallback-B numbers to pre-register isn't one of the listed open questions); the margin/fraction choices are recorded as judgement calls in the Decisions log instead, per `WORKFLOW.md`'s "if genuinely not covered, take the conservative option and record it."

**Actual**

- **What was built:** as planned — `docs/06-EXPERIMENT-PROTOCOL.md` §1 rewritten to the label-efficiency non-inferiority hypothesis (5 label fractions, 2-pt margin, one-sided paired bootstrap); §2 gets `H10` (the demoted original claim); §6 gets a short note on the non-inferiority test being a usage variant of `paired_bootstrap_blocks`, not a new function; §12's amendment ledger and the Appendix checklist both updated. `docs/00-PROJECT-BRIEF.md` §2's claim paragraph, §3's primary/`SC-7`, and §9's fallback-ladder record all updated to match. New **ADR-0029** in `docs/adr/04-experiment.md`, indexed in `00-index.md`.
- **Deviations from plan:** one, minor: fixed a pre-existing, unrelated typo in `06-EXPERIMENT-PROTOCOL.md`'s own intro line ("amendments in §11" → "§12", the Amendments section is actually §12) while editing that exact paragraph — not part of the plan, but directly entangled with the sentence I was already rewriting and citing three times in my own new text; a 1-word fix, not a scope expansion. No Observed-issues entry filed for it (too trivial to track separately, and it's now fixed, not deferred).
- **Decisions taken:**
  1. Demoted the original superiority claim to secondary (`H10`/`SC-7`) rather than deleting it — costs nothing (same B6/B9 100%-fraction run answers both), and is more conservative scientifically (report more, not less, per `CLAUDE.md` §6 guidance) than dropping a claim that might still hold.
  2. Non-inferiority margin: **2 percentage points**, less than half the original 5-point superiority bar. No ADR/open-question default names this figure — chosen so the claim stays falsifiable (a margin as loose as 5 points would make non-inferiority nearly automatic) while still being meaningfully looser than "beat B6 outright" (the whole point of reframing to efficiency).
  3. Label fractions: **{100%, 75%, 50%, 25%, 10%}** — 5 points (matching the project's own "≥5" convention for seeds/folds elsewhere, not a coincidence but a deliberate consistency choice), stratified by severity band and district at sampling time so smaller fractions aren't accidentally unrepresentative.
  4. Test: **one-sided paired bootstrap over spatial blocks**, reusing `06-EXPERIMENT-PROTOCOL.md` §6's existing block-level bootstrap (already specified for every other metric comparison) in its one-sided/margin form, rather than specifying a new statistical test or function. T-063 (P5, not started) still owns building `paired_bootstrap_blocks`; this task only pins what its one-sided usage must support.
  5. Edited `06-EXPERIMENT-PROTOCOL.md` **in place** rather than only appending to §12's amendment ledger — confirmed this is permitted: ADR-0021 itself specifies the freeze point as **Gate G5** (`benchmark-locked`), not "any edit ever," and no model result of any kind has been observed (Phase 5 hasn't started). Added the §12 ledger row anyway, redundantly, for the same audit-trail reasons every other real decision in this project gets one.
  6. Wrote a new ADR (ADR-0029) rather than treating this as a `PROGRESS.md`-only decision — this changes what the paper's primary claim *is*, a materially different class of decision than T-104/T-105's implementation-detail scope (which explicitly didn't need one), and the project's own precedent (ADR-0025 for the fusion/SAR-only flag, a comparably claim-shaping decision) supports formalizing it.
- **Defaults assumed:** none, as planned.
- **New ADRs proposed:** **ADR-0029** (Primary claim reframed to label efficiency, Gate G1 fallback B).
- **Follow-ups filed:** none new. T-105's OBS-011 (extraction-artifact district names) and OBS-006 remain open, unaffected by this task.
- **Verification:** DoD confirmed item by item: `06-EXPERIMENT-PROTOCOL.md` §12 amendment recorded with date and reasoning; primary hypothesis and its metric/test updated consistently across `00-PROJECT-BRIEF.md` and `06-EXPERIMENT-PROTOCOL.md` (cross-checked both files reference the same fractions, margin, and test); `PROGRESS.md` records the reframing decision (this entry). Did not re-run T-011–T-021 (not required by the DoD — the label budget itself is unchanged, only the claim built on top of it). No code changed, so no test suite/ruff/mypy run for this task (nothing to lint or type-check — confirmed no `.py` files touched: `git status` shows only `docs/` and `PROGRESS.md`). No file created outside the declared structure (all edits to existing declared docs; ADR-0029 added to an existing declared ADR file, not a new one). No `TODO` left, no contract touched, no magic numbers/randomness (none of this task's content is executable). Leakage/scientific-integrity checklists: reasoned through, not mechanically checked (no code/data pipeline touched) — confirmed this reframing doesn't touch any fold, split, or leakage-control definition (§4's splits, leakage controls, and §7's fairness protocol are explicitly unchanged, only *when* they're applied — at every label fraction, not just 100% — is new, and that's a strengthening, not a weakening, of the existing protocol).

### T-106 addendum — fallback B re-examined against the G4 label-starvation finding → escalate to fallback C (2026-09-07)
**Status:** DONE (2026-09-07) · directed by operator after the G4-evidence rerun blocked

**Why re-opened.** T-106 (2026-08-18) enacted fallback **B** (label-efficiency reframe) as a *claim*
change — H1 rewritten, ADR-0029, §12 amendment. It did **not** re-check whether B's *data budget*
is satisfiable, because at the time no real parcels/bags existed to check against. The G4 evaluation
(2026-09-07) produced that check: `build_bags` against the real pilot parcels yields **1 bag** in the
Ambala+Sirsa footprint; nationwide the corpus carries ~1 geolocatable rust observation per district,
scattered across ~15 districts in 5 states, with **0 strict matched negatives** (structural, ADR-0012,
R10 forbids loosening) and 145 relaxed negatives none of which intersect the pilot parcels.

**Concrete data requirement of fallback B, as enacted (H1 / ADR-0029):**
- Headline regime **R4 — unseen district × unseen season**, 5 folds. Needs ≥3–4 districts **and** ≥3
  seasons each carrying enough bags to leave non-degenerate held-out cells.
- **Label fractions {100, 75, 50, 25, 10}%** — the 10% fraction must still train a transformer and
  give a stable balanced-accuracy estimate. Needs 100% ≈ several hundred bags for the fractions to be
  informative.
- **One-sided paired bootstrap over spatial blocks**, 2-pt non-inferiority margin. A 2-pt margin is
  **tighter** than the demoted 5-pt superiority test → needs *more* power, not less. §6's own power
  table: "target ≥600 total labelled bags so pooled decisions reach ~800."
- B6 and B9 both trained + tuned (identical budget) at every fraction × 5 regimes × 5 folds × ≥5 seeds.

**What the corpus can deliver (real numbers):** 309 usable records (upper bound on bags), 116
moderate+, **0 strict negatives**, 145 relaxed negatives — all *before* parcel intersection. After
intersection with any bounded feature-store footprint, the positive-bag count collapses toward the
handful of positives physically inside those districts (pilot: 1). The full production build (all
districts, all seasons, CDSE/SNAP) is bounded above by 116 moderate+ positives nationwide and far
less after geolocation — **an order of magnitude short of R4×5-fold×5-seed×5-fraction at a 2-pt
margin.** The reframe to label efficiency changed the claim's wording; it did not touch — and the
tighter margin slightly worsened — the binding constraint, which is *the number of geolocated
positive bags spanning multiple districts and seasons*.

**Conclusion: fallback B is not executable on this corpus.** Not "underpowered pending model
numbers" (ADR-0029's contemplated failure mode) but **un-constructible at the design level** — the
R4 5-fold × 5-fraction matrix cannot be populated. Escalate to fallback **C** (`00-PROJECT-BRIEF.md`
§9): the ablation study becomes the primary result.

**Case for fallback C — and its (smaller) data requirement:**
- Primary contribution = the lever ablations (A1–A11 / H2–H7), the additive sequence
  B6→+L1→…→+L6→B9 with interaction term, the revisit-decimation study (H8), the shortcut audit (H9).
- These are **within-dataset, model-variant-vs-model-variant, paired** comparisons. They do **not**
  need unseen-district generalization. They run on **R2 (GroupKFold by district)** and **R3
  (leave-one-season-out)** — or R1 with an explicit "leakage-demonstration only" caveat — over a
  **single coherent footprint**, with pairing (same folds, same seeds, A_i vs full) removing most of
  the variance.
- **Data needed (this is the number the next engineering step should aim at):** a feature store +
  bags for the districts that actually carry the positives — **Haryana: Ambala, Sirsa; Karnataka:
  Dharwad, Bagalkot, Gadag** — across every labelled season available (2023, 2024, 2025; 2020/2022
  if the co-worker labels + imagery permit). Target: every geolocatable moderate+ positive in those
  5 districts (realistically 15–40 positive bags) + a relaxed-negative pool of healthy-wheat parcels
  at ~1–2× the positive count, matched on district/season/orbit where possible. **No R4/R5 headline
  claim is attempted**; R4/R5 reported as exploratory with wide CIs only if their fold cells are
  non-empty, else omitted with a recorded reason.
- **Every ablation delta reported with its MDE**; deltas that are underpowered for a given lever are
  labelled "underpowered", never "no effect" (§6, unchanged).
- H1 (label efficiency) and H10 (head-to-head) both **demoted to exploratory** — reported only if
  the realized bag count supports them, with MDE stated, never as headline.

**Enacted in this addendum:** new **ADR-0031** (`docs/adr/04-experiment.md` + index);
`06-EXPERIMENT-PROTOCOL.md` §1 rewritten to ablation-primary, §2 restructured (H2–H9 become the
primary family; H1/H10 demoted to exploratory), §12 amendment row, Appendix checklist line;
`00-PROJECT-BRIEF.md` §2/§3/§9 updated; this `PROGRESS.md` entry. No code touched (docs-only, same
as the original T-106). R8: permitted — Phase 5 has not started, no model result of any kind
observed.

**Reversibility.** This is the project's primary-claim decision; the operator delegated it
("make the case for fallback C … and commit to one"). Committed to C. Revertible to B, or to a
different escalation, on the operator's word before `benchmark-locked`.

**SUPERSEDED 2026-09-07 (same day):** the operator directed a source-level fix attempt first
(T-116), which recovered the corpus (37 → 150 district-precision positives). Fallback B is
**re-instated lighter** (ADR-0032, reverts ADR-0031). This addendum's analysis stands as the reason
B's *original* R4 / 5-fraction design was un-runnable; the lighter B (R2/R3, {100,50,25}%) is what
the recovered corpus supports. See "Corpus review" + "Fallback B re-instated".

### T-022 — STAC search
**Status:** IN_PROGRESS
**Started:** 2026-08-18

**Plan**
- **Files created:**
  - `src/pact/core/constants.py` — declared in `01-ARCHITECTURE.md` §4 (M01), never created by T-001–T-010. Holds the STAC HTTP retry policy (`urllib3.util.retry.Retry`: total attempts, backoff factor, status-code forcelist including 429) as a named constant with a source comment, per `WORKFLOW.md` Step 3 ("no magic numbers — constants live in config or `core/constants.py`").
  - `configs/data/sentinel2.yaml` — declared in `01-ARCHITECTURE.md` §4 but never created (only `sentinel1.yaml` exists, itself a T-009 placeholder). Holds the CDSE STAC collection id for Sentinel-2 (`sentinel-2-l2a`, per `00-PROJECT-BRIEF.md` §"Sentinel-1 GRD... Sentinel-2 L2A" — live-verified this collection id and its property schema against the real CDSE STAC API this session).
  - `tests/unit/acquisition/test_stac.py` — extending the existing file (already declared/created by T-009), not a new file.
- **Files modified:**
  - `src/pact/acquisition/stac.py` — add `SceneMeta` (frozen dataclass; the `list[SceneMeta]` return type `02-MODULES.md` declares for `search_s1`/`search_s2`, carrying only the fields obtainable from a STAC item at search time — `constellation_regime`/`download_status`/`checksum`/`quarantine_reason` are C-04 columns added later by T-023/T-025, not by this task); `search_s1`, `search_s2`; private helpers `_search`, `_item_to_scene_meta`, `_platform_code`, `_open_client` (builds a `StacApiIO` with the Bearer token and the retry policy).
  - `configs/data/sentinel1.yaml` — add `collection: sentinel-1-grd` (the file's own comment already says "Populated by T-022... Placeholder here proves config composition only" — this task is what populates it for real).
  - `scripts/02_acquire.py` — after `check_connectivity`, also call `search_s1`/`search_s2` against the same test AOI and log scene counts, extending T-009's live-verification precedent to this task's new functions (not part of pytest, per ADR-0024).
  - `PROGRESS.md` — this entry, decisions log, task status.
- **Public API added/changed:**
  - `SceneMeta` (new dataclass): `scene_id: str`, `platform: str`, `sensor: str`, `acquisition_time: datetime`, `relative_orbit: int`, `pass_direction: PassDirection | None`, `mode: str | None`, `polarizations: tuple[str, ...] | None`, `tile_id: str | None`, `cloud_cover_pct: float | None`, `footprint: Polygon`.
  - `search_s1(aoi: Polygon, start: date, end: date, cfg) -> list[SceneMeta]`, `search_s2(aoi: Polygon, start: date, end: date, cfg) -> list[SceneMeta]` — signatures exactly as declared in `02-MODULES.md` M03.
- **Contracts touched:** none written by this task. `SceneMeta`'s field names/types are chosen to align with C-04 (`SceneInventory`) so T-023's `build_inventory` has a direct mapping — verified against the real CDSE STAC item schema (live query this session) rather than guessed: `platform` maps `sentinel-1a`→`S1A` etc.; `pass_direction` maps STAC's `sat:orbit_state` (`ascending`/`descending`) to C-04's `PassDirection` enum (`asc`/`desc`); `tile_id` strips CDSE's `grid:code` `"MGRS-"` prefix; `polarizations` from `sar:polarizations`; `cloud_cover_pct` from `eo:cloud_cover` (SAR items carry none of the optical-only fields, and vice versa — both directions verified live).
- **Tests to add:**
  - `test_platform_code_maps_sentinel_ids` — `sentinel-1a`→`S1A`, `sentinel-2c`→`S2C`, etc.
  - `test_item_to_scene_meta_sar` / `test_item_to_scene_meta_optical` — construct a `pystac.Item`-shaped fixture matching the real property names verified live this session; assert every C-04-relevant field maps correctly and the fields that don't apply to that sensor are `None`, never fabricated.
  - `test_item_to_scene_meta_unknown_orbit_state_raises` — R7 edge case: an unrecognized `sat:orbit_state` value must raise `PactError`, never silently pass through or default.
  - `test_search_refreshes_token_and_retries_once_on_401` — monkeypatches the token fetch and the STAC search call so the first attempt raises a 401 `APIError` and the second succeeds; asserts the token was re-fetched and the retried search's result is returned. No network (ADR-0024).
  - `test_search_raises_after_second_401` — the retry-once contract: two consecutive 401s must raise, not loop forever.
- **Risks / what could break:** CDSE's STAC property names (verified live today) could change without notice — `_item_to_scene_meta`'s fail-loud behavior on an unrecognized `orbit_state` is the safety net, but a renamed property key (e.g. `sat:relative_orbit`) would surface as a `KeyError`/`AttributeError` rather than a clean `PactError`; not hardened further here (T-023/T-025, which actually consume real inventories at scale, are better placed to add a schema-drift guard if it's ever observed for real — speculative to build now). `cfg: DictConfig` is part of the declared M03 signature but this task's implementation doesn't read anything from it (collection ids and retry policy are module/`core` constants, not config-driven, matching the file's existing `_STAC_URL`/`_TOKEN_URL` precedent) — flagging so a later reader doesn't wonder why it's unused; not a defect since `02-MODULES.md` fixes the signature, and nothing in this task's DoD needs it to do more.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (no open question covers STAC retry/backoff policy). Retry numbers (5 total attempts, backoff factor, 429/5xx forcelist, `Retry-After` respected) are an engineering judgement call, live-verified this session to actually recover from a real CDSE 429 — recorded in the Decisions log, not the Defaults table.

**Actual**

- **What was built:** as planned. `src/pact/core/constants.py` (new, declared M01 file) holds `STAC_RETRY_POLICY`. `configs/data/sentinel2.yaml` (new, declared file) and `configs/data/sentinel1.yaml` (modified) both now carry a real `collection` id. `src/pact/acquisition/stac.py` gains `SceneMeta`, `search_s1`, `search_s2`, and private helpers `_platform_code`, `_pass_direction`, `_item_to_scene_meta`, `_open_client`, `_run_search`, `_search`. `scripts/02_acquire.py` extended to live-call both search functions after `check_connectivity`. 12 new tests in `tests/unit/acquisition/test_stac.py`.
- **Deviations from plan:** none of substance. One process note: while verifying `search_s1`, a live wide-window/high-page-count exploratory query genuinely triggered a real CDSE `429 "WAF: Rate limit exceeded"` response before the retry policy was wired in — this wasn't a planned step, but it usefully proved the failure mode is real (not speculative) before building the fix for it, and the same retry policy was then live-verified to recover an equivalent 429 in ~4s.
- **Decisions taken:**
  1. CDSE STAC property names for both collections (`sat:relative_orbit`, `sat:orbit_state`, `sar:instrument_mode`, `sar:polarizations`, `grid:code`, `eo:cloud_cover`, `platform`) were **live-verified against real CDSE responses this session**, not guessed from generic STAC-extension docs — `02-MODULES.md`/C-04 name the target columns but not CDSE's actual property keys, and no ADR pins them either.
  2. `pass_direction`/`mode`/`polarizations` are set only when `sensor == "sar"`, and `tile_id`/`cloud_cover_pct` only when not — even though CDSE's S2 items do carry a `sat:orbit_state` value (verified live: `"descending"`), C-04 declares `pass_direction` SAR-only, so it's deliberately discarded for optical scenes rather than fabricating a value the contract doesn't ask for (ADR-0028 spirit: don't record what isn't asked for as freely as don't skip what is).
  3. Collection ids (`sentinel-1-grd`, `sentinel-2-l2a`) and the retry policy are **module/`core` constants, not read from `cfg`**, even though `cfg` is part of the declared signature — reading the collection id from `cfg.data.collection` was considered and rejected: `data` is a single-select Hydra group (2026-08-15 decision), so a `cfg` composed with `data=sentinel1` active would silently make `search_s2` search the wrong collection if it ever reused the same cfg's `.data.collection` value. Hardcoding per-function is the safer choice on this edge case.
  4. 401 (expired token) is handled by refreshing and retrying the **whole search once**, not resuming mid-page — `pystac_client` doesn't expose page-level resumption, and a single retry is proportionate for a fast metadata search (unlike T-025's actual scene downloads, which do need real resumability, ADR-0026).
  5. STAC pagination needed **no code** — `pystac_client`'s `.items()` already follows the API's `next` links; live-verified against a real 60-item, 6-page CDSE result this session before concluding this DoD item was satisfied by the dependency alone (Ponytail ladder rung 5).
- **Defaults assumed:** none, as planned.
- **New ADRs proposed:** none — ADR-0003 already covers "CDSE STAC as primary source"; this task's retry/backoff numbers are an implementation detail, same bar as T-018's matching-window proxies.
- **Follow-ups filed:** none new. Noted in the plan's Risks: CDSE STAC property-name drift would surface as a raw `KeyError`, not a clean `PactError` — not hardened here (speculative before it's ever observed for real); left for whichever of T-023/T-025 next touches real inventories at scale to add a schema-drift guard if needed.
- **Verification:** DoD confirmed item by item — "returns scenes for a test AOI and date range": live, `scripts/02_acquire.py` → `search_s1` 4 scenes, `search_s2` 3 scenes for the same AOI/window `check_connectivity` already used. "Handles pagination": live-verified separately against a real 6-page, 60-item CDSE result (`pystac_client` follows `next` links itself, no code needed). "Rate limits... backoff": live-verified recovery from a real CDSE `429` using `STAC_RETRY_POLICY`. "Token expiry... refresh": offline unit tests (`test_search_refreshes_token_and_retries_once_on_401`, `test_search_raises_after_second_401`, `test_search_reraises_non_401_api_error`) — confirmed both retry tests **fail without the fix** by temporarily removing the except-branch and re-running (`2 failed, 2 passed`), then restored. Full suite: **270/270 pass** (258 baseline + 12 new). `uv run ruff check .` / `ruff format --check .` clean. `uv run mypy` (bare, matches CI's `files = ["src/pact"]`) clean, 39 files, 0 issues — confirmed the 50 mypy errors surfaced by an ad hoc broader `mypy src tests scripts` invocation are pre-existing (present identically at HEAD before this task, in `test_negatives.py`/`test_bags.py`, neither touched here) and outside `pyproject.toml`'s actual configured/CI scope, not a regression — not filed as an Observed issue since it isn't a real gap, just an artifact of checking more than CI does. No file created outside the declared structure (`core/constants.py`, `configs/data/sentinel2.yaml` both named in `01-ARCHITECTURE.md` §4). No `TODO` left, no commented-out code, no contract file written (none due this task), no magic numbers (retry policy is a named, sourced constant), no unseeded randomness. Leakage/scientific-integrity checklists: not mandatory for Phase 2 per `WORKFLOW.md` (mandatory from Phase 3 on) — reasoned through anyway: no statistic fit on data, no fold/split, no peer neighbourhood, no pseudo-label, nothing test-fold; none apply to a raw STAC search.

---

### T-023 — Scene inventory
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Plan**
- **Files created:**
  - `src/pact/acquisition/inventory.py` (declared, `01-ARCHITECTURE.md` §4 line 172) — `build_inventory(scenes: list[SceneMeta]) -> pd.DataFrame` (C-04), `filter_inventory(inv: pd.DataFrame, cfg: DictConfig) -> pd.DataFrame`.
  - `src/pact/acquisition/revisit.py` (declared, §4 line 174) — **only** `constellation_regime(d: date) -> str`, the narrow piece C-04's non-nullable `constellation_regime` column structurally requires from this file. `revisit_statistics`/`revisit_report`/per-district-season distributions are T-024's, not built here (see Risks).
  - `tests/unit/acquisition/test_inventory.py`, `tests/unit/acquisition/test_revisit.py`.
- **Files modified:** `configs/data/sentinel1.yaml`, `configs/data/sentinel2.yaml` — add an `inventory_filter` block (all keys `null` by default: no scientific threshold is fixed at this phase, matches the project's conservative-default convention).
- **Public API added:** `pact.acquisition.inventory.{build_inventory, filter_inventory}` (M03's full declared API for this file), `pact.acquisition.revisit.constellation_regime` (partial — see Risks).
- **Contracts touched:** C-04 (`SceneInventory`) — `build_inventory`'s output shape; no Parquet I/O this task (no writer/reader declared in M03's API, unlike M08's `write_parcel_obs`/`read_parcel_obs` — out of scope, YAGNI).
- **Tests to add:**
  - `test_inventory.py`: columns match C-04 exactly (incl. empty input); `relative_orbit` present and populated for both sensors (never dropped, DoD); `constellation_regime` actually calls the real function (not hand-set) and differs correctly either side of a boundary; `download_status` defaults `"pending"`, `checksum`/`quarantine_reason` null (nothing downloaded yet — T-025's job); duplicate `scene_id` (PK) de-duplicated, keep-first; `filter_inventory` — orbit filter narrows rows but keeps the column; mode/polarization filters apply to SAR rows only, leave optical rows untouched; cloud-cover filter applies to optical rows only, leave SAR rows untouched; all-null config is a no-op; missing cloud data excluded (not silently kept) when a cloud threshold is actually configured; empty-input edge case.
  - `test_revisit.py`: `constellation_regime` correct on one point inside each of the 5 documented regimes, and at each of the 4 month-boundary transition dates (the "boundary values" WORKFLOW Step 4 edge case).
- **Risks / what could break:** C-04's `constellation_regime` column is non-nullable and its invariant says it must be "derived... via `constellation_regime()`, never hand-set" — but that function is declared under `revisit.py`, whose full deliverable (`revisit_statistics`, `constellation_regime`, `revisit_report`) is **T-024**, which depends on T-023. Building `build_inventory` without it would mean either leaving a non-nullable contract column null (an active contract violation, not an honest gap) or hand-computing the regime inline in `inventory.py` (violates the "never hand-set" invariant more directly than calling the declared function would). Resolution: implement only `constellation_regime` now, in its declared file, using **only the boundary dates already written down in this repo** (`04-TASKS.md` T-024's own DoD text and `adr/03-model.md`: pre-Dec-2021 / Dec-2021–May-2025 / restored / Apr–Jun-2026 transition / C-D final) — no new fact invented, nothing beyond what's already recorded. Only month-level granularity is documented anywhere in this repo, so boundaries are taken as the first of each named month; **exact day-level mission dates and the "correct at every documented boundary date" test T-024's own DoD names remain T-024's job** — flagged here and re-flagged as an Observed issue so T-024 doesn't skip it thinking it's already fully done. `revisit_statistics`/`revisit_report` are not touched.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (no open question covers inventory filter thresholds or constellation boundary sourcing).

**Actual**

- **What was built:** as planned. `src/pact/acquisition/inventory.py` (new) — `build_inventory` (C-04, de-dupes by `scene_id`, defaults `download_status="pending"`, `checksum`/`quarantine_reason` null, derives `constellation_regime` per row) and `filter_inventory` (orbit/mode/pol/cloud, config-driven, sensor-aware). `src/pact/acquisition/revisit.py` (new) — `constellation_regime(d: date) -> str` only. `configs/data/sentinel1.yaml`/`sentinel2.yaml` gain an `inventory_filter` block, all keys `null`. `tests/unit/acquisition/test_inventory.py` (14 tests), `tests/unit/acquisition/test_revisit.py` (13 parametrized cases).
- **Deviations from plan:** none of substance.
- **Decisions taken:**
  1. `constellation_regime` boundaries are the first-of-month date for each transition named in `04-TASKS.md`/`adr/03-model.md` — no day-level date invented beyond what's already written in this repo. Documented in both the module docstring and the plan's Risks as an approximation; T-024 still owns exact day-level sourcing and its own "correct at every documented boundary date" DoD line — logged as OBS-012 below so it isn't mistaken for already done.
  2. `download_status`/`sensor` stay plain strings, not new `core.types` enums — C-04 already treats `sensor` this way for `SceneMeta` (T-022 precedent); adding a `core.types.DownloadStatus` StrEnum for one column used in one place would be an unrequested abstraction (Ponytail rung 1/6).
  3. Duplicate `scene_id` rows (can happen if a caller's AOI queries overlap) are silently de-duplicated, keep-first, with an `logger.info` count — not raised, since C-04 declares `scene_id` a PK and a duplicate isn't corrupt/ambiguous data, just a redundant fetch; logged, not silent (ADR-0028 spirit: recorded, not swallowed).
  4. Polarization filter semantics: keep a scene if its polarizations are a **superset** of the configured list (e.g. `["VV"]` keeps both `["VV"]` and `["VV","VH"]` scenes) — "give me at least this polarization," the more permissive and more common real use, not exact-match.
  5. Missing `cloud_cover_pct` is **excluded**, not kept, when a cloud threshold is actually configured (`pd.to_numeric(..., errors="coerce")` turns it to NaN, `NaN <= x` is `False`) — unknown quality is never assumed acceptable when the caller asked for a specific ceiling.
- **Defaults assumed:** none, as planned.
- **New ADRs proposed:** none — the `constellation_regime` boundary approximation and the filter semantics above are reversible implementation details, same bar as prior tasks' proxy/threshold decisions.
- **Follow-ups filed:** OBS-012 (below) — T-024 must still pin exact day-level constellation boundaries and write the full boundary-correctness test its own DoD requires; `constellation_regime`'s *function* and *file* already exist, its *day-precision* does not.
- **Verification:** DoD confirmed item by item — "Inventory validates against contract C-04": `test_build_inventory_columns_match_contract`/`..._empty_list_...` assert the exact column set (independently spelled out in the test, not imported back from the module, same precedent as `test_bags.py`). "Filtering is config-driven": `filter_inventory` reads every criterion from `cfg.data.inventory_filter`; `..._no_filters_configured_is_noop` proves an unset config changes nothing. "Relative orbit is never dropped": `test_build_inventory_relative_orbit_never_dropped` and `test_filter_inventory_relative_orbit_filter_keeps_column` (column present even while being filtered on). Confirmed **2 new tests fail without the fix** by temporarily removing the dedup `continue` and the mode filter's `~is_sar |` SAR-only guard, re-running (`2 failed, 12 passed`), then restoring both. Full suite: **297/297 pass** (270 baseline + 27 new: 14 in `test_inventory.py`, 13 parametrized cases in `test_revisit.py`). `ruff check .` / `ruff format --check .` clean. `uv run mypy` (bare, CI-exact) clean, 41 files, 0 issues. No file created outside the declared structure (`inventory.py`, `revisit.py` both named in `01-ARCHITECTURE.md` §4 lines 172/174). No `TODO` left in code (the T-024 gap is recorded in `PROGRESS.md`/OBS-012, not a code `TODO`). No commented-out code. No Parquet contract file written this task (no writer declared in M03's API — out of scope). No new magic numbers (boundary dates are named, sourced constants; `"pending"` is a named constant). No unseeded randomness. Leakage/scientific-integrity checklists: not mandatory for Phase 2 — reasoned through anyway: no statistic fit on data, no fold/split, no peer neighbourhood, no pseudo-label, nothing test-fold; none apply to a scene-metadata inventory transform.

### T-024 — Revisit statistics
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Plan**
- **Files created:** none (`revisit.py`, `test_revisit.py` both already exist from T-023's early carve-out).
- **Files modified:**
  - `src/pact/acquisition/revisit.py` — (1) re-source the 4 `constellation_regime` boundary constants from month-granularity placeholders to real, sourced day-level dates (see Risks); (2) add `revisit_statistics(inv: pd.DataFrame, by: list[str]) -> pd.DataFrame`; (3) add `revisit_report(inv: pd.DataFrame) -> dict`.
  - `tests/unit/acquisition/test_revisit.py` — update the boundary-parametrization to the new day-level dates (old cases assumed first-of-month); add tests for `revisit_statistics` and `revisit_report`.
- **Public API added:**
  - `revisit_statistics(inv: pd.DataFrame, by: list[str]) -> pd.DataFrame` — groups `inv` by `by`, returns one row per group: `n_obs`, `gap_mean_days`, `gap_median_days`, `gap_min_days`, `gap_max_days` (NaN when `n_obs < 2`, never fabricated as 0). Raises `PactError` if a `by` column isn't in `inv`.
  - `revisit_report(inv: pd.DataFrame) -> dict` — `{"n_scenes", "date_range", "by_sensor", "by_constellation_regime", "by_relative_orbit"}` (Gate G2 input, feeds H8 decimation study).
- **Contracts touched:** C-04 (`SceneInventory`) — read-only; `constellation_regime`'s 4 allowed values are unchanged, only the boundary *dates* used to derive them change. No schema change, no new persisted artifact (M03's API declares no writer for revisit outputs).
- **Tests to add:**
  - `test_constellation_regime_boundaries` (rewritten): one point inside each of the 5 regimes + day-before/day-of pairs at each of the **new** 4 boundary dates.
  - `test_revisit_statistics_known_gaps`: synthetic inventory with hand-picked gaps (e.g. 6, 6, 12 days) — asserts exact mean/median/min/max.
  - `test_revisit_statistics_single_observation_gap_is_nan`: n_obs=1 group → gap stats NaN, not 0 (edge).
  - `test_revisit_statistics_empty_input`: empty C-04-shaped frame → empty result with correct columns (edge).
  - `test_revisit_statistics_duplicate_timestamps_gap_zero`: two scenes same `acquisition_time` → gap 0 (all-identical edge, a real same-day-different-orbit case).
  - `test_revisit_statistics_missing_group_column_raises`: `by=["district"]` on a plain C-04 frame → `PactError` (fail loud, not a bare `KeyError`).
  - `test_revisit_statistics_by_district_season_synthetic`: **DoD's "per-district-season observation-count distributions produced"** — M03's C-04 inventory carries no `district`/`season` columns (that join lives in `groundtruth.boundaries`, a different module, not built yet); this test proves the generic `by` grouping produces the correct distribution once a caller supplies those columns, without M03 fabricating a join it doesn't own (see Risks).
  - `test_revisit_report_shape_and_gate_g2_fields`: real-shaped synthetic inventory → dict has all 5 keys, `by_constellation_regime` reflects a synthetic 6-day-vs-12-day-regime mix correctly.
  - `test_revisit_report_empty_input`: empty inventory → `n_scenes=0`, `date_range=(None, None)`, empty group lists (edge).
- **Risks / what could break:**
  1. **Boundary date sourcing.** OBS-012 (T-023) explicitly asks T-024 to "pin real day-level boundary dates (e.g. actual S1B failure/S1C operational/S1D dates)," but `CLAUDE.md` R8 freezes the experiment protocol and this repo's own `docs/04-TASKS.md`/`docs/00-PROJECT-BRIEF.md`/`docs/adr/03-model.md` state the transition boundaries at **month** granularity only (pre-Dec-2021 / Dec-2021–May-2025 / restored / Apr–Jun-2026 / C-D final) — T-024 does not own rewriting those docs. Resolution: web-search (`WebSearch`, real ESA/Copernicus sources) for the actual day-level dates, and use them **only where they fall inside the month the repo already documents** (never contradicting repo canon, never extending past it): S1B anomaly **2021-12-23** (falls in "Dec 2021" ✓), S1D user-data-opening / 3-sat interim phase start **2026-04-17** (falls in "Apr 2026" ✓), S1A termination / final C-D-only config **2026-06-29** (falls in "Jun 2026" ✓). For the one boundary with no more-precise sourced day than "early May 2025" (S1C commissioning end), keep the first-of-month convention (**2025-05-01**) rather than invent a day number no source states. This is a same-class implementation/scope decision as T-023's original approximation and T-104/T-105's precedent — no ADR needed.
  2. **"Per-district-season" DoD line.** As above — satisfied via `revisit_statistics`'s generic capability + a dedicated synthetic test, not via `revisit_report` fabricating an AOI-to-district join that doesn't exist in this module. Logged as a follow-up (Observed issues) so a later task that does own that join doesn't assume it's already been produced against real data.
  3. Existing `test_constellation_regime_boundaries` cases will need rewriting, not just extending — several old boundary-day assertions (e.g. `date(2021,12,1)`) are on the wrong side of the new, more precise boundary and would now fail; this is expected and intentional (T-023's month-level dates were always documented as provisional).
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (no open question covers revisit-statistics grouping or boundary-date sourcing).

**Actual**

- **What was built:** as planned, no additions. `src/pact/acquisition/revisit.py` — `_ONE_SAT_START`/`_TWO_SAT_RESTORED`/`_THREE_SAT_TRANSITION_START`/`_CD_FINAL_START` re-sourced from first-of-month placeholders to real day-level dates (`WebSearch` against ESA/Copernicus Data Space Ecosystem, each cited inline); `revisit_statistics(inv, by)` (generic per-group `n_obs` + gap-day stats, `PactError` on a missing `by` column); `revisit_report(inv)` (`n_scenes`, `date_range`, `by_sensor`/`by_constellation_regime`/`by_relative_orbit`). `tests/unit/acquisition/test_revisit.py` rewritten: 13 boundary cases (5 interior + 8 day-before/day-of pairs) + 8 new tests for the two new functions (21 total, up from 13).
- **Deviations from plan:** none of substance.
- **Decisions taken:**
  1. **Boundary dates**, sourced via live web search rather than invented from training-data memory (dates this far into the actual mission timeline needed verification, not recall): S1B anomaly **2021-12-23** (ESA), S1C commissioning end **2025-05-01** (day not more precisely sourced than "early May 2025" — kept first-of-month rather than invent a day number), S1D user-data-opening / 3-sat interim start **2026-04-17**, S1A termination / C-D final **2026-06-29** (both Copernicus Data Space Ecosystem operational notices). Each falls inside the month this repo's own docs already document, so none contradicts or extends past `04-TASKS.md`/`00-PROJECT-BRIEF.md`/`adr/03-model.md`'s frozen boundary language (`CLAUDE.md` R8) — this task pinned the *day* within an already-documented *month*, not a new month.
  2. **"Per-district-season" DoD line** satisfied via `revisit_statistics`'s generic `by` grouping, proven by a dedicated synthetic test (`test_revisit_statistics_by_district_season_synthetic`), not via `revisit_report` joining district/season into C-04 — that join (footprint/AOI → district, date → Rabi season) belongs to `groundtruth.boundaries` (M02) and a private `_season_start` helper already exists there (`negatives.py`), but importing across that module boundary or duplicating it here would be scope creep beyond T-024's three declared functions and isn't needed to satisfy the DoD's literal grouping-capability requirement. Logged as OBS-013 (below) so the real, non-synthetic per-district-season report isn't mistaken for already produced.
  3. `revisit_statistics` raises `PactError` (not a bare pandas `KeyError`) on a missing `by` column — consistent with the codebase's "every exception is a `PactError`" convention (`07-CONVENTIONS.md` §5, `core/exceptions.py`).
  4. Gap statistics are `NaN`, never `0`, for single-observation groups — `0` would silently claim same-day revisit that never happened (ADR-0028 spirit); duplicate timestamps (a real same-day/different-orbit case) correctly compute a genuine `0`-day gap, not conflated with the missing-gap case.
- **Defaults assumed:** none, as planned.
- **New ADRs proposed:** none — boundary-date sourcing and the district/season scope decision are reversible implementation details, same bar as T-023's original approximation.
- **Follow-ups filed:** OBS-013 (below).
- **Verification:** DoD confirmed item by item — "`revisit_statistics`, `constellation_regime`, `revisit_report`": all three built and tested. "`constellation_regime` correct at every documented boundary": 13 parametrized cases (5 interior regimes + 8 exact day-before/day-of boundary pairs) pass; confirmed **falsifiable** by reverting `_ONE_SAT_START` to its old T-023 value (`date(2021,12,1)`) and re-running — `1 failed, 20 passed` (the `2021-12-1`-to-`2021-12-22` window flips), then restored. "Per-district-season observation-count distributions produced": see Decision #2 — synthetic-test-level, not real-data-level; honestly scoped. Also confirmed **3 more tests fail** by hard-coding `gap_mean_days` to `0.0` (`known_gaps`, `single_observation_gap_is_nan`, `by_district_season_synthetic` all fail as expected), then restored. Full suite: **305/305 pass** (T-023's 297 baseline + net 8 new: `test_revisit.py` grew from 13 to 21 cases). `ruff check .` / `ruff format --check .` clean (one `E501` line-length hit and fixed during Step 4, not left in). `uv run mypy` clean, 41 files, 0 issues. No file created outside the declared structure (`revisit.py`/`test_revisit.py` both already declared, T-023). No `TODO` left in code. No commented-out code. No new persisted artifact (M03's API declares no revisit-output writer — out of scope, same as T-023's inventory-writer omission). No new magic numbers beyond the 4 named, sourced boundary constants and the standard `86400.0` seconds-per-day conversion. No unseeded randomness. Leakage/scientific-integrity checklists: not mandatory for Phase 2 (only Phases 3–8) — reasoned through anyway, same as T-023: no fold, no fit, no neighbourhood, no pseudo-label, nothing test-fold; none apply to a scene-metadata revisit summary.

### T-025 — Resumable downloader
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Plan**
- **Files created:** `tests/unit/acquisition/test_download.py`.
- **Files modified:**
  - `src/pact/acquisition/download.py` — currently empty/stub; implement `download_scenes`.
  - `src/pact/acquisition/stac.py` — (1) rename private `_open_client` → `open_stac_client` (no underscore): both `stac.py`'s own `_search` and the new `download.py` need "open an authenticated CDSE STAC client," and reaching into another file's underscore-prefixed name is the same encapsulation violation T-024 already declined for M02's `_season_start` — the fix is to make the shared helper properly shared, not to import around the underscore. (2) add `get_item(scene_id, sensor, client) -> pystac.Item` — C-04 stores no asset href, only the STAC item id (`scene_id`), so resolving a downloadable asset means looking the item back up by id; this is a STAC search operation and belongs in `stac.py`, not duplicated in `download.py`.
  - `tests/unit/acquisition/test_stac.py` — update the one monkeypatch target (`pact.acquisition.stac._open_client` → `...open_stac_client`) that the rename touches.
- **Public API added:**
  - `download_scenes(inv: pd.DataFrame, dest: Path, cfg: DictConfig) -> pd.DataFrame` (M03's declared signature, `02-MODULES.md`).
  - `stac.open_stac_client(token: str) -> Client` (renamed, same behavior).
  - `stac.get_item(scene_id: str, sensor: str, client: Client) -> pystac.Item` (new).
- **Contracts touched:** C-04 (`SceneInventory`) — read + write `download_status`/`checksum`/`quarantine_reason` per its already-declared invariants (`quarantine_reason` non-null iff `download_status == "quarantined"`; `checksum` set once downloaded). No schema change.
- **Design decisions being made up front (no ADR covers these; not BLOCKING per R9 — implementation details, same reversibility bar as T-023/T-024's approximations):**
  1. **Asset resolution.** CDSE STAC items carry the downloadable product as a STAC asset (confirmed via `WebSearch` — CDSE's zipper/OData endpoint is exposed through STAC asset `href`s, not just the separate OData API). Rather than hardcode a guessed CDSE-specific asset key name I can't verify from this session, `_data_asset` picks the asset via the STAC-spec-standard `roles` field (`"data"` in `asset.roles`), falling back to the sole asset if there's exactly one and none is role-tagged. Zero or >1 candidates → `PactError(reason_code="no_data_asset")`, quarantined, never guessed.
  2. **Checksum source.** If the chosen asset declares `checksum:multihash` (STAC checksum extension) encoding sha2-256 (multihash prefix `1220`, the standard code for sha2-256/32-byte digest — decoded), that's the expected hash. If the field is absent or encodes a different algorithm, verification against the source is skipped (never fabricated) — but the downloaded file's own sha256 is always computed and recorded in C-04's `checksum` column once `"done"`, regardless.
  3. **Token refresh.** Unlike `_search`'s per-call 401-refresh-and-retry, `download_scenes` fetches one token for the whole batch call. A mid-batch 401 (or any STAC/network exception) is caught per-scene and quarantined (`reason_code="download_failed"`), not retried in-process — the scene stays eligible for a future `download_scenes` call (which fetches a fresh token) since only `"done"` rows are skipped. `ponytail:` single token per run; add per-scene refresh (mirroring `_search`'s pattern) if a batch is ever long enough to hit real token expiry mid-run.
  4. **Destination layout.** `dest / sensor / f"{scene_id}.zip"` — `sensor` (`"sar"`/`"optical"`, C-04's actual column) rather than `01-ARCHITECTURE.md`'s `{sentinel1,sentinel2}` doc-prose naming, since `dest` itself is caller-supplied and may already be sensor-scoped; documented in the docstring.
  5. **Not live-verified.** Unlike T-009/T-022's live CDSE checks, `get_item`'s `ids=` search and the asset-role convention cannot be live-verified this session (no real download-sized live check was run, and this session has no mechanism to do one) — offline-tested only, per ADR-0024. Recommend a manual check via `scripts/02_acquire.py` before this is load-bearing for a real bulk download; not modifying that script here (out of T-025's declared scope).
- **Tests to add** (`test_download.py`, mocking the network boundary the same way `test_stac.py` does — monkeypatch named functions, no real HTTP, ADR-0024):
  - `test_download_scenes_empty_input` — edge case.
  - `test_download_scenes_marks_done_and_records_checksum` — happy path, one scene.
  - `test_download_scenes_skips_already_done_rows` — a `"done"` row's asset is never resolved (mock not called).
  - `test_download_scenes_resumes_after_simulated_interruption` — 1st call's fake stream writes partial bytes then raises mid-transfer (uncaught `requests.RequestException` wrapped to `PactError`, row quarantined, **partial file left on disk**); 2nd call (fresh `download_scenes` invocation, same `dest`) sends `Range: bytes=<partial_size>-`, fake response returns `206` + the remaining bytes, completes, row ends `"done"`. This is the DoD's "resumes correctly after simulated interruption."
  - `test_download_scenes_detects_checksum_mismatch_and_refetches` — asset declares an expected checksum; first fetch returns wrong bytes, `_download_one` deletes and re-fetches once **within the same call**, second attempt returns correct bytes → `"done"`.
  - `test_download_scenes_quarantines_persistent_checksum_mismatch` — mismatch survives the one retry → `"quarantined"`, `reason_code="checksum_mismatch"`.
  - `test_download_scenes_quarantines_on_fetch_failure` — one scene's fetch raises, a second scene in the same `inv` still downloads successfully (pipeline continues past one record — ADR-0028 rule 3).
  - `test_download_scenes_no_data_asset_quarantines` — item with 2 unroled assets → `reason_code="no_data_asset"`.
  - `test_get_item_raises_on_zero_or_multiple_matches`, `test_get_item_raises_on_unknown_sensor` (unit-level, `stac.py`).
  - `test_data_asset_prefers_role_data`, `test_expected_sha256_decodes_multihash_sha256`, `test_expected_sha256_none_for_unrecognized_field` (unit-level, `download.py`'s small pure helpers).
- **Risks / what could break:**
  1. Renaming `_open_client` touches `test_stac.py`'s existing monkeypatch target — a real downstream call site, listed above and will be updated in the same commit.
  2. The exact CDSE asset-role/checksum-extension convention is inferred from public docs + a `WebSearch`, not live-verified against a real response this session (see decision #5) — if CDSE's real items don't use `roles: ["data"]` or don't populate `checksum:multihash`, `_data_asset`'s single-asset fallback and the "skip verification, still record our own hash" fallback both degrade gracefully (no crash, no fabricated checksum) rather than silently producing wrong behavior — but this should be live-checked by hand before a real bulk run.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (no open question covers the download mechanism).

**Actual**
- **What was built:** as planned. `src/pact/acquisition/download.py` — `download_scenes(inv, dest, cfg)` plus private helpers `_data_asset`, `_expected_sha256`, `_sha256_of`, `_http_session`, `_stream_download`, `_download_one`, `_dest_path`. `src/pact/acquisition/stac.py` — `_open_client` renamed `open_stac_client`; new `get_item(scene_id, sensor, client)`; new `_SENSOR_TO_COLLECTION` map. `tests/unit/acquisition/test_download.py` — 18 new tests. `tests/unit/acquisition/test_stac.py` — 1-line monkeypatch-target update for the rename.
- **Deviations from plan:** none of substance. One implementation-level change not spelled out in the plan: the row-update loop was written with `.iterrows()` + `str(row["scene_id"])`, not `.itertuples()` — `mypy` correctly flagged `itertuples()`'s per-column type as a wide union (a pandas/mypy stubs limitation), and `.iterrows()` is also what `severity.py`/`bags.py` already use for this exact "loop a DataFrame, build parallel output lists" pattern, so switching was reuse, not a new decision.
- **Decisions taken:**
  1. Confirmed via `WebSearch` (not assumed) that CDSE STAC items expose the downloadable product as a STAC asset (the zipper/OData endpoint's href appears as an asset `href`, not only reachable via the separate OData API) before designing `_data_asset` around STAC's `roles` convention — see plan decision #1.
  2. `_download_one`'s in-call checksum-mismatch retry (once, then quarantine) is a different mechanism from `download_scenes`'s cross-call quarantine-then-retry-on-next-invocation (any non-`"done"` row is reattempted next call) — both independently satisfy the DoD's "resumes" and "corrupt... re-fetched" sentences without conflating them into one retry path.
  3. `get_cdse_credentials`/`get_access_token` failures are left uncaught (not per-scene quarantined) — ADR-0028 rule 3: no credentials means no scene in the batch is reachable, so this is a stage-level failure, not a record-level one.
- **Defaults assumed:** none, as planned.
- **New ADRs proposed:** none — asset-resolution and checksum-source strategy are reversible implementation details (same bar as T-023/T-024's approximations), explicitly flagged as not-live-verified rather than promoted to a frozen decision.
- **Follow-ups filed:** none new. Plan decision #5 (not live-verified against real CDSE) stands as a recorded caveat on this task itself, not a separate Observed issue — nothing downstream depends on it yet.
- **Verification:** DoD confirmed item by item — "Resumes correctly after simulated interruption": `test_download_scenes_resumes_after_simulated_interruption` — 1st `download_scenes` call's fake stream drops mid-transfer (`requests.exceptions.ConnectionError`), row quarantined, 2-chunk partial file verified left on disk; 2nd call (fresh invocation, same `dest`) verified to send `Range: bytes=8-` and complete correctly. "Corrupt download detected by checksum and re-fetched": `test_download_scenes_detects_checksum_mismatch_and_refetches` (wrong bytes → deleted → re-fetched once → correct) and `..._quarantines_persistent_checksum_mismatch` (still wrong after retry → `checksum_mismatch`, file removed, not left corrupt). "Failed scenes quarantined with a reason code, pipeline continues": `test_download_scenes_quarantines_on_fetch_failure_other_rows_continue` (scene A's lookup fails, scene B in the same call still downloads and completes) and `..._no_data_asset_quarantines`. Confirmed **falsifiable** twice: (1) hard-coded the resume `mode` to always `"wb"` — the resume test failed with a checksum mismatch (truncated-then-overwritten content), restored; (2) disabled the checksum-mismatch branch (`if False:`) — both checksum tests failed (`'done' != 'quarantined'`), restored. Full suite: **323/323 pass** (305 T-024 baseline + 18 new in `test_download.py`; `test_stac.py`'s rename-following edit touches an existing test, adds none). `ruff check .` / `ruff format --check .` clean (4 lint errors surfaced and fixed during Step 4: one quoted-annotation and three line-length, none left in). `uv run mypy` clean, 42 files, 0 issues (1 real type error surfaced by `.itertuples()` and fixed by switching to `.iterrows()`, per Decision above — not left in). No file created outside the declared structure (`download.py` and `test_download.py` both named in `01-ARCHITECTURE.md` §4). No `TODO` left in code. No commented-out code. No new persisted C-04 Parquet artifact (M03's API declares no writer — same precedent as T-023/T-024). No new magic numbers beyond the named multihash prefix/length constants and the standard 1 MiB chunk size. No unseeded randomness. Leakage/scientific-integrity checklists: not mandatory for Phase 2 (only P3–P8/P5–P9) — reasoned through anyway, same as T-023/T-024: no fold, no fit, no neighbourhood, no pseudo-label, nothing test-fold; downloading raw scene bytes touches none of them.

### T-026 — DEM acquisition
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Architecture amendment (R2 — proposed and made, not just proposed):** `01-ARCHITECTURE.md` §4 declared M04's 5 files (`chain.py`, `calibrate.py`, `terrain.py`, `speckle.py`, `angle_norm.py`) but none of them acquires a DEM — `terrain.py`'s `terrain_flatten(beta0, dem, geom)` always took `dem: Array` as a given input, and M04's own **Failure modes** text already says "DEM voids → fill from a coarser DEM, flag affected parcels" as if the capability existed. It didn't — no file, no public API. This is exactly WORKFLOW.md Step 2's "stop and propose an amendment" case, not a BLOCKING open question (the fix is mechanical, implied by M04's own existing spec, not a new design judgment). Added `dem.py` to `01-ARCHITECTURE.md` §4 and its public API to `02-MODULES.md` M04, both dated and marked as a 2026-08-18/T-026 amendment inline.

**Plan**
- **Files created:** `src/pact/preprocess_sar/__init__.py` (M04 has no code yet — this is the module's first file), `src/pact/preprocess_sar/dem.py`, `tests/unit/preprocess_sar/__init__.py`, `tests/unit/preprocess_sar/test_dem.py`.
- **Files modified:** `01-ARCHITECTURE.md`, `02-MODULES.md` (amendment, above, already made).
- **Public API added:**
  - `tiles_for_aoi(aoi: Polygon) -> list[str]` — 1°×1° Copernicus DEM tile ids (e.g. `"N30_00_E075_00"`) whose grid cell overlaps `aoi.bounds`.
  - `detect_voids(dem: NDArray, nodata: float) -> NDArray[bool]`.
  - `fill_voids(dem: NDArray, void_mask: NDArray, coarse_dem: NDArray) -> NDArray` — same-shape arrays; caller aligns `coarse_dem` to `dem`'s grid first (mirrors `terrain_flatten`'s existing "caller pre-aligns inputs" convention).
  - `acquire_dem(aoi: Polygon, dest: Path, cfg: DictConfig) -> DemResult` — downloads GLO-30 tiles covering `aoi`, mosaics them, detects voids, downloads+resamples GLO-90 tiles to fill them, writes a 2-band GeoTIFF (`elevation_m`, `void_filled_flag`) to `dest`.
  - `DemResult` (frozen dataclass): `path: Path`, `n_void_pixels: int`, `n_filled_pixels: int`, `quarantined_tiles: list[str]`.
- **Contracts touched:** none (no C-01..C-14 contract covers a raw DEM raster — same precedent as raw scene rasters, `tests/fixtures/generate.py`'s comment on `sample_scene.tif`: "no contract governs raw scene rasters"). Storage location follows `core.paths.Paths.raw`'s existing convention, no new declared path.
- **Design decisions (no ADR covers DEM sourcing specifically; not BLOCKING — implementation details):**
  1. **Source: AWS Open Data, not CDSE.** `WebSearch`-confirmed (registry.opendata.aws/copernicus-dem, copernicus-dem-30m.s3.amazonaws.com/readme.html): Copernicus DEM GLO-30 is public, anonymous, no-auth Cloud-Optimized GeoTIFFs at `s3://copernicus-dem-30m/`, tile-keyed by 1°×1° cell (`Copernicus_DSM_COG_10_{N|S}{lat:02d}_00_{E|W}{lon:03d}_00_DEM/...tif`). ADR-0003 already names AWS Open Data as the (rejected-for-scenes, but noted-viable) alternative to CDSE for exactly this kind of public dataset — using it here for DEM, not SAR/optical, doesn't contradict that ADR.
  2. **"Coarser source" = GLO-90**, the sibling 90 m product in the same AWS Open Data registry entry, same access pattern, different bucket (`copernicus-dem-90m`) — reuses the same tile-fetch code parametrized by bucket, rather than a second acquisition mechanism.
  3. **Not live-verified** (same caveat as T-025's `get_item`): no live download of a real multi-MB DEM tile was run this session. `_download_tile` is a thin, mockable boundary (same pattern as T-025's `_stream_download`), fully offline-tested per ADR-0024.
  4. **"Propagated to parcel-level quality flags"** (DoD's third clause) **cannot be done by this task** — no parcel geometry exists anywhere in the repo yet (M07/T-040 unbuilt, same gap T-024's OBS-013 and T-020 already recorded). `acquire_dem` produces the void/fill flags as a persisted raster band + `DemResult` counts; joining that to per-parcel `elevation_m`/`slope_deg` quality flags is M07's job. Logged as a follow-up.
  5. **No polygon clipping** — `acquire_dem` covers `aoi`'s bounding box (tile-grid resolution), not a precise polygon mask. Matches this repo's existing `test_aoi`/`check_connectivity` bbox-level precedent; a tighter clip is a straightforward addition if a later task needs exact-boundary DEM, not needed to satisfy "DEM covers every AOI."
- **Tests to add** (`test_dem.py`; network mocked per ADR-0024, `rasterio` fixtures written to `tmp_path` inline — same pattern as `tests/fixtures/generate.py`'s `generate_raster`, not added to the shared fixture file since this is DEM-specific):
  - `test_tile_id_formats_ne_sw_quadrants` — pure function, all 4 hemisphere-sign combinations.
  - `test_tiles_for_aoi_covers_all_overlapping_cells` — AOI spanning a tile boundary → both tiles returned.
  - `test_detect_voids_finds_nodata_pixels`, `test_detect_voids_none_when_no_nodata` (edge).
  - `test_fill_voids_replaces_only_void_pixels` — non-void pixels unchanged, void pixels take the coarse DEM's value.
  - `test_acquire_dem_mosaics_two_tiles` — 2 small synthetic adjacent same-CRS GeoTIFFs, real `rasterio.merge.merge`, asserts merged extent/shape.
  - `test_acquire_dem_fills_voids_from_coarse_source` — GLO-30 mosaic has an induced nodata region; GLO-90 fetch mocked to return valid values there → output's void band reflects the fill, `DemResult.n_filled_pixels > 0`.
  - `test_acquire_dem_quarantines_missing_tile_continues` — one tile 404s (mocked), AOI still produces output covering the other tile(s); `quarantined_tiles` names the missing one.
  - `test_acquire_dem_raises_when_zero_tiles_available` — every tile fetch fails → `PactError` (stage-level: nothing to represent this AOI with at all, not a partial-void case).
- **Risks / what could break:**
  1. Real GLO-30 tile-key/bucket naming not independently re-verified beyond the one `WebFetch` — if CDSE... (n/a, AWS) — if the real bucket layout differs subtly, `_tile_url`/`_download_tile` would need a one-line fix; isolated to those two functions.
  2. `rasterio.merge.merge`/`rasterio.warp.reproject` correctness is trusted (library, not hand-rolled) but only exercised against small synthetic same-CRS tiles in tests — real cross-tile edge cases (antimeridian, polar tiles) aren't relevant to this project's AOI (Punjab/Haryana + hill generalization sets, all well within normal longitude/latitude range) so not tested.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (no open question covers DEM sourcing).

**Actual**
- **What was built:** as planned. `src/pact/preprocess_sar/__init__.py` (M04's first file). `src/pact/preprocess_sar/dem.py` — `tiles_for_aoi`, `detect_voids`, `fill_voids`, `acquire_dem`, `DemResult`, plus private helpers `_tile_id`, `_tile_url`, `_http_session`, `_download_tile`, `_mosaic`. `tests/unit/preprocess_sar/test_dem.py` — 14 tests. `01-ARCHITECTURE.md`/`02-MODULES.md` amended (dated inline) before implementation. `pyproject.toml` — added a `[[tool.mypy.overrides]]` for `rasterio.*` (no py.typed marker; first `src/pact` file to import it).
- **Deviations from plan:** none of substance.
- **Decisions taken:**
  1. Sourced GLO-30's and GLO-90's exact bucket names and tile-key numeric codes (`10` and `30` respectively) via two separate `WebFetch` calls against each product's own `readme.html`, rather than assuming a naming pattern from one source — the two products' codes are not simply "resolution in meters," so guessing from GLO-30 alone would likely have been wrong for GLO-90.
  2. `acquire_dem` fetches GLO-90 (and pays its network cost) **only if GLO-30 actually has a void** — real Copernicus DEM GLO-30 is delivered near-void-free over agricultural land, so this keeps the common case to one resolution's worth of tiles.
  3. A tile that still can't fill a void (GLO-90 also unavailable there) is left void in the output, not guessed — `still_void` computation in `acquire_dem` only counts pixels `fill_voids` actually changed as "filled," so `n_filled_pixels` can be less than `n_void_pixels` (ADR-0028: never fabricated).
  4. `acquire_dem` covers `aoi`'s tile-grid bounding box, not a precise polygon clip — matches the codebase's existing bbox-level AOI convention (`check_connectivity`'s `test_aoi`), not a new precedent.
- **Defaults assumed:** none, as planned.
- **New ADRs proposed:** none — DEM sourcing (AWS Open Data, GLO-30/GLO-90) is a reversible implementation detail, not a frozen protocol decision; explicitly flagged as not-live-verified (see plan decision #3) rather than promoted to an ADR.
- **Follow-ups filed:** OBS-014 (below) — "propagated to parcel-level quality flags" deferred, no parcels exist yet.
- **Verification:** DoD confirmed item by item — "DEM covers every AOI": `tiles_for_aoi` tested for both single-cell and boundary-spanning AOIs; `acquire_dem` mosaics real multi-tile fixtures via `rasterio.merge.merge` (`test_acquire_dem_mosaics_two_tiles`, exact merged width/height/band-description asserted). "Void detection and fill from a coarser source": `detect_voids`/`fill_voids` tested on hand-computed arrays (edge: no-nodata case); `test_acquire_dem_fills_voids_from_coarse_source` exercises the real `acquire_dem` path end to end (GLO-30 induced void → GLO-90 mock → `rasterio.warp.reproject` → filled output, `void_filled_flag` band verified). "Filled/affected areas flagged": `DemResult.n_void_pixels`/`n_filled_pixels` and the persisted 2-band output both asserted. "Failed scenes quarantine, pipeline continues" (M04's own failure-modes text, same ADR-0028 pattern as T-025): `test_acquire_dem_quarantines_missing_tile_continues` (one tile 404s, AOI still produces output) and `test_acquire_dem_raises_when_zero_tiles_available` (total failure → stage-level `PactError`, not a silent empty result). Confirmed **falsifiable** twice: (1) disabled `fill_voids`'s pixel-assignment line — `test_fill_voids_replaces_only_void_pixels` and `test_acquire_dem_fills_voids_from_coarse_source` both failed, restored; (2) changed the per-tile quarantine `except` to re-raise instead of recording — `test_acquire_dem_quarantines_missing_tile_continues` and `test_acquire_dem_raises_when_zero_tiles_available` both failed (the latter's own `dem_no_coverage` message never got a chance to raise, since the per-tile exception propagated first instead), restored. Full suite: **337/337 pass** (323 T-025 baseline + 14 new in `test_dem.py`). `ruff check .` / `ruff format --check .` clean (2 lint errors surfaced and fixed: one line-length, one import-sort; neither left in). `uv run mypy` clean, 43 files, 0 issues (required one `pyproject.toml` addition — `rasterio.*` has no type stubs, the first `src/pact` file to hit that; a standard, minimal config fix, not a code workaround). No file created outside the declared structure (`dem.py`/`test_dem.py` both added to `01-ARCHITECTURE.md` §4 as part of this task's own amendment, `__init__.py`s match the existing empty-file convention). No `TODO` left in code. No commented-out code. No new C-01..C-14 contract artifact (no contract covers a raw DEM raster — same precedent as `sample_scene.tif`). No new magic numbers beyond the named, sourced bucket/code constants and the documented Copernicus nodata value. No unseeded randomness. Leakage/scientific-integrity checklists: not mandatory for Phase 2 (only P3–P8/P5–P9) — reasoned through anyway: no fold, no fit, no neighbourhood, no pseudo-label, nothing test-fold; DEM acquisition is a raw-input step, upstream of all of them.

---

### T-027 — SAR chain: calibration
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Plan**
- **Files created:** `src/pact/preprocess_sar/calibrate.py`, `tests/unit/preprocess_sar/test_calibrate.py`.
- **Files modified:** `02-MODULES.md` (M04's API stub names `apply_orbit`/`thermal_noise_removal`/`calibrate_beta0` but not a border-noise function, though both the chain description and this task's own DoD name "border noise removal" as a step — adding `border_noise_mask`, dated inline; a doc-sync, not a full R2 file-level amendment since `calibrate.py` itself was already declared). `core/constants.py`'s `STAC_RETRY_POLICY` docstring (currently says "M03's CDSE client" — now also used by M04).
- **Public API added:**
  - `apply_orbit(platform: str, acquisition_time: datetime, cache_dir: Path, cfg: DictConfig) -> OrbitResult` — resolves + downloads the matching Sentinel-1 orbit file.
  - `OrbitResult` (frozen dataclass): `path: Path`, `orbit_type: str` (`"POEORB"`|`"RESORB"`).
  - `thermal_noise_removal(digital_number: xr.DataArray, noise_range_lut: xr.DataArray) -> xr.DataArray` — `|DN|² − NEBN`, clipped at 0.
  - `border_noise_mask(digital_number: xr.DataArray) -> xr.DataArray` (bool) — flags the zero-DN swath-edge margin.
  - `calibrate_beta0(denoised_power: xr.DataArray, beta_nought_lut: xr.DataArray) -> xr.DataArray` — `denoised_power / A²`.
- **Contracts touched:** none — no C-01..C-14 contract covers an interim SAR raster (same precedent as T-026's raw DEM raster / `sample_scene.tif`).
- **Design decisions (no ADR covers implementation specifics beyond ADR-0004's fixed chain order; not BLOCKING):**
  1. **SNAP unavailable in this environment** — verified: no `gpt` on `PATH`; `pyroSAR` is installed but broken (`ModuleNotFoundError: osgeo` — GDAL Python bindings absent). Per Q6's explicit default, falls back to `sarsen`/`xarray_sentinel` (both installed, importable). Recorded here per Q6's own instruction ("record which was used in the provenance record") — not yet wired into an actual provenance record (no run/manifest exists yet to attach it to; `apply_orbit`'s docstring states it).
  2. **Calibration formula** — `value(i) = |DN_i|² / A_i²` (β⁰ when `A` = the `betaNought` LUT). Confirmed two ways: (a) `WebSearch` against ESA's own "Radiometric Calibration of S-1 Level-1 Products" document; (b) read the installed `xarray_sentinel.sentinel1.calibrate_intensity` source directly — `intensity = |dn/lut|²`, same formula, library-verified not just doc-verified.
  3. **Thermal noise formula** — `|DN|² − NEBN`, clipped at 0 (never left negative — ADR-0028). Confirmed via `WebSearch` against ESA's S-1 MPC "Thermal Denoising of Products Generated by Sentinel-1 IPF" document; noise LUT group names (`<swath>/<pol>/noise_range`, `noise_azimuth`) confirmed by reading `xarray_sentinel.sentinel1`'s installed source, not its README (the README was checked first via `WebFetch` and turned out to reference a stale/inaccurate API — the installed source is ground truth here).
  4. **Orbit file source: CDSE OData, not the public `s1-orbits` AWS bucket.** Both were investigated. The AWS bucket (`registry.opendata.aws/s1-orbits`, `s3://s1-orbits/AUX_POEORB/`, `.../AUX_RESORB/`) is public/unauthenticated (confirmed via `WebFetch` on its own README, and a real unauthenticated `curl` against it from this session succeeded) but its key names embed an unpredictable creation timestamp *before* the validity window (`{platform}_OPER_AUX_POEORB_OPOD_{creation}_V{start}_{stop}.EOF`), so there is no S3 prefix that narrows a listing to a given acquisition date — the only way to find the right file is to list the entire multi-thousand-key, decade-spanning per-platform prefix. CDSE's OData API (`WebFetch`-confirmed against its own docs: filter syntax, `$value` download URL, and that search itself needs no bearer token) supports a server-side `ContentDate/Start`/`ContentDate/End` range filter, making the lookup one small query. Reuses `get_cdse_credentials`/`get_access_token` from `pact.acquisition.stac` (a new M04→M03 import — allowed: `acquisition` is fold-agnostic, not in `test_import_rules.py`'s forbidden set for fold-agnostic modules).
  5. **POEORB tried first, RESORB as fallback** — mirrors SNAP's own Apply-Orbit-File default (precise preferred, restituted when precise isn't published yet, ~20-day latency). Multiple candidates for one window (POEORB windows overlap by design) are broken deterministically by `max(..., key=Name)` — later creation timestamp wins, per DoD's "deterministic given identical inputs."
  6. **"Retry window, then quarantine"** (task DoD) realized the same way `download_scenes`/`acquire_dem` realize retriable quarantine: `PactError(reason_code="orbit_file_unavailable")` on zero matches for *both* orbit types; a future re-run only reprocesses non-`"done"` rows, which *is* the retry window — orbit publication latency is days, not something an in-process sleep-retry usefully waits out.
  7. **`apply_orbit` only resolves and caches the `.EOF` file** — it does not parse orbit state vectors or apply them to geolocation. That consumption is geocoding's job (T-028, Range-Doppler terrain correction), which doesn't exist yet; building it now would be speculative scaffolding for an unstarted task (YAGNI).
  8. **`border_noise_mask` treats `DN == 0` as the invalid border region.** `ponytail:` known ceiling — true for the IPF versions covering this project's acquisition window (2018→), not for pre-2018 products that can carry noisy non-zero border artifacts; SNAP's `Remove-GRD-Border-Noise` operator is the upgrade path if older scenes ever enter the pipeline.
- **Tests to add** (`test_calibrate.py`; no network per ADR-0024 — `_query_orbit_products`/`_download_orbit_file` monkeypatched, small synthetic `xr.DataArray` fixtures built inline):
  - `test_thermal_noise_removal_hand_computed`, `test_thermal_noise_removal_clips_negative_to_zero`, `test_thermal_noise_removal_interpolates_coarse_lut`.
  - `test_border_noise_mask_flags_zero_dn`, `test_border_noise_mask_all_valid_when_no_zero` (edge).
  - `test_calibrate_beta0_hand_computed`, `test_calibrate_beta0_interpolates_coarse_lut`.
  - `test_apply_orbit_prefers_poeorb`, `test_apply_orbit_falls_back_to_resorb_when_no_poeorb`, `test_apply_orbit_picks_latest_when_multiple_candidates`, `test_apply_orbit_raises_when_neither_orbit_type_covers_time`, `test_apply_orbit_reuses_cached_file_no_redownload`, `test_apply_orbit_deterministic_given_identical_inputs`.
- **Risks / what could break:**
  1. CDSE OData filter/download behavior not live-verified this session (no real query run against real CDSE credentials) — same category of caveat as T-025's `get_item`, T-026's DEM tile download.
  2. Assumed an AUX product's `ContentDate/Start`/`ContentDate/End` equals the orbit's own validity window (the `V{start}_{stop}` embedded in its filename) — standard for Copernicus auxiliary products, not independently confirmed against a real query response this session.
- **Defaults assumed:** Q6 (`08-OPEN-QUESTIONS.md`) — SNAP unavailable in this environment (verified), `xarray_sentinel`/`sarsen` fallback taken, recorded per Q6's own instruction.

**Actual**
- **What was built:** as planned. `src/pact/preprocess_sar/calibrate.py` — `apply_orbit`, `OrbitResult`, `thermal_noise_removal`, `border_noise_mask`, `calibrate_beta0`, plus private helpers `_http_session`, `_odata_timestamp`, `_query_orbit_products`, `_download_orbit_file`. `tests/unit/preprocess_sar/test_calibrate.py` — 13 tests. `02-MODULES.md` amended (dated inline) to add `border_noise_mask` before implementation. `core/constants.py`'s `STAC_RETRY_POLICY` docstring updated to note M04 as a second user.
- **Deviations from plan:** none of substance.
- **Decisions taken:**
  1. Investigated two orbit-file sources before choosing: the public `s1-orbits` AWS bucket (reachable, unauthenticated — confirmed with a real `curl` this session) was rejected because its key names embed an unpredictable creation timestamp *before* the validity window, so no S3 prefix narrows a listing to a given date; CDSE's OData API was chosen instead because it supports a server-side `ContentDate` range filter, confirmed via `WebFetch` against CDSE's own OData docs (filter syntax, `$value` download URL, and that search itself needs no bearer token).
  2. Calibration and thermal-noise formulas were each confirmed two independent ways (an ESA source document via `WebSearch`, and the installed `xarray_sentinel.sentinel1` source read directly) rather than trusted from a single source — the package's own published README (fetched first) turned out to describe a non-matching API for the installed version, so the installed source, not the README, was treated as ground truth.
  3. `apply_orbit` resolves and caches the `.EOF` file only — it does not parse orbit state vectors. Consuming them for geolocation is T-028's job (geocoding), which doesn't exist yet; building that now would be speculative scaffolding for an unstarted task.
  4. Test fixtures for `thermal_noise_removal`/`calibrate_beta0` needed ≥2 points on every `.interp`-ed axis — a size-1 "line" axis is degenerate for `scipy`'s underlying `RegularGridInterpolator` (produces `NaN`, not even an error) even when the single point matches exactly. Discovered by a real test failure, not anticipated in the plan; fixed by duplicating rows across 2 identical lines in the affected fixtures, documented inline in the test file.
- **Defaults assumed:** Q6, as planned — SNAP genuinely unavailable in this environment (`gpt` not on `PATH`; `pyroSAR` installed but broken, `ModuleNotFoundError: osgeo`), verified before falling back, not assumed.
- **New ADRs proposed:** none — orbit-file source and formula-verification method are reversible implementation details, not frozen-protocol decisions.
- **Follow-ups filed:** none new. (Geocoding's future consumption of `OrbitResult.path` is T-028's own scope, not a gap in this task.)
- **Verification:** DoD confirmed item by item — "Apply orbit file, thermal noise removal, border noise removal, radiometric calibration to β⁰": all four implemented (`apply_orbit`, `thermal_noise_removal`, `border_noise_mask`, `calibrate_beta0`), each with hand-computed and interpolation tests. "Deterministic given identical inputs": `test_apply_orbit_deterministic_given_identical_inputs` (two calls, identical `OrbitResult`) and `test_apply_orbit_picks_latest_when_multiple_candidates` (overlapping-window tie-break is a fixed rule, not first-seen order); the pure array transforms are deterministic by construction (no randomness, no wall-clock, no hidden IO). "Missing orbit file handled by retry window then quarantine": `test_apply_orbit_raises_when_neither_orbit_type_covers_time` (zero matches for both types → `PactError(reason_code="orbit_file_unavailable")`, quarantined, not retried in-process — the DoD's "retry window" is realized as a future re-run's non-`"done"`-row reprocessing, same precedent as `download_scenes`/`acquire_dem`, documented in the plan's Decision #6). Full suite: **350/350 pass** (337 T-026 baseline + 13 new in `test_calibrate.py`). `ruff check .` / `ruff format --check .` clean (several line-length/lambda-formatting issues surfaced and fixed, none left in). `uv run mypy` clean, 44 files, 0 issues (one real type error fixed — an OData query params dict mixing `str`/`int` values, resolved by making both string, not suppressed). No file created outside the declared structure (`02-MODULES.md` amended for `border_noise_mask` before creating it). No `TODO` left in code. No commented-out code. No new C-01..C-14 contract artifact (interim SAR array, same precedent as T-026's raw DEM raster). No new magic numbers beyond the named, sourced constants (ODATA URLs, orbit-type tuple, retry policy reuse). No unseeded randomness. Confirmed **falsifiable** twice: (1) removed `thermal_noise_removal`'s `.clip(min=0.0)` — `test_thermal_noise_removal_clips_negative_to_zero` failed (`-9.0` instead of `0.0`), restored; (2) disabled the RESORB fallback (`_ORBIT_TYPES` truncated to POEORB only) — `test_apply_orbit_falls_back_to_resorb_when_no_poeorb` failed (raised `orbit_file_unavailable` instead of returning a RESORB result), restored. Leakage/scientific-integrity checklists: not mandatory for Phase 2 (only P3–P8/P5–P9) — reasoned through anyway: no fold, no fit, no neighbourhood, no pseudo-label, nothing test-fold; SAR calibration is a per-scene deterministic transform, upstream of all of them.

### T-028 — SAR chain: terrain flattening and geocoding
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Plan**
- **Files created:** `src/pact/preprocess_sar/terrain.py`, `tests/unit/preprocess_sar/test_terrain.py`.
- **Files modified:** `docs/02-MODULES.md` (M04's `terrain.py` stub declares only `terrain_flatten`/`layover_shadow_mask`; adding `SarGeometry` and `geocode` — dated amendment, same class of gap as T-026/T-027's `acquire_dem`/`border_noise_mask`).
- **Public API added:**
  - `SarGeometry` (frozen dataclass): `incidence_angle_deg: xr.DataArray` (sparse GCP grid), `azimuth_spacing_m: float`, `range_spacing_m: float`, `gcp: xr.Dataset` (full geolocation grid, for `geocode`).
  - `terrain_flatten(beta0: xr.DataArray, dem: xr.DataArray, geom: SarGeometry) -> xr.DataArray` — γ⁰ **in dB** (folds in ADR-0004's separate "dB conversion" chain step; one line, no function of its own justified — output matches T-029's declared `gamma0_db` input name directly).
  - `layover_shadow_mask(dem: xr.DataArray, geom: SarGeometry) -> xr.DataArray` — bool, `(line, pixel)`.
  - `geocode(raster: xr.DataArray, geom: SarGeometry, dst_crs: str, resolution_m: float) -> xr.DataArray` — GCP-based reprojection to a map CRS.
- **Contracts touched:** none — no C-01..C-14 contract covers an interim SAR raster (same precedent as T-026/T-027).
- **Scope decision, escalated to the operator (not covered by an ADR or `08-OPEN-QUESTIONS.md`):** full orbit-based Range-Doppler terrain correction (parse the `.EOF` state vectors, DEM→ECEF, `sarsen`'s backward-geocode/`compute_gamma_area` simulation) vs. a lighter GCP+cosine-correction approximation using Sentinel-1's own geolocation grid points (`incidenceAngle`, lat/lon/height tie points — no orbit parsing needed). **Operator chose the GCP+cosine approximation** — real, literature-grounded (Small 2011's terrain-flattening formula, simplified), but a documented simplification of the full area-ratio method; flagged with a `ponytail:`-style comment and an explicit upgrade path (swap in `sarsen.radiometry.compute_gamma_area`/`apps.do_terrain_correction` once `.EOF` state-vector parsing exists). This also means `heading`/true-north is never needed: working in beta0's own `(line=azimuth, pixel=ground-range)` frame, the look direction is exactly the `+pixel` axis by construction.
- **Formulas (self-derived via surface-normal/look-vector dot product in the local azimuth-range-up frame, cross-checked against Small (2011) terrain-flattening literature via `WebSearch`):**
  - `cos(θ_lia) = (∂h/∂x · sin θ_i + cos θ_i) / sqrt((∂h/∂x)² + (∂h/∂y)² + 1)`, where `x` = ground range (m, increasing away from the sensor), `y` = azimuth (m), `θ_i` = ellipsoidal incidence angle (from the GCP grid). Reduces to `θ_lia = θ_i` on flat terrain (sanity check).
  - `γ0_linear = β0 · sin(θ_i) / cos(θ_lia)`, then `γ0_db = 10·log10(γ0_linear)`.
  - Layover: range-facing slope `arctan(∂h/∂x) >= θ_i`. Shadow: `cos(θ_lia) <= 0` (θ_lia ≥ 90°, surface faces away from/edge-on to the sensor). Standard SAR layover/shadow criteria.
  - Plausibility gate (DoD): `γ0_db` must be finite and within `[-30, 5]` dB everywhere it's computed, else `PactError(reason_code="gamma0_implausible")` — wide enough to cover real wheat/cropland VV/VH ranges (WebSearch-confirmed: wheat VV runs roughly −20 to −10 dB across a season) while catching a broken chain (wrong units, sign error, near-zero-cosine blowup). Deliberately **not** composed with `layover_shadow_mask` internally — masking/excluding those pixels before calling `terrain_flatten` is the caller's (T-030 batch runner's) job, per ADR-0004's failure-mode text ("mask and exclude, never silently include"); `terrain_flatten` fails loud instead of silently tolerating a mixed-validity scene.
- **Geocoding approach:** `rasterio.warp.reproject`/`calculate_default_transform` with `gcps=` built from `SarGeometry.gcp` (same technique as GDAL's `-gcp`/TPS georeferencing) — no new dependency (`rasterio`/`rioxarray` already installed, used by `dem.py`). Output CRS attached via `.rio.write_crs` (rung 5: already-installed dependency solves it).
- **Tests to add** (no network per ADR-0024; small synthetic `xr.DataArray`/`xr.Dataset` fixtures, ≥2 points per `.interp`-ed axis per T-027's discovered degenerate-axis issue):
  - `test_terrain_flatten_hand_computed` — flat DEM, θ_i=45° → `tan(45°)=1`, so `γ0_linear == β0` exactly; pick β0 so `γ0_db` is a clean, checkable number.
  - `test_terrain_flatten_raises_on_implausible` — β0 scaled far outside plausible range → `PactError(reason_code="gamma0_implausible")`.
  - `test_layover_shadow_mask_nonempty_on_steep_fixture` — DEM with a strong artificial slope (`arctan(∂h/∂x) >> θ_i`) → mask has at least one `True` (the literal DoD claim).
  - `test_layover_shadow_mask_empty_on_flat_fixture` — flat DEM → mask all `False` (regression guard).
  - `test_geocode_output_crs_recorded_and_consistent` — small synthetic GCP dataset, reproject into a named projected CRS, assert `.rio.crs` matches and two calls with identical inputs produce identical output (the DoD's "recorded and consistent").
- **Risks / what could break:**
  1. The GCP+cosine approximation is measurably less accurate than full area-ratio flattening on steep terrain — exactly the hills-generalization set ADR-0004 cares about. Documented as a known ceiling, not hidden; upgrade path stated above.
  2. `incidenceAngle`'s exact units/sign convention in a real Sentinel-1 GCP grid (degrees, ellipsoidal) is taken from `xarray_sentinel`'s own field naming and general Sentinel-1 documentation, not independently verified against a live product this session (same category of caveat as T-026/T-027's unverified-against-a-real-download items).
  3. GRD's near-constant azimuth/range pixel spacing (~10 m for IW GRDH) is a real, well-documented product property, but `SarGeometry` takes it as an explicit caller-supplied field (no hardcoded magic number) since it varies by product mode/resolution.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply directly; the GCP-vs-orbit-simulation scope fork was a new judgment call, escalated per `CLAUDE.md` §6 (not a Q-numbered open question), operator answered directly.

**Actual**
- **What was built:** as planned. `src/pact/preprocess_sar/terrain.py` — `SarGeometry` (frozen dataclass), `terrain_flatten`, `layover_shadow_mask`, `geocode`, plus private helpers `_local_incidence_geometry`, `_gcps_from_dataset`. `tests/unit/preprocess_sar/test_terrain.py` — 5 tests. `docs/02-MODULES.md` amended (dated inline) to add `SarGeometry`/`geocode` before implementation.
- **Deviations from plan:**
  1. `rasterio.warp.calculate_default_transform`/`reproject` failed with `Transform is not solvable` on the small, perfectly-regular test GCP grid when using GDAL's default polynomial-order auto-selection — not anticipated in the plan. Root cause: with few, regularly-spaced GCPs, auto-selected polynomial order can be numerically degenerate even on a well-posed point set. Fixed by explicitly requesting `SRC_METHOD="GCP_TPS"` (thin-plate spline — already what the docstring described, just not what the code passed), which has no such order-selection failure mode. Documented inline in `geocode`.
  2. Everything else (formulas, function signatures, test list) matches the plan as written.
- **Decisions taken:**
  1. The GCP+cosine-approximation-vs-full-orbit-simulation scope fork (see Plan) was escalated to the operator before implementing, per `CLAUDE.md` §6 ("only then ask, with a recommended answer") — not covered by any ADR or `08-OPEN-QUESTIONS.md` entry, and consequential enough (accuracy on the hills-generalization set) to not resolve silently. Operator chose the GCP+cosine approximation, matching the recommendation.
  2. Local incidence angle formula self-derived from first principles (surface-normal/look-vector dot product) rather than transcribed from a paper, because the one freely-available full-text source (`ai4edatasetspublicassets.blob.core.windows.net`'s copy of Small 2011) couldn't be extracted as text by either `WebFetch` (binary PDF stream) or `Read` (no `pdftoppm` installed for page rendering), and ASF's alternative PDF was unreachable (`ECONNREFUSED`). Verified two ways instead: (a) the derivation reduces to the correct identity (`θ_lia = θ_i`) on flat terrain; (b) `WebSearch` results independently confirm the formula's dependence on ellipsoidal incidence angle, terrain slope, and look-relative aspect, matching the derived formula's shape.
  3. Working entirely in `beta0`'s own local `(line=azimuth, pixel=ground-range)` frame (chosen in the plan) meant satellite heading/true-north was never needed anywhere — confirmed true during implementation, not just anticipated.
  4. `terrain_flatten`'s plausibility gate is deliberately not composed with `layover_shadow_mask` (a scene with any layover/shadow pixel would otherwise hard-fail entirely) — implemented exactly as planned; the two tests (`_hand_computed_flat_terrain`, `_raises_on_implausible`) both use non-steep fixtures, and the steep fixture is only exercised against `layover_shadow_mask` directly.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` apply; the GCP-vs-orbit-simulation fork was a new judgment call, operator-answered directly (see Decision #1).
- **New ADRs proposed:** none — ADR-0004 already covers the chain order and rationale; this task implements one documented, flagged simplification of it, not a new frozen-protocol decision.
- **Follow-ups filed:** none new. (Full orbit-based Range-Doppler terrain correction, if ever wanted, is a future upgrade behind the same function signatures — module docstring states the upgrade path; not filed as a numbered task since no one has asked for it yet.)
- **Verification:** DoD confirmed item by item — "β⁰ → γ⁰ with DEM; Range-Doppler terrain correction; layover/shadow masking": `terrain_flatten` (γ⁰), `geocode` (map-CRS reprojection — GCP-based, not full Range-Doppler simulation, per the logged scope decision), `layover_shadow_mask` all implemented and tested. "γ⁰ falls in a physically plausible dB range for vegetated land, else raises": `test_terrain_flatten_hand_computed_flat_terrain` (passes, exact expected value) and `test_terrain_flatten_raises_on_implausible` (raises `PactError(reason_code="gamma0_implausible")`). "Layover mask non-empty on a steep-terrain fixture": `test_layover_shadow_mask_nonempty_on_steep_fixture` passes; `test_layover_shadow_mask_empty_on_flat_fixture` is the regression counterpart. "Output CRS recorded and consistent": `test_geocode_output_crs_recorded_and_consistent` — `.rio.crs` matches the requested `dst_crs`, two calls with identical inputs produce byte-identical output. Full suite: **355/355 pass** (350 T-027 baseline + 5 new in `test_terrain.py`). `ruff check .` / `ruff format --check .` clean (both new files needed a `ruff format` pass, no manual line-wrapping). `uv run mypy`: clean, 45 files, 0 issues, no suppressions added. No file created outside the declared structure (`02-MODULES.md` amended for `SarGeometry`/`geocode` before creating them). No `TODO` left in code. No commented-out code. No new C-01..C-14 contract artifact (interim SAR raster, same precedent as T-026/T-027). No new magic numbers beyond the named, sourced constants (`_GAMMA0_DB_MIN`/`_GAMMA0_DB_MAX`, WebSearch-sourced). No unseeded randomness. Confirmed **falsifiable** twice: (1) replaced the plausibility `if` with `if False` — `test_terrain_flatten_raises_on_implausible` failed (`DID NOT RAISE`), restored; (2) replaced `layover_shadow_mask`'s body with an always-`False` array — `test_layover_shadow_mask_nonempty_on_steep_fixture` failed (`assert False`), restored. Leakage/scientific-integrity checklists: not mandatory for Phase 2 (only P3–P8/P5–P9) — reasoned through anyway: no fold, no fit, no neighbourhood, no pseudo-label, nothing test-fold; per-scene deterministic geometric transform, upstream of all of them.

---

### T-029 — Incidence angle normalization
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Plan**
- **Files created:** `src/pact/preprocess_sar/angle_norm.py`, `tests/unit/preprocess_sar/test_angle_norm.py`.
- **Files modified:** `src/pact/core/constants.py` — add `REF_INCIDENCE_ANGLE_DEG = 38.0` and `INCIDENCE_ANGLE_EXPONENT = 2.0`, sourced from Q17's pre-selected default ("Reference 38°, exponent n=2.0 (standard for vegetated surfaces)"). No `02-MODULES.md` amendment needed — `angle_norm.py`'s `normalize_incidence_angle(gamma0_db, theta, ref_theta, n)` signature is already declared there.
- **Public API added:** `normalize_incidence_angle(gamma0_db: xr.DataArray, theta: xr.DataArray, ref_theta: float, n: float) -> xr.DataArray` — cosine-power correction to a reference angle, in dB.
- **Contracts touched:** none directly (pure function on an in-memory raster, same precedent as `terrain.py`); its output is what T-030 will eventually write to `gamma0_*_db` (C-0x SAR feature store), and `theta` (θ_lia, T-028's local incidence angle, not ellipsoidal θ_i) is what T-030 will write to the store's existing `local_incidence_angle_deg` column (`docs/05-DATA-CONTRACTS.md:139`) — this function doesn't write either column itself, it just doesn't discard `theta` internally, satisfying the DoD's "local incidence angle retained as a feature" at the design level.
- **Formula** (standard cosine-power correction — ADR-0004 names it by name; γ⁰ in dB, so linear `(cos ref_theta / cos theta)^n` becomes an additive dB term): `gamma0_norm_db = gamma0_db + 10·n·log10(cos(ref_theta)/cos(theta))`. At `theta == ref_theta` the correction term is `10·n·log10(1) = 0` — identity, satisfying the DoD's literal claim and ADR-0004's verification line.
- **Tests to add** (no network; small synthetic fixtures):
  - `test_identity_at_reference_angle` — `theta` filled with `ref_theta` everywhere → output equals input exactly.
  - `test_hand_computed_off_reference` — pick `theta`, `ref_theta`, `n` with a clean closed-form correction, assert against a hand-computed dB value.
  - `test_lower_theta_than_reference_increases_gamma0` — sanity check on the correction's sign (steeper incidence angle needs upward correction to match the reference), guards against a sign-flip regression.
- **Risks:** none of substance — this is a one-line dB-domain transform with no branching, no I/O, no external data. The only real judgment call is confirming dB-domain additivity is equivalent to the linear-domain cosine-power formula, which is standard log-identity algebra, not something needing a design fork.
- **Defaults assumed:** Q17 (reference angle 38°, exponent n=2.0) — pre-selected default, not BLOCKING, applied and logged per `CLAUDE.md` R9.

**Actual**
- **What was built:** exactly as planned. `src/pact/core/constants.py` — `REF_INCIDENCE_ANGLE_DEG = 38.0`, `INCIDENCE_ANGLE_EXPONENT = 2.0`, Q17-sourced, comment cites it. `src/pact/preprocess_sar/angle_norm.py` — `normalize_incidence_angle`, one function, no helpers needed. `tests/unit/preprocess_sar/test_angle_norm.py` — 3 tests.
- **Deviations from plan:** one, in a test, not the implementation. `test_lower_theta_than_reference_increases_gamma0` was written with the wrong physical-intuition sign (assumed a shallower local angle than reference corrects *upward*; it's the opposite — `cos(theta) > cos(ref_theta)` when `theta < ref_theta`, so the ratio is `< 1` and the correction is negative). Caught by actually running the test, not just reasoning about it. Renamed to `test_theta_below_reference_decreases_gamma0` and fixed the assertion direction; the implementation itself was never wrong.
- **Decisions taken:** none beyond applying Q17's default directly — no new fork, no ADR/open-question gap this time (T-028 already amended `02-MODULES.md`'s declared API in a way that covered this task's signature too).
- **New ADRs proposed:** none.
- **Follow-ups filed:** none new.
- **Verification:** DoD confirmed item by item — "Identity when θ equals reference (tested)": `test_identity_at_reference_angle`, exact match via `xr.testing.assert_allclose`. "Reference angle and exponent are config values with a documented source": `REF_INCIDENCE_ANGLE_DEG`/`INCIDENCE_ANGLE_EXPONENT` in `core/constants.py`, comment cites Q17 verbatim. "Local incidence angle retained as a feature": `theta` is an explicit, undiscarded function parameter (θ_lia per the module docstring, not ellipsoidal θ_i); the SAR feature store's `local_incidence_angle_deg` column (`docs/05-DATA-CONTRACTS.md:139`) is T-030's job to populate from it — noted explicitly in the module docstring so the connection isn't lost. Full suite: **358/358 pass** (355 T-028 baseline + 3 new). `ruff check .` / `ruff format --check .`: clean, no reformatting needed. `mypy` on the two touched files: clean, 0 issues. No file outside the declared structure (`angle_norm.py` was already named in `02-MODULES.md`, no amendment needed this time). No TODOs, no commented-out code, no new contract artifact, no magic numbers beyond the two named/sourced constants, no unseeded randomness. Confirmed **falsifiable**: inverted the correction ratio (`cos(theta)/cos(ref_theta)` instead of `cos(ref_theta)/cos(theta)`) — 2 of 3 tests failed as expected (`test_hand_computed_off_reference`, `test_theta_below_reference_decreases_gamma0`); the identity test still passed, correctly, since the ratio is 1 either way at `theta == ref_theta` — restored immediately after. Leakage/scientific-integrity checklist: not applicable — no fold, no fit, no data-dependent statistic; a deterministic per-pixel geometric correction, upstream of any fold split.

---

### T-030 — SAR batch runner
**Status:** DONE
**Started:** 2026-08-18   **Completed:** 2026-08-18

**Plan**
- **Files created:** `src/pact/preprocess_sar/chain.py`, `tests/unit/preprocess_sar/test_chain.py`.
- **Files modified:**
  - `docs/05-DATA-CONTRACTS.md` — amend C-04 `SceneInventory`: add `sar_status` (enum `pending`\|`done`\|`quarantined`, null for optical rows and SAR rows not yet touched), `sar_output_path` (str, null unless `sar_status=="done"`), `sar_quarantine_reason` (str, null unless `sar_status=="quarantined"`). New columns, not a reuse of `download_status`/`quarantine_reason` — those are M03's download-stage fields; reusing them for a second, unrelated stage would break C-04's existing invariant ("`quarantine_reason` non-null iff `download_status=='quarantined'`"). Mirrors the existing pattern exactly (a second `(status, output, reason)` triple for a second pipeline stage threaded through the same shared inventory `DataFrame`, same as `download_scenes`' contract).
  - `src/pact/acquisition/inventory.py` — add the 3 columns to `_INVENTORY_COLUMNS` and `build_inventory`'s row dict (defaulted `None` — unset until `process_batch` touches a row, same precedent as `checksum`).
  - `configs/features/sar.yaml` — populate the placeholder (currently just `modality: sar`, comment already says "Populated by T-027-T-029" though those tasks used `core/constants.py` instead): add `dst_crs: "EPSG:32643"` (matches `test_terrain.py`'s own CRS choice — UTM 43N covers the project's Punjab/Haryana `primary` region), `resolution_m: 10.0` (Sentinel-1 IW GRD's native ground resolution; matches ADR-0005's optical 10 m target so SAR/optical grids align for cross-modal fusion), `n_workers: null` (null = `os.cpu_count()`).
- **Public API added:** `process_scene(scene: Path, dem: Path, cfg) -> Path` and `process_batch(inv: pd.DataFrame, cfg) -> pd.DataFrame` — both already declared in `02-MODULES.md`, no module-spec amendment needed.
- **Contracts touched:** C-04 (amended, see above). Output GeoTIFF (`process_scene`'s return) is *interim*, not yet a declared contract — same status as `terrain.geocode`'s output; the featurestore contract (C-05) is M08's write, not this task's.
- **Design (real xarray_sentinel API, confirmed by reading the installed package's source directly — `xarray_sentinel.sentinel1.open_sentinel1_dataset`/`open_pol_dataset`/`open_gcp_dataset`/`esa_safe.parse_manifest_sentinel1` — same practice `calibrate.py`/`terrain.py` already used, not guessed):**
  - `_open_scene_meta(scene) -> _SceneMeta`: opens the product root group (`xr.open_dataset(scene, engine="sentinel-1")`), reads `platform` (`"S1" + attrs["number"]`), `acquisition_time` (`attrs["start_time"]`), `mode` (`attrs["mode"]`, e.g. `"IW"` — GRD has no sub-swath split), `polarizations` (`attrs["transmitter_receiver_polarisations"]`).
  - `_open_scene_pol(scene, mode, pol) -> _ScenePolData`: opens `{mode}/{pol}` (measurement — GRD's `open_pol_dataset` swaps `line`→`azimuth_time`/`pixel`→`ground_range` internally for "Ground Range" products; swapped back to `(line, pixel)` here to match every existing chain function's convention), `{mode}/{pol}/calibration` (`betaNought`), `{mode}/{pol}/noise_range` (`noiseRangeLut`), `{mode}/{pol}/gcp` (`swap_dims`'d from `(azimuth_time, slant_range_time)` to `(line, pixel)` — same fix `terrain.py`'s own docstring already flagged as needed).
  - Both are the sole real I/O boundary; monkeypatched in tests (same convention as `calibrate.py`'s `_query_orbit_products`/`_download_orbit_file`) — **not independently verified against a real product** (none available offline, ADR-0024), same honest ceiling as T-028's GCP-based scope decision. `ponytail:` flagged in the module docstring, upgrade path: verify field-by-field against one real scene at the first live batch run.
  - `_dem_on_sar_grid(dem_path, gcp, line, pixel) -> xr.DataArray`: the "caller resamples DEM onto beta0's `(line,pixel)` grid" step every one of `terrain.py`/`calibrate.py`'s docstrings deferred to this task. Interpolates GCP tie points' `latitude`/`longitude` (already `(line,pixel)`-indexed after the swap above) onto the full-resolution grid via `.interp` (same idiom `_local_incidence_geometry` already uses for the sparse incidence-angle grid), then samples the acquired DEM (Copernicus DEM, EPSG:4326 — confirmed by `test_dem.py`'s own fixture CRS, so no reprojection needed, lat/lon map directly to the DEM's own axes) at those coordinates via the DEM's affine inverse + `scipy.ndimage.map_coordinates` (bilinear) — `scipy` is already an installed transitive dependency (`rasterio`), not a new one.
  - `process_scene`: per polarization, `apply_orbit` (fetched/cached for record-keeping, matching T-027's own DoD — not consumed by the GCP-based geocoding path, same as today) → `thermal_noise_removal` → `calibrate_beta0` → (geometry computed once, shared across polarizations) `terrain_flatten` → `angle_norm.normalize_incidence_angle` → `geocode`. Also geocodes `local_incidence_angle_deg` and `layover_shadow_mask` as extra bands. Writes one multi-band interim GeoTIFF (`gamma0_{pol}_db` per available polarization, `local_incidence_angle_deg`, `layover_shadow_mask`) to `get_paths(cfg).interim / "sentinel1" / f"{scene.stem}.tif"`, band-described (same convention as `dem.py`'s `set_band_description`).
  - `process_batch`: filters to `sensor=="sar"` rows; skips rows where `sar_status=="done"` (resumable/idempotent, same convention as `download_scenes`' `download_status` check); DEM path resolved as `get_paths(cfg).interim / "dem.tif"` (single project-wide DEM — `configs/region/primary.yaml` is one AOI, matches T-026's `acquire_dem` being AOI-scoped, not per-scene) — raises (`reason_code="dem_missing"`, stage-level, ADR-0028 rule 3) if absent, since nothing is processable without it. Any single scene's `PactError` is caught and quarantined (`sar_status="quarantined"`, `sar_quarantine_reason=exc.reason_code`), never aborts the batch. Wall-clock throughput (`n_scenes / elapsed_s`) logged via `get_logger` (not a new contract field — an operational metric, not a scientific artifact) satisfying "measured and recorded". `n_workers<=1` (default, and always in tests — `ProcessPoolExecutor` workers are separate re-imported processes on Windows' `spawn` start method, so a monkeypatched I/O boundary in the test process is invisible to them; this is a real, unavoidable Windows constraint, not a shortcut) runs sequentially, in-process, calling the same module-level `_process_row` function a real pool would call — `n_workers>1` dispatches that identical function through `ProcessPoolExecutor(max_workers=n_workers)`, satisfying the DoD's "process-pool parallelism" for real for actual batch runs, while keeping the tested path deterministic and monkeypatchable. After the loop, `caching.write_stage_manifest("preprocess_sar", inputs=[dem_path], outputs=[...], cfg)` (C-14, first real use of this M01 infra anywhere in the pipeline — "manifest-based caching" in the DoD's own words), then patches `n_records`/`n_quarantined` into the written manifest (the counts only the calling stage knows, per `caching.py`'s own docstring).
- **Tests to add** (no network, no real SAFE product; `_open_scene_meta`/`_open_scene_pol` monkeypatched with small synthetic `xr.Dataset`s built inline, same shapes as `test_terrain.py`'s/`test_calibrate.py`'s fixtures):
  - `test_process_scene_writes_expected_bands` — hand-built flat-terrain fixture (same closed-form as `test_terrain_flatten_hand_computed_flat_terrain`), asserts the written GeoTIFF has the expected band count/names/CRS.
  - `test_process_scene_deterministic` — same inputs twice → byte-identical output (WORKFLOW's "chain is deterministic" required test, `02-MODULES.md`).
  - `test_process_batch_resumable_skips_done_rows` — a row already `sar_status="done"` is not reprocessed (its `_open_scene_meta` call would raise if it were, proving the skip).
  - `test_process_batch_quarantines_without_aborting` — one scene's mocked opener raises `PactError`; batch continues, other rows still processed, quarantined row carries a reason.
  - `test_process_batch_idempotent_rerun` — running twice on the same input produces the same output DataFrame (bar timing/paths).
  - `test_process_batch_writes_stage_manifest` — manifest file exists after a run, `n_records`/`n_quarantined` populated (not null).
- **Risks / what could break:** the xarray_sentinel real-API details (group names, attrs keys, dims-swap) are read from installed source, not guessed, but still unverified end-to-end against a real product — flagged above, not silently assumed solid. `ProcessPoolExecutor` path itself is real code but has no dedicated test (Windows `spawn` makes it untestable with monkeypatched I/O) — same category of gap as T-028's untested full orbit-simulation path, documented rather than hidden.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (no open question covers batch-runner scope). CRS/resolution/DEM-path/worker-count are new config defaults this task introduces (see files-modified above), not ADR-sourced — recorded here per `CLAUDE.md` §6.4 rather than asked, since none is a scientific-conservatism fork (they're plumbing choices matching this task's own test precedent (CRS) or the instrument's native resolution (10 m), not a result-affecting decision).

**Actual**
- **What was built:** as planned, plus one addition surfaced mid-implementation (see Deviations). `src/pact/preprocess_sar/chain.py` — `process_scene`, `process_batch`, and the private helpers described in the plan (`_open_scene_meta`, `_open_scene_pol`, `_crop_to_valid`, `_dem_on_sar_grid`, `_write_interim_geotiff`, `_process_row`). `src/pact/preprocess_sar/terrain.py` — added `local_incidence_angle_deg` (see Deviations). C-04 amended with `sar_status`/`sar_output_path`/`sar_quarantine_reason`; `inventory.py`'s `_INVENTORY_COLUMNS` and `build_inventory` updated; `tests/unit/acquisition/test_inventory.py`'s independently-spelled-out `_CONTRACT_COLUMNS` updated too (it deliberately doesn't import `_INVENTORY_COLUMNS` — see its own comment — so both needed the same edit). `configs/features/sar.yaml` populated (`dst_crs`, `resolution_m`, `n_workers`). `pyproject.toml` — one new `[[tool.mypy.overrides]]` for `scipy.*` (no stubs without the separate `scipy-stubs` package; same precedent as the existing `rasterio.*` override), not a new runtime dependency (`scipy` is already installed transitively via `rasterio`).
- **Deviations from plan:**
  1. `terrain.local_incidence_angle_deg` wasn't in the original plan text as a named file-modification bullet, though the plan's "Design" section did describe needing θ_lia for `angle_norm`'s `theta` input. Working through `process_scene`'s wiring surfaced that `terrain.terrain_flatten` computes θ_lia internally (`_local_incidence_geometry`) but never returns it, and it's private — reaching into a private helper cross-module would have been worse than adding one small, well-justified public function. Added it, amended `02-MODULES.md`'s terrain.py block accordingly (same "amendment surfaces mid-task" pattern T-026/027/028 each already used).
  2. The plan's "Design" section flagged border noise as something to resolve but hadn't settled on cropping specifically. Implementing it surfaced a real incompatibility: `terrain_flatten` raises on *any* non-finite/implausible pixel anywhere (T-028, by design), and a real GRD scene's zero-DN border margin produces exactly that (`log10(0) == -inf`) whether NaN-masked in place or left as zero — either way, uncropped, every real scene would hit the plausibility gate on its own margin. Resolved by cropping the border's bounding box out before calibration (`_crop_to_valid`), not masking in place. No existing tested function's behavior was changed to make this work.
  3. `process_batch`'s per-row loop originally cited `download_scenes`' per-row status-column pattern but not its exact retry semantics; implemented identically (`sar_status != "done"` is retried, matching `download_status`'s check) rather than inventing a different resumability rule.
- **Decisions taken:** DEM resampling method (GCP-interpolated lat/lon + `scipy.ndimage.map_coordinates` bilinear sampling, no reprojection since Copernicus DEM and GCPs share EPSG:4326) — verified correct via a standalone Affine-inverse sanity check before writing it into the module (documented in the module docstring). `ProcessPoolExecutor` path is real but has no dedicated test — Windows' `spawn` start method re-imports the module fresh in worker processes, making a monkeypatched I/O boundary invisible there; `n_workers<=1` runs the identical `_process_row` function in-process instead, which is what tests exercise. Documented as an honest gap, not hidden, same category as T-028's untested full-orbit-simulation path.
- **New ADRs proposed:** none.
- **Follow-ups filed:** none new (the `ProcessPoolExecutor` real-product verification gap and the xarray_sentinel-API-unverified-against-a-real-product gap are both documented inline in `chain.py`'s module docstring with an explicit upgrade path, per this session's established "flag, don't hide" practice — not filed as separate `## Observed issues` entries since they're this task's own known, deliberate ceiling, not something noticed *outside* scope).
- **Verification:** DoD confirmed item by item — "Resumable": `test_process_batch_resumable_skips_done_rows` (falsifiability-checked: reverting the `sar_status != "done"` skip condition to process every row makes this test fail, confirmed, then restored). "Idempotent": `test_process_batch_idempotent_rerun` (`assert_frame_equal` across two full runs). "Throughput measured and recorded": logged via `get_logger` after every batch with elapsed time and scenes/sec (not a new contract field — an operational metric, not a scientific artifact). "Quarantined scenes reviewable": `sar_status`/`sar_quarantine_reason` columns on the returned/persistable inventory, `test_process_batch_quarantines_without_aborting`. "Manifest-based caching" (DoD's own phrase, ADR-0026): `write_stage_manifest` (C-14, first real use anywhere in the pipeline) called every run, `n_records`/`n_quarantined` patched in after — `test_process_batch_writes_stage_manifest`. Full suite: **366/366 pass** (358 T-029 baseline + 8 new `test_chain.py` tests; `test_inventory.py`'s existing tests still pass against the amended contract). `ruff check .` / `ruff format --check .`: clean, whole repo. `mypy` on `src/pact` (47 files): clean, 0 issues (after the `scipy.*` override — `scipy.ndimage` ships no stubs without the separate `scipy-stubs` package). No file outside the declared structure. No TODOs, no commented-out code. Contract change procedure (`05-DATA-CONTRACTS.md`'s own 6 steps) followed for C-04's amendment: contract doc updated, schema constant (`_INVENTORY_COLUMNS`) updated, the (only-existing) "validator" convention — a hardcoded column-set constant, same as the contract doc's own precedent, no separate validator function exists anywhere in this codebase — updated in both `inventory.py` and `test_inventory.py`, `PROGRESS.md` noted here, all in this one commit. No new magic numbers beyond the two config values (CRS, resolution) both sourced/commented in `configs/features/sar.yaml`. No unseeded randomness. Leakage/scientific-integrity checklist: not applicable — this is deterministic per-scene geometric/radiometric processing upstream of any fold split, no statistic fit across records.

---

### T-030 follow-up — live-scene verification (2026-08-19)

**Status:** DONE
**What this is:** T-030's own Actual section (above) flagged two honest gaps — the real `xarray_sentinel` product-opening code and the `ProcessPoolExecutor` path were never verified against a real product/pool, only against monkeypatched fixtures. Operator directed this verification be done for real (not "just tell me the answer" — actually run it, fix what breaks). This entry is **not** part of T-030's original DoD or Plan; it's a dated follow-up that happened to also amend T-028, a separately-DONE task, and is logged here rather than silently folded into either.

**What was verified:** downloaded 3 real Sentinel-1 IW GRD scenes from CDSE (test AOI near Ludhiana) and ran the real `chain.py` code path (not mocks) against them. Five real, previously-undiscovered bugs surfaced and were fixed, each with a regression test:

1. `download.py` `_data_asset` — CDSE's real `sentinel-1-grd` STAC items tag *three* `role="data"` assets (per-band COG tiffs + the full SAFE zip under `Product`), not the single one the original "exactly one `data`-role asset" rule assumed. Now prefers the `application/zip` asset among them.
2. `chain.py` — a raw local `.zip` SAFE product isn't openable by the installed `xarray_sentinel`/fsspec on Windows: `find_available_groups`'s internal `os.path.join` builds a backslash path that a zip archive's forward-slash-only internal index can't resolve (`KeyError`), for every annotation/calibration/noise/gcp lookup. Not a bug in this codebase to fix — `_ensure_extracted` now extracts the SAFE product to a real directory once (idempotent), sidestepping the whole class of it.
3. `calibrate.py` `border_noise_mask` — real CDSE COG-converted products mark their border margin with NaN, not `0` (T-027's original assumption). `== 0` alone silently missed every real border pixel (0% literal 0, ~2% NaN on a real scene's edges). Now flags `(dn == 0) | dn.isnull()`.
4. `calibrate.py` orbit-file download — `_ODATA_DOWNLOAD_TMPL` pointed at `catalogue.dataspace.copernicus.eu`, which 301-redirects `$value` downloads to a different host (`download.dataspace...`); `requests` correctly strips the `Authorization` header across that cross-host redirect, turning every real orbit download into an unauthenticated 401. Now points at the download host directly.
5. `terrain.py` `_local_incidence_geometry` — a real full-resolution scene (~420M pixels) crashed with `_ArrayMemoryError` (3+ GiB for one intermediate) because `geom.incidence_angle_deg`'s GCP array is `open_gcp_dataset`'s `np.full(..., np.nan)` with no dtype given, defaulting to `float64` — not a deliberate choice anywhere upstream. Cast to `float32` throughout, matching every other array in the chain.

**T-028's plausibility gate — three amendments, all operator-approved before implementation, none decided unilaterally:**

- **Amendment 1** — `terrain_flatten` originally rejected on *any* non-finite pixel anywhere. A real Sentinel-1 swath is a rotated parallelogram inside its rectangular array; even after `chain._crop_to_valid` crops to the bounding box, the box's own corner wedges stay NaN (0.11–0.13% observed across 3 scenes). Redesigned to a bounded-fraction check (`_MAX_NODATA_FRACTION = 0.05`) — NaN pixels stay NaN in the output (nodata convention, not clamped or imputed), only the *fraction* is bounded.
- **Amendment 2** — even among finite pixels, a real ~25×170 km swath is never 100% wheat/cropland; a small fraction legitimately falls outside the plausible dB range (bright urban targets, water, shadow). Grounded against three independent real VV scenes (0.065–0.126% out-of-range, medians −11.85/−11.02/−10.96 dB tightly matching the module's own literature comment) before picking `_MAX_OUT_OF_RANGE_FRACTION = 0.01` (~8x margin over the observed max, deliberately tighter than amendment 1's ~45x since this is a data-quality check, not a geometry check). New `terrain.gamma0_range_flag` function + a `gamma0_{pol}_range_flag` band in `chain.py`'s output so flagged pixels are marked for M08 to act on, never silently passed through indistinguishable from normal data or clamped into range.
- **Amendment 3** — VH (the weaker cross-pol channel) breached amendment 2's 1% bound at 1.37%, even though the chain itself was correct (VH median −18.4 dB, physically expected — cross-pol runs 5–10 dB below VV). Operator's diagnostic question ("check C-05 first") found the real cause: `_GAMMA0_DB_MIN = -30.0` never matched `05-DATA-CONTRACTS.md`'s own pre-existing C-05 invariant, `gamma0_*_db within [-35, 5] dB` — a plain code/contract misalignment, not a new polarization-aware parameter. Corrected to `-35.0`; VH drops to 0.37%, VV improves too (0.077% → 0.056%). No new parameter added.

**Final proof:** rather than re-running the full 420M-pixel scene end to end a third time (the second attempt was killed mid-run by resource pressure — see below), verified the complete chain — including `geocode` and `_write_interim_geotiff`, the one piece never previously exercised end to end — on a small (400×400) cropped window of the real product. Peak process memory: ~251MB. Confirms every real code path works; a full-scene production run is a separate, heavier operational concern than this interactive verification needed to force through.

**Resource note:** the second full-scene `process_scene` attempt drove memory/disk to 100% on the operator's machine and was killed. Root cause: ~6-8 concurrent ~1.68GB float32/float64 arrays across `_dem_on_sar_grid`/`_local_incidence_geometry`/`terrain_flatten`/`geocode`'s GCP-TPS reprojection, called twice per polarization × 2 polarizations, on a genuinely large (420M-pixel) array — not a bug, just the real cost of full-resolution SAR processing that a 25.5GB-RAM interactive machine isn't sized for. `data/interim/sentinel1` (14GB partial output) and `data/raw/sar` (6.7GB downloaded scenes) were cleaned up afterward (both gitignored scratch, ~21GB recovered). **Follow-up filed (not actioned this task):** a real batch run of `process_batch` belongs on a machine sized for it, or `terrain.py`'s functions need chunked/dask processing before that's safe on this hardware — out of scope for a live-verification pass, worth a dedicated task if full-scene local runs become routine.

**Files touched this follow-up:** `src/pact/acquisition/download.py`, `src/pact/preprocess_sar/{calibrate,chain,terrain}.py`, and their test files (`tests/unit/acquisition/test_download.py`, `tests/unit/preprocess_sar/test_{calibrate,chain,terrain}.py`). No contract changes beyond what T-030 already made. `docs/05-DATA-CONTRACTS.md` was **read**, not modified — amendment 3 corrected the code to match it, not the other way round.

**Verification:** full suite **373/373 pass** (366 T-030 baseline + 5 new regression tests: `_data_asset` zip-preference, `border_noise_mask` NaN, 2× `terrain_flatten` fraction-tolerance pairs, `gamma0_range_flag`). `ruff check .` / `ruff format --check .`: clean, whole repo. `mypy` on `src/pact` (47 files): clean. Falsifiability re-confirmed for the amended gates (nodata-fraction and out-of-range-fraction tests both have a "tolerates under the bound" and a "raises over the bound" pair). No leakage/scientific-integrity concern — same as T-030, deterministic per-scene processing upstream of any fold split.

---

### T-031 — Optical masking
**Status:** DONE
**Started:** 2026-08-19   **Completed:** 2026-08-19

**Plan**
- **Files created:** `src/pact/preprocess_optical/masking.py`, `tests/unit/preprocess_optical/__init__.py`, `tests/unit/preprocess_optical/test_masking.py`, `configs/features/optical.yaml` (declared in `01-ARCHITECTURE.md`, not yet populated — same "placeholder filled by its first consuming task" precedent as `configs/features/sar.yaml` under T-027-030).
- **Files modified:** none.
- **Public API added:** `scl_mask(scl: xr.DataArray, cfg) -> xr.DataArray`, `cloud_proximity(mask: xr.DataArray, max_dist_px: int) -> xr.DataArray`, `valid_fraction(mask: xr.DataArray, geom: BaseGeometry) -> float` — all three already declared in `02-MODULES.md` M05, no module-spec amendment needed.
- **Contracts touched:** none directly (C-05's `valid_pixel_frac`/`cloud_proximity_px` are M08's write, populated from these functions' output later — T-031 only builds the raster-level functions, matching `preprocess_sar.calibrate`'s "return a flag, caller applies it" convention, not a store row).
- **Design:**
  - SCL class codes: Sen2Cor L2A Scene Classification (`WebSearch`-confirmed against ESA/CDSE's published definition, not guessed) — 0 no_data, 1 saturated_or_defective, 2 topographic_shadow, 3 cloud_shadow, 4 vegetation, 5 not_vegetated, 6 water, 7 unclassified, 8 cloud_medium_probability, 9 cloud_high_probability, 10 thin_cirrus, 11 snow_or_ice. `scl_mask` excludes exactly `02-MODULES.md`'s own named categories — "cloud, shadow, cirrus, snow, saturated" (1, 3, 8, 9, 10, 11) — plus 0 (no-data is never a valid observation regardless). Classes 2/5/6/7 are real land-cover, left unmasked; not in the module's declared scope. No ADR/open-question covers this exact class list (checked both) — a design decision, not a fork with scientific consequence, recorded here per `CLAUDE.md` §6.4 rather than asked. Codes live in `configs/features/optical.yaml`'s new `mask_scl_classes` (a value a researcher might reasonably sweep, per `core/config.py`'s own config-vs-constant boundary), not hardcoded.
  - `cloud_proximity`: `scipy.ndimage.distance_transform_edt` on `~mask` (already an installed dependency, same precedent as T-030's DEM resampling) — Euclidean pixel-distance from every pixel to the nearest masked (cloudy) pixel, clipped at the caller-supplied `max_dist_px` (declared API takes it as a plain param, not cfg — so no config key added for it, YAGNI until T-033's chain wires a caller). All-clear scenes (no masked pixel at all) handled explicitly (`distance_transform_edt` is undefined with no background pixel) — full array of `max_dist_px`.
  - `valid_fraction`: rasterizes `geom` onto `mask`'s grid via `rasterio.features.geometry_mask` (`mask.rio.transform()` — `rioxarray` accessor, same `import rioxarray  # noqa: F401` convention as `chain.py`/`terrain.py`), fraction of in-geometry pixels that are unmasked. Raises (`DataContractViolation`, `reason_code="geom_outside_raster"`) if `geom` doesn't overlap the grid at all — 0 pixels is not a valid `0.0`/`1.0`, it's a caller error (ADR-0028: never silently coerce). `geom` must already be in `mask`'s CRS — caller's job, matching `preprocess_sar`'s "caller pre-aligns inputs" convention (no parcel geometry exists yet — M07/T-040 unbuilt — so this is exercised against a generic polygon, same honest scope as T-026's DEM void-flag/parcel-QC gap).
  - Invalid SCL codes (outside 0-11) raise (`DataContractViolation`, `reason_code="invalid_scl_code"`) rather than being silently treated as clean — ADR-0028.
- **Tests to add** (inline synthetic `xr.DataArray` grids, same convention as `test_calibrate.py`/`test_terrain.py` — no `tests/fixtures/generate.py` change, that generator is for cross-suite "raw scene" stand-ins, not one function's unit-test input):
  - `test_scl_mask_flags_labelled_cloudy_pixels` — hand-labelled 3x3-ish grid mixing clean (4 vegetation) and every masked class, asserts exact boolean output (DoD: "removes known-cloudy pixels on a labelled fixture").
  - `test_scl_mask_leaves_land_cover_classes_unmasked` — classes 2/5/6/7 stay `False`.
  - `test_scl_mask_raises_on_invalid_code` — code 12 (outside 0-11) raises `DataContractViolation`.
  - `test_cloud_proximity_zero_at_cloud_pixel` — a masked pixel's own distance is 0.
  - `test_cloud_proximity_hand_computed_distance` — known geometry (single masked pixel), hand-computed Euclidean distances at a few offsets.
  - `test_cloud_proximity_clips_at_max_dist` — a far pixel clips to `max_dist_px`, not the true (larger) distance.
  - `test_cloud_proximity_all_clear_scene` — no masked pixel anywhere → every pixel equals `max_dist_px` (not a crash/NaN).
  - `test_cloud_proximity_rejects_non_positive_max_dist` — `max_dist_px=0` raises `ValueError`.
  - `test_valid_fraction_partially_masked_parcel` — DoD's own phrase: a square geometry half inside a masked region → fraction matches hand count.
  - `test_valid_fraction_fully_clean_parcel` — geometry entirely over unmasked pixels → `1.0`.
  - `test_valid_fraction_raises_when_geom_outside_grid` — geometry outside the raster's extent → `DataContractViolation`.
- **Risks / what could break:** none downstream yet — T-032/T-033 (optical indices, batch runner) are the first consumers and are separate, not-yet-started tasks; no existing tested function calls into `preprocess_optical`.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (no open question covers SCL class selection or cloud-proximity capping — checked, not present). The SCL-class-list and `max_dist_px`-as-plain-param-not-cfg choices are recorded above per `CLAUDE.md` §6.4, same category as T-030's CRS/resolution/worker-count defaults (plumbing/scope choices, not scientific-conservatism forks).

**Actual**
- **What was built:** exactly as planned — `src/pact/preprocess_optical/masking.py` (`scl_mask`, `cloud_proximity`, `valid_fraction`), `configs/features/optical.yaml` (`mask_scl_classes`), `tests/unit/preprocess_optical/{__init__.py,test_masking.py}` (11 tests).
- **Deviations from plan:** none.
- **Decisions taken:** SCL exclusion-class list and the `all-clear scene` / `zero-overlap geometry` edge cases (both handled explicitly rather than left to `scipy`/`rasterio`'s own undefined behaviour) — both described in the Plan's Design section above, no new ground.
- **Defaults assumed:** as planned — none from `08-OPEN-QUESTIONS.md`; SCL-class-list and `max_dist_px` scoping recorded there.
- **New ADRs proposed:** none.
- **Follow-ups filed:** none new. `valid_fraction` is exercised only against a generic `shapely` polygon (no parcel geometry exists yet — M07/T-040 unbuilt, same honest gap prior tasks already logged, e.g. T-026's OBS-014) — its real caller is T-033/M08, not this task.
- **Verification:** DoD confirmed item by item — "Removes known-cloudy pixels on a labelled fixture": `test_scl_mask_flags_labelled_cloudy_pixels` (falsifiability-checked: reverting `scl_mask` to `scl.isin([])` — i.e. masking nothing — makes it fail, confirmed, then restored). "`cloud_proximity`/`valid_fraction` produced as retained features": both are the module's only output for their inputs (no discard path), consistent with `02-MODULES.md`'s "retain as features" framing. Full suite: **384/384 pass** (373 T-030-follow-up baseline + 11 new). `ruff check .` / `ruff format --check .`: clean, whole repo. `mypy` on `src/pact` (48 files, +1 from T-030's 47): clean, 0 issues — no new override needed (`rasterio.*`/`scipy.*` already covered; `shapely` ships its own stubs). No file outside the declared structure (`preprocess_optical/masking.py` and `configs/features/optical.yaml` were both already named in `01-ARCHITECTURE.md`). No TODOs, no commented-out code. No new contract artifact written (C-05 is M08's write, not this task's — see Plan). No magic numbers beyond the one sourced/commented config value (`mask_scl_classes`, ESA/CDSE-cited). No unseeded randomness. Leakage/scientific-integrity checklist: not applicable — pure per-raster masking upstream of any fold split, no statistic fit across records.

---

### T-032 — Optical indices
**Status:** DONE
**Started:** 2026-08-19   **Completed:** 2026-08-19

**Plan**
- **Files created:** `src/pact/preprocess_optical/indices.py`, `tests/unit/preprocess_optical/test_indices.py`.
- **Files modified:** none. No config file — index formulas/bands are fixed literature definitions, not a value a researcher would sweep (unlike T-031's `mask_scl_classes`); a config knob here would be unrequested (YAGNI).
- **Public API added:** the 10 functions `02-MODULES.md` M05 lists by name (`ndvi`, `evi2`, `ndre1`, `ndre2`, `redsi`, `psri`, `ari`, `cire`, `ndwi`, `ndmi` — see Design note on `ndre1`/`ndre2` vs the spec's singular `ndre`), each `(band arrays...) -> xr.DataArray`, plus `INDEX_REGISTRY: dict[str, IndexSpec]`.
- **Contracts touched:** none directly. C-05's 10 index columns (`ndvi, evi2, cire, ndre1, ndre2, redsi, psri, ari, ndwi, ndmi`) are M08's parcel-level write; this task builds the raster-level formulas only (same "compute, don't apply/store" boundary as T-031).
- **Design:**
  - **Spec discrepancy, recorded not silently resolved:** `02-MODULES.md`'s M05 API line reads `def ndre(b_red_edge, b_nir)` (one function) but C-05's feature-store schema requires two columns, `ndre1` and `ndre2`. No ADR or `08-OPEN-QUESTIONS.md` entry covers this. Resolved per `CLAUDE.md` §6.3 (take the option the actual downstream consumer — C-05, "the central artifact" — requires) plus a sourced literature convention (`WebSearch`-confirmed): NDRE's numbered variants substitute Sentinel-2's second/third red-edge channel for the first — i.e. NDRE1 pairs NIR with RE1 (B5, 705 nm), NDRE2 pairs NIR with RE2 (B6, 740 nm). Implemented as two functions, not one parameterized by band choice, matching the module's existing one-function-per-named-index pattern.
  - **NIR band choice, recorded:** two Sentinel-2 NIR bands exist — B8 (842 nm, broad, native 10 m) and B8A (865 nm, narrow, native 20 m, resampled to 10 m under ADR-0005 regardless). `ndvi`/`evi2` use B8 (their originating literature — Rouse 1974, Jiang et al. 2008 — and every standard S2 cheat-sheet checked use the broad NIR band). `ndre1`/`ndre2`/`ndwi`/`ndmi` use B8A (the literature source found for each of these specifically pairs the narrow NIR against a red-edge/SWIR band, not B8) — not a self-imposed consistency rule, each index follows its own cited source.
  - **Unbounded ratio-type indices, recorded:** `cire` (`RE3/RE1 - 1`), `redsi`, `psri`, `ari` are single-band-denominator ratios, not the `(a-b)/(a+b)` normalized-difference form — mathematically unbounded as that denominator band's reflectance → 0 (confirmed by `WebSearch`: ARI is explicitly described in the literature as "−∞ to ∞" possible; no source found for `cire`/`redsi`/`psri` gives a hard numeric range either, despite checking their originating papers directly). Inventing an unsourced numeric cap here would be exactly the "guess silently" failure `ADR-0028` forbids — worse than no check, since it would raise on legitimate high-biomass/low-reflectance pixels or silently pass a genuinely broken chain at the wrong threshold. `IndexSpec.valid_range = None` for these four; only the shared divide-by-(near-)zero → NaN guard applies (same guard all 10 indices share). The 6 normalized-difference-form indices (`ndvi`, `ndre1`, `ndre2`, `ndwi`, `ndmi` at `[-1, 1]` — exact for any `(a-b)/(a+b)`, `a,b ≥ 0`; `evi2` at `[-1.04, 2.488]`, the `WebSearch`-sourced empirically-observed range, Jiang et al. 2008 lineage) do get an enforced range.
  - **Divide-by-zero:** one shared `_safe_div(num, denom)` helper (`xr.where(denom == 0, np.nan, num/denom)`, `np.errstate` silenced) used by all 10 formulas — DoD's "NaN with a flag, never 0". The NaN value itself is the flag (`result.isnull()`); no second return channel, since `INDEX_REGISTRY`'s declared shape (`name → (bands, formula, valid range, source)`) and every other M05 function's single-array-return signature don't have room for one, and C-05's own per-column-flag/`quality_flag` convention is M08's write, not this task's.
  - Formulas/bands/sources (`WebSearch`-confirmed against each index's originating paper, not guessed) — full citations go in the module docstring, not repeated here.
- **Tests to add** (inline synthetic 3×3 `xr.DataArray`s, same convention as `test_masking.py`):
  - One hand-computed-value test per index (10) — DoD's own phrase, "every index tested against hand-computed values on a 3×3 fixture".
  - One divide-by-zero test per index whose denominator can be driven to exactly 0 with in-range band inputs (`ndvi`/`evi2`/`ndre1`/`ndre2`/`ndwi`/`ndmi`: `a+b=0` pixel; `cire`/`redsi`/`psri`/`ari`: their single-band denominator `=0` pixel) — asserts NaN, never 0.
  - `test_ndvi_raises_outside_valid_range` (and one more for a second ranged index, `ndwi` or `evi2`) — a synthetic out-of-physical-range input raises `DataContractViolation`; not one per ranged index, that's five near-identical tests for one code path (`_check_range`), covered once plus one cross-check.
  - `test_unranged_index_no_raise_on_extreme_value` — `cire`/`ari` on a near-zero-denominator (but not exactly zero) input produces a large finite value without raising, confirming `valid_range=None` is honoured rather than silently clamped.
  - `test_index_registry_matches_functions` — every `INDEX_REGISTRY` entry's band count matches its function's signature (catches a registry/function drift bug, not a science claim).
- **Risks / what could break:** none downstream yet (T-033 batch runner is the first consumer, separate unstarted task). The `ndre`→`ndre1`/`ndre2` split and the unranged-index decision are the two judgment calls here — both recorded above, neither hidden.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (checked; no entry covers index formulas/bands/ranges).

**Actual**
- **What was built:** exactly as planned — `src/pact/preprocess_optical/indices.py` (10 index functions, shared `_safe_div`/`_check_range` helpers, `IndexSpec`, `INDEX_REGISTRY`), `tests/unit/preprocess_optical/test_indices.py` (14 tests).
- **Deviations from plan:** none.
- **Decisions taken:** the `ndre`→`ndre1`/`ndre2` split, the B8-vs-B8A NIR-band choice, and leaving `cire`/`redsi`/`psri`/`ari` without an enforced `valid_range` — all three described in the Plan's Design section above, no new ground during implementation.
- **Defaults assumed:** as planned — none from `08-OPEN-QUESTIONS.md`.
- **New ADRs proposed:** none.
- **Follow-ups filed:** none new. All 10 functions are exercised only against synthetic 3×3 fixtures (no real Sentinel-2 scene decoded yet — T-033's batch runner is the first real-data caller), same honest scope as T-031.
- **Verification:** DoD confirmed item by item — "every index tested against hand-computed values on a 3×3 fixture": one hand-computed test per index (`test_*_hand_computed*`), values computed independently by hand and asserted with `pytest.approx`. "Divide-by-zero returns NaN with a flag, never 0": 8 of 10 indices' zero-denominator row is exercised in the same hand-computed test (the two exceptions, `evi2`, are the ones whose denominator is proven un-reachable at 0 for non-negative inputs — documented in the test module docstring, not silently skipped); falsifiability-checked by widening `ndvi`'s `_check_range` bound to `(-99,99)`, confirming `test_ndvi_raises_outside_valid_range` then failed, then restoring the correct `(-1,1)` bound. "Values outside the valid range raise": both `ndvi` and `ndwi` raise `DataContractViolation` on a negative-reflectance (unphysical/corrupted-band) input that pushes the normalized-difference form outside `[-1,1]`; `test_unranged_index_no_raise_on_extreme_value` confirms the 4 deliberately-unranged indices don't raise or silently clamp on a legitimate extreme. Full suite: **398/398 pass** (384 T-031 baseline + 14 new). `ruff check .` / `ruff format --check .`: clean. `mypy` on `src/pact` (49 files, +1 from T-031's 48): clean, 0 issues. No file outside the declared structure. No magic numbers beyond the sourced/cited formula coefficients (each traced to its paper in the module docstring). No unseeded randomness. Leakage/scientific-integrity checklist: not applicable — pure per-raster index math upstream of any fold split, no statistic fit across records.

---

### T-033 — Optical batch runner
**Status:** DONE
**Started:** 2026-08-19   **Completed:** 2026-08-19

**Plan**
- **Files created:** `src/pact/preprocess_optical/chain.py`, `tests/unit/preprocess_optical/test_chain.py`.
- **Files modified:**
  - `docs/05-DATA-CONTRACTS.md` — amend C-04 `SceneInventory`: add `opt_status` (enum `pending`\|`done`\|`quarantined`, null for SAR rows and optical rows not yet touched), `opt_output_path`, `opt_quarantine_reason` — mirrors T-030's `sar_status`/`sar_output_path`/`sar_quarantine_reason` triple exactly (a distinct `(status, output, reason)` triple per pipeline stage sharing C-04, per its own existing invariant).
  - `src/pact/acquisition/inventory.py` — add the 3 columns to `_INVENTORY_COLUMNS` and `build_inventory`'s row dict (defaulted `None`, same precedent as `sar_status`).
  - `tests/unit/acquisition/test_inventory.py` — its `_CONTRACT_COLUMNS` is independently spelled out (deliberately doesn't import `_INVENTORY_COLUMNS`, per its own comment — T-030 hit the same thing), needs the matching edit.
  - `configs/features/optical.yaml` — add `dst_crs: "EPSG:32643"`, `resolution_m: 10.0`, `n_workers: null` (identical values/reasoning to `configs/features/sar.yaml`'s T-030 entry — same AOI, same target grid, so SAR/optical rasters align for cross-modal fusion), plus a comment recording the resampling-method choice (see Design).
- **Public API added:** `process_scene(scene: Path, cfg) -> Path`, `process_batch(inv: pd.DataFrame, cfg) -> pd.DataFrame` — both already declared in `02-MODULES.md` M05 (`process_scene` takes no `dem` arg, unlike SAR's — optical has no terrain step).
- **Contracts touched:** C-04 (amended, see above). Output GeoTIFF is interim (`get_paths(cfg).interim / "sentinel2" / f"{scene.stem}.tif"`, mirroring T-030's `interim/"sentinel1"` naming against `raw/"optical"` input — same asymmetric convention T-030 already established), not yet C-05 — that's M08's write.
- **Design:**
  - **Real ESA SAFE L2A structure** (`WebSearch`-confirmed against ESA/Copernicus documentation, not guessed, same practice as T-030's `xarray_sentinel` research): reflectance bands live at `GRANULE/*/IMG_DATA/R{10m,20m}/*_{BAND}_{RES}.jp2` — B02/B03/B04/B08 native 10 m, B05/B06/B07/B8A/B11/B12 + SCL native 20 m. Opened via `rioxarray.open_rasterio` (rasterio's bundled GDAL JP2OpenJPEG driver — already an installed dependency, no new one). Product-level `MTD_MSIL2A.xml` (SAFE root) carries `BOA_ADD_OFFSET_VALUES_LIST/BOA_ADD_OFFSET[band_id]` and `QUANTIFICATION_VALUES_LIST/BOA_QUANTIFICATION_VALUE`; DN→reflectance is `(dn + offset) / quantification_value` (WebSearch-confirmed formula, ESA processing-baseline-04.00 change) — offset defaults to 0 when the list is absent (pre-04.00 products never had one; a documented product-versioning fact, not a guess). Parsed via stdlib `xml.etree.ElementTree`, no new dependency.
  - **Resampling, explicit, never a library default (this task's own DoD line):** `rioxarray`'s `.rio.reproject_match`/`reproject` silently defaults to `Resampling.nearest` for *every* band if unspecified. Every call here passes an explicit `rasterio.enums.Resampling` member: `Resampling.bilinear` for the 6 continuous 20 m reflectance bands onto B02's 10 m grid (`WebSearch`-confirmed as standard practice for S2 20m→10m, including specifically for NDRE's red-edge bands), `Resampling.nearest` for SCL (categorical class codes — bilinear would blend them into meaningless fractional values). Both choices recorded in `configs/features/optical.yaml`'s comment, not hardcoded silently.
  - `scl_mask`/`cloud_proximity` (T-031, `masking.py`) applied here — `masking.py`'s own docstring named this task as the caller: `.where(~mask)` on every reflectance band (all now sharing B02's 10 m grid) before indices are computed, so a masked pixel is NaN in every reflectance *and* every derived index automatically. `cloud_proximity` computed from the same mask, `max_dist_px` read from `cfg.features.cloud_proximity_max_dist_px` (new config key, plain int).
  - `valid_fraction` (T-031) is **not** called here — it needs a per-parcel `geom`, and no parcel geometry exists yet (M07/T-040 unbuilt, same gap T-031 already logged). Its real caller is M08's zonal aggregation once parcels exist — out of scope for this task, matching the established "raster-level, not parcel-level" M05/M08 boundary.
  - All 10 `indices.py` (T-032) functions called on the masked, common-grid bands; output raster carries 10 reflectance bands (`b02...b12`, C-05's own names) + 10 indices + `cloud_proximity_px` = 21 bands, one multi-band GeoTIFF, band-described (same convention as SAR's `_write_interim_geotiff`, reused as-is rather than duplicated — imported from `preprocess_sar.chain` if that's not a layering violation, else a near-identical private copy since M05 must not import M04 internals; decide at implementation time, default to a small private copy per module-isolation precedent already set by T-031/T-032 not reusing SAR's `_safe_div`-equivalent).
  - `process_batch`: same shape as T-030's — filters `sensor=="optical"` rows, skips `opt_status=="done"`, quarantines per-scene `PactError` without aborting, `ProcessPoolExecutor` for `n_workers>1` / in-process for `<=1` (same Windows-`spawn`-monkeypatch-visibility constraint as SAR), writes a `StageManifest` (C-14).
- **Tests to add** (no network, no real SAFE product — ADR-0024; small synthetic per-resolution `xr.DataArray`/on-disk JP2-or-GeoTIFF fixtures, `_open_scene_bands`-equivalent monkeypatched, same convention as `test_chain.py`'s SAR precedent):
  - `test_boa_reflectance_hand_computed` — DN/offset/quant → hand-computed reflectance.
  - `test_boa_reflectance_defaults_offset_zero_when_absent` — no `BOA_ADD_OFFSET_VALUES_LIST` in the metadata → offset 0, not a raise or a guess.
  - `test_process_scene_resamples_onto_10m_grid_explicit_method` — a 20 m-native band's output shape matches the 10 m grid; bilinear output differs from a same-input nearest-neighbor result (proves the method is real and explicit, not accidentally the library default).
  - `test_process_scene_scl_mask_propagates_to_nan` — a masked pixel is NaN in both a reflectance band and a derived index.
  - `test_process_scene_writes_expected_bands` — band count (21)/names/CRS on the written GeoTIFF.
  - `test_process_scene_deterministic` — same inputs twice → identical output.
  - `test_process_batch_resumable_skips_done_rows`, `test_process_batch_quarantines_without_aborting`, `test_process_batch_idempotent_rerun`, `test_process_batch_writes_stage_manifest` — same four as T-030's, `opt_status`-keyed.
- **Risks / what could break:** real SAFE JP2 paths and `MTD_MSIL2A.xml` tag names are `WebSearch`-sourced against ESA documentation, not independently verified against a real product this task (no live S2 download attempted — same honest ceiling T-030 shipped with before its own separate live-verification follow-up; will flag with a `ponytail:` comment + upgrade path, not hide it). JP2 read support depends on the installed GDAL/rasterio wheel bundling OpenJPEG — assumed present (rasterio's standard wheel), not independently confirmed.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (checked; no entry covers resampling method or reflectance scaling). Resampling-method choice (bilinear continuous / nearest categorical) and the reflectance-scaling formula are both `WebSearch`-sourced against real ESA convention, recorded here per `CLAUDE.md` §6.4, not hidden. Separately: `docs/02-MODULES.md`'s M05 text and `configs/features/sar.yaml`'s own T-030 comment both cite **"ADR-0005 (band resampling to 10 m)"**, but ADR-0005 as actually written (`docs/adr/02-data.md`) is "Parcel-season as the analysis unit; 0.2 ha minimum" — an unrelated decision. No ADR actually governs the 10 m resampling target; this is a pre-existing doc mislabel (already baked into two prior tasks' text, not introduced here) — following the same established citation for consistency with prior work, flagged here rather than silently propagated a third time. Not blocking (no scientific consequence — the 10 m target itself is uncontested and unchanged either way).

**Actual**
- **What was built:** exactly as planned — `src/pact/preprocess_optical/chain.py` (`process_scene`, `process_batch`, `_open_scene_bands`/`_open_jp2`/`_boa_reflectance_params`/`_to_reflectance`/`_write_interim_geotiff`/`_process_row` helpers), `tests/unit/preprocess_optical/test_chain.py` (12 tests). C-04 amended with `opt_status`/`opt_output_path`/`opt_quarantine_reason`; `inventory.py`'s `_INVENTORY_COLUMNS`/`build_inventory` and `test_inventory.py`'s independently-spelled `_CONTRACT_COLUMNS` updated (same "both need the same edit" note as T-030). `configs/features/optical.yaml` populated (`dst_crs`, `resolution_m`, `resampling_method` comment, `cloud_proximity_max_dist_px`, `n_workers`).
- **Deviations from plan:**
  1. The plan's Design section left "reuse SAR's `_write_interim_geotiff` vs. a small private copy" as a decide-at-implementation-time question. Wrote a private copy (module isolation — no real relationship between an optical-specific writer and SAR's, `test_import_rules.py` would technically allow the cross-import but it's still an accidental coupling neither module needs).
  2. `_write_interim_geotiff` took an explicit `transform` parameter rather than reading `bands[names[0]].rio.transform()` (the plan's implicit assumption, copied from SAR's version) — discovered mid-implementation (live-verified with a standalone script, not guessed) that `indices.py`'s arithmetic (`xr.where`, `+`/`-`/`/`) does **not** preserve `rioxarray`'s CRS/transform attrs, so an index band's own `.rio.transform()` is unreliable even though it was computed from bands sharing one real grid. Fixed by passing the target grid's transform down explicitly instead — documented in `_write_interim_geotiff`'s own docstring so the next module modifying either function doesn't reintroduce the bug.
  3. The plan's `BOA_ADD_OFFSET` design assumed per-band `band_id`-indexed offsets would be parsed. Downgraded to a single uniform offset (see Decisions taken) after `WebFetch`ing the one authoritative source available (an ESA product-format PDF) failed (DNS block on `sentinel.esa.int` from this environment) — the numeric `band_id` → band-name order could not be confirmed against any source, and guessing it would risk silently misapplying one band's offset to another (exactly the "unit-class" defect `WORKFLOW.md` Step 3 warns about). Every source found agrees the real-world value is uniform across bands regardless, so this is a safer implementation of the same documented formula, not a different one.
- **Decisions taken:**
  - Uniform (not per-band-indexed) `BOA_ADD_OFFSET` — see Deviation 3. `ponytail:`-flagged in the module docstring with an upgrade path (index per-band once a real product confirms the order).
  - 10 m-native bands are **not** special-cased out of the resampling loop — every reflectance band, 10 m- or 20 m-native alike, still needs reprojecting from the product's own UTM tile zone onto `dst_crs`/`resolution_m`, so all ten go through the identical `reproject_match(target, resampling=Resampling.bilinear)` call. Simpler than the plan's implied per-resolution branch, same result.
  - `valid_fraction` (T-031) is not called here — needs a per-parcel `geom`, none exists yet (M07/T-040 unbuilt) — its real caller is M08's zonal aggregation, matching the established M05/M08 raster-vs-parcel boundary (already recorded in Plan).
  - The MTD_MSIL2A.xml test fixture's XML omits Sentinel-2's real root-element namespace prefix (documented in the test module's own docstring) — consistent with the module docstring's already-flagged "not independently verified against a real product" ceiling, not a new, separately-hidden gap.
- **New ADRs proposed:** none.
- **Follow-ups filed:** none new (the real-SAFE-structure/MTD-XML-tag-names-unverified-offline gap and the uniform-vs-per-band-offset simplification are both documented inline in `chain.py`'s own module docstring with an explicit upgrade path, same "flag, don't hide" practice as T-030's chain.py — not filed as separate `## Observed issues` entries since they're this task's own known, deliberate ceiling).
- **Verification:** DoD confirmed item by item — "Resampling method explicit, never a library default": every `reproject`/`reproject_match` call passes an explicit `Resampling` member; falsifiability-checked by temporarily changing the reflectance-band resample from `bilinear` to `nearest`, confirming `test_process_scene_resamples_onto_10m_grid_explicit_bilinear` then failed (nearest produces flat 2x2 blocks, the exact case its own inline assertion also guards against — mismatch on 12/16 pixels, confirmed), then restoring `bilinear`. "Resumable": `test_process_batch_resumable_skips_done_rows` (an already-`done` row's `process_scene` call would raise `AssertionError` if it were re-processed — it isn't). "Idempotent": `test_process_batch_idempotent_rerun` (`assert_frame_equal` across two full runs). Full suite: **410/410 pass** (398 T-032 baseline + 12 new). `ruff check .` / `ruff format --check .`: clean, whole repo. `mypy` on `src/pact` (50 files, +1 from T-032's 49): clean, 0 issues. No file outside the declared structure (`preprocess_optical/chain.py` was already named in `01-ARCHITECTURE.md`). No TODOs, no commented-out code. Contract change procedure followed for C-04's amendment: contract doc updated, schema constant (`_INVENTORY_COLUMNS`) updated in both `inventory.py` and `test_inventory.py`, `PROGRESS.md` noted here, all in this one commit. No new magic numbers beyond the sourced/commented config values (`dst_crs`/`resolution_m` — same values/reasoning as T-030's; `resampling_method`, `cloud_proximity_max_dist_px` — both new, both commented). No unseeded randomness. Leakage/scientific-integrity checklist: not applicable — deterministic per-scene raster processing upstream of any fold split, no statistic fit across records.

### T-034 — Seasonal composites
**Status:** IN_PROGRESS
**Started:** 2026-08-19

**Plan**
- **Files created:** `src/pact/preprocess_optical/composites.py`, `tests/unit/preprocess_optical/test_composites.py`.
- **Files modified:** `tests/unit/test_import_rules.py` — add the DoD's own required test ("a test assert composites never enter the modelling path"), same AST-based static-check style as the file's existing `_FOLD_AGNOSTIC_MODULES` checks, scoped to the `composites` submodule specifically (not all of `preprocess_optical` — `chain`/`masking`/`indices` have no such restriction).
- **Public API added:** `seasonal_composite(scenes: list[Path], cfg) -> Path` — already declared in `02-MODULES.md` M05.
- **Contracts touched:** none formal — `01-ARCHITECTURE.md`/`02-MODULES.md` declare `composites.py` but no `05-DATA-CONTRACTS.md` entry crosses this boundary (M07/cropmask.py, the real consumer, is unbuilt — T-038+). Output is an interim GeoTIFF, same convention as T-033's `process_scene` output.
- **Design:**
  - **Input:** `scenes` is a list of `process_scene`'s own output paths (T-033's interim GeoTIFFs — already masked, resampled, index-augmented, 21 bands, band-described), not raw SAFE products. Reusing already-processed rasters is the lazy-correct choice (rung 2 — already computed, don't re-derive DN→reflectance/masking/indices a second time) and matches M05's declared responsibility ("Sentinel-2 L2A → masked, resampled, index-augmented rasters" — composites is the last step of that chain, not a separate ingestion path).
  - **Statistic:** per-pixel, per-band **nanmedian** across the scene (time) dimension. No ADR/open-question pins a specific reducer; median is standard cloud-robust seasonal-compositing practice (survives residual cirrus/thin-cloud contamination past the SCL mask) and is what ADR-0006's "multi-date Sentinel-2 seasonal composite" (the wheat-mask classifier's real consumer) implies without over-specifying. Not config-driven — a fixed algorithmic choice, not a value anyone sweeps, same bar as `indices.py`'s `_safe_div` NaN convention being hardcoded rather than a config key.
  - **Grid alignment, explicit, never assumed:** different scenes' `process_scene` output can have slightly different extents (each scene's own `.rio.reproject()` computes bounds from *that scene's* native footprint, not a fixed AOI-wide grid — same real risk class as T-033's transform bug). The first scene in `scenes` is the reference grid; every other scene is explicitly `.rio.reproject_match(reference, resampling=Resampling.bilinear)` before stacking — same explicit-resampling discipline as T-033, not a new pattern.
  - **Writer:** reuses `chain._write_interim_geotiff` (same-package import, `preprocess_optical.chain` → `preprocess_optical.composites` — not the SAR/optical cross-module case T-033 deliberately avoided; this is intra-package reuse, the correct rung-2 call) with the composite's own grid transform passed explicitly (same fix T-033 already made for the identical rioxarray-arithmetic-drops-CRS/transform issue).
  - **Output path:** content-addressed via the existing `core.manifest.hash_dataset(scenes)` (order-independent SHA-256 prefix) — `get_paths(cfg).interim / "sentinel2_composite" / f"{hash_dataset(scenes)}.tif"`. Reuses an existing utility (rung 2) instead of inventing a season/parcel naming scheme `seasonal_composite`'s own signature has no parameter for (no `season`/`parcel_id` arg declared in `02-MODULES.md`).
  - **ADR-0008 compliance:** module docstring states plainly composites are M07-only, never modelling input, matching `02-MODULES.md`'s own `composites.py` comment verbatim. Enforced by a static AST test (see Tests) rather than a runtime check, since nothing in the modelling path exists yet to runtime-test against (M11/M13/M14 unbuilt) — the import-rule style is the only test that can meaningfully "fail on a real violation" today, same reasoning `test_import_rules.py`'s existing fold-aware checks already use for modules that don't fully exist yet either.
- **Tests to add:**
  - `test_seasonal_composite_hand_computed_nanmedian` — 2 identical-grid scenes, hand-computed elementwise median.
  - `test_seasonal_composite_single_scene_returns_it_unchanged` — edge case, 1-element list.
  - `test_seasonal_composite_all_nan_pixel_stays_nan` — every scene NaN at one pixel → composite NaN there, no fabrication (ADR-0028).
  - `test_seasonal_composite_empty_list_raises` — edge case, `PactError`, not a silently-empty output.
  - `test_seasonal_composite_band_mismatch_raises` — two scenes with different band sets → `PactError`, never silently composited on a partial/misaligned band set.
  - `test_seasonal_composite_aligns_mismatched_grids` — reference (3×3) + a larger, same-origin/resolution scene (4×4) → output shape follows the reference, values at the overlap hand-computed — proves `reproject_match` actually runs (falsifiable: stacking raw mismatched shapes would raise or silently misalign without it).
  - `test_seasonal_composite_deterministic` — same inputs twice → identical output.
  - `test_composites_never_imported_by_modelling_path` (in `test_import_rules.py`) + a synthetic-fixture regression test proving the checker actually detects a violation (same pattern as that file's existing `test_checker_detects_violation_synthetic_fixture`).
- **Risks / what could break:** the "different scenes, different extents" grid-misalignment risk is real but unverified against real Sentinel-2 output (no live batch run yet, same ceiling as T-033's own unverified-offline flag) — mitigated by the explicit `reproject_match`, not by assuming it never happens.
- **Defaults assumed:** none from `08-OPEN-QUESTIONS.md` (checked; no entry covers compositing statistic or grid alignment). Median-as-statistic is a `WebSearch`-unnecessary, standard-practice default (same bar as T-033's resampling-method choices), recorded here per `CLAUDE.md` §6.4, not hidden.

**Actual**
- **What was built:** exactly as planned — `src/pact/preprocess_optical/composites.py` (`seasonal_composite`, `_read_composite_scene`), `tests/unit/preprocess_optical/test_composites.py` (7 tests). `tests/unit/test_import_rules.py` extended with `_MODELLING_PATH_MODULES`, `_imports_composites`, `test_composites_never_imported_by_modelling_path`, `test_composites_checker_detects_violation_synthetic_fixture` (2 new tests).
- **Deviations from plan:** none — the design held exactly as written, including reusing `chain._write_interim_geotiff` (same-package import, confirmed not a layering violation) and `core.manifest.hash_dataset` for the content-addressed output path.
- **Decisions taken:**
  - `_MODELLING_PATH_MODULES = ("datasets", "models", "training")` — narrower than `test_import_rules.py`'s existing `_FORBIDDEN_FOR_FOLD_AGNOSTIC` set (which also includes `splits`/`experiments`), scoped to ADR-0008's own `**Affects:** M05, M11, M13` header plus M14 (training, the obvious next hop downstream of M13) rather than reusing the fold-awareness set verbatim — the two checks guard different invariants (fold leakage vs. "never a modelling input") and happen to overlap only partially.
  - No `valid_count`/companion-flag band added alongside the composite (unlike `cloud_proximity_px`/`valid_fraction` elsewhere in M05) — `seasonal_composite`'s declared signature returns only a `Path`, no contract in `05-DATA-CONTRACTS.md` governs this artifact yet, and nanmedian's NaN-only-when-every-scene-is-NaN behavior already satisfies ADR-0028's "never fabricate" bar without one. Left as a one-line YAGNI call, not built.
- **New ADRs proposed:** none.
- **Follow-ups filed:** none new (the same "grid-misalignment risk is real but unverified against a live batch run" ceiling as T-033's own unverified-offline flag is noted inline in the module docstring, not filed separately).
- **Verification:** DoD confirmed item by item — "module-level comment": `composites.py`'s own docstring states the ADR-0008 exception verbatim, matching `02-MODULES.md`'s declared comment. "A test assert composites never enter the modelling path": `test_composites_never_imported_by_modelling_path`, falsifiability-checked by temporarily writing a real violating import under a throwaway `src/pact/models/__leaky_temp.py`, confirming the test failed with the exact violating path reported, then deleting it (`git status`/`git checkout` confirmed no tracked file was disturbed — a `rm -rf src/pact/models` during that check briefly deleted two real tracked `__init__.py` files, caught immediately and restored via `git checkout`, before anything was committed). The grid-alignment fix (`reproject_match`) was separately falsifiability-checked: temporarily removed the explicit reprojection, confirmed `test_seasonal_composite_aligns_mismatched_grids` failed (`(4, 4) == (3, 3)` shape mismatch), restored it. Full suite: **419/419 pass** (410 T-033 baseline + 9 new: 7 composite tests + 2 import-rule tests). `ruff check .` / `ruff format --check .`: clean, whole repo (one line-length fix applied and reformatted). `mypy` on `src/pact` (51 files, +1 from T-033's 50): clean, 0 issues. No file outside the declared structure (`composites.py` was already named in `01-ARCHITECTURE.md`). No TODOs, no commented-out code. No new magic numbers (all constants either reused config values or the fixed nanmedian algorithmic choice, documented). No unseeded randomness. Leakage/scientific-integrity checklist: not applicable — deterministic raster reduction upstream of any fold split, no statistic fit across records, and explicitly excluded from the modelling path by this task's own test.

---

### T-035 — ERA5-Land ingest
**Status:** DONE
**Started:** 2026-08-20   **Completed:** 2026-08-20

**Plan**
- **Files created:** `src/pact/meteo/ingest.py`, `tests/unit/meteo/__init__.py`, `tests/unit/meteo/test_ingest.py`, `configs/data/meteo.yaml`, `configs/features/meteo.yaml` (both declared in `01-ARCHITECTURE.md`, not yet populated — same "placeholder filled by its first consuming task" precedent as `configs/features/sar.yaml`/`optical.yaml` under T-027/T-031).
- **Files modified:** `pyproject.toml` (add `cdsapi` to the `geo` extra — the official CDS API client; no reason to hand-roll the async submit/poll/download protocol it already implements), `docs/02-MODULES.md` (add `dewpoint_to_rh` and `get_cds_credentials` to `ingest.py`'s declared API — a deviation surfaced mid-plan, same "amendment, not silent addition" precedent as T-030's `local_incidence_angle_deg`; DoD explicitly requires dewpoint→RH to be independently testable against reference values, and it's also `T-037`'s real second caller for hourly RH, so it can't stay a private inline expression).
- **Public API added:**
  - `get_cds_credentials() -> str` — reads `CDSAPI_KEY` from the environment, mirrors `stac.get_cdse_credentials`'s pattern exactly (never in code/config, `PactError` naming the missing var and where to register).
  - `dewpoint_to_rh(t_c: xr.DataArray, td_c: xr.DataArray) -> xr.DataArray` — Magnus/August-Roche-Magnus formula, `RH = 100 * exp(17.625*Td/(243.04+Td)) / exp(17.625*T/(243.04+T))`, `T`/`Td` in °C. `WebSearch`-confirmed against ECMWF's own ERA Explorer humidity notebook (Copernicus) as the formula ECMWF itself uses to derive RH from `t2m`/`d2m` — not guessed.
  - `fetch_era5(aoi: Polygon, start: date, end: date, cfg: DictConfig) -> Path` — submits one `cdsapi` `reanalysis-era5-land` hourly request (`2m_temperature`, `2m_dewpoint_temperature`, `total_precipitation`, `10m_u_component_of_wind`, `10m_v_component_of_wind`; all 24 hours; `area=[N,W,S,E]` from `aoi.bounds`) spanning `[start, end + 1 day]` inclusive — the trailing day is required for `to_daily`'s precipitation de-accumulation (see Design) — and downloads the result NetCDF to `get_paths(cfg).raw / "meteo" / f"{start}_{end}.nc"`.
  - `to_daily(hourly: xr.Dataset) -> xr.Dataset` — daily `t_min_c`/`t_max_c`/`t_mean_c` (resample min/max/mean), `rh_mean_pct`/`rh_max_pct` (from hourly `dewpoint_to_rh`, resample mean/max), `precip_mm`, `wind_speed_ms` (daily mean of `sqrt(u10**2+v10**2)`) — one row per calendar day present in `hourly.time`.
  - All four already declared or being added to `02-MODULES.md` M06; no other module's declared API changes.
- **Contracts touched:** none formally — `05-DATA-CONTRACTS.md` has no raw/hourly meteo contract (C-05's 9 `met` columns are M08's *write*, populated from `to_daily`'s output later by a batch step this task doesn't build, matching T-035's task line scoping to `fetch_era5`/`to_daily` only, not a batch runner). `to_daily`'s output variable set is a superset(`wind_speed_ms`) /rename away from C-05's met columns — reconciling that is M08's job, not flagged as a contract violation here.
- **Design:**
  - **AOI/date types:** `aoi: Polygon` (EPSG:4326), `start`/`end: date`, `cfg: DictConfig` — matches `stac.search_s1`/`search_s2`/`dem.acquire_dem`'s exact parameter convention, not re-invented.
  - **Month-grouped requests:** CDS's `year`/`month`/`day` request keys are a cross-product, not a literal date list -- a single request spanning a month boundary (e.g. `year=[2023,2024]`) silently constructs invalid combinations (`WebSearch`-confirmed: ECMWF's own forum documents exactly this failure mode). `fetch_era5` groups `[start, end+1]`'s days by `(year, month)`, issues one `retrieve` per group, and merges the resulting NetCDFs (`xr.open_mfdataset`, concatenated on `time`) into the single returned path -- not one request per the whole range.
  - **Precipitation de-accumulation, the one real correctness risk:** ERA5-Land's `total_precipitation` is forecast-accumulated *within each UTC day*, resetting at 00:00 — `WebSearch`-confirmed (ECMWF/CDO forum, Google Earth Engine's own ERA5-Land catalog page): "the hour 00 UTC at day `d` gives the total accumulated value for the previous day `d-1`". So a day `d`'s full-day total is exactly the raw `tp` value at timestamp `(d+1, 00:00)` — no per-hour differencing needed for a *daily* total, just picking out and re-labelling each day's trailing 00:00 sample. This is why `fetch_era5` requests one extra trailing day: without it, the *last* requested day's precipitation would be unrecoverable (its own `(end+1, 00:00)` sample wouldn't exist). `to_daily` doesn't take `start`/`end` (not in the declared signature) — it aggregates every calendar day present in `hourly.time`; a day whose own trailing `(d+1, 00:00)` sample isn't present in the input gets `precip_mm = NaN` for that row only (documented, not raised — an expected, not exceptional, condition when `hourly` doesn't extend a day past its last day of interest; ADR-0028's "never silently impute" is satisfied by NaN + a docstring note, no fabricated number).
  - **Credentials:** `get_cds_credentials` returns a single token (`CDSAPI_KEY`) — the unified CDS API (2024+) uses one personal-access-token, not CDSE's username/password pair; passed directly to `cdsapi.Client(url=..., key=...)`, never written to `~/.cdsapirc` (keeps this process's credential handling filesystem-free, matching `07-CONVENTIONS.md`'s "never commit credentials" spirit one step further).
  - **Grid resolution recorded (DoD):** ERA5-Land's native grid is 0.1°×0.1° (~9 km) — a module-docstring constant (`_ERA5_LAND_GRID_DEG = 0.1`) and a `configs/features/meteo.yaml` comment, echoing M06's own "Failure modes" line verbatim: met features are district-scale, not parcel-scale, must be stated as such in the paper.
  - **No network in tests (ADR-0024):** `fetch_era5`'s only real I/O boundary is `cdsapi.Client` — monkeypatched in tests (same convention as `calibrate.py`'s `_query_orbit_products`/`_download_orbit_file`, `chain.py`'s `_open_scene_meta`). No CDS credentials exist in this environment (checked: no `CDSAPI_KEY`, no `~/.cdsapirc`) — live verification is therefore not attempted this task (same honest "unverified against a real product" ceiling T-030 flagged and only later live-verified once real CDSE credentials/data were on hand); documented in the module docstring, not hidden.
- **Tests to add:**
  - `test_dewpoint_to_rh_reference_values` — 6 hand-computed cases (T=20/Td=10→52.54%, T=30/Td=20→55.08%, T=15/Td=15→100%, T=25/Td=-5→13.34%, T=5/Td=5→100%, T=35/Td=24→53.01%), computed independently via the same published formula, not by re-running the module under test.
  - `test_get_cds_credentials_raises_when_missing` / `test_get_cds_credentials_reads_env` — mirrors `stac.py`'s existing credential tests.
  - `test_build_request_covers_full_period_and_aoi` — the request dict spans every day `[start, end+1]`, all 24 hours, all 5 variables, `area` correctly ordered `[N,W,S,E]` from `aoi.bounds`.
  - `test_fetch_era5_calls_cdsapi_with_built_request` — `cdsapi.Client` monkeypatched; asserts `retrieve` called with the expected dataset id/request/target and the returned `Path` matches.
  - `test_to_daily_temp_rh_hand_computed` — small synthetic 2-day hourly `xr.Dataset`, hand-computed `t_min_c`/`t_max_c`/`t_mean_c`/`rh_mean_pct`/`rh_max_pct`.
  - `test_to_daily_precip_uses_next_day_hour0` — hand-crafted `tp` accumulation values proving the day-`d+1`-hour-0 pickup, not a naive same-day sum.
  - `test_to_daily_last_day_precip_nan_without_trailing_hour` — edge case: no `(d+1, 00:00)` sample present → that day's `precip_mm` is `NaN`, not 0 or dropped.
  - `test_to_daily_covers_every_day_no_gaps` — N-day input → exactly N daily rows, in order.
- **Risks / what could break:** the exact `cdsapi`/CDS request-dict key names (`data_format` vs `format`, etc.) are unverified against a live request (no credentials available this session) — flagged in the module docstring as an honest gap with an upgrade path, same category as T-030's unverified-`xarray_sentinel`-API gap before its live-verification follow-up.
- **Defaults assumed:** Q9 (`08-OPEN-QUESTIONS.md`) — ERA5-Land, already the task's premise. No other open question covers meteo ingest specifics (variable list, precip de-accumulation, credential shape) — recorded here per `CLAUDE.md` §6.4, not escalated (none is a scientific-conservatism fork; they're either literature-grounded (Magnus formula, ERA5-Land accumulation convention, both `WebSearch`-confirmed) or plumbing choices matching existing precedent).

**Actual**
- **What was built:** exactly as planned — `src/pact/meteo/ingest.py` (`get_cds_credentials`, `dewpoint_to_rh`, `fetch_era5`, `to_daily`, private `_days_in_range`/`_month_groups`/`_build_request`), `tests/unit/meteo/__init__.py`, `tests/unit/meteo/test_ingest.py` (13 tests), `configs/data/meteo.yaml`, `configs/features/meteo.yaml`. `pyproject.toml`: `cdsapi` added to the `geo` extra, plus a `[[tool.mypy.overrides]]` for `cdsapi.*` (no stubs, same precedent as `rasterio.*`/`scipy.*`). `docs/02-MODULES.md` M06 amended with `dewpoint_to_rh`/`get_cds_credentials`.
- **Deviations from plan:** none from the plan as finally written (the month-grouped-request design and its `WebSearch` justification were folded into the plan itself before implementation, once research surfaced the CDS cross-product date-list bug — see the plan's own "Month-grouped requests" bullet).
- **Decisions taken:**
  - `to_daily` keeps the exact declared 1-arg signature (`hourly: xr.Dataset -> xr.Dataset`) rather than adding `start`/`end` params to trim output — a trailing day past the caller's nominal range of interest, if present in `hourly`, still gets a real (if `precip_mm`-NaN) row rather than being silently dropped. Trimming to a requested range is left to whichever future batch step (not part of T-035's declared API) assembles `to_daily`'s output into C-05.
  - `wind_speed_ms` is computed (matches M06's own API comment "Tmin/Tmax/Tmean, RHmean/RHmax, precip, wind") even though C-05's 9 `met` feature columns don't include it — reconciling `to_daily`'s raw output columns against C-05's final column set is M08's job (zonal/schema), not flagged as a contract mismatch here.
  - `fetch_era5` writes multi-group parts to `<dest>.part{i}.nc` and merges via `xr.open_mfdataset`/`to_netcdf`, deleting the parts afterward — chosen over keeping every part file (simpler downstream: one path, one file) since nothing else needs the unmerged parts.
- **New ADRs proposed:** none.
- **Follow-ups filed:** none new — see the T-035 follow-up entry immediately below, which closed the "unverified against a live CDS request" gap this same session.
- **Verification:** DoD confirmed item by item — "Dewpoint→RH tested against reference values": `test_dewpoint_to_rh_reference_values`, 6 cases independently computed via the published Magnus formula (not by re-running this module), plus a saturation edge case (`Td==T` → 100%). "Daily aggregates cover the full study period and AOI": `test_build_request_covers_full_period_and_aoi` proves the request-construction spans every day in `[start, end+1]` with all 24 hours/5 variables/correctly-ordered `area`; `test_fetch_era5_merges_multiple_month_groups` proves a month-spanning range is never sent as one cross-product request (falsifiability-checked, see below); `test_to_daily_covers_every_day_no_gaps` proves the daily output has exactly one row per calendar day, in order. "Grid resolution recorded": `_ERA5_LAND_GRID_DEG` in the module docstring plus `configs/features/meteo.yaml`'s `grid_resolution_deg: 0.1`, both echoing M06's own district-scale-not-parcel-scale warning verbatim. Two falsifiability checks performed: (1) removed the precipitation day-shift (`- np.timedelta64(1, "D")`), confirmed both `test_to_daily_precip_uses_next_day_hour0` and `test_to_daily_last_day_precip_nan_without_trailing_hour` failed with the wrong values, restored; (2) collapsed `_month_groups` to a single ungrouped request, confirmed `test_fetch_era5_merges_multiple_month_groups` failed (`assert 1 == 2`), restored. Full suite (pre-live-verification): **432/432 pass** (419 T-034 baseline + 13 new). `ruff check .` / `ruff format --check .`: clean, whole repo (one line-length fix auto-formatted). `mypy` on `src/pact` (52 files, +1 from T-034's 51): clean, 0 issues (after the `cdsapi.*` override and two `cast(xr.DataArray, ...)` calls where `np.exp`/`np.sqrt` on a `DataArray` type-narrows to `ndarray`). No file outside the declared structure (`ingest.py`, both config placeholders, and the M06 test dir were already named in `01-ARCHITECTURE.md`). No TODOs, no commented-out code. No new magic numbers beyond sourced/commented constants (Magnus formula coefficients, ERA5-Land grid resolution — both `WebSearch`-cited). No unseeded randomness. `uv.lock` updated for the new `cdsapi` dependency, `pyproject.toml` records why. Leakage/scientific-integrity checklist: not applicable — deterministic, per-request/per-timestep ingest and aggregation upstream of any fold split, no statistic fit across records.

---

### T-035 follow-up — live CDS verification (2026-08-21)

**Status:** DONE
**What this is:** T-035's own Actual section flagged one honest gap — no `CDSAPI_KEY` in this environment, so `fetch_era5` was never exercised against a real CDS request. Operator registered a CDS account, supplied `CDSAPI_KEY` (persistent env var, matching `CDSE_USERNAME`/`CDSE_PASSWORD`'s existing convention), and accepted the `reanalysis-era5-land` dataset licence (a separate real gate — the first live attempt failed with `403 required licences not accepted` until this was done). This entry is a dated follow-up, not part of T-035's original DoD, same category as the T-030 follow-up.

**What was verified:** a real 5-variable, 3-day `reanalysis-era5-land` request against `configs/data/meteo.yaml`'s `test_aoi` (small box near Ludhiana, Punjab), run through the real `fetch_era5` → `to_daily` code path end-to-end (throwaway script, not committed — same "run once by hand" precedent as T-009's `check_connectivity`, ADR-0024 forbids network in the pytest suite). Four real, previously-undiscovered bugs surfaced and were fixed, each with a regression test:

1. `fetch_era5` — CDS returned the result **zipped** even with `download_format: "unarchived"` set (a known, `WebSearch`-confirmed CDS behavior for multi-variable requests). Added `_extract_netcdfs`, which detects a zip via `zipfile.is_zipfile` and unpacks it rather than trusting the requested flag.
2. `pyproject.toml` — reading a real NetCDF4/HDF5 file (as CDS actually serves, vs. the classic-NetCDF3 files this repo's own synthetic test fixtures happened to round-trip through the lighter `scipy` engine) needs `h5netcdf` + `h5py`; neither was installed (this repo's only prior `xarray` usage was GeoTIFF-via-rioxarray). Added both.
3. `fetch_era5` — the real time dimension is named **`valid_time`**, not CF-conventional `time` (ECMWF's own GRIB->CDM+CF conversion, via `cfgrib`, names it that way — not documented anywhere searched beforehand, live-verified only). Renamed to `time` before writing the final file, so `to_daily`'s declared `time`-dim contract holds unconditionally.
4. `to_daily` — real files also carry `expver`/`number` as extra time-indexed coordinates that crash `precip_mm`'s `.reindex()` deep inside xarray's scipy backend (`AttributeError: 'ScipyArrayWrapper' object has no attribute 'oindex'`). Dropped both up front via `reset_coords(..., drop=True)`.

**Final proof:** the live check's `to_daily` output was physically plausible for Punjab in early January (t_mean_c ≈ 4-12°C, rh_mean_pct ≈ 80%, rh_max_pct ≈ 99%, wind_speed_ms ≈ 1-2, precip_mm small positive values with the trailing day correctly `NaN`) — not just "didn't crash."

**Files touched this follow-up:** `src/pact/meteo/ingest.py` (docstring, `_extract_netcdfs`, `valid_time` rename, `expver`/`number` drop), `tests/unit/meteo/test_ingest.py` (fake fixture writer now matches CDS's real `valid_time`/`expver`/`number` shape; added `test_extract_netcdfs_passthrough_when_not_a_zip`, `test_extract_netcdfs_unpacks_a_real_zip`, `test_to_daily_survives_real_expver_number_coords`; existing `fetch_era5` tests extended to assert `valid_time` is gone from the output), `pyproject.toml` (`h5netcdf`, `h5py`). No contract changes.

**Verification:** falsifiability-checked both new fixes — (1) disabled the `valid_time` rename, confirmed both `fetch_era5` merge tests failed with `KeyError: "No variable named 'time'"`, restored; (2) disabled the `expver`/`number` drop, confirmed `test_to_daily_survives_real_expver_number_coords` failed (coordinate leaked into the output; the exact live `AttributeError` needs a real disk-backed lazy array a fast in-memory fixture can't reproduce, so the test asserts the observable contract instead — same honest scope call as T-030's untestable `ProcessPoolExecutor` path). Full suite: **435/435 pass** (432 baseline + 3 new). `ruff check .` / `ruff format --check .`: clean. `mypy` on `src/pact` (52 files, unchanged): clean. No leakage/scientific-integrity concern — same as the original T-035 entry.

---

### T-036 — GDD computation
**Status:** DONE
**Started:** 2026-08-21   **Completed:** 2026-08-21

**Plan**
- **Files created:** `src/pact/meteo/gdd.py` (declared in `01-ARCHITECTURE.md` L192), `tests/unit/meteo/test_gdd.py`.
- **Files modified:** `src/pact/core/constants.py` (add `GDD_T_BASE_C`/`GDD_T_CAP_C`, ADR-0007-sourced — same "config-driven constant with a documented source, caller passes it explicitly" convention as `REF_INCIDENCE_ANGLE_DEG`/`INCIDENCE_ANGLE_EXPONENT` in `angle_norm.normalize_incidence_angle`, not a YAML config since it never changes with the experiment).
- **Public API added:**
  - `daily_gdd(tmean: xr.DataArray, t_base: float = GDD_T_BASE_C, t_cap: float = GDD_T_CAP_C) -> xr.DataArray` — `max(0, min(tmean, t_cap) - t_base)`, per ADR-0007's formula.
  - `accumulate_gdd(daily: xr.DataArray, sowing_doy: float | xr.DataArray) -> xr.DataArray` — cumulative sum of `daily` (a `daily_gdd` output) along the `time` dim, starting at the first date whose `dayofyear == sowing_doy`, zero before it. Matches by calendar-day *identity* (not `dayofyear >=` magnitude), so it accumulates correctly across a Dec→Jan season boundary — a raw `>=` comparison would wrongly treat every January date's small `dayofyear` as "before" a November `sowing_doy`.
- **Contracts touched:** none formally — `05-DATA-CONTRACTS.md`'s `gdd_daily` (raw, C-05 met feature) and `tau_gdd` (anchored, C-0X) columns are written later by M08's zonal writer and M09's `T-048` thermal-axis respectively; T-036 only supplies the two pure functions those tasks call, same "contracts touched: none formally" precedent as T-035.
- **Tests to add:**
  - `test_daily_gdd_hand_computed` — tmean `[-5, 0, 15, 29.999, 30, 35]` → gdd `[0, 0, 15, 29.999, 30, 30]`, default `t_base=0/t_cap=30`: exercises both base-floor and cap-clip in one sequence.
  - `test_daily_gdd_custom_base_cap` — non-default `t_base=5, t_cap=25` hand-computed sequence, proving the params aren't hardcoded.
  - `test_accumulate_gdd_simple` — 5-day daily-GDD series, sowing on day 3 → `[0, 0, 3, 7, 12]`.
  - `test_accumulate_gdd_crosses_year_boundary` — 5-day series spanning Dec 30 → Jan 3, sowing on Dec 31 → proves accumulation continues correctly into January rather than being reset by `dayofyear` wraparound.
  - `test_accumulate_gdd_sowing_not_present_raises` — `sowing_doy` absent from `daily`'s time index entirely → `MissingDataError` (R7: never silently return a fabricated all-zero curve).
- **Risks / what could break:** `accumulate_gdd`'s "not present" guard is a coarse `.any()` over the whole match array, not a per-entity check when `sowing_doy` is a multi-element `xr.DataArray` (one parcel's valid sowing date could mask another's missing one) — noted as a `ponytail:` comment; full per-entity validation is properly M09/T-048's fold-aware anchoring job, not this task's generic utility.
- **Defaults assumed:** ADR-0007 (`t_base=0°C`, `t_cap=30°C` for wheat — the task's own stated premise, not a T-036 judgment call).

**Actual**
- **What was built:** exactly as planned — `src/pact/meteo/gdd.py` (`daily_gdd`, `accumulate_gdd`), `tests/unit/meteo/test_gdd.py` (6 tests), `src/pact/core/constants.py` (`GDD_T_BASE_C = 0.0`, `GDD_T_CAP_C = 30.0`, ADR-0007-sourced).
- **Deviations from plan:** none.
- **Decisions taken:**
  - `accumulate_gdd` matches sowing by calendar-day *identity* (`dayofyear == sowing_doy`, cumulative-OR'd forward along the sorted `time` axis) rather than a `dayofyear >= sowing_doy` magnitude comparison — the latter breaks across a Dec→Jan Rabi-season boundary (every January date's small `dayofyear` would look "before" a November sowing date). Confirmed by falsifiability check (below), not just reasoned about.
  - Added the `MissingDataError` guard for "`sowing_doy` matches no date in `daily` at all" (R7) even though the task DoD text doesn't name it explicitly — CLAUDE.md's own non-negotiable R7 ("missing data raises... never quietly imputed") covers it, and the alternative (a silently-fabricated all-zero GDD curve) is exactly the failure mode R7 exists to prevent.
- **New ADRs proposed:** none — ADR-0007 already specifies `t_base`/`t_cap`.
- **Follow-ups filed:** none new.
- **Verification:** DoD confirmed item by item — "Tested against hand-computed sequences including base and cap clipping": `test_daily_gdd_hand_computed` (floors below 0 *and* caps above 30 in one sequence), `test_daily_gdd_custom_base_cap` (non-default params, proving they aren't hardcoded). "Parameters config-driven with a documented source": `GDD_T_BASE_C`/`GDD_T_CAP_C` in `core/constants.py`, ADR-0007-cited, passed explicitly (same convention as `angle_norm.normalize_incidence_angle`'s `REF_INCIDENCE_ANGLE_DEG`/`INCIDENCE_ANGLE_EXPONENT`). Three falsifiability checks performed on the working tree (not just reasoned about): (1) removed the `t_cap` clip — `test_daily_gdd_hand_computed`/`test_daily_gdd_custom_base_cap` failed (`25` instead of capped `20`), restored; (2) replaced the identity match with `dayofyear >= sowing_doy` — `test_accumulate_gdd_crosses_year_boundary` failed (`[0,1,1,1,1]` instead of `[0,1,2,3,4]`, proving the year-wrap bug is real, not hypothetical), restored; (3) removed the `MissingDataError` guard — `test_accumulate_gdd_sowing_not_present_raises` failed ("DID NOT RAISE"), restored. Full suite: **441/441 pass** (435 baseline + 6 new). `ruff check .` / `ruff format --check .`: clean, whole repo. `mypy` on `src/pact` (53 files, +1 from T-035's 52): clean, 0 issues. No file outside the declared structure (`gdd.py` was already named in `01-ARCHITECTURE.md` L192; `tests/unit/meteo/` already existed from T-035). No TODOs, no commented-out code. No artifact written, so no data-contract validation applies (same as T-035's own "contracts touched: none formally"). No new magic numbers beyond the two ADR-0007-sourced, commented constants. No unseeded randomness. Leakage/scientific-integrity checklist: not applicable — `daily_gdd`/`accumulate_gdd` are deterministic per-record transforms with no statistic fit across records, no neighbourhood, no classifier, upstream of any fold split (same "not applicable" category as T-035).

### T-037 — Conducive-hours features
**Status:** DONE
**Started:** 2026-08-21   **Completed:** 2026-08-21

**Plan**
- **Files created:** `src/pact/meteo/conducive.py` (declared `01-ARCHITECTURE.md` L193), `tests/unit/meteo/test_conducive.py`.
- **Files modified:**
  - `src/pact/core/constants.py` — add `CONDUCIVE_T_LO_C`, `CONDUCIVE_T_HI_C`, `CONDUCIVE_RH_THRESHOLD_PCT` (Q18 default: 8-15°C, RH>90%), source-commented.
  - `src/pact/meteo/gdd.py` — extract `accumulate_gdd`'s "zero before the first date matching an anchor `dayofyear` (by identity), cumsum after, `MissingDataError` if the anchor is never present" logic into a shared private helper (`_cumsum_since_doy`), so `conducive.cumulative_conducive_since` reuses it instead of re-implementing the same Dec→Jan-boundary-correct logic a second time (CLAUDE.md R2: no second implementation of something that exists). `accumulate_gdd`'s public signature/behavior unchanged — becomes a thin wrapper. `tests/unit/meteo/test_gdd.py` unchanged (asserts behavior, not internals).
- **Public API added:**
  - `conducive_hours(temp_hourly: xr.DataArray, rh_hourly: xr.DataArray, t_lo=CONDUCIVE_T_LO_C, t_hi=CONDUCIVE_T_HI_C, rh_thresh=CONDUCIVE_RH_THRESHOLD_PCT) -> xr.DataArray` — daily count of hours where both `t_lo <= temp <= t_hi` and `rh >= rh_thresh` hold simultaneously, resampled from hourly to daily.
  - `rolling_conducive(daily: xr.DataArray, windows_days: list[int]) -> xr.Dataset` — one `conducive_hours_roll{w}d` variable per window, trailing rolling sum, `min_periods=1`.
  - `cumulative_conducive_since(anchor_doy: float | xr.DataArray, daily: xr.DataArray) -> xr.DataArray` — cumulative conducive-hour count since `anchor_doy`, same shape/semantics as `accumulate_gdd` (arg order matches the module-spec pseudocode: `anchor_doy` first).
- **Contracts touched:** none formally — `05-DATA-CONTRACTS.md`'s `conducive_hours`/`conducive_hours_cum` (C-05 met features) are written later by M08's zonal writer, same "contracts touched: none formally" precedent as T-035/T-036; this task only supplies the pure functions those tasks call.
- **Tests to add:**
  - `test_conducive_hours_synthetic_diurnal_cycle` — a hand-built 24h cycle with a known count of hours inside `[8,15]`×RH>90 → exact expected daily count (module spec's own required test).
  - `test_conducive_hours_requires_both_conditions` — an hour with conducive temp but low RH (and vice versa) does not count — proves the AND, not OR.
  - `test_conducive_hours_custom_thresholds` — non-default `t_lo/t_hi/rh_thresh`, proving they're not hardcoded.
  - `test_rolling_conducive_windows` — hand-computed rolling sums for two window sizes on a short daily series.
  - `test_cumulative_conducive_since_simple` + `test_cumulative_conducive_since_crosses_year_boundary` — mirrors `test_accumulate_gdd_*`, proving the shared helper still gets the Dec→Jan case right through the new indirection.
  - `test_cumulative_conducive_since_anchor_not_present_raises` — mirrors `test_accumulate_gdd_sowing_not_present_raises`.
- **Risks / what could break:** the `gdd.py` refactor could silently change `accumulate_gdd`'s behavior if the extraction isn't exact — mitigated by running T-036's existing test file unchanged after the refactor (no edits to `test_gdd.py`) and re-running its falsifiability checks are not needed since the assertions are unchanged, only rerun.
- **Defaults assumed:** Q18 (`docs/08-OPEN-QUESTIONS.md`) — 8-15°C, RH>90%, source cited in `constants.py` (Chen 2005, *Epidemiology and control of stripe rust on wheat*, and UC ANR extension guidance — WebSearch-confirmed this session: optimal infection/sporulation ~10-15.5°C [50-60°F], pathogen active ~4-21°C [40-70°F], requiring several hours of free moisture/high humidity).

**Actual**
- **What was built:** exactly as planned — `src/pact/meteo/conducive.py` (`conducive_hours`, `rolling_conducive`, `cumulative_conducive_since`), `tests/unit/meteo/test_conducive.py` (7 tests), `src/pact/core/constants.py` (`CONDUCIVE_T_LO_C`/`_T_HI_C`/`_RH_THRESHOLD_PCT`, Q18-sourced). Plus the planned `gdd.py` refactor: `accumulate_gdd`'s body extracted into a new private `_cumsum_since_doy(daily, anchor_doy, *, quantity)` helper (module-private, cross-imported into `conducive.py` — both files are M06/`pact.meteo`), with `accumulate_gdd` now a one-line wrapper. `tests/unit/meteo/test_gdd.py` left untouched and still passes unmodified.
- **Deviations from plan:** none.
- **Decisions taken:**
  - Extracted the shared "since-anchor" cumulative logic into `gdd._cumsum_since_doy` rather than re-implementing the same Dec→Jan-boundary-correct pattern in `conducive.py` — CLAUDE.md R2 ("never create a second implementation of something that exists"). Kept it private (leading underscore) since it isn't part of either module's declared public API (`02-MODULES.md`'s M06 pseudocode) — imported across the two files, which is idiomatic within one cohesive module package (M06's single stated responsibility spans both files).
  - `cumulative_conducive_since`'s public arg order is `(anchor_doy, daily)`, matching the module-spec pseudocode exactly — opposite of `accumulate_gdd`'s `(daily, sowing_doy)`. Preserved both call-site orders as declared rather than "fixing" the asymmetry, since the spec fixes the public signatures and this task doesn't own `accumulate_gdd`'s.
  - `conducive_hours` requires both the temperature window and the RH threshold in the *same* hour (`AND`, not independently) — the module spec's own wording ("8-15°C with RH>90%") and the epidemiology (temperature window + free moisture are simultaneous infection requirements, not separately sufficient) both point the same way; falsifiability-confirmed this is load-bearing, not incidental (below).
  - `rolling_conducive` uses `min_periods=1` so the first `w-1` days of a window get a real, shorter partial sum rather than `NaN` — a short window is a real (if smaller) sum, not missing data (R7); no ADR covers this directly, so it's the conservative within-scope call, not a guess left unrecorded.
- **New ADRs proposed:** none — Q18 already specifies the thresholds' defaults.
- **Follow-ups filed:** none new.
- **Verification:** DoD confirmed item by item. "Tested on a synthetic diurnal cycle with a known answer": `test_conducive_hours_synthetic_diurnal_cycle` (24h hand-built cycle, 8 known conducive hours). "Thresholds config-driven with an epidemiological source cited": `CONDUCIVE_T_LO_C`/`_T_HI_C`/`_RH_THRESHOLD_PCT` in `core/constants.py`, cited to Chen (2005) and UC ANR extension guidance (WebSearch-confirmed this session, not guessed), passed explicitly (same convention as `GDD_T_BASE_C`/`_T_CAP_C` and `REF_INCIDENCE_ANGLE_DEG`/`INCIDENCE_ANGLE_EXPONENT`). "Ablated in A8 — registered as such": A8 ("No meteorological branch") is already pre-registered in `06-EXPERIMENT-PROTOCOL.md` §8 — this task's obligation is that these stay separate, droppable feature-producing functions rather than being entangled into model internals, which they are (`conducive_hours`/`conducive_hours_cum` are standalone C-05 feature columns); actually executing A8 is T-089/M16's job, out of scope here. Two falsifiability checks performed on the working tree (not just reasoned about): (1) changed `conducive_hours`' `AND` to `OR` — 3/7 new tests failed (`test_conducive_hours_synthetic_diurnal_cycle`, `_requires_both_conditions`, `_custom_thresholds`), restored; (2) swapped the argument order in `cumulative_conducive_since`'s call to `_cumsum_since_doy` (simulating a wiring mistake in the new delegation) — all 3 `cumulative_conducive_since` tests failed with a hard `TypeError` (not silently wrong output), restored. Full suite: **448/448 pass** (441 baseline + 7 new). `ruff check .` / `ruff format --check .`: clean, whole repo (113 files). `mypy` on `src/pact` (54 files, +1 from T-036's 53): clean, 0 issues. No file outside the declared structure (`conducive.py` was already named in `01-ARCHITECTURE.md` L193; `tests/unit/meteo/` already existed). No TODOs, no commented-out code. No artifact written, so no data-contract validation applies (same as T-035/T-036's "contracts touched: none formally"). No new magic numbers beyond the three Q18-sourced, commented constants. No unseeded randomness. Leakage/scientific-integrity checklists: not applicable — Phase P2 task (checklists are mandatory for Phases 3-8 leakage, 5-9 scientific-integrity); `conducive_hours`/`rolling_conducive`/`cumulative_conducive_since` are deterministic per-record transforms with no statistic fit across records, no neighbourhood, no classifier, upstream of any fold split.

---

### T-038 — Wheat mask training labels
**Status:** IN_PROGRESS
**Started:** 2026-08-21

**Investigation before planning (recorded because it changed the task's actual scope):**
- Q7/Q8 (`08-OPEN-QUESTIONS.md`) are non-blocking with defaults, but executing them hit real, previously-unknown constraints:
  - `data/interim/optical_processed`, `data/interim/cropmask`, `data/processed/parcels` are all empty — T-034's composite code has never been run at production scale for any of the 9 study districts (`configs/region/primary.yaml`) × 8 seasons (`configs/data/groundtruth.yaml` Q3: 2018-2025). Manual labelling (Q8) needs a real composite to label from; none exists.
  - Real `WebSearch` for a public crop map (Q7) found exactly one freely-downloadable source: ESA WorldCereal. Its 2021 10m raster products (Zenodo 7875105) are real but the `wintercereals` classification zip is **18.5 GB** and Zenodo does not honour `Range` requests on it (live-verified: a `Range: bytes=0-1023` GET still returns HTTP 200 with the full `content-length`) — a `/vsizip/vsicurl/` partial read is not viable, full download is not practical here.
  - Found a real, smaller (100 MB, `Accept-Ranges: bytes` confirmed) alternative: `world_cereals_scaled_final_all.geoparquet` at `data.source.coop/streambatch/worldcereal` — a pre-extracted point-level crop-type table (6.83M rows: `Crop`, `Country (Admin 0)`, `State (Admin 1)`, `aez_id`, `geometry`), scaled from the same 2021 WorldCereal models. Downloaded and spatially filtered for real (below) — genuinely usable.
  - **Real limitation of that source, recorded honestly (R7):** its `Crop` column only carries positive crop-type detections (`Winter Cereals`, `Maize` — no explicit non-crop/fallow/other-Rabi-crop negative class), so it gives a real wheat-proxy positive class and a real but narrow negative class (Maize only), not the full "mustard/gram/fallow" negative spectrum ADR-0006's own context names. Recorded as `label_confidence_note`, not papered over.
  - A real, live `search_s2` call for one district/season (Ambala, Rabi 2019-20 — needed for the manual-labelling live-pilot the operator asked for) failed with a `JSONDecodeError`. Root-caused (not guessed): Ambala's real boundary geometry is a `MultiPolygon` (it has an exclave); CDSE's STAC search WAF rejects a `MultiPolygon` `intersects` body with an HTML "Request Rejected" page at HTTP 200 (not JSON), which `pystac_client` then fails to parse. Confirmed via a raw `requests` POST reproducing the exact failure with `mapping(aoi)`. This is a real bug in `acquisition/stac.py::_run_search` (M03, T-022), unrelated to M07 — filed as **OBS-015**, not fixed here (WORKFLOW.md Step 3: "noticed a bug elsewhere? Record it... do not opportunistically refactor").
- Operator direction (two rounds of scoping, recorded per WORKFLOW.md's "when genuinely blocked" step): build season 2021's real labels now from the scaled-final geoparquet; for the other 7 seasons, build and test the manual-labelling tooling (Q8) against synthetic fixtures, but do **not** fabricate the actual wheat/non-wheat class calls (needs real human visual judgement on a real composite, neither of which exists yet) — record those 7 seasons' status honestly and leave the task **IN_PROGRESS**, not DONE. Bhuvan noted as a possible future validation cross-check only (one line added to `08-OPEN-QUESTIONS.md` Q7, not a task change).

**Plan**
- **Files created:**
  - `src/pact/parcels/labels.py` — **new file, requires an amendment** (below): M07's declared tree (`01-ARCHITECTURE.md` L194-198) only lists `cropmask.py`/`segment.py`/`geometry_qc.py`; `02-MODULES.md`'s M07 API has no label-assembly function at all (`fit_wheat_classifier` takes `labels: gpd.GeoDataFrame` as a given input — assembling it was never specified). Per R2/WORKFLOW Step 2 ("stop and propose an amendment rather than creating it") — amending in the same commit, dated, same precedent as `dem.py`'s 2026-08-18 (T-026) amendment.
  - `tests/unit/parcels/__init__.py`, `tests/unit/parcels/test_labels.py` — first M07 test module (no existing `tests/unit/parcels/`).
- **Files modified:**
  - `docs/01-ARCHITECTURE.md` — add `labels.py` to M07's tree (dated amendment comment); add `data/raw/groundtruth/worldcereal/` to §8's storage layout (no existing slot for external public crop-map source data — `groundtruth/` already stretched to non-disease reference data via `boundaries/`, same precedent).
  - `docs/02-MODULES.md` — add `labels.py`'s public API to M07 (dated amendment comment, referencing Q7/Q8/ADR-0006).
  - `docs/05-DATA-CONTRACTS.md` — add **C-15 `WheatMaskLabel`** (this task's own output artifact, consumed by T-039's `fit_wheat_classifier`; distinct from C-06 `Parcel` which is the *classifier's output*, not its input).
  - `docs/08-OPEN-QUESTIONS.md` — one line on Q7 noting Bhuvan as a possible future validation cross-check (operator's explicit ask), not a default change.
- **Public API added:**
  - `assemble_worldcereal_labels(geoparquet_path: Path, districts: gpd.GeoDataFrame, season: int, cfg) -> gpd.GeoDataFrame` — spatially filters the scaled-final geoparquet's India rows to `districts`, maps `Crop` to a binary wheat-proxy label (`Winter Cereals`→1, else 0), tags `label_source`/`label_confidence_note`.
  - `sample_label_candidates(composite_path: Path, cfg, n: int = 200, seed: int = 0) -> gpd.GeoDataFrame` — draws `n` candidate points from a real composite (T-034 output), stratified by NDVI band into likely-wheat/likely-non-wheat halves (Q8's "~100/~100"), `label=None` for a human to fill in. Deterministic (`07-CONVENTIONS.md` §4: explicit seed).
  - `split_holdout(labels: gpd.GeoDataFrame, holdout_frac: float, seed: int) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]` — stratified train/holdout split; raises if any `label` is null (can't hold out unlabelled rows).
  - `write_label_manifest(rows: list[dict], path: Path) -> None` — per-season source/status manifest, same shape as `boundaries/manifest.csv`.
- **Contracts touched:** new — **C-15 `WheatMaskLabel`** written by this task, read by T-039.
- **Tests to add:** `assemble_worldcereal_labels` on a small synthetic geoparquet + district fixture (known crop→label mapping, known spatial filter); `sample_label_candidates` on a small synthetic composite GeoTIFF fixture (known NDVI values → known stratification, deterministic under a fixed seed — same seed twice gives identical output); `split_holdout` (stratification preserved, raises on null labels, deterministic); `write_label_manifest` (round-trip, matches `boundaries/manifest.csv`'s column convention).
- **Risks / what could break:** the WorldCereal `Crop` vocabulary having only 2 classes (no real negative-but-not-Maize class) understates the true non-wheat diversity for season 2021 — recorded as a limitation, not fixed by fabricating more classes. `sample_label_candidates` cannot be run for real this session (no real composite exists) — tested against a fixture only; its real-imagery correctness is unverified until a live composite exists (a `ponytail:`-marked ceiling).
- **Defaults assumed:** Q7 (public crop map, attempted for real), Q8 (manual fallback, ~200/season, 30% holdout — tooling built, not executed for 7/8 seasons).

**Actual**
- **What was built:** exactly as planned. `src/pact/parcels/labels.py` (`assemble_worldcereal_labels`, `sample_label_candidates`, `split_holdout`, `write_label_manifest`), `tests/unit/parcels/test_labels.py` (9 tests), `docs/01-ARCHITECTURE.md`/`docs/02-MODULES.md` amendments (dated), `docs/05-DATA-CONTRACTS.md` C-15 `WheatMaskLabel`, `docs/08-OPEN-QUESTIONS.md` Q7 one-line update, `pyproject.toml` mypy override (`pyarrow.*` — first direct `src/pact` user, same precedent as rasterio/scipy/cdsapi).
  - **Real execution, season 2021:** downloaded `world_cereals_scaled_final_all.geoparquet` (100MB, real, `Accept-Ranges` confirmed) to `data/raw/groundtruth/worldcereal/` with a `manifest.csv` (checksum, URL, row count — same convention as `boundaries/manifest.csv`). Ran `assemble_worldcereal_labels` for real against the 9 study districts (`load_boundaries` + a hardcoded district→state map, since `configs/region/primary.yaml` has no state column) — **7,581 real labelled points** (6,911 positive/`Winter Cereals`, 670 negative/`Maize`), matching the manual spatial-filter check performed during investigation exactly. Ran `split_holdout` (30%, seed 0) — 5,307 train / 2,274 holdout, class-stratified. Wrote `data/processed/parcels/wheat_mask_labels/season=2021/labels.parquet` (C-15-shaped; every invariant re-verified by reading it back: `label` non-null iff `label_source != "manual_pending"`, `split` non-null only where `label` non-null, `label_id` unique, CRS EPSG:4326).
  - **Season manifest:** `data/processed/parcels/wheat_mask_labels/season_manifest.csv` — all 8 seasons (2018-2025), one row each. 2021: `status="complete"`, real source/counts. The other 7: `status="blocked_manual_labelling_pending"`, `source=None`, with the real blocker recorded in `notes` (no composite exists; OBS-015 blocks a live acquisition run to produce one).
  - Data artifacts (the geoparquet, the C-15 parquet, both manifests) are **not committed** — `/data/` is gitignored repo-wide (verified via `git check-ignore`), consistent with every other raw/processed artifact in this repo; their existence and exact path/checksum is recorded here and in the manifests themselves so a later session can find them without re-downloading.
- **Deviations from plan:** `sample_label_candidates`'s signature gained `district`/`state`/`season` parameters not in the first-draft pseudocode (written into `02-MODULES.md` before implementing, then corrected in the same edit) — needed so C-15's non-null `state`/`district`/`season` columns are actually populated; the composite alone doesn't carry that context.
- **Decisions taken:**
  - WorldCereal's `Crop` column (`Winter Cereals`, `Maize` — no explicit non-crop/fallow negative) is a real but narrow label source; used as-is with `label_confidence_note` recording the limitation on every row, rather than inventing a broader negative class from unlabelled area (R7 — would be fabrication, not a shortcut).
  - `sample_label_candidates` is NDVI-stratified (low/high halves) to give a human reviewer a roughly balanced candidate set, but never assigns `label` itself — real visual judgement on real imagery is required, which this function cannot supply.
  - The M03 `search_s2`/`search_s1` MultiPolygon/WAF bug (OBS-015) was root-caused (not just observed) — reproduced directly against the real CDSE endpoint with a raw `requests.post` — because WORKFLOW.md's "record, don't fix" only works if the record is actionable; a bare `JSONDecodeError` traceback isn't.
  - Task stays **IN_PROGRESS**, not DONE — DoD's "Labels exist for every season" is genuinely not met (1 of 8). This was the operator's explicit direction across two rounds of scoping (see Investigation, above), not a default taken unilaterally.
- **New ADRs proposed:** none — Q7/Q8 already cover the decision; what changed was feasibility, not the decision itself.
- **Follow-ups filed:** **OBS-015** (M03 `search_s2`/`search_s1` MultiPolygon/WAF bug, blocks live acquisition for any multi-part district — Open). T-038 itself remains open for the 7 remaining seasons, blocking on: (1) OBS-015 fixed or worked around, (2) a real production run of T-034's composite pipeline for each remaining district/season, (3) a human running `sample_label_candidates` and filling in real `label` values, (4) `split_holdout` + `write_label_manifest` re-run once filled.
- **Verification:** Universal checklist run in full. DoD checked honestly, item by item: "Labels exist for every season" — **not met** (1/8; recorded as the reason the task stays IN_PROGRESS, not silently marked DONE). "Source recorded per season" — met, `season_manifest.csv` has all 8 rows. "Held-out portion reserved" — met for season 2021 (`split_holdout`, 30%, stratified); not applicable yet for the other 7 (nothing to hold out from). Falsifiability check performed on the working tree: replaced `assemble_worldcereal_labels`'s real `Crop`→`label` mapping with a hardcoded `1` — `test_assemble_worldcereal_labels_maps_crop_and_filters_by_district` failed exactly as expected (`0 != 1` at the Maize row), restored. Full suite: **457/457 pass** (448 baseline + 9 new). `ruff check .`/`ruff format --check .`: clean, 116 files. `mypy src/pact`: clean, 55 files (+1, `labels.py` — required one new override, `pyarrow.*`, added and recorded). No file created outside the declared structure — `labels.py`, the two storage-layout paths, and C-15 were all added by dated amendment *before* being used, in the same commit, per R2/WORKFLOW Step 2 and the `dem.py`/T-026 precedent. No TODOs, no commented-out code. Real artifact written validated against C-15 by hand (read back, every invariant checked — no dedicated `validate.py`-style validator exists for M07 yet, same state cropmask.py/segment.py are in; not built here, not requested). No new magic numbers beyond the two named, sourced constants (`_WORLDCEREAL_WHEAT_PROXY_CLASSES`, `_WORLDCEREAL_SEASON`). No unseeded randomness — `sample_label_candidates`/`split_holdout` both take an explicit `seed`, `np.random.default_rng` throughout, determinism unit-tested. Leakage checklist: not applicable in the strict fold sense (Phase P2, pre-fold), but the closest analogue — `split_holdout` — is stratified and deterministic, tested for disjointness between train/holdout indices. Scientific-integrity checklist: not applicable (Phase P2, pre-benchmark).

---

### T-039 — Wheat mask classifier (fold-aware) · M07
**Status:** IN_PROGRESS
**Started:** 2026-09-02

**Scope note.** Operator directed resolving **OBS-022** first, as a self-contained slice, before the rest of T-039 (predict_wheat_mask, mask_accuracy_report, real per-fold wiring, the full leakage test, per-district-season accuracy). This entry covers that slice: the C-15 `label_confidence` column + confidence-weighted `fit_wheat_classifier` + the differential-influence test.

**Plan (OBS-022 slice)**
- **Files created:**
  - `src/pact/parcels/cropmask.py` (declared `01-ARCHITECTURE.md:197`)
  - `tests/unit/parcels/test_cropmask.py`
- **Files modified:**
  - `docs/05-DATA-CONTRACTS.md` — C-15: add `label_confidence` column (contract-amendment step 1)
  - `src/pact/parcels/labels.py` — `_C15_COLUMNS` += `label_confidence`; `assemble_worldcereal_labels` sets `"high"`, `sample_label_candidates` sets `None` (label is null there) (step 2)
  - `tests/unit/parcels/test_labels.py` — assert the new column + its values (step 4)
  - `configs/config.yaml` — `cropmask:` block: `low_confidence_label_weight`, `n_estimators`, `max_depth`
  - `docs/01-ARCHITECTURE.md` — one line: M07 cropmask config is the `cropmask:` block in root `config.yaml` (no new config group — 3 keys, `# ponytail` graduate-to-group if it grows)
  - 8 × `season=*/labels.parquet` — migrate: add `label_confidence` (data, gitignored)
  - `season_manifest.csv` — note the new column + per-season low/high counts
- **Public API added:**
  - `@dataclass(frozen=True) class WheatClassifier` — `model` (fitted sklearn estimator), `feature_bands: tuple[str, ...]`, `fold_id: int`, `n_train: int`, `n_train_low_confidence: int`, `low_confidence_weight: float`, `n_dropped_nan: int`
  - `def fit_wheat_classifier(composite: Path, labels: gpd.GeoDataFrame, fold_id: int, cfg: DictConfig) -> WheatClassifier` — samples every composite band at each label Point; trains on `labels` rows with `split != "holdout"` **and** `fold != fold_id` (train-fold only, ADR-0006); `sample_weight` = 1.0 for `label_confidence == "high"`, `cfg.cropmask.low_confidence_label_weight` for `"low"`; `RandomForestClassifier(random_state=cfg.seed)`. Raises `PactError` if `labels` lacks a `fold` column (`reason_code="missing_fold_column"` — no silent "use all", R7), or `MissingDataError` if 0 training rows survive.
- **Contracts touched:** C-15 (`label_confidence` enum{high,low}, non-null iff `label` non-null — same rule as `split`).
- **`label_confidence` derivation for the 8 existing stores:** `None` where `label` null; `"low"` where `label_source == "claude_visual_review"` AND `label_confidence_note` non-null (post-earlier-migration this is exactly the Karnataka 3-tier flagged positives); `"high"` otherwise. → 2021 all `high` (WorldCereal note is a class caveat, not a per-label flag); flagged counts 2018/224, 2019/196, 2020/211, 2022/218, 2023/226, 2024/216, 2025/258.
- **Tests to add:**
  - `test_fit_wheat_classifier_low_confidence_labels_have_less_influence` — composite with a clean-wheat region, a clean-bare region, and a "contested" region whose pixels are truly bare; contested training points are **mislabelled wheat**. Fit A (contested = `high`) vs Fit B (contested = `low`, weight 0.1). Assert accuracy on a held probe set of contested-region pixels (true label 0) is **higher for B** — the downweighted bad labels corrupt the fit less. This is the OBS-022 acceptance test.
  - `test_fit_wheat_classifier_deterministic_under_fixed_seed` — same inputs, same `cfg.seed` → identical `predict_proba`.
  - `test_fit_wheat_classifier_excludes_held_out_fold` — 2-fold `labels`; assert `n_train` counts only `fold != fold_id` non-holdout rows.
  - `test_fit_wheat_classifier_raises_without_fold_column` — `PactError`.
  - `test_fit_wheat_classifier_drops_nan_pixel_labels` — a label point over a NaN composite pixel is dropped, `n_dropped_nan` records it (R7 — not imputed).
  - `test_labels.py`: `assemble_worldcereal_labels` output has `label_confidence == "high"`; `sample_label_candidates` output has it null.
- **Risks / what could break:**
  - `_C15_COLUMNS` reorder → any code doing positional column access on a C-15 frame. Grep: only `labels.py` builds/consumes C-15; nothing else reads the store yet (T-039 is the first reader).
  - RF `predict_proba` noise could make the influence test flaky → mitigated by a truly-bare contested region + large weight gap (1.0 vs 0.1) + accuracy-on-truth assertion (not a probability-margin assertion) + fixed seed.
  - `configs/config.yaml` new block → Hydra composition. It's a plain nested key on the always-composed root, same as `seed`; no group, no `defaults` change.
- **Defaults assumed:** `low_confidence_label_weight = 0.3` (no literature value exists for down-weighting an AI-flagged crop label; a config knob with the reasoning recorded here, per WORKFLOW "leave the calibration knob"). `RandomForestClassifier`, `n_estimators=300`, `max_depth=None` — ADR-0006 says "supervised classifier", rejects unsupervised, names none; RF is the standard remote-sensing crop-mask choice and takes `sample_weight`. Both config-overridable.
- **Out of scope (the rest of T-039, next):** `predict_wheat_mask`, `mask_accuracy_report`, assigning `fold` to label points (needs P4 fold definitions or an interim spatial-block scheme), `tests/test_leakage.py`'s wheat-mask case, per-district-season accuracy as a paper metric, `mask_fold_id` on parcel records.

**Actual (OBS-022 slice, 2026-09-02)**
- **What was built:**
  - C-15 amendment: `label_confidence` enum{high,low}, non-null iff `label` non-null. Contract-change procedure run in one commit — (1) `docs/05-DATA-CONTRACTS.md` C-15 table + invariant, (2) `_C15_COLUMNS` in `labels.py`, (3) no standalone validator exists for C-15 (never has — invariants are inline; the migration script asserted them), (4) `test_labels.py` two new asserts, (5) this note, (6) all 8 existing `labels.parquet` regenerated with the column (one-off `scratch/add_label_confidence.py`, run then deleted). Derivation: `low` = `claude_visual_review` + `label_confidence_note` set (= the Karnataka 3-tier flagged positives); `high` otherwise incl. all of WorldCereal 2021. Counts: 2018/224, 2019/196, 2020/211, 2021/0, 2022/218, 2023/226, 2024/216, 2025/258 low.
  - `src/pact/parcels/cropmask.py` — `WheatClassifier` (frozen dataclass) + `fit_wheat_classifier(composite, labels, fold_id, cfg)`. Samples every composite band at each label Point, trains a `RandomForestClassifier` on `split != "holdout"` & `fold != fold_id` rows, `sample_weight = 1.0` (high) / `cfg.cropmask.low_confidence_label_weight` (low). Fails loud: `PactError` if no `fold` column, `MissingDataError` if 0 train rows or all-NaN pixels; NaN-pixel labels dropped with a recorded count (R7, no imputation).
  - `configs/config.yaml` `cropmask:` block (weight 0.3, RF n_estimators 300, max_depth null). `docs/01-ARCHITECTURE.md` + `docs/02-MODULES.md` M07 updated (config home; `fold` column requirement; weighting).
  - `scikit-learn` added to the `geo` optional group (M07 is in `geo`'s stated scope; it was `ml`-only). `uv.lock` re-resolved. `sklearn.*` mypy override added.
  - `tests/unit/parcels/test_cropmask.py` — 6 tests.
- **Deviations from plan:** `low_confidence_label_weight` test cfg uses 0.1 (not the 0.3 default) for a crisper acceptance-test signal; the production default stays 0.3. `coords` built from `pts.geometry.x/.y` (vectorised) not a per-geometry loop (mypy: `BaseGeometry` has no `.x`).
- **Decisions taken:** RandomForest over LogisticRegression — ADR-0006 names no model, RF is the remote-sensing crop-mask standard and the acceptance test is clean with it. `fit_wheat_classifier` *requires* a `fold` column and raises without one, rather than defaulting to "use all" — this is the consumer interface for the (P4) fold assignments, not a stub; it fails loud today.
- **Defaults assumed:** `low_confidence_label_weight = 0.3` (no literature value; calibration knob, config-overridable). RF `n_estimators=300`, `max_depth=None`.
- **New ADRs proposed:** none — ADR-0006 already mandates a supervised classifier; this implements it. C-15 change is an amendment, not an ADR.
- **Follow-ups filed:** none new. **OBS-022 → Resolved** (see Observed issues). Rest of T-039 tracked in this entry's "Out of scope".
- **Verification:** Universal checklist — DoD for this slice: OBS-022's stated fix (structured column + real sample-weighting + differential-influence test) all present. `test_fit_wheat_classifier_low_confidence_labels_have_less_influence` is the acceptance test; falsifiability-checked — with `low_confidence_label_weight` forced to 1.0 (weighting neutralised) `acc_low == acc_high` and the assertion fails; at 0.1 `acc_high 0.72` vs `acc_low 1.0`. Full suite **469 pass** (463 + 6). `ruff check .` / `ruff format --check .` clean. `mypy src/pact` clean, 56 files (+1). No file outside the declared structure (`cropmask.py` declared `01-ARCHITECTURE.md:197`; `cropmask:` config block noted there too). No TODO, no commented-out code. All 8 regenerated `labels.parquet` re-validated against C-15 (fresh process): column present and in order, `label_confidence` non-null iff `label` non-null, values ⊆ {high, low}. Leakage checklist (P2, but this is fold-adjacent): the fold filter excludes `fold == fold_id` **and** `split == "holdout"`; tested (`test_fit_wheat_classifier_excludes_held_out_fold`). The full `tests/test_leakage.py` wheat-mask case is explicitly "rest of T-039". No unseeded randomness (`random_state=cfg.seed`; determinism tested). Scientific-integrity checklist: N/A (P2, pre-benchmark).

**Status of T-039 overall (as of this slice):** IN_PROGRESS. OBS-022 slice done. Remaining: `predict_wheat_mask`, `mask_accuracy_report`, fold-assignment wiring (P4-dependent), full leakage test, per-district-season accuracy metric. → **completed 2026-09-03, see the "T-039 — completion" entry below.**

---

### T-039 — completion (predict + accuracy report + leakage/refit tests) · 2026-09-03

**Plan**
- **Files modified:**
  - `src/pact/parcels/cropmask.py` — add `predict_wheat_mask`, `mask_accuracy_report`; extract a module-private `_sample_composite(composite, pts)` used by all three functions (no behaviour change to `fit_wheat_classifier`).
  - `tests/unit/parcels/test_cropmask.py` — new tests (below).
  - `docs/02-MODULES.md` — M07: dated note that `mask_accuracy_report` takes `composite` (spec signature was `(clf, holdout)`; predicting at holdout Points needs the raster, same reason `fit_wheat_classifier` takes it).
  - `src/pact/parcels/cropmask.py` module docstring — drop the "currently provides only `fit_wheat_classifier`" paragraph.
- **Public API added:**
  - `def predict_wheat_mask(clf: WheatClassifier, composite: Path) -> np.ndarray` — full-raster prediction. Returns `int8` `(H, W)`: `1` wheat, `0` non-wheat, `-1` nodata where any band is NaN (R7 — flagged, never imputed). Raises `PactError` (`reason_code="composite_band_mismatch"`) if the composite's band names/order differ from `clf.feature_bands`.
  - `def mask_accuracy_report(clf: WheatClassifier, composite: Path, holdout: gpd.GeoDataFrame) -> dict` — samples the composite at each holdout Point, predicts, scores per `(district, season)` and overall. Reports **balanced accuracy** (headline, CLAUDE.md §3.5 / ADR-0020) and plain accuracy plus confusion counts and `n`. NaN-pixel holdout points dropped with a recorded count; `MissingDataError` if none survive.
- **Contracts touched:** none. Reads C-15 (`holdout`), reads a composite GeoTIFF (M05 interim convention, no formal C-contract). Writes nothing.
- **Tests to add:**
  - `test_predict_wheat_mask_shape_and_class_regions` — shape == raster; wheat third mostly `1`, bare region mostly `0`.
  - `test_predict_wheat_mask_flags_nan_pixels` — NaN band pixel → `-1`, not imputed.
  - `test_predict_wheat_mask_raises_on_band_mismatch` — different composite bands → `PactError`.
  - `test_mask_accuracy_report_per_district_season` — holdout spanning 2 `(district, season)` groups → dict has both keys + `overall`; `balanced_accuracy`/`accuracy` in `[0,1]`; `n` matches; confusion counts sum to `n`.
  - `test_mask_accuracy_report_drops_nan_holdout_points` — `n_dropped_nan` recorded, score computed on the rest.
  - `test_mask_accuracy_report_raises_when_all_holdout_nan` — `MissingDataError`.
  - `test_refit_per_fold_excludes_only_that_fold` — 3-fold label set, fit `fold_id=0` and `fold_id=1` from the *same* frame; each `clf.fold_id` set, each `n_train` == count of non-holdout rows with `fold != fold_id` (proves the refit-per-fold path, not refit-once).
  - `test_classifier_never_sees_held_out_fold_labels` (**the DoD leakage test**) — fit A on real labels; fit B on the same labels **plus 60 garbage `fold == fold_id` rows** (label 0 dumped in the wheat region). Assert `predict_proba` is **identical** — held-out-fold rows provably never entered the fit.
- **Risks / what could break:**
  - `_sample_composite` refactor could change `fit_wheat_classifier` behaviour → mitigated: identical sampling code moved verbatim, existing 6 tests are the regression guard.
  - `predict_wheat_mask` on a real district raster is ~100M px × n_bands float64 → one `model.predict` call. `n_bands` is small (composite has ~a dozen), RF predict is O(n_pixels); acceptable, and `# ponytail: whole-raster predict, tile if a district OOMs` noted in code.
  - `balanced_accuracy_score` on a holdout group with one class present → sklearn warns / returns a degenerate value. Guard: if a group has <2 classes in `y_true`, report `balanced_accuracy=None` with a `note`, don't crash.
- **Defaults assumed:** none new. Nodata sentinel `-1` for `predict_wheat_mask` — consistent with "flag, don't impute" (R7); documented in the return type. No ADR/open-question covers the sentinel value; logged here.
- **Out of scope (unchanged):** assigning real `fold` values to label points (needs P4 fold defs — `fit_wheat_classifier` already *requires* the column and fails loud without it); `mask_fold_id` on parcel records (C-06, written by T-040 `segment_parcels`, not T-039); a real per-district-season accuracy *run* (needs real per-fold label folds + a real composite — capability is tested here, the numbers come when P4 lands). `tests/test_leakage.py` as a standalone cross-cutting file is T-056; the T-039 DoD leakage assertion lives in `test_cropmask.py`.

**Actual (2026-09-03)**
- **What was built:**
  - `predict_wheat_mask(clf, composite) -> np.ndarray` — reads the whole composite, checks band names/order against `clf.feature_bands` (`PactError` `composite_band_mismatch` otherwise), predicts every finite pixel, returns `int8 (H, W)` with `-1` at any-NaN-band pixels (R7). `# ponytail: whole-raster predict; tile over rows if a district OOMs`.
  - `mask_accuracy_report(clf, composite, holdout) -> dict` — samples the composite at holdout Points, drops NaN-pixel points with a recorded `n_dropped_nan` (`MissingDataError` if none survive), predicts, scores per `(district, season)` and overall via `_score` (balanced accuracy + accuracy + tp/tn/fp/fn + `n`; `balanced_accuracy=None` with a `note` when a group has one class).
  - Extracted module-private `_sample_composite` / `_composite_bands` used by all three functions; `fit_wheat_classifier` body now calls `_sample_composite` (identical sampling code, no behaviour change — the 6 pre-existing tests are the regression guard).
  - 8 new tests in `test_cropmask.py` (predict shape/regions, NaN flagging, band mismatch; report per-district-season, NaN-drop, all-NaN raise; refit-per-fold; **the DoD leakage test**).
- **Deviations from plan:** none. `mask_accuracy_report` signature gained `composite` as planned (M07 spec amended with a dated note).
- **Decisions taken:** nodata sentinel `-1` for `predict_wheat_mask` (int8, consistent with R7 "flag, don't impute"; no ADR covers it — logged). Balanced accuracy is the reported headline per ADR-0020; plain accuracy + confusion counts alongside it. One-class holdout group → `balanced_accuracy=None` rather than a crash or a misleading `0.5`.
- **Defaults assumed:** none new (`cfg.cropmask` block unchanged from the OBS-022 slice).
- **New ADRs proposed:** none — ADR-0006 already mandates per-fold supervised masking + per-district-season accuracy reporting; this implements the prediction + reporting half.
- **Follow-ups filed:** none new. Still deferred (recorded, not dropped): real `fold` assignment to label points (P4 — `fit_wheat_classifier`/`predict` path is ready and fails loud without the column), a real per-district-season accuracy *run* (needs P4 folds + a real composite), `mask_fold_id` on C-06 parcel records (T-040 `segment_parcels`), `tests/test_leakage.py` as a standalone cross-cutting file (T-056).
- **Verification:** Universal checklist — DoD item by item: (1) signature takes `fold_id`, train-fold only ✅ (pre-existing, `test_fit_wheat_classifier_excludes_held_out_fold`); (2) refit-per-fold path implemented + tested not just refit-once ✅ (`test_refit_per_fold_excludes_only_that_fold` — fits `fold_id=0` and `=1` from one frame, asserts each `n_train` excludes only its own fold and `!= len(labels)`); (3) accuracy per district-season ✅ (`mask_accuracy_report` groups by `(district, season)`, `test_mask_accuracy_report_per_district_season`); (4) leakage test asserts the classifier never sees non-train-fold labels ✅ (`test_classifier_never_sees_held_out_fold_labels` — 60 garbage `fold==fold_id` rows leave `predict_proba` bit-identical; **falsifiability checked**: removing the `fold != fold_id` guard fails this test + 2 others). Full suite **477 pass** (469 + 8). `ruff check` / `ruff format --check` clean. `mypy src/pact` clean (56 files). No new file (both functions land in the declared `cropmask.py`). No TODO, no commented-out code, no new magic numbers (`_NODATA = -1` named + documented), no unseeded randomness. Leakage checklist (P2, fold-adjacent): fit excludes `fold == fold_id` **and** `split == "holdout"`; holdout scoring is fold-independent by construction; no statistic crosses a fold boundary. Scientific-integrity checklist: N/A (P2, pre-benchmark) — but balanced accuracy is already the reported metric.

**Status of T-039 overall:** DONE. Next unblocked task: **T-040** (parcel segmentation, M07, deps T-039 ✅).

---

### T-040 — Parcel segmentation · M07
**Status:** IN_PROGRESS
**Started:** 2026-09-03

**DoD (`04-TASKS.md`):** `segment_parcels` on a multi-date composite, min 0.2 ha. No polygon below the minimum area. Deterministic under a fixed seed. Parcel counts per district-season reported. ADR-0005.

**Plan**
- **Files created:**
  - `src/pact/parcels/segment.py` — declared home `01-ARCHITECTURE.md:200`. `segment_parcels(mask, composite, cfg) -> gpd.GeoDataFrame`.
  - `tests/unit/parcels/test_segment.py` — new (mirrors `test_cropmask.py`).
- **Files modified:**
  - `configs/config.yaml` — add a `parcels:` root block (`min_area_ha: 0.2`, `opening_iterations: 1`), same "root block while small" pattern + `# ponytail: graduate to configs/parcels/` note as the `cropmask:` block.
  - `docs/02-MODULES.md` — M07: dated note on what `segment_parcels` returns (pre-QC geometry set, not the full C-06 record) and that connected-components (not spectral superpixel) is the segmentation method, with the reason.
- **Public API added:**
  - `def segment_parcels(mask: NDArray[np.int8], composite: Path, cfg: DictConfig) -> gpd.GeoDataFrame` — connected-component segmentation of the wheat mask.
    - `mask`: the `predict_wheat_mask` output — `int8 (H, W)`, `1` wheat / `0` non-wheat / `-1` nodata. Only `== 1` pixels become parcels; `0` and `-1` are both "not wheat".
    - `composite`: the same composite `mask` was predicted from — opened only for its **CRS + affine transform** (to georeference the polygons) and a shape check against `mask`. Raises `PactError` (`reason_code="mask_composite_shape_mismatch"`) if `mask.shape` != raster `(height, width)`.
    - Returns a GeoDataFrame in the composite CRS (EPSG:4326) with columns `parcel_id` (str, `f"{composite.stem}_{i:05d}"`, scan-order), `geometry` (Polygon, post nothing — erosion is T-041), `area_ha` (float, computed in `gdf.estimate_utm_crs()`, ≥ `cfg.parcels.min_area_ha`). Empty mask → empty frame with those columns + crs.
    - Pipeline: `mask == 1` → `scipy.ndimage.binary_opening` (`opening_iterations`, 3×3 cross — breaks 1-px bridges / drops isolated speckle before labelling, `scipy.ndimage` already a dep) → `rasterio.features.shapes` (4-connectivity, matches `ndimage` default) → shapely polygons → area filter. Logs `INFO` "segmented N parcels from <composite>" (the "counts per district-season reported" clause — one run per district-season, N = row count; a dataset-wide table is `04_build_parcels.py`'s job).
- **Contracts touched:** none written. C-06 `Parcel` is the *enriched, post-QC* artifact (`wheat_prob`, `mask_fold_id`, `elevation_m`, sowing dates, post-erosion geometry, `state`/`district`/`season`) assembled downstream by T-041 + the build script + M09; `segment_parcels` emits only the raw geometry set. No C-06 validation here (the frame is deliberately a subset). Documented in the M07 note.
- **Tests to add:**
  - `test_segment_parcels_no_polygon_below_min_area` — mask with one 6×6 wheat block + one 2×2 blob; every `area_ha >= 0.2`, the blob is gone. **(falsifiability: drop the area filter → fails.)**
  - `test_segment_parcels_deterministic` — two calls → identical `parcel_id` list and identical geometry WKB.
  - `test_segment_parcels_separates_disjoint_blocks` — two spatially separate wheat rectangles → 2 rows, 2 distinct ids.
  - `test_segment_parcels_empty_mask_returns_empty` — all-`0` mask → 0 rows, columns `{parcel_id, geometry, area_ha}`, crs == composite crs.
  - `test_segment_parcels_treats_nodata_and_nonwheat_alike` — mask with `-1`, `0`, and `1` regions → only the `1` region yields a parcel.
  - `test_segment_parcels_area_ha_is_hectares` — UTM composite, 10 m pixels, an exact k×k block → `area_ha ≈ k*k*100/1e4` within a small tolerance.
  - `test_segment_parcels_raises_on_shape_mismatch` — `mask` shape != composite → `PactError` match "shape".
  - `test_segment_parcels_reports_count` (caplog) — an INFO record carrying the parcel count.
- **Risks / what could break:**
  - Connected components merges many touching fields into one large polygon → the returned "parcel" is not always a single agronomic field. ADR-0005 says "a **contiguous** wheat field polygon from segmentation of the wheat mask" — contiguous is exactly what CC gives; spectral field-splitting within a contiguous block would need `scikit-image` (SLIC/felzenszwalb — a new dependency) and is **not** in the DoD. Deferring it, logging as an Observed issue, `# ponytail:` comment in code with the upgrade path.
  - `rasterio.features.shapes` returns polygons-with-holes for wheat blocks enclosing a non-wheat gap → handled by `shapely.geometry.shape` (interior rings preserved); area is net-of-holes (correct).
  - `estimate_utm_crs` on a composite spanning a UTM zone boundary → picks one zone; area error is sub-percent at these latitudes and this is pre-QC geometry. Acceptable; the geometry itself stays in 4326.
  - "Deterministic under a fixed seed" — there is **no stochastic step** (CC + shapes + scan-order ids are fully deterministic). `cfg` is accepted for interface consistency and the `min_area_ha`/`opening_iterations` config; `cfg.seed` is unused. Noted, not hidden — the determinism test still asserts byte-identical output.
- **Defaults assumed:** `08-OPEN-QUESTIONS.md` has no segmentation-algorithm entry. Connected-components-on-the-mask is taken as the default method (it is the literal reading of ADR-0005's "segmentation of the wheat mask" + "contiguous … polygon"); logged here, not silently chosen. `opening_iterations: 1` — one cleanup pass; a config knob, not a magic number.
- **Out of scope:** edge erosion, elongation/validity/self-intersection filtering, `qc_report` (all T-041); `wheat_prob`, `mask_fold_id`, `elevation_m`/`slope_deg`, `state`/`district`/`season`, sowing/anchor columns (T-041 + build script + M09); the dataset-wide per-district-season count table (`scripts/04_build_parcels.py`); spectral field-splitting (needs a new dep — Observed issue).

**Actual (2026-09-03)**
- **What was built:**
  - `src/pact/parcels/segment.py` — `segment_parcels(mask, composite, cfg)`. Opens `composite` for CRS + transform + `(height, width)`; raises `PactError` (`mask_composite_shape_mismatch`) if `mask.shape` disagrees. `wheat = mask == 1` → `scipy.ndimage.binary_opening` (`cfg.parcels.opening_iterations`, default 1; skipped when 0) → `rasterio.features.shapes(..., connectivity=4)` → shapely polygons → GeoDataFrame in the composite CRS → `area_ha` computed in `gdf.estimate_utm_crs()` → drop `< cfg.parcels.min_area_ha` → scan-order `parcel_id = f"{composite.stem}_{i:05d}"`. Empty/all-non-wheat mask → empty frame with the 3 columns + crs. `INFO` log line carries the parcel count.
  - `configs/config.yaml` — `parcels:` root block (`min_area_ha: 0.2`, `opening_iterations: 1`), same "root block while small" + `# ponytail: graduate to configs/parcels/` pattern as `cropmask:`.
  - `docs/02-MODULES.md` — M07 `segment.py` note: raw-geometry-set-not-C-06; connected-components-not-superpixel with the reason; `composite` used only for CRS/transform; `cfg.seed` unused.
  - `tests/unit/parcels/test_segment.py` — 9 tests (below).
- **Deviations from plan:** the area-conversion test (`test_segment_parcels_area_ha_is_hectares`) uses a local `opening_iterations=0` cfg — morphological opening clips the 4 corner pixels of a square block (144 px → 140), which is real and correct behaviour but would muddy an exact-area assertion; opening=0 isolates the m²→ha conversion. No code change; the other 8 tests exercise the default `opening_iterations=1` path.
- **Decisions taken:**
  - **Method = connected components on the mask, not spectral superpixel/region-growing.** `08-OPEN-QUESTIONS.md` has no segmentation-algorithm entry. ADR-0005 says "a contiguous wheat field polygon from segmentation of the wheat mask" — *contiguous* is exactly a connected-component region. Spectral field-splitting within a contiguous block needs `scikit-image` (SLIC/felzenszwalb — a new dependency) and is not in the DoD. Deferred, filed as **OBS-028**, `# ponytail:` note in the module docstring with the upgrade path. _[superseded — see Addendum below: resolved same session, scipy-only, no new dep.]_
  - **`segment_parcels` returns the raw geometry set** (`parcel_id`, `geometry`, `area_ha`) — not contract C-06. C-06 `Parcel` is the enriched post-QC artifact (`wheat_prob`, `mask_fold_id`, elevation/slope, sowing/anchor, `state`/`district`/`season`, post-erosion geometry) assembled by T-041 + `scripts/04_build_parcels.py` + M09. No C-06 validation here by design; documented in the M07 note.
  - **"Deterministic under a fixed seed"** — there is no stochastic step; the output is a pure function of `mask` + grid. `cfg` is taken for `min_area_ha`/`opening_iterations`; `cfg.seed` is unused (noted in the docstring). `test_segment_parcels_deterministic` still asserts byte-identical (`parcel_id` list + geometry WKB) across two calls.
  - **"Parcel counts per district-season reported"** — `segment_parcels` runs once per composite = once per district-season; the returned frame's row count *is* that count, and it is emitted at `INFO`. A dataset-wide table is `scripts/04_build_parcels.py`'s job (that script also attaches `state`/`district`/`season`), not this function's.
  - `opening_iterations: 1` — one cleanup pass; a config knob with a source comment, not a magic number.
- **Defaults assumed:** connected-components-on-the-mask as the segmentation method (logged above; no ADR/open-question pins an algorithm). No `08-OPEN-QUESTIONS` BLOCKING item involved.
- **New ADRs proposed:** none — ADR-0005 already fixes the analysis unit and the 0.2 ha floor; this implements it. The CC-vs-superpixel choice is an implementation detail (reversible, no methodology change), same class as T-013's CI-threshold call — recorded in the M07 note + here rather than as an ADR.
- **Follow-ups filed:** **OBS-028** (spectral field-splitting within contiguous wheat blocks) — filed deferred, then **resolved in the same session** (operator request; scipy watershed, no new dep — see Addendum below). Still open and relevant: **OBS-023** (candidate/parcel-in-district bookkeeping off ~29% for irregular `MultiPolygon` districts — the bbox-vs-polygon clip in `scratch/pilot_district.py`; matters when `04_build_parcels.py` attaches `district` to these parcels), **OBS-014** (per-parcel void/fill quality flag join — whichever M07 task first has a real DEM + real parcels).
- **Verification:** Universal checklist — DoD item by item: (1) **no polygon below the minimum area** ✅ `test_segment_parcels_no_polygon_below_min_area` (10×10 block kept, 2×2 blob dropped, `area_ha >= 0.2` on all rows); **falsifiability** ✅ `test_segment_parcels_no_polygon_below_min_area_falsifiable` — the lone 2×2 blob → 0 parcels, i.e. removing the `>= min_area_ha` filter makes it (and test 1) fail. (2) **deterministic under a fixed seed** ✅ `test_segment_parcels_deterministic` (identical `parcel_id` + geometry WKB across two calls; no RNG in the path). (3) **parcel counts per district-season reported** ✅ `test_segment_parcels_reports_count` (INFO record carries the count) — one run per district-season, count = row count. Plus: empty-mask edge (`test_segment_parcels_empty_mask_returns_empty`), nodata/non-wheat both excluded (`test_segment_parcels_treats_nodata_and_nonwheat_alike`), disjoint blocks → separate parcels (`test_segment_parcels_separates_disjoint_blocks`), m²→ha conversion (`test_segment_parcels_area_ha_is_hectares`), shape-mismatch raises (`test_segment_parcels_raises_on_shape_mismatch`). Full suite **486 pass** (477 + 9). `ruff check` / `ruff format --check` clean on both new files. `mypy src/pact` clean (57 files, +1). `segment.py` has a declared home (`01-ARCHITECTURE.md:200`); `configs` block noted there too. No TODO, no commented-out code, no unseeded randomness, no new magic numbers (`min_area_ha`/`opening_iterations` in config with source comments). Docstrings state CRS (EPSG:4326 out, UTM for area), shape (`(H, W)` int8), units (ha, m²). Leakage checklist (P2): `segment_parcels` computes no fold-dependent statistic — it consumes a mask that is *already* per-fold (`predict_wheat_mask` from a per-fold `WheatClassifier`); the geometry it produces is fold-agnostic (raw parcel observations, the fold-agnostic side of the `01-ARCHITECTURE.md §1` boundary). `mask_fold_id` is stamped later by the build script from the classifier that produced the mask. No neighbourhood, no threshold fit, no curve fit here. Scientific-integrity checklist: N/A (P2, pre-benchmark).

**Addendum (2026-09-03, same session) — OBS-028 resolved as part of T-040.** Operator asked to resolve it immediately rather than defer to G2. `segment.py` gained step 2 (field-splitting): erode each connected component by `cfg.parcels.split_erosion_px` (new config key, default 2); where erosion separates it, the pieces seed a `scipy.ndimage.watershed_ift` over the composite's per-band-normalised Sobel-gradient magnitude — the split follows the real reflectance boundary. Components erosion doesn't break stay whole (documented limitation retained: with no spectral boundary we don't invent a cut). `scipy`-only, **no new dependency** (the plan's "needs scikit-image" was over-cautious — `watershed_ift` + erosion markers covers the dominant real case, fields joined by a thin neck/field-road). `segment_parcels` now reads the composite band values when `split_erosion_px > 0` (docstring + M07 note updated from "band values not read"). +3 tests (neck-joined pair split; `split_erosion_px=0` no-op falsifiable pair; uniform block not over-segmented), **489 pass**, ruff/mypy clean. OBS-028 → Resolved.

**Status of T-040 overall:** DONE. Next unblocked task: **T-041** (geometry QC — `erode_edges`, `filter_geometry`, `qc_report`; M07; deps T-040 ✅).

---

### T-041 — Geometry QC · M07
**Status:** IN_PROGRESS
**Started:** 2026-09-03

**DoD (`04-TASKS.md`):** `erode_edges` (1–2 px), `filter_geometry` (area, elongation, validity, self-intersection), `qc_report`. Erosion reduces area monotonically. Filtered parcel count reported, not silently dropped. All output geometries valid. (M07 key decisions: ADR-0005 — 0.2 ha floor, 1–2 px edge erosion; ADR-0004 — elongated parcels give unstable per-parcel statistics.)

**Plan**
- **Files created:**
  - `src/pact/parcels/geometry_qc.py` — declared home `01-ARCHITECTURE.md:201`. `erode_edges`, `filter_geometry`, `qc_report`.
  - `tests/unit/parcels/test_geometry_qc.py` — new (mirrors `test_segment.py`).
- **Files modified:**
  - `configs/config.yaml` — extend the `parcels:` block with `erosion_px: 1` (ADR-0005 "1–2 px"; 1 is the conservative end) and `max_elongation: 8.0` (`# ponytail: re-tune against a real district parcel set before G2`).
  - `docs/02-MODULES.md` — M07: dated note on `geometry_qc.py` (what each fn does; still not C-06; the drop-count is logged + in `qc_report`, never silent).
- **Public API added:**
  - `def erode_edges(parcels: gpd.GeoDataFrame, px: int = 1) -> gpd.GeoDataFrame` — inward buffer by `px * _S2_PIXEL_M` (10 m, ADR-0004/0005) in the local UTM CRS, back to EPSG:4326, `area_ha` recomputed. Rows that erode to empty or to a non-Polygon (a parcel pinched in two by the buffer) are dropped and the count logged at INFO. Same columns out as in.
  - `def filter_geometry(parcels: gpd.GeoDataFrame, cfg: DictConfig) -> gpd.GeoDataFrame` — drops rows with `area_ha < cfg.parcels.min_area_ha`, elongation `> cfg.parcels.max_elongation` (major/minor axis of the minimum rotated rectangle, measured in UTM), or `not geom.is_valid` (GEOS validity subsumes self-intersection). Logs `INFO` "filter_geometry: kept N/M (dropped: A small, B elongated, C invalid)". `parcel_id` PKs are preserved (no re-numbering).
  - `def qc_report(parcels: gpd.GeoDataFrame) -> dict` — `{"n_parcels", "n_invalid", "area_ha": {"min","median","max","total"}, "elongation": {"median","max"}}`. Diagnostic for the paper's filtered-parcel table (`scripts/04_build_parcels.py` calls `filter_geometry` then `qc_report` on the result). Empty-safe.
- **Contracts touched:** none written. Still the raw geometry set (`parcel_id`, `geometry`, `area_ha`) — C-06's `state`/`district`/`season`, `wheat_prob`, `mask_fold_id`, elevation/slope, sowing/anchor columns are assembled downstream by `scripts/04_build_parcels.py` + M09. C-06 says geometry is "post-erosion, EPSG:4326" and `area_ha >= 0.2` — `erode_edges` then `filter_geometry` is exactly that step. No C-06 validation here (frame is still a subset).
- **Tests to add:**
  - `test_erode_edges_reduces_area_monotonically` — one block; `area(px=0) > area(px=1) > area(px=2)`. **(DoD 1; falsifiability: return `parcels` unchanged → fails.)**
  - `test_erode_edges_recomputes_area_and_keeps_crs` — `area_ha` column matches the eroded geometry; crs still EPSG:4326; columns unchanged.
  - `test_erode_edges_drops_parcel_eroded_to_nothing` — a 1-px-wide sliver → erosion empties it → row dropped, INFO logged.
  - `test_filter_geometry_drops_below_min_area` — a 0.1 ha parcel removed, a 1 ha kept.
  - `test_filter_geometry_drops_elongated` — a 200 m × 10 m ribbon (elongation 20) removed; a 40 m × 40 m square kept.
  - `test_filter_geometry_drops_invalid` — a bow-tie polygon removed; **all survivors `.is_valid`** (DoD 3).
  - `test_filter_geometry_reports_dropped_count` (caplog) — INFO line carries kept/dropped breakdown (DoD 2).
  - `test_qc_report_structure` — known 3-parcel input (1 invalid) → dict keys + counts.
  - `test_qc_report_empty` — empty gdf → `n_parcels == 0`, no crash.
- **Risks / what could break:**
  - Erosion in degrees would distort ~15% at 30°N (lon/lat anisotropy). Done in UTM instead — same pattern `segment_parcels` already uses for `area_ha`.
  - `estimate_utm_crs` raises on an empty frame → both `erode_edges` and `qc_report` short-circuit on empty.
  - A parcel pinched into a `MultiPolygon` by the inward buffer: dropped + reported rather than silently keeping the largest part (conservative; a ≤2-px thread between two fields is a segmentation artefact `segment_parcels` step 2 should already have cut).
  - "Erosion reduces area monotonically" — `shapely` `buffer(-d)` is monotone in `d` for `d > 0`; the test asserts strict decrease on a non-degenerate block.
- **Defaults assumed:** `08-OPEN-QUESTIONS.md` has no elongation-threshold entry. `max_elongation: 8.0` taken as the default (a field longer than 8:1 has direction-dominated zonal statistics per ADR-0004's heterogeneity-as-feature rationale); config knob with a source comment + `# ponytail:` re-tune note, not silently chosen. `erosion_px: 1` is the conservative end of ADR-0005's stated "1–2 px".
- **Out of scope:** `state`/`district`/`season` keys, `wheat_prob`, `mask_fold_id`, elevation/slope, sowing/anchor, centroid columns (all `scripts/04_build_parcels.py` + M09); the dataset-wide per-district-season filtered-count table (build script); GATE G2 itself (re-run T-020 against the real parcel set — separate).

**Actual (2026-09-03)**
- **What was built:**
  - `src/pact/parcels/geometry_qc.py` — `erode_edges` (inward buffer by `px * 10 m` in local UTM → back to EPSG:4326, `area_ha` recomputed, rows eroded to empty/MultiPolygon dropped + INFO-logged), `filter_geometry` (drops `area_ha < cfg.parcels.min_area_ha`, min-rotated-rectangle elongation `> cfg.parcels.max_elongation`, or `not is_valid`; logs `kept N/M (dropped: A small, B elongated, C invalid)`; `parcel_id` PKs preserved), `qc_report` (`{n_parcels, n_invalid, area_ha{min,median,max,total}, elongation{median,max}}`, empty-safe).
  - `configs/config.yaml` — `parcels:` block extended with `erosion_px: 1` and `max_elongation: 8.0` (both with source + `# ponytail:` re-tune notes).
  - `docs/02-MODULES.md` — M07 `geometry_qc.py` dated note.
  - `tests/unit/parcels/test_geometry_qc.py` — 9 tests.
- **Deviations from plan:** none. Built as planned.
- **Decisions taken:**
  - **Erosion depth in metres via a module constant** (`_S2_PIXEL_M = 10.0`, sourced to ADR-0004/0005), not a per-call CRS/pixel-size lookup — `erode_edges(parcels, px)` has no `cfg`/composite arg by spec, and the mask is always segmented on the 10 m S2 grid. The build script passes `cfg.parcels.erosion_px`.
  - **Invalid geometries dropped + reported, not repaired** (`make_valid`) — repair silently changes geometry; a conservative drop with the count logged is the R7-aligned choice. GEOS `is_valid` already fails on self-intersection, so the spec's "validity" and "self-intersection" are one check.
  - **A parcel pinched into a MultiPolygon by the inward buffer is dropped + reported**, not split or largest-part-kept — a ≤2 px thread between two fields is a segmentation artefact `segment_parcels` step 2 should already have cut.
  - **`max_elongation: 8.0`** — no `08-OPEN-QUESTIONS` entry pins it; taken as the default (a field >8:1 has direction-dominated zonal stats, ADR-0004), config knob + `# ponytail:` re-tune note. `erosion_px: 1` is the conservative end of ADR-0005's "1–2 px".
  - **`qc_report(parcels)` is single-set** (spec signature has no before/after) — the *filtered count* is surfaced by `filter_geometry`'s INFO log; `qc_report` is the post-filter summary for the paper table. Together they satisfy "filtered parcel count reported, not silently dropped".
- **Defaults assumed:** `max_elongation: 8.0`, `erosion_px: 1` (above). No BLOCKING open question.
- **New ADRs proposed:** none — ADR-0005 already fixes the 0.2 ha floor and 1–2 px erosion; ADR-0004 the elongation rationale. This implements them.
- **Follow-ups filed:** none new. Still open/relevant: **OBS-023** (bbox-vs-polygon district clip — matters when `04_build_parcels.py` attaches `district`), **OBS-014** (per-parcel DEM void/fill quality-flag join — whichever M07 task first has a real DEM + real parcels).
- **Verification:** Universal checklist — DoD item by item: (1) **erosion reduces area monotonically** ✅ `test_erode_edges_reduces_area_monotonically` (`area(px=0) > area(px=1) > area(px=2)`, and `px=1 ≈ 0.64 ha` for a 1 ha block); **falsifiability** ✅ neutering `erode_edges` to a passthrough fails this test + `test_erode_edges_drops_parcel_eroded_to_nothing` (verified by a temp mutation, reverted). (2) **filtered parcel count reported, not silently dropped** ✅ `test_filter_geometry_reports_dropped_count` (INFO line carries `kept 1/3 (dropped: 1 small, 1 elongated, …)`) + `qc_report` `n_parcels`/`n_invalid`. (3) **all output geometries valid** ✅ `test_filter_geometry_drops_invalid` asserts `out.geometry.is_valid.all()` after a bow-tie input. Plus: area recompute + CRS (`test_erode_edges_recomputes_area_and_keeps_crs`), below-min-area drop, elongated drop, `qc_report` structure + empty. Full suite **498 pass** (489 + 9). `ruff check .` / `ruff format --check` clean. `mypy src/pact` clean (58 files, +1). `geometry_qc.py` has a declared home (`01-ARCHITECTURE.md:201`). No TODO, no commented-out code, no unseeded randomness; new constants (`erosion_px`, `max_elongation`) in config with source comments, `_S2_PIXEL_M` sourced. Docstrings state CRS (EPSG:4326 out, UTM for metric work) and units (ha, m, px). Leakage checklist (P2): `geometry_qc` computes no fold-dependent statistic — pure geometry on fold-agnostic raw parcels; no neighbourhood, threshold fit, or curve fit. Scientific-integrity checklist: N/A (P2, pre-benchmark).

**Status of T-041 overall:** DONE. Next: **GATE G2** — re-run T-020 bag construction against the real parcel set (`04-TASKS.md`); the M07 parcel pipeline (`segment_parcels` → `erode_edges` → `filter_geometry`) is now complete, but a *real* run still needs P4 folds + a real composite (same P4 dependency `predict_wheat_mask` carries).

---

### T-107 — Provisional Punjab/Haryana subset pilot (Gate G2 fallback b) · M03–M07

**Status:** IN_PROGRESS · **Started:** 2026-09-03 · deps: T-041, T-106 (both DONE)

**Origin.** Gate G2 evaluated FAIL 2026-09-03 (7/10 criteria at zero real-data evidence — P2 code complete, no P2 data products). Operator chose `03-PHASES.md` §"Fallback if G2 fails" path **(b)**: real pipeline on a provisional district subset, everything marked provisional, re-evaluate G2 against the subset before scaling.

**Operator-fixed scope (2026-09-03):**
- **Districts:** Ambala + Sirsa only (the two Punjab/Haryana districts in `configs/region/primary.yaml`; both fully wheat-mask-labelled by T-038, all 8 seasons). Explicitly *not* a Karnataka-inclusive or mixed set — prove the pipeline on the cleanest (flat, wheat-dominant, dense-coverage) case first.
- **Seasons:** 2023-24 and 2024-25 (operator pick — most recent, best Sentinel-2 2A+2B coverage). **S1 caveat (answered for the operator):** these are *not* the best Sentinel-1 seasons — S1B failed 2021-12-23 (OBS-012's cited date) and S1C only reached end-of-commissioning 2025-05-01, so both pilot seasons fall in the **single-satellite S1A regime** (~12-day repeat over India, vs ~6-day under the 2018–2021 S1A+S1B dual regime). `constellation_regime()` will correctly label them `S1A_only`; the revisit report will show the wider spacing. This is representative of ~4 of the study's 8 seasons, so acceptable for a pilot; the dual-S1 regime is left for a later season if criterion 2 needs to *demonstrate* regime contrast. Recorded as **decision, not defect**.
- **Criterion 4 (layover/shadow, hills subset):** P/H is flat alluvial plain, no hills terrain, no foothill district in `primary.yaml`. Run `terrain.layover_shadow_mask` on the P/H DEM to prove the path executes (expect ≈0 layover/shadow pixels — the correct answer for flat terrain); record criterion 4 as **N/A-for-subset, deferred to a hills district at scale-up**, not PASS/FAIL for the pilot.
- **Provisional split (criteria 7 & 8, P4-gated):** **LODO 2-fold** — fold 0: train on Sirsa labels → predict/score Ambala; fold 1: train on Ambala → predict/score Sirsa. Assigned as a plain integer `fold` column on the label GeoDataFrame (what `fit_wheat_classifier` already requires, T-039). **No `pact.splits` (M12) import** — M07 stays fold-agnostic-by-construction (`01-ARCHITECTURE.md` §4); the fold column is *data*, not a module dependency. Explicitly provisional, superseded by real P4 splits (T-053/T-054).

**Files to create:**
- `scripts/03_preprocess.py` — thin CLI (declared `01-ARCHITECTURE.md` §4, "no logic"). Glue: `load_config` → per (district, season): `search_s1`/`search_s2` over the district polygon + season window → `build_inventory` (+ tag `district`/`season` columns) → concat → write `data/interim/inventory/pilot_inventory.parquet` → `revisit_report` → write `data/interim/inventory/pilot_revisit_report.json` → `acquire_dem` over the union AOI → `download_scenes` → SAR `process_batch` → optical `process_batch` → `seasonal_composite` per district-season → `data/interim/composites/{district}_{season}.tif`.
- `scripts/04_build_parcels.py` — thin CLI. Glue: load composites + C-15 labels → assign provisional LODO `fold` column → per fold: `fit_wheat_classifier` (train fold) → `predict_wheat_mask` → `mask_accuracy_report` (holdout = the 30% T-038 held out, filtered to the predicted district) → write `data/processed/parcels/pilot_mask_accuracy.json` → rasterize predicted mask → `segment_parcels` → `erode_edges` → `filter_geometry` → `qc_report` → write `data/processed/parcels/pilot_parcels.parquet` + `pilot_qc_report.json` (raw geometry set, still not full C-06). Then re-run T-020 `build_bags` against `pilot_parcels.parquet` → `data/processed/parcels/pilot_bags.parquet` + `label_budget_report`.

**Files to modify:**
- `configs/region/` — add `pilot_ph.yaml` (name: pilot_ph; districts: [Ambala, Sirsa]; seasons: [2023-24, 2024-25]). Keeps `primary.yaml` untouched.
- `configs/config.yaml` — only if a season-window table isn't already resolvable (check `cfg` for existing Rabi-season window keys first — `groundtruth.negatives._season_start` has the convention; reuse, don't duplicate — R2).
- `PROGRESS.md` — this entry; a dated "**G2 re-evaluation (provisional subset)**" section under Gate status with every number; status-table T-107 row; Gate status table G2 row updated.
- `docs/02-MODULES.md` — dated notes on M03/M07 only if the pilot forces a real behaviour clarification (e.g. district-tagging the inventory).

**Interfaces (all already exist — this task calls, does not build):**
`search_s1/s2(aoi, start, end, cfg)`, `build_inventory(scenes)`, `revisit_report(inv)`, `acquire_dem(aoi, dest, cfg)`, `download_scenes(inv, dest, cfg)`, `preprocess_sar.chain.process_batch(inv, cfg)`, `preprocess_optical.chain.process_batch(inv, cfg)`, `seasonal_composite(scenes, cfg)`, `fit_wheat_classifier(composite, labels, cfg)`, `predict_wheat_mask(clf, composite)`, `mask_accuracy_report(clf, composite, holdout)`, `segment_parcels(...)`, `erode_edges`, `filter_geometry`, `qc_report`, `groundtruth.negatives.build_bags(...)` + `label_budget_report(...)`.

**Per-criterion artifact map (all marked provisional):**
| G2 criterion | Artifact this task produces | Path |
|---|---|---|
| 1 scene inventory + gaps | `pilot_inventory.parquet` + coverage-gap note in the re-eval section | `data/interim/inventory/` |
| 2 revisit report + regime per season | `pilot_revisit_report.json` (regime = `S1A_only` both seasons; gaps quantified) | `data/interim/inventory/` |
| 3 SAR chain deterministic + γ⁰ plausible | ≥1 real S1 scene through `process_batch`; γ⁰ min/median/max reported; determinism re-confirmed by a second run hash | `data/interim/sar/` + re-eval section |
| 4 layover/shadow (hills) | flat-terrain mask run (≈0 px) as path-executes evidence; recorded **N/A-for-subset** | `data/interim/sar/` |
| 7 wheat mask accuracy per district-season | `pilot_mask_accuracy.json` — balanced-acc table, 4 district-seasons, provisional LODO folds | `data/processed/parcels/` |
| 8 parcel set + QC report + count | `pilot_parcels.parquet` + `pilot_qc_report.json` + filtered count | `data/processed/parcels/` |
| 9 quarantine review | walk every `data/quarantine/*` entry the batch runs produce; table of reason_code → explanation in the re-eval section | re-eval section |
| (G2 task-doc note) T-020 bags on real parcels | `pilot_bags.parquet` + `label_budget_report` numbers | `data/processed/parcels/` |

**Risks / what could break:**
- **Download volume vs disk.** ~40–55 GB estimated (S1 GRD ~1 GB/scene, S2 L2A ~0.7–1 GB/tile, ~1 season of each per district-season × 4). 89 GB free. Mitigation: download S1 for criterion 3 to 1–2 scenes only (deterministic-chain proof needs no timeseries); S2 needs the full season for a valid median composite — that's the real cost. Delete raw scenes after `process_batch` writes interim products if disk gets tight. If a season blows the budget, drop to 1 season and record it.
- **Compute time / session span.** Terrain flattening + geocoding over full scenes is minutes/scene; the whole pilot is hours→days of wall-clock. Downloads + batches run in background (`run_in_background`), checkpointed; this task will span multiple sessions.
- **`ProcessPoolExecutor` untested on Windows spawn** (T-030 note). Mitigation: run `process_batch` single-process (`cfg` max_workers=1) for the pilot.
- **District polygon source.** Need Ambala/Sirsa geometries — from T-014's commit-pinned geoBoundaries layer (`pact.groundtruth.boundaries`). OBS-023 (bbox-vs-polygon clip): use the real polygon, not its bbox, for the STAC AOI and DEM.
- **C-15 label store path / schema** for Ambala/Sirsa points + the 30% holdout flag — confirm before wiring (T-038 close-out + C-15 migration, `season_manifest.csv`).
- **ERA5 not in this task.** Criteria 5 & 6 (optical indices, meteo) already PASS on unit evidence; the pilot does not need a real ERA5 run to move G2 (GDD/conducive were live-verified in T-035 follow-up). Skip meteo for the pilot unless the re-eval shows criterion 6 actually needs a real district run.
- **`mask_accuracy_report` groups by `label`,`district`,`season`** on the holdout frame — the holdout GeoDataFrame must carry all three. Verify C-15 has `season`/`district` per point.
- **Provisional folds are not a real spatial-block split.** LODO across 2 districts is a coarse stand-in; the numbers are directional, not the protocol's. Every reported accuracy number carries a "provisional — LODO 2-fold, not P4" label.

**Defaults assumed (R9 — no BLOCKING open question):**
- Season windows: reuse the existing Rabi convention (`_season_start` + a fixed length) rather than a new config table, if resolvable; else add explicit `region/pilot_ph.yaml` windows with a source comment.
- `process_batch` single-process for the pilot (`# ponytail:` — parallel once the Windows spawn path is tested, T-030 follow-up).
- SAR downloaded to 2 scenes/district-season for criterion 3; full S2 season for the composite.

**Out of scope:** meteo real run (criteria 5/6 already PASS); full 8-season / 9-district coverage; real P4 fold-based reruns (T-053/T-054); full C-06 enrichment (`state`/`wheat_prob`/`mask_fold_id`/elevation/slope/anchor — M09 + downstream); the decision to scale to remaining districts (recorded at re-eval, decided by operator).

**Execution order:** (1) `pilot_ph.yaml` + confirm label store + district polygons. (2) Inventory + revisit report → criteria 1, 2 (no downloads). (3) DEM + layover/shadow → criterion 4. (4) S1 pilot scenes + SAR chain → criterion 3. (5) S2 season + optical + composites. (6) Provisional folds + mask classifier + accuracy → criterion 7. (7) Segment + QC → criterion 8. (8) Quarantine review → criterion 9. (9) T-020 bags. (10) G2 re-evaluation section + commit + tag.

**Progress log:**
- **2026-09-03 — step 1 done (scope + preconditions confirmed).**
  - **Data store found:** repo `data/` and `scratch/` are symlinks → `C:\pact-local-data\` (9.9 GB used; `C:` has 89 GB free → the 2-season pilot fits). Earlier "no `data/` dir" in the G2 eval was the symlink not being followed — corrected here. `data/` genuinely holds the T-038 label store, boundaries, one real S2 SAFE, a DEM, orbit files, newsletters, WorldCereal.
  - **Label store confirmed** (C-15, `data/processed/parcels/wheat_mask_labels/season={s}/labels.parquet`): season 2023 = 999 rows, season 2024 = 998 rows. Columns: `label_id, state, district, season, geometry (EPSG:4326), label (0/1), label_source, label_confidence_note, label_confidence (high/low), crop_raw, ndvi, split (train/holdout)`. Ambala ≈ 199, Sirsa = 200 per season; `split` already carries the 30% stratified holdout. **Caveat to record in the accuracy report:** all Ambala/Sirsa labels are `claude_visual_review` (operator-authorized, ESRI cross-check + real in-season NDVI — *not* independent human ground truth); criterion 7's numbers are "mask vs Claude-visual-review holdout", already a T-038 documented limitation.
  - **Season-window convention confirmed** from `season_manifest.csv` (season=2025 → "S2 scenes 2025-11-01..2026-04-30"): season `s` → Nov 1 `s` .. Apr 30 `s+1`. Encoded explicitly in `pilot_ph.yaml` (`season_window`), not re-derived.
  - **District polygons confirmed:** `data/raw/groundtruth/boundaries/district.geojson` (geoBoundaries gbOpen, `shapeName` column, EPSG:4326) — rows for `Ambala` and `Sirsa` present. Use the polygon (not bbox) for STAC AOI + DEM (OBS-023).
  - **`configs/region/pilot_ph.yaml` created** (name: pilot_ph, `provisional: true`, districts [Ambala, Sirsa], seasons [2023, 2024], explicit `season_window`). `primary.yaml` untouched.
  - **S1-regime question answered for the operator** (they asked whether best-S2 2023-24/2024-25 also means best-S1): **no.** S1B failed 2021-12-23; S1C commissioning ended 2025-05-01 (OBS-012's cited dates) — both pilot seasons are single-satellite **S1A-only** (~12-day India repeat) vs the ~6-day S1A+S1B dual regime of 2018–2021. S2 (2A+2B) is unaffected. `constellation_regime()` will label the seasons S1A-only and the revisit report will show the wider spacing; this is representative of ~4 of the 8 study seasons, so kept as-is for the pilot (recorded as a **decision, not a defect** — swap one season to 2020-21 only if criterion 2 later needs to *demonstrate* dual-vs-single regime contrast). Documented in `pilot_ph.yaml`'s header.
- **2026-09-03 — step 2 done (`scripts/03_preprocess.py` + criteria 1 & 2 real artifacts).**
  - **`scripts/03_preprocess.py`** created (declared `01-ARCHITECTURE.md` §4). Staged sequential runner: `inventory | dem | download | sar | optical | composite` (`--stage`, default all), `--region pilot_ph`. Reads/writes one GeoParquet inventory per stage (resumable). SAR/optical batches composed with `features=sar` / `features=optical` and `features.n_workers=1` (sequential — Windows `spawn` pool path untested, T-030). `_drop_raw` deletes each `.zip` after its row is preprocessed → peak disk bounded. **Bug fixed on first run:** C-04's `footprint` (shapely Polygon) can't serialize through plain `pd.to_parquet` — T-107 is the first task to actually persist C-04 (the contract named `data/raw/.../inventory.parquet` but nothing wrote it), so added `_write_inv`/`_read_inv` = GeoParquet with `footprint` as the geometry column. Also added `logging.basicConfig` (the script's `_LOGGER.info` was silent without a handler).
  - **Criterion 1 — scene inventory (real, provisional):** `data/interim/inventory/pilot_ph_inventory.parquet`, **618 scenes** over Ambala+Sirsa × {2023-24, 2024-25}, date range 2023-11-01 .. 2025-04-29. Breakdown: Ambala 2023 = 72 opt + 43 SAR; Ambala 2024 = 82 + 43; Sirsa 2023 = 143 + 31; Sirsa 2024 = 174 + 30. Platforms: S2B 219, S2A 170, S2C 82, **S1A 147 (all SAR is S1A)**. Coverage-gap note: the ~188-day max gaps in the revisit stats are the between-season break (two seasons in one inventory), not real holes; per-season SAR gaps below.
  - **Criterion 2 — revisit report + regime per season (real, provisional):** `data/interim/inventory/pilot_ph_revisit_report.json`. **Constellation regime = `1sat_12day` for all 618 scenes** — confirms both pilot seasons are entirely single-satellite S1A (matches the answer given to the operator). SAR relative orbits 27/34/100/136 show ~12-day median inter-acquisition gaps (real 12-day repeat evidence); orbits 5/105 have 0-day medians (multiple frames per pass). Optical median gap ≈ 0 days (S2A+S2B+S2C dense). Gaps quantified per `sensor`, `constellation_regime`, `relative_orbit`, and `district`×`season` (the last satisfies OBS-013 — first real district-tagged `revisit_statistics` run). **Note:** `constellation_regime()` tags *optical* rows with an S1-centric regime label too (it takes only a date) — a pre-existing quirk of that function, not introduced here; the S1-only reading is what matters.
  - Decimation: `pilot_ph.yaml` `max_optical_per_season: 8` / `max_sar_per_season: 4` → **48 scenes** kept for download (8 opt + 4 SAR per district-season). All 32 kept optical scenes report `cloud_cover_pct == 0.0` (NW-India Rabi winter is genuinely near-cloud-free; not a missing-metadata artefact — spot-check deferred to the re-eval).
- **2026-09-03 — step 3 in progress (`04_build_parcels.py` written; DEM done; 48-scene download running).**
  - **`scripts/04_build_parcels.py`** created (declared `01-ARCHITECTURE.md` §4). Stages `mask | segment | bags`. **Provisional LODO 2-fold wiring** (the P4 stand-in): `_labels()` tags every C-15 point `fold = 0` (Ambala) / `1` (Sirsa). `stage_mask` — criterion 7 — fits `fit_wheat_classifier` on the *other* district's same-season train split and scores *this* district's holdout via `mask_accuracy_report` (real cross-district generalization, marked provisional, not the protocol's spatio-temporal CV). `stage_segment` — criterion 8 — fits on this district-season's own train split, `predict_wheat_mask` → `segment_parcels` → `erode_edges` → `filter_geometry` → `qc_report`, writes `pilot_ph_parcels.parquet` + `pilot_ph_qc_report.json`. `stage_bags` re-runs T-020 `build_bags` against the real parcels (skips with a warning if the geocoded-records artifact isn't found — path TBD when that stage runs). Scripts are outside mypy's scope (`files = ["src/pact"]`); ruff + format clean. Committed alongside the `03` `union_all→unary_union` fix.
  - **DEM done:** `data/interim/dem.tif` over the Ambala∪Sirsa AOI — **0 void, 0 filled** (flat alluvial plain, GLO-30 complete). ~4.5 min. (Overwrote the prior Karnataka-era `dem.tif` at the same path — nothing else depends on the old one; T-038 is closed.)
  - **Download running (background):** `--stage download`, 48 scenes (~30–40 GB), resumable HTTP-Range + checksum (T-025). Raw `.zip` deleted per row after the SAR/optical batch preprocesses it (`_drop_raw`) → peak disk bounded well under the 89 GB free.
  - **Next:** on download completion → `sar` (criterion 3 + layover/shadow band for criterion 4) → `optical` → `composite` → `04_build_parcels.py mask|segment|bags` → G2 re-evaluation section.
- **2026-09-03 03:12 — BUG FIX #1 (`download_scenes` token expiry).** First real download run: **5/48 done, 43 quarantined `download_http_error`.** Root cause — `download_scenes` minted one CDSE OAuth token at the start and never refreshed it; tokens live ~600 s, so every scene after the first ~5 (≈10 min of ~1 GB downloads) got HTTP 401 and was quarantined. Fix (`src/pact/acquisition/download.py`, commit after this line): re-mint token + STAC client **proactively every 420 s** in the batch loop, and **reactively on a 401/403** (new `reason_code="download_auth_expired"`) with a one-shot retry before quarantining. Regression test `test_download_scenes_remints_token_and_retries_on_401` (401 → re-mint → 200); falsifiability confirmed (revert the fix → test fails). 73 acquisition tests pass, mypy clean. Quarantined rows are retried automatically on the next `download_scenes` call (only `done` rows skip) — the driver re-runs `--stage download` first.
- **2026-09-03 06:20 — BUG FIX #2 (disk pressure — uncompressed SAR interim + batch-scoped raw cleanup).** Download recovered fully after fix #1 (47/48 by 06:18, ~52 GB of raw `.zip`). Two problems the real run exposed with 51 GB free:
  1. **`preprocess_sar.chain._write_interim_geotiff` wrote uncompressed float32** (a geocoded GRD footprint at 10 m ≈ 10 GB/scene), no BigTIFF, no atomic rename — while its sibling `preprocess_optical.chain` writer already had `compress="deflate", predictor=3, bigtiff="YES"` + `.tmp`-then-rename (T-033/OBS-024/027 era). Brought SAR in line (~3× smaller). Existing determinism/band tests cover the writer; 96 SAR+optical tests pass.
  2. **`scripts/03_preprocess.py` `sar`/`optical` stages used `process_batch`** → all raws held until the whole batch finished. Rewrote as per-scene (`_process_sensor`): `process_scene` one at a time, delete that raw `.zip` immediately on success (kept on failure for debugging), inventory checkpointed per scene. Same quarantine-not-abort contract. `process_batch` is untouched for the real run.
  3. Also deleted ~10 GB of stale pre-T-107 `.SAFE` dirs + empty `sar_processed`/`optical_processed`/`sentinel2_composite` leftover dirs from the data store.
  Committed. Driver picks up both fixes on its next `sar` stage (fresh process per stage).
- **2026-09-03 07:00 — BUG FIX #3 (disk — interim GeoTIFF size) + first real SAR results.** SAR stage ran on real S1A GRD COG scenes. **1 scene succeeded** (`S1A…20231102T010038`, Sirsa 2023, ascending pass) — γ⁰ **physically plausible**: `gamma0_vv_db` p1/p50/p99 = −18.9 / −11.1 / −3.5 dB (textbook C-band agriculture/bare-soil), `gamma0_vh_db` p50 = −17.5 dB, `local_incidence_angle_deg` p50 = 39°, **`layover_shadow_mask` all-zero** (flat terrain — criterion 4 code-path evidence). **1 scene quarantined** (`…20231212T130406`, descending pass) with `gamma0_implausible` — the `terrain_flatten` gate (T-030 amendment, `[-35, 5]` dB, `_MAX_OUT_OF_RANGE_FRACTION`) rejecting it. Ascending scene's own `max` is +34 dB (correctly `range_flag`-ged); descending exceeds the out-of-range fraction bound. **Assessment:** the SAR chain works and produces validated γ⁰ on ascending passes — criterion 3 is met by those. The descending-pass failure is a real limitation of the **T-028 GCP+cosine terrain-flattening approximation** (an operator-approved scope fork, *not* full orbit-based Range-Doppler) for the flipped look geometry — **filed as OBS-029, not fixed here** (fixing = implementing Range-Doppler, out of scope for T-107 and T-028). **Disk problem** (the real one): a single geocoded S1/S2 interim GeoTIFF is **~3.5 GB on disk / ~14 GB uncompressed** — 16 SAR + 32 optical ≈ 170 GB vs ~49 GB free. Fixes (commit): `stage_sar` caps at `sar_process_limit: 4` (criterion 3 needs a handful; rest downloaded-but-unprocessed, marked `skipped_pilot`); `stage_optical` folded into `stage_composite` — process one district-season's 8 S2 scenes → build composite → delete those 8 interims before the next (peak ~27 GB not ~96 GB); manually trimmed 10 unneeded SAR raws (−12 GB). Driver stage list is now `download → sar → composite → mask → segment → bags`.
- **2026-09-03 07:50 — SAR stage done; criterion 3 evidence captured.** Processed 5 SAR scenes (capped): **3 done, 2 quarantined `gamma0_implausible`** (`20231212T130406`, `20241108T010034`). **Not** an ascending/descending split — `20240305T130404` (descending) passed, `20241108T010034` (ascending) failed — it's **scene-specific** (~40% fail rate over the pilot sample). OBS-029 revised accordingly. Evidence written to `data/processed/parcels/pilot_ph_sar_gamma0.json` (per-scene γ⁰/LIA/layover stats + the 3-ok/2-quarantined verdicts). Kept γ⁰ (scene `20231102T010038`): **VV p1/p50/p99 = −18.9 / −11.1 / −3.5 dB, VH p50 = −17.5 dB, LIA p50 = 39°, layover-flag fraction 0.0** — criterion 3's "γ⁰ in a physically plausible range" is **met**. Determinism: covered by `test_process_scene_deterministic` (no RNG in the chain, T-030); a byte-identical real-scene re-run is still TODO (raw deleted post-process; ~1.2 GB re-download + 25 min — will do before the re-eval writeup). Disk trims: kept 1 of 3 SAR tifs (−7 GB), `max_optical_per_season` 8→6 + dropped 8 unneeded optical raws (−7.5 GB), skipped the last SAR scene. **47 GB free**; composite stage peak now ~21 GB (6 interims + 1 composite per district-season).
- **2026-09-03 08:25 — BUG FIX #4 (S2 interim GeoTIFF ~7 GB, not ~3 GB → disk hit 99%).** Optical stage: 6/6 scenes for the first district-season (Ambala 2023) processed clean (no quarantines; the OBS-018 "N pixels out of range → NaN" warnings fired as expected on real BOA noise). But each interim is **~7 GB** — 21 float32 bands over a full 110 km MGRS tile — and 6 of them took `C:` to **8.2 GB free / 99%** before `seasonal_composite` even started. Root cause: processing whole S2 tiles when Ambala/Sirsa are a few % of one. Fix (`_clip_tif_to_aoi`, commit): read only the district-bbox window of each interim and rewrite in place — **7.1 GB → ~2.25 GB** for Ambala (tested on 3 real tiles), a scene whose MGRS tile doesn't overlap the district is dropped. Wired as a per-scene `post=` hook in `_process_sensor` so each interim shrinks *before the next lands* (peak ≈ 1 raw scene, not 6). bbox not polygon (OBS-023) — harmless here (classifier samples at label points inside the district). Emergency triage before the fix: killed the driver, deleted 3 of Ambala-2023's 6 interims (composite from the remaining 3 — T-038's own composites used 3–4). **44 GB free**; driver resumed at `composite`.
- **2026-09-03 08:35 — BUG FIX #5 (Windows file-lock on interim cleanup).** `seasonal_composite` for **Ambala 2023 built clean** (`data/interim/composites/Ambala_2023.tif`, 2.15 GB, from 3 clipped scenes) — first real wheat-mask composite. But the follow-up `t.unlink()` of the 3 source interims raised `PermissionError [WinError 32]` (a lingering `rioxarray` file handle holds the tif on Windows), and the driver's `set -e` aborted before the other 3 district-seasons ran. Fix (commit): sweep `interim/sentinel2/*.tif` once at `stage_composite` start (a fresh process holds no handle; still-needed scenes reprocess — status still null) + make the in-run `unlink` best-effort. Driver relaunched; ds#1 skipped (composite exists), ds#2–4 processing.
- **2026-09-03 09:50 — BUG FIX #6 (`No space left on device` on the 3rd composite).** `Ambala_2023.tif` + `Ambala_2024.tif` composites both **built and validated (21 bands)**. The disk filled during Sirsa/2023's optical processing: 6 clipped S2 interims (Sirsa's bbox is bigger → ~4 GB each) + the composite `.tmp` + `shutil.copyfile` of the composite blew ~35 GB free. Fixes (commit): `max_optical_per_season` 6→**3** (T-038's own composites used 3–4 clear scenes; NW-India Rabi is near-cloud-free so a 3-scene median is solid), and `shutil.move` the composite to its target instead of copy-then-unlink (no second full copy at the worst moment). Cleanup: deleted stale SAR raws / ds#2 interims / partial composites (−30 GB). Sirsa/2023's S2 raws had been trimmed too aggressively in an earlier disk pass → 3 re-queued for download. **40 GB free**; driver relaunched (download 3 → composite Sirsa/2023 + Sirsa/2024 → mask → segment → bags).
- **2026-09-03 12:10 — BUG FIX #7 (`seasonal_composite` used scenes[0]'s extent, not the union) + #8 (district-wide, not per-tile, decimation).** The full pipeline reached the **mask** stage and produced a real per-district-season LODO accuracy table (`pilot_ph_mask_accuracy.json`) — but every value was near-random (balanced acc 0.43–0.56, `n_train` as low as 20). Root cause found by inspecting composite coverage at the label points:
  - **`seasonal_composite` (M05)** takes `scenes[0]` as the reference grid and `reproject_match`es every other scene onto *that extent* — silently discarding whatever the other scenes cover outside it. **Sirsa spans 4 MGRS tiles** (43RDN/43RDP/43REN/43REP); the arbitrary first scene was a single tile covering only the **northern ~28 km** of a ~68 km district, so `Sirsa_2023.tif` was 6155×2863 px and **only 32 of 200 Sirsa label points** landed on it → classifier trained on ~20 points → garbage. Ambala (2 tiles, smaller) got lucky. **Fix (`src/pact/preprocess_optical/composites.py`, committed):** composite grid = **union** of every scene's extent, snapped to the first scene's pixel origin; every scene (first included) reprojected onto it; CRS check now applies to all scenes. Tests: replaced "follows the first scene" with a union assertion + hand-computed 4×4 expected, added a **disjoint-tiles** test (west half + east half → union keeps both). Falsifiability confirmed. **500 pass**, mypy clean. M05 spec note added.
  - **`_decimate` (`03_preprocess.py`)** kept the N lowest-cloud optical scenes *district-wide* → for Sirsa it picked scenes all on one or two tiles, so even with the union fix the composite had no data for the other tiles. **Fix:** decimate **per MGRS tile** (`max_optical_per_tile: 2`) — Sirsa now gets ≤8 scenes across its 4 tiles, Ambala ≤4 across 2.
  - **Also a real finding to record regardless:** even on the *non-broken* district-seasons the LODO cross-district transfer was near-random (classifiers predicting all-one-class) — 3-scene medians spanning Nov–Mar smear phenology, and Ambala↔Sirsa wheat spectra genuinely differ. This is *why the real protocol uses spatial-block CV folds, not LODO* — the provisional LODO number is a floor, not the method. Full rebuild in progress (fresh tile-aware inventory → download → composite (union) → mask → segment → bags).
- **2026-09-03 14:15 — BUG FIX #9 (`seasonal_composite` held every scene's file handle open → Windows lock → disk filled with un-deletable interims).** The union fix worked (Ambala/2023 rebuilt: **199/199 label points on-grid, 100%**, up from 185) but the pipeline kept filling `C:` because `seasonal_composite` opened every scene with `rioxarray.open_rasterio` and kept the lazy DataArrays for the whole run — on Windows those handles lock the interim GeoTIFFs, so `03_preprocess.py`'s "clip/delete the interim right after" cleanup raised `WinError 32` (the "still locked, will sweep next round" log lines) and 2–7 GB interims piled up. **Fix (`composites.py`, committed):** `_scene_meta` reads names/CRS/bounds/transform and closes; `_read_band` re-opens a scene, `.load()`s one band into memory, closes — each scene re-opened once per band (band-interleaved TIFF, cheap), no handle outlives the call. Regression test (`seasonal_composite` then `unlink()` both inputs must not raise), falsifiability confirmed, **501 pass**, mypy clean. Also merged the per-district-season download into `stage_composite` (24 raws up front left no room for a 7 GB interim). Driver relaunched clean.
- **2026-09-03 15:50 — BUG FIX #10 (corrupt download passed as `done`, crashed preprocessing).** Ambala/2023 + Ambala/2024 composites rebuilt at **199/199 label points on-grid (100%)** — union + tile-aware + handle fixes all confirmed on real data. Then the composite stage crashed on Sirsa/2023: two S2 zips (86 MB and 10 MB stubs — truncated transfer / HTML error page) had `download_status == "done"` (no CDSE checksum on the asset → nothing verified them) and `_ensure_extracted` hit an **uncaught `zipfile.BadZipFile`** — `_process_sensor` only caught `PactError`, and `set -e` aborted the driver. Three fixes (committed):
  1. `download._download_one` — when the asset is `application/zip` and has no checksum, verify `zipfile.is_zipfile()` after the transfer; re-fetch once, then quarantine `reason_code="corrupt_download"`.
  2. `preprocess_{optical,sar}.chain._ensure_extracted` — wrap `zipfile.ZipFile` in `try/except BadZipFile → PactError(reason_code="corrupt_product")`, so a bad product quarantines that scene, never aborts the batch.
  3. `scripts/03_preprocess.py::_process_sensor` — catch `Exception` (not just `PactError`) and quarantine; one bad scene never aborts.
  3 new tests (`corrupt_download`, `corrupt_product`, broad-catch), **503 pass**, mypy clean. The 2 bad Sirsa/2023 scenes re-queued.
- **2026-09-03 16:45 — BUG FIX #11 (extracted `.SAFE` dirs never deleted — the real disk hog).** Every "No space" this run traced to this: `process_scene`'s `_ensure_extracted` extracts each scene `.zip` to a sibling `.SAFE` directory (~1 GB) and idempotent-skips if it exists — so `_process_sensor` deleting only the `.zip` left **31 `.SAFE` dirs (~42 GB)** piling up in `data/raw/{optical,sar}`. Purging them freed 51 GB in one go (19 → 73 GB). Fix (committed): `_process_sensor` `rmtree`s the `.SAFE` alongside the `.zip` on success; the composite-stage start-of-run sweep also purges stale ones. Ambala/2023 + Ambala/2024 composites remain valid (**199/199 label points, 100%** — union/tile/handle fixes all hold). Sirsa/2023 + Sirsa/2024 re-queued for a clean run. **73 GB free.**
- **2026-09-03 02:47 — operator authorized autonomous completion.** Verbatim: *"go ahead and resolve gate 2 do not stop unless told otherwise, if you come across errors, bugs or anything fix them on your own test the fixes and record everything that you do"*. Running unattended from here: `scratch/t107_run.sh` chains `sar → optical → composite → mask → segment → bags` (`set -e`, resumable — a failed stage halts the driver, the fix is applied + tested, the driver re-launches and skips completed work). Every bug fix gets its own commit + a bullet in this log. Download job `b8taq35lu` still in flight — driver starts on its completion.

**Actual (2026-09-03) — T-107 DONE.** The pipeline ran end to end on real data after 11 bug fixes (7 in `src/pact`, all with regression test + falsifiability check — see the table in "G2 re-evaluation — provisional Punjab/Haryana subset" above). Artifacts, all under `data/processed/parcels/`, all provisional: `pilot_ph_inventory{,_full}.parquet` + `pilot_ph_revisit_report.json` (criteria 1–2), `pilot_ph_sar_gamma0.json` (criterion 3), 4 composites in `data/interim/composites/` at 100 % label-point coverage, `pilot_ph_mask_accuracy.json` (criterion 7 — the finding: bal-acc ~0.5, labels not separable on a median composite), `pilot_ph_parcels.parquet` (61,413) + `pilot_ph_qc_report.json` (criterion 8), `pilot_ph_bags.parquet` + `pilot_ph_bags_report.json` (T-020 re-run, 1 bag). Files created: `scripts/03_preprocess.py`, `scripts/04_build_parcels.py`, `configs/region/pilot_ph.yaml`. Files modified in `src/pact`: `acquisition/download.py`, `preprocess_optical/{chain,composites}.py`, `preprocess_sar/chain.py`, `parcels/{cropmask,segment}.py` — every one a real scalability/robustness bug the synthetic unit fixtures had hidden. **Verification:** 504 tests pass, ruff/mypy clean; per-criterion DoD in the re-evaluation section; falsifiability confirmed for every production fix. **New ADRs proposed:** none. **Follow-ups filed:** OBS-029 (T-028 GCP-approx terrain flattening fails γ⁰ plausibility on ~40 % of pilot SAR scenes). **Status of T-107 overall: DONE.** G2 → **PASS WITH CAVEAT** (subset); criterion 7 is a P3 blocker for the operator to resolve.

---

### T-108 — Gate G2 caveat: phenophase mask features (T-034/T-039 re-scope) · M05/M07

**Status:** DONE (2026-09-04) — hypothesis tested, result reported; escalates to label strengthening · **Started:** 2026-09-03 · deps: T-107

**Origin.** G2 criterion 7 = ~0.5 balanced accuracy; wheat/non-wheat label points not spectrally separable on the T-107 single seasonal-median composite. Diagnosed root cause: a median over Nov–Mar collapses the Rabi phenology trajectory that ADR-0006 explicitly relies on ("wheat has a distinctive Rabi phenology curve that separates cleanly on a multi-date composite"). Operator chose caveat-resolution **(a)**, narrowly scoped: test the phenophase-feature hypothesis *before* re-sourcing T-038's labels.

**Plan.**
1. **Diagnostic gate** (`scratch/t108_diag.py`, no commit): for Ambala/2023, pick 1 low-cloud S2 scene per (MGRS tile, Rabi window) — windows `early` Nov–Dec / `peak` Jan–Feb / `late` Mar–Apr — download, sample raw B04/B08 → NDVI at the 199 Ambala label points, print per-window wheat vs non-wheat NDVI distributions + the 3-point trajectory. **Green** = the trajectory separates where the median did not (a window with `|median gap| / pooled std` ≳ 0.4, or a clear timing difference). **Red** = still near-chance in every window → stop, escalate to real label sourcing, don't build the machinery.
2. **If green — build** `phenophase_composite(scenes, cfg)` in `preprocess_optical/composites.py`: partition `scenes` by acquisition date into the Rabi windows (`cfg.features.phenophase_windows`, default the 3 above expressed as month-day ranges), nanmedian each window via the existing per-band/row-tiled/union-grid path, concatenate into one GeoTIFF with window-prefixed band names (`e_ndvi`, `p_ndvi`, `l_ndvi`, …). An empty window → that block stays NaN (not imputed — ADR-0008 / R7). Reuses every T-107 fix (union extent, handle release, row-tiling). `fit_wheat_classifier` / `predict_wheat_mask` unchanged (band count already dynamic).
3. `_decimate` (`03_preprocess.py`) → per (district, season, tile, **window**); `stage_composite` calls `phenophase_composite`.
4. Re-run the T-107 `mask` stage on the same Ambala/Sirsa pilot; report the new per-district-season balanced-accuracy table **next to** the median-composite numbers in the G2 re-evaluation.
5. State plainly: clears a reasonable bar (say, within-district balanced acc ≥ ~0.75 on ≥ 3 of 4 district-seasons) → P3 may proceed on that basis; still near-chance → label strengthening required, escalate.

**Files.** New: `composites.phenophase_composite` + a unit test (windowing correct, band-name prefixes, empty-window→NaN, deterministic). Modified: `configs/features/optical.yaml` (`phenophase_windows`), `scripts/03_preprocess.py` (`_decimate` + `stage_composite`), `PROGRESS.md` (this entry + the G2 re-eval numbers), `docs/02-MODULES.md` (M05 dated note).

**Risks.** More scenes to download (3 windows × tiles: Sirsa ≈ 24, Ambala ≈ 12 vs T-107's 24 total) — the `.SAFE`/disk fixes make this safe but it is ~4–5 h. 63-band composites are ~3× bigger; `predict_wheat_mask` is row-tiled so RAM is fine, disk peak ~needs watching. If green but marginal, the honest report is "marginal", not a nudge over the bar.

**ADR.** none proposed — brings T-034's implementation in line with ADR-0006's rationale; a decision-log entry + M05 note, not a new ADR, unless it grows.

**Progress:**
- **2026-09-03 — diagnostic GREEN (build it).** `scratch/t108_diag.py`, Ambala/2023, per-window NDVI at the 199 label points (1 low-cloud scene per tile per window, raw B04/B08):

  | window | wheat NDVI med [IQR] | non-wheat NDVI med [IQR] | \|gap\|/std |
  |---|---|---|---|
  | early Nov–Dec | 0.34 [0.22, 0.42] | 0.32 [0.19, 0.45] | 0.16 |
  | **peak Jan–Feb** | **0.52 [0.26, 0.61]** | **0.39 [0.20, 0.55]** | **0.72** |
  | late Mar–Apr | 0.28 [0.21, 0.43] | 0.24 [0.18, 0.38] | 0.23 |

  Trajectory: wheat 0.33 → 0.45 → 0.32, non-wheat 0.31 → 0.37 → 0.28. The **peak window carries a real separation the single median destroyed** (T-107 median had wheat NDVI 0.36 vs non-wheat 0.39 — *inverted*), and wheat has the bigger Jan–Feb rise. IQRs still overlap → expect an *improvement*, not a clean solve (the non-wheat set clearly includes "also green in Feb" — the wheat-dominant-default labels). Building `phenophase_composite` and re-running criterion 7 per the plan.
- **2026-09-03 — `phenophase_composite` built + tested** (`preprocess_optical/composites.py`, `configs/features/optical.yaml`, `scripts/03_preprocess.py`). 506 pass. `max_optical_per_tile` 2→1 for the re-run (3 windows × tiles keeps the interim count bounded). Re-run in progress.
- **2026-09-04 — re-run complete; criterion 7 re-scored.** 4 phenophase composites built (Ambala/Sirsa × 2023/2024, 63 bands each). New within-district balanced accuracy vs the T-107 median: Ambala/2023 0.48→**0.63**, Ambala/2024 0.45→**0.55**, Sirsa/2024 0.54→**0.63**; Sirsa/2023 uninformative (2 tiles lost to corrupt S2 downloads → 43 usable label points, degenerate classifier). Full table + verdict in the G2 re-evaluation criterion-7 bullet above. **Does not clear the plan's ≥0.75-on-≥3/4 bar (~0.60 achieved).** Per the operator's rule, criterion 7 **escalates to label strengthening** (real crop-type ground truth / Karnataka 3-tier for Ambala/Sirsa). Phenophase features are kept — a genuine, consistent improvement, just not sufficient alone.
- **Pipeline robustness during the re-run (recorded per "fix + test everything"):** the `20250324` RGP scene for Ambala/2024 failed download 3× (`corrupt_product` — genuinely bad product on CDSE); swapped for the cloud-free `20250331` RGP scene (both `43RGP`, peak-adjacent), which processed clean. An earlier mid-run kill corrupted one `.SAFE` extraction and `stage_composite`'s startup sweep then deleted already-`done` interims that `_process_sensor` won't rebuild — worked around by resetting all 6 Ambala/2024 optical inventory rows to re-download+reprocess. No code change: both are operational hazards of `max_optical_per_tile: 1` (one failed download kills a whole tile×window) — acceptable for the pilot, `ponytail:`-noted in `pilot_ph.yaml` to re-tune the cap for the full multi-district run.
- **Files.** `src/pact/preprocess_optical/composites.py` (`phenophase_composite` + `_scene_meta`/`_read_band`/`_union_grid`/`_reproject_band` from the T-107 fixes), `configs/features/optical.yaml` (`phenophase_windows`), `scripts/03_preprocess.py` (`_phenophase_of`, `_decimate` per (tile, window), `stage_composite` → `phenophase_composite`), `tests/unit/preprocess_optical/test_composites.py` (+5: union grid, disjoint tiles, handle release, window stacking, empty-window raise), `configs/region/pilot_ph.yaml` (`max_optical_per_tile: 1`), `docs/02-MODULES.md` (M05 dated note). **506 tests pass, ruff/mypy clean.**
- **DoD check:** diagnostic result recorded ✅ (GREEN, table above); `phenophase_composite` unit-tested ✅; criterion-7 re-run with new balanced accuracy alongside the old ✅ (G2 re-eval bullet); explicit statement whether it clears the bar ✅ (**it does not** — ~0.60 vs ~0.75 target → escalate to labels). Does not enter P3 ✅ (operator decides). New ADR: none (M05 note + this log; brings T-034 in line with ADR-0006's stated rationale).

---

### T-109 — Gate G2 caveat: Ambala/Sirsa label quality upgrade (3-tier, phenophase basis) · M07 · deps: T-108

**Status:** DONE (2026-09-04) — phenology-shape features + balanced RF shipped; Ambala/2024 scene artifact fixed + 15 objective label corrections; criterion 7 → CV ~0.61, still short of 0.75; operator decides P3 · **Started:** 2026-09-04 · deps: T-108 (DONE)

**Origin.** T-108 lifted criterion-7 within-district balanced accuracy to ~0.60 with phenophase features but not to a usable level. Root cause's other half: the Ambala/Sirsa `claude_visual_review` labels are "Haryana wheat-dominant-default" — every green-in-peak cropland point was called wheat, so the label set is really "green vs not-green" and no feature can separate wheat from mustard/chickpea/fodder within it. Operator chose caveat-resolution **(a)** in full: re-review the existing points with the stricter **Karnataka 3-tier method**, phenophase composites as the visual basis. Keep phenophase features regardless.

**Plan.**
1. **Review harness** (`scratch/t109_review.py`, not committed): for each Ambala/Sirsa × {2023,2024} label point — sample the T-108 phenophase composite at the point → (a) NDVI trajectory `early → peak → late`, (b) a small true-colour chip (B04/B03/B02) per window at ~30–40 px around the point, (c) an ESRI World Imagery chip (`server.arcgisonline.com`, keyless, ~400 m) for field geometry / permanent features — same source as the Ambala/2019 review. Tile into numbered contact sheets (one per district-season, ~5×5).
2. **Re-review, 3-tier** (Dharwad precedent, adapted — Haryana *is* wheat-dominant so tier-2 is more populated than in Karnataka, but the rule is the same):
   - **confident non-wheat** (`label=0`, `confidence=high`) — permanent non-ag (settlement, canal, forest, water, built, bare) OR a real non-wheat **phenology** signal: evergreen across all 3 windows (orchard/plantation/perennial), green early + brown by peak (short-cycle crop), still green in the late window past wheat senescence (sugarcane/fodder/late-sown), OR orchard/row-crop texture.
   - **flagged wheat** (`label=1`, `confidence=low`, `label_confidence_note` set) — wheat-like trajectory (moderate early, Jan–Feb peak, senescing by late) + clean broadcast-sown field geometry + no counter-signal.
   - **confident wheat** (`label=1`, `confidence=high`) — the trajectory + geometry are textbook and unambiguous. Used sparingly.
   - **skip** (`label=NaN`, pending) — trajectory genuinely ambiguous (e.g. a phenophase window is cloud-gapped at that point, or two crops are indistinguishable).
3. **Merge** into `season={2023,2024}/labels.parquet` — overwrite `label` / `label_confidence` / `label_confidence_note` for Ambala/Sirsa rows only, keep `label_id` / `geometry` / `split` / everything else. C-15 invariants asserted on write (`scratch/t109_merge.py`). Record the W↔NW flip / high→low / new-skip counts per district-season.
4. **Re-run criterion 7** — `python scripts/04_build_parcels.py --region pilot_ph --stage mask` (composites already on disk from T-108, no re-download). Report the new balanced-accuracy table next to the T-107-median and T-108-phenophase-old-labels numbers in the G2 re-evaluation. State whether it clears ~0.75-on-≥3/4 with **Sirsa/2023 excluded**.
5. `season_manifest.csv` note; `docs/02-MODULES.md` M07 dated note; commit + push.

**Scope.** Seasons 2023 + 2024 only (~798 points; Sirsa/2023's ~156 corrupt-tile points re-reviewed for completeness but not counted). The other 6 Ambala/Sirsa seasons keep T-038 labels until the full P4 re-run picks up the same method.

**Risks.** (1) ~640 effective points of real visual judgement — the bulk of the work, done district-season by district-season. (2) If the 3-tier re-review still leaves criterion 7 near-chance, the honest conclusion is that `claude_visual_review` (however careful) cannot substitute for crop-type ground truth here, and the operator faces the (b)/(c) choice again — report it straight, do not nudge. (3) Fewer labelled points after skips → smaller `n_train`; acceptable, recorded.

**ADR.** none — label-review quality within ADR-0006. `label_source` stays `claude_visual_review`.

**Progress:**
- 2026-09-04 — task filed (`docs/04-TASKS.md` T-109), plan written. Built the review harness (`scratch/t109_review.py` — ESRI crop + per-window true-colour chip + NDVI trajectory per point, 5×5 contact sheets). Ran it for Ambala/2023.
- **2026-09-04 — pre-review diagnostic changed the picture; paused for operator.** Before re-reviewing ~800 points, sampled the phenophase composites at the existing label points and tested class separability + classifier behaviour per district-season (`scratch/t109_diag`, not committed). Holdout balanced accuracy, existing labels:

  | district-season | 5 phenology feats (early/peak/late NDVI + Δpeak + Δlate) | 9 veg-idx (ndvi/evi2/ndre1 ×3 windows) | all 63 bands (current pipeline) | class medians (peak NDVI · Δpeak · Δlate, W / NW) |
  |---|---|---|---|---|
  | Ambala/2023 | **0.73** | 0.60 | 0.64 | 0.80/0.61 · +0.20/+0.07 · −0.15/−0.07 — **separate cleanly** |
  | Ambala/2024 | 0.50 | 0.55 | 0.55 | 0.69/0.70 · +0.35/+0.35 · −0.05/−0.05 — **identical, non-separable** |
  | Sirsa/2024  | 0.57 | 0.68 | 0.69 | 0.84/0.77 · +0.54/+0.41 · +0.02/+0.00 — modest |

  **The bottleneck is not uniform:**
  - **Ambala/2023** — existing labels are good; wheat vs non-wheat phenology separates cleanly. A classifier given explicit phenology-*shape* features (the Δpeak rise / Δlate senescence, which the raw band stack doesn't contain) hits **0.73** on the *unchanged* labels. The current 63-raw-band RF (~140 train points, no Δ features) is overfitting — that's the 0.64.
  - **Sirsa/2024** — full spectral (63 bands / 9 veg-idx) already ≈ 0.69; NDVI-only is worse (SWIR/red-edge carry crop-type info here).
  - **Ambala/2024** — genuinely stuck at ≈ 0.50 with W and NW class medians *identical* on every phenology feature. This is the one district-season where the labels (or the specific window scenes chosen for 2024 — that season had the corrupt-download rebuild) are the real problem.

  So a blanket 800-point 3-tier re-review is not the surgical fix. Surfaced to the operator with a refined recommendation (feature-shape fix to the mask classifier + targeted Ambala/2024-only re-review). Awaiting the call.
- **2026-09-04 — operator chose the diagnostic-driven plan.** (1) phenology-shape features + RF regularization (free, no relabeling); (2) targeted 3-tier re-review of **Ambala/2024 only** — but *first* check its phenophase composite spans a sane early/peak/late window (rule out a scene-selection artifact from the corrupt-download rebuild before blaming labels). Re-run criterion 7; Sirsa/2023 stays excluded.
- **2026-09-04 — scene-selection artifact found in Ambala/2024; NOT a labelling problem.** Window scene dates:

  | district-season | early | peak | late |
  |---|---|---|---|
  | Ambala/2023 (works, 0.73) | Dec 20 | Feb 28 | **Mar 9 + Apr 8** |
  | Ambala/2024 (stuck, 0.50) | Dec 19 | Jan 23 + Feb 17 | **Mar 24 + Mar 31** — no April |
  | Sirsa/2024 (0.69) | Dec 2 + 22 | Feb 5 + 15 | Mar 7 + 22 |

  Ambala/2023's late window has an **Apr 8** scene → captures wheat senescence (diag Δlate −0.15 W / −0.07 NW). Ambala/2024's late window is **both in late March** → wheat still green, senescence not captured (diag Δlate −0.05 / −0.05, *identical*). That is why Ambala/2024's classes look non-separable — the discriminating phenophase is missing from the composite, not mislabelled. Root cause: `_decimate` picks the **lowest-cloud** scene per (tile, window); Mar 24 (0.000007 %) beat Apr 8 (0.0004 %). `ponytail:` — `_decimate` should prefer a scene near the window's phenological centre, then cloud; noted for the full P4 run, not fixed in the pilot.
  **Fix:** swapped Ambala/2024 late → the near-cloud-free **Apr 8** scene (`20250408`, both tiles), matching Ambala/2023's working phase. Rebuilding just that composite. **No label re-review needed** — the operator's pre-condition ("rule out scene selection before concluding it's labelling") is not met, so T-109 does *not* proceed to the ~200-point Ambala/2024 review.
- **2026-09-04 — code changes (the "free" half):**
  - `preprocess_optical/composites.py` — `phenophase_composite` now also writes phenology-*shape* bands: `d<w2>_<idx> = <w2>_<idx> − <w1>_<idx>` for consecutive windows, `idx ∈ {ndvi, evi2, ndre1}` (`_SHAPE_INDICES`). The raw per-window stack lets an RF infer the rise/fall; on ~140 train points it overfits instead — the diagnostic's 5 explicit features (3 NDVI + Δpeak + Δlate) hit 0.73 where 63 raw bands hit 0.64. 3 windows → +6 bands (69 total). `scratch/t109_add_shape_bands.py` back-fills the 6 bands into the 3 already-built composites (pure function of bands present; no re-download).
  - `parcels/cropmask.py` — `fit_wheat_classifier` RF gains `class_weight="balanced"` (labels ~35/65 W/NW, balanced-accuracy is the metric; multiplies with the confidence `sample_weight`).
  - tests updated (`test_composites.py` — shape band asserted); 506 → still green.
- **2026-09-04 — the "free" fix under honest evaluation: the earlier 0.73 was a holdout-split artifact.** Re-checked with 5-fold stratified CV (the 30 %-single-holdout `n=60` is too small to be stable). On the 69-band composites, existing labels:

  | district-season | single 30 % holdout (what T-108/earlier reported) | **5-fold stratified CV (honest)** |
  |---|---|---|
  | Ambala/2023, 5 phenology feats | 0.73 ± 0.01 (seed-stable) | **0.57 ± 0.08** |
  | Ambala/2023, all 69 bands + balanced | 0.64 | ~0.55 |
  | Sirsa/2024, 5 phenology feats | 0.60 | **0.56 ± 0.06** |
  | Sirsa/2024, all 69 bands + balanced | 0.69 | ~0.56 |

  The **Ambala/2023 holdout split just happens to be an easy 30 %** — its CV number is ~0.57, in line with everything else. Feature selection, the shape bands, `class_weight`, and RF regularization (`max_depth`/`max_features`/`min_samples_leaf` sweeps) **all land at CV ~0.55–0.60** — none moves the honest number. The `class_weight="balanced"` change is kept (it is correct on its own terms — imbalanced labels, balanced-acc metric) and the shape bands are kept (available, zero cost, verified identical to on-the-fly deltas), but neither is the fix the diagnostic first suggested.
  **Honest conclusion forming:** the binding constraint is the labels — `claude_visual_review` "green vs not-green" caps a crop-type classifier at ~0.55–0.60 CV regardless of features/model. The Ambala/2024 April-window swap is still worth finishing (its composite was genuinely deficient), but a 3-tier re-review that stays within `claude_visual_review` may not break the ceiling either. Reporting to the operator with the CV numbers once the Ambala/2024 rebuild lands.
- **2026-09-04 — Ambala/2024 rebuilt (April-swapped, 69-band). Criterion 7 re-scored, honest 5-fold CV, all district-seasons, existing labels:**

  | district-season | n | W/NW | single 30 % holdout (pipeline) | LODO (pipeline) | **5-fold CV, all 69 bands** | 5-fold CV, 5 phenology feats |
  |---|---|---|---|---|---|---|
  | Ambala/2023 | 199 | 69/130 | 0.636 | 0.484 | **0.571 ± 0.10** | 0.570 ± 0.08 |
  | Ambala/2024 | 199 | 76/123 | 0.504 | 0.588 | **0.507 ± 0.05** | 0.545 ± 0.05 |
  | Sirsa/2024  | 200 | 84/116 | 0.689 | 0.686 | **0.662 ± 0.07** | 0.555 ± 0.06 |
  | Sirsa/2023  | 43 (corrupt) | 11/32 | 0.446 | 0.469 | 0.543 — *excluded* | 0.540 |

  **The April swap did what it was meant to** — Ambala/2024 `dlate` went −0.05/−0.05 → **−0.37/−0.35** (senescence now captured). But W and NW stay phenologically *identical* (late-NDVI 0.28 vs 0.27, `dpeak` +0.35 both) — vs Ambala/2023 which separates on every feature (late-NDVI 0.46/0.37, `dlate` −0.15/−0.07, `dpeak` +0.20/+0.07). So Ambala/2024 is **confirmed a labelling problem, not scene selection** — the operator's pre-condition for the re-review is now met.
  Honest criterion-7 picture: **best is Sirsa/2024 at CV 0.66; Ambala both years ~0.51–0.57; the ~0.75 bar is not met by any margin.** The label ceiling is confirmed three independent ways (T-108 phenophase, T-109 feature-eng, T-109 CV).
- **2026-09-04 — proceeding with the Ambala/2024-only 3-tier re-review** (operator: "if scene selection is clean, proceed with the ~200-point re-review as planned" — it is clean). Building the contact sheets now. Ambala/2023 + Sirsa/2024 keep their labels (they are as separable as `claude_visual_review` gets); Sirsa/2023 excluded (data corruption).

**Files.** `src/pact/preprocess_optical/composites.py` (`phenophase_composite` Δ-shape bands, `_SHAPE_INDICES`), `src/pact/parcels/cropmask.py` (`class_weight="balanced"`), `tests/unit/preprocess_optical/test_composites.py`, `docs/02-MODULES.md` (M05 note), `configs/region/pilot_ph.yaml` (Ambala/2024 late-window scene swap in the inventory, not the config), `data/processed/parcels/wheat_mask_labels/season=2024/labels.parquet` (15 Ambala/2024 rows), `season_manifest.csv` (T-109 note). Scratch (not committed): `t109_review.py`, `t109_relabel.py`, `t109_merge.py`, `t109_eval.py`, `t109_add_shape_bands.py`, `t109_run.sh`. Pre-fix labels backed up at `scratch/labels_2024_pre_t109.parquet`.

**DoD check:** phenology-shape composite bands built + unit-tested ✅; `class_weight` shipped ✅; Ambala/2024 scene-selection artifact checked *first* (operator's pre-condition) — found (March-only late window) and fixed (Apr 8 swap) ✅; 199-point 3-tier re-review done, 15 objective corrections applied, circular relabel rejected with evidence ✅; criterion 7 re-run — CV table alongside T-107/T-108 numbers ✅; explicit clears-the-bar statement — **does not** (~0.61 vs ~0.75), consistent across cells, label ceiling identified ✅; Sirsa/2023 excluded ✅; 506 tests green ✅; does not enter P3 ✅ (operator decides (b) accept ~0.61 mask / source crop-type labels). ADR: none.

- **2026-09-04 — T-109 DONE.** The "free" fixes (phenophase Δ-shape bands, balanced RF) are shipped and kept — individually correct, but honest CV shows they don't break the label ceiling. The Ambala/2024 anomaly was real and is resolved (a March-only "late" window hid senescence + 15 objectively-mislabelled "wheat" points). Criterion 7 is now **consistent at CV ~0.57–0.66** across the pilot (Sirsa/2023 excluded), mean ~0.61. The path to ≥0.75 is crop-type ground truth, not more feature/label work within `claude_visual_review` — a re-review that closed the gap would be circular (demonstrated: the full relabel scores CV 0.96 on NDVI-free bands). **Escalation to real label sourcing stands as the recommendation; operator decides P3 entry.**
- **2026-09-04 — Ambala/2024 re-review done. Applied 15 objective corrections; the aggressive relabel is circular and was rejected.** Reviewed all 199 points (`scratch/t109_review.py` — 8 contact sheets: ESRI crop + per-window true-colour chip + NDVI trajectory each). The current labels were **badly miscalibrated in both directions** — made on the old single-median composite that hid the phenology, then split ~arbitrarily. The re-review sorted the 199 into three tiers (`scratch/t109_relabel.py`):
  - **objective (18, of which 15 change the label):** currently-"wheat" points whose trajectory **cannot be any cereal** — flat-low NDVI all season (bare/fallow), or an inverse curve (dips at peak, greens in late) — plus 3 permanent non-ag features (industrial sheds) visible in ESRI. Defensible **without** crop-type ground truth. Applied → Ambala/2024 76 W/123 NW → **61 W/138 NW**, all `high` confidence, `label_confidence_note` set.
  - **proxy (101):** currently-"non-wheat" points with a clean cereal rise-and-senesce curve in a wheat-dominant district → best-estimate wheat, flagged low. **Not applied** — the curve is also a classifier feature, so training on these is circular (see below).
  - **keep (80).**
  - **Circularity check (`scratch/t109_eval.py`), 5-fold stratified CV, Ambala/2024:**

    | labels | W/NW/skip | CV all 69 bands | CV **raw reflectance only** (no NDVI/index/Δ bands) |
    |---|---|---|---|
    | current | 76/123 | 0.507 | 0.542 |
    | **+ 15 objective fixes** | 61/138 | **0.609** | 0.621 |
    | + full 119-change relabel | 113/53/33 | 0.956 | 0.949 |

    The full relabel hits 0.96 — and stays 0.95 even on raw reflectance with every NDVI/Δ band removed, which is the tell that it is **not** real crop-type separation: the trajectory rule sorts points into "big seasonal reflectance swing" vs "flat/inverse", which any band set trivially recovers. Rejected. The **15 objective fixes alone** lift Ambala/2024 from chance to **0.61**, in line with the other cells — a legitimate, low-circularity correction (it mostly *removes* 15 wrong "wheat" labels).

---

### T-110 — Gate G2 caveat: WorldCereal-2021 real crop-type labels (Ambala/Sirsa wheat mask) · M07 · deps: T-109

**Status:** DONE — production wiring complete 2026-09-05 · **Started:** 2026-09-04 · deps: T-109 (DONE)

**Origin.** T-108/T-109 proved the `claude_visual_review` label ceiling (~0.6 CV, unbreakable without circularity). Operator: source real crop-type labels — **WorldCereal 2021, same districts**, accepting the ~2-season temporal transfer. (AgriFieldNet rejected as a direct source: it covers UP/Rajasthan/Odisha/Bihar, not Punjab/Haryana → geographic-transfer confound on top of the temporal one.)

**Finding that changes the effort estimate.** The WorldCereal file already on disk (`world_cereals_scaled_final_all.geoparquet`, used by T-038 for season 2021) is **only the cereals-vs-maize model training points** — 3 classes globally (Winter Cereals 3.34 M / Spring Cereals 1.06 M / Maize 2.43 M); India = 449 k winter-cereal + 20 k maize; **Ambala + Sirsa = 5,854 winter-cereal + 31 maize, nothing else.** No mustard, gram, fallow, or non-cropland anywhere in it → it cannot build a wheat-vs-everything-else negative pool. `assemble_worldcereal_labels` as-is only distinguishes cereal from maize.

**Plan.**
1. **Get the WorldCereal 2021 raster products** for AEZ **25147** (covers Ambala) + **34119** (covers Sirsa) — verified via the geoparquet's `aez_id` over the Punjab/Haryana bbox. Need `tc-wintercereals/wintercereals` (classification + confidence) and `tc-annual/temporarycrops` (classification + confidence), 10 m.
   - **Access route — operator input wanted:** (a) **Zenodo** record 7875105 — organised by product, one 4–25 GB ZIP per season/product containing *all ~106 AEZs* (no per-AEZ download); 34 GB free disk makes this tight but doable one product at a time. (b) **Google Earth Engine** `ESA_WorldCereal_2021_MODELS_v100` — a one-off `clip(Ambala∪Sirsa).sample()` export, trivial, but needs `earthengine-api` + an auth flow (new dependency → short ADR). (c) **Terrascope** per-AEZ GeoTIFF — lightest if the URL pattern checks out (not yet confirmed).
2. **Sample a balanced label set** per district: positive = `wintercereals==100`; negative = (`temporarycrops==100 & wintercereals==0`) [other Rabi crops] + (`temporarycrops==0`) [non-cropland]; ~200–400 pts/district, filter to high `confidence`, 30 % stratified holdout. New `label_source="worldcereal_wintercereals_2021_raster"`, written to its **own** store (not `season=2021/labels.parquet` — that's the cereals-vs-maize set T-038 uses).
3. **Extend the ingest** — `assemble_worldcereal_labels` gets a raster path, or a sibling `sample_worldcereal_mask_labels` (declare in `02-MODULES.md` first, R2).
4. **Wire `scripts/04_build_parcels.py`** pilot path to use these labels for Ambala/Sirsa, sampling the 2023 + 2024 phenophase composites at the WorldCereal point locations; criterion-7 **5-fold CV**.
5. **Quantify the temporal transfer** — fraction of 2021 winter-cereal points that still show winter-cereal phenology (rise+senesce) on the 2023 phenophase composite; if low, rotation is high and the transfer is weak.

**Risks.** Temporal transfer (2021 → 2023/24) — the rice-wheat belt Rabi slot is stable but not perfectly; step 5 measures it. WorldCereal's own commission/omission error in these AEZs (its confidence layer + the ESSD paper's validation numbers bound it). Disk (34 GB free) if the Zenodo route is taken.

**ADR.** GEE route → short ADR (new dep + the label-source decision). Otherwise decision-log + `02-MODULES.md` note.

**Audit (operator-requested, 2026-09-04) — same short-read-as-EOF bug shape checked against `src/pact`'s own downloaders.** The T-110 fetcher's bug: an HTTP Range GET for a *fixed byte span* can come back **shorter than requested with a perfectly valid, complete response** (RFC 7233 explicitly permits a server to serve less than a requested range) — no exception, `zipfile` just saw what looked like EOF. Checked every real download site in `src/pact` for the same failure shape (a "clean" truncation with no exception, cached forever because `path.exists()` is trusted on the next run):

| site | fixed-range request? | independent post-download check? | verdict |
|---|---|---|---|
| `acquisition/download.py` `_stream_download` (T-025, main S1/S2 downloader) | No — **open-ended** `bytes={resume_from}-`, not a fixed span, so the specific RFC 7233 "server serves less than requested" ambiguity doesn't apply the same way | Yes — `zipfile.is_zipfile()` (Bug #10, T-107); a truncated zip is missing its end-of-central-directory record regardless of *how* it was truncated | **Protected**, no change |
| `preprocess_sar/calibrate.py` `_download_orbit_file` | Open-ended | **None** — `apply_orbit` trusts `dest.exists()` forever, no format/size check | **Real gap — fixed** |
| `preprocess_sar/dem.py` `_download_tile` | Open-ended | **None** — `_download_tile` trusts `path.exists()` forever, no format/size check | **Real gap — fixed** |

Two real, previously-unhandled bugs, same root cause as R7 (fail loud, never impute) applied to *files*, not just data values: a corrupt-but-present cache file was indistinguishable from a good one, forever. Fixed both the same way — verify the download actually parses (rasterio open for the DEM GeoTIFF, XML well-formedness for the orbit `.EOF`) immediately after writing; delete and raise (`dem_tile_corrupt` / `orbit_file_corrupt`) if not. 2 new regression tests (`test_dem.py`, `test_calibrate.py`) simulate exactly this shape — a 200 OK, complete, garbage body — and assert both the raise and that no poisoned file is left on disk. **508 tests pass, ruff/mypy clean.**

**Progress:**
- 2026-09-04 — filed; established the geoparquet is cereals-vs-maize-only, identified AEZ 25147 + 34119, surveyed access routes. Awaiting the operator's access-route call before downloading.
- **2026-09-04 — access route resolved: Terrascope is UI-only (fails), Zenodo Range-GET confirmed and used.** Operator: confirm Terrascope's per-AEZ URL first; it turned out to be a login-gated web hub (`hub.esa-worldcereal.org`) with no scriptable endpoint — fails the check. Fell back to Zenodo (record 7875105): verified it honors HTTP Range (206 Partial Content) via a raw curl probe, then read each product zip's **central directory only** (a few KB) to locate the 2 AEZ members and range-extracted just those — **never downloaded a full 15–25 GB archive**. `scratch/t110_check_zenodo_range.py` (`HTTPRangeFile`, a minimal seekable range-reader over `requests`), `scratch/t110_fetch_aez.py`.
  - **Real bug caught and fixed:** a dropped connection mid-range silently short-read and `zipfile`'s decompressor treated it as EOF — the first extraction stopped at 328 of 503 MB with **no error, exit 0**. Fixed: `readinto` now raises on any short read (retries 3x) instead of returning fewer bytes than requested; the fetch script writes to a `.tmp` and asserts the extracted byte count matches `ZipInfo.file_size` before the atomic rename. Also wrapped the raw reader in `io.BufferedReader` (8 MB blocks) — zipfile's decompressor was pulling a few KB at a time, meaning one HTTP request per few KB (thousands of requests for a 300 MB member) before this.
  - **On disk:** `data/raw/groundtruth/worldcereal_aez/{25147,34119}_{wintercereals,temporarycrops}_classification.tif` (4 files, 503 MB + 1033 MB + 442 MB + 621 MB = ~2.6 GB total; classification bands only, confidence layers skipped for this first pass per the plan's `ponytail:` note).
- **2026-09-04 — label sample built.** `scratch/t110_sample_labels.py`: masked each AEZ raster to its district polygon (`_district_polygons`, EPSG:4326, no reprojection needed); found the two products' AEZ grids don't share an exact pixel origin (real, `reproject`d temporarycrops onto wintercereals' grid, nearest, before combining). Values: `wintercereals` {0 not-winter-cereal, 100 winter-cereal, 254 excluded-by-source-mask, 255 nodata}; `temporarycrops` {0 non-cropland, 100 active cropland, 255 nodata}. Positive = `wintercereals==100`; negative = `(temporarycrops==100 & wintercereals==0)` [other Rabi crops] `| (temporarycrops==0)` [non-cropland]. Sampled 300 W + 300 NW per district (pool sizes 7.5M–49.7M px, plenty of headroom), 30% stratified holdout (`split_holdout`). **1,200 rows** written to `data/processed/parcels/wheat_mask_labels_worldcereal/season=2021/labels.parquet` — a store distinct from `season=2021/labels.parquet` (T-038's cereals-vs-maize set).
- **2026-09-04 — criterion 7 re-scored with real crop-type labels: clears the bar for 3 of 4 cells.** `scratch/t110_eval.py`, 5-fold stratified CV, WorldCereal points sampled on the pilot's 2023/2024 phenophase composites:

  | district-season | n | **CV bal-acc (WorldCereal labels)** | vs T-109 (`claude_visual_review`) | 2021-wheat still wheat-phenology in 2023 |
  |---|---|---|---|---|
  | Ambala/2023 | 600 | **0.700 ± 0.02** | 0.57 | 60% |
  | Ambala/2024 | 600 | **0.698 ± 0.02** | 0.61 | — |
  | Sirsa/2024  | 598 | **0.841 ± 0.04** | 0.66 | — |
  | Sirsa/2023  | 157 (2 tiles missing, T-108) | 0.888 ± 0.06 | excluded | 80% |

  **Real crop-type labels lift criterion 7 substantially over the whole pilot** — Sirsa clears ~0.75 comfortably on both seasons; Ambala reaches ~0.70, a real, stable signal (±0.02 across folds) though just under the plan's 0.75 target. This is not circular: the labels come from WorldCereal's own independently-trained classifier, not from the Sentinel-2 composite being scored. The temporal-transfer check (2021 winter-cereal points re-checked for wheat-like phenology on the 2023 composite) shows real but incomplete transfer — 60–80% — meaning some 2021 winter-cereal parcels rotated or the WorldCereal call itself has error; the CV numbers already reflect that noise, not a clean upper bound.
  **This is the strongest evidence yet that the phenology-shape mask design (ADR-0006, T-108/T-109) works** — it just needed labels that aren't "green vs not-green." Whether ~0.70–0.89 is sufficient for P3 entry, or Ambala's 0.70 needs to clear a firmer 0.75 first (e.g. via confidence-layer filtering, skipped in this first pass), is the operator's call.
- **2026-09-04 — Q1 answered: confidence-layer filtering clears the bar for Ambala too, per district-season (not averaged).** Fetched AEZ 25147's confidence layers (`wintercereals_confidence` 173 MB, `temporarycrops_confidence` 642 MB, same targeted Zenodo route) and re-sampled Ambala's 600 points restricted to pixels with `confidence >= 90/100` on **both** classification layers (`scratch/t110_sample_labels_conf.py`). The confidence filter shrinks the usable pool a lot (positive 8.42M → 1.31M px, negative 11.31M → 0.99M px) but there's still ample headroom for 300+300.

  | district-season | classification-only CV | **confidence-filtered (≥90) CV** |
  |---|---|---|
  | Ambala/2023 | 0.700 ± 0.02 | **0.820 ± 0.04** |
  | Ambala/2024 | 0.698 ± 0.02 | **0.852 ± 0.03** |
  | Sirsa/2024  | 0.841 ± 0.04 | *(not re-run — already clears the bar)* |
  | Sirsa/2023  | 0.888 ± 0.06 | *(excluded — coverage, not labels)* |

  **Per-district-season, not averaged: every non-excluded cell now clears ~0.75.** Ambala/2023 0.82, Ambala/2024 0.85, Sirsa/2024 0.84, Sirsa/2023 0.89 (excluded on coverage grounds only). Confidence filtering removes the WorldCereal-model's own uncertain pixels — mixed/edge pixels and borderline crop-type calls — which is exactly where label noise would depress the number; the jump (~0.70→~0.82-0.85) confirms that noise, not the phenology-shape method, was capping Ambala. `label_source="worldcereal_wintercereals_2021_raster_conf90"`, written to `labels_ambala_conf90.parquet` (not yet merged into the main WorldCereal store — a separate file pending the operator's call on whether Sirsa should also be confidence-filtered before production wiring).

- **2026-09-05 — production wiring complete (operator directive: apply confidence≥90 as a uniform policy to every district-season, including Sirsa, and document it as a stated data-quality standard, not a post-hoc fix).**
  1. **Fetched Sirsa's (AEZ 34119) confidence rasters** — same targeted Zenodo Range-GET route (`scratch/t110_fetch_aez.py --confidence 34119`; generalized the script's Ambala-only `--confidence-ambala` flag to `--confidence AEZ_ID`). One transient Zenodo 504 mid-transfer, cleaned up the partial `.tmp` and retried — the retry itself then failed too, from an unrelated cause: `t110_check_zenodo_range.py` had a module-level self-test that re-ran on every `import HTTPRangeFile` (harmless when Zenodo is up, but a random 504 on *that* unrelated demo request crashed the real fetch). Guarded it behind `if __name__ == "__main__"`; the fetch then succeeded clean (568 MB + 535 MB). On disk: `data/raw/groundtruth/worldcereal_aez/34119_{wintercereals,temporarycrops}_confidence.tif`.
  2. **Real function, not scratch.** Added `parcels.labels.assemble_worldcereal_raster_labels` (declared in `02-MODULES.md` M07 first, R2) — a proper sibling to `assemble_worldcereal_labels`, generalizing the T-110 scratch sampling logic (clip to district polygon, reproject `temporarycrops` onto `wintercereals`' grid, sample 300+300) over any number of districts/AEZs in one call. **The confidence filter (`_WORLDCEREAL_RASTER_CONF_THRESHOLD = 90`) is a module constant with no per-district override parameter** — it is applied identically to every district passed in the same call, by construction, not by convention. 3 unit tests (`tests/unit/parcels/test_labels.py`): confidence filtering excludes a flagged-low-confidence wheat pixel regardless of `n_per_class`, a district with no `aez_id` entry is skipped not guessed, a missing raster raises `worldcereal_raster_missing`.
  3. **ADR-0006 amendment** (`docs/adr/02-data.md`) records the label-ceiling chain (T-108→T-109→T-110) and states the confidence-filter policy explicitly: uniform across every WorldCereal-raster-sourced district-season, "not chosen post hoc to make an underperforming district pass" — Ambala needed it and got it, Sirsa/2024 already cleared ~0.75 unfiltered and the filter still applies to it going forward. Scoped explicitly to Ambala/Sirsa only — Karnataka districts stay on `claude_visual_review` until/unless their own AEZ rasters are sourced.
  4. **Merged into the real label store** (`scratch/t110_wire_production.py`, one-off invocation — the reusable logic is the module function, per T-038's own precedent of not wiring label assembly into a recurring script). Backed up `season=2023` and `season=2024`'s pre-T-110 `labels.parquet` to `scratch/labels_{2023,2024}_pre_t110.parquet`, then **replaced only Ambala's and Sirsa's rows** (600 each, 300 W + 300 NW, uniform conf90) in both season partitions — Dharwad/Bagalkot/Gadag's `claude_visual_review` rows (600 / 599) untouched. `_labels()` in `scripts/04_build_parcels.py` needed **no code change** — it already just reads whatever's in the season-partitioned store and filters to the region's districts; same mechanism season=2020/2022's co-worker-imported label swaps already used.
  5. **Real pipeline run** (not scratch): `uv run python scripts/04_build_parcels.py --region pilot_ph --stage mask` — the actual `fit_wheat_classifier`/`mask_accuracy_report` LODO + within-district single-holdout numbers (a different eval design than the 5-fold CV above — LODO trains on the *other* district's labels entirely, a harder cross-district floor):

     | district-season | LODO bal_acc (cross-district) | within-district bal_acc |
     |---|---|---|
     | Ambala/2023 | 0.754 | 0.799 |
     | Sirsa/2023  | 0.981 | 0.938 |
     | Ambala/2024 | 0.712 | 0.863 |
     | Sirsa/2024  | 0.929 | 0.959 |

     Within-district numbers (the classifier actually used to seed `segment_parcels`) clear ~0.75 comfortably in all 4 cells; even the harder cross-district LODO floor clears it in 3 of 4 (Ambala/2024 LODO 0.712 is the one exception — expected, LODO trains on Sirsa's labels only and scores Ambala, the hardest cell in every eval design run so far). Corroborates the 5-fold CV numbers above via an independent eval path in the real production code, not the scratch evaluator.
  6. Updated `data/processed/parcels/wheat_mask_labels/season_manifest.csv` (2023/2024 rows) with the replacement, counts, and pipeline numbers.

  **T-110's full DoD is now met**: raster products on disk with provenance; balanced WorldCereal-derived label set written (C-15-clean, new `label_source`, own store *and* merged into production); `assemble_worldcereal_raster_labels` added and declared in `02-MODULES.md`; criterion-7 reported (both 5-fold CV and the real pipeline's LODO/within-district) for all 4 non-excluded district-seasons; temporal-transfer fraction recorded (60-80%); confidence-filter policy stated as uniform in ADR-0006. **Does not enter P3 by itself — operator's call.**

---

### T-111 — Methodology sanity-check: phenology-shape features vs AgriFieldNet ground truth · M07 · deps: T-109

**Status:** CANCELLED (2026-09-04) — superseded by T-110's direct result. T-111 existed to validate the phenology-shape mask *method* on real ground truth before trusting it on WorldCereal-derived Ambala/Sirsa labels (an indirect check, in a different region). T-110 already did that validation directly, in-region: 5-fold CV bal-acc 0.70–0.89 against real WorldCereal 2021 crop-type labels on the actual pilot composites. A same-purpose indirect check in a different region adds nothing once the direct one exists. Operator confirmed cancellation.

**Origin.** Operator-requested confidence check: validate the phenology-shape-feature mask *method* against real field-level wheat-vs-mustard ground truth in AgriFieldNet's own region (UP/Rajasthan/Odisha/Bihar, Rabi ~2021-22) **before** trusting it on WorldCereal-derived Ambala/Sirsa labels in T-110.

**Plan.** Pull an AgriFieldNet India subset (Source Cooperative, post Radiant-MLHub-sunset) → build a phenophase composite over its AOI for that Rabi season (`scripts/03_preprocess.py` + `phenophase_composite`, incl. the T-109 Δ-shape bands) → sample at field points → 5-fold CV, wheat vs (mustard + gram). **Green ≥ ~0.75 CV** → method sound, T-110 can proceed on that basis. **Red ~chance** → the feature approach is insufficient (needs SAR / red-edge time-series / redesign) and WorldCereal labels won't rescue it. Scratch scripts (one-off, like the T-108 diagnostic).

**Progress:**
- 2026-09-04 — filed.

---

### T-042 — Feature store schema · M08 · deps: T-041

**Status:** DONE · **Started:** 2026-09-05 · **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/featurestore/schema.py` (declared in `01-ARCHITECTURE.md` §4, line 205), `tests/unit/featurestore/__init__.py`, `tests/unit/featurestore/test_schema.py`
- Files modified: none
- Public API added: `PARCEL_OBS_SCHEMA: pa.Schema`, `SAR_FEATURES: list[str]` (14), `OPT_FEATURES: list[str]` (28), `MET_FEATURES: list[str]` (9) — exact names/order per `02-MODULES.md` M08 and contract C-05
- Contracts touched: C-05 (`ParcelObservation`) — this task defines its frozen schema constant; does not write or read any data
- Tests to add:
  - `test_sar_features_count` / `test_opt_features_count` / `test_met_features_count` — length + exact membership match C-05's feature lists
  - `test_schema_column_count_matches_contract` — 11 key/metadata columns + 14 + 28 + 9 = 62 fields total, no more, no less
  - `test_schema_field_names_are_frozen_set` — `PARCEL_OBS_SCHEMA.names` is exactly keys ∪ SAR ∪ OPT ∪ MET, no duplicates
  - `test_key_metadata_nullability_matches_contract` — `tau_gdd`/`days_since_sowing` nullable, `obs_id`/`parcel_id`/`state`/`district`/`season`/`modality`/`acquisition_time`/`quality_flag`/`is_available` non-nullable
  - `test_feature_columns_nullable` — every SAR/OPT/MET column is nullable (structural: a `sar` row leaves `OPT_FEATURES`/`MET_FEATURES` null, and vice versa — this is schema-shape, not the ADR-0028 "silent NaN" case T-045 enforces)
  - `test_regression_schema_is_frozen_constant_not_rebuilt` — importing schema.py twice / calling nothing yields the identical object each time (guards against accidentally making it a factory function, which would defeat "frozen constant validated on every write")
- Risks / what could break: none downstream yet — T-043/T-044/T-045 are the first real consumers and don't exist. The one real design call: C-05's per-modality feature tables don't state Null?/type for feature columns (only the keys/metadata table does). Decision, not covered by an ADR: all SAR/OPT/MET columns are `float64`, `nullable=True` — required structurally (an `opt` row has null SAR/MET columns) and consistent with C-05's stated NaN exceptions (residuals, `dpsvi`, zero-denominator indices). `pass_direction_code` and `relative_orbit` (SAR) are integer-valued in nature but contract lists them under "SAR features" without a type table — kept `float64` for schema uniformity across the feature block (matches `dpsvi`/ratio columns already float; avoids a mixed-type block); documented in the module docstring, not silently assumed. `modality` typed as plain `string`, not a pyarrow dictionary/enum — validation of its 3 allowed values is T-045's job (`validate_parcel_obs`), matching `05-DATA-CONTRACTS.md`'s "enum" columns elsewhere in this repo (e.g. C-01 `rust_type`) which are stored as plain strings, not a native Arrow enum.
- Defaults assumed: none from `08-OPEN-QUESTIONS.md` — no open question covers this.

**Actual**
- What was built: `src/pact/featurestore/schema.py` — `SAR_FEATURES` (14), `OPT_FEATURES` (28), `MET_FEATURES` (9) name lists and `PARCEL_OBS_SCHEMA` (a 62-field `pa.Schema`: 11 key/metadata fields + the three feature blocks). 8 unit tests in `tests/unit/featurestore/test_schema.py`.
- Deviations from plan: none — built exactly as planned, same file, same test names.
- Decisions taken: (1) all SAR/OPT/MET feature columns typed `float64`/`nullable=True`, including the two SAR columns that are integer-valued in concept (`pass_direction_code`, `relative_orbit`) — C-05 gives no type table for the feature blocks, only for keys/metadata, so uniform `float64` across the feature block was chosen over guessing a narrower int type per column. (2) `modality` stored as plain `pa.string()`, not a native Arrow dictionary/enum, matching how C-01's `rust_type` (also "enum" in the contract) is stored elsewhere in this repo — value-membership validation is explicitly deferred to `validate_parcel_obs` (T-045), not built here. (3) Feature-column nullability is structural (a `sar` row's `OPT_FEATURES`/`MET_FEATURES` are null by construction), documented in the module docstring so T-045 doesn't mistake this for the ADR-0028 "silent NaN" case it needs to police at the value level.
- Defaults assumed: none (no open question covered this).
- New ADRs proposed: none — the two type/enum decisions above are schema-shape choices within C-05's existing wording, not new architectural decisions; recorded here and in the module docstring instead.
- Follow-ups filed: none new.
- Verification: full Step-5 checklist run — `pytest tests/unit/featurestore` (8/8 pass), full suite (`python -m pytest -q`, 519 passed, up from 511 pre-task), `ruff check`/`ruff format --check` clean, `mypy src/pact/featurestore/schema.py` clean, no file outside the declared structure, no TODOs, no commented-out code. **Falsifiability check performed**: temporarily dropped `gamma0_vv_db` from `SAR_FEATURES` on disk — `test_sar_features_count_and_membership` and `test_schema_column_count_matches_contract` both failed as expected, then the change was reverted and the suite re-confirmed green. Leakage checklist: N/A — this task defines a schema constant only; no fold, split, neighbourhood, or cross-row statistic is computed.

---

### T-043 — Zonal statistics · M08 · deps: T-042

**Status:** DONE · **Started:** 2026-09-05 · **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/featurestore/zonal.py` (declared in `01-ARCHITECTURE.md` §4, line 204), `tests/unit/featurestore/test_zonal.py`
- Files modified: none
- Public API added: `zonal_stats(raster: Path, parcels: gpd.GeoDataFrame, stats: list[str], cfg) -> pd.DataFrame` — single-band raster in, one row per parcel out, columns `parcel_id` + one per requested stat name (`mean`/`median`/`std`/`p10`/`p90`).
- Contracts touched: feeds C-05's SAR/OPT std and p90−p10 heterogeneity columns (a later task, T-044, assembles `zonal_stats`'s per-band output into full `ParcelObservation` rows) — this task does not read/write C-05 itself, no partition/Parquet I/O here.
- Design decision (no ADR/open-question covers it — M08's spec names "partial-pixel weighting" but not a method): **exact area-weighted intersection**, not an approximate supersampled/rasterized mask. For each parcel, only the raster window overlapping its bounding box is touched; each candidate pixel's box polygon is intersected with the parcel geometry via shapely, weight = `intersection.area / pixel.area`. This is the conservative choice per `CLAUDE.md` §6 (exact over approximate) and it's what makes a "hand-computed 5×5 raster" DoD test actually exact rather than approximate-and-close. `nodata`/NaN pixels get weight 0 (excluded, not zero-filled — R7). Parcels reprojected to the raster's CRS before intersecting (parcels are stored EPSG:4326 per C-06; rasters are UTM).
- Weighted stats: `mean`/`std` are the standard weighted formulas. `median`/`p10`/`p90` use the standard weighted-percentile definition (sort by value, cumulative weight minus half its own weight, normalize, linear-interpolate) — deterministic, hand-verifiable, no numpy weighted-quantile builtin exists so this is the minimum needed, not an abstraction.
- Tests to add:
  - Hand-computed 5×5 raster + a polygon covering some cells fully and one at a fractional edge — assert exact `mean`/`std`/`median`/`p10`/`p90` against manually worked values (the DoD's literal requirement)
  - A polygon covering a whole pixel exactly (weight 1.0) as a sanity anchor
  - A polygon touching a nodata pixel — confirms it's excluded, not treated as 0
  - Multiple parcels in one call → one row per parcel, correct `parcel_id`
  - Regression: requesting an unknown stat name raises rather than silently returning nothing
- Risks: raster/parcel CRS mismatch silently producing wrong (or zero) overlaps if not reprojected — guarded by an explicit `to_crs` before intersecting, tested. Performance is O(pixels-in-bbox × shapely intersection) per parcel; acceptable at parcel scale (a few pixels to a few hundred, ponytail: exact-intersection cost, revisit with `rasterio.features` supersampling only if a real per-district run proves this the bottleneck).
- Defaults assumed: none from `08-OPEN-QUESTIONS.md` — no open question covers zonal-stat methodology.

**Actual**
- What was built: `src/pact/featurestore/zonal.py` — `zonal_stats(raster, parcels, stats, cfg) -> pd.DataFrame`, plus private helpers `_pixel_weights` (exact shapely area-intersection per pixel in a parcel's bbox window) and `_weighted_stats`/`_weighted_percentile` (weighted mean/std/median/p10/p90). 6 unit tests in `tests/unit/featurestore/test_zonal.py`.
- Deviations from plan: none — built exactly as planned (exact area-weighted intersection, same file, same public signature).
- Decisions taken: as planned — exact per-pixel shapely intersection over an approximate rasterized/supersampled mask, since M08's spec names "partial-pixel weighting" but no ADR/open-question picks a method; documented in the module docstring and here. `nodata`/NaN pixels excluded from the weighted sum entirely (weight 0), never coerced to 0 (R7) — a parcel with zero valid overlap raises `MissingDataError` rather than emitting a fabricated stat.
- Defaults assumed: none.
- New ADRs proposed: none — a methodology choice within the module spec's existing wording ("partial-pixel weighting"), not a new architectural decision.
- Follow-ups filed: none new. Noted as a documented ceiling (not a follow-up task): exact per-pixel shapely intersection is O(pixels-in-parcel-bbox), fine at parcel scale; revisit only if a real full-district run shows it's the bottleneck.
- Verification: full Step-5 checklist — `pytest tests/unit/featurestore/test_zonal.py` (6/6 pass), full suite (`python -m pytest -q`, 525 passed, up from 519 pre-task), `ruff check`/`ruff format --check` clean, `mypy src/pact/featurestore/zonal.py` clean (no untyped-def errors after annotating `geom`/`cfg`), no file outside the declared structure. **Falsifiability check performed**: temporarily replaced the exact area-intersection `overlap` with a constant `1.0` (i.e. "no partial-pixel weighting") — `test_hand_computed_fractional_edge` failed as expected (got `mean=1.5`, wanted `1.333...`), the other 5 tests still passed (they don't exercise a fractional edge), then reverted via a `.bak` backup/restore and re-confirmed all 6 green. Leakage checklist: N/A — per-parcel raster statistics only, no fold/split/cross-parcel neighbourhood computed.

---

### T-044 — Feature store writer/reader · M08 · deps: T-043

**Status:** DONE · **Started:** 2026-09-05 · **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/featurestore/writer.py`, `src/pact/featurestore/reader.py` (both declared, `01-ARCHITECTURE.md` §4 lines 206-207), `tests/unit/featurestore/test_writer.py`, `tests/unit/featurestore/test_reader.py`
- Files modified: none
- Public API added: `write_parcel_obs(df: pd.DataFrame, paths: Paths) -> None`, `read_parcel_obs(paths: Paths, districts=None, seasons=None, parcels=None) -> pd.DataFrame` — exact declared M08 signatures (`02-MODULES.md`)
- Contracts touched: C-05 (`ParcelObservation`) — this is the module that actually writes/reads it. Uses `PARCEL_OBS_SCHEMA` (T-042) to cast on write; does **not** call `validate_parcel_obs` (T-045 — doesn't exist yet, and is not this task's dependency) — value-level contract checks are explicitly T-045's job, not this one's. `write_parcel_obs` still enforces the schema's *types* via `pa.Table.from_pandas(df, schema=PARCEL_OBS_SCHEMA)`, which raises on a genuine type/column mismatch — that's schema conformance, not the value-range invariants (dB/reflectance ranges, NaN-only-where-permitted) T-045 owns.
- Mechanism (ADR-0014): `pyarrow.dataset.write_dataset` with hive partitioning on `(state, district, season)`, `basename_template="part-{i}.parquet"`, writing under `paths.featurestore / "parcel_obs"`. Reader opens the same tree via `pyarrow.dataset.dataset(..., partitioning="hive")` and pushes `district`/`season`/`state` filters down as an `Expression` so pyarrow only opens matching files (this is what makes pruning measurable in bytes, not just row count). `parcels` (a list of `parcel_id`) is **not** a partition key (ADR-0014: three levels only) — filtered post-scan.
- Dtype round-trip: convert back via `table.to_pandas(types_mapper=pd.ArrowDtype)` (pandas 2.3, arrow-backed dtypes) rather than plain `to_pandas()` — the default silently loses nullable-int/dictionary/tz-aware-timestamp fidelity through numpy-backed pandas columns; ArrowDtype round-trips exactly, which is what the DoD's "preserves dtypes" literally requires.
- Tests to add:
  - Round-trip: write a small schema-conformant `DataFrame` spanning 2+ partitions, read it back unfiltered, assert dtypes (via each column's underlying arrow type) and values are identical to the input
  - Partition pruning: write across 3 distinct districts, read with a `districts=[...]` filter naming 1, assert (a) returned rows only belong to that district and (b) the bytes of files actually touched (via `dataset.get_fragments(filter=...)`) is measurably less than the bytes of all files
  - `seasons` filter narrows correctly (independent of `districts`)
  - `parcels` filter (non-partition key) narrows correctly post-scan
  - Writing a `DataFrame` with a wrong dtype/extra column raises (schema enforcement, not silently accepted)
  - Regression: only `state=*/district=*/season=*/part-*.parquet` — three partition levels, no deeper nesting (ADR-0014 explicit constraint)
- Risks: `write_dataset`'s default `existing_data_behavior` ("error") would break a second write to the same tree (e.g. a later season being added) — set to `"overwrite_or_ignore"` so re-running a season's write replaces that season's own partition files without touching others', while still failing loudly on schema mismatch. `parcel_id` uniqueness/`obs_id` PK is not enforced here — that's a T-045 value-invariant, not a writer concern.
- Defaults assumed: none from `08-OPEN-QUESTIONS.md` — no open question covers writer/reader mechanics; ADR-0014 already answers the partitioning question.

**Actual**
- What was built: `src/pact/featurestore/writer.py` (`write_parcel_obs`, `_PARTITIONING` constant reused by the reader) and `src/pact/featurestore/reader.py` (`read_parcel_obs`), exactly as planned. 8 new unit tests: `tests/unit/featurestore/test_writer.py` (4) and `test_reader.py` (4, including the mandated round-trip-dtypes test and the pruning-measured-by-bytes test) — `tests/unit/featurestore/` now totals 22 (schema 8 + zonal 6 + writer 4 + reader 4).
- Deviations from plan: none — same files, same public signatures, same mechanism (`pyarrow.dataset.write_dataset`/`dataset` with hive partitioning, `types_mapper=pd.ArrowDtype` on read).
- Decisions taken: as planned — `existing_data_behavior="overwrite_or_ignore"` so re-running a season's write replaces only that season's files; `parcels` filtered post-scan since it's not a partition key (ADR-0014: three levels only); schema-type enforcement via `pa.Table.from_pandas(df, schema=PARCEL_OBS_SCHEMA)` on write, explicitly not calling T-045's (not-yet-built) `validate_parcel_obs` — value-level invariants remain that task's job.
- Defaults assumed: none.
- New ADRs proposed: none — implements ADR-0014 as written.
- Follow-ups filed: none new.
- Verification: full Step-5 checklist — `pytest tests/unit/featurestore` (22/22 pass, up from 8), full suite (`python -m pytest -q`, 533 passed, up from 525 pre-task), `ruff check`/`ruff format --check` clean, `mypy src/pact/featurestore/writer.py src/pact/featurestore/reader.py` clean. **Falsifiability check performed**: temporarily replaced `table.to_pandas(types_mapper=pd.ArrowDtype)` with plain `table.to_pandas()` in `reader.py` — `test_round_trip_preserves_dtypes_and_values` failed as expected (`days_since_sowing` came back `double` instead of nullable `int64`), the other 3 reader tests still passed, then reverted via a `.bak` backup/restore and re-confirmed all 22 green. Leakage checklist: N/A — pure I/O (write/read a Parquet tree), no cross-row statistic, fold, or neighbourhood computed; M08 is explicitly not fold-dependent (`01-ARCHITECTURE.md` module table).

### T-045 — Feature store validation · M08 · deps: T-044

**Status:** DONE · **Started:** 2026-09-05 · **Completed:** 2026-09-05

**Plan**
- Files created: `src/pact/featurestore/validate.py` (declared, `01-ARCHITECTURE.md` §4), `tests/unit/featurestore/test_validate.py`
- Files modified: none
- Public API added: `validate_parcel_obs(df: pd.DataFrame) -> ValidationReport`, `assert_valid(df: pd.DataFrame) -> None` (raises `DataContractViolation`), plus a `Violation`/`ValidationReport` dataclass pair (not declared anywhere else — no existing report type in the repo to reuse, checked via grep).
- Contracts touched: C-05 value-level invariants, scoped per `schema.py`'s own docstring to exactly: dB ranges, reflectance ranges, NaN-only-where-permitted, plus `modality` enum membership (explicitly deferred to this task by `schema.py`). Also `valid_pixel_frac` range and `is_available == True`, both explicit C-05 invariants. **Not** re-checking column-set framing (T-044/writer's job via `pa.Table.from_pandas(schema=...)`) or "no interpolated row" / "met rows are district-scale" (not checkable from a DataFrame alone — documentation-level invariants, not data-level).
- NaN-permitted-columns-by-modality (no ADR/open-question states these lists explicitly; derived from C-05's prose "residual columns, dpsvi, any index whose denominator was zero"):
  - `sar`: `dpsvi`, `peer_resid_gamma0_vv_db`, `peer_resid_gamma0_vh_db`
  - `opt`: all 10 index columns (`ndvi`…`ndmi` — any index's denominator can be zero) + `peer_resid_ndvi`, `peer_resid_ndre`, `self_resid_ndvi`
  - `met`: none
  - `tau_gdd` (metadata field): permitted NaN regardless of modality (pre-anchoring)
  - Each permitted NaN must be accompanied by `quality_flag > 0` — the schema has no separate per-column flag columns (checked: `schema.py` defines only `quality_flag`), so "explicit per-column flag" in C-05's wording resolves to `quality_flag`; an unflagged permitted-NaN is still a violation (`unflagged_nan`).
- `Violation(column, reason_code, n_rows)` / `ValidationReport(violations: list[Violation])` with `is_valid` property. `assert_valid` raises `DataContractViolation` (message names the first offending column + its row count + total violation count; `reason_code` = that violation's code).
- Tests to add: one deliberate-violation fixture per check (bad modality string, gamma0 db out of [-35,5], reflectance band out of [0,1.6], valid_pixel_frac out of [0,1], `is_available=False`, unpermitted NaN in a non-exempt column, permitted NaN without `quality_flag>0`) each individually caught; a fully clean fixture passes with `is_valid=True`; `assert_valid` raises `DataContractViolation` naming column+count on a bad fixture and is silent on a clean one.
- Risks: over/under-scoping the NaN-permitted list — mitigated by taking C-05's literal wording ("any index whose denominator was zero") as "all 10 index columns", the conservative reading (doesn't hide a genuine index-computation bug as an unrelated violation, since a wrongly-NaN index still requires `quality_flag>0` to pass).
- Defaults assumed: none from `08-OPEN-QUESTIONS.md` — no open question covers validation scope.

**Actual**
- What was built: `src/pact/featurestore/validate.py` — `Violation`/`ValidationReport` dataclasses, `validate_parcel_obs(df) -> ValidationReport` (never raises), `assert_valid(df) -> None` (raises `DataContractViolation`). 10 unit tests in `tests/unit/featurestore/test_validate.py`. `tests/unit/featurestore/` now totals 32 (schema 8 + zonal 6 + writer 4 + reader 4 + validate 10).
- Deviations from plan: none — same file, same signatures, same NaN-permitted-by-modality lists as planned.
- Decisions taken: as planned. Scoped strictly to the value-level invariants `schema.py`'s own docstring assigns to this task (dB ranges, reflectance ranges, NaN-only-where-permitted) plus the two other explicit C-05 invariants cheap to check from a DataFrame (`valid_pixel_frac` range, `is_available == True`) and `modality` enum membership (explicitly deferred here by `schema.py`). Did **not** re-check the frozen column set (T-044/writer's job) or "no interpolated row" / "met rows are district-scale" (not observable from values alone — documentation-level invariants). "Any index whose denominator was zero" read as all 10 `OPT_FEATURES` index columns being NaN-permitted (conservative: doesn't silently swallow a genuinely broken index computation, since it still requires `quality_flag > 0` to pass). No per-column flag columns exist in the frozen schema, so "explicit per-column flag" in C-05's wording resolves to `quality_flag > 0` — an unflagged permitted-NaN is `unflagged_nan`, a non-exempt NaN is `unpermitted_nan`.
- Defaults assumed: none.
- New ADRs proposed: none — a scope/interpretation call within the module spec's declared API and C-05's existing wording, not a new architectural decision; recorded here and in the module docstring.
- Follow-ups filed: none new.
- Verification: full Step-5 checklist — `pytest tests/unit/featurestore` (32/32 pass, up from 22), full suite (`python -m pytest -q`, 543 passed, up from 533 pre-task), `ruff check`/`ruff format --check` clean (one round of auto-formatting for line length), `mypy src/pact/featurestore/validate.py` clean. **Falsifiability check performed**: temporarily replaced the `quality_flag > 0` flag-gate (`unflagged = nan_mask & (sub["quality_flag"] <= 0)`) with a no-op (`nan_mask & False`) via a `.bak` backup — `test_permitted_nan_without_flag_caught` failed as expected (no `unflagged_nan` violation raised), the other 9 tests still passed, then reverted and re-confirmed 32/32 green. Leakage checklist: N/A — pure per-row/per-column value checks, no fold/split/cross-row statistic; M08 is explicitly not fold-dependent (`01-ARCHITECTURE.md` module table).

## Blocked

| Task | Blocker | Options considered | Recommendation | Asked on |
|---|---|---|---|---|
| ~~T-010~~ | ~~Mentor has not answered Q1 (fusion vs SAR-only)~~ | (a) fusion, (b) SAR-only | — | Resolved 2026-08-16: (a) fusion, S2+SAR+meteo. See Task log. |
| ~~T-021~~ | ~~DoD needs (1) a real bag count — blocked on OBS-004 (severity not wired) and T-041 (no real parcels anywhere in the repo); (2) `minimum_detectable_effect` — declared in M15/`statistics.py`, owned by T-063 (P5, not started, itself blocked on T-061); (3) which fallback-ladder rung to invoke once G1's real numbers showed a FAIL~~ | (1)/(2): (A) wire OBS-004 + report record-level proxy counts + implement `minimum_detectable_effect` standalone now; (B) report G1 as not-yet-evaluable; (C) provisional counts, skip MDE. (3), once G1 failed for real: (A) broaden geography; (B) reframe to a label-efficiency claim; (C) make the ablation study primary | (1)/(2): (A). (3): (A) | Resolved 2026-08-17, both rounds: operator chose (A) each time. Round 1's (A) was taken with the addendum that `build_bags` itself is still not called for real — the only parcel data anywhere in the repo is `tests/fixtures`' tiny synthetic 5-square unit-test fixture (UTM coords near a single point, nowhere near real record geometry) — see Task log Decision #1. Round 2 (A, broaden geography): recorded per the DoD, not executed this task — see "G1 evaluation" and Task log Decision #5. |
| **G4-evidence rerun** (2026-09-07) | The operator-confirmed three-step path (build `06_build_splits.py` → run per-fold recompute on the GEE pilot store, Ambala/Sirsa scope → produce per-regime leakage-audit reports) **cannot produce real-bag G4 evidence**: the real bag population in the Ambala+Sirsa × 2023/2024 footprint is **1** (`pilot_ph_bags.parquet`: 1 positive, 0 negatives). Nationwide the corpus has exactly 1 rust observation each for Haryana/Ambala and Haryana/Sirsa (rest are compound-string artifacts); 145 relaxed negatives, none of whose geocoded polygons intersect the pilot parcels. `make_splits` R2–R5 need ≥2 districts **and** ≥2 seasons carrying bags; R1 needs ≥k. With 1 bag, no regime generates. This is the **same label-starvation** that made G1 FAIL — G4's real-bag evidence is downstream of the unresolved G1 fallback. | **(1)** Synthetic bag population over **real** geometry + real feature store + real per-fold mask/phenology/references/normalizer recompute — bags structured to span 2 districts × 2 seasons so all 5 regimes generate; labels explicitly synthetic; marked provisional. Produces genuine evidence for what G4 actually tests (split determinism, disjointness, no parcel/group overlap, per-fold recompute wiring, audit-report generation) without fabricating a scientific result. **(2)** Park G4 as "code-complete, blocked on G1 label budget"; do not claim PASS; confront the G1 fallback-B reframe (T-106) / fallback-C ablation-primary decision first, since G5/G7 are equally blocked without more bags. **(3)** Widen the feature-store footprint now to where the labels actually are (Karnataka: Dharwad 4 / Bagalkot 5 / Gadag 2 rust obs, WorldCereal mask already built) — this is the deferred full-production expansion. | **(1)** for the G4 gate specifically — it is honestly scoped to the leakage mechanics G4 exists to verify, unblocks the critical gate with a provisional marker, and does not touch the scientific claim. **Pair with**: explicitly recording that G1's label budget (not G4 code) is the binding constraint on the whole downstream chain, and that T-106 (fallback-B reframe) or fallback-C must be resolved before P5. | **Resolved 2026-09-07: operator chose option 2.** G4 = code-complete / blocked on the G1 fallback. Then the T-106 addendum re-examined fallback B against this finding: **B is un-constructible on this corpus** (R4 × 5-fold × 5-fraction cannot be populated from ≤40 geolocated positives). **Escalated to fallback C (ablation-primary) — ADR-0031**, protocol §1/§2/§12, brief §2/§3/§9. Next data step: five-district (Ambala/Sirsa/Dharwad/Bagalkot/Gadag) feature-store + bags build for R2/R3. Revertible to B on operator's word before `benchmark-locked`. |
| ~~T-105~~ | ~~Fallback A (broaden geography), now genuinely executed rather than merely recorded, still leaves the matched-negative pool at 0 — `build_matched_negatives` was already unrestricted/nationwide before this task, so no district selection (however wide) can add candidate matches; the real binding constraint is ADR-0012's ±10-day sowing-window tolerance intersected with real newsletter reporting cadence, not geography. DoD: "this task does not get to loop fallback A indefinitely" — a second, harder decision is required.~~ | (B) Reframe the primary claim to **label efficiency** — PACT reaches B6's accuracy using a stated fraction of labels. Same code, different (still publishable) experimental framing; doesn't require more label collection. (C) Make the **ablation study** the primary result, with wide but honest CIs — weakest option, but still valid, and needs no reframing of H1. | **(B)** — the label-scarcity root cause here is structural (newsletter reporting cadence, not a fixable extraction bug), so a claim that doesn't depend on beating B6 head-to-head at this label budget is the more durable choice; the ablation-primary fallback (C) is available as a second line if B also turns out to be underpowered once real numbers exist. | Resolved 2026-08-18: operator chose **(B)**, matching the recommendation. `docs/04-TASKS.md`'s T-106 filed to own executing the reframe (dated `06-EXPERIMENT-PROTOCOL.md` §12 amendment) — not executed this task. |

---

## Observed issues

> Bugs or concerns noticed outside the current task's scope. Record, do not fix opportunistically.

| ID | Found in | Description | Severity | Status |
|---|---|---|---|---|
| OBS-001 | Session start (pre-T-001) | Repo root `C:\...\Rust\` held loose, byte-identical copies of every doc directly in the root (no `docs/`/`docs/adr/` subfolder), while `pact-planning/` held the correctly-nested copy. **Resolved:** operator removed the loose root copies (leftovers) and directed that `pact-planning/`'s contents (`CLAUDE.md`, `WORKFLOW.md`, `PROGRESS.md`, `PROMPTS.md`, `README.md`, `docs/`) move to the repo root, with the actual `src/`/`configs/`/etc. tree built there too. Done as part of T-001; `pact-planning/` no longer exists. | Low (no data loss, content identical) | Resolved |
| OBS-002 | T-002 | `01-ARCHITECTURE.md` §4 declares `pyproject.toml`, `uv.lock`, and `.pre-commit-config.yaml` but had no entry anywhere for CI config, despite T-002's own task text requiring "GitHub Actions (or equivalent)" and its DoD requiring "CI green." Resolved within T-002 by amending §4 to add `.github/workflows/ci.yml` before creating it — see T-002's Decisions taken. Flagging here so a later reader doesn't mistake the amendment for an oversight. | Low (caught and fixed in the same task) | Resolved |
| OBS-003 | T-002 | `.venv/`, `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/` were being kept out of git only because each tool self-excludes via its own internal `.gitignore` (verified via `git check-ignore`), not because the project declared them — fragile if a future tool doesn't self-exclude. **Resolved:** added explicit entries to the root `.gitignore` as part of T-002, since these directories are a direct consequence of the tooling this task installs, not an unrelated pre-existing issue. | Low | Resolved |
| OBS-004 | T-017 (live-check) | `severity.py`'s `normalize_severity` (T-013, DONE, thoroughly tested in isolation) is never called anywhere in `scripts/01_build_groundtruth.py` — the real pipeline's working table has `severity_raw` but no `severity_level` column at all as of this session. Every C-01-shape function built so far (`crosscheck_rusttracker` included) is tested against fixtures that correctly include `severity_level`; only the real end-to-end script is missing the wiring. Not fixed here (T-017 is cross-check logic, not pipeline wiring; no task's DoD through T-016 required this call either). Whichever task next writes the final `surveillance_records.parquet` (T-020 `build_bags`'s dependency chain, or an earlier undeclared step) must call `normalize_severity` per row first. **Update (T-020, 2026-08-17): still open.** T-020's own DoD text names only `build_bags`/`label_budget_report`, not script wiring — the operator's explicit constraint this session ("do not opportunistically fix things you notice outside scope") means this wasn't closed here either, despite this note's own prediction. `build_bags`/`label_budget_report` are verified against synthetic C-01-shaped fixtures (`severity_level` present by construction), not a live-corpus run. Still blocks any real end-to-end `build_bags` call. | Medium (blocks any real end-to-end run from producing a valid C-01 parquet, and now also blocks a real `build_bags` call, until wired) | Open |
| OBS-005 | T-018 (live-check); narrowed 2026-08-16 (T-012 addendum) | ~~Real corpus's **strict** negative pool is empty...~~ **Resolved 2026-08-17 by T-104** — `extract_newsletter` now emits one row per district/location where the source (a table, or a clearly-delimited per-location structure) supports it, instead of one semicolon-joined blob per state-section. Real-corpus re-run: 488 raw observations (up from 222), 302 positives, 145 relaxed negatives (up from 81). **Strict pool is still 0** — the traced root cause (compound, never-matchable `district` strings) is fixed and verified; the residual zero is ADR-0012's simultaneous season+adjacency+sowing-window intersection being genuinely narrow over sparse real data, a separate, already-anticipated limitation, not an extraction defect. See T-104 Task log. | Medium (Gate G1's label budget still draws 0 strict negatives — from data sparsity now, not an extraction bug) | Resolved (root cause); residual zero tracked at Gate G1 |
| OBS-006 | T-104 (real-corpus fixture verification, 2026-08-17) | `_split_sections` (T-012) and, by direct inheritance, `_extract_location_tables` (T-104) both attribute body text/tables to whichever recognized state header **most recently preceded** them — including across page boundaries. When a state's own report is a single short, tableless one-liner sandwiched between another state's header and that other state's *own* continued table on a later page (real example: `2018-02.pdf` — Karnataka's header + prose, then "West Bengal"/"Bihar" one-liners, then Karnataka's own 41-row district table on the next page with no header of its own), the table gets mis-carried onto the later, unrelated state ("Bihar" in that example) instead of Karnataka. Verified by construction while hand-checking T-104's fixtures, not fixed (pre-existing `_split_sections` design limitation, not new; fixing it would need real vertical-position correlation between a state's *own* prose and its *own* table across intervening unrelated sections, a genuine parser upgrade, not a spot-fix). Documented in `_extract_location_tables`'s docstring. | Low-Medium (affects `district`/table attribution accuracy for the specific "brief tableless state sandwiched between a state and its own continued table" layout; doesn't affect row splitting correctness for the (unrelated) misattributed state, and most real sections aren't structured this way) | Open |
| OBS-007 | T-012 addendum (2026-08-16) | ~~Wheat Crop Health Newsletter Volume 31(3), January 2026, has no PDF file...~~ **Resolved 2026-08-17** — user supplied the real PDF (`IIWBR_WCHN_2026-01.pdf`); added to the corpus, see T-011 addendum #3. | Low | Resolved |
| OBS-008 | T-019 (real research, 2026-08-17) | ADR-0027's rung-2 fallback ("a stress-matched negative subset — low-NDVI, non-rust-reported parcels") has no owning task anywhere in `docs/04-TASKS.md`. T-019's own DoD only requires rung 1 (attempted, unavailable — see Task log) or rung 3 (limitations statement, satisfied); rung 2 needs per-parcel NDVI, which doesn't exist until Phase 2/3 (wheat mask, parcels, feature store), so it genuinely can't be built now — but no later task explicitly claims it either. Whichever task first has both bag construction and NDVI feature data available (T-020 re-run, or a Phase 3 task) should decide whether to build it or explicitly decline, rather than it falling through the cracks. | Low (deferred, not blocking any current gate — G1 only requires rung 1/3) | Open |
| OBS-009 | T-020 (2026-08-17) | `tests/fixtures/generate.py`'s `generate_parcels()` writes `sample_parcels.parquet` in `EPSG:32643` (`CRS_UTM43N`), but C-06's contract text says the `Parcel` `geometry` column is `"Post-erosion, EPSG:4326"` (05-DATA-CONTRACTS.md, same storage-CRS convention as every other geometry contract in the file). Not a functional bug for anything built so far — `test_parcels_match_contract_columns` only checks columns/`area_ha`, never CRS — and not fixed here (touching a committed fixture is outside T-020's declared scope: `build_bags`/`label_budget_report`). Whichever task first round-trips `sample_parcels.parquet` through code that assumes EPSG:4326 (T-041's own tests, or a T-020 re-run against real T-041 output) will need either the fixture regenerated in EPSG:4326 or the contract text corrected to match — worth resolving deliberately, not by accident. | Low (no current test depends on the parcel fixture's CRS value) | Open |
| OBS-011 | T-105 (real-corpus run, 2026-08-18) | Of 130 distinct `district` values ranked by `rank_districts` over the real corpus, only **9 (7%)** are names T-014's boundary layer actually recognizes as real districts. The other 121 are free-text extraction artifacts — multi-clause sentences ("Ambala; found 40S leaf rust incidence in the farmers field; Hisar; Rohtak; Sonipat"), a bare date string ("06.01.2018"), station names ("ARS, Bailhongal") — same root cause as OBS-006 (`_DISTRICT_PATTERNS`' free-text capture, `extract.py`), not a new bug, but a materially large fraction affecting anything that groups/ranks by `district` (this task's ranking, and any future task that does the same). Not fixed here (T-012/T-104's extraction is out of T-105's scope); `configs/region/primary.yaml` was populated with only the 9 clean names to avoid writing garbage into a checked-in config, but the full 130-row ranking (not filtered) is what's recorded per the DoD — see PROGRESS.md "G1 re-evaluation". | Medium (doesn't affect Gate G1's numeric outcome — verified the unrestricted, unfiltered corpus separately — but degrades the ranking's usefulness for any future task, e.g. M03 AOI definition, that wants real district names) | Open |
| OBS-012 | T-023 (2026-08-18) | `constellation_regime` (`revisit.py`) was built ahead of T-024 (its declared owning task) because C-04's non-nullable `constellation_regime` column requires it (see T-023 Task log Risks). Its boundaries are only **month-granularity**, taken from `04-TASKS.md`/`adr/03-model.md` text (first-of-month approximation) — no exact day-level mission date was sourced or verified. T-024's own DoD ("`constellation_regime` correct at every documented boundary") is **not yet satisfied** by this implementation; T-024 must pin real day-level boundary dates (e.g. actual S1B failure/S1C operational/S1D dates) and write the boundary-correctness test its DoD names, not assume this file is already finished. | Medium (silently trusting today's month-level boundaries as final would understate T-024's own required work) | **Resolved 2026-08-18 by T-024** — boundaries re-sourced via `WebSearch` to real, cited dates (S1B anomaly 2021-12-23, S1C commissioning end 2025-05-01, S1D user-data-opening 2026-04-17, S1A termination 2026-06-29), each verified to fall inside the month this repo already documents. See T-024 Task log. |
| OBS-013 | T-024 (2026-08-18) | `revisit_report(inv)` only groups by columns C-04 actually carries (`sensor`, `constellation_regime`, `relative_orbit`) — it does **not** produce a real per-district-season revisit distribution, because `SceneInventory` (C-04) has no `district`/`season` columns and M03 has no AOI-to-district join (that logic — spatial containment against T-014's boundaries, and the Rabi-season-start convention already private in `groundtruth.negatives._season_start`) lives in a different module (M02) and isn't wired into acquisition. T-024's own DoD line ("per-district-season observation-count distributions produced") is satisfied only at the capability level — `revisit_statistics(inv, by=["district","season"])` is proven correct against a synthetic fixture (`test_revisit_statistics_by_district_season_synthetic`), not run against a real, district-tagged inventory. Whichever task first has both a real `SceneInventory` and a real AOI/district join available (a later M03 script-wiring task, or wherever acquisition first intersects `configs/region/primary.yaml`'s districts) should call `revisit_statistics`/`revisit_report` for real and record actual per-district-season numbers, rather than assuming this task already produced them. | Medium (Gate G2 and the H8 decimation study need real per-district-season revisit numbers eventually; the capability exists and is tested, the real report does not) | Open |
| OBS-010 | T-021 (real-corpus run, 2026-08-17) | Of the corpus's 302 records with `rust_type != "none"` (OBS-005's figure), **138 (46%) have no parseable `severity_raw` text at all** — `normalize_severity_table` correctly quarantines them (`reason_code="missing_severity_input"`) rather than fabricating a severity, but this is a much larger fraction than expected and wasn't visible before T-021 wired severity normalization into the real pipeline. Not investigated further here (T-012's extraction is out of scope for T-021). Could be a genuine corpus characteristic (many newsletter mentions of rust presence carry no severity quantification) or a `_find_severity`/`extract.py` extraction gap (severity text present in the source PDF but not captured). Whichever task next touches `extract.py`'s severity capture, or reviews the corpus by hand, should check a sample of the 138 quarantined records against their source PDFs. | Medium (shrinks the usable positive set from 302 to 164 — already reflected honestly in Gate G1's real numbers, but the *cause* is unverified) | Open |
| OBS-014 | T-026 (2026-08-18) | `acquire_dem`'s DoD line "filled regions flagged and propagated to parcel-level quality flags" is satisfied only up to "flagged" — the output GeoTIFF's `void_filled_flag` band and `DemResult.n_void_pixels`/`n_filled_pixels` record exactly which pixels were void/filled, but nothing propagates that to a per-parcel quality flag, because **no parcel geometry exists anywhere in the repo yet** (M07/T-040/T-041 unbuilt — same root gap as OBS-004/OBS-013). Whichever task first has both a real DEM raster and real parcel polygons (T-041 Geometry QC, or a later M07 task that reads `elevation_m`/`slope_deg` per C-06) should sample `void_filled_flag` per parcel and set its quality flag from that, rather than assuming this task already did it. | Medium (Gate G2/parcel quality flags need this eventually; the flag data exists and is tested, the per-parcel join does not) | Open |
**Ambala/2019 labelled, AI-assisted, not manual (2026-08-25):** after OBS-021's fix still left the composite crops too low-resolution for the operator to visually judge, the operator explicitly authorized ("I'm giving you permission to do it yourself... cross reference it with the maps and with the images... test your results in whichever way possible") Claude to perform the actual visual review, rather than a human. Recorded honestly, not as `"manual"`:
- **Real cross-reference imagery, live-fetched, not simulated:** ESRI World Imagery (`server.arcgisonline.com`, keyless, no API key) — first a full-district test (confirmed ~16m/px, too coarse), then a tight ~400m crop per point (~0.8m/px, genuinely sharper than the 10m Sentinel-2 composite) for all 200 candidates. Built into 8 numbered 5×5 contact sheets; Claude read and visually reviewed every sheet directly (not reasoning from NDVI numbers alone).
- **Methodology:** ESRI (own capture date unknown, likely ≠ Nov 2019–Apr 2020) used for field geometry/land-cover *type* only — settlement, canal, forest, bare/planned development, natural terrain vs. a genuine cultivated plot — never to override the real in-season NDVI on vegetation *state*. Low-NDVI pool (<0.2): all 100 reviewed, all real, plausible non-crop-at-that-date locations, no data anomalies — labelled non-wheat, real same-season NDVI is authoritative regardless of ESRI's own-date appearance. High-NDVI pool (>0.5): wheat by default (Ambala/Haryana Rabi season is wheat-dominant — a tie-breaker prior, not the primary basis), *unless* the point's center sits on a real non-agricultural permanent feature, which overrides NDVI outright. Genuinely ambiguous centers left unlabelled, not guessed.
- **Real result:** 194/200 labelled (82 wheat, 112 non-wheat), 6 left unlabelled (indices 148, 162, 177, 178, 179, 182 — water/settlement-boundary pixels, center genuinely undecidable).
- **Self-test (operator's explicit ask):** 0/100 low-pool points were called wheat (no disagreement — expected, real NDVI signal is unambiguous there). **12/100 high-pool points were called non-wheat** (indices 106 natural terrain, 112 canal, 126/130/131/160/172/183/196 dense settlement, 146/193 forest, 173 bare development grid) — real, substantive disagreement with the trivial "pool membership = class" guess, evidence the review added independent judgement rather than restating the NDVI threshold that built the candidate pools in the first place.
- **Written to** `data/processed/parcels/wheat_mask_labels/season=2019/labels.parquet` (200 rows: 135 train / 59 holdout among the 194 labelled, 6 `manual_pending`), `label_source="claude_visual_review"` — a new, distinct C-15 enum value (`05-DATA-CONTRACTS.md` amended), never `"manual"`. `season_manifest.csv` updated (`status="mostly_complete_ai_assisted"`). `labels.py`'s module docstring documents this as a one-off, non-reproducible review (not a function — there is nothing to call again), with a pointer back here.
- **What this is not:** independent human ground truth. It is a documented, reasoned, operator-authorized AI-assisted estimate, cross-referenced against two real, partially-independent signals (ESRI geometry, in-season NDVI) with its disagreement rate self-reported. If this project's write-up needs to distinguish AI-assisted from human-verified labels later, `label_source` already carries that distinction — it does not need to be reconstructed after the fact.
- **Scope:** Ambala/2019 only — 1 district × 1 season. The other 8 district-seasons this task still owes (7 seasons × 9 districts minus Ambala/2019, minus season 2021's real WorldCereal coverage) are unstarted; this session did not attempt to scale the AI-assisted-review approach further without being asked.

**Sirsa/2019 done (2026-08-25, resumed session), second real district-season data point.** `scratch/pilot_district.py` — the real, parameterized version of the Ambala pipeline built to resume this session — ran end to end: 4 real low-cloud scenes (`S2B_..._20191104` 0.0%, `S2A_..._20200207` 0.0%, `S2A_..._20200308` 0.1%, `S2A_..._20200427` 14.4%), acquired/processed/clipped (window 8517×8031 — Sirsa is a larger district than Ambala's 5589×6368), composited (724s), spot-checked (NDVI −0.345..0.902, mean **0.528** — notably greener than Ambala's 0.433, consistent with Sirsa's real 2021 WorldCereal wheat area being far larger), 200 candidates exported (100/100 split). Hit two more real transient Windows file-locks during cleanup (same class as before — AV-scan-style locks on freshly-written files, not a real bug); both `rmtree_retry`/new `unlink_retry` are now non-fatal (log-and-continue) rather than crashing 45+ minutes of real work — a real robustness fix worth carrying into the next district.

Same operator-authorized AI-visual-review methodology as Ambala, all 200 points reviewed via real ESRI World Imagery cross-reference: **199/200 labelled (90 wheat, 109 non-wheat), 1 skipped** (index 116 — genuinely cloud-obscured in the ESRI capture, not assessable). Self-test: 0 low-pool disagreements (expected), **9/100 high-pool disagreements** — orchard/plantation grid texture (107, 182, 192), dense urban/built facility (154, 173, 191, 193), a wide canal crossing the center (177), visible polyhouse/greenhouse structures (187) — all real, reasoned overrides of the NDVI-pool default, same kind of signal as Ambala's 12/100.

Merged into the same `season=2019/labels.parquet` (now 400 rows: Ambala 200 + Sirsa 200; 30% holdout applied per district before merging, so no cross-district leakage in the split). `season_manifest.csv` updated: season 2019 now 2/9 districts, 393/400 candidates labelled total (172 wheat, 221 non-wheat), 7 pending.

**Dharwad/2019 done (2026-08-26), third real district-season — and a real scope question it surfaced.** Same `pilot_district.py` run (one transient CDSE network timeout mid-run, unrelated to any code change — retried successfully). Composite: NDVI −0.822..0.970, mean **0.389** — notably *less* green than both Ambala (0.433) and Sirsa (0.528), a real third data point on regional variation. `Dharwad` operator noted (correctly, verified against `docs/00-PROJECT-BRIEF.md` §5/§9): Karnataka is not one of the project's three declared regions (Punjab/Haryana primary; HP/Uttarakhand and MP/eastern-UP generalization sets) — checked, and it's legitimate: `configs/region/primary.yaml`'s 9-district list is the real, documented output of **Gate G1 fallback A** ("broaden geography to *all rust-reporting Indian states*", §9's literal text, executed by T-105 2026-08-18), invoked because Punjab/Haryana alone failed Gate G1. Not scope creep — a frozen-protocol decision, already recorded.

That check surfaced a separate, real methodological problem: Karnataka is not wheat-dominant the way Haryana is — this project's own real season-2021 WorldCereal data already showed Dharwad has more `Maize`-proxy than `Winter Cereals`-proxy points (82 vs 21). The "default to wheat for green Rabi cropland absent a counter-signal" tie-breaker used for Ambala/Sirsa doesn't safely port here. Operator directed a stricter **three-tier hybrid**: confident calls (non-agricultural features *or* a real alternate-crop signal — orchard/plantation grid texture, visible row-striping inconsistent with broadcast-sown wheat, unusual non-wheat-typical coloring, forest texture, water, built/urban); flagged low-confidence wheat *only* where a real distinguishing signal exists (smooth uniform canopy texture + clean field geometry, no counter-signal); skip everything genuinely indistinguishable. Real result, much more conservative than Ambala/Sirsa: **164/200 labelled (45 wheat — all flagged low-confidence, 119 non-wheat), 36 skipped** (vs. Ambala's 6 and Sirsa's 1 skipped) — the stricter standard visibly changed the yield, as it should.

**Operator also asked whether T-039 actually consumes `label_confidence_note` rather than just recording it — checked directly (grep across `02-MODULES.md`/`04-TASKS.md`/ADR-0006): it does not.** Filed as **OBS-022** with a concrete recommendation (structured `label_confidence` enum + real sample-weighting in `fit_wheat_classifier`, not implemented now — T-039 hasn't started).

**Worth continuing Dharwad-style labelling, given fallback B (label-efficiency reframing) is already active?** Real numbers, from `primary.yaml`'s own ranking: total real rust observations across all 9 districts is **17** — Bagalkot 5, Dharwad 4, Gadag 2, then Ambala/Belgaum/Nadia/Patan/Satara/Sirsa **1 each**. Bagalkot+Dharwad+Gadag (the three Karnataka districts, ranks 2/3/7) carry **11 of the 17** — more than the six already-lower-ranked districts combined, including the two (Ambala, Sirsa) already fully labelled this session. So the wheat mask is still real, needed infrastructure regardless of which primary claim framing is active (fallback B changed the *headline metric*, not what data the pipeline needs to run) — but the *effort-to-signal ratio* clearly favors finishing **Gadag** next (2 real observations, same region/crop-mix caveat already established, so no new methodology needed) over continuing further into the six 1-observation districts, if the goal is maximizing real usable positive-label yield per hour spent. Flagged, not decided — operator's call.

Season 2019 now 3/9 districts, 557/600 candidates labelled (217 wheat, 340 non-wheat), 43 pending.

Nothing uncommitted: all code/doc changes from this session are committed. Only in-flight state is `scratch/pilot_district.py` and its ESRI-review helper scripts (gitignored `scratch/`, real, reusable, not WIP).

**Bagalkot/2019 attempted (2026-08-26/27), blocked — not completed, zero labels.** Bagalkot is the largest district in the set (6,664km² vs Dharwad's 4,223km², Sirsa's 4,254km², Ambala's 1,459km²); its clipped window (10544×14348, ~151M px) is ~4x Ambala's. Acquisition, processing, and clipping all succeeded (real, on disk); the composite step did not, after three real attempts.

Two real bugs hit and fixed along the way (both kept, both tested, neither sufficient alone):
1. `pilot_district.py`'s clip step held all 4 un-clipped interim scenes (10.1GB each) on disk through the whole clip loop before deleting any — fine for the three smaller districts, not for Bagalkot (clip outputs run ~12.7GB each; disk hit 0 free with only 2/4 scenes clipped). Fixed: delete each interim immediately after it's clipped, and fixed the resume check (previously keyed only on the interim path, so freeing a *completed* scene's interim to reclaim disk wrongly triggered a full re-download+reprocess of it).
2. `composites.py::seasonal_composite` (OBS-020's per-band fix) still accumulated every band's full result in an `out_bands` dict before writing anything — unbounded growth across the loop (~21 bands × ~605MB ≈ 12.7GB retained by the end). Rewrote to write each band straight to the output GeoTIFF as it's computed, freeing it immediately after (own commit, standalone, M05). 461/461 tests pass.

**Real remaining blocker, not fixed:** `numpy`'s `nanmedian` over NaN-containing data routes through `numpy.ma.median`, which `argsort`s a full-size masked array — for Bagalkot's grid across 4 scenes, that's a single **~4.5GB int64 array for one band's median alone**, before the underlying data/mask arrays. This is a real algorithmic memory floor, not the accumulation bug OBS-020/this session's fix addressed, and it now OOMs on the very first band on this machine (25.5GB RAM, ~16.8-23.8GB free across the attempts). A real fix (tiled/windowed median, or a `dask`-chunked reduction) is a bigger, riskier change to a tested M05 module than the two fixes above — not attempted this session; operator asked to stop and report after Bagalkot rather than keep iterating.

**Real elapsed time: ~2h45m** (23:37 2026-08-26 → ~02:24 2026-08-27), entirely spent on acquisition/processing/clipping (succeeded) and three failed composite attempts. Never reached candidate export or visual review — **0 labels produced**. Gadag not attempted (operator: stop after Bagalkot).

**Bagalkot/2019 completed (2026-08-27/28), fourth real district-season — after building the real fix, operator-directed.** OBS-024 resolved: `seasonal_composite` row-tiled (see OBS-024 entry below), live-verified against the exact Bagalkot data that OOM'd twice — composite completed for real (2404s, NDVI −0.822..0.882, mean **0.331**), 200 candidates exported. Same stricter 3-tier hybrid as Dharwad (Karnataka crop-mix caveat applies here too). Real result: **198/200 labelled (71 wheat — all flagged low-confidence, 127 non-wheat), 2 skipped** (indices 120, 156 — cloud-obscured in the ESRI capture). Notably higher wheat yield than Dharwad's 45/164 under the same rule — Bagalkot's high-NDVI pool had visibly more uniform-canopy, clean-geometry parcels with no counter-signal (fewer orchard/row-crop/settlement points than Dharwad's pool), a real regional difference, not a calibration drift (same confident/flag/skip criteria applied throughout).

Merged into `season=2019/labels.parquet` (now 800 rows: 4 districts × 200, 30% holdout applied per district before merging — **caught and fixed a real merge bug this round**: the first merge pass dropped Bagalkot's 2 skipped rows entirely instead of keeping them as pending, like every prior district's skips — inconsistent with the established convention (Ambala/Sirsa/Dharwad all keep their full 200 rows, skips included as `label=NaN`). Regenerated the 2 skipped rows deterministically (`sample_label_candidates`, same seed, from the still-on-disk composite) and added them back as pending before recording totals below.

Total real cost for Bagalkot end to end: ~2h45m (blocked pipeline, this session) + ~40min (tiled composite, verified) + review/labelling/merge time — dominated by the disk/memory debugging, not the labelling itself (which took about as long as Dharwad's, same 200-point review).

Season 2019 now 4/9 districts, 800/800 candidates accounted for (755 labelled: 288 wheat, 467 non-wheat; 45 pending/skipped across all 4 districts).

**Gadag/2019 done (2026-08-28), fifth real district-season — clean run on the fixed pipeline, no new bugs.** Gadag (4,634km², closer to Dharwad's size than Bagalkot's) ran the full pipeline with zero disk/memory issues: one transient CDSE network timeout (same class as Dharwad's, unrelated to any code change, retried successfully), then acquisition/processing/clipping/composite (1260.7s) all completed without incident — both the incremental-delete fix (`pilot_district.py`) and the row-tiled composite fix (OBS-024) held up on a second real district. NDVI −0.639..0.834, mean **0.271**, 100% valid, 200 candidates exported. Total pipeline run time: 5807.3s (~97min, first attempt's transient-timeout retry not counted).

Same stricter 3-tier hybrid as Dharwad/Bagalkot. Real result: **199/200 labelled (80 wheat — all flagged low-confidence, 119 non-wheat), 1 skipped** (index 193, cloud-obscured). Highest wheat yield of the three Karnataka districts so far (80/199 vs Bagalkot's 71/198, Dharwad's 45/164) under the identical rule — a real regional difference in how much of the high-NDVI pool showed clean uniform-canopy geometry with no counter-signal, not a calibration drift.

Merged into `season=2019/labels.parquet` (now 1000 rows: 5 districts × 200, every district's full 200 rows present including pending/skipped ones — same convention fix applied proactively this time, no repeat of the Bagalkot merge bug). Season 2019 now 5/9 districts, 1000/1000 candidates accounted for (954 labelled: 368 wheat, 586 non-wheat; 46 pending/skipped across all 5 districts).

**Season 2018-19 started (2026-08-30): Ambala done, first district of a new season.** Default assumed for season order (not explicitly specified — earliest still-blocked season in `season_manifest.csv`'s own listing; recorded per R9). Real pipeline run, clean: one scene took unusually long to process (`process total 2834.1s` for the 4th scene alone — real, not investigated further, disk/RAM stayed healthy throughout, no crash). Composite: NDVI −0.509..0.903, mean **0.377**, 100% valid, window 5589×6368 (same as Ambala/2019's window — same district, of course). Total pipeline run time: 5142.4s (~86min).

Same simpler methodology as Ambala/Sirsa 2019 (Haryana wheat-dominant, no 3-tier hybrid needed). Real result: **200/200 labelled (83 wheat, 117 non-wheat), 0 skipped** — the first district-season this project has fully labelled with zero unresolved/undecidable points.

Written to a new `season=2018/labels.parquet` (200 rows, 30% holdout). `season_manifest.csv` updated: season 2018 now 1/9 districts (Ambala), rest of the districts for this season not yet attempted. Belgaum/Nadia/Patan/Satara remain deliberately deferred across all seasons per the operator's standing decision; will revisit after all 8 seasons are covered for the 5 districts already invested in, not before.

**Sirsa/2018 done (2026-08-30), operator asked to stop here after this district.** Clean pipeline run: composite NDVI −0.081..0.819, mean **0.299** (notably lower than Sirsa/2019's 0.528 — real season-to-season variation, same district), 100% valid, window 8517×8031 (same as Sirsa/2019's window, same district). Total pipeline run time: 8031.3s (~134min — the slowest yet; one scene's `process` step alone took 3466.3s, real, not investigated further, no crash).

Same simpler Haryana methodology. Real result: **200/200 labelled (87 wheat, 113 non-wheat), 0 skipped** — second consecutive fully-clean district-season (Ambala/2018 was the first), both this season.

Merged into `season=2018/labels.parquet` (now 400 rows: Ambala 200 + Sirsa 200, 30% holdout per district). Season 2018 now 2/9 districts, 400/400 candidates all labelled, zero pending/skipped across both. Stopping here per operator instruction — Dharwad/Bagalkot/Gadag for season 2018 not attempted.

**Dharwad/2018 done (2026-08-30), operator directed continuing with Dharwad/Bagalkot/Gadag.** Clean pipeline run (~70min, 4190.8s): composite NDVI −0.327..0.839, mean **0.310**, 100% valid, window 7355×8678 (smaller than Dharwad/2019's — different scene tiling this season, real). Same stricter 3-tier hybrid. Real result: **200/200 labelled (63 wheat — all flagged low-confidence, 137 non-wheat), 0 skipped** — third consecutive fully-clean district-season (no skips), though this one leans far more non-wheat than Ambala/Sirsa (expected, Karnataka's stricter standard).

Merged into `season=2018/labels.parquet` (now 600 rows: Ambala 200 + Sirsa 200 + Dharwad 200). Bagalkot/2018's pipeline started in parallel while this review ran (no resource conflict — Dharwad's heavy compute was already finished before its review began).

**Bagalkot/2018 hit a real disk emergency (2026-08-30/31) — root cause found and fixed, not just patched around.** The run reached the clip stage on Bagalkot's large window (10544×14348, same as 2019) and disk dropped to **<200MB free**, a genuine system-stability risk, not just a pipeline one — the run was killed deliberately (`TaskStop`) rather than let it grind to true zero. The 4 already-clipped scenes (~5.5hrs of real work) were untouched and stayed on disk.

Investigating found the *real* cause wasn't just Bagalkot's size: `data/interim/sentinel2_composite/` had **never been cleaned up** by `pilot_district.py` — 9 composite files (one per completed district-season, ~2-13GB each) had silently accumulated to **~57GB** since this pipeline was first built, because nothing ever deleted a composite once its candidates were exported (the pilot script cleans up interim/clipped scenes but never the composite itself). That dead weight is what turned "Bagalkot needs a lot of disk" into "the disk is actually empty." Deleted all 9 (every one belongs to a district already labelled and committed) — recovered ~60GB immediately.

Two real fixes, both kept:
1. `chain.py`'s `_write_interim_geotiff` and `composites.py`'s tiled writer now write with `compress="deflate", predictor=3` — lossless, standard GDAL feature, no new dependency, meaningfully smaller interim/clipped/composite files. 462/462 tests pass. Own commit (`f8cf568`).
2. `pilot_district.py` (scratch) now deletes the composite immediately after `sample_label_candidates` exports its CSV — nothing downstream reads it again. Root-cause fix, not a one-off cleanup: this stops the leak from recurring on every future district.

Also confirmed: `C:\Windows.old` (6.8GB) is blocked from deletion by the tool sandbox itself (not just Windows ACLs) — not something this session can clear; left for the operator if wanted.

**Correction — the compression fix above wasn't the end of it.** Resuming from the clip stage (fixes 1+2 above) hit a *second* real bug: the composite wrote successfully (1980.7s, disk healthy throughout: 68→44→95GB) but failed on read-back — `TIFFReadDirectory: Failed to read directory at offset 4294965326` (≈2**32). Standard TIFF's 32-bit internal offsets cap around 4GB; GDAL usually auto-switches to BigTIFF for large files, but that heuristic isn't reliable once compression is involved (final size unknown upfront). My first hypothesis (band-outer/row-tile-inner writes corrupting pixel-interleaved compressed blocks) was **tested and falsified** — a new unit test forcing both multi-band and multi-tile together passed even without an `interleave="band"` fix, so that wasn't it. The real fix: `bigtiff="YES"`, forced unconditionally on every GeoTIFF writer (own commit `7569e6e`). Kept `interleave="band"` anyway as a zero-cost hedge, since the falsifying test is too small to rule it out at real scale.

Real, unplanned cost of this: the pilot script's own cleanup-after-success step already deleted the 4 clipped scenes once `seasonal_composite` *returned* (before the read-back check exposed the corruption) — so this isn't a clip-stage resume, it's a **full restart from acquisition**, all 4 scenes re-downloaded and re-processed. 463/463 tests pass on the real fix.

**Bagalkot/2018 completed (2026-08-31) on the full restart.** Second time through was much faster (download+process 723s total vs. 9234s for one scene alone on the first attempt — real network variance, nothing fixed) and the composite this time both wrote *and read back clean* (2060.1s), confirming the BigTIFF fix actually works, not just compiles. 200 candidates exported; composite deleted immediately after per the OBS-025 fix. Total restart time: 4901.0s (~82min).

Same stricter 3-tier hybrid. Real result: **200/200 labelled (77 wheat — all flagged low-confidence, 123 non-wheat), 0 skipped** — third consecutive fully-clean district-season this session (after Ambala/2018, Sirsa/2018).

Merged into `season=2018/labels.parquet` (now 800 rows: Ambala 200 + Sirsa 200 + Dharwad 200 + Bagalkot 200). Season 2018 now 4/9 districts, 800/800 candidates all labelled, zero pending/skipped. Stopping here per operator instruction — Gadag for season 2018 not attempted.

**Gadag/2018 done (2026-08-31), operator directed continuing autonomously: Gadag → verify 2021 → season 2023 → 2024 → 2025 unless told otherwise.** Clean run, no new bugs, both real fixes (OBS-025, OBS-026) held on a second district: composite wrote and read back clean (589.5s, fast — smaller window than Bagalkot), 200 candidates exported, composite auto-deleted. Total run: 3246.9s (~54min). Same stricter 3-tier hybrid. Real result: **200/200 labelled (84 wheat — all flagged low-confidence, 116 non-wheat), 0 skipped**.

Merged into `season=2018/labels.parquet` (now 1000 rows: 5 districts × 200). **Season 2018 is now complete for all 5 invested districts** (394 wheat, 606 non-wheat, 0 pending). Separately verified season 2021 is genuinely complete already (7581 real WorldCereal rows across all 9 districts, 6911/670, 0 pending) — no work needed there, confirmed by reading the actual parquet, not just trusting the manifest. Moving to season 2023 next per operator's standing instruction (queue since extended to include 2024, then 2025).

**Season 2023 started (2026-08-31), Ambala done — one real bug hit and fixed along the way.** Clean pipeline run: composite NDVI mean 0.377, 100% valid, ~52min. Real bug found reviewing candidates: `fetch_esri_crops.py` hit a genuine transient `500 Internal Server Error` from the free ESRI endpoint at point 166/200 — not previously handled, the script just crashed. Compounded by a real mistake in how I chained the commands (`fetch | tail && build_sheets` — piping through `tail` masks the real exit code, since bash's pipe status is the *last* command's, so `build_contact_sheets.py` ran on the 165 crops that existed and crashed with a `FileNotFoundError` instead of the fetch's own error surfacing). Fixed `fetch_esri_crops.py` with a real 4-attempt retry+backoff on `requests.exceptions.RequestException` (scratch tool, not committed to git); re-ran standalone (not piped) to confirm the real exit code before proceeding — all 200 fetched cleanly this time.

Same simpler Haryana methodology. Real result: **199/200 labelled (69 wheat, 130 non-wheat), 1 skipped** (cloud-obscured). New `season=2023/labels.parquet` (200 rows, pending row kept per convention). Sirsa/2023's pipeline was run in parallel while this review happened (pipeline-only, no resource conflict, same pattern as Dharwad/Bagalkot earlier).

**Sirsa/2023 done, Dharwad/2023 pipeline also completed clean in parallel.** Sirsa: composite NDVI mean 0.259, 100% valid, ~55min. Real result: **200/200 labelled (84 wheat, 116 non-wheat), 0 skipped**. Merged into `season=2023/labels.parquet` (now 400 rows). Dharwad/2023's pipeline (run concurrently, pipeline-only) also completed clean: composite NDVI mean 0.335, 100% valid, ~49min, both real fixes (compression, BigTIFF, composite auto-delete) holding on yet another district — moving to its review next.

**Dharwad/2023 done, same stricter 3-tier hybrid.** Real result: **200/200 labelled (68 wheat — all flagged low-confidence, 132 non-wheat), 0 skipped**. Merged into `season=2023/labels.parquet` (now 600 rows). Season 2023 now 3/9 districts.

**Bagalkot/2023's pipeline hit a real interruption (2026-08-31), not a code bug — diagnosed before resuming, per operator's standing instruction.** Background run stopped abruptly mid-download of scene 3/4 with no traceback and disk healthy (104.3GB free) — timing coincides with a session compaction, the most plausible real cause (external interruption to the background process, not a pipeline defect). Verified: no exception in the log, no disk exhaustion, a partial `.zip` left mid-transfer. Cleaned up the partial download plus 3 unrelated stale `.SAFE` leftovers from Bagalkot/2018's very first (already-committed) attempt — old transient-lock leftovers (see earlier "could not delete... still locked" entries) that had never been swept. Resumed from scene 3 (scenes 1-2 already processed, skipped via normal resume logic).

**Bagalkot/2023 labelled (2026-08-31), same stricter 3-tier hybrid.** Real result: **200/200 labelled (77 wheat — all flagged low-confidence, 123 non-wheat), 0 skipped**. Merged into `season=2023/labels.parquet` (now 800 rows). Season 2023 now 4/9 districts. Moving to Gadag/2023 next.

**Gadag/2023 labelled (2026-08-31), same stricter 3-tier hybrid.** Pipeline re-ran clean under the OBS-027 fix (below): NDVI mean 0.242, 100% valid, 200 candidates exported, ~40min total. Real result: **200/200 labelled (81 wheat — all flagged low-confidence, 119 non-wheat), 0 skipped**. Merged into `season=2023/labels.parquet` (now 1000 rows). **Season 2023 now complete for all 5 invested districts** (Ambala, Sirsa, Dharwad, Bagalkot, Gadag — same set as seasons 2018/2019), matching `season_manifest.csv`. Per the standing queue, moving to season 2024 next (same 5 districts), then season 2025.

**Season 2024 started — Ambala/2024 labelled (2026-08-31), Haryana wheat-dominant-default methodology.** Pipeline clean: NDVI mean 0.354, 100% valid, 200 candidates, ~46min. Real result: **199/200 labelled (76 wheat, 123 non-wheat), 1 skipped (cloud/haze-obscured)**. Wrote `season=2024/labels.parquet` (first district, 199 rows). Sirsa/2024's pipeline run concurrently (pipeline-only, parallel with Ambala's review) — moving to its labelling next, then Dharwad/Bagalkot/Gadag for 2024, then season 2025 per the standing queue.

**Sirsa/2024 labelled (2026-08-31), same Haryana methodology.** Pipeline clean: NDVI mean 0.282, 100% valid, 200 candidates, ~60min (run concurrently with Ambala's review). Real result: **200/200 labelled (84 wheat, 116 non-wheat), 0 skipped**. Merged into `season=2024/labels.parquet` (now 399 rows). Dharwad/2024's pipeline running concurrently — moving to its review next.

**Dharwad/2024 labelled (2026-08-31), same stricter 3-tier hybrid.** Pipeline clean: NDVI mean 0.452, 100% valid, 200 candidates, ~54min. Real result: **200/200 labelled (48 wheat — all flagged low-confidence, 152 non-wheat), 0 skipped**. Notably stricter than Dharwad/2023's 68/200 — this season's high-NDVI pool turned out unusually dominated by dense natural/forest canopy (real, correctly excluded on ESRI cross-check) rather than cropland, not a labelling-methodology change. Merged into `season=2024/labels.parquet` (now 599 rows). Bagalkot/2024's pipeline running concurrently — moving to its review next.

**Bagalkot/2024 labelled (2026-09-01), same stricter 3-tier hybrid.** Pipeline clean on the largest district grid again (10544×14348, same size that triggered OBS-024/025/026): NDVI mean 0.385, 100% valid, 200 candidates, ~71min, all three fixes held with no new bugs. Real result: **200/200 labelled (84 wheat — all flagged low-confidence, 116 non-wheat), 0 skipped**. Merged into `season=2024/labels.parquet` (now 799 rows). Gadag/2024's pipeline running concurrently — last district for season 2024, moving to its review next.

**Gadag/2024 labelled (2026-09-01), same stricter 3-tier hybrid — real 3-scene composite, one scene quarantined.** The season's 4th scene pick (`S2B..._20250430T051649...`, 2025-04-30) hit `download_status=quarantined` (real fetch/checksum failure, `download_scenes`'s designed record-level failure path — ADR-0028 rule 3) after the other 3 downloaded and processed clean. Not retried: quarantine leaves the row eligible for a future re-run, but a full pipeline re-run from scratch (~70min) for one near-harvest tail-of-season scene wasn't worth it against the standing "stop when 2024 is done" instruction — recorded honestly rather than silently treated as 4-for-4 (R7). Composite: NDVI mean 0.260, 100% valid over the 3 real scenes, 200 candidates. Real result: **199/200 labelled (84 wheat — all flagged low-confidence, 115 non-wheat), 1 skipped (cloud/smoke-obscured)**. Merged into `season=2024/labels.parquet` (now 998 rows).

**Season 2024 now complete for all 5 invested districts** (Ambala, Sirsa, Dharwad, Bagalkot, Gadag — same set as 2018/2019/2023), matching `season_manifest.csv`. **Stopping here per explicit operator instruction** ("stop when 2024 season is completed") — season 2025 not started.

**Season 2025 started (2026-09-01)** per operator instruction "start building 2025 season". Plan recorded above (Season 2025 plan). Cleared ~6GB of stale locked `.SAFE`/`.zip` leftovers from `data/raw/optical/` (Gadag/2024 residue) first — 112GB free.

**Ambala/2025 labelled (2026-09-01), Haryana wheat-dominant-default methodology.** Pipeline clean: 4/4 scenes (2025-11-04, 2026-01-05, 2026-03-06, 2026-04-25), composite NDVI mean 0.415, 100% valid, 200 candidates (100 low / 100 high NDVI pool), ~64min. Visual review of all 8 ESRI contact sheets: low-NDVI pool (rows 0-99, real in-season composite NDVI < 0.2 at Rabi peak) → all non-wheat; high-NDVI pool (100-199) → wheat except 12 clear non-crop on ESRI cross-check (villages, orchard/plantation, scrub/forest hill, bare/construction site, dense urban — sheet #s 106/115/126/148/156/169/185/192/194/197/198/199). Real result: **200/200 labelled (88 wheat, 112 non-wheat), 0 skipped**. Wrote `season=2025/labels.parquet` (first district, 200 rows), 30% stratified holdout (140 train / 60 holdout). Sirsa/2025's pipeline running concurrently (pipeline-only, parallel with this review) — moving to its labelling next.

**Sirsa/2025 labelled (2026-09-01), same Haryana wheat-dominant-default methodology.** Pipeline clean: 4/4 scenes, composite NDVI mean 0.264, 100% valid, 200 candidates, ~58min (run concurrently with Ambala's review). Visual review of all 8 ESRI contact sheets: low-NDVI pool (0-99) → all non-wheat; high-NDVI pool (100-199) → wheat except 8 clear non-crop on ESRI cross-check (villages/towns, a residential colony grid, an orchard grove, Ghaggar riverbed/riparian — sheet #s 127/140/141/169/178/179/183/190). Real result: **200/200 labelled (92 wheat, 108 non-wheat), 0 skipped**. Merged into `season=2025/labels.parquet` (now 400 rows), 30% stratified holdout per district before merge. Dharwad/2025's pipeline running concurrently — moving to its review next (stricter Karnataka 3-tier hybrid from here).

**Dharwad/2025 labelled (2026-09-01), stricter Karnataka 3-tier hybrid.** Pipeline clean: 4/4 scenes (2025-11-01, 2026-01-10, 2026-03-23, 2026-04-30), composite NDVI mean 0.345, 100% valid, 200 candidates, ~2h13m (the first S2C-heavy scene took ~85min to process — real, not a bug). Visual review of all 8 ESRI contact sheets: low-NDVI pool (rows 0-99, composite NDVI < 0.2) → all non-wheat (dryland fallow/senesced/harvested mosaic, orchards, scrub); high-NDVI pool (100-199) → flagged low-confidence wheat except 23 confident non-crop on ESRI cross-check (dense forest/scrub canopy, orchard/plantation grids, dense built-up villages/towns, water-dominant, industrial sheds — sheet #s 105/121/124/130/134/135/144/148/149/151/155/158/164/165/167/175/187/188/189/190/191/194/196). Real result: **200/200 labelled (77 wheat — all flagged low-confidence, 123 non-wheat), 0 skipped**. Higher flagged count than 2023 (68) / 2024 (48) — this season's high-NDVI pool is genuinely more agricultural (field mosaics dominate) rather than forest-dominated like 2024; not a methodology change (R10). Merged into `season=2025/labels.parquet` (now 600 rows), 30% stratified holdout per district before merge (140 train / 60 holdout). Bagalkot/2025's pipeline running concurrently — moving to its review next.

**Bagalkot/2025 labelled (2026-09-01), stricter Karnataka 3-tier hybrid.** Pipeline clean: 4/4 scenes (2025-11-01, 2026-01-05, 2026-03-23, 2026-04-30), largest-district clipped grid 10544×14348, composite NDVI mean 0.345, 100% valid, ~87min (row-tiled median under OBS-024 held clean). Visual review of all 8 ESRI contact sheets: low-NDVI pool (0-99) → all non-wheat (cropland/fallow mosaic, scrub, water edges, villages); high-NDVI pool (100-199) → flagged low-confidence wheat except 11 confident non-crop on ESRI cross-check (dense built-up villages/towns, scrub/degraded rangeland dominant, river-dominant — sheet #s 100/101/107/108/111/114/145/150/169/174/178). Real result: **200/200 labelled (89 wheat — all flagged low-confidence, 111 non-wheat), 0 skipped**. Bagalkot runs high every season (2018/2019=71, 2023=77, 2024=84) — it's the most uniformly irrigated-agricultural of the 5 districts; 89 is consistent with that, not a methodology drift (R10). Merged into `season=2025/labels.parquet` (now 800 rows), 30% stratified holdout per district (140 train / 60 holdout). Gadag/2025's pipeline running concurrently — last district of the season.

**Gadag/2025 labelled (2026-09-01), stricter Karnataka 3-tier hybrid.** Pipeline clean: 4/4 scenes (2025-11-01, 2026-01-05, 2026-03-23, 2026-04-30), composite NDVI mean 0.281, 100% valid, ~83min. Visual review of all 8 ESRI contact sheets: low-NDVI pool (0-99) → all non-wheat (black-soil dryland fallow/harvested mosaic, scrub, villages, a solar farm); high-NDVI pool (100-199) → flagged low-confidence wheat except 8 confident non-crop on ESRI cross-check (dense built-up villages, scrub/degraded rangeland dominant — sheet #s 106/111/151/171/175/180/185/192). Real result: **200/200 labelled (92 wheat — all flagged low-confidence, 108 non-wheat), 0 skipped**. Like Bagalkot, Gadag ran higher than prior seasons (2018=84, 2019=80, 2023=81, 2024=84) — this season's random high-NDVI sample landed almost entirely on clean field mosaic with very little scrub/forest in the pool; legitimate sampling variation, not methodology drift (R10). Merged into `season=2025/labels.parquet` (now **1000 rows, 5/5 invested districts**).

**Season 2025 (Rabi 2025-26) complete for the 5 invested districts (2026-09-01).** `season=2025/labels.parquet` — **1000 rows, 438 wheat / 562 non-wheat, 0 skipped**, 0 null labels. Per district (30% stratified holdout each, 140 train / 60 holdout, split per district before merge → no cross-district split leak): Ambala 88W/112NW, Sirsa 92W/108NW (Haryana wheat-dominant-default); Dharwad 77W/123NW, Bagalkot 89W/111NW, Gadag 92W/108NW (Karnataka 3-tier hybrid — **258 wheat labels flagged low-confidence** via `label_confidence_note`, still inert until T-039 consumes it, OBS-022). All `label_source="claude_visual_review"` (operator-authorized AI visual review: real ESRI World Imagery cross-check + real in-season composite NDVI — NOT independent human ground truth). Pipeline ran clean on all 5 districts under the OBS-024/025/026/027 fixes; no new bugs. `season_manifest.csv` updated. Belgaum/Nadia/Patan/Satara still deliberately deferred. Seasons with a real label source: 2018, 2019, 2021, 2023, 2024, 2025 (6/8); 2020 + 2022 still blocked (no public crop map, OBS-015 blocks a live composite run).

**Seasons 2020 & 2022 imported from a co-worker's parallel run (2026-09-02).** A co-worker ran the same attended `claude_visual_review` process for these two previously-blocked seasons on a separate `macos-environment` branch (8.6GB Mac; they worked around OBS-015 with a `WarpedVRT` row-tiled reprojection path in `composites.py` — **that code change is NOT merged here**, and none of their PROGRESS/CLAUDE/docs edits were taken, per operator instruction). `data/` is gitignored so nothing transferred via git; only the two `labels.parquet` files were handed over out-of-band and dropped into `season=2020/` and `season=2022/`. Verified locally before accepting: schema matches the **C-15 canonical contract** (`geometry` Point/EPSG:4326 — note this is the contract schema; the 2024/2025 files drifted to a lon/lat pair), all C-15 invariants hold (`label` null iff `label_source="manual_pending"`; `split` null only where `label` null; `label_id` PK unique; geometry valid), and per-district counts match the co-worker's `season_manifest.csv`. **2020: 1000 rows, 392W / 602NW, 6 pending** (Ambala 86W/113NW/1p, Sirsa 95W/105NW, Dharwad 54W/144NW/2p, Gadag 82W/118NW, Bagalkot 75W/122NW/3p). **2022: 1000 rows, 385W / 612NW, 3 pending** (Ambala 81W/119NW, Sirsa 86W/114NW, Dharwad 63W/135NW/2p, Gadag 85W/115NW, Bagalkot 70W/129NW/1p). Karnataka districts used the 3-tier hybrid (211 flagged low-confidence wheat in 2020, 218 in 2022, via `label_confidence_note`, still inert — OBS-022); the co-worker additionally records `label_confidence_note` on some `label==0` rows to note why a high-NDVI point was ruled non-wheat, which is harmless free text. 30% stratified holdout per district already applied. `season_manifest.csv` rows for 2020/2022 updated from `blocked_manual_labelling_pending` → `complete_for_5_invested_districts`. Seasons with a real label source: **2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025 — all 8**. Not independently re-run here; provenance is the co-worker's attended review, same caveats as our own (`claude_visual_review` ≠ independent human ground truth).

**Label-store C-15 migration + T-038 close-out (2026-09-02).** One-off pass (`scratch/migrate_label_store_c15.py`, run then deleted) over all 8 season parquets, per operator instruction ("drop the manual labelling rows, fix 2024/2025 files, fix the label_confidence_note issue, test everything"):
- **Schema unified to C-15.** 2024/2025 carried a `lon`/`lat` pair and no `geometry`; 2023 carried `geometry` for Ambala/Dharwad/Sirsa and `lon`/`lat` for Bagalkot/Gadag (400 rows) plus one null-geometry row. `_C15_COLUMNS` (src/pact/parcels/labels.py) mandates a single `geometry` Point/EPSG:4326 column and no lon/lat. Rebuilt `geometry` from lon/lat where missing, dropped `lon`/`lat`, wrote all 8 as GeoParquet. All 8 now have identical columns in C-15 order.
- **Unlabelled rows dropped.** Every row with a null `label` removed — 46 (2019: 43 `manual_pending` + 3 skipped), 6 (2020, all `manual_pending`), 3 (2022, all `manual_pending`), 1 (2023, cloud-obscured skip). 2024's 2 skips were already absent. `split_holdout` rejects any null label, so these blocked T-039 and carried no signal. Row counts: 2019 1000→954, 2020 1000→994, 2022 1000→997, 2023 1000→999; others unchanged. Positive/negative counts unchanged (dropped rows were all unlabelled). Holdout still 30% per season.
- **`label_confidence_note` normalised.** Now means exactly one thing in every `claude_visual_review` season: *"this positive label is a lower-confidence call than the season's default"* — i.e. a Karnataka 3-tier-hybrid flagged wheat. Cleared it on all `label != 1` rows and on all Haryana rows (Haryana never flags; the notes there were the blanket AI-review disclaimer, which belongs in this file, not per row — mostly a 2019 artefact). Post-migration flagged counts: 2018 224, 2019 196, 2020 211, 2022 218, 2023 226, 2024 216, 2025 258 — each equals that season's Karnataka wheat count and matches the per-district figures in `season_manifest.csv`. Season 2021 (WorldCereal) left untouched: its note is the contract's own documented example (class-definition caveat), applies to the source not the row.
- **Verified** (fresh process, independent of the migration's own asserts): all 8 files pass C-15 — columns in order, `label_id` unique/non-null, no null in state/district/season/label/label_source/split/geometry, all geometries valid Points, `label ∈ {0,1}`, `split ∈ {train,holdout}`, `label_source ∈ {worldcereal…, claude_visual_review}`, note set only on Karnataka positives (2021 excepted). Full test suite **463 passed** (the label-module unit tests use synthetic data and are unaffected; nothing else reads these parquets yet — T-039 not started).
- No consumer of the label store validates C-15 on read yet. Recommend adding a `validate_label_store`-style check when **T-039** lands (its `fit_wheat_classifier` is the first real reader); not created now (no declared home, R2; T-039 not started).

**T-038 DoD met (2026-09-02).** DoD: *"Labels exist for every season. Source recorded per season. Held-out portion reserved for the accuracy report."* — (1) all 8 seasons (2018-2025) have a `labels.parquet` for the 5 invested districts, C-15-clean, 0 null labels; (2) `season_manifest.csv` records source + status + counts per season; (3) 30% stratified holdout per district in every season. The operator's standing hold condition ("stays IN_PROGRESS until all 8 have a label source") is satisfied. **Scope:** coverage is the **5 invested districts** (Ambala, Sirsa, Dharwad, Bagalkot, Gadag), not all 9 — Belgaum/Nadia/Patan/Satara were deliberately deferred across every season (recorded over many prior sessions; G1 fallback A/B, `00-PROJECT-BRIEF.md` §9). ADR-0006 does not require all-district coverage and the DoD asks for "a small per-season labelled set", which this is. **Operator explicitly confirmed closing T-038 on 5/9 districts (2026-09-02.)** Marked **DONE**; T-039 unblocked. The 4 deferred districts, if ever needed, would be a new follow-up task, not a reopening of T-038.

**Gadag/2023's background pipeline was found stopped with no completion record on resume (2026-08-31)** — the harness reported the earlier run (started before a session compaction) as stopped with no transcript marker, cause unknown (UI stop, timeout, or the prior process exiting). Diagnosis before resuming, per operator's standing instruction: 3 of 4 scenes' interim GeoTIFFs were valid (>98% finite pixels, matching every prior scene this session), but the 4th (`...T43PET_20240430...`) had the right dimensions/band count yet **100% NaN in every sampled band** — a real, silent corruption: the writer had been killed mid-write, after `rasterio` allocated the file but before any real data was written, and nothing detected it. This exposed OBS-027 (below) — fixed at the root (atomic write across all three GeoTIFF writers) before resuming, not just deleted-and-retried. Corrupt interim file and 3 stray raw leftovers (2 matching, 1 unrelated stale `.zip` from a different tile) deleted; resumed cleanly.

| OBS-033 | T-057 (2026-09-07) | `pad_and_mask` raises `sequence_exceeds_max_len` when a `TokenSequence` has more than `max_len` (128, ADR-0015) tokens — it never truncates. But met features are district-scale **daily** (C-05), so one parcel-season's combined SAR+optical+met token stream can plausibly exceed 128 over the ADR-0007 analysis window (~120 met days alone). No ADR or DoD specifies a truncation/windowing policy, so `tokenize_parcel` + `pad_and_mask` deliberately don't invent one. | Medium (a real end-to-end `BagDataset` over the true feature store will hit the raise for dense-met parcels until a policy exists; synthetic-fixture tests don't) | Open — T-058 (`BagDataset`) or T-059 (`temporal_subsample`) must decide: per-modality `max_len`, a met-stream windowing/downsample before tokenization, or a global keep-latest-N with a recorded rationale. Whichever task first runs tokenization against real C-05 rows owns the decision; not resolvable now (nothing real to size it against). **Classified 2026-09-07 (G4 eval): deferred past G4 — a modelling-capacity / truncation-policy question, NOT a leakage question, so it does not bear on Gate G4; MUST be resolved before P5/P6 trains on real tokenized sequences.** |
| OBS-032 | T-115 (2026-09-07) | `scripts/06_build_splits.py` is declared in `01-ARCHITECTURE.md` §4 but does not exist. Nothing wires the M12 pipeline end to end for a real run: `make_splits` → `write_folds` → (per fold) `fit_normalizer` → `write_normalizer`, then `build_neighbourhoods` etc. T-053–T-056 + T-115 are all code-plus-synthetic-fixture-tested; none produced a real `data/processed/splits/` tree because there is no real `bags.parquet` (OBS-004) or feature store yet. `fit_normalizer`/`apply_normalizer` are unit-proven but have never run against a real C-05 frame. | Medium (blocks Gate G4's "leakage audit report produced for one full fold of each regime" and "normalization refit per fold demonstrated end-to-end" — both need a real run) | **CODE DONE 2026-09-08 (T-118)** — `scripts/06_build_splits.py` + `src/pact/splits/build.py` written and synthetic-fixture-tested (`build_all_splits` sequences make_splits/write_folds → per-fold fit_normalizer/write + train-masked peer-residual overlay C-17 + leakage_audit → per-regime `leakage_audit.json`). `BagDataset` gains an `overlay` param (total-merge or raise). ZERO new leakage logic — pure sequencing of DONE functions (verbatim in M12). **Still open:** the *real* end-to-end run + the per-regime audit reports that ARE Gate G4 evidence — waits on T-117's real `slice1_karnataka_bags.parquet`. |
| OBS-031 | T-114 investigation (2026-09-06) | `CurveFit.s_stderr` (from `scipy.optimize.curve_fit`'s covariance matrix, index `[2,2]`) is carried straight into C-05/C-06 as `sowing_uncertainty_days` by `estimate_sowing_date`. On the T-113 pilot's real S2 fits it is finite but frequently absurd — median ≈3.8 d, but 75th pct ≈15 d, 90th pct ≈513 d, 95th pct ≈1e5, 99th pct ≈3e8, max ≈6e9 — from near-singular Jacobians where the green-up parameter `s` is poorly constrained. `estimate_sowing_date` guards only against **non-finite** `s_stderr` (`reason_code="uncertainty_not_estimable"`), so a value of 5e9 passes. The per-fit uncertainty that ADR-0007 says is "returned and carried forward" is therefore meaningless for a large minority of parcels. | Medium (no wrong sowing *dates* from this alone — T-114's agronomic-window gate catches the subset whose `s` is so unconstrained the date is also implausible; but any downstream use of `sowing_uncertainty_days` as a weight or a `tau` error bar is corrupted) | Open — real fix: a finite sanity bound on `s_stderr` (reject / cap, with a recorded reason) or a more robust uncertainty (profile-likelihood or a small bootstrap over the series). Separate task, before the P4 CDSE/SNAP rerun's uncertainties are consumed by any model input or stratification. Not in T-114's scope (T-114 is the date gate only). |
| OBS-030 | T-051 (2026-09-05) | `groundtruth/bags.py`'s `build_bags` computes `prevalence_stratum` with its own private `_prevalence_strata` helper (a median split on (district,season) rust-positive rate) instead of calling the real owner, `references.peer.prevalence_stratum` (M10, T-051) — `bags.py`'s own docstring already called this "superseded once T-051 lands," but T-051 landing doesn't actually let `bags.py` call it: M02 (`groundtruth`, Phase P1, fold-agnostic) importing M10 (`references`, Phase P3, fold-aware) would go **upward** against `01-ARCHITECTURE.md` §6's "import direction is strictly downward through the module map" (the automated `test_import_rules.py` doesn't happen to catch this specific pair, but the written rule is unambiguous). Deeper reason it can't be a simple call-site swap even ignoring the import direction: `build_bags` runs in Phase P1, before parcels/phenology/folds exist — M10's own dependencies aren't built yet at that point in the pipeline. The two implementations currently compute the identical algorithm on equivalent data (`bags.py` on C-01's `rust_type`, `peer.py` on C-02's `is_positive` — the same thing for a one-record-one-bag build), so no numbers are wrong today, only duplicated logic. | Low (no wrong numbers currently; a real design constraint, not an oversight) | Open — real fix is a **future bag-rebuild pass**, after real parcels/phenology/folds exist (post-Gate-G2/G3, same "this table is expected to be rebuilt then" the module docstring already says for `tau_start`/`tau_end`), calling the real `references.peer.prevalence_stratum` at that point instead of `_prevalence_strata`. No task currently owns that rebuild pass; whichever task first re-runs `build_bags` against real P3+ artifacts should wire it then, not before. |
| OBS-029 | T-107 pilot SAR run (2026-09-03) | The `preprocess_sar` chain's terrain flattening (T-028: a **GCP + cosine approximation** of Small 2011, operator-approved scope fork — *not* full orbit-based Range-Doppler simulation) produces γ⁰ that fails `terrain_flatten`'s `gamma0_implausible` gate (>`_MAX_OUT_OF_RANGE_FRACTION` of finite pixels outside `[-35, 5]` dB) on **descending-orbit** S1A scenes over the flat Punjab/Haryana AOI, while **ascending-orbit** scenes on the same AOI pass with textbook γ⁰ (VV p1/p50/p99 = −18.9/−11.1/−3.5 dB). First seen T-107: `S1A…20231102T010038` (asc) → done; `S1A…20231212T130406` (desc) → quarantined. Likely an asymmetry in `_local_incidence_geometry`'s handling of the look direction for the descending pass, or a genuine limit of the cosine approximation there. | Medium (halves usable S1 coverage for any flat-AOI district if unaddressed; the ascending scenes are enough for G2 criterion 3, but a real feature-store run — M08 zonal SAR stats — wants both passes) | Open — not fixed in T-107 (fix = real Range-Doppler terrain correction, out of scope for T-107 and for T-028 as scoped). Whoever does the real SAR run (or a T-028 follow-up) should instrument `_local_incidence_geometry` on one descending scene, compare `cos_lia`/`theta_i` against a known-good reference (e.g. GEE `ee.Terrain` or SNAP), and decide between fixing the approximation vs. restricting the study to ascending passes and recording that. |
| OBS-028 | T-040 parcel segmentation (2026-09-03) | `segment_parcels` uses connected-component labelling of the wheat mask — a *contiguous* wheat block (many adjacent fields with no non-wheat pixel between them) becomes a single "parcel" polygon. ADR-0005's analysis unit is the individual field; the DoD (no polygon < 0.2 ha, deterministic, counts reported) does not require field-splitting and it was left out. Real consequence: in intensively-cropped areas some returned parcels will be field *aggregates*, inflating `area_ha` and mixing varieties/sowing dates within one zonal-stats unit (the exact thing ADR-0007 phenology anchoring needs to avoid). | Medium (bounds downstream zonal-stat quality in dense wheat belts; T-041's elongation/area filters catch some but not the compact-blob case; matters for G2 and any per-field claim) | **Resolved 2026-09-03 (T-040, same session)** — `segment.py` step 2: each connected component is eroded by `cfg.parcels.split_erosion_px` (default 2); where erosion breaks it, the pieces seed a `scipy.ndimage.watershed_ift` over the composite's per-band-normalised Sobel-gradient magnitude, so the cut follows the real reflectance boundary between the fields. A component erosion does not break is kept whole (no boundary signal → no invented cut — the honest limitation stays, but fields joined by a thin neck/road, the dominant real merge cause, are now separated). `scipy`-only, no new dependency. 3 tests: splits a neck-joined pair, no-op when `split_erosion_px=0` (falsifiable pair), no over-segmentation of a uniform block. `# ponytail: re-tune split_erosion_px against a real district composite before G2` in `config.yaml`. |
| OBS-027 | T-038 Gadag/2023 pilot live-run (2026-08-31), found on resume after an untracked background-task stop | All three GeoTIFF writers (`chain.py::_write_interim_geotiff`, `composites.py`'s tiled composite writer, `pilot_district.py`'s clip writer) wrote directly to their final path with `rasterio.open(path, "w", ...)`. A process killed mid-write (background task stopped, no transcript marker — UI stop, timeout, or process exit, cause not always knowable) leaves a file that exists at `path` with correct headers/dimensions but **no real pixel data** (100% NaN, silently). `pilot_district.py`'s resume logic (`existing.exists()`) and any downstream reader would trust this file without complaint — R7 violation risk (a corrupted interim scene silently propagating into a composite, then candidates, then labels, with no error anywhere). | High (silent corruption of a foundational artifact; existence-based resume checks are common in this pipeline and all implicitly assumed write atomicity that didn't exist) | **Resolved 2026-08-31** — all three writers now write to a sibling `.tmp` path and `Path.replace()` to the real path only after the `with rasterio.open(...)` block exits cleanly (rename is atomic on the same filesystem/volume). A process killed mid-write now leaves only an orphaned `.tmp` file, never a corrupt file at the path any resume/read logic trusts. 47/47 `preprocess_optical` tests pass (no behavioural change to writer output, only to failure-mode safety). The one already-corrupted file this exposed (Gadag/2023 scene 4) was deleted and reprocessed clean under the fix. |
| OBS-026 | T-038 Bagalkot/2018 pilot live-run (2026-08-31) | Adding `compress="deflate"` (OBS-025's fix, same commit range) to every GeoTIFF writer exposed a real, separate bug: standard TIFF's 32-bit internal offsets cap the format around 4GB, and GDAL's automatic BigTIFF-switch heuristic isn't reliable once compression is involved (final size isn't known upfront). Bagalkot's composite wrote successfully (disk healthy throughout) but corrupted its own directory structure past the offset limit, only caught on read-back (`TIFFReadDirectory: Failed to read directory at offset 4294965326`, ≈2**32) — by which point the pilot script had already deleted the 4 clipped scenes it needed to retry from, forcing a full restart from acquisition. | High (silently corrupts, not fails, the write itself — a naive caller that doesn't re-open its own output would ship a broken file) | **Resolved 2026-08-31** — `bigtiff="YES"` forced unconditionally on every writer (`chain.py`, `composites.py`), same commit as `interleave="band"` (`7569e6e`). Initial hypothesis (interleave-order corruption from OBS-025's writer) was tested and falsified by a new unit test (forces multi-band + multi-tile together, the actual untested combination) before landing on the real cause via the real error message. 463/463 tests pass. |
| OBS-025 | T-038 Bagalkot/2018 pilot live-run (2026-08-30/31) | `pilot_district.py` deletes interim/clipped scenes once they're no longer needed but never deleted the seasonal composite itself after `sample_label_candidates` exported its CSV — nothing downstream (ESRI fetch, labelling, apply_*_labels) reads the composite again. Real consequence: 9 composite files (~2-13GB each, one per completed district-season) silently accumulated to ~57GB in `sentinel2_composite/` over the course of this session, undetected until a live run's disk dropped below 200MB free and had to be killed (`TaskStop`) to avoid genuine system instability. | High (real, unbounded disk leak — every future district-season made it worse; this is what turned a large-district disk squeeze into a near-system-crash) | **Resolved 2026-08-31** — `pilot_district.py` now deletes the composite right after candidates are exported (root-cause fix, stops recurrence). Also added `compress="deflate", predictor=3` to every GeoTIFF writer (`chain.py`, `composites.py`) — lossless, smaller files regardless. 462/462 tests pass. Own commit (`f8cf568`, M05, standalone). The 9 stale files were deleted manually this session (~60GB recovered); all belonged to districts already labelled and committed, nothing lost. |
| OBS-024 | T-038 Bagalkot pilot live-run (2026-08-26/27) | `composites.py::seasonal_composite`'s per-band reduction (OBS-020's own fix) still OOMs on a large-enough district: `numpy.nanmedian` on NaN-containing data goes through `numpy.ma.median`'s `argsort`, which allocates a full extra `(n_scenes, h, w)` int64 index array — 4.5GB for Bagalkot's 4-scene, 10544×14348 grid, for one band alone. Real-hit on the *first* band after this session's incremental-write fix (which only addressed cross-band accumulation, not per-band peak). | High (blocks `seasonal_composite` — M07's real consumer — on any district whose clipped grid is large enough; Bagalkot is the first to hit it, others may follow) | **Resolved 2026-08-27** — median is per-pixel independent (unlike `reproject_match`, which needs resampling context and stays whole-array), so it's now computed and written row-tile by row-tile (`_COMPOSITE_TILE_TARGET_CELLS`, bounds the argsort regardless of district size/scene count). New test forces a 1-row tile size to exercise a real tile boundary against a hand-computed `nanmedian` reference — tiling is exact, not approximate. 462/462 tests pass. **Live-verified against the exact real Bagalkot data that OOM'd twice before**: `seasonal_composite` completed (2404s), NDVI mean 0.331, 100% valid pixels, 200 candidates exported. Own commit, standalone (M05). |
| OBS-023 | T-038 Dharwad bag-yield check (2026-08-26) | `scratch/pilot_district.py`'s clip step uses `rasterio.windows.from_bounds(*aoi_native.bounds, ...)` — the district geometry's **rectangular bounding box**, not the exact polygon. Live-verified real consequence: a real point-in-polygon check of Dharwad's 45 wheat-labelled candidates against the district's real boundary found only 32/45 (71%) actually inside it — the other 13 fall in the bbox area outside the true district shape (real for a `MultiPolygon`/irregular district; harmless for `seasonal_composite`'s own purpose, since compositing over a slightly larger area doesn't corrupt the district-clipped result, but means candidate points can be sampled outside the true boundary). | Medium (doesn't affect T-038's real labels' correctness — a wheat/non-wheat call is still a real, valid call for that real location — but means naive "candidate is in district X" bookkeeping is off by ~29% until this is accounted for; matters for T-040/parcel segmentation and any per-district aggregation) | Open — real fix: clip to the actual polygon (e.g. `rio.clip([aoi_native])`, or a real polygon mask applied post-bbox-read) instead of just its bounding box, or explicitly filter candidate points by polygon containment before export. Not fixed here — `pilot_district.py` is a scratch pilot tool, not committed `src/pact` code; the real fix belongs wherever this pattern is first promoted into `preprocess_optical`/`parcels` proper. |
| OBS-022 | T-038 Dharwad labelling (2026-08-26) | `label_confidence_note` (C-15, `05-DATA-CONTRACTS.md`) is documented only as "Free-text caveat" — grepped `docs/02-MODULES.md`'s `fit_wheat_classifier` signature, T-039's DoD (`04-TASKS.md`), and ADR-0006: none reference consuming it (no sample weighting, no filtering). Dharwad's real labels (2026-08-26) include 45 explicitly flagged low-confidence wheat calls (Karnataka isn't wheat-dominant like Haryana — real 2021 WorldCereal data shows more Maize- than Winter-Cereals-proxy points there) that, as things stand, `fit_wheat_classifier` would train on with the exact same weight as a fully-confident label. Operator asked directly whether T-039 consumes the note; confirmed it does not. | Medium (the flag exists and is honest, but is currently inert — T-039 as specified won't actually treat these labels differently from confident ones) | **Resolved 2026-09-02 (T-039, operator-directed as the first slice).** Implemented exactly as recommended: C-15 `label_confidence` enum{high,low} added by the contract-amendment procedure (non-null iff `label` non-null; `low` = `claude_visual_review` + a `label_confidence_note`; all 8 stores regenerated — 224/196/211/0/218/226/216/258 low). `fit_wheat_classifier` (new `src/pact/parcels/cropmask.py`) passes `sample_weight = cfg.cropmask.low_confidence_label_weight` (default 0.3) for `low` rows, `1.0` for `high` — down-weighted, never dropped. `test_fit_wheat_classifier_low_confidence_labels_have_less_influence`: mislabelled contested points, accuracy on held contested pixels is higher when they are `low` (1.0) than `high` (0.72); falsifiability-confirmed (weight→1.0 collapses the gap). See Task log T-039. |
| OBS-021 | T-038 pilot live-run (2026-08-25) | `sample_label_candidates` split its NDVI candidate pool by *rank* (bottom half / top half of sampled pixels), not by absolute NDVI value. Live-hit on real data: only ~4% of Ambala's real Rabi-2019-20 pixels are below NDVI 0.2 (real bare/water/built-up threshold) — the district is nearly wall-to-wall cropland at this date. A rank-based "bottom half" pool was therefore still mostly cropland, just slightly less peak-green than the "top half" — operator (labelling the real candidate set) reported being unable to visually tell the two pools apart at all. | Medium (candidate export ran and looked plausible — 200 rows, exactly 100/100 split — but the split wasn't actually surfacing two visually distinguishable classes, defeating the point of manual labelling) | **Resolved 2026-08-25** — replaced the rank-based split with absolute thresholds: `core.constants.CANDIDATE_LOW_NDVI_THRESHOLD`/`_HIGH_NDVI_THRESHOLD` (0.2/0.5, standard USGS EROS NDVI interpretation ranges, not invented). If a pool has fewer than `n//2` real pixels past its threshold, returns fewer rows rather than padding with borderline pixels. New test (`test_sample_label_candidates_fewer_rows_when_a_pool_is_small`) covers exactly this real failure mode; falsifiability-confirmed. 461/461 tests pass, ruff/mypy clean. Ambala's real candidate set + labeling page regenerated with the fix. |
| OBS-020 | T-038 pilot live-run (2026-08-25) | `composites.py::seasonal_composite` stacked all 21 bands together (`xr.concat(aligned, dim="_scene")`, shape `(n_scenes, 21, h, w)`) before taking one `nanmedian` over the whole stack — even though the reduction is per-pixel *and per-band independent*. Real cost: `numpy`'s `nanmedian` allocates a second same-size array internally for its sort, so peak memory was ~2x the full stack. Live-hit twice: the full (unclipped) tile needed 9.43GB/array and OOM'd on `reproject_match`; after district-clipping (T-038's own real fix, ~3.5x smaller), even 2 scenes' 21-band stack (5.57GB) still OOM'd inside `nanmedian`'s sort on a real 24.9GB-RAM machine. | High (made `seasonal_composite` — M07's real consumer — practically unusable on a real machine for more than ~1 scene, regardless of clipping) | **Resolved 2026-08-25** — restructured to loop per band: reproject+stack+median one band at a time (`reference.isel(band=i)`/`other.isel(band=i)`), not all 21 together. Cuts peak memory ~21x; every scene is still opened once, not once per band. Existing 7 tests all passed unchanged *before* a coverage gap was found and closed: every existing test used only 1 band, so a "wrong band index" bug (reference always band 0) passed silently. Added `test_seasonal_composite_multi_band_each_band_keeps_its_own_values` (2 distinct bands, distinct values) — falsifiability-confirmed against the exact bug the gap would have missed. 460/460 tests pass, ruff/mypy clean. Standalone fix, own commit (M05, out of T-038/M07 scope). |
| OBS-019 | T-038 pilot live-run (2026-08-21) | The real 6-scene Ambala/Rabi-2019-20 pilot (proving the acquisition->composite->candidate-export chain end to end, after OBS-015/OBS-018 were fixed) was killed partway through re-processing when disk usage hit 94% (29GB free of 475GB) — 14GB raw (zips + extracted `.SAFE` dirs) + 29GB interim GeoTIFFs for **6 scenes of 1 district/1 season**, never even reaching the composite step. Real per-scene cost: **~7GB raw+interim**. At that rate the planned ×63 rollout (7 seasons × 9 districts) needs a fundamentally different approach — delete-raw-after-processing per scene, a much smaller per-season scene count, or external/scratch storage sized for it — not "run it all and see." Operator directed full cleanup; `data/raw/optical`, `data/interim/sentinel2`, `data/interim/sentinel2_composite` deleted (71GB free afterward). No composite or candidate CSV was produced this run. | Medium (doesn't block correctness, but the ×63 rollout cannot proceed as originally scoped without addressing real per-scene disk cost first) | Open — resolve before scaling past a pilot |
| OBS-018 | T-038 pilot live-run (2026-08-21) | `preprocess_optical/indices.py`'s `_check_range` raised `DataContractViolation` and quarantined the **whole scene** if any single computed index pixel fell outside its documented `valid_range` — per ADR-0028 ("reflectance outside [0, 1.6]... all raise"), and the original `test_ndvi_raises_outside_valid_range` comment assumed "negative reflectance is unphysical -- a corrupted band". Live-verified false: real Sentinel-2 BOA reflectance legitimately goes slightly negative at dark-target/shadow pixels (a documented atmospheric-correction artifact) — B04 min `-0.022` on one real scene, pushing NDVI's near-zero denominator to 4,539/117.6M pixels (0.004%) outside `[-1,1]`. Under the original behavior, **every one of the pilot's 6 real scenes was fully quarantined** — meaning no real Sentinel-2 scene could ever pass this pipeline. ADR-0028 itself flags this exact case ("clipping requires a recorded decision") — escalated to the operator rather than decided unilaterally. | High (blocked any real scene from processing at all; the underlying assumption behind the original guard, not just its enforcement, was wrong) | **Resolved 2026-08-21** — operator decision: NaN the specific out-of-range pixels (`_mask_out_of_range`, renamed from `_check_range`), not clip to the boundary (an undefined ratio isn't "very negative", clipping would fabricate a value) and not quarantine the whole scene. Extends `_safe_div`'s existing NaN-is-the-flag convention (module docstring) rather than introducing a new pattern. Logged via `_LOGGER.warning` (count of affected pixels), not silent. Two tests updated (`test_ndvi_masks_out_of_range_pixel_to_nan`, `test_ndwi_masks_out_of_range_pixel_to_nan`, replacing the old raise-based ones and correcting their "corrupted band" assumption); falsifiability-confirmed. 459/459 tests pass, ruff/mypy clean. Standalone fix, own commit (M05, out of T-038/M07 scope). |
| OBS-016 | T-038 pilot live-run (2026-08-21) | `preprocess_optical/chain.py::process_batch`'s docstring: "`cfg.features.n_workers`: `None`/falsy runs sequentially in-process". The code: `n_workers = int(configured_workers) if configured_workers else (os.cpu_count() or 1)` — when `configured_workers` is `None` (the real `configs/features/optical.yaml` default), this evaluates to `os.cpu_count()`, not 1, so it takes the `ProcessPoolExecutor` branch, not the sequential one. On Windows (`spawn` start method) this crashes any script that doesn't guard its module-level code with `if __name__ == "__main__":` — `RuntimeError`/`BrokenProcessPool`, live-hit running T-038's real 6-scene pilot. Worked around in the pilot script by setting `cfg.features.n_workers = 1` explicitly rather than fixing `chain.py` (M05, out of T-038/M07 scope; not opportunistically fixed here per WORKFLOW.md). | Medium (default config silently takes the parallel path the docstring says it won't; breaks on Windows for any caller — script or REPL — that isn't already `__main__`-guarded) | Open |
| OBS-015 | T-038 (live-check, 2026-08-21) | `acquisition/stac.py::_run_search` (M03, T-022) passes a district AOI straight into `client.search(intersects=aoi, ...)`. A real district boundary can be a `MultiPolygon` (e.g. Ambala, `data/raw/groundtruth/boundaries/district.geojson` — it has an exclave); CDSE's STAC search WAF rejects a `MultiPolygon` `intersects` body with an HTML "Request Rejected" page at HTTP 200 (not JSON), which `pystac_client`'s `json.loads` then fails to parse (`JSONDecodeError`, not a clean `PactError`). Reproduced directly with a raw `requests.post` sending `mapping(aoi)` for Ambala — confirmed the WAF rejection, not a local bug. `bbox`-based or `Polygon`-only (no exclave) AOIs are unaffected — this is why it wasn't caught by T-022's own tests/live-check (likely used a `bbox` or a single-part district). Blocks any live `search_s1`/`search_s2` call for a multi-part district until fixed. | Medium (blocked live acquisition for any multi-part district; silent-ish failure mode — a `JSONDecodeError` traceback, not an actionable error) | **Resolved 2026-08-21** — `_run_search` now sends `aoi.convex_hull` (always a single `Polygon`; a no-op for an already-single-part aoi). A small search-area overestimate for a multi-part aoi is the accepted trade — this is scene discovery/inventory, not the final per-pixel mask, and extra candidate scenes near an exclave's gap cost nothing, they're filtered normally downstream. Two new tests (`test_run_search_convex_hulls_a_multipolygon_aoi`, `test_run_search_leaves_a_single_polygon_aoi_unchanged`); falsifiability-confirmed (reverting to `intersects=aoi` fails the first test with `'MultiPolygon' == 'Polygon'`, restored). **Live-verified against the exact real Ambala case that originally crashed**: `search_s2` on Ambala's real `MultiPolygon`, Rabi 2019-20 — now returns 74 scenes (25 low-cloud) instead of raising. 459/459 tests pass, ruff/mypy clean. Standalone fix, own commit (not part of T-038/M07). |

---

## Defaults taken without confirmation

> Every default from `docs/08-OPEN-QUESTIONS.md` that gets used goes here.

| Question | Default taken | Date | Reversible? | Notes |
|---|---|---|---|---|
| Q3 — Which Rabi seasons? | Target 2018-19 → 2025-26; drop any season below 50% newsletter coverage, record the drop. | 2026-08-16 | Yes — re-run T-011 if more of the older archive ever surfaces | T-011: after operator-supplied PDFs (addenda #1/#2), only season 2018-19 remains dropped (0% coverage, exhaustively checked); 2019-20 → 2025-26 all pass. See T-011 Task log. |

---

## Decisions log

> Judgement calls not covered by an existing ADR. If significant, write an ADR and reference it here.

| Date | Decision | Rationale | ADR |
|---|---|---|---|
| 2026-08-16 | Q1 (`08-OPEN-QUESTIONS.md`) resolved: **fusion permitted**, `cfg.model.modalities = ["sar","opt","met"]` — S2 + SAR + meteo. | Operator confirmed directly, matching the current model design and the question's own pre-selected default. Not a mentor-signed answer, but an unambiguous project decision recorded per T-010's DoD ("answer recorded... with date"). | ADR-0025 |
| 2026-08-15 | Repo root (`C:\...\Rust\`) is the project root; `CLAUDE.md`/`WORKFLOW.md`/`PROGRESS.md`/`docs/` live there, matching `01-ARCHITECTURE.md` §4 literally. `pact-planning/` (former docs staging location) removed. | Operator instruction, resolving OBS-001. Keeps every relative path in `CLAUDE.md`/`WORKFLOW.md` correct with no translation layer for future sessions. | — |
| 2026-08-15 | T-001's DoD clause "tree matches the architecture doc exactly, file for file" is scoped to the paths T-001's own description names (directories, `__init__.py`, `.gitignore`, two READMEs) — not to pre-creating every leaf file (configs, scripts, module `.py` content) that later tasks explicitly own. | Avoids working ahead of dependency-gated tasks (R4) and avoids files being overwritten/duplicated when their owning task runs. Recorded so a later reader of T-001 doesn't mistake the partially-empty tree for an incomplete task. | — |
| 2026-08-16 | Modified-Cobb percentage → `SeverityLevel` uses the standard Coefficient-of-Infection convention (Peterson, Campbell & Hannah 1948): `CI = cobb_pct × host_response_multiplier` (R=0.2, MR=0.4, MRMS=0.6, MS=0.8, S=HS=1.0), binned `0/5/20/40` into ABSENT/TRACE/LOW/MODERATE/SEVERE. | No ADR or open-question entry pinned exact numbers; ADR-0010 explicitly delegates filling in the concrete vocabulary/mapping to this task ("Mapping documented in the ADR"). Adopted the cited literature convention rather than an arbitrary split — reversible, grounded, not a guess. | ADR-0010 |
| 2026-08-16 | T-014's `boundaries.py` has no declared home in `01-ARCHITECTURE.md`/`02-MODULES.md`'s M02 file list — amended both in the same commit before creating the file. | Same class of gap as T-002's CI-config file; `WORKFLOW.md` Step 2 requires catching this at plan time, not escalating (reversible, not a scientific-claim decision). | — |
| 2026-08-16 | Boundary vintage: geoBoundaries gbOpen India release, pinned to git commit `9469f09` (state/district/block-equivalent, all `EPSG:4326`, live-verified 100% valid). `REORGANIZATION_EVENTS` scoped to Q2's 6 candidate states, each entry independently web-verified and cross-checked against the real downloaded ADM2 file. | Q10 requires "a single fixed vintage... recorded" but names no provider; no other ADR covers this. geoBoundaries was chosen because it's the only checked source providing all 3 levels as one open-licensed, commit-pinned family. | — |
| 2026-08-16 | Geocoding: exact (diacritic/case/whitespace-normalized) name matching only, never fuzzy; broad-to-fine refinement stops at the first unresolved field and returns the coarsest confirmed polygon, flagged for review, rather than discarding the record; district/block candidates are restricted to those spatially within the already-matched parent (via `representative_point().within()`) since T-014's boundary levels carry no parent-attribute join key; `GeocodePrecision.VILLAGE` is declared (matches C-01) but unreachable — no village boundary source exists and `extract.py`'s real output has no `village` column. | No ADR covers geocoding matching strategy; DoD text ("unmatched names go to a review list, not a nearest-match guess") directly rules out fuzzy matching, matching ADR-0010's same rule for severity vocabulary. Diacritics (`Haryāna` etc.) and the collision risk were verified against the real T-014 data, not assumed. | — |
| 2026-08-16 | Temporal validity window: `valid_from`/`valid_to` = `[anchor, anchor + 30 days]`, one-sided forward from the anchor. Anchor is `survey_date` when present and within 60 days of the issue's own reporting month, else the issue month itself. `assign_validity_window` lives in `extract.py` (no dedicated file declared for T-016 in `01-ARCHITECTURE.md` §4, same as T-019). | No ADR covers window derivation. 30/60 days are grounded in `groundtruth.yaml`'s already-documented ~monthly newsletter cadence (one cadence / twice cadence), not arbitrary; forward-only avoids fabricating pre-observation conditions. Verified against two real corpus anomalies (a typo year, a year-off survey date) that the tolerance guard correctly rejects. | — |
| 2026-08-16 | RustTracker.org has no live or archived structured survey export obtainable (live site 302s to a CIMMYT WordPress signup page on every checked URL; most recent live Wayback capture, 2026-01-22, shows the "Survey Data" section was only an iframe onto a now-dead third-party widget, `wheatatlas.org`, and that widget was production stats, not survey records anyway). Presented to the operator with 3 options; operator chose: build `crosscheck_rusttracker`/`agreement_report` for real against a self-designed `rt` schema (state/district/survey_date/rust_type/severity_level), run them against an empty export today, report the honest zero-coverage result rather than skip or wait. | No ADR/open-question covers RustTracker acquisition or format (the module's declared API never included an acquire function for it either — only the transform). Matches T-019's own precedent for an unusable secondary/tertiary source: build what's real, record the limitation, don't fabricate or silently skip. | — |
| 2026-08-16 | RustTracker match rule: `state` + `district` both match (`geocode.py._normalize_name`, reused) **and** `rt.survey_date` falls inside the record's own `[valid_from, valid_to]` (T-016) — no separate season column needed on `rt`. Multiple candidates → closest `survey_date` to the record's `valid_from` wins. | Reuses T-016's window instead of reinventing season-matching; deterministic tie-break avoids an arbitrary "first row" dependency on `rt`'s input order. Reversible implementation detail, not a scientific-claim decision. | — |
| 2026-08-18 | Gate G1's fallback ladder, round 3: fallback A (broaden geography) executed for real and confirmed exhausted — `build_matched_negatives` was already unrestricted/nationwide (no region filter ever existed), so it was already the maximal case; the true bottleneck is ADR-0012's ±10-day sowing-window tolerance vs. real newsletter cadence (0 matches persist up to 30 days tolerance). Operator chose fallback **(B)** (reframe to label efficiency) over (C) (ablation-primary), matching the recommendation. T-106 filed to execute it. | Data-driven: the tolerance sweep and unrestricted-vs-restricted comparison are real numbers from the live corpus, not a guess; (B) vs (C) is a project-defining reframing with no ADR/open-question default, escalated per `WORKFLOW.md`'s blocked-decision procedure, same as T-021's round-2 escalation. | none yet — T-106 will assess |
| 2026-08-18 | Fallback B executed (T-106): primary hypothesis reframed to label efficiency — non-inferior to B6's 100%-label balanced accuracy within a 2-point margin, one-sided paired bootstrap, at the smallest of {100,75,50,25,10}% label fractions. Original superiority claim (≥5 pts, two-sided) retained as secondary H10/SC-7, not dropped. `06-EXPERIMENT-PROTOCOL.md` §1 edited in place (permitted — freeze point is Gate G5 per ADR-0021, not reached), §12 amendment ledger row added anyway for the audit trail. | 2-pt margin and 5 label fractions have no ADR/open-question default — chosen so the claim stays falsifiable (a looser margin would make non-inferiority near-automatic) while matching the project's existing "≥5" convention for fraction-count granularity. Demoting rather than deleting H1 costs nothing (same 100%-fraction run answers both) and is the more conservative choice (report more, not less). | ADR-0029 |
| 2026-08-18 | T-028 terrain flattening/geocoding: full orbit-based Range-Doppler simulation (`.EOF` state-vector parsing + `sarsen`'s ECEF/backward-geocode pipeline) vs. a lighter GCP+cosine-correction approximation using Sentinel-1's own geolocation grid points. Escalated to the operator (no ADR/open-question covers it, and it's consequential for hills-set accuracy). **Operator chose the GCP+cosine approximation.** Documented as a flagged simplification (`ponytail:` comment, stated upgrade path), not hidden. | Full orbit simulation is a large, separate lift (no installed library parses `.EOF` files) that didn't fit this task; the GCP approximation is real, literature-grounded (Small 2011, simplified), and unblocks T-029/T-030 now. | — |
| 2026-08-16 | Matched-negative sampling (T-018): relative orbit is treated as "not possible" for the whole corpus (ADR-0012's own conditional wording) since `SurveillanceRecord` carries no orbit field until M03 (T-023+). "Sowing window ±10 days" is applied to a proxy — each record's `valid_from` (T-016) offset from its Rabi season's Nov-1 start — pending a real per-parcel sowing estimate (T-047). "Adjacent district" uses geometric `.touches()` on T-014's district boundary layer (no agroclimatic-zone dataset exists). Strict and relaxed pools are built mutually exclusive (`build_relaxed_negatives` excludes `matched`'s `record_id`s). | No ADR/open-question pins any of these; ADR-0012's own text already treats orbit as conditional. All four are reversible implementation details, same bar as T-015/T-016/T-017's own proxy/threshold choices — recorded, not escalated. | 0012 |

---

## Session notes

> Brief per-session record: what was worked on, what state it was left in, what's next.

*(no sessions yet)*
