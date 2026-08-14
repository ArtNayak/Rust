# PROGRESS

**Current phase:** P0 — Foundation
**Current task:** T-001 DONE — next unblocked task is T-002
**Last updated:** 2026-08-15

> This file is the project's memory. Update it during every task, not at the end of a session.
> Never rewrite a plan to match what was built — the gap between plan and actual is the most
> useful record here.

---

## Gate status

| Gate | Phase | Criticality | Status | Date | Evidence / numbers |
|---|---|---|---|---|---|
| G0 — Skeleton | P0 | Normal | PENDING | | |
| **G1 — Label budget** | P1 | **CRITICAL** | PENDING | | ≥300 bags, ≥80 moderate+ |
| G2 — Analysis-ready data | P2 | Normal | PENDING | | |
| G3 — Anchoring validated | P3 | Normal | PENDING | | ≥80% non-fallback fits |
| **G4 — Leakage audit** | P4 | **CRITICAL** | PENDING | | All guards fail on violating fixtures |
| **G5 — Benchmark locked** | P5 | **CRITICAL** | PENDING | | Tag `benchmark-locked` |
| G6 — Transfer confirmed | P6 | Normal | PENDING | | Linear probe > from-scratch |
| G7 — PACT beats B6 (val) | P7 | Normal | PENDING | | Validation folds only |
| **G8 — Shortcut audit** | P8 | **CRITICAL** | PENDING | | SC1 < PACT − 3 pts |
| G9 — Reproduction | P9 | Normal | PENDING | | `reproduce_all.sh` end to end |

---

## Task status

Legend: `TODO` · `IN_PROGRESS` · `BLOCKED` · `DONE`

### P0 — Foundation
| Task | Status | Notes |
|---|---|---|
| T-001 Repository scaffolding | DONE | Narrow scope — see Task log and Decisions log |
| T-002 Environment and tooling | TODO | |
| T-003 Config system | TODO | |
| T-004 Paths, logging, seeds | TODO | |
| T-005 Types and exceptions | TODO | |
| T-006 Caching and manifests | TODO | |
| T-007 Test harness and fixtures | TODO | |
| T-008 Import-rule enforcement | TODO | |
| T-009 CDSE credentials | TODO | |
| T-010 Mentor clarification | TODO | **BLOCKING** — Q1 |

### P1 — Ground truth
| Task | Status | Notes |
|---|---|---|
| T-011 Newsletter collection | TODO | |
| T-012 Newsletter extractor | TODO | |
| T-013 Severity normalization | TODO | |
| T-014 Administrative boundaries | TODO | |
| T-015 Geocoding | TODO | |
| T-016 Temporal validity windows | TODO | |
| T-017 RustTracker cross-check | TODO | |
| T-018 Matched negative sampling | TODO | |
| T-019 Non-rust stress labels | TODO | **Cannot be retrofitted after P2** |
| T-020 Bag construction | TODO | Re-run after T-041 |
| T-021 Label budget and MDE | TODO | Drives G1 |

### P2 — Acquisition and preprocessing
| Task | Status | Notes |
|---|---|---|
| T-022 STAC search | TODO | |
| T-023 Scene inventory | TODO | |
| T-024 Revisit statistics | TODO | Paper result; feeds decimation study |
| T-025 Resumable downloader | TODO | |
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

---

## Blocked

| Task | Blocker | Options considered | Recommendation | Asked on |
|---|---|---|---|---|
| T-010 | Mentor has not answered Q1 (fusion vs SAR-only) | (a) fusion, (b) SAR-only | Proceed on default (a); B8 config supports (b) without rework | — |

---

## Observed issues

> Bugs or concerns noticed outside the current task's scope. Record, do not fix opportunistically.

| ID | Found in | Description | Severity | Status |
|---|---|---|---|---|
| OBS-001 | Session start (pre-T-001) | Repo root `C:\...\Rust\` held loose, byte-identical copies of every doc directly in the root (no `docs/`/`docs/adr/` subfolder), while `pact-planning/` held the correctly-nested copy. **Resolved:** operator removed the loose root copies (leftovers) and directed that `pact-planning/`'s contents (`CLAUDE.md`, `WORKFLOW.md`, `PROGRESS.md`, `PROMPTS.md`, `README.md`, `docs/`) move to the repo root, with the actual `src/`/`configs/`/etc. tree built there too. Done as part of T-001; `pact-planning/` no longer exists. | Low (no data loss, content identical) | Resolved |

---

## Defaults taken without confirmation

> Every default from `docs/08-OPEN-QUESTIONS.md` that gets used goes here.

| Question | Default taken | Date | Reversible? | Notes |
|---|---|---|---|---|

---

## Decisions log

> Judgement calls not covered by an existing ADR. If significant, write an ADR and reference it here.

| Date | Decision | Rationale | ADR |
|---|---|---|---|
| 2026-08-15 | Repo root (`C:\...\Rust\`) is the project root; `CLAUDE.md`/`WORKFLOW.md`/`PROGRESS.md`/`docs/` live there, matching `01-ARCHITECTURE.md` §4 literally. `pact-planning/` (former docs staging location) removed. | Operator instruction, resolving OBS-001. Keeps every relative path in `CLAUDE.md`/`WORKFLOW.md` correct with no translation layer for future sessions. | — |
| 2026-08-15 | T-001's DoD clause "tree matches the architecture doc exactly, file for file" is scoped to the paths T-001's own description names (directories, `__init__.py`, `.gitignore`, two READMEs) — not to pre-creating every leaf file (configs, scripts, module `.py` content) that later tasks explicitly own. | Avoids working ahead of dependency-gated tasks (R4) and avoids files being overwritten/duplicated when their owning task runs. Recorded so a later reader of T-001 doesn't mistake the partially-empty tree for an incomplete task. | — |

---

## Session notes

> Brief per-session record: what was worked on, what state it was left in, what's next.

*(no sessions yet)*
