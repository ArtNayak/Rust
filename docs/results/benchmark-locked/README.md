# benchmark-locked — T-070 / Gate G5 (2026-10-08, PASS WITH CAVEAT)

The locked benchmark: B1–B6 and the SC1–SC4 shortcut probes on the 24-bag Karnataka corpus, 18 folds, 5 seeds. The git tag `benchmark-locked` points at the commit that added this directory. Read `PROGRESS.md` ("T-070 … G5 evaluation") and `docs/06-EXPERIMENT-PROTOCOL.md` §12 (2026-10-08 rows) for what this does and does not establish.

| Path | What |
|---|---|
| `MANIFEST.json` | corpus/fold/bag hashes, B6 parameter count + search + jitter settings, run environment, sha256 of every file here |
| `predictions/*.jsonl` | one JSON row per (model, regime, fold, seed): `metrics` + per-bag `predictions` (`bag_id, y_true, y_pred, block_id`). `b6.jsonl` is the A40 run; `b1`–`b5` local CPU; `sc1_sc4_b3ref.jsonl`, `sc2_sc3.jsonl` the shortcut probes (+ a B3 reference) |
| `tables/pooled_all_models.csv` | pooled balanced accuracy per model × regime, bag-bootstrap 95% CI, seed-wise mean ± sd, per-fold mean |
| `tables/paired_tests.csv` | every model vs the SC3 floor, B6 vs B3: balanced-accuracy difference, block-bootstrap CI (4 district blocks, indicative only), McNemar p |
| `tables/mde.csv` | minimum detectable effect for the actual test sizes |
| `tables/negative_balance_report.json` | relaxed-negative covariate balance (reporting-date SMD 1.67, flagged) |
| `tables/contingency_bags.csv` | per-bag label × district/season/orbit/observation-count table |
| `provenance/` | the exact runner and statistics scripts and the B6 run log (scratch scripts, copied as-is) |

**Pooling rule** (protocol §5, 2026-10-06): per (model, regime) the first seed's predictions of each fold are pooled; seed spread is reported separately.

**Not reproducible from this directory alone:** the feature store and fold JSONs live in the gitignored `data/` (hashes in `MANIFEST.json`); the runners read them from there.

**Known gap:** B6's per-fold winning hyperparameters were not persisted by the runner (OBS-044).
