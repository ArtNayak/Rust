"""B1/B2/B3 baselines — M13, T-065/T-066, ADR-0020/0021.

**B1 (NDVI) / B2 (REDSI), T-065.** The "naive floor" and "published-index
floor" of `06-EXPERIMENT-PROTOCOL.md` Table: a single scalar-index
threshold, fit per fold on **train bags only** (leakage control), predicting
`label_binary` (moderate+ rust, `severity >= 3`, C-02). A bag's index value
is the median of the raw C-05 `ndvi`/`redsi` column (un-normalized — a
"threshold" baseline is meaningless in normalized-feature space) across
every optical observation, of every parcel in the bag, inside its
`[tau_start, tau_end]` GDD window. `evaluate_index_baseline` emits
`pact.evaluation.aggregate.Result`s directly into T-064's `aggregate_seeds`/
`pool_paired_decisions`. B1/B2 are deterministic given `(bags, obs, fold)` —
the required >=5 seed rows (Q14, ADR-0021) carry identical metrics and
`aggregate_seeds` reports a real `sd=0`, not a fabricated spread.

**B3 (XGBoost on temporal aggregates), T-066.** `bag_temporal_aggregate_
features` turns each bag's in-window observations into a fixed-length
feature vector: mean/std/min/max of every C-05 SAR/optical/meteorological
feature column (`DEFAULT_B3_FEATURE_COLS`, 51 raw columns), plus a
per-modality observation count. A column not populated for a given
modality (e.g. `ndvi` on a `sar` row) is already `NaN` in C-05's single-
table schema — verified directly against the real store — so the aggregate
naturally draws only from the rows that carry it; no per-modality filtering
needed, and XGBoost's native missing-value handling covers a genuinely
empty aggregate rather than any code here imputing one (R7). `fit_
b3_xgboost` runs an Optuna TPE hyperparameter search **once per fold**, at
`cfg.seed` (the Q13 default budget: 30 trials, `configs/model/
b3_xgboost.yaml`), scored by `balanced_accuracy` on that fold's own
`val_bag_ids` — not re-searched per evaluation seed. `evaluate_b3_xgboost`
then refits fresh per seed with `random_state=seed`, so (unlike B1/B2) the
>=5 seed rows carry **real** seed-to-seed variance from XGBoost's own
stochastic components (subsample, colsample_bytree, split tie-breaking).

**B4 (1D-CNN) / B5 (LSTM/GRU) on resampled series, T-067.** Unlike B1-B3,
these baselines are pre-registered to resample
(`06-EXPERIMENT-PROTOCOL.md`'s table: "B4 | 1D-CNN **on resampled series**",
"B5 | LSTM/GRU **on resampled series**") — ADR-0008's "no interpolation"
rule names B6 as the one deliberate exception because B6 is the headline
comparison target; the frozen protocol table extends the same allowance to
the standard deep-learning baselines, which architecturally require a
fixed-length regular grid. `resample_bag_series` aggregates a bag's
in-window observations (across parcels and modalities, same collapse as
B1-B3) to one median value per distinct observed `tau_gdd`, then linearly
interpolates (`np.interp` — edge-constant beyond the observed range, i.e.
holds the nearest real value) onto a fixed `_RESAMPLE_GRID_STEP_GDD`-step
grid. `fit_b4_cnn`/`fit_b5_lstm` train a small `nn.Module` (one conv/LSTM
layer + linear head) with a full-batch Adam/BCE loop, `torch.manual_seed
(seed)`, restricted to `fold.train_bag_ids`. `evaluate_b4_cnn`/
`evaluate_b5_lstm` reuse `pact.splits.normalize.fit_normalizer`/
`apply_normalizer` (T-115) for leakage-safe per-fold z-scoring before
resampling — not reimplemented — then fit+predict fresh per seed, so (like
B3, unlike B1/B2) seed variance is the network's own real init/training
stochasticity.

No gap-filling or compositing anywhere in this module for B1-B3 (ADR-0008)
— only real in-window rows are aggregated, and a bag with none raises
rather than being silently scored on missing data (R7, `CLAUDE.md`). B4/B5
are the documented, pre-registered exception described above.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import torch  # isort:skip

# Import order matters on Windows: torch's bundled MKL/OpenMP DLLs and
# pandas's own conflict if pandas loads first -- torch then fails with
# "DLL initialization routine failed" (same class of issue documented in
# `tests/conftest.py`). Importing torch before numpy/pandas/optuna/xgboost
# fixes load order for any process that imports this module directly, not
# just under pytest (where conftest.py's own early `import torch` already
# masks the ordering bug).
import numpy as np
import optuna
import pandas as pd
import xgboost as xgb
from torch import nn

from pact.core.exceptions import MissingDataError, PactError
from pact.core.logging import get_logger
from pact.evaluation.aggregate import Result
from pact.evaluation.metrics import balanced_accuracy
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.blocks import spatial_blocks
from pact.splits.normalize import apply_normalizer, fit_normalizer

if TYPE_CHECKING:
    from omegaconf import DictConfig

    from pact.splits.regimes import Fold

_STAGE = "models.baselines"
_LOGGER = get_logger(__name__)
DEFAULT_SEEDS: tuple[int, ...] = (1, 2, 3, 4, 5)

# C-05's own stated NaN-permitted columns (05-DATA-CONTRACTS.md C-05
# invariants: "NaN permitted only in: tau_gdd ..., residual columns
# (insufficient neighbours), dpsvi [a zero-denominator index], ..."). A bag
# with zero real values for one of these is a documented, contractual
# state, not corruption -- `resample_bag_series` fills it with 0.0 (the
# natural "no signal" value for these zero-centered/degenerate columns)
# rather than raising, since B4/B5 need a numeric tensor. Any other column
# reaching zero real values in-window still raises (real data problem).
NAN_PERMITTED_COLS = frozenset(
    {
        "dpsvi",
        "peer_resid_gamma0_vv_db",
        "peer_resid_gamma0_vh_db",
        "peer_resid_ndvi",
        "peer_resid_ndre",
        "self_resid_ndvi",
    }
)

# C-05's declared SAR(14) + optical(28) + meteorological(9) feature columns
# -- everything except keys/metadata and the explicitly-banned
# `days_since_sowing` ("for inspection only -- never a model input").
# Reuses `featurestore.schema`'s canonical lists (the same source
# `splits.normalize`'s column scope is built on) rather than a second
# hand-copied set (T-067 read-before-extend fix; verified byte-identical
# to the tuples this replaced before switching).
DEFAULT_B3_FEATURE_COLS: tuple[str, ...] = (
    tuple(SAR_FEATURES) + tuple(OPT_FEATURES) + tuple(MET_FEATURES)
)
_B3_MODALITIES = ("sar", "opt", "met")
_B3_INT_PARAMS = {"max_depth", "n_estimators", "min_child_weight"}
_B3_LOG_PARAMS = {"learning_rate"}

# B4/B5's shared resampling grid step (GDD), documented per T-067's DoD
# ("resampling documented"). A module constant, not a config value -- no
# task/ADR asks for it to be tunable, unlike each model's own architecture
# hyperparameters (which do live in configs/model/{b4_cnn1d,b5_lstm}.yaml).
_RESAMPLE_GRID_STEP_GDD = 5.0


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


def _bag_window_obs(obs: pd.DataFrame, row: pd.Series, parcel_ids: set[str]) -> pd.DataFrame:
    """Obs rows belonging to one bag: its own real parcels, plus `met`.

    `met` is stored once per `(district, season)` under a synthetic
    `parcel_id` (C-05: "values repeat per parcel" — one row stands in for
    every real parcel in the district), which never appears in any bag's
    real `parcel_ids` list. Matching on `parcel_id.isin(parcel_ids)` alone
    therefore always excludes `met` regardless of its `tau_gdd` — found via
    T-067's real-data verification (OBS-039 follow-up) after fixing met's
    anchoring still left every bag's `n_obs_met` at 0. `met` rows are
    matched by `(district, season)` instead; every other modality still
    requires real parcel membership. Restricted to `[tau_start, tau_end]`
    GDD, same as any other window filter in this module.
    """
    own_parcel = obs["parcel_id"].isin(parcel_ids)
    own_district_met = (
        (obs["modality"] == "met")
        & (obs["district"] == row["district"])
        & (obs["season"] == row["season"])
    )
    in_window = obs["tau_gdd"].between(row["tau_start"], row["tau_end"])
    return obs[(own_parcel | own_district_met) & in_window]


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


@dataclass(frozen=True)
class B3Model:
    """A fitted B3 XGBoost baseline.

    `feature_cols` fixes the column order `booster` was trained on — every
    later `predict`/refit must reindex to this exact order.
    """

    booster: xgb.XGBClassifier
    feature_cols: tuple[str, ...]
    best_params: dict[str, float | int]


def bag_temporal_aggregate_features(
    bags: pd.DataFrame, obs: pd.DataFrame, feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS
) -> pd.DataFrame:
    """Per-bag temporal-aggregate feature vector for B3.

    For every bag: mean/std/min/max (skipping NaN) of each `feature_cols`
    column across every in-window observation of every parcel, of any
    modality, plus `n_obs_sar`/`n_obs_opt`/`n_obs_met` counts. A column not
    populated for a given modality (e.g. `ndvi` on a `sar` row) is already
    `NaN` in C-05's single-table schema, so it drops out of that column's
    mean/std/min/max on its own; a column with zero real values for a bag
    stays `NaN` (XGBoost's native missing-value handling, not imputed here).

    Args:
        bags: C-02 `Bag` rows, indexed by `bag_id`, carrying `parcel_ids`,
            `tau_start`, `tau_end`.
        obs: C-05 `ParcelObservation` rows covering `bags`'s parcels (any
            modality).
        feature_cols: Which raw C-05 columns to aggregate (default:
            `DEFAULT_B3_FEATURE_COLS`, all 51 declared SAR/optical/met
            feature columns).

    Returns:
        `pd.DataFrame` indexed by `bag_id`, with `{col}_{mean,std,min,max}`
        for every `feature_cols` entry plus `n_obs_{sar,opt,met}`.

    Raises:
        MissingDataError: a bag has no observation at all, from any of its
            parcels, inside `[tau_start, tau_end]` (`reason_code=
            "no_observations_in_window"`) — never silently skipped (R7).
    """
    rows: dict[str, dict[str, float]] = {}
    for bag_id, row in bags.iterrows():
        parcel_ids = set(row["parcel_ids"])
        window = _bag_window_obs(obs, row, parcel_ids)
        if window.empty:
            raise MissingDataError(
                f"bag_temporal_aggregate_features: bag {bag_id!r} has no observation in "
                f"[{row['tau_start']}, {row['tau_end']}] GDD across its {len(parcel_ids)} "
                "parcel(s).",
                stage=_STAGE,
                record_id=str(bag_id),
                reason_code="no_observations_in_window",
            )
        numeric = window[list(feature_cols)].astype(float)
        means, stds, mins, maxs = numeric.mean(), numeric.std(), numeric.min(), numeric.max()
        feat: dict[str, float] = {}
        for col in feature_cols:
            feat[f"{col}_mean"] = float(means[col])
            feat[f"{col}_std"] = float(stds[col])
            feat[f"{col}_min"] = float(mins[col])
            feat[f"{col}_max"] = float(maxs[col])
        modality_counts = window["modality"].value_counts()
        for modality in _B3_MODALITIES:
            feat[f"n_obs_{modality}"] = float(modality_counts.get(modality, 0))
        rows[str(bag_id)] = feat
    return pd.DataFrame.from_dict(rows, orient="index")


def _sample_b3_params(trial: optuna.Trial, search_space: dict[str, tuple[float, float]]) -> dict:
    params: dict[str, float | int] = {}
    for name, (lo, hi) in search_space.items():
        if name in _B3_INT_PARAMS:
            params[name] = trial.suggest_int(name, int(lo), int(hi))
        elif name in _B3_LOG_PARAMS:
            params[name] = trial.suggest_float(name, float(lo), float(hi), log=True)
        else:
            params[name] = trial.suggest_float(name, float(lo), float(hi))
    return params


def fit_b3_xgboost(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    fold: Fold,
    cfg: DictConfig,
    raw_feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    exclude_features: tuple[str, ...] = (),
) -> B3Model:
    """Search + fit B3 on `fold.train_bag_ids` only (leakage control).

    Runs an Optuna TPE search of `cfg.model.b3_xgboost.n_trials` trials over
    `cfg.model.b3_xgboost.search_space`, deterministic at `cfg.seed`, each
    trial scored by `balanced_accuracy` on `fold.val_bag_ids`. The final
    model is the winning params refit on the train bags.

    Args:
        bags: C-02 `Bag` frame indexed by `bag_id`.
        obs: C-05 observations covering the fold's train/val bags' parcels.
        fold: The C-07 `Fold` to fit on.
        cfg: Composed config; reads `cfg.seed` and `cfg.model.b3_xgboost`.
        raw_feature_cols: Which raw C-05 columns `bag_temporal_aggregate_
            features` aggregates (default: `DEFAULT_B3_FEATURE_COLS`,
            all 51 declared columns; a smaller set is useful for tests
            against a small `obs` fixture).
        exclude_features: Aggregated feature names to drop after
            `bag_temporal_aggregate_features` (e.g. the `n_obs_*` counts,
            which it appends to every feature set) -- used by the SC1
            weather-only shortcut baseline.

    Returns:
        The fitted `B3Model`.

    Raises:
        PactError: `fold.train_bag_ids` has only one `label_binary` class
            (`reason_code="degenerate_train_labels"`), or `fold.val_bag_ids`
            is empty (`reason_code="empty_val_split"` — a hyperparameter
            search has nothing to score trials against).
    """
    train_bags = bags.loc[fold.train_bag_ids]
    train_labels = train_bags["label_binary"].astype(bool)
    if train_labels.nunique() < 2:
        raise PactError(
            f"fit_b3_xgboost: {fold.regime}/fold_{fold.fold_id} train split has only one "
            "label_binary class -- cannot fit a classifier.",
            stage=_STAGE,
            reason_code="degenerate_train_labels",
        )
    if not fold.val_bag_ids:
        raise PactError(
            f"fit_b3_xgboost: {fold.regime}/fold_{fold.fold_id} has no val_bag_ids -- cannot "
            "score a hyperparameter search.",
            stage=_STAGE,
            reason_code="empty_val_split",
        )
    val_bags = bags.loc[fold.val_bag_ids]

    train_features = bag_temporal_aggregate_features(
        train_bags, obs, feature_cols=raw_feature_cols
    ).drop(columns=list(exclude_features))
    feature_cols = tuple(train_features.columns)
    val_features = bag_temporal_aggregate_features(
        val_bags, obs, feature_cols=raw_feature_cols
    ).reindex(columns=feature_cols)
    x_train, y_train = train_features.to_numpy(), train_labels.astype(int).to_numpy()
    x_val = val_features.to_numpy()
    y_val = val_bags["label_binary"].astype(int).to_numpy()

    b3_cfg = cfg.model.b3_xgboost
    search_space = {name: (bounds[0], bounds[1]) for name, bounds in b3_cfg.search_space.items()}
    seed = int(cfg.seed)

    def objective(trial: optuna.Trial) -> float:
        params = _sample_b3_params(trial, search_space)
        model = xgb.XGBClassifier(**params, random_state=seed, eval_metric="logloss")
        model.fit(x_train, y_train)
        return balanced_accuracy(y_val, model.predict(x_val))

    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=seed))
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study.optimize(objective, n_trials=int(b3_cfg.n_trials))

    final_model = xgb.XGBClassifier(**study.best_params, random_state=seed, eval_metric="logloss")
    final_model.fit(x_train, y_train)
    return B3Model(
        booster=final_model, feature_cols=feature_cols, best_params=dict(study.best_params)
    )


def predict_b3_xgboost(model: B3Model, bags: pd.DataFrame, obs: pd.DataFrame) -> pd.Series:
    """Apply a fitted B3 model to `bags`. Returns int 0/1, indexed by `bag_id`."""
    features = bag_temporal_aggregate_features(bags, obs).reindex(columns=model.feature_cols)
    pred = model.booster.predict(features.to_numpy())
    return pd.Series(pred.astype(int), index=features.index, name="y_pred")


def evaluate_b3_xgboost(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    raw_feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    exclude_features: tuple[str, ...] = (),
    model_name: str = "b3_xgboost",
) -> list[Result]:
    """Search once per fold, then fit-on-train / predict-on-test per seed.

    Unlike `evaluate_index_baseline`, the >=5 seed rows here are **not**
    identical: `fold`'s winning hyperparameters are reused, but each seed
    refits `XGBClassifier(random_state=seed)` fresh, so seed-to-seed
    variance reflects XGBoost's own real stochastic components.

    Args:
        bags: C-02 `Bag` frame, indexed by `bag_id`.
        obs: C-05 observations covering every bag's parcels.
        folds: One regime's `Fold`s (or several regimes' — each carries its
            own `regime`).
        cfg: Composed config; see `fit_b3_xgboost`.
        seeds: Q14 default: `DEFAULT_SEEDS`, 5.
        raw_feature_cols: See `fit_b3_xgboost`.

    Returns:
        One `Result` per `(fold, seed)`, ready for `aggregate_seeds`/
        `pool_paired_decisions`.
    """
    block_id = spatial_blocks(bags.reset_index())
    results: list[Result] = []
    for fold in folds:
        fitted = fit_b3_xgboost(
            bags,
            obs,
            fold,
            cfg,
            raw_feature_cols=raw_feature_cols,
            exclude_features=exclude_features,
        )
        train_bags = bags.loc[fold.train_bag_ids]
        test_bags = bags.loc[fold.test_bag_ids]
        x_train = (
            bag_temporal_aggregate_features(train_bags, obs, feature_cols=raw_feature_cols)
            .reindex(columns=fitted.feature_cols)
            .to_numpy()
        )
        y_train = train_bags["label_binary"].astype(int).to_numpy()
        x_test = (
            bag_temporal_aggregate_features(test_bags, obs, feature_cols=raw_feature_cols)
            .reindex(columns=fitted.feature_cols)
            .to_numpy()
        )
        y_true = test_bags["label_binary"].astype(int)

        for seed in seeds:
            model = xgb.XGBClassifier(
                **fitted.best_params, random_state=seed, eval_metric="logloss"
            )
            model.fit(x_train, y_train)
            y_pred = model.predict(x_test).astype(int)
            predictions = pd.DataFrame(
                {
                    "bag_id": test_bags.index.astype(str),
                    "y_true": y_true.to_numpy(),
                    "y_pred": y_pred,
                    "block_id": block_id.loc[test_bags.index].to_numpy(),
                }
            )
            results.append(
                Result(
                    model=model_name,
                    regime=fold.regime,
                    fold_id=fold.fold_id,
                    seed=seed,
                    metrics={"balanced_accuracy": balanced_accuracy(y_true.to_numpy(), y_pred)},
                    predictions=predictions,
                )
            )
    return results


def resample_bag_series(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    grid_step_gdd: float = _RESAMPLE_GRID_STEP_GDD,
) -> dict[str, np.ndarray]:
    """Per-bag regularly-resampled series for B4/B5.

    For every bag: obs across every parcel and modality are aggregated to
    one median value per distinct observed `tau_gdd` (same parcel/modality
    collapse as B1-B3), then each column is linearly interpolated
    (`np.interp`) onto a fixed grid from `tau_start` to `tau_end` at
    `grid_step_gdd` steps. `np.interp` holds the nearest real value beyond
    the observed `tau_gdd` range (its documented edge behavior) — this is
    the deliberate gap-filling B4/B5 are pre-registered to do (see the
    module docstring), not an accident.

    Args:
        bags: C-02 `Bag` rows, indexed by `bag_id`, carrying `parcel_ids`,
            `tau_start`, `tau_end`.
        obs: C-05 `ParcelObservation` rows covering `bags`'s parcels (any
            modality).
        feature_cols: Which raw C-05 columns to resample (default:
            `DEFAULT_B3_FEATURE_COLS`).
        grid_step_gdd: Fixed grid spacing in GDD (default:
            `_RESAMPLE_GRID_STEP_GDD`).

    Returns:
        `{bag_id: array[T, len(feature_cols)]}`, `T = round((tau_end -
        tau_start) / grid_step_gdd) + 1`.

    Raises:
        MissingDataError: a bag has no observation at all in its window
            (`reason_code="no_observations_in_window"`), or a specific
            column has zero real values in-window (`reason_code=
            "no_observations_for_column"`) — never silently zero-filled.
    """
    series: dict[str, np.ndarray] = {}
    cols = list(feature_cols)
    for bag_id, row in bags.iterrows():
        parcel_ids = set(row["parcel_ids"])
        window = _bag_window_obs(obs, row, parcel_ids)
        if window.empty:
            raise MissingDataError(
                f"resample_bag_series: bag {bag_id!r} has no observation in "
                f"[{row['tau_start']}, {row['tau_end']}] GDD across its {len(parcel_ids)} "
                "parcel(s).",
                stage=_STAGE,
                record_id=str(bag_id),
                reason_code="no_observations_in_window",
            )
        tau_start, tau_end = float(row["tau_start"]), float(row["tau_end"])
        n_steps = round((tau_end - tau_start) / grid_step_gdd) + 1
        grid = np.linspace(tau_start, tau_end, n_steps)

        numeric = window[cols].astype(float).copy()
        numeric["tau_gdd"] = window["tau_gdd"].astype(float)
        grouped = numeric.groupby("tau_gdd")[cols].median().sort_index()

        out = np.empty((n_steps, len(cols)), dtype=float)
        for j, col in enumerate(cols):
            valid = grouped[col].dropna()
            if valid.empty:
                if col not in NAN_PERMITTED_COLS:
                    raise MissingDataError(
                        f"resample_bag_series: bag {bag_id!r} has zero real values for column "
                        f"{col!r} in [{tau_start}, {tau_end}] GDD.",
                        stage=_STAGE,
                        record_id=str(bag_id),
                        reason_code="no_observations_for_column",
                    )
                _LOGGER.warning(
                    "resample_bag_series: bag %s has zero real values for NaN-permitted "
                    "column %s in [%s, %s] GDD -- filling with 0.0 (C-05's own documented "
                    "case, not corruption).",
                    bag_id,
                    col,
                    tau_start,
                    tau_end,
                )
                out[:, j] = 0.0
                continue
            out[:, j] = np.interp(
                grid, valid.index.to_numpy(dtype=float), valid.to_numpy(dtype=float)
            )
        series[str(bag_id)] = out
    return series


def _stack_bag_series(
    bag_ids: pd.Index, series: dict[str, np.ndarray], stage_fn: str
) -> np.ndarray:
    """Stack per-bag `[T, d]` arrays into `[N, T, d]`, raising if `T` differs."""
    arrays = [series[str(bid)] for bid in bag_ids]
    lengths = {a.shape[0] for a in arrays}
    if len(lengths) > 1:
        raise PactError(
            f"{stage_fn}: bags have differing resampled series lengths {sorted(lengths)} -- "
            "cannot stack into one batch.",
            stage=_STAGE,
            reason_code="ragged_bag_windows",
        )
    return np.stack(arrays, axis=0)


class B4Conv1D(nn.Module):
    """B4: a single 1D-convolution layer + global average pool + linear head.

    Input `[B, T, d]` (batch, resampled timesteps, features); output
    `[B]` binary logits.
    """

    def __init__(self, in_channels: int, hidden_channels: int, kernel_size: int) -> None:
        super().__init__()
        self.conv = nn.Conv1d(in_channels, hidden_channels, kernel_size, padding=kernel_size // 2)
        self.pool = nn.AdaptiveAvgPool1d(1)
        self.head = nn.Linear(hidden_channels, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = torch.relu(self.conv(x.transpose(1, 2)))
        h = self.pool(h).squeeze(-1)
        return self.head(h).squeeze(-1)


class B5LSTM(nn.Module):
    """B5: a single LSTM layer + linear head on the final hidden state.

    Input `[B, T, d]`; output `[B]` binary logits.
    """

    def __init__(self, in_channels: int, hidden_size: int, num_layers: int) -> None:
        super().__init__()
        self.lstm = nn.LSTM(in_channels, hidden_size, num_layers, batch_first=True)
        self.head = nn.Linear(hidden_size, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        _, (h_n, _) = self.lstm(x)
        return self.head(h_n[-1]).squeeze(-1)


def _fit_sequence_classifier(
    model_ctor: type[nn.Module],
    model_kwargs: dict[str, int],
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    fold: Fold,
    seed: int,
    epochs: int,
    lr: float,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    grid_step_gdd: float = _RESAMPLE_GRID_STEP_GDD,
) -> nn.Module:
    """Shared B4/B5 fit: resample train bags, full-batch Adam/BCE, seeded.

    Args:
        model_ctor: `B4Conv1D` or `B5LSTM`.
        model_kwargs: Architecture kwargs (excluding `in_channels`, inferred
            from the resampled series).
        bags: C-02 `Bag` frame indexed by `bag_id`.
        obs: C-05 observations covering the fold's train bags' parcels.
        fold: The C-07 `Fold` to fit on.
        seed: `torch.manual_seed(seed)` before construction and training —
            the only source of stochasticity (full-batch, no dropout).
        epochs: Fixed epoch count (no early stopping / search — T-067's
            DoD does not require a hyperparameter search).
        lr: Adam learning rate.
        feature_cols: See `resample_bag_series`.
        grid_step_gdd: See `resample_bag_series`.

    Returns:
        The trained model, in `eval()` mode.

    Raises:
        PactError: `fold.train_bag_ids` has only one `label_binary` class
            (`reason_code="degenerate_train_labels"`), or the train bags'
            resampled series lengths differ (`reason_code=
            "ragged_bag_windows"`).
    """
    train_bags = bags.loc[fold.train_bag_ids]
    labels = train_bags["label_binary"].astype(bool)
    if labels.nunique() < 2:
        raise PactError(
            f"_fit_sequence_classifier: {fold.regime}/fold_{fold.fold_id} train split has only "
            "one label_binary class -- cannot fit a classifier.",
            stage=_STAGE,
            reason_code="degenerate_train_labels",
        )
    series = resample_bag_series(
        train_bags, obs, feature_cols=feature_cols, grid_step_gdd=grid_step_gdd
    )
    x = _stack_bag_series(train_bags.index, series, "_fit_sequence_classifier")
    y = labels.astype(int).to_numpy()

    torch.manual_seed(seed)
    model = model_ctor(in_channels=x.shape[2], **model_kwargs)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.BCEWithLogitsLoss()
    x_t = torch.tensor(x, dtype=torch.float32)
    y_t = torch.tensor(y, dtype=torch.float32)

    model.train()
    for _ in range(epochs):
        optimizer.zero_grad()
        loss = loss_fn(model(x_t), y_t)
        loss.backward()
        optimizer.step()
    model.eval()
    return model


def _predict_sequence_classifier(
    model: nn.Module,
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    grid_step_gdd: float = _RESAMPLE_GRID_STEP_GDD,
) -> pd.Series:
    """Apply a fitted B4/B5 model to `bags`. Returns int 0/1, indexed by `bag_id`."""
    series = resample_bag_series(bags, obs, feature_cols=feature_cols, grid_step_gdd=grid_step_gdd)
    x = _stack_bag_series(bags.index, series, "_predict_sequence_classifier")
    with torch.no_grad():
        logits = model(torch.tensor(x, dtype=torch.float32))
    pred = (torch.sigmoid(logits) >= 0.5).int().numpy()
    return pd.Series(pred, index=bags.index.astype(str), name="y_pred")


def fit_b4_cnn(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    fold: Fold,
    cfg: DictConfig,
    seed: int,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
) -> nn.Module:
    """Fit B4 (1D-CNN) on `fold.train_bag_ids`. See `_fit_sequence_classifier`."""
    b4_cfg = cfg.model.b4_cnn1d
    return _fit_sequence_classifier(
        B4Conv1D,
        {"hidden_channels": int(b4_cfg.hidden_channels), "kernel_size": int(b4_cfg.kernel_size)},
        bags,
        obs,
        fold,
        seed,
        epochs=int(b4_cfg.epochs),
        lr=float(b4_cfg.lr),
        feature_cols=feature_cols,
    )


def fit_b5_lstm(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    fold: Fold,
    cfg: DictConfig,
    seed: int,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
) -> nn.Module:
    """Fit B5 (LSTM) on `fold.train_bag_ids`. See `_fit_sequence_classifier`."""
    b5_cfg = cfg.model.b5_lstm
    return _fit_sequence_classifier(
        B5LSTM,
        {"hidden_size": int(b5_cfg.hidden_size), "num_layers": int(b5_cfg.num_layers)},
        bags,
        obs,
        fold,
        seed,
        epochs=int(b5_cfg.epochs),
        lr=float(b5_cfg.lr),
        feature_cols=feature_cols,
    )


def _evaluate_sequence_baseline(
    model_name: str,
    fit_fn: Callable[..., nn.Module],
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    normalize: bool = True,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
) -> list[Result]:
    """Shared B4/B5 evaluation loop: per-fold normalize, per-seed fit+predict.

    Args:
        model_name: `"b4_cnn1d"` or `"b5_lstm"`.
        fit_fn: `fit_b4_cnn` or `fit_b5_lstm`.
        bags: C-02 `Bag` frame, indexed by `bag_id`.
        obs: C-05 observations covering every bag's parcels.
        folds: One regime's `Fold`s (or several regimes' — each carries its
            own `regime`).
        cfg: Composed config; see `fit_b4_cnn`/`fit_b5_lstm`.
        seeds: Q14 default: `DEFAULT_SEEDS`, 5.
        normalize: Apply the fold's leakage-safe `Normalizer` (T-115) before
            resampling — the real production path. `False` skips it (only
            for a small test fixture that doesn't cover every `Normalizer`
            column with real train-fold variance); a real caller should
            never pass `False`.

    Returns:
        One `Result` per `(fold, seed)`, ready for `aggregate_seeds`/
        `pool_paired_decisions`.
    """
    block_id = spatial_blocks(bags.reset_index())
    results: list[Result] = []
    for fold in folds:
        fold_obs = apply_normalizer(obs, fit_normalizer(obs, fold, cfg, bags)) if normalize else obs
        test_bags = bags.loc[fold.test_bag_ids]
        y_true = test_bags["label_binary"].astype(int)

        for seed in seeds:
            model = fit_fn(bags, fold_obs, fold, cfg, seed, feature_cols=feature_cols)
            y_pred = _predict_sequence_classifier(
                model, test_bags, fold_obs, feature_cols=feature_cols
            )
            predictions = pd.DataFrame(
                {
                    "bag_id": test_bags.index.astype(str),
                    "y_true": y_true.to_numpy(),
                    "y_pred": y_pred.reindex(test_bags.index.astype(str)).to_numpy(),
                    "block_id": block_id.loc[test_bags.index].to_numpy(),
                }
            )
            results.append(
                Result(
                    model=model_name,
                    regime=fold.regime,
                    fold_id=fold.fold_id,
                    seed=seed,
                    metrics={
                        "balanced_accuracy": balanced_accuracy(
                            y_true.to_numpy(), predictions["y_pred"].to_numpy()
                        )
                    },
                    predictions=predictions,
                )
            )
    return results


def evaluate_b4_cnn(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    normalize: bool = True,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
) -> list[Result]:
    """Evaluate B4 (1D-CNN) across `folds` x `seeds`. See `_evaluate_sequence_baseline`."""
    return _evaluate_sequence_baseline(
        "b4_cnn1d",
        fit_b4_cnn,
        bags,
        obs,
        folds,
        cfg,
        seeds=seeds,
        normalize=normalize,
        feature_cols=feature_cols,
    )


def evaluate_b5_lstm(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    normalize: bool = True,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
) -> list[Result]:
    """Evaluate B5 (LSTM) across `folds` x `seeds`. See `_evaluate_sequence_baseline`."""
    return _evaluate_sequence_baseline(
        "b5_lstm",
        fit_b5_lstm,
        bags,
        obs,
        folds,
        cfg,
        seeds=seeds,
        normalize=normalize,
        feature_cols=feature_cols,
    )
