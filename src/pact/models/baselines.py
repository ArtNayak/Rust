"""B1 (NDVI) / B2 (REDSI) index-threshold baselines — M13, T-065, ADR-0020/0021.

The "naive floor" and "published-index floor" of `06-EXPERIMENT-PROTOCOL.md`
Table (B1/B2): a single scalar-index threshold, fit per fold on **train
bags only** (leakage control), predicting `label_binary` (moderate+ rust,
`severity >= 3`, C-02).

A bag's index value is the median of the raw C-05 `ndvi`/`redsi` column
(surface-reflectance-derived, un-normalized — a "threshold" baseline is
meaningless in normalized-feature space) across every optical observation,
of every parcel in the bag, that falls inside the bag's `[tau_start,
tau_end]` GDD window. No gap-filling or compositing (ADR-0008) — only real
in-window rows are used, and a bag with none raises rather than being
silently scored on missing data (R7, `CLAUDE.md`).

`evaluate_index_baseline` emits `pact.evaluation.aggregate.Result`s directly
so its output plugs straight into T-064's `aggregate_seeds`/
`pool_paired_decisions`. B1/B2 are deterministic given `(bags, obs, fold)`
— there is no stochastic component to seed — so the required >=5 seed rows
(Q14, ADR-0021) carry identical metrics and `aggregate_seeds` reports a real
`sd=0`, not a fabricated spread.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from pact.core.exceptions import MissingDataError, PactError
from pact.evaluation.aggregate import Result
from pact.evaluation.metrics import balanced_accuracy
from pact.splits.blocks import spatial_blocks

if TYPE_CHECKING:
    from pact.splits.regimes import Fold

_STAGE = "models.baselines"
DEFAULT_SEEDS: tuple[int, ...] = (1, 2, 3, 4, 5)


@dataclass(frozen=True)
class IndexThresholdClassifier:
    """A fitted B1/B2 threshold rule.

    `below_is_positive=True` means `value < threshold` predicts
    `label_binary=True` (e.g. low NDVI = stressed); `False` means
    `value >= threshold` does (e.g. high REDSI = rust-elevated).
    """

    index_col: str
    threshold: float
    below_is_positive: bool


def bag_index_values(bags: pd.DataFrame, obs: pd.DataFrame, index_col: str) -> pd.Series:
    """Median raw `index_col` across every in-window optical obs of every bag.

    Args:
        bags: C-02 `Bag` rows, indexed by `bag_id`, carrying `parcel_ids`,
            `tau_start`, `tau_end`.
        obs: C-05 `ParcelObservation` rows (any districts/seasons covering
            `bags`'s parcels; `modality == 'opt'` rows are used).
        index_col: `"ndvi"` or `"redsi"` (any C-05 optical index column).

    Returns:
        `pd.Series` indexed by `bag_id`, name `index_col`, float.

    Raises:
        MissingDataError: a bag has no optical observation, from any of its
            parcels, inside `[tau_start, tau_end]` (`reason_code=
            "no_observations_in_window"`) — never silently skipped or
            imputed (R7).
    """
    opt = obs[obs["modality"] == "opt"]
    values: dict[str, float] = {}
    for bag_id, row in bags.iterrows():
        parcel_ids = set(row["parcel_ids"])
        window = opt[
            opt["parcel_id"].isin(parcel_ids)
            & opt["tau_gdd"].between(row["tau_start"], row["tau_end"])
        ]
        if window.empty:
            raise MissingDataError(
                f"bag_index_values: bag {bag_id!r} has no optical observation in "
                f"[{row['tau_start']}, {row['tau_end']}] GDD across its {len(parcel_ids)} "
                "parcel(s).",
                stage=_STAGE,
                record_id=str(bag_id),
                reason_code="no_observations_in_window",
            )
        values[str(bag_id)] = float(np.median(np.asarray(window[index_col], dtype=float)))
    return pd.Series(values, name=index_col)


def fit_index_threshold(
    bags: pd.DataFrame, obs: pd.DataFrame, fold: Fold, index_col: str
) -> IndexThresholdClassifier:
    """Fit a threshold + direction on `fold.train_bag_ids` only (leakage control).

    Grid-searches every observed train-bag index value as a candidate
    threshold, in both directions, maximizing train `balanced_accuracy`.

    Args:
        bags: C-02 `Bag` frame indexed by `bag_id` (superset of the fold's
            bags is fine).
        obs: C-05 observations covering the fold's train bags' parcels.
        fold: The C-07 `Fold` to fit on.
        index_col: `"ndvi"` or `"redsi"`.

    Returns:
        The fitted `IndexThresholdClassifier`.

    Raises:
        PactError: `fold.train_bag_ids` has only one `label_binary` class
            present (`reason_code="degenerate_train_labels"`) — a threshold
            cannot be meaningfully fit with no contrast to separate.
    """
    train_bags = bags.loc[fold.train_bag_ids]
    labels = train_bags["label_binary"].astype(bool)
    if labels.nunique() < 2:
        raise PactError(
            f"fit_index_threshold: {fold.regime}/fold_{fold.fold_id} train split has only one "
            "label_binary class -- cannot fit a threshold.",
            stage=_STAGE,
            reason_code="degenerate_train_labels",
        )
    values = bag_index_values(train_bags, obs, index_col)
    y = labels.astype(int).to_numpy()
    candidates = np.unique(values.to_numpy())

    best_score = -np.inf
    best_threshold = float(candidates[0])
    best_below = True
    for below in (True, False):
        for t in candidates:
            pred = (values.to_numpy() < t) if below else (values.to_numpy() >= t)
            score = balanced_accuracy(y, pred.astype(int))
            if score > best_score:
                best_score, best_threshold, best_below = score, float(t), below
    return IndexThresholdClassifier(
        index_col=index_col, threshold=best_threshold, below_is_positive=best_below
    )


def predict_index_threshold(
    clf: IndexThresholdClassifier, bags: pd.DataFrame, obs: pd.DataFrame
) -> pd.Series:
    """Apply a fitted classifier to `bags`. Returns int 0/1, indexed by `bag_id`."""
    values = bag_index_values(bags, obs, clf.index_col)
    pred = (values < clf.threshold) if clf.below_is_positive else (values >= clf.threshold)
    return pred.astype(int).rename("y_pred")


def evaluate_index_baseline(
    model_name: str,
    index_col: str,
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    seeds: Sequence[int] = DEFAULT_SEEDS,
) -> list[Result]:
    """Fit-on-train / predict-on-test B1/B2 across every fold, for every seed.

    Args:
        model_name: e.g. `"b1_ndvi"` / `"b2_redsi"`.
        index_col: `"ndvi"` or `"redsi"`.
        bags: C-02 `Bag` frame, indexed by `bag_id`.
        obs: C-05 observations covering every bag's parcels.
        folds: One regime's `Fold`s (or several regimes' — each `Fold`
            carries its own `regime`).
        seeds: Bookkeeping seeds (Q14 default: `DEFAULT_SEEDS`, 5). B1/B2
            have no stochastic component; every seed of a given fold
            produces identical predictions and metrics by construction.

    Returns:
        One `Result` per `(fold, seed)`, ready for `aggregate_seeds`/
        `pool_paired_decisions`.
    """
    block_id = spatial_blocks(bags.reset_index())
    results: list[Result] = []
    for fold in folds:
        clf = fit_index_threshold(bags, obs, fold, index_col)
        test_bags = bags.loc[fold.test_bag_ids]
        y_true = test_bags["label_binary"].astype(int)
        y_pred = predict_index_threshold(clf, test_bags, obs)
        predictions = pd.DataFrame(
            {
                "bag_id": test_bags.index.astype(str),
                "y_true": y_true.to_numpy(),
                "y_pred": y_pred.reindex(test_bags.index).to_numpy(),
                "block_id": block_id.loc[test_bags.index].to_numpy(),
            }
        )
        bal_acc = balanced_accuracy(y_true.to_numpy(), predictions["y_pred"].to_numpy())
        for seed in seeds:
            results.append(
                Result(
                    model=model_name,
                    regime=fold.regime,
                    fold_id=fold.fold_id,
                    seed=seed,
                    metrics={"balanced_accuracy": bal_acc},
                    predictions=predictions,
                )
            )
    return results
