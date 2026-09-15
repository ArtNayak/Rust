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

No gap-filling or compositing anywhere in this module (ADR-0008) — only
real in-window rows are aggregated, and a bag with none raises rather than
being silently scored on missing data (R7, `CLAUDE.md`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import optuna
import pandas as pd
import xgboost as xgb

from pact.core.exceptions import MissingDataError, PactError
from pact.evaluation.aggregate import Result
from pact.evaluation.metrics import balanced_accuracy
from pact.splits.blocks import spatial_blocks

if TYPE_CHECKING:
    from omegaconf import DictConfig

    from pact.splits.regimes import Fold

_STAGE = "models.baselines"
DEFAULT_SEEDS: tuple[int, ...] = (1, 2, 3, 4, 5)

# C-05's declared SAR(14) + optical(28) + meteorological(9) feature columns
# (05-DATA-CONTRACTS.md C-05) -- everything except keys/metadata and the
# explicitly-banned `days_since_sowing` ("for inspection only -- never a
# model input").
_SAR_FEATURES = (
    "gamma0_vv_db",
    "gamma0_vh_db",
    "vh_vv_ratio",
    "rvi",
    "dpsvi",
    "gamma0_vv_std_db",
    "gamma0_vh_std_db",
    "gamma0_vv_p90_p10_db",
    "local_incidence_angle_deg",
    "pass_direction_code",
    "relative_orbit",
    "layover_shadow_frac",
    "peer_resid_gamma0_vv_db",
    "peer_resid_gamma0_vh_db",
)
_OPTICAL_FEATURES = (
    "b02",
    "b03",
    "b04",
    "b05",
    "b06",
    "b07",
    "b08",
    "b8a",
    "b11",
    "b12",
    "ndvi",
    "evi2",
    "cire",
    "ndre1",
    "ndre2",
    "redsi",
    "psri",
    "ari",
    "ndwi",
    "ndmi",
    "ndvi_std",
    "ndre_std",
    "ndvi_p90_p10",
    "valid_pixel_frac",
    "cloud_proximity_px",
    "peer_resid_ndvi",
    "peer_resid_ndre",
    "self_resid_ndvi",
)
_MET_FEATURES = (
    "t_min_c",
    "t_max_c",
    "t_mean_c",
    "rh_mean_pct",
    "rh_max_pct",
    "precip_mm",
    "gdd_daily",
    "conducive_hours",
    "conducive_hours_cum",
)
DEFAULT_B3_FEATURE_COLS: tuple[str, ...] = _SAR_FEATURES + _OPTICAL_FEATURES + _MET_FEATURES
_B3_MODALITIES = ("sar", "opt", "met")
_B3_INT_PARAMS = {"max_depth", "n_estimators", "min_child_weight"}
_B3_LOG_PARAMS = {"learning_rate"}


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
        window = obs[
            obs["parcel_id"].isin(parcel_ids)
            & obs["tau_gdd"].between(row["tau_start"], row["tau_end"])
        ]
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

    train_features = bag_temporal_aggregate_features(train_bags, obs, feature_cols=raw_feature_cols)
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
        fitted = fit_b3_xgboost(bags, obs, fold, cfg, raw_feature_cols=raw_feature_cols)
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
                    model="b3_xgboost",
                    regime=fold.regime,
                    fold_id=fold.fold_id,
                    seed=seed,
                    metrics={"balanced_accuracy": balanced_accuracy(y_true.to_numpy(), y_pred)},
                    predictions=predictions,
                )
            )
    return results
