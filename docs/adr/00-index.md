# ADR Index

Architecture Decision Records. Each records a decision, its context, the alternatives rejected, and the consequences accepted.

**These decisions are already made.** Claude Code does not need to re-derive or re-litigate them. If a task references an ADR, read it rather than inferring the decision from code. If implementation reveals an ADR is wrong, that is a new ADR superseding the old one — never a silent edit.

ADRs are grouped into four files. Each ADR has a stable anchor; grep by ID.

| ID | Title | File |
|---|---|---|
| ADR-0001 | Python 3.11 with uv for dependency management | `01-engineering.md` |
| ADR-0002 | Src-layout package with strict module dependency direction | `01-engineering.md` |
| ADR-0014 | Hive-partitioned Parquet feature store | `01-engineering.md` |
| ADR-0022 | Hydra for configuration, MLflow for experiment tracking | `01-engineering.md` |
| ADR-0023 | Reproducibility via provenance records and explicit seeding | `01-engineering.md` |
| ADR-0024 | Testing strategy: synthetic fixtures, no network in tests | `01-engineering.md` |
| ADR-0026 | Manifest-based stage caching instead of a workflow orchestrator | `01-engineering.md` |
| ADR-0028 | Fail loud, quarantine records, never impute silently | `01-engineering.md` |
| ADR-0003 | Copernicus Data Space STAC as the primary data source, not GEE (amended 2026-09-05, T-112: GEE exception for the Gate G3 provisional pilot; 2nd amendment 2026-09-08, T-119: exception extended to the fallback-B slice-1 build + a masking-only GEE seasonal composite) | `02-data.md` |
| ADR-0004 | SAR chain with terrain flattening and no pixel-level speckle filter | `02-data.md` |
| ADR-0005 | Parcel-season as the analysis unit; 0.2 ha minimum | `02-data.md` |
| ADR-0006 | Per-fold supervised wheat masking from Sentinel-2 phenology (amended 2026-09-04, T-108/109/110: WorldCereal labels for Ambala/Sirsa; amended 2026-09-11, T-119: mask rule under a held-out R2/R4 district — pooled train-district classifier) | `02-data.md` |
| ADR-0007 | Thermal time (GDD since sowing) as the temporal axis | `02-data.md` |
| ADR-0010 | Five-level ordinal severity scale from ICAR-IIWBR vocabulary | `02-data.md` |
| ADR-0012 | Matched negative sampling; absence of report is not absence of disease | `02-data.md` |
| ADR-0013 | Peer and self reference normalization with healthy-quantile reference | `02-data.md` |
| ADR-0025 | Phenology fallback ladder, and the fusion-vs-SAR-only config flag (amended 2026-09-06, T-114: sowing-date plausibility gate; amended 2026-09-11, T-119: district-modal rung is train-pool-restricted per fold, with a same-season fallback for a held-out cell) | `02-data.md` |
| ADR-0008 | No gap-filling: availability masking and continuous-time attention | `03-model.md` |
| ADR-0009 | Multiple-instance learning over survey-unit bags | `03-model.md` |
| ADR-0011 | Rank-consistent ordinal (CORN) head over binary classification | `03-model.md` |
| ADR-0015 | ViT-small scale (d=192, 8 blocks, ~7.5M params) | `03-model.md` |
| ADR-0016 | Token-level early fusion rather than late fusion of branch embeddings | `03-model.md` |
| ADR-0017 | Structured cross-modal MAE pretraining | `03-model.md` |
| ADR-0018 | Five split regimes with seven enforced leakage controls | `04-experiment.md` |
| ADR-0019 | Benchmark re-implementation, built first, tuned equally | `04-experiment.md` |
| ADR-0020 | Balanced accuracy primary; bare accuracy never a headline | `04-experiment.md` |
| ADR-0021 | Pre-registration, block-level paired bootstrap, mandatory MDE reporting | `04-experiment.md` |
| ADR-0027 | Shortcut audit gates the headline result | `04-experiment.md` |
| ADR-0029 | Primary claim reframed to label efficiency (Gate G1 fallback B) | `04-experiment.md` |
| ADR-0031 | Primary claim escalated to ablation-primary (Gate G1 fallback C) — *superseded by ADR-0032* | `04-experiment.md` |
| ADR-0032 | Fallback B re-instated (lighter: R2/R3 headline, {100,50,25}% fractions) after the T-116 corpus recovery; supersedes ADR-0031 | `04-experiment.md` |

## Template for new ADRs

```markdown
## ADR-00XX — <Title>

**Status:** Accepted | Superseded by ADR-00YY
**Date:** YYYY-MM-DD
**Affects:** M0X, M0Y

**Context.** What forces this decision. What breaks if it's made wrong.

**Decision.** What we do. Specific enough to implement without further questions.

**Alternatives rejected.**
- *Alternative A* — why not.
- *Alternative B* — why not.

**Consequences.** What this costs us. What it makes harder. What it makes impossible.

**Verification.** How a test proves this decision is actually in force.
```

## Proposing a new ADR

If a task requires a decision no ADR covers:
1. Write the ADR using the template, in the appropriate grouped file.
2. Add it to this index.
3. Note it in `PROGRESS.md` under the task.
4. Implement.

Do not implement first and document after — the point of an ADR is that the reasoning is written down before the code makes the reasoning invisible.
