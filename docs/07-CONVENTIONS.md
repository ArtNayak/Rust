# 07 — Conventions

## 1. Code style

- **Formatter/linter:** `ruff` (format + check), line length 100. Enforced by pre-commit and CI.
- **Type checking:** `mypy` on `src/pact/`. Public functions fully annotated.
- **Docstrings:** every public function. Google style. **Units and CRS stated always.**

```python
def normalize_incidence_angle(
    gamma0_db: NDArray[np.float32],
    theta_deg: NDArray[np.float32],
    ref_theta_deg: float = 38.0,
    n: float = 2.0,
) -> NDArray[np.float32]:
    """Normalize gamma0 backscatter to a reference incidence angle.

    Applies a cosine-power correction. Identity when theta_deg == ref_theta_deg.

    Args:
        gamma0_db: Terrain-flattened backscatter, dB. Shape (H, W).
        theta_deg: Local incidence angle, degrees. Shape (H, W).
        ref_theta_deg: Reference incidence angle, degrees.
        n: Cosine exponent. 2.0 for vegetated surfaces.

    Returns:
        Normalized backscatter, dB, shape (H, W).

    Raises:
        ValueError: If theta_deg outside (0, 90).
    """
```

## 2. Naming

| Kind | Convention | Example |
|---|---|---|
| Module | `snake_case`, singular unless a collection | `phenology`, `parcels` |
| Function | `verb_noun` | `build_neighbourhoods`, `estimate_sowing_date` |
| Class | `PascalCase` | `BagDataset`, `ContinuousTimeBias` |
| Constant | `UPPER_SNAKE` | `SEVERITY_VOCAB`, `PARCEL_OBS_SCHEMA` |
| Config key | `snake_case`, nested by group | `model.pact.d_model` |
| Test | `test_<what>_<condition>` | `test_peer_reference_excludes_test_fold` |

**Units and CRS in names or docstrings, always.** `backscatter_db`, `tau_gdd`, `area_ha`, `t_mean_c`, `distance_km`, `angle_deg`. Half the defects in geospatial pipelines are unit and projection errors, and naming is the cheapest defence.

**Forbidden filenames:** `utils.py`, `helpers.py`, `misc.py`, `common.py`, `temp_*.py`, `*_v2.py`, `*_new.py`, `*_old.py`, `main2.py`, `test_new.py`. Each signals that a home could not be found. Find one.

## 3. Configuration

- Every tunable is a config value. **No magic numbers in code.** Constants with a physical or literature source live in `core/constants.py` with a source comment.
- Every ablation is a config override in `configs/ablation/`, **never a code fork** (ADR-0019 depends on this).
- Config values that came from a paper carry a comment naming it.

## 4. Randomness

- No bare `random`, no unseeded `np.random`, no unseeded torch ops.
- Every stochastic function takes an explicit `rng` or `seed` argument.
- DataLoader workers seeded via `seed_worker`.
- Seeds come from config, never hardcoded in a function body.

## 5. Errors

- Raise a typed exception from `core/exceptions.py`, never a bare `Exception`.
- Every exception carries structured context: stage, record identifier, reason code.
- **No broad `except Exception: pass`.** Every swallowed exception is a future wrong number.
- Record-level failure → quarantine and continue. Stage-level failure → abort. (ADR-0028)

## 6. Git

**Branches.** `main` is always green. Work on `phase-N/T-XXX-short-name`. Merge when the task's DoD is met.

**Commit format:**

```
<type>(<module>): <imperative summary, ≤72 chars>

<what changed and why, not how — wrap at 80>

Task: T-XXX
ADRs: ADR-00XX, ADR-00YY
```

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `data`, `exp`.

**Example:**

```
feat(references): add peer neighbourhood construction with train mask

Builds k=30 neighbourhoods within 10km and ±10 days sowing window.
Neighbours are restricted to train-fold parcels via an explicit
train_mask argument — computing a test parcel's reference from
training parcels would be leakage that no metric would reveal.

Task: T-050
ADRs: ADR-0013, ADR-0018
```

**Never commit:** data files, model weights, `outputs/`, `scratch/` contents, `__pycache__`, `.ipynb_checkpoints`, credentials, `.env`.

**Tags:** `phase-N-gate` at every gate; `benchmark-locked` at Gate G5 (this one is load-bearing — it is the reference point for every later comparison).

## 7. Tests

- Mirror `src/` structure under `tests/unit/`.
- Contract tests in `tests/contract/`.
- `tests/test_leakage.py` and `tests/test_reproducibility.py` are cross-cutting and always run.
- **No network in tests.** Fixtures are synthetic, seeded, committed, <5 MB total.
- Every leakage guard must be demonstrated to **fail on a deliberately violating fixture**.
- Verify at least one new test actually fails without the change.

## 8. Logging

- `core.logging.get_logger(__name__)`. Never `print` in `src/`.
- Structured: run id, stage, record counts.
- INFO for stage boundaries and counts. DEBUG for per-record detail. WARNING for quarantine events. ERROR for stage failure.
- Log counts at every stage boundary: in, out, quarantined. A silent drop in record count is how a pipeline lies.

## 9. Notebooks

- `notebooks/` is for exploration only.
- **Never imported by `src/`** (enforced by `test_import_rules.py`).
- Anything worth keeping moves into a module with tests.
- Outputs cleared before commit.

## 10. PROGRESS.md template

```markdown
# PROGRESS

**Current phase:** P0 — Foundation
**Current task:** T-001
**Last updated:** YYYY-MM-DD

## Gate status
| Gate | Status | Date | Notes |
|---|---|---|---|
| G0 | PENDING | | |
...

## Tasks

### T-001 — Repository scaffolding
**Status:** DONE
**Started:** YYYY-MM-DD   **Completed:** YYYY-MM-DD

**Plan**
- Files created: <exact paths>
- Files modified: <exact paths>
- Public API added/changed: <signatures>
- Contracts touched: <IDs>
- Tests to add: <names, what each asserts>
- Risks / what could break: <...>
- Defaults assumed: <from 08-OPEN-QUESTIONS.md, or "none">

**Actual**
- What was built: <2–4 lines>
- Deviations from plan: <what changed and why, or "none">
- Decisions taken: <judgement calls, with reasoning>
- Defaults assumed: <ADR/open-question refs>
- New ADRs proposed: <IDs, or "none">
- Follow-ups filed: <IDs, or "none">
- Verification: <which checklists were run>

## Blocked
| Task | Blocker | Options considered | Recommendation | Asked on |
|---|---|---|---|---|

## Observed issues
| ID | Found in | Description | Severity | Status |
|---|---|---|---|---|

## Defaults taken without confirmation
| Question | Default taken | Date | Reversible? |
|---|---|---|---|

## Decisions log
| Date | Decision | Rationale | ADR |
|---|---|---|---|
```

**Never rewrite the plan to match what you built.** The gap between plan and actual is the most useful record in the project.

## 11. Documentation upkeep

When code and docs diverge, **docs are wrong until fixed, and fixing them is part of the task** — not a follow-up.

- Change a public API → update `02-MODULES.md` in the same commit.
- Change an artifact schema → update `05-DATA-CONTRACTS.md` and the validator in the same commit.
- Make a decision an ADR doesn't cover → write the ADR before implementing.
- Add a file → it must already have a home in `01-ARCHITECTURE.md`.
