"""Spatial blocking and window grouping — M12, T-054, ADR-0018.

Two fold-construction helpers:

* `spatial_blocks` — the block label every bag belongs to, for the
  block-level paired bootstrap (ADR-0021 / C-12 `block_id`). Bag-level
  resampling inflates significance under spatial autocorrelation, so the
  bootstrap resamples *blocks* and has no bag-level fallback.

* `group_overlapping_windows` — ADR-0018 control 2. Two bags that share
  any `parcel_id` are the *same* parcels observed more than once; they must
  never land on opposite sides of a train / val / test boundary (the
  fold-aware normalizer / peer neighbourhood / mask refit would all see a
  held-out parcel). `build_bags` (M02) seeds a `group_id` per record; this
  consolidates it further across records whose parcel sets intersect —
  matching exactly what `leakage.assert_no_parcel_overlap` enforces
  downstream. M02 is fold-agnostic and must not import `splits`
  (`01-ARCHITECTURE.md` §6), so the consolidation runs here, inside
  `make_splits`, not in `build_bags`.

  (Earlier this also required the two bags' `[tau_start, tau_end]` windows
  to overlap. That let district-level bags for different rust reports in
  the same district-season — identical parcel sets, disjoint time windows —
  fall into different folds, which `assert_no_parcel_overlap` then rejected,
  making every regime un-buildable. A shared parcel is leakage regardless
  of window, so the window condition is gone. T-119.)
"""

from __future__ import annotations

from collections import defaultdict

import pandas as pd
from scipy.cluster.hierarchy import DisjointSet

from pact.core.exceptions import PactError

_STAGE = "splits"
_VALID_LEVELS = ("district", "state")


def spatial_blocks(bags: pd.DataFrame, level: str = "district") -> pd.Series:
    """Block label for every bag — the C-12 `block_id` (ADR-0021).

    Args:
        bags: C-02 `Bag` frame; must carry `bag_id`, `state`, and (for
            ``level="district"``) `district`.
        level: ``"district"`` (default) → ``"{state}:{district}"``, or
            ``"state"`` → ``"{state}"``. The `state` prefix keeps
            same-named districts in different states apart.

    Returns:
        `pd.Series` indexed by `bag_id`, name ``"block_id"``.

    Raises:
        PactError: `level` is not one of ``{"district", "state"}``.
    """
    if level not in _VALID_LEVELS:
        raise PactError(
            f"spatial_blocks: level must be one of {_VALID_LEVELS}, got {level!r}.",
            stage=_STAGE,
            reason_code="bad_block_level",
        )
    if level == "state":
        labels = bags["state"].astype(str)
    else:
        labels = bags["state"].astype(str) + ":" + bags["district"].astype(str)
    return pd.Series(labels.to_numpy(), index=bags["bag_id"].to_numpy(), name="block_id")


def group_overlapping_windows(bags: pd.DataFrame) -> pd.Series:
    """Consolidate `group_id` so bags sharing any parcel share a group.

    Starts from the `group_id` `build_bags` already wrote (bags of one
    record stay together), then unions any two bags that share at least one
    `parcel_id`. The label of a merged component is the lexicographically
    smallest `group_id` among its members — so when nothing intersects,
    every label is returned unchanged.

    Args:
        bags: C-02 `Bag` frame; must carry `bag_id`, `group_id`, `parcel_ids`.

    Returns:
        `pd.Series` indexed by `bag_id`, name ``"group_id"``.
    """
    ordered = bags.sort_values("bag_id").reset_index(drop=True)
    bag_ids = ordered["bag_id"].tolist()
    ds: DisjointSet = DisjointSet(bag_ids)

    # union bags that build_bags already grouped (same record → same group_id)
    first_of_group: dict[object, str] = {}
    for bid, gid in zip(bag_ids, ordered["group_id"], strict=True):
        if gid in first_of_group:
            ds.merge(first_of_group[gid], bid)
        else:
            first_of_group[gid] = bid

    # union any two bags that share a parcel_id — parcel-indexed so we only
    # touch bags that actually intersect, not the full O(n^2). A shared
    # parcel across a fold boundary is leakage no matter the time window
    # (assert_no_parcel_overlap), so there is no window condition here.
    by_parcel: dict[str, list[int]] = defaultdict(list)
    for i, pids in enumerate(ordered["parcel_ids"]):
        for pid in pids:
            by_parcel[pid].append(i)
    for idxs in by_parcel.values():
        for j in idxs[1:]:
            ds.merge(bag_ids[idxs[0]], bag_ids[j])

    group_id_of = dict(zip(bag_ids, ordered["group_id"].astype(str), strict=True))
    label: dict[str, str] = {}
    for subset in ds.subsets():
        merged_label = min(group_id_of[b] for b in subset)
        for b in subset:
            label[b] = merged_label

    return pd.Series(
        [label[b] for b in bags["bag_id"]], index=bags["bag_id"].to_numpy(), name="group_id"
    )
