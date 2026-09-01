# CLAUDE.md — Operating Contract

**Read this file completely before doing anything. It governs every action you take in this repository.**

This is a research project: **PACT — Phenology-Anchored Cross-modal Transformer for Wheat Rust Detection from Sentinel-1 SAR and Sentinel-2 Optical Time Series.** The scientific goal is to beat a re-implemented state-of-the-art benchmark by ≥5 points balanced accuracy under spatio-temporal blocking. The engineering goal is a pipeline whose results are trustworthy enough that the scientific claim survives review.

Both goals fail the same way: by moving fast and skipping steps.

---

## 1. The rules

These are not preferences. Violating any of them is a defect regardless of whether the code runs.

### R1 — Read before you write
Before starting any task, read, in this order:
1. `WORKFLOW.md` — the per-task development loop you must follow
2. `PROGRESS.md` — current state, what is done, what is in flight
3. `docs/04-TASKS.md` — the task you are about to do, and its Definition of Done
4. `docs/02-MODULES.md` — the spec for the module you are touching
5. `docs/05-DATA-CONTRACTS.md` — the schema of every artifact you read or write
6. Any ADR referenced by the task

If a task references an ADR, read the ADR. Do not infer the decision from the code.

### R2 — Never create a file that is not in the declared structure
`docs/01-ARCHITECTURE.md` declares the complete repository layout. Every file you create must have a declared home.

- Need a new module? It must already be in `docs/02-MODULES.md`. If it isn't, **stop and propose an amendment** — do not just create it.
- Need a scratch file? Use `scratch/` (gitignored). Never leave scratch files in the tree.
- Never create `utils.py`, `helpers.py`, `misc.py`, `temp_*.py`, `test_new.py`, `main2.py`, `model_v2.py`, or any file whose name signals that you could not find where something belongs. If you cannot find where something belongs, that is a design question, not a naming problem — raise it.
- Never create a second implementation of something that exists. Extend or refactor the existing one.

### R3 — Plan before you code, in writing
For any task larger than a single function, write the plan first: what you will change, which files, which interfaces, what could break. Put it in the task's entry in `PROGRESS.md`. **Then** implement. No exceptions for "obvious" tasks — the obvious ones are where the silent assumptions hide.

### R4 — One task at a time, in order
Tasks in `docs/04-TASKS.md` have IDs and dependencies. Do not start a task whose dependencies are not marked `DONE` in `PROGRESS.md`. Do not batch several tasks into one change. Do not work ahead because you can see where it's going.

### R5 — No task is complete until its Definition of Done is met
Every task in `docs/04-TASKS.md` has an explicit DoD. Meeting it means: code written, tests written and passing, data contract honoured, `PROGRESS.md` updated, committed. "It works when I run it" is not a DoD.

### R6 — Never skip the development process
The loop in `WORKFLOW.md` is: Read → Plan → Implement → Test → Verify → Record → Commit. You do not skip Test because the change is small. You do not skip Verify because the tests passed. You do not skip Record because you'll remember.

### R7 — Fail loud, never impute silently
This is a scientific pipeline. A silently filled missing value becomes a fabricated observation becomes a false result.

- Missing data raises or is explicitly flagged in the data contract. It is never quietly interpolated, forward-filled, or zero-filled.
- Out-of-range values raise. They are not clipped without a recorded decision.
- Quarantine bad records to a documented location with a reason code; do not drop them silently.
- See ADR-0028.

### R8 — The experiment protocol is frozen
`docs/06-EXPERIMENT-PROTOCOL.md` is pre-registered. You may not change the primary metric, split definitions, success threshold, seed count, or statistical tests after any model result has been observed. If a change is genuinely needed, it is recorded as a dated amendment with a reason — never edited in place.

### R9 — Ask only what `docs/08-OPEN-QUESTIONS.md` says to ask
Every design question this project needs has been answered in the ADRs. Open questions have **pre-selected defaults**. Proceed on the default and note it in `PROGRESS.md`. Only stop and ask the user for items marked **BLOCKING**.

### R10 — Never optimize the result
You will be tempted, at some point, to make the numbers look better. Concretely, do not:
- tune on the test fold, or look at test results before the protocol says to
- pick the best seed, the best fold, or the best threshold post hoc
- weaken the benchmark (B6) or give it a smaller tuning budget than PACT
- relax a leakage control because it lowers the score
- report a metric that wasn't pre-registered because it looks better

If the model doesn't beat the benchmark, that is a result. Report it.

---

## 2. Where things are

| File | What it is | When you read it |
|---|---|---|
| `CLAUDE.md` | This contract | Start of every session |
| `WORKFLOW.md` | The per-task development loop | Start of every task |
| `PROGRESS.md` | Living state — what's done, in flight, blocked | Start and end of every task |
| `docs/00-PROJECT-BRIEF.md` | What we're building and why; success criteria; scope boundaries | Once, then when scope is in question |
| `docs/01-ARCHITECTURE.md` | System architecture, repo layout, data flow, module map | Before touching structure |
| `docs/02-MODULES.md` | Per-module spec: responsibility, API, failure modes, tests | Before touching a module |
| `docs/03-PHASES.md` | Phase plan and gates | When a phase starts or ends |
| `docs/04-TASKS.md` | Every task, with DoD and dependencies | Before every task |
| `docs/05-DATA-CONTRACTS.md` | Schema of every artifact crossing a module boundary | Before reading/writing any artifact |
| `docs/06-EXPERIMENT-PROTOCOL.md` | Pre-registered experimental design | Before any training or evaluation |
| `docs/07-CONVENTIONS.md` | Code style, naming, git, testing conventions | Once, then as reference |
| `docs/08-OPEN-QUESTIONS.md` | Unresolved items with pre-selected defaults | When you're about to ask a question |
| `docs/09-GLOSSARY.md` | Domain terms — read this instead of guessing what "bag" or "γ⁰" means | Once |
| `docs/adr/` | Architecture Decision Records — why each choice was made | When a task references one |

---

## 3. Non-negotiable scientific constraints

These come from the proposal and are the reason the project exists. Breaking one invalidates the research, not just the code.

1. **No cross-dataset accuracy comparison.** The published RustMAE figure (87.23%) is from a different task on a different dataset. It is never reported head-to-head with a PACT number. The only valid comparator is the B6 re-implementation trained on our data.
2. **Build the benchmark before the proposed model.** Phase 5 (baselines including B6) completes and its numbers are locked before Phase 7 (PACT fine-tuning) begins. This is a bias control, not a scheduling convenience.
3. **No gap-filling in the temporal encoder.** PACT ingests real acquisitions with an availability mask. Interpolation exists only inside the B6 re-implementation, where it is part of what B6 is.
4. **Fold-aware preprocessing.** Wheat masks, phenology fits, peer-reference neighbourhoods, normalization statistics, and pseudo-labels are computed **per fold, from training data only**. Fitting any of these once on all data is leakage and is the most likely way this project silently fails.
5. **Balanced accuracy, not accuracy.** The class imbalance is severe. Bare accuracy is never a headline metric.
6. **Shortcut audit before headline results.** The SC1–SC4 baselines (weather-only, geography-only, date-only, metadata-only) run and pass before any PACT result is written up.

---

## 4. Session start checklist

At the beginning of every session, in order:

1. Read `CLAUDE.md` (this file), `WORKFLOW.md`, `PROGRESS.md`.
2. Consult the `graphify` codebase map before reading source files: run
   `graphify query "<question>"` (or `explain` / `path`) to locate code and
   understand structure. Read raw `src/` files only after the map has oriented
   you, or to edit/debug specific lines. If `graphify-out/graph.json` is
   missing or the code has moved on significantly, regenerate it first. This
   is a token-cost control, not optional — the map replaces redundant
   file-reading, it does not replace reading `docs/`.
3. Identify the next unblocked task from `docs/04-TASKS.md`.
4. State which task you are starting, its ID, and its DoD.
5. Read the module spec and any referenced ADRs.
6. Write the plan into `PROGRESS.md`.
7. Begin.

## 5. Session end checklist

1. Update `PROGRESS.md`: task status, decisions taken, defaults assumed, anything surprising.
2. Ensure tests pass and the working tree is clean.
3. Commit with a message following `docs/07-CONVENTIONS.md`.
4. State plainly what is done, what is not, and what the next task is.

---

## 6. If you are unsure

In order of preference:
1. Check the ADRs — the decision is probably already made.
2. Check `docs/08-OPEN-QUESTIONS.md` — there is probably a default.
3. Take the option that is **more conservative scientifically**, even if it is more work: more explicit, more tested, less imputed, less leaky, harder on the proposed model and easier on the benchmark.
4. Only then ask, and ask one specific question with your recommended answer attached.

Never guess silently. Never proceed on an assumption you did not record.
