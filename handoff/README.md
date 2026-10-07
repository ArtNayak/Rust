# Windows artifacts handoff (2026-10-07) — TEMPORARY BRANCH

Paths below mirror the repo root: copy `handoff/data/*` into your `data/` and `handoff/scratch/*` into your `scratch/` (both are gitignored in normal use). Branch is temporary — delete it once copied. Code is on `master` (0979ad6); read `PROGRESS.md` ("PAUSED" note, T-092, T-125, T-126) first.

## What is here (535 MB, 206 files)
| Path | What |
|---|---|
| `data/interim/groundtruth/` | `raw_observations.parquet` (786 rows, raw extract incl. 289 `rust_type=none`), `records_geocoded.parquet` (489 records, 252 `none` — the table behind the "252 / 112 dated Jan 15+" numbers), review CSVs |
| `data/raw/groundtruth/newsletters/` | the 40 newsletter PDFs the extractor reads (needed by `t092_neg_sentences.py`) |
| `data/processed/parcels/` | `slice1_karnataka_bags.parquet` (24 bags), `slice2_maharashtra_bags.parquet` (6), `*_parcels_anchored.parquet`, `*_label_budget.json` (regenerated with `n_is_positive`/`n_label_binary_positive`), qc + mask-accuracy JSON |
| `data/processed/splits/` | real folds R1–R4 (`fold_*.json` + per-fold artifacts + `leakage_audit.json`) |
| `data/processed/references/`, `meteo_daily/` | peer references, ERA5 daily met |
| `data/featurestore/parcel_obs/state=Karnataka` (+ `Maharashtra`) | the C-05 feature store, 711,741 Karnataka rows |
| `scratch/t092_*.py`, `run_karnataka_b6.py` | contingency, SC2/SC3, late-negative audit, source-sentence audit, SC feature check, resumable B6/SC1/SC4 runner |
| `scratch/t092_*.csv`, `t126_block.md` | outputs of the above; the T-126 draft text |
| `scratch/t069_real_results/` | pre-jitter T-069 results (A40, 90 rows) — do NOT overwrite; reruns go in a new dir |
| `scratch/*pre_t125.json` | label_budget.json before the field rename |

## Not included (too big / regenerable)
`slice1_karnataka_parcels.parquet` (3.0 GB), `slice2_maharashtra_parcels.parquet` (435 MB), both `*_segment_ckpt/` (3.4 GB), Sentinel-2/GEE composites, DEM tiles. The bags carry `parcel_ids` and the feature store is keyed by them, so folds/SC/B6 do not need the raw parcel geometries. Re-running `04_build_parcels.py` would need them (and would renumber parcel_ids — don't).

## Gotchas learned (also in PROGRESS.md)
- Windows only: `import torch` must precede pandas/geopandas (WinError 1114). Not an issue on macOS.
- Runner config: code reads `cfg.model.b6_benchmark`; add `+splits.normalize.allow_degenerate_passthrough=true` (provisional GEE region). See `scratch/run_karnataka_b6.py`.
- Set bag index with `set_index("bag_id")` (drop=True) before calling `evaluate_b6`.
- Absolute data root comes from `configs/paths` — point it at wherever you copy `data/`.
- Do not run B6/SC1/SC4 on a Mac with MPS for the full budget (days); PROGRESS.md estimates ~3 h on an A40.
- Scope agreed with the operator: finish everything up to T-069; do NOT touch T-070. The T-126 draft (SC3 floor) and the six open decisions are in PROGRESS.md.
