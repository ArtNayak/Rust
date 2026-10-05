"""Split-regime build orchestration — M12, T-118 (closes OBS-032).

`scripts/06_build_splits.py` is the thin CLI; this module is the sequencing.

**Zero new leakage-sensitive logic.** Every fold-aware statistic is computed
by an already-DONE, already-unit-tested function, called here *in order*:

| step | function | task |
|---|---|---|
| fold definitions | `regimes.make_splits` / `write_folds` | T-053 |
| peer neighbourhoods (train-mask) | `references.neighbours.build_neighbourhoods` | T-050 |
| peer reference / residual | `references.peer.peer_reference` / `peer_residual` | T-051 |
| per-fold normalization stats | `splits.normalize.fit_normalizer` / `write_normalizer` | T-115 |
| leakage audit | `splits.leakage.leakage_audit` | T-055 |

This module fits nothing and computes no statistic inline — it calls,
serialises, and audits.

**Fold-dependent obs columns** land in a per-fold *overlay* parquet (C-17),
keyed by `obs_id`, merged back by `datasets.BagDataset`. Only `peer_resid_*`
is fold-dependent:

* per-parcel phenology double-logistic fits are within-parcel → fold-independent
  by construction (ADR-0018 control 5, first clause) — not in the overlay;
* `self_resid_ndvi` is within-parcel — not in the overlay;
* the wheat-mask refit is `04_build_parcels`'s job (already LODO-refit — control 4).

**ponytail:** the district-modal phenology *fallback*'s train-pool restriction
is deferred. Phenology-fallback-under-district-holdout is genuinely unsolved —
a held-out district under R2/R4 has no train peers to build a district modal
from. Revisit once T-117's real wheat-filtered fallback rate is known.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import TYPE_CHECKING

import geopandas as gpd
import numpy as np
import pandas as pd

from pact.core.exceptions import MissingDataError, PactError
from pact.core.logging import get_logger
from pact.core.types import SplitRegime
from pact.phenology.fallback import district_modal_sowing
from pact.references.neighbours import Neighbourhood, build_neighbourhoods
from pact.references.peer import peer_reference, peer_residual
from pact.splits.leakage import AuditReport, leakage_audit
from pact.splits.normalize import fit_normalizer, write_normalizer
from pact.splits.regimes import Fold, make_splits, write_folds

if TYPE_CHECKING:
    from pathlib import Path

    from omegaconf import DictConfig

    from pact.core.paths import Paths

_STAGE = "splits"
_LOGGER = get_logger(__name__)

# obs source column -> its C-05 peer-residual column, by modality.
_RESID_MAP: dict[str, dict[str, str]] = {
    "opt": {"ndvi": "peer_resid_ndvi", "ndre1": "peer_resid_ndre"},
    "sar": {"gamma0_vv_db": "peer_resid_gamma0_vv_db", "gamma0_vh_db": "peer_resid_gamma0_vh_db"},
}
_OVERLAY_COLS: tuple[str, ...] = tuple(dst for m in _RESID_MAP.values() for dst in m.values())

_C08_COLS: tuple[str, ...] = (
    "parcel_id",
    "fold_id",
    "neighbour_ids",
    "n_neighbours",
    "max_distance_km",
    "insufficient",
)


# --- overlay / neighbourhood serialisation ------------------------------


def _regime_dir(regime: str, paths: Paths) -> Path:
    return paths.processed / "splits" / regime


def write_fold_overlay(overlay: pd.DataFrame, regime: str, fold_id: int, paths: Paths) -> Path:
    """Write the fold's obs overlay (C-17) to `splits/{regime}/fold_{k}/obs_overlay.parquet`."""
    d = _regime_dir(regime, paths) / f"fold_{fold_id}"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "obs_overlay.parquet"
    overlay.to_parquet(p, index=False)
    return p


def load_fold_overlay(regime: str, fold_id: int, paths: Paths) -> pd.DataFrame:
    """Load the C-17 overlay for one (regime, fold)."""
    return pd.read_parquet(_regime_dir(regime, paths) / f"fold_{fold_id}" / "obs_overlay.parquet")


def write_neighbourhoods(
    neigh: dict[str, Neighbourhood], regime: str, fold_id: int, paths: Paths
) -> Path:
    """Serialise `build_neighbourhoods`' dict to the C-08 parquet.

    `build_neighbourhoods` (T-050) returns `{parcel_id -> Neighbourhood}`; C-08
    declares the on-disk shape but no writer existed. This is that writer — a
    straight field dump, no computation.
    """
    d = paths.processed / "references" / regime / f"fold_{fold_id}"
    d.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "parcel_id": pid,
            "fold_id": nb.fold_id,
            "neighbour_ids": list(nb.neighbour_ids),
            "n_neighbours": nb.n_neighbours,
            "max_distance_km": nb.max_distance_km,
            "insufficient": nb.insufficient,
        }
        for pid, nb in neigh.items()
    ]
    p = d / "neighbourhoods.parquet"
    pd.DataFrame(rows, columns=list(_C08_COLS)).to_parquet(p, index=False)
    return p


def merge_fold_overlay(obs: pd.DataFrame, overlay: pd.DataFrame) -> pd.DataFrame:
    """Merge a fold's C-17 overlay into the base feature-store frame.

    The overlay's `peer_resid_*` columns replace the base frame's. The merge
    is **total or it raises** — a base `obs_id` with no overlay row, or a stray
    overlay `obs_id` with no base row, is a build error, never a silent
    pass-through (an unmerged row would carry the wrong, fold-agnostic residual
    into training).

    Raises:
        PactError: `set(obs['obs_id']) != set(overlay['obs_id'])`
            (`reason_code="overlay_obs_mismatch"`).
    """
    base_ids, ov_ids = set(obs["obs_id"]), set(overlay["obs_id"])
    if base_ids != ov_ids:
        missing = sorted(base_ids - ov_ids)[:3]
        stray = sorted(ov_ids - base_ids)[:3]
        raise PactError(
            f"merge_fold_overlay: obs_id sets differ — "
            f"{len(base_ids - ov_ids)} base row(s) with no overlay (e.g. {missing}), "
            f"{len(ov_ids - base_ids)} stray overlay row(s) (e.g. {stray}).",
            stage=_STAGE,
            reason_code="overlay_obs_mismatch",
        )
    ov_cols = [c for c in _OVERLAY_COLS if c in overlay.columns]
    return obs.drop(columns=[c for c in ov_cols if c in obs.columns]).merge(
        overlay[["obs_id", *ov_cols]], on="obs_id", how="left", validate="one_to_one"
    )


# --- per-fold peer residuals (the overlay content) ---------------------


def _capped_bag_parcels(bags: pd.DataFrame, cfg: DictConfig) -> set[str]:
    """Every parcel `BagDataset` can tokenise — each bag's `parcel_ids` run
    through the same instance cap (`bagset._cap_seed` / `max_instances_per_bag`).
    Mirrors `bagset._cap_parcels`; inlined so `build` stays torch-free."""
    import hashlib

    cap = int(cfg.get("datasets", {}).get("max_instances_per_bag", 64))
    seed = int(cfg.get("seed", 0))
    keep: set[str] = set()
    for bag_id, pids in zip(bags["bag_id"], bags["parcel_ids"], strict=True):
        ids = [str(p) for p in list(pids)]
        if len(ids) > cap:
            digest = hashlib.sha256(f"{bag_id}:{seed}".encode()).digest()
            rng = np.random.default_rng(int.from_bytes(digest[:8], "big"))
            ids = list(rng.choice(sorted(ids), size=cap, replace=False))
        keep.update(ids)
    return keep


def _region_groups(cfg: DictConfig) -> dict[str, str] | None:
    """`district -> agroecological group` (ADR-0025 2nd amendment, T-120).

    `cfg.region.district_region_groups` (the full study region), else a
    single-group map from `cfg.region.region_group` (a single-region slice),
    else `None` (fallback is season-only).
    """
    region = cfg.get("region", {})
    explicit = region.get("district_region_groups")
    if explicit:
        return {str(k): str(v) for k, v in dict(explicit).items()}
    grp = region.get("region_group")
    if grp:
        return {str(d): str(grp) for d in region.get("districts", [])}
    return None


def _apply_fold_modal_sowing(
    parcels: gpd.GeoDataFrame, fold: Fold, cfg: DictConfig
) -> gpd.GeoDataFrame:
    """Recompute `sowing_date_est` per fold for every `district_modal`-anchored
    parcel from that fold's train pool only (ADR-0025 2nd amendment, T-120).

    `05` writes a single global modal date (district mode pooled over train +
    val + test). This overrides it per fold: the modal for `(district, season)`
    is the mode of the fold's **train** parcels there; a held-out cell falls
    back to the same-season, same-region train mode; an empty fallback leaves
    the parcel `unanchored` (`NaT`, R7). Direct-fit anchors are untouched.
    """
    out = parcels.copy()
    if "anchor_method" not in out.columns:
        return out  # nothing anchored by the modal rung (synthetic fixtures)
    train = set(fold.train_parcel_ids)
    region_groups = _region_groups(cfg)
    fb = out[out["anchor_method"] == "district_modal"]
    for key, grp in fb.groupby(["district", "season"], sort=False):
        district, season = key
        try:
            modal = district_modal_sowing(
                str(district),
                int(str(season)),
                cfg,
                parcels=out,
                train_parcel_ids=train,
                region_groups=region_groups,
            )
        except MissingDataError:
            out.loc[grp.index, "sowing_date_est"] = pd.NaT
            out.loc[grp.index, "anchor_method"] = "unanchored"
            _LOGGER.info(
                "fold %s/%d: %d parcel(s) in %s/%s left unanchored — no train modal",
                fold.regime,
                fold.fold_id,
                len(grp),
                district,
                season,
            )
            continue
        out.loc[grp.index, "sowing_date_est"] = pd.Timestamp(modal)
    return out


def _fold_overlay(
    obs: pd.DataFrame,
    parcels: gpd.GeoDataFrame,
    fold: Fold,
    cfg: DictConfig,
    query_parcels: set[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, Neighbourhood]]:
    """`(overlay, neighbourhoods)` for one fold.

    `overlay`: one row per `obs` row — `obs_id` + the 4 `peer_resid_*` columns,
    computed against **this fold's** train-restricted peer neighbourhoods.
    Pure sequencing: `build_neighbourhoods` (train mask) → `peer_reference` →
    `peer_residual`, exactly as `05_build_featurestore._references_stage` does
    for the single-fold pilot, but with the real per-fold train mask.

    `query_parcels` (the capped bag parcels — everything `BagDataset` will
    actually read a residual for) narrows the `peer_reference` compute to
    those; every other `obs_id` stays `NaN` in the overlay, which it always
    was going to be after the merge. The neighbour pool is unchanged.

    The district-modal sowing anchor is recomputed per fold from train
    parcels only (`_apply_fold_modal_sowing`, ADR-0025 2nd amendment) before
    the neighbourhood build — `05`'s global modal pooled train + test.
    """
    pcl = _apply_fold_modal_sowing(parcels.reset_index(drop=True), fold, cfg)
    train = set(fold.train_parcel_ids)
    train_mask = pcl["parcel_id"].isin(train).to_numpy()
    sowing = pd.to_datetime(pcl.set_index("parcel_id")["sowing_date_est"], errors="coerce")
    neigh = build_neighbourhoods(pcl, sowing, fold_id=fold.fold_id, train_mask=train_mask)

    overlay = obs[["obs_id"]].copy()
    for col in _OVERLAY_COLS:
        overlay[col] = np.nan
    for modality, cols in _RESID_MAP.items():
        m = (obs["modality"] == modality).to_numpy()
        if not m.any():
            continue
        sub = obs.loc[m, ["parcel_id", "tau_gdd", *cols.keys()]].copy()
        ref = peer_reference(sub, neigh, query_parcels=query_parcels)
        resid = peer_residual(sub, ref, list(cols))
        for src, dst in cols.items():
            overlay.loc[m, dst] = resid[src].to_numpy()
    return overlay, neigh


# --- the orchestrator ------------------------------------------------


def build_all_splits(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    parcels: gpd.GeoDataFrame,
    cfg: DictConfig,
    paths: Paths,
    regimes: list[SplitRegime] | None = None,
) -> dict[str, list[AuditReport]]:
    """Build every split regime end to end and audit each fold.

    `obs` must be exactly the feature-store slice `BagDataset` will later
    receive — `merge_fold_overlay` requires an exact `obs_id` match.

    Writes, per regime:

    * `splits/{regime}/fold_{k}.json`                 — C-07
    * `splits/{regime}/fold_{k}/normalizer.json`      — C-16
    * `splits/{regime}/fold_{k}/obs_overlay.parquet`  — C-17
    * `references/{regime}/fold_{k}/neighbourhoods.parquet` — C-08
    * `splits/{regime}/leakage_audit.json`            — list[AuditReport]

    Returns:
        `{regime -> [AuditReport, ...]}`. A regime `make_splits` cannot form
        folds for (too few districts / seasons) maps to an empty list.
    """
    wanted = list(regimes) if regimes is not None else list(SplitRegime)
    query_parcels = _capped_bag_parcels(bags, cfg)
    out: dict[str, list[AuditReport]] = {}
    for raw_regime in wanted:
        regime = SplitRegime(raw_regime)
        try:
            folds = make_splits(bags, regime, cfg)
        except PactError as exc:
            # A regime this data can't form (R5 with no hills districts yet;
            # R2/R4 with too few districts) — recorded, not fatal to the rest.
            _LOGGER.warning("build_splits: %s not buildable — %s", regime, exc)
            out[str(regime)] = []
            continue
        if not folds:
            _LOGGER.warning("build_splits: %s produced no folds", regime)
            out[str(regime)] = []
            continue
        write_folds(folds, paths)

        reports: list[AuditReport] = []
        for fold in folds:
            write_normalizer(fit_normalizer(obs, fold, cfg, bags), paths)
            overlay, neigh = _fold_overlay(obs, parcels, fold, cfg, query_parcels)
            write_fold_overlay(overlay, str(regime), fold.fold_id, paths)
            write_neighbourhoods(neigh, str(regime), fold.fold_id, paths)
            report = leakage_audit(fold, {"folds": folds, "bags": bags, "neighbourhoods": neigh})
            reports.append(report)
            _LOGGER.info(
                "build_splits: %s fold %d — audit %s",
                regime,
                fold.fold_id,
                "PASS" if report.passed else "FAIL",
            )

        (_regime_dir(str(regime), paths) / "leakage_audit.json").write_text(
            json.dumps([asdict(r) for r in reports], indent=2, sort_keys=True)
        )
        out[str(regime)] = reports
    return out
