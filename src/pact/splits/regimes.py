"""Split-regime generation — M12, T-053, ADR-0018.

Five regimes, deterministic from `cfg.seed` (42). `make_splits` is the only
entry point; each regime builder returns per-fold `(train, test)` bag-id
lists, `make_splits` carves a validation set from each train fold and wraps
the result in `Fold` (C-07).

Leakage controls enforced *here* (ADR-0018): no `group_id` split across
train / val / test (control 2); no parcel in more than one of the three
(control 1); R4 test folds share no district **and** no season with train;
R5 train / test district sets are fully disjoint. The remaining controls
(peer neighbourhoods, per-fold refits, pseudo-labels) are the `assert_*`
guards in `leakage.py` (T-055) and `tests/test_leakage.py` (T-056).

The regime builders lean on scikit-learn's grouped splitters (already a
dependency, T-039) where one fits; R4 and R5 have no stock splitter and are
built here.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from omegaconf import DictConfig
from sklearn.model_selection import GroupKFold, LeaveOneGroupOut, StratifiedGroupKFold

from pact.core.config import config_hash
from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.core.types import SplitRegime
from pact.splits.blocks import group_overlapping_windows

if TYPE_CHECKING:
    from pact.core.paths import Paths

_STAGE = "splits"
_LOGGER = get_logger(__name__)


@dataclass(frozen=True)
class Fold:
    """One train / val / test partition of the bag set — the C-07 `Fold` shape.

    `train_parcel_ids` is carried so `references` (M10) and `parcels` (M07)
    can enforce the train mask without re-deriving it. `group_assignment`
    maps every bag in the fold to its `group_id`, so a downstream check can
    confirm no group was split. `created_at` is wall-clock provenance and is
    the only non-deterministic field — fold *content* (assignments, hashes)
    is fully determined by the bags and `seed`.
    """

    regime: str
    fold_id: int
    seed: int
    train_bag_ids: list[str]
    val_bag_ids: list[str]
    test_bag_ids: list[str]
    train_districts: list[str]
    test_districts: list[str]
    train_seasons: list[int]
    test_seasons: list[int]
    train_parcel_ids: list[str]
    group_assignment: dict[str, str]
    created_at: str
    config_hash: str
    data_hash: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Fold:
        return cls(**d)


# --- helpers -------------------------------------------------------------


def _frame_hash(df: pd.DataFrame, key: str = "bag_id") -> str:
    """12-char content hash of a frame, independent of row order.

    Sorted by `key` first, so two frames with the same rows in a different
    order hash identically (matches `core.manifest.hash_dataset`'s
    order-independence and its 12-char prefix convention). `key` defaults to
    `bag_id`; `normalize.fit_normalizer` passes `obs_id` for the C-05 slice.
    """
    # astype(str) first: `parcel_ids` is a list column (unhashable) and
    # timestamps/None need a stable text form. Column order fixed too.
    ordered = df.sort_values(key).reset_index(drop=True)
    text = ordered[sorted(ordered.columns)].astype(str)
    row_hashes = pd.util.hash_pandas_object(text, index=False)
    return hashlib.sha256(np.asarray(row_hashes).tobytes()).hexdigest()[:12]


def _drop_excluded(bags: pd.DataFrame, cfg: DictConfig) -> pd.DataFrame:
    """Remove `cfg.splits.exclude_district_seasons` rows before any split.

    A district-season excluded at Gate G3 (fallback rate > 40%, `03-PHASES.md`)
    must not appear in any fold — not as train, not as test, not as a peer.
    The drop is logged with counts (R7 — never silent).
    """
    excluded = cfg.splits.get("exclude_district_seasons") or []
    if not excluded:
        return bags
    mask = pd.Series(False, index=bags.index)
    for district, season in excluded:
        hit = (bags["district"] == district) & (bags["season"] == int(season))
        if hit.any():
            _LOGGER.info(
                "splits: excluding %d bag(s) for %s/%s (G3 fallback-rate exclusion)",
                int(hit.sum()),
                district,
                season,
            )
        mask |= hit
    return bags.loc[~mask].reset_index(drop=True)


def _carve_val(
    train_ids: list[str], group_of: dict[str, str], frac: float, rng: np.random.Generator
) -> tuple[list[str], list[str]]:
    """Split `train_ids` into (train, val), holding out whole groups.

    Groups are shuffled with `rng`, then added to the val set until it holds
    at least `frac` of the bags. Splitting a group would break ADR-0018
    control 2, so val is always a union of complete groups.
    """
    if frac <= 0 or len(train_ids) < 2:
        return train_ids, []
    groups: dict[str, list[str]] = {}
    for bid in train_ids:
        groups.setdefault(group_of[bid], []).append(bid)
    order = list(groups)
    rng.shuffle(order)
    target = max(1, round(frac * len(train_ids)))
    val: list[str] = []
    for gid in order:
        if len(val) >= target:
            break
        val.extend(groups[gid])
    val_set = set(val)
    return [b for b in train_ids if b not in val_set], sorted(val_set)


def _r1_random(bags: pd.DataFrame, n_folds: int, seed: int) -> list[tuple[list[str], list[str]]]:
    """Stratified (on `is_positive`) grouped K-fold — leakage demo only."""
    skf = StratifiedGroupKFold(n_splits=n_folds, shuffle=True, random_state=seed)
    bid = bags["bag_id"].to_numpy()
    out = []
    for tr, te in skf.split(bid, bags["is_positive"].to_numpy(), bags["group_id"].to_numpy()):
        out.append((bid[tr].tolist(), bid[te].tolist()))
    return out


def _r2_spatial(bags: pd.DataFrame, n_folds: int) -> list[tuple[list[str], list[str]]]:
    """Group K-fold by district — spatial generalization."""
    n_districts = bags["district"].nunique()
    if n_districts < 2:
        raise PactError(
            f"r2_spatial needs >=2 districts, got {n_districts}.",
            stage=_STAGE,
            reason_code="too_few_districts",
        )
    gkf = GroupKFold(n_splits=min(n_folds, n_districts))
    bid = bags["bag_id"].to_numpy()
    return [
        (bid[tr].tolist(), bid[te].tolist())
        for tr, te in gkf.split(bid, groups=bags["district"].to_numpy())
    ]


def _r3_temporal(bags: pd.DataFrame) -> list[tuple[list[str], list[str]]]:
    """Leave-one-season-out — temporal generalization (one fold per season)."""
    n_seasons = bags["season"].nunique()
    if n_seasons < 2:
        raise PactError(
            f"r3_temporal needs >=2 seasons, got {n_seasons}.",
            stage=_STAGE,
            reason_code="too_few_seasons",
        )
    logo = LeaveOneGroupOut()
    bid = bags["bag_id"].to_numpy()
    return [
        (bid[tr].tolist(), bid[te].tolist())
        for tr, te in logo.split(bid, groups=bags["season"].to_numpy())
    ]


def _bin_round_robin(values: list, k: int, rng: np.random.Generator) -> list[list]:
    """Shuffle `values` with `rng`, deal them round-robin into `k` bins."""
    v = list(values)
    rng.shuffle(v)
    bins: list[list] = [[] for _ in range(k)]
    for i, item in enumerate(v):
        bins[i % k].append(item)
    return bins


def _r4_spatiotemporal(
    bags: pd.DataFrame, n_folds: int, rng: np.random.Generator
) -> list[tuple[list[str], list[str]]]:
    """Unseen district x unseen season — the headline regime.

    Districts and seasons are each dealt into `k` bins. Fold k tests on
    (district-bin k) x (season-bin k); trains on everything in *neither*
    bin. Bags that fall in exactly one held-out axis (held-out district but
    seen season, or vice versa) are dropped from that fold — keeping them in
    train would leak the held-out district or season.
    """
    districts = sorted(bags["district"].unique())
    seasons = sorted(bags["season"].unique())
    if len(districts) < 2 or len(seasons) < 2:
        raise PactError(
            f"r4_spatiotemporal needs >=2 districts and >=2 seasons, "
            f"got {len(districts)}/{len(seasons)}.",
            stage=_STAGE,
            reason_code="too_few_district_seasons",
        )
    k = min(n_folds, len(districts), len(seasons))
    dbins = _bin_round_robin(districts, k, rng)
    sbins = _bin_round_robin(seasons, k, rng)
    bid = bags["bag_id"].to_numpy()
    d = bags["district"].to_numpy()
    s = bags["season"].to_numpy()
    out = []
    for kd, ks in zip(dbins, sbins, strict=True):
        kd_set, ks_set = set(kd), set(ks)
        in_d, in_s = np.isin(d, list(kd_set)), np.isin(s, list(ks_set))
        test = in_d & in_s
        train = ~in_d & ~in_s
        dropped = int((~test & ~train).sum())
        if dropped:
            _LOGGER.info("r4 fold: dropped %d bag(s) straddling one held-out axis", dropped)
        out.append((bid[train].tolist(), bid[test].tolist()))
    return out


def _r5_hardtransfer(bags: pd.DataFrame, cfg: DictConfig) -> list[tuple[list[str], list[str]]]:
    """Train on plains, test on hills / brown-rust belt (fixed region split).

    `cfg.splits.r5_train_regions` / `r5_test_regions` are district-name
    lists; they must be non-empty and disjoint. This is one deployment-
    difficulty split, not a K-way partition — R5 returns a **single fold**
    and the ≥5-seed protocol (Q14) supplies the repetition, not 5 identical
    geographic splits.
    """
    train_regions = list(cfg.splits.get("r5_train_regions") or [])
    test_regions = list(cfg.splits.get("r5_test_regions") or [])
    overlap = set(train_regions) & set(test_regions)
    if not train_regions or not test_regions or overlap:
        raise PactError(
            f"r5_hardtransfer needs non-empty, disjoint r5_train_regions / "
            f"r5_test_regions (overlap={sorted(overlap)}).",
            stage=_STAGE,
            reason_code="bad_r5_regions",
        )
    train = bags.loc[bags["district"].isin(train_regions), "bag_id"].tolist()
    test = bags.loc[bags["district"].isin(test_regions), "bag_id"].tolist()
    if not train or not test:
        raise PactError(
            "r5_hardtransfer: no bags on one side of the region split "
            f"(train={len(train)}, test={len(test)}).",
            stage=_STAGE,
            reason_code="empty_r5_side",
        )
    return [(train, test)]


def _build_fold(
    regime: SplitRegime,
    fold_id: int,
    seed: int,
    train_ids: list[str],
    val_ids: list[str],
    test_ids: list[str],
    bags: pd.DataFrame,
    cfg: DictConfig,
    data_hash: str,
) -> Fold:
    """Assemble a `Fold`, asserting the ADR-0018 within-regime invariants."""
    by_id = bags.set_index("bag_id")
    tr, va, te = set(train_ids), set(val_ids), set(test_ids)
    if tr & va or tr & te or va & te:
        raise PactError(
            f"{regime} fold {fold_id}: train/val/test bag sets overlap.",
            stage=_STAGE,
            reason_code="bag_set_overlap",
        )

    def _parcels(ids: list[str]) -> set[str]:
        out: set[str] = set()
        for pids in by_id.loc[ids, "parcel_ids"] if ids else []:
            out.update(pids)
        return out

    p_tr, p_va, p_te = _parcels(train_ids), _parcels(val_ids), _parcels(test_ids)
    if p_tr & p_va or p_tr & p_te or p_va & p_te:
        raise PactError(
            f"{regime} fold {fold_id}: a parcel appears in more than one of train/val/test.",
            stage=_STAGE,
            reason_code="parcel_in_two_splits",
        )

    group_of = by_id["group_id"].to_dict()
    for name, a, b in (("train-test", tr, te), ("train-val", tr, va), ("val-test", va, te)):
        shared = {group_of[i] for i in a} & {group_of[i] for i in b}
        if shared:
            raise PactError(
                f"{regime} fold {fold_id}: group(s) {sorted(shared)} span the {name} boundary.",
                stage=_STAGE,
                reason_code="group_split_across_folds",
            )

    tr_d = sorted(by_id.loc[train_ids, "district"].unique()) if train_ids else []
    te_d = sorted(by_id.loc[test_ids, "district"].unique()) if test_ids else []
    tr_s = sorted(int(x) for x in by_id.loc[train_ids, "season"].unique()) if train_ids else []
    te_s = sorted(int(x) for x in by_id.loc[test_ids, "season"].unique()) if test_ids else []
    if regime == SplitRegime.R4 and (set(tr_d) & set(te_d) or set(tr_s) & set(te_s)):
        raise PactError(
            f"R4 fold {fold_id}: train/test share a district or season "
            f"(d={set(tr_d) & set(te_d)}, s={set(tr_s) & set(te_s)}).",
            stage=_STAGE,
            reason_code="r4_shared_district_or_season",
        )
    if regime == SplitRegime.R5 and set(tr_d) & set(te_d):
        raise PactError(
            f"R5 fold {fold_id}: train/test district sets overlap ({set(tr_d) & set(te_d)}).",
            stage=_STAGE,
            reason_code="r5_region_overlap",
        )

    fold_bag_ids = train_ids + val_ids + test_ids
    return Fold(
        regime=str(regime),
        fold_id=fold_id,
        seed=seed,
        train_bag_ids=sorted(train_ids),
        val_bag_ids=sorted(val_ids),
        test_bag_ids=sorted(test_ids),
        train_districts=tr_d,
        test_districts=te_d,
        train_seasons=tr_s,
        test_seasons=te_s,
        train_parcel_ids=sorted(p_tr),
        group_assignment={i: group_of[i] for i in sorted(fold_bag_ids)},
        created_at=datetime.now(UTC).isoformat(),
        config_hash=config_hash(cfg),
        data_hash=data_hash,
    )


# --- public entry point ------------------------------------------------


def make_splits(bags: pd.DataFrame, regime: SplitRegime, cfg: DictConfig) -> list[Fold]:
    """Build the folds for one split regime (ADR-0018).

    Args:
        bags: C-02 `Bag` frame. Must carry `bag_id`, `district`, `season`,
            `is_positive`, `group_id`, `parcel_ids`.
        regime: Which of the five regimes (`core.types.SplitRegime`).
        cfg: Composed config. Reads `cfg.seed` and the `cfg.splits` block
            (`n_folds`, `val_fraction`, `exclude_district_seasons`,
            `r5_train_regions`, `r5_test_regions`).

    Returns:
        A list of `Fold`s. Deterministic given `bags` and `cfg.seed` (except
        each `Fold.created_at` timestamp). Empty list if no bags remain
        after the district-season exclusion.

    Raises:
        PactError: the regime cannot form a valid fold on this data (too few
            districts/seasons, bad R5 regions) or an ADR-0018 invariant is
            violated while assembling a fold.
    """
    regime = SplitRegime(regime)
    seed = int(cfg.seed)
    n_folds = int(cfg.splits.get("n_folds", 5))
    val_fraction = float(cfg.splits.get("val_fraction", 0.15))

    bags = _drop_excluded(bags, cfg)
    if bags.empty:
        _LOGGER.warning("splits: no bags left after exclusions — no folds for %s", regime)
        return []
    # canonical row order so folds depend on bag *content*, never on the
    # order rows happened to land in the parquet.
    bags = bags.sort_values("bag_id").reset_index(drop=True)
    if bags["bag_id"].duplicated().any():
        raise PactError(
            "make_splits: duplicate bag_id in the input frame.",
            stage=_STAGE,
            reason_code="duplicate_bag_id",
        )

    data_hash = _frame_hash(bags)
    # ADR-0018 control 2: consolidate `group_id` so overlapping windows of
    # one parcel-season share a group even across records (T-054). No-op
    # when nothing overlaps. Done after `data_hash` so the hash still keys
    # the raw bag content, not the derived grouping.
    bags["group_id"] = group_overlapping_windows(bags).reindex(bags["bag_id"]).to_numpy()
    group_of: dict[str, str] = {
        str(b): str(g) for b, g in zip(bags["bag_id"], bags["group_id"], strict=True)
    }

    if regime == SplitRegime.R1:
        raw = _r1_random(bags, n_folds, seed)
    elif regime == SplitRegime.R2:
        raw = _r2_spatial(bags, n_folds)
    elif regime == SplitRegime.R3:
        raw = _r3_temporal(bags)
    elif regime == SplitRegime.R4:
        raw = _r4_spatiotemporal(bags, n_folds, np.random.default_rng(seed))
    else:  # R5
        raw = _r5_hardtransfer(bags, cfg)

    folds: list[Fold] = []
    for train_ids, test_ids in raw:
        if not train_ids or not test_ids:
            # R4 can produce a fold whose train or test side is empty once
            # the straddling bags are dropped — a degenerate fold, not a
            # usable one. Skip it (logged), never emit a fold nothing can
            # train or score on.
            _LOGGER.info(
                "splits: %s — skipping degenerate fold (train=%d, test=%d bags)",
                regime,
                len(train_ids),
                len(test_ids),
            )
            continue
        k = len(folds)
        # per-fold val RNG: seed + fold index, so folds get different val sets
        # but the whole set is reproducible from `seed`.
        train_only, val_ids = _carve_val(
            train_ids, group_of, val_fraction, np.random.default_rng(seed + k)
        )
        folds.append(
            _build_fold(regime, k, seed, train_only, val_ids, test_ids, bags, cfg, data_hash)
        )
    _LOGGER.info("splits: %s — %d fold(s) from %d bags", regime, len(folds), len(bags))
    return folds


def write_folds(folds: list[Fold], paths: Paths) -> list:
    """Write each fold to `data/processed/splits/{regime}/fold_{k}.json` (C-07).

    Returns the list of paths written. The target directory is created;
    stale `fold_*.json` from a previous run of the same regime are removed
    first so a shrunk fold set can't leave orphans behind.
    """
    if not folds:
        return []
    regime_dir = paths.processed / "splits" / folds[0].regime
    regime_dir.mkdir(parents=True, exist_ok=True)
    for stale in regime_dir.glob("fold_*.json"):
        stale.unlink()
    written = []
    for fold in folds:
        p = regime_dir / f"fold_{fold.fold_id}.json"
        p.write_text(json.dumps(fold.to_dict(), indent=2, sort_keys=True))
        written.append(p)
    return written


def load_folds(regime: SplitRegime, paths: Paths) -> list[Fold]:
    """Load every `fold_*.json` for a regime, ordered by `fold_id`."""
    regime_dir = paths.processed / "splits" / str(SplitRegime(regime))
    files = sorted(regime_dir.glob("fold_*.json"), key=lambda p: int(p.stem.split("_")[1]))
    return [Fold.from_dict(json.loads(p.read_text())) for p in files]
