"""Leakage guards and the fold audit — M12, T-055, ADR-0018.

Four `assert_*` guards, one per documented leak that is checkable from the
fold definitions and their artifacts, plus `leakage_audit` which runs the
applicable guards over one fold and returns an `AuditReport` (Gate G4:
"leakage audit report produced for one full fold of each regime").

Every guard raises `LeakageError` on a violation and returns `None` on a
clean input. ADR-0018: *a guard that never fails is not a guard* — each has
a deliberately violating fixture in `tests/unit/splits/test_leakage.py`
that it must catch. The cross-cutting CI suite over real M07/M10 artifacts
is `tests/test_leakage.py` (T-056), not here.

The guards are an audit-time re-check: `make_splits` already enforces the
within-fold invariants in `_build_fold`. The redundancy is intentional —
the audit must not trust that the builder was run.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd

from pact.core.exceptions import LeakageError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pact.references.neighbours import Neighbourhood
    from pact.splits.regimes import Fold

_STAGE = "splits"


@dataclass(frozen=True)
class AuditReport:
    """Result of `leakage_audit` for a single fold.

    `checks` maps a check name to ``"pass"`` or the `LeakageError` message
    that check raised. `passed` is True iff every run check passed.
    """

    regime: str
    fold_id: int
    passed: bool
    checks: dict[str, str]


# --- helpers -----------------------------------------------------------


def _bag_parcels(bag_ids: list[str], parcels_of: dict[str, list[str]]) -> set[str]:
    out: set[str] = set()
    for bid in bag_ids:
        out.update(parcels_of.get(bid, ()))
    return out


def _pairwise_disjoint(named_sets: list[tuple[str, set]]) -> tuple[str, str, set] | None:
    """First (name_a, name_b, overlap) pair that intersects, or None."""
    for i in range(len(named_sets)):
        name_a, set_a = named_sets[i]
        for j in range(i + 1, len(named_sets)):
            name_b, set_b = named_sets[j]
            overlap = set_a & set_b
            if overlap:
                return name_a, name_b, overlap
    return None


# --- guards ----------------------------------------------------------


def assert_no_parcel_overlap(folds: list[Fold], bags: pd.DataFrame) -> None:
    """No parcel spans train/val/test within a fold, or two folds' test sets.

    Args:
        folds: The folds of one regime.
        bags: C-02 `Bag` frame — needs `bag_id` and `parcel_ids`. A `Fold`
            carries only `train_parcel_ids`, so test/val parcels are
            resolved here from the bag frame.

    Raises:
        LeakageError: a parcel appears in more than one of train/val/test
            in some fold, or in the test set of two different folds.
    """
    parcels_of = dict(zip(bags["bag_id"], bags["parcel_ids"], strict=True))
    test_parcels: list[tuple[str, set]] = []
    for fold in folds:
        tr = _bag_parcels(fold.train_bag_ids, parcels_of)
        va = _bag_parcels(fold.val_bag_ids, parcels_of)
        te = _bag_parcels(fold.test_bag_ids, parcels_of)
        hit = _pairwise_disjoint([("train", tr), ("val", va), ("test", te)])
        if hit is not None:
            a, b, overlap = hit
            raise LeakageError(
                f"{fold.regime} fold {fold.fold_id}: {len(overlap)} parcel(s) in both "
                f"{a} and {b} (e.g. {sorted(overlap)[:3]}).",
                stage=_STAGE,
                reason_code="parcel_in_two_splits",
            )
        test_parcels.append((f"fold_{fold.fold_id}", te))

    hit = _pairwise_disjoint(test_parcels)
    if hit is not None:
        a, b, overlap = hit
        raise LeakageError(
            f"{folds[0].regime}: {len(overlap)} parcel(s) in the test set of both {a} and {b} "
            f"(e.g. {sorted(overlap)[:3]}).",
            stage=_STAGE,
            reason_code="parcel_in_two_folds",
        )


def assert_no_group_split(folds: list[Fold]) -> None:
    """No `group_id` spans train/val/test within a fold, or two folds' test sets.

    Raises:
        LeakageError: `Fold.group_assignment` puts one group on both sides
            of a train/val/test boundary, or a group is tested in two folds.
    """
    test_groups: list[tuple[str, set]] = []
    for fold in folds:
        g = fold.group_assignment
        tr = {g[b] for b in fold.train_bag_ids}
        va = {g[b] for b in fold.val_bag_ids}
        te = {g[b] for b in fold.test_bag_ids}
        hit = _pairwise_disjoint([("train", tr), ("val", va), ("test", te)])
        if hit is not None:
            a, b, overlap = hit
            raise LeakageError(
                f"{fold.regime} fold {fold.fold_id}: group(s) {sorted(overlap)} span the {a}/{b} "
                f"boundary.",
                stage=_STAGE,
                reason_code="group_split_across_folds",
            )
        test_groups.append((f"fold_{fold.fold_id}", te))

    hit = _pairwise_disjoint(test_groups)
    if hit is not None:
        a, b, overlap = hit
        raise LeakageError(
            f"{folds[0].regime}: group(s) {sorted(overlap)} tested in both {a} and {b}.",
            stage=_STAGE,
            reason_code="group_in_two_folds",
        )


def assert_neighbourhoods_within_fold(neigh: Mapping[str, Neighbourhood], fold: Fold) -> None:
    """Every peer neighbour is a train-fold parcel (C-08, LEAKAGE CRITICAL).

    Args:
        neigh: `parcel_id -> Neighbourhood` (M10 `build_neighbourhoods`
            output); only `.neighbour_ids` is read.
        fold: The fold whose `train_parcel_ids` bound the legal peers.

    Raises:
        LeakageError: any `neighbour_ids` entry is outside
            `fold.train_parcel_ids`.
    """
    train = set(fold.train_parcel_ids)
    for parcel_id, nb in neigh.items():
        stray = set(nb.neighbour_ids) - train
        if stray:
            raise LeakageError(
                f"{fold.regime} fold {fold.fold_id}: parcel {parcel_id} has {len(stray)} "
                f"peer neighbour(s) outside the train fold (e.g. {sorted(stray)[:3]}).",
                stage=_STAGE,
                reason_code="neighbourhood_crosses_fold",
            )


def assert_pseudolabels_in_domain(pl: pd.DataFrame, fold: Fold) -> None:
    """Pseudo-labels come only from districts and seasons in the train fold.

    Args:
        pl: `generate_pseudolabels` (M14) output — needs `district` and
            `season` columns.
        fold: The fold whose `train_districts` / `train_seasons` bound the
            legal domain.

    Raises:
        LeakageError: `pl` lacks the required columns, or a row is from a
            district or season not present in the train fold.
    """
    missing = {"district", "season"} - set(pl.columns)
    if missing:
        raise LeakageError(
            f"pseudo-labels frame is missing column(s) {sorted(missing)} — cannot check domain.",
            stage=_STAGE,
            reason_code="pseudolabels_uncheckable",
        )
    stray_d = set(pl["district"]) - set(fold.train_districts)
    stray_s = set(pl["season"]) - set(fold.train_seasons)
    if stray_d or stray_s:
        raise LeakageError(
            f"{fold.regime} fold {fold.fold_id}: pseudo-labels from held-out "
            f"district(s) {sorted(stray_d)} / season(s) {sorted(stray_s)}.",
            stage=_STAGE,
            reason_code="pseudolabels_out_of_domain",
        )


# --- audit -----------------------------------------------------------


def leakage_audit(fold: Fold, artifacts: dict) -> AuditReport:
    """Run every applicable guard over one fold; collect pass/fail.

    Args:
        fold: The fold under audit.
        artifacts: Any of `"folds"` (the sibling folds of the regime, for
            the cross-fold checks), `"bags"` (C-02 frame),
            `"neighbourhoods"` (M10 output for this fold), `"pseudolabels"`
            (M14 output for this fold). A guard whose artifact is absent is
            skipped and not counted.

    Returns:
        `AuditReport` — `passed` is True iff every guard that ran passed.
    """
    folds = artifacts.get("folds", [fold])
    checks: dict[str, str] = {}

    def _run(name: str, fn: Callable[[], None]) -> None:
        try:
            fn()
            checks[name] = "pass"
        except LeakageError as exc:
            checks[name] = str(exc)

    _run("group_split", lambda: assert_no_group_split(folds))
    if "bags" in artifacts:
        _run("parcel_overlap", lambda: assert_no_parcel_overlap(folds, artifacts["bags"]))
    if "neighbourhoods" in artifacts:
        _run(
            "neighbourhoods_within_fold",
            lambda: assert_neighbourhoods_within_fold(artifacts["neighbourhoods"], fold),
        )
    if "pseudolabels" in artifacts:
        _run(
            "pseudolabels_in_domain",
            lambda: assert_pseudolabels_in_domain(artifacts["pseudolabels"], fold),
        )

    return AuditReport(
        regime=fold.regime,
        fold_id=fold.fold_id,
        passed=all(v == "pass" for v in checks.values()),
        checks=checks,
    )
