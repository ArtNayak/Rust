"""Shortcut-audit baselines — M13, T-092 (pulled forward 2026-10-07, ADR-0027).

SC1 weather-only, SC2 geography-only, SC3 date-only, SC4 metadata-only
(`docs/02-MODULES.md`). Each restricts what information a model can see;
`H9` (the shortcut audit) fails if a restricted model matches real-sensor
B6/PACT too closely — evidence the headline result is learning weather,
geography, or acquisition metadata rather than crop signal.

**SC1 and SC4 are B3-family CPU models** (XGBoost on
`baselines.bag_temporal_aggregate_features`, B3's own Optuna search and
seed protocol, registered 2026-10-07 — `PROGRESS.md` T-126). The audit
question is whether the *information* suffices; a cheap model answers that
without B6's GPU tuning loop or a capacity confound. (An earlier draft
routed SC1/SC4 through `evaluate_b6`; that variant was removed, not kept.)

- **SC1 weather-only** (`MET_FEATURES` minus `conducive_hours_cum`): no
  radiometric column, no `tau_gdd`, no `n_obs_*` counts, and no cumulative
  column — a cumulative quantity is monotone in date, i.e. an SC3 leak.
  `gdd_daily`/`conducive_hours` are per-day values and stay. Weather is
  still seasonal in itself (December is colder than February), so SC1 can
  never be fully date-free; that residual is part of what SC1 measures.
  ADR-0027's table says SC1 is "weather + date"; protocol §3/§10 and this
  code say weather-only — recorded as a corrected discrepancy
  (ADR-0027 note, 2026-10-07): date is SC3's job.
- **SC4 metadata-only**: orbit/pass/incidence/layover/valid-pixel/cloud
  columns **plus the `n_obs_{sar,opt,met}` acquisition counts** that B3's
  builder appends (the spec's "acquisition count").

SC2 (geography-only: district + season) and SC3 (date-only: tau + calendar)
are not a `feature_cols` subset of the per-timestep series — district/season/
tau are bag-level, not per-observation — so they are **bag-level logistic
regressions** on the bag table alone (no sensor data at all). They are a
deliberately low-capacity probe with a fixed `C=1.0` (no tuning budget: the
question is whether the bag label *correlates* with geography/date, not how
well a tuned model can exploit it). Logistic regression is deterministic, so
the `len(seeds)` rows per fold are identical (seed-sd = 0, by construction).
**District ID appears only in SC2** — never in a headline configuration, §7 of
`06-EXPERIMENT-PROTOCOL.md`. SC2 is informative only where the test
district/season is seen in train (R1, R3's district axis); under R2/R4 an
unseen category one-hot-encodes to all zeros, so the model can only emit its
intercept — uninformative *by construction*, not a passing audit.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from pact.core.exceptions import PactError
from pact.evaluation.aggregate import Result
from pact.evaluation.metrics import balanced_accuracy
from pact.featurestore.schema import (
    MET_FEATURES,
    OPT_METADATA_FEATURES,
    SAR_METADATA_FEATURES,
)
from pact.models.baselines import DEFAULT_SEEDS, evaluate_b3_xgboost
from pact.splits.blocks import spatial_blocks

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from omegaconf import DictConfig

    from pact.splits.regimes import Fold

# SC1: weather-only. `conducive_hours_cum` is dropped: it is cumulative, hence
# monotone in date (an SC3 leak). See the module docstring.
SC1_WEATHER_ONLY_FEATURES: tuple[str, ...] = tuple(
    c for c in MET_FEATURES if c != "conducive_hours_cum"
)
# B3's builder appends these per-bag acquisition counts to every feature set;
# SC1 (weather-only) must not see them, SC4 (metadata-only) keeps them.
_N_OBS_FEATURES: tuple[str, ...] = ("n_obs_sar", "n_obs_opt", "n_obs_met")

# SC4: metadata-only (orbit, angle, valid-pixel, cloud proximity) -- the real
# per-observation metadata/geometry columns inside SAR_FEATURES/OPT_FEATURES
# (featurestore.schema's SAR_METADATA_FEATURES/OPT_METADATA_FEATURES), never a
# radiometric column -- plus B3's `n_obs_*` acquisition counts (kept).
SC4_METADATA_ONLY_FEATURES: tuple[str, ...] = tuple(SAR_METADATA_FEATURES + OPT_METADATA_FEATURES)


def evaluate_sc1_weather_only(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
) -> list[Result]:
    """SC1: B3-family XGBoost on weather aggregates only (no `n_obs_*`).

    `cfg` needs `seed` and `model.b3_xgboost` (B3's search budget, same as B3).
    """
    return evaluate_b3_xgboost(
        bags,
        obs,
        folds,
        cfg,
        seeds=seeds,
        raw_feature_cols=SC1_WEATHER_ONLY_FEATURES,
        exclude_features=_N_OBS_FEATURES,
        model_name="sc1_weather",
    )


def evaluate_sc4_metadata_only(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
) -> list[Result]:
    """SC4: B3-family XGBoost on acquisition-metadata aggregates + `n_obs_*`."""
    return evaluate_b3_xgboost(
        bags,
        obs,
        folds,
        cfg,
        seeds=seeds,
        raw_feature_cols=SC4_METADATA_ONLY_FEATURES,
        model_name="sc4_metadata",
    )


def _date_features(bags: pd.DataFrame) -> pd.DataFrame:
    """SC3 inputs: GDD window (`tau_*`) + calendar day-of-year of the window.

    Year is deliberately absent (that is `season`, SC2's axis).
    """
    return pd.DataFrame(
        {
            "tau_start": bags["tau_start"].astype(float),
            "tau_end": bags["tau_end"].astype(float),
            "doy_start": pd.to_datetime(bags["date_start"]).dt.dayofyear.astype(float),
            "doy_end": pd.to_datetime(bags["date_end"]).dt.dayofyear.astype(float),
        },
        index=bags.index,
    )


def _geo_features(bags: pd.DataFrame) -> pd.DataFrame:
    return bags[["district", "season"]].astype({"season": str})


def _evaluate_bag_level(
    name: str,
    bags: pd.DataFrame,
    folds: Sequence[Fold],
    seeds: Sequence[int],
    make_x: Callable[[pd.DataFrame], pd.DataFrame],
    make_model: Callable[[], Any],
) -> list[Result]:
    # C-02 frame indexed by bag_id, with or without a redundant bag_id column
    flat = bags.reset_index(drop="bag_id" in bags.columns)
    block_id = spatial_blocks(flat)
    block_id.index = bags.index
    out: list[Result] = []
    for fold in folds:
        train, test = bags.loc[fold.train_bag_ids], bags.loc[fold.test_bag_ids]
        y_train = train["label_binary"].astype(int).to_numpy()
        if len(np.unique(y_train)) < 2:
            raise PactError(
                f"{name}: {fold.regime}/fold_{fold.fold_id} train split has only one "
                "label_binary class -- cannot fit a classifier.",
                reason_code="single_class_train",
            )
        model = make_model()
        model.fit(make_x(train), y_train)
        y_true = test["label_binary"].astype(int).to_numpy()
        y_pred = model.predict(make_x(test)).astype(int)
        preds = pd.DataFrame(
            {
                "bag_id": test.index.astype(str),
                "y_true": y_true,
                "y_pred": y_pred,
                "block_id": block_id.loc[test.index].to_numpy(),
            }
        )
        bal = balanced_accuracy(y_true, y_pred)
        out += [
            Result(
                model=name,
                regime=fold.regime,
                fold_id=fold.fold_id,
                seed=seed,
                metrics={"balanced_accuracy": bal},
                predictions=preds,
            )
            for seed in seeds
        ]
    return out


def evaluate_sc2_geography_only(
    bags: pd.DataFrame, folds: Sequence[Fold], seeds: Sequence[int] = DEFAULT_SEEDS
) -> list[Result]:
    """SC2: logistic regression on one-hot `district` + `season` only.

    `bags`: C-02 frame indexed by `bag_id`. Unseen categories -> all-zero
    one-hot (`handle_unknown="ignore"`): uninformative under R2/R4 (see
    module docstring), not a passing audit.
    """
    return _evaluate_bag_level(
        "sc2_geography",
        bags,
        folds,
        seeds,
        _geo_features,
        lambda: make_pipeline(
            ColumnTransformer(
                [("oh", OneHotEncoder(handle_unknown="ignore"), ["district", "season"])]
            ),
            LogisticRegression(C=1.0, max_iter=1000),
        ),
    )


def evaluate_sc3_date_only(
    bags: pd.DataFrame, folds: Sequence[Fold], seeds: Sequence[int] = DEFAULT_SEEDS
) -> list[Result]:
    """SC3: logistic regression on the bag's `tau` window + calendar day-of-year.

    Scaler is fit on the fold's train bags only (no leakage).
    """
    return _evaluate_bag_level(
        "sc3_date",
        bags,
        folds,
        seeds,
        _date_features,
        lambda: make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000)),
    )
