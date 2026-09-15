"""Seed aggregation and cross-fold pooling — M15, T-064, ADR-0021.

`Result` is the minimal in-memory record this module needs: `model`,
`regime`, `fold_id`, `seed`, a `metrics` dict, and the fold's test-set
`predictions` (C-12 `bag_id`/`y_true`/`y_pred`/`block_id`). M14 (`training`)
and M16 (`experiments`) — the modules that will eventually persist a full
C-11 `RunResult` with provenance and a `predictions_path` — don't exist yet
(T-069+/T-088+), so there is no canonical `RunResult` Python type to import.
`Result` covers exactly what `aggregate_seeds`/`pool_paired_decisions` need
today; a fuller persisted type is M16's job when it exists, not built here
ahead of a consumer.

`aggregate_seeds` operates per `(model, regime, fold_id)` — ADR-0021 item 4:
"≥5 [seeds] per model x regime x fold" — and raises below 5 distinct seeds,
so a single-seed number can never reach a headline table. `pool_paired_
decisions` concatenates one model/regime's per-fold test predictions into a
single frame for a "powered" pooled McNemar (ADR-0021 item 3: "McNemar on
pooled paired decisions across folds ... for power") — it raises if two
folds share a bag_id, since folds are supposed to partition their regime's
test bags and a duplicate would double-count that bag's decision.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from pact.core.exceptions import PactError

_STAGE = "evaluation.aggregate"
_MIN_SEEDS = 5


@dataclass(frozen=True)
class Result:
    """One `(model, regime, fold_id, seed)` evaluation record.

    Args:
        model: Registry name, e.g. `"b1_ndvi"`.
        regime: Split regime, e.g. `"r2_spatial"`.
        fold_id: Which fold of `regime`.
        seed: Run seed.
        metrics: `{metric_name: value}` — keys should be in `METRIC_REGISTRY`.
        predictions: This fold's test-set predictions. Must carry `bag_id`
            (PK), `y_true`, `y_pred`, `block_id` (C-12) columns.
    """

    model: str
    regime: str
    fold_id: int
    seed: int
    metrics: dict[str, float]
    predictions: pd.DataFrame


def aggregate_seeds(results: list[Result]) -> pd.DataFrame:
    """Mean +/- sd of every metric, across seeds, per `(model, regime, fold_id)`.

    Args:
        results: One `Result` per `(model, regime, fold_id, seed)` run.

    Returns:
        One row per `(model, regime, fold_id)` with `n_seeds` and, for every
        metric key present, `{metric}_mean` / `{metric}_sd` columns.

    Raises:
        PactError: `results` is empty (`reason_code="empty_results"`); a
            `(model, regime, fold_id)` group has fewer than 5 distinct seeds
            (`reason_code="too_few_seeds"` — ADR-0021: "`aggregate_seeds`
            raises below 5 seeds"); or two `Result`s in the same group carry
            different metric key sets (`reason_code="inconsistent_metrics"`
            — can't average metrics that don't match).
    """
    if not results:
        raise PactError(
            "aggregate_seeds: results must be non-empty", stage=_STAGE, reason_code="empty_results"
        )

    groups: dict[tuple[str, str, int], list[Result]] = {}
    for r in results:
        groups.setdefault((r.model, r.regime, r.fold_id), []).append(r)

    rows: list[dict[str, object]] = []
    for (model, regime, fold_id), group in groups.items():
        seeds = {r.seed for r in group}
        if len(seeds) < _MIN_SEEDS:
            raise PactError(
                f"aggregate_seeds: {model}/{regime}/fold_{fold_id} has {len(seeds)} distinct "
                f"seed(s), need >= {_MIN_SEEDS} (ADR-0021).",
                stage=_STAGE,
                reason_code="too_few_seeds",
            )
        metric_keys = set(group[0].metrics)
        if any(set(r.metrics) != metric_keys for r in group):
            raise PactError(
                f"aggregate_seeds: {model}/{regime}/fold_{fold_id} has inconsistent metric "
                "keys across seeds.",
                stage=_STAGE,
                reason_code="inconsistent_metrics",
            )
        row: dict[str, object] = {
            "model": model,
            "regime": regime,
            "fold_id": fold_id,
            "n_seeds": len(seeds),
        }
        for key in sorted(metric_keys):
            values = pd.Series([r.metrics[key] for r in group], dtype=float)
            row[f"{key}_mean"] = float(values.mean())
            row[f"{key}_sd"] = float(values.std(ddof=1))
        rows.append(row)
    return pd.DataFrame(rows)


def pool_paired_decisions(results: list[Result]) -> pd.DataFrame:
    """Pool one model/regime's per-fold test predictions into one frame.

    Concatenates `Result.predictions` across every fold of `results` (a
    duplicate `(model, seed)` contributes the same fold predictions more
    than once by construction, so only one `Result` per fold is used —
    `seed` is not part of the pooling key since a deterministic-or-not
    model's *predictions* for a given test bag do not depend on which of
    the required >=5 seed-bookkeeping rows produced them). The result is
    ready for a pooled, more powerful McNemar test (ADR-0021 item 3).

    Args:
        results: `Result`s for one model and one regime, spanning its folds
            (any seed; only the first `Result` seen per `fold_id` is used).

    Returns:
        `pd.DataFrame` indexed by `bag_id` with `y_true`, `y_pred`,
        `block_id`, `fold_id` columns, one row per pooled test bag.

    Raises:
        PactError: `results` is empty (`reason_code="empty_results"`); spans
            more than one `model` or `regime` (`reason_code=
            "mixed_model_or_regime"` — pooling across models/regimes is
            meaningless); or the same `bag_id` appears in two folds
            (`reason_code="duplicate_bag_id"` — folds must partition their
            regime's test bags; a duplicate means they don't).
    """
    if not results:
        raise PactError(
            "pool_paired_decisions: results must be non-empty",
            stage=_STAGE,
            reason_code="empty_results",
        )
    models = {r.model for r in results}
    regimes = {r.regime for r in results}
    if len(models) > 1 or len(regimes) > 1:
        raise PactError(
            f"pool_paired_decisions: expected one model and one regime, got models={models}, "
            f"regimes={regimes}.",
            stage=_STAGE,
            reason_code="mixed_model_or_regime",
        )

    by_fold: dict[int, Result] = {}
    for r in results:
        by_fold.setdefault(r.fold_id, r)

    frames = []
    for fold_id, r in by_fold.items():
        frame = r.predictions.copy()
        frame["fold_id"] = fold_id
        frames.append(frame)
    pooled = pd.concat(frames, ignore_index=True)

    duplicated = pooled["bag_id"][pooled["bag_id"].duplicated()].unique()
    if len(duplicated) > 0:
        raise PactError(
            f"pool_paired_decisions: bag_id(s) {list(duplicated[:5])} appear in more than one "
            "fold's test predictions.",
            stage=_STAGE,
            reason_code="duplicate_bag_id",
        )
    return pooled.set_index("bag_id")
