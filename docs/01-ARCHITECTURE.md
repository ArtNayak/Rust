# 01 — Architecture

## 1. Shape of the system

This is a **staged batch pipeline** feeding a **model training and evaluation harness**. It is not a service, not a DAG scheduler, not a streaming system. Stages are idempotent, content-addressed, and resumable, because reprocessing hundreds of SAR scenes to recover from a crash is unacceptable.

Three properties drive every structural decision:

1. **Expensive, resumable ingestion.** Acquisition and SAR preprocessing dominate wall-clock time. Every stage caches; nothing is recomputed if its inputs are unchanged. See ADR-0026.
2. **Fold-aware everything downstream of the feature store.** Any statistic derived from data — masks, curve fits, neighbourhoods, normalization — must be computable per fold. This forces a hard boundary between *raw parcel observations* (fold-agnostic) and *derived features* (fold-dependent). Violating that boundary is the project's most likely silent failure. See ADR-0018.
3. **Auditable experiments.** Every number in the paper must be traceable to a config hash, a data manifest hash, a code commit, and a seed.

## 2. The hard boundary

```
        FOLD-AGNOSTIC                    │        FOLD-DEPENDENT
  (computed once, cached, shared)        │  (recomputed per fold, train-only)
─────────────────────────────────────────┼──────────────────────────────────────
  scene download                         │  wheat mask classifier fit
  radiometric calibration                │  phenology model calibration params
  terrain flattening / geocoding         │  peer-reference neighbourhoods
  cloud masking                          │  feature normalization statistics
  band arithmetic (raw indices)          │  MAE pretraining corpus restriction
  parcel geometry                        │  pseudo-label generation
  per-parcel zonal statistics            │  threshold selection
  raw meteorological aggregation         │  hyperparameter selection
```

**Rule:** nothing on the right may be computed in a module on the left. Modules M01–M08 are fold-agnostic by construction and must not import from `splits`. Modules M09–M17 receive an explicit `fold_id` and a train-mask, and must not access data outside it.

This is enforced by tests, not by convention alone — see `tests/test_leakage.py`.

## 3. Data flow

```
┌─ INGESTION (fold-agnostic) ────────────────────────────────────────────┐
│                                                                        │
│  M02 groundtruth ──► surveillance records ──┐                          │
│                                             │                          │
│  M03 acquisition ──► scene inventory ──┬──► M04 preprocess_sar ──┐     │
│                                        └──► M05 preprocess_optical ┤    │
│                                                                    │    │
│  M06 meteo ──────► daily met grid ─────────────────────────────────┤    │
│                                                                    │    │
│  M07 parcels ◄──── (uses M05 composites) ──► parcel geometry ──────┤    │
│                                                                    ▼    │
│                                        M08 featurestore ──► PARCEL OBS  │
└────────────────────────────────────────────────────────────────────────┘
                                             │
                        ═════ FOLD BOUNDARY ═════
                                             │
┌─ DERIVATION (fold-dependent) ──────────────▼───────────────────────────┐
│  M12 splits ──► fold definitions ──┐                                   │
│                                    ▼                                   │
│  M09 phenology ──► thermal-time index (per fold)                       │
│  M10 references ──► peer/self residuals (per fold)                     │
│  M11 datasets ──► bags, tokens, augmentation, collate                  │
└────────────────────────────────────────────────────────────────────────┘
                                             │
┌─ MODELLING ────────────────────────────────▼───────────────────────────┐
│  M13 models ──► PACT | B1..B8 baselines | B6 benchmark | SC1..SC4      │
│  M14 training ──► pretrain | finetune | semisup                        │
│  M15 evaluation ──► metrics | calibration | statistics                 │
│  M16 experiments ──► runner | ablation matrix | audit suite            │
└────────────────────────────────────────────────────────────────────────┘
                                             │
┌─ OUTPUT ───────────────────────────────────▼───────────────────────────┐
│  M17 inference ──► risk maps + uncertainty + reliability mask          │
│  M18 reporting ──► tables | figures | manuscript artifacts             │
└────────────────────────────────────────────────────────────────────────┘
```

## 4. Repository layout

**This is the complete declared structure. Every file must have a home here. Creating a file outside it violates R2 in `CLAUDE.md`.**

```
pact/
├── CLAUDE.md
├── WORKFLOW.md
├── PROGRESS.md
├── README.md
├── pyproject.toml
├── uv.lock
├── .gitignore
├── .pre-commit-config.yaml
├── .github/
│   └── workflows/
│       └── ci.yml              # tests, lint (ruff), type-check (mypy) — T-002, ADR-0001
│
├── docs/
│   ├── 00-PROJECT-BRIEF.md
│   ├── 01-ARCHITECTURE.md
│   ├── 02-MODULES.md
│   ├── 03-PHASES.md
│   ├── 04-TASKS.md
│   ├── 05-DATA-CONTRACTS.md
│   ├── 06-EXPERIMENT-PROTOCOL.md
│   ├── 07-CONVENTIONS.md
│   ├── 08-OPEN-QUESTIONS.md
│   ├── 09-GLOSSARY.md
│   ├── results/
│   │   └── benchmark-locked/      # T-070 / G5: the locked B1-B6 + SC1-SC4 predictions, tables
│   │                              # and MANIFEST (committed, tagged; amendment 2026-10-08)
│   └── adr/
│       ├── 00-index.md
│       ├── 01-engineering.md
│       ├── 02-data.md
│       ├── 03-model.md
│       └── 04-experiment.md
│
├── configs/                       # Hydra config tree — ADR-0022
│   ├── config.yaml                # root composition; also holds the `cropmask:`
│   │                              # block (M07 wheat-mask classifier, T-039)
│   │                              # while it is only a few keys — no own group
│   ├── paths/
│   │   └── default.yaml
│   ├── region/
│   │   ├── primary.yaml           # data-driven study region (19 districts, T-116/ADR-0032)
│   │   ├── pilot_ph.yaml          # T-107/T-113 Punjab-Haryana pilot (provisional)
│   │   ├── slice1_karnataka.yaml  # fallback-B build, slice 1 (provisional)
│   │   ├── hills.yaml             # (planned — not yet created)
│   │   └── brownrust.yaml         # (planned — not yet created)
│   ├── data/
│   │   ├── sentinel1.yaml
│   │   ├── sentinel2.yaml
│   │   ├── meteo.yaml
│   │   └── groundtruth.yaml
│   ├── features/
│   │   ├── sar.yaml
│   │   ├── optical.yaml
│   │   └── meteo.yaml
│   ├── model/
│   │   ├── pact.yaml
│   │   ├── b6_benchmark.yaml
│   │   ├── b3_xgboost.yaml
│   │   ├── b4_cnn1d.yaml
│   │   ├── b5_lstm.yaml
│   │   └── shortcut.yaml
│   ├── training/
│   │   ├── pretrain.yaml
│   │   ├── finetune.yaml
│   │   └── semisup.yaml
│   ├── split/
│   │   ├── r1_random.yaml
│   │   ├── r2_spatial.yaml
│   │   ├── r3_temporal.yaml
│   │   ├── r4_spatiotemporal.yaml
│   │   └── r5_hardtransfer.yaml
│   ├── ablation/                  # one yaml per ablation A1..A11
│   └── experiment/                # composed experiment definitions
│
├── src/pact/
│   ├── __init__.py
│   ├── core/                      # M01
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── constants.py
│   │   ├── logging.py
│   │   ├── paths.py
│   │   ├── seeds.py
│   │   ├── types.py
│   │   ├── exceptions.py
│   │   ├── caching.py
│   │   └── manifest.py
│   ├── groundtruth/               # M02
│   │   ├── __init__.py
│   │   ├── collect.py
│   │   ├── extract.py
│   │   ├── severity.py
│   │   ├── boundaries.py
│   │   ├── geocode.py
│   │   ├── crosscheck.py
│   │   ├── corrections.py        # T-127: dated, source-evidenced record corrections
│   │   ├── negatives.py
│   │   └── bags.py
│   ├── acquisition/               # M03
│   │   ├── __init__.py
│   │   ├── stac.py
│   │   ├── inventory.py
│   │   ├── download.py
│   │   ├── revisit.py
│   │   └── gee.py                 # amendment 2026-09-05 (T-112): PROVISIONAL GEE S1/S2 fetch, Gate G3 pilot only (ADR-0003 amendment); sunsets at G3 re-eval
│   ├── preprocess_sar/            # M04
│   │   ├── __init__.py
│   │   ├── chain.py
│   │   ├── calibrate.py
│   │   ├── dem.py                 # amendment 2026-08-18 (T-026): DEM acquisition + void fill
│   │   ├── terrain.py
│   │   ├── speckle.py
│   │   └── angle_norm.py
│   ├── preprocess_optical/        # M05
│   │   ├── __init__.py
│   │   ├── chain.py
│   │   ├── masking.py
│   │   ├── indices.py
│   │   └── composites.py
│   ├── meteo/                     # M06
│   │   ├── __init__.py
│   │   ├── ingest.py
│   │   ├── gdd.py
│   │   └── conducive.py
│   ├── parcels/                   # M07
│   │   ├── __init__.py
│   │   ├── labels.py           # amendment 2026-08-21 (T-038): wheat-mask training-label assembly
│   │   ├── cropmask.py
│   │   ├── segment.py
│   │   └── geometry_qc.py
│   ├── featurestore/              # M08
│   │   ├── __init__.py
│   │   ├── zonal.py
│   │   ├── schema.py
│   │   ├── writer.py
│   │   ├── reader.py
│   │   └── validate.py
│   ├── phenology/                 # M09
│   │   ├── __init__.py
│   │   ├── curvefit.py
│   │   ├── sowing.py
│   │   ├── thermaltime.py
│   │   └── fallback.py
│   ├── references/                # M10
│   │   ├── __init__.py
│   │   ├── neighbours.py
│   │   ├── peer.py
│   │   └── selfref.py
│   ├── datasets/                  # M11
│   │   ├── __init__.py
│   │   ├── bagset.py
│   │   ├── tokenize.py
│   │   ├── augment.py
│   │   └── collate.py
│   ├── splits/                    # M12
│   │   ├── __init__.py
│   │   ├── regimes.py
│   │   ├── blocks.py
│   │   ├── leakage.py
│   │   ├── normalize.py        # amendment 2026-09-07 (T-115): per-fold feature-normalization stats (ADR-0018 control 6)
│   │   └── build.py            # amendment 2026-09-08 (T-118, closes OBS-032): split-build orchestrator (06_build_splits.py's logic)
│   ├── models/                    # M13
│   │   ├── __init__.py
│   │   ├── pact/
│   │   │   ├── __init__.py
│   │   │   ├── embedding.py
│   │   │   ├── attention.py
│   │   │   ├── encoder.py
│   │   │   ├── mil.py
│   │   │   ├── heads.py
│   │   │   └── model.py
│   │   ├── benchmark_b6.py
│   │   ├── baselines.py
│   │   ├── shortcut.py
│   │   └── registry.py
│   ├── training/                  # M14
│   │   ├── __init__.py
│   │   ├── pretrain.py
│   │   ├── finetune.py
│   │   ├── semisup.py
│   │   ├── losses.py
│   │   ├── masking.py
│   │   └── schedulers.py
│   ├── evaluation/                # M15
│   │   ├── __init__.py
│   │   ├── metrics.py
│   │   ├── calibration.py
│   │   ├── statistics.py
│   │   └── aggregate.py
│   ├── experiments/               # M16
│   │   ├── __init__.py
│   │   ├── runner.py
│   │   ├── matrix.py
│   │   ├── ablation.py
│   │   ├── audit.py
│   │   └── decimation.py
│   ├── inference/                 # M17
│   │   ├── __init__.py
│   │   ├── predict.py
│   │   ├── uncertainty.py
│   │   └── riskmap.py
│   └── reporting/                 # M18
│       ├── __init__.py
│       ├── tables.py
│       ├── figures.py
│       └── export.py
│
├── scripts/                       # thin CLI entry points only — no logic
│   ├── 01_build_groundtruth.py
│   ├── 02_acquire.py
│   ├── 03_preprocess.py
│   ├── 04_build_parcels.py
│   ├── 05_build_featurestore.py
│   ├── 06_build_splits.py
│   ├── 07_pretrain.py
│   ├── 08_run_experiment.py
│   ├── 09_run_ablations.py
│   ├── 10_run_audit.py
│   ├── 11_make_riskmaps.py
│   ├── 12_make_report.py
│   └── reproduce_all.sh
│
├── tests/
│   ├── conftest.py
│   ├── fixtures/
│   │   ├── generate.py
│   │   └── *.parquet / *.tif / *.geojson
│   ├── unit/                      # mirrors src/pact/ structure
│   ├── contract/                  # data contract validation
│   ├── test_leakage.py            # cross-cutting, mandatory
│   └── test_reproducibility.py
│
├── notebooks/                     # exploration only; never imported by src
│   └── README.md                  # states the rule above
│
├── data/                          # gitignored
│   ├── raw/
│   ├── interim/
│   ├── processed/
│   ├── featurestore/
│   └── quarantine/
│
├── outputs/                       # gitignored
│   ├── runs/
│   ├── figures/
│   ├── tables/
│   └── riskmaps/
│
├── scratch/                       # gitignored; must be empty at commit time
│
└── graphify-out/                  # graphify codebase map (external tool)
    └── graph.json                 # tracked — structured knowledge graph of src/;
                                   # everything else here gitignored (per-run cost/
                                   # manifest, cache, dated snapshots, html/report)
```

**`graphify-out/graph.json`** is a machine-generated structural index of the
codebase, produced by the `graphify` tool. It is committed so agents and
teammates can orient from the map instead of re-reading files (token cost). It
is not hand-edited and is not a source of truth — `docs/` and `src/` are.
Regenerate with `graphify` when the code has moved on; stale is acceptable
between regens.

## 5. Module map

| ID | Package | Responsibility | Fold-aware? | Phase |
|---|---|---|---|---|
| M01 | `core` | Config, paths, logging, seeds, types, caching, manifests | n/a | P0 |
| M02 | `groundtruth` | Newsletter extraction, severity normalization, geocoding, negatives, bag construction | No | P1 |
| M03 | `acquisition` | STAC search, scene inventory, download, revisit statistics | No | P2 |
| M04 | `preprocess_sar` | S1 calibration → terrain flattening → speckle → angle normalization | No | P2 |
| M05 | `preprocess_optical` | S2 masking, indices, composites | No | P2 |
| M06 | `meteo` | ERA5-Land ingest, GDD, conducive-hours | No | P2 |
| M07 | `parcels` | Wheat mask, segmentation, geometry QC | **Yes** (mask classifier) | P2 |
| M08 | `featurestore` | Zonal statistics, schema, Parquet store, validation | No | P3 |
| M09 | `phenology` | Curve fit, sowing/heading estimation, thermal-time re-index, fallbacks | **Yes** | P3 |
| M10 | `references` | Peer neighbourhoods, peer/self residuals | **Yes** | P3 |
| M11 | `datasets` | Bag assembly, tokenization, augmentation, collation | **Yes** | P4 |
| M12 | `splits` | Split regime generation, blocking, leakage checks | n/a (defines folds) | P4 |
| M13 | `models` | PACT, B6 benchmark, baselines, shortcut models | **Yes** | P5, P7 |
| M14 | `training` | Pretrain / finetune / semisup loops, losses, masking | **Yes** | P6, P7 |
| M15 | `evaluation` | Metrics, calibration, statistics, aggregation | **Yes** | P5 |
| M16 | `experiments` | Runner, ablation matrix, audit suite, decimation | **Yes** | P8 |
| M17 | `inference` | Prediction, uncertainty, risk map rendering | **Yes** | P9 |
| M18 | `reporting` | Tables, figures, manuscript export | n/a | P9 |

## 6. Dependency rules

- `core` imports nothing from other modules.
- Fold-agnostic modules (M02–M08) **must not import** `splits`, `datasets`, `training`, `experiments`.
- `models` must not import `training` (models are pure `nn.Module`s; loops live in `training`).
- `evaluation` must not import `models` (it operates on prediction arrays, not model objects).
- `scripts/` contains **no logic** — argument parsing, config loading, and a call into `src/pact/`. If a script grows a function, that function belongs in a module.
- `notebooks/` is never imported by `src/`.
- Import direction is strictly downward through the module map. A cycle is a design error.

Enforced by `tests/unit/test_import_rules.py`.

## 7. Execution model

- **Stage caching:** every stage writes a manifest with the hash of its inputs, config, and code version. A stage re-runs only if its manifest is stale. See ADR-0026 and `core/manifest.py`.
- **Parallelism:** scene-level parallelism via a process pool for preprocessing; `joblib` for parcel-level zonal statistics. No distributed framework.
- **Failure policy:** a failing scene is quarantined to `data/quarantine/` with a reason code and the pipeline continues; a failing *stage* aborts. See ADR-0028.
- **Determinism:** all seeds from config, propagated to Python, NumPy, and Torch; `torch.use_deterministic_algorithms(True)` where it does not force an unacceptable slowdown, recorded either way.

## 8. Storage layout

```
data/
├── raw/{sentinel1,sentinel2,meteo,dem,groundtruth}/
│   └── groundtruth/worldcereal/    # amendment 2026-08-21 (T-038): downloaded public crop-map source data
├── interim/{sar_processed,optical_processed,cropmask}/
├── processed/{parcels,meteo_daily}/
│   └── parcels/wheat_mask_labels/  # amendment 2026-08-21 (T-038): C-15 WheatMaskLabel, per-season
├── featurestore/
│   └── parcel_obs/state=<S>/district=<D>/season=<Y>/part-*.parquet
└── quarantine/<stage>/<reason_code>/
```

Feature store is **Hive-partitioned Parquet** by state / district / season — the natural partitioning for fold-blocked reads. See ADR-0014.

## 9. What this architecture deliberately does not have

| Absent | Why |
|---|---|
| Workflow orchestrator (Airflow/Prefect/Dagster) | Ten sequential stages run by one person. Manifest-based caching is sufficient and far less to maintain. |
| Database | Parquet + GeoPackage cover every access pattern here. |
| Container/serving layer | Not a deliverable. |
| Abstract base classes for "future sensors" | Speculative generality. Two sensors, both known. Add abstraction when a third arrives. |
| A plugin system for models | A registry dict in `models/registry.py` is enough. |
| Async I/O | Downloads are process-parallel; async adds complexity for no measured gain. |
