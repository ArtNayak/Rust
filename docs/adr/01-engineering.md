# Engineering ADRs

---

## ADR-0001 — Python 3.11 with uv for dependency management

**Status:** Accepted · **Affects:** all

**Context.** Geospatial Python is dependency-hostile: GDAL, rasterio, PyTorch, and SNAP bindings have conflicting binary requirements. The project must reproduce on a reviewer's machine and on a fresh cloud GPU instance a year from now.

**Decision.** Python 3.11 (3.12 has weaker geospatial wheel coverage; 3.10 lacks `StrEnum` and newer typing). Dependencies managed by `uv` with a committed `uv.lock`. Every dependency pinned. `pyproject.toml` declares optional groups: `geo`, `ml`, `dev`.

**Alternatives rejected.**
- *conda/mamba* — better GDAL story, but slow, and lockfiles are less reliable across platforms. GDAL wheels on PyPI are now adequate.
- *poetry* — works, but `uv` resolves an order of magnitude faster, which matters when the environment is rebuilt often.
- *pip + requirements.txt* — no lockfile guarantees.

**Consequences.** SNAP (if used for SAR preprocessing) sits outside `uv` and must be installed separately with its version recorded in the provenance record. Accepted: SNAP is a system tool, not a Python dependency.

**Verification.** `uv sync` from a clean checkout reproduces the environment; CI does exactly this.

---

## ADR-0002 — Src-layout package with strict module dependency direction

**Status:** Accepted · **Affects:** all

**Context.** Research code decays into a pile of scripts that import each other in cycles. Once that happens, "compute this per fold" becomes impossible to enforce, because any module can reach any other.

**Decision.** `src/pact/` layout with 18 declared modules. Dependency direction is strictly downward through the module map, enforced by a test:

- `core` imports nothing from the project.
- Fold-agnostic modules (M02–M08) **must not import** `splits`, `datasets`, `training`, `experiments`.
- `models` must not import `training` — models are pure `nn.Module`s.
- `evaluation` must not import `models` — it operates on prediction arrays.
- `scripts/` contains no logic.
- `notebooks/` is never imported by `src/`.

**Alternatives rejected.**
- *Flat module layout* — no place to enforce the fold boundary.
- *Convention only, no test* — conventions decay under deadline pressure. This one is load-bearing for scientific validity, so it gets a test.

**Consequences.** Occasionally a helper must live in `core` rather than where it "naturally" belongs. Accepted — that's the cost of a boundary that actually holds.

**Verification.** `tests/unit/test_import_rules.py` fails when a violating import is introduced.

---

## ADR-0014 — Hive-partitioned Parquet feature store

**Status:** Accepted · **Affects:** M08

**Context.** The central artifact is a few million parcel-observation rows with ~50 columns. Access patterns are: read one district-season; read all seasons for a district set; read a fold's train parcels. All of these are partition-shaped.

**Decision.** Parquet partitioned as `state=<S>/district=<D>/season=<Y>/`. Schema frozen as a constant and validated on every write. Three partition levels only.

**Alternatives rejected.**
- *SQLite/DuckDB* — DuckDB queries Parquet directly anyway; a database adds a format without adding capability.
- *Zarr/NetCDF* — right for gridded arrays, wrong for a ragged tabular store of irregular observations.
- *Single Parquet file* — no partition pruning; every fold read scans everything.
- *Deeper partitioning (adding parcel or modality)* — partition explosion, thousands of tiny files.

**Consequences.** Cross-district queries touch many files; acceptable given the access pattern. Schema changes require regenerating the store — which is correct, since mixing contract versions in one store is worse.

**Verification.** Round-trip test preserves dtypes and values; a test asserts partition pruning measurably reduces bytes read.

---

## ADR-0022 — Hydra for configuration, MLflow for experiment tracking

**Status:** Accepted · **Affects:** M01, M16

**Context.** The experimental matrix is roughly 280 runs across models × regimes × seeds × ablations. Every number in the paper must be traceable to a configuration. Ablations must be config flags, not code forks (ADR-0019 depends on this).

**Decision.** Hydra with a composable config tree; every ablation is a config override in `configs/ablation/A*.yaml`. MLflow for run tracking, logging config hash, data hash, git commit, seed, metrics, and artifacts. Local file-backed MLflow store — no server.

**Alternatives rejected.**
- *argparse + YAML* — no composition; ablations would become code branches, which ADR-0019 forbids.
- *Weights & Biases* — good, but requires network and an account; a local store keeps the project reproducible offline.
- *No tracking* — 280 runs cannot be managed by directory naming.

**Consequences.** Hydra's working-directory behaviour must be handled explicitly, so `Paths` derives from `cfg.paths.root`, never `os.getcwd()`.

**Verification.** Config hash stable under key reordering; every ablation runs from a config file with no code change.

---

## ADR-0023 — Reproducibility via provenance records and explicit seeding

**Status:** Accepted · **Affects:** M01, all

**Context.** A reviewer asks: where does this number come from? The answer must be a hash, not a memory.

**Decision.** Every run emits a provenance record with: config hash, data hash (order-independent content hash of input files), git commit, seed, environment hash. `set_all_seeds` covers Python, NumPy, Torch, and CUDA; DataLoader workers are seeded via `seed_worker`. `torch.use_deterministic_algorithms(True)` where it does not force an unacceptable slowdown — the choice is recorded either way.

**Alternatives rejected.**
- *Seed only* — doesn't capture data or code version.
- *Full DVC pipeline* — heavier than needed; manifest hashing gives the same traceability.

**Consequences.** Determinism costs some throughput. Accepted. Some cuDNN kernels have no deterministic variant; where that applies it is recorded per run rather than silently ignored.

**Verification.** `test_reproducibility.py` runs the same config twice and asserts identical metrics.

---

## ADR-0024 — Testing strategy: synthetic fixtures, no network in tests

**Status:** Accepted · **Affects:** all

**Context.** A geospatial pipeline where tests need real scenes is a pipeline whose tests never run.

**Decision.** All fixtures are small and synthetic, generated by `tests/fixtures/generate.py` with a fixed seed and committed (<5 MB total). **No test touches the network.** Test layers: unit (mirrors `src/` structure), contract (schema validation), `test_leakage.py` (cross-cutting, mandatory), `test_reproducibility.py`.

Required test kinds per task: unit for branching logic; contract for artifact producers; property tests for numerical transforms (invariants: monotonicity, range, shape, NaN handling); edge cases (empty, single, all-missing, all-identical, boundary); regression test for every fixed bug.

**Critically:** every leakage guard must be demonstrated to **fail on a deliberately violating fixture**. A guard that never fails is not a guard.

**Alternatives rejected.**
- *Integration tests against real data* — slow, non-deterministic, requires credentials. Full runs are for gates, not for the test suite.
- *Mocking the data layer* — mocks test the mock.

**Consequences.** Synthetic fixtures do not catch real-data pathologies (odd projections, corrupt scenes). Those are caught by the quarantine mechanism (ADR-0028) and reviewed at gates.

**Verification.** CI runs the suite offline.

---

## ADR-0026 — Manifest-based stage caching instead of a workflow orchestrator

**Status:** Accepted · **Affects:** M01, M03–M08

**Context.** SAR preprocessing is the critical path — hundreds of scenes, 5–15 minutes each. Reprocessing everything to recover from a crash is unacceptable. But this is ten sequential stages run by one person, not a production data platform.

**Decision.** Each stage writes a `StageManifest` (contract C-14) recording input hash, config hash, code version, outputs, record counts, and quarantine counts. A stage re-runs iff any of the three hashes differs. Parallelism is a process pool for scenes and `joblib` for parcel statistics. Downloads are resumable with checksum verification.

**Alternatives rejected.**
- *Airflow / Prefect / Dagster* — substantial operational surface for a linear, single-operator pipeline. The maintenance would exceed the benefit.
- *Make* — poor fit for content-addressed inputs and config-dependent staleness.
- *No caching* — makes iteration impossible on a 16-week timeline.

**Consequences.** No DAG visualization, no automatic retry policies. Both are handled adequately by logging and the quarantine mechanism.

**Verification.** Staleness detected on input, config, and code change; not triggered when nothing changed. Download resumption tested after simulated interruption.

---

## ADR-0028 — Fail loud, quarantine records, never impute silently

**Status:** Accepted · **Affects:** all

**Context.** This is the single most dangerous class of bug in a scientific pipeline. A silently filled missing value becomes a fabricated observation becomes a false result — and it never announces itself. It shows up as a slightly better number.

**Decision.**

1. **Missing data raises or is explicitly flagged in the data contract.** It is never quietly interpolated, forward-filled, or zero-filled. Index divide-by-zero returns NaN with a flag, never 0.
2. **Out-of-range values raise.** γ⁰ outside [−35, 5] dB, reflectance outside [0, 1.6], `valid_pixel_frac` outside [0, 1] — all raise. Clipping requires a recorded decision.
3. **Record-level failures quarantine; stage-level failures abort.** A failing scene goes to `data/quarantine/<stage>/<reason_code>/` and the pipeline continues. A failing stage stops everything.
4. **Every quarantine has a reason code.** The quarantine directory is reviewed at every gate; an unexplained reason code blocks the gate.
5. **No broad `except Exception: pass`.** Every swallowed exception is a future wrong number.
6. **NaN is permitted only where a contract says so, always with a companion flag column**, and the flag reaches the model as an input feature where relevant (e.g. `quality_flag` for fallback-anchored parcels).

**Alternatives rejected.**
- *Impute and continue* — standard practice in a lot of remote-sensing code and the reason a lot of it doesn't replicate. Explicitly rejected. Note the deliberate asymmetry: the B6 benchmark **does** gap-fill, because that is part of what B6 is (ADR-0008, ADR-0019).
- *Drop bad records silently* — changes the effective sample and the class balance invisibly.

**Consequences.** More pipeline failures, more explicit handling, slower initial progress. That is the intended trade: a pipeline that stops is recoverable, a pipeline that fabricates is not.

**Verification.** Contract validators raise on every deliberate violation in the fixture set. A test asserts the quarantine path is exercised and the pipeline continues.
