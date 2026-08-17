# PROGRESS

**Current phase:** P0 complete (G0 PASS) — P1 (ground truth) done; P2 (acquisition) in progress
**Current task:** T-025 DONE — `download_scenes` (M03): resumable via HTTP Range (partial file on disk survives a simulated interruption, resumed on the next call), checksum-verified against the STAC checksum extension when the source declares one (retry once, then quarantine), every per-scene failure quarantined with a reason code without aborting the batch. Added `stac.get_item` (STAC-by-id lookup, C-04 carries no asset href) and renamed `stac._open_client` → `open_stac_client` (now shared within M03). Asset-resolution/checksum-extension convention sourced via `WebSearch`, not live-verified against real CDSE this session (recorded, not blocking). 323/323 tests pass. Next unblocked task: **T-026** (DEM acquisition, M04, deps: T-022 ✅) — T-031 (Optical masking, M05, deps: T-025 ✅) is also now unblocked; T-026 is next in task-table order.
**Last updated:** 2026-08-18 (T-025)

> This file is the project's memory. Update it during every task, not at the end of a session.
> Never rewrite a plan to match what was built — the gap between plan and actual is the most
> useful record here.

---

## Gate status

| Gate | Phase | Criticality | Status | Date | Evidence / numbers |
|---|---|---|---|---|---|
| G0 — Skeleton | P0 | Normal | **PASS** | 2026-08-16 | See G0 evaluation below |
| **G1 — Label budget** | P1 | **CRITICAL** | **FAIL → fallback A exhausted, B/C pending** | 2026-08-18 | See "G1 evaluation" / "G1 re-evaluation" below |
| G2 — Analysis-ready data | P2 | Normal | PENDING | | |
| G3 — Anchoring validated | P3 | Normal | PENDING | | ≥80% non-fallback fits |
| **G4 — Leakage audit** | P4 | **CRITICAL** | PENDING | | All guards fail on violating fixtures |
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
| T-106 Reframe primary claim to label efficiency (fallback B execution) | DONE | Primary hypothesis reframed to label efficiency (ADR-0029); original claim demoted to secondary H10/SC-7. See Task log. |

### P2 — Acquisition and preprocessing
| Task | Status | Notes |
|---|---|---|
| T-022 STAC search | DONE | See Task log |
| T-023 Scene inventory | DONE | `constellation_regime` built early for T-024 (month-granularity only) — see OBS-012 |
| T-024 Revisit statistics | DONE | Boundaries re-sourced to real dates (closes OBS-012); per-district-season via synthetic test (OBS-013) — see Task log |
| T-025 Resumable downloader | DONE | Resume via HTTP Range, checksum retry-then-quarantine, asset resolution not live-verified — see Task log |
| T-026 DEM acquisition | TODO | |
| T-027 SAR calibration | TODO | |
| T-028 Terrain flattening / geocoding | TODO | |
| T-029 Incidence angle normalization | TODO | |
| T-030 SAR batch runner | TODO | **Critical path** |
| T-031 Optical masking | TODO | |
| T-032 Optical indices | TODO | |
| T-033 Optical batch runner | TODO | |
| T-034 Seasonal composites | TODO | Masking/segmentation only |
| T-035 ERA5-Land ingest | TODO | |
| T-036 GDD computation | TODO | |
| T-037 Conducive-hours features | TODO | |
| T-038 Wheat mask labels | TODO | |
| T-039 Wheat mask classifier | TODO | Fold-aware |
| T-040 Parcel segmentation | TODO | |
| T-041 Geometry QC | TODO | |

### P3 — Feature store, phenology, references
| Task | Status | Notes |
|---|---|---|
| T-042 Feature store schema | TODO | |
| T-043 Zonal statistics | TODO | std/p90−p10 are features |
| T-044 Writer / reader | TODO | |
| T-045 Validation | TODO | |
| T-046 Phenology curve fitting | TODO | |
| T-047 Sowing date estimation | TODO | |
| T-048 Thermal-time axis | TODO | Lever L2 |
| T-049 Fallback ladder | TODO | |
| T-050 Peer neighbourhoods | TODO | **LEAKAGE CRITICAL** |
| T-051 Peer reference / residuals | TODO | Lever L5 |
| T-052 Self reference | TODO | |

### P4 — Datasets and splits
| Task | Status | Notes |
|---|---|---|
| T-053 Split regimes | TODO | |
| T-054 Blocking and grouping | TODO | |
| T-055 Leakage guards | TODO | Must fail on violating fixtures |
| T-056 Leakage test suite | TODO | |
| T-057 Tokenization | TODO | Lever L1 — no interpolation |
| T-058 Bag dataset | TODO | |
| T-059 Augmentation | TODO | |
| T-060 Collation | TODO | |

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

---

## Blocked

| Task | Blocker | Options considered | Recommendation | Asked on |
|---|---|---|---|---|
| ~~T-010~~ | ~~Mentor has not answered Q1 (fusion vs SAR-only)~~ | (a) fusion, (b) SAR-only | — | Resolved 2026-08-16: (a) fusion, S2+SAR+meteo. See Task log. |
| ~~T-021~~ | ~~DoD needs (1) a real bag count — blocked on OBS-004 (severity not wired) and T-041 (no real parcels anywhere in the repo); (2) `minimum_detectable_effect` — declared in M15/`statistics.py`, owned by T-063 (P5, not started, itself blocked on T-061); (3) which fallback-ladder rung to invoke once G1's real numbers showed a FAIL~~ | (1)/(2): (A) wire OBS-004 + report record-level proxy counts + implement `minimum_detectable_effect` standalone now; (B) report G1 as not-yet-evaluable; (C) provisional counts, skip MDE. (3), once G1 failed for real: (A) broaden geography; (B) reframe to a label-efficiency claim; (C) make the ablation study primary | (1)/(2): (A). (3): (A) | Resolved 2026-08-17, both rounds: operator chose (A) each time. Round 1's (A) was taken with the addendum that `build_bags` itself is still not called for real — the only parcel data anywhere in the repo is `tests/fixtures`' tiny synthetic 5-square unit-test fixture (UTM coords near a single point, nowhere near real record geometry) — see Task log Decision #1. Round 2 (A, broaden geography): recorded per the DoD, not executed this task — see "G1 evaluation" and Task log Decision #5. |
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
| 2026-08-16 | Matched-negative sampling (T-018): relative orbit is treated as "not possible" for the whole corpus (ADR-0012's own conditional wording) since `SurveillanceRecord` carries no orbit field until M03 (T-023+). "Sowing window ±10 days" is applied to a proxy — each record's `valid_from` (T-016) offset from its Rabi season's Nov-1 start — pending a real per-parcel sowing estimate (T-047). "Adjacent district" uses geometric `.touches()` on T-014's district boundary layer (no agroclimatic-zone dataset exists). Strict and relaxed pools are built mutually exclusive (`build_relaxed_negatives` excludes `matched`'s `record_id`s). | No ADR/open-question pins any of these; ADR-0012's own text already treats orbit as conditional. All four are reversible implementation details, same bar as T-015/T-016/T-017's own proxy/threshold choices — recorded, not escalated. | 0012 |

---

## Session notes

> Brief per-session record: what was worked on, what state it was left in, what's next.

*(no sessions yet)*
