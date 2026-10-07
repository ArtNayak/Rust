"""Shortcut-audit baselines — M13, T-092 (pulled forward 2026-10-07, ADR-0027).

SC1 weather-only, SC2 geography-only, SC3 date-only, SC4 metadata-only
(`docs/02-MODULES.md`). Each restricts what information a model can see;
`H9` (the shortcut audit) fails if a restricted model matches real-sensor
B6/PACT too closely — evidence the headline result is learning weather,
geography, or acquisition metadata rather than crop signal.

**SC1 and SC4 reuse `benchmark_b6.evaluate_b6` verbatim**, restricted to a
different `feature_cols` subset — not a new model class. This is a
deliberate methodological choice, not just the lazy one: using the
identical architecture/capacity for the shortcut model and the real model
isolates the *information* question (can this much capacity do well with
*less* input) from an *architecture-capacity* confound (a weaker model
scoring low only because it's a weaker model, not because the information
is absent). Same per-fold `Normalizer` (T-115), same seeds, same pooled
aggregation (`aggregate.pool_paired_decisions`) as B6 — because it *is*
B6's own evaluation path, unmodified.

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

from dataclasses import replace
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
from pact.models.benchmark_b6 import DEFAULT_SEEDS, evaluate_b6
from pact.splits.blocks import spatial_blocks

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from omegaconf import DictConfig

    from pact.splits.regimes import Fold

# SC1: weather-only. MET_FEATURES is a derived reanalysis product (ERA5-Land)
# with no real sensor channel of any kind -- a positive SC1 score this close
# to B6/PACT would mean the headline result is learning weather, not crop
# signal (06-EXPERIMENT-PROTOCOL.md §10: "SC1 >= PACT - margin: remote-sensing
# contribution unsupported").
SC1_WEATHER_ONLY_FEATURES: tuple[str, ...] = tuple(MET_FEATURES)

# SC4: metadata-only (orbit, angle, valid-pixel count, acquisition count --
# protocol §5). The real per-observation metadata/geometry columns that live
# inside SAR_FEATURES/OPT_FEATURES (see featurestore.schema's
# SAR_METADATA_FEATURES/OPT_METADATA_FEATURES docstring, T-124/T-092) --
# never the radiometric columns. "Acquisition count" per se is a per-bag
# scalar, not a per-observation column, and is not included here -- a real,
# documented scope limit, not silently claimed as full spec coverage.
SC4_METADATA_ONLY_FEATURES: tuple[str, ...] = tuple(SAR_METADATA_FEATURES + OPT_METADATA_FEATURES)


def evaluate_sc1_weather_only(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    normalize: bool = True,
    device: str = "cpu",
) -> list[Result]:
    """SC1 shortcut baseline: `evaluate_b6` restricted to `MET_FEATURES` only.

    No SAR or optical column is visible to this model at all -- `_train_b6`'s
    radiometric-jitter equivalent (T-124) is automatically a no-op here
    (zero SAR/optical columns to match), not something this function needs
    to disable itself.
    """
    results = evaluate_b6(
        bags,
        obs,
        folds,
        cfg,
        seeds=seeds,
        normalize=normalize,
        feature_cols=SC1_WEATHER_ONLY_FEATURES,
        device=device,
    )
    return [replace(r, model="sc1_weather") for r in results]


def evaluate_sc4_metadata_only(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    normalize: bool = True,
    device: str = "cpu",
) -> list[Result]:
    """SC4 shortcut baseline: `evaluate_b6` restricted to real metadata/
    geometry columns only (orbit id, pass-direction flag, incidence angle,
    valid-pixel fraction, cloud-proximity distance) -- never a radiometric
    value. Jitter is automatically a no-op here too: these are exactly the
    columns `_jitter_column_indices` (T-124, fixed) now excludes.
    """
    results = evaluate_b6(
        bags,
        obs,
        folds,
        cfg,
        seeds=seeds,
        normalize=normalize,
        feature_cols=SC4_METADATA_ONLY_FEATURES,
        device=device,
    )
    return [replace(r, model="sc4_metadata") for r in results]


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
    block_id = spatial_blocks(bags.reset_index(drop=True))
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
