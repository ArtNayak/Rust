"""M07 wheat-mask + parcel runner (thin CLI — 01-ARCHITECTURE.md §6).

Consumes the per-district-season composites `scripts/03_preprocess.py` writes and
the C-15 wheat-mask labels, then drives the existing M07 entry points:
`fit_wheat_classifier` → `predict_wheat_mask` → `mask_accuracy_report`
→ `segment_parcels` → `erode_edges` → `filter_geometry` → `qc_report`,
and finally re-runs T-020 `build_bags` against the real parcel set.

Filed under T-107 (Gate G2 fallback b). Every artifact is **provisional**.

PROVISIONAL SPLIT (P4 doesn't exist yet — T-053/T-054). Leave-one-district-out
2-fold: fold 0 = Ambala, fold 1 = Sirsa. Per district-season composite:
  * accuracy (criterion 7) uses a classifier trained on the *other* district's
    labels for the same season — a real cross-district generalization number,
    marked provisional, not the protocol's spatio-temporal CV.
  * the mask that seeds the parcel set (criterion 8) uses a classifier trained
    on that district-season's own train split (`split != "holdout"`).

Stages: `mask` (fit + predict + accuracy), `segment` (mask → parcels → QC),
`bags` (T-020 re-run). `--stage all` (default) runs all three.

Usage:
    uv run python scripts/04_build_parcels.py --region pilot_ph --stage all
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd

from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.groundtruth.bags import build_bags, label_budget_report
from pact.groundtruth.corrections import apply_bag_exclusions, load_corrections
from pact.parcels.cropmask import fit_wheat_classifier, mask_accuracy_report, predict_wheat_mask
from pact.parcels.geometry_qc import erode_edges, filter_geometry, qc_report
from pact.parcels.segment import segment_parcels

_LOGGER = get_logger(__name__)
_CORRECTIONS_YAML = (
    Path(__file__).resolve().parent.parent / "configs/data/groundtruth_corrections.yaml"
)
_STAGES = ("mask", "segment", "bags")
_SENTINEL_FOLD = -1  # not a real fold id — used when nothing should be fold-excluded


def _composite(cfg, district: str, season: int) -> Path:
    return get_paths(cfg).interim / "composites" / f"{district}_{season}.tif"


def _labels(cfg, season: int) -> gpd.GeoDataFrame:
    """C-15 labels for `season`, filtered to the region's districts, LODO fold tagged."""
    store = get_paths(cfg).processed / "parcels" / "wheat_mask_labels" / f"season={season}"
    g = gpd.read_parquet(store / "labels.parquet")
    districts = list(cfg.region.districts)
    g = g[g["district"].isin(districts)].copy()
    g["fold"] = g["district"].map({d: i for i, d in enumerate(districts)}).astype(int)
    return g


def _out_dir(cfg) -> Path:
    d = get_paths(cfg).processed / "parcels"
    d.mkdir(parents=True, exist_ok=True)
    return d


def stage_mask(cfg) -> None:
    districts = list(cfg.region.districts)
    accuracy: dict[str, dict] = {}
    for season in cfg.region.seasons:
        labels = _labels(cfg, int(season))
        for district in districts:
            comp = _composite(cfg, district, int(season))
            if not comp.exists():
                _LOGGER.warning("mask: no composite for %s/%s — skipping", district, season)
                continue
            # (a) LODO: train on every OTHER district (the same classifier
            #     stage_segment seeds parcels with — ADR-0006 3rd amendment),
            #     score `district`'s holdout. The provisional cross-district
            #     floor (criterion 7).
            d_idx = districts.index(district)
            train_comps = {
                (d, int(season)): _composite(cfg, d, int(season))
                for d in districts
                if d != district and _composite(cfg, d, int(season)).exists()
            }
            own = labels[labels["district"] == district]
            if train_comps:
                clf_lodo = fit_wheat_classifier(train_comps, labels, d_idx, cfg)
                lodo = mask_accuracy_report(clf_lodo, comp, own)["overall"]
                lodo_n_train = clf_lodo.n_train
                other = ", ".join(sorted(d for (d, _s) in train_comps))
            else:
                _LOGGER.warning("mask: no LODO partner composite for %s/%s", district, season)
                lodo = {"balanced_accuracy": None, "note": "no LODO partner composite"}
                lodo_n_train = 0
                other = "(none)"
            # (b) within-district: train on this district-season's own train
            #     split, score its own holdout — what the mask achieves when
            #     the classifier is trained appropriately (not the protocol's
            #     spatial-block CV either, but a fairer floor than LODO).
            clf_self = fit_wheat_classifier(comp, own, _SENTINEL_FOLD, cfg)
            within = mask_accuracy_report(clf_self, comp, own)["overall"]
            accuracy[f"{district}/{season}"] = {
                "lodo_provisional": {
                    "split": f"trained on {other}, scored {district} holdout",
                    "n_train": lodo_n_train,
                    **lodo,
                },
                "within_district": {
                    "split": f"trained on {district}/{season} train split, scored its holdout",
                    "n_train": clf_self.n_train,
                    **within,
                },
            }
            _LOGGER.info(
                "mask: %s/%s  LODO bal_acc=%.3f  within-district bal_acc=%.3f",
                district,
                season,
                lodo["balanced_accuracy"] or float("nan"),
                within["balanced_accuracy"] or float("nan"),
            )
    out = _out_dir(cfg) / f"{cfg.region.name}_mask_accuracy.json"
    out.write_text(json.dumps({"provisional": True, "per_district_season": accuracy}, indent=2))
    _LOGGER.info("mask: accuracy report -> %s", out)


def stage_segment(cfg) -> None:
    frames: list[gpd.GeoDataFrame] = []
    qc: dict[str, dict] = {}
    ckpt_dir = _out_dir(cfg) / f"{cfg.region.name}_segment_ckpt"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    for season in cfg.region.seasons:
        labels = _labels(cfg, int(season))
        for district in cfg.region.districts:
            # Per district-season checkpoint — this stage is ~10 min/district
            # over multi-GB composites and the environment restarts sessions;
            # a crash on district N must not throw away districts 1..N-1.
            ckpt = ckpt_dir / f"{district}_{season}.parquet"
            if ckpt.exists():
                _LOGGER.info("segment: %s/%s cached, skipping", district, season)
                parcels = gpd.read_parquet(ckpt)
                frames.append(parcels)
                qc[f"{district}/{season}"] = qc_report(parcels)
                continue
            comp = _composite(cfg, district, int(season))
            if not comp.exists():
                _LOGGER.warning("segment: no composite for %s/%s — skipping", district, season)
                continue
            # Mask that seeds the parcel set: leave-one-district-out — trained
            # on every OTHER district's labels+composite (ADR-0006 3rd
            # amendment, T-120), so under R2/R4 a held-out district's parcels
            # are segmented by a provably train-only classifier. `_labels`
            # tags `fold` = district index; passing this district's index
            # drops its own labels, `_sample_by_cell` routes the rest.
            d_idx = list(cfg.region.districts).index(district)
            train_comps = {
                (d, int(season)): _composite(cfg, d, int(season))
                for d in cfg.region.districts
                if d != district and _composite(cfg, d, int(season)).exists()
            }
            if train_comps:
                clf = fit_wheat_classifier(train_comps, labels, d_idx, cfg)
            else:
                _LOGGER.warning(
                    "segment: %s/%s has no LODO partner composite — within-district mask",
                    district,
                    season,
                )
                clf = fit_wheat_classifier(
                    comp, labels[labels["district"] == district], _SENTINEL_FOLD, cfg
                )
            mask = predict_wheat_mask(clf, comp)
            parcels = segment_parcels(mask, comp, cfg)
            # Diagnostic (T-122, real hit: Pune/2021's post-segmentation step
            # ran for 25+ min on a 127k-parcel district with no log output in
            # between -- total vertex count + per-step timing pins down
            # whether real field-boundary complexity (not polygon *count*) is
            # the driver, before deciding whether a further fix is warranted.
            n_vertices = int(sum(len(g.exterior.coords) for g in parcels.geometry if g is not None))
            _LOGGER.info(
                "segment: %s/%s pre-filter parcels=%d total_vertices=%d (%.1f/parcel)",
                district,
                season,
                len(parcels),
                n_vertices,
                n_vertices / len(parcels) if len(parcels) else 0.0,
            )
            t_erode = time.perf_counter()
            eroded = erode_edges(parcels, px=int(cfg.parcels.erosion_px))
            t_filter = time.perf_counter()
            parcels = filter_geometry(eroded, cfg)
            t_done = time.perf_counter()
            _LOGGER.info(
                "segment: %s/%s erode_edges=%.1fs filter_geometry=%.1fs",
                district,
                season,
                t_filter - t_erode,
                t_done - t_filter,
            )
            parcels["district"] = district
            parcels["season"] = int(season)
            parcels["mask_fold_id"] = int(clf.fold_id)
            parcels.to_parquet(ckpt)
            frames.append(parcels)
            qc[f"{district}/{season}"] = qc_report(parcels)
            _LOGGER.info(
                "segment: %s/%s wheat_px=%d parcels=%d",
                district,
                season,
                int((mask == 1).sum()),
                len(parcels),
            )
    allp = pd.concat(frames, ignore_index=True)
    allp = gpd.GeoDataFrame(allp, geometry="geometry", crs=frames[0].crs)
    out = _out_dir(cfg)
    allp.to_parquet(out / f"{cfg.region.name}_parcels.parquet")
    total = {
        "n_parcels": int(len(allp)),
        "area_ha_total": float(allp["area_ha"].sum()),
        "by_district_season": qc,
    }
    (out / f"{cfg.region.name}_qc_report.json").write_text(json.dumps(total, indent=2, default=str))
    _LOGGER.info("segment: %d parcel(s) -> %s/%s_parcels.parquet", len(allp), out, cfg.region.name)


def stage_bags(cfg) -> None:
    out = _out_dir(cfg)
    parcels = gpd.read_parquet(out / f"{cfg.region.name}_parcels.parquet")
    rec_path = get_paths(cfg).interim / "groundtruth" / "records_geocoded.parquet"
    if not rec_path.exists():
        _LOGGER.warning("bags: no %s — skipping T-020 re-run (records artifact absent)", rec_path)
        return
    records = gpd.read_parquet(rec_path)
    bags = build_bags(records, parcels, cfg)
    # T-127: bags that cannot be evaluated (recorded reason) leave the bag table
    # for `{region}_bags_excluded.parquet` -- never silently dropped.
    bags, excluded = apply_bag_exclusions(
        bags, load_corrections(_CORRECTIONS_YAML)["bag_exclusions"], str(cfg.region.name)
    )
    if len(excluded):
        excluded.to_parquet(out / f"{cfg.region.name}_bags_excluded.parquet")
        _LOGGER.warning("bags: %d bag(s) excluded (see *_bags_excluded.parquet)", len(excluded))
    bags.to_parquet(out / f"{cfg.region.name}_bags.parquet")
    report = label_budget_report(bags)
    (out / f"{cfg.region.name}_label_budget.json").write_text(
        json.dumps(report, indent=2, default=str)
    )
    _LOGGER.info("bags: %d bag(s) -> %s", len(bags), out / f"{cfg.region.name}_bags.parquet")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--region", default="pilot_ph")
    ap.add_argument("--stage", choices=(*_STAGES, "all"), default="all")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    cfg = load_config(overrides=[f"region={args.region}", "features=optical"])

    for stage in _STAGES if args.stage == "all" else (args.stage,):
        _LOGGER.info("=== stage: %s ===", stage)
        {"mask": stage_mask, "segment": stage_segment, "bags": stage_bags}[stage](cfg)


if __name__ == "__main__":
    main()
