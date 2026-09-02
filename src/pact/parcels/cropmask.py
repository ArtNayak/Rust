"""Wheat-mask classifier — M07, ADR-0006, T-039.

A supervised classifier that separates wheat from other Rabi land cover on a
multi-date Sentinel-2 seasonal composite. **Refit per fold on train-fold
labels only** (ADR-0006): fitting once on all data and reusing the mask across
folds is leakage that hides as "preprocessing". `fit_wheat_classifier` takes
`fold_id` as a required argument and trains only on `labels` rows outside that
fold and outside the holdout.

**Confidence-weighted fit (OBS-022, T-039).** C-15 `label_confidence` is a
structured `high`/`low` flag. The Karnataka 3-tier-hybrid labels carry ~200
"flagged low-confidence wheat" calls per season (`label_confidence == "low"`)
that are honest but weaker evidence than a confident call. `fit_wheat_classifier`
passes them to the estimator with a smaller `sample_weight`
(`cfg.cropmask.low_confidence_label_weight`, default 0.3) rather than at full
weight or silently dropped — so a wrong low-confidence label corrupts the fit
less than a wrong confident one, and the honest uncertainty in the label store
actually reaches the model.

This module currently provides only `fit_wheat_classifier` (the OBS-022 slice
of T-039). `predict_wheat_mask` and `mask_accuracy_report` (`02-MODULES.md` M07)
are the remaining T-039 scope.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from omegaconf import DictConfig
from sklearn.ensemble import RandomForestClassifier

from pact.core.exceptions import MissingDataError, PactError

_STAGE = "parcels"

_HIGH_CONFIDENCE_WEIGHT = 1.0


@dataclass(frozen=True)
class WheatClassifier:
    """A fitted per-fold wheat-vs-non-wheat classifier.

    Attributes:
        model: The fitted `RandomForestClassifier`. `predict`/`predict_proba`
            expect a `(n_pixels, len(feature_bands))` array in `feature_bands`
            order.
        feature_bands: Composite band names used as features, in column order.
        fold_id: The held-out fold this classifier was trained *against* — it
            saw no `labels` row with `fold == fold_id` (ADR-0006 traceability).
        n_train: Label rows the fit actually used.
        n_train_low_confidence: How many of `n_train` had `label_confidence
            == "low"` (down-weighted).
        low_confidence_weight: The `sample_weight` applied to those rows.
        n_dropped_nan: Label rows dropped because the composite pixel under
            the point had a NaN in some band (R7 — not imputed).
    """

    model: RandomForestClassifier
    feature_bands: tuple[str, ...]
    fold_id: int
    n_train: int
    n_train_low_confidence: int
    low_confidence_weight: float
    n_dropped_nan: int


def fit_wheat_classifier(
    composite: Path, labels: gpd.GeoDataFrame, fold_id: int, cfg: DictConfig
) -> WheatClassifier:
    """Fit the wheat mask classifier on one fold's training labels.

    Args:
        composite: `preprocess_optical.composites.seasonal_composite` output
            GeoTIFF — a multi-date S2 composite. Every band is a feature; band
            names come from the GeoTIFF band descriptions.
        labels: C-15-shaped `GeoDataFrame` (EPSG:4326) for this composite's
            district-season. Must carry an integer `fold` column (the
            spatio-temporal CV fold each label point belongs to). Rows with
            `split == "holdout"` and rows with `fold == fold_id` are excluded
            from the fit (ADR-0006: train-fold labels only; holdout is
            reserved for `mask_accuracy_report`).
        fold_id: The fold being processed. The classifier is trained against
            it — it never sees a `fold == fold_id` label.
        cfg: Composed config. Reads `cfg.seed` and `cfg.cropmask`
            (`low_confidence_label_weight`, `n_estimators`, `max_depth`).

    Returns:
        A `WheatClassifier` wrapping the fitted estimator and fit provenance.

    Raises:
        PactError: `labels` has no `fold` column
            (`reason_code="missing_fold_column"` — the fold assignment is a
            required input, never silently defaulted to "use everything").
        MissingDataError: no training rows survive fold/holdout/NaN filtering
            (`reason_code="no_train_labels"`).
    """
    if "fold" not in labels.columns:
        raise PactError(
            "fit_wheat_classifier: `labels` has no `fold` column — fold "
            "assignment is required (ADR-0006, train-fold labels only).",
            stage=_STAGE,
            record_id=str(composite),
            reason_code="missing_fold_column",
        )

    train = labels[(labels["split"] != "holdout") & (labels["fold"] != fold_id)]
    if train.empty:
        raise MissingDataError(
            f"fit_wheat_classifier: 0 training labels for fold {fold_id} ({composite}).",
            stage=_STAGE,
            record_id=str(composite),
            reason_code="no_train_labels",
        )

    with rasterio.open(composite) as src:
        bands = tuple(src.descriptions)
        if not all(bands):
            raise PactError(
                f"{composite}: composite has unnamed bands {src.descriptions}.",
                stage=_STAGE,
                record_id=str(composite),
                reason_code="unnamed_composite_bands",
            )
        pts = train.to_crs(src.crs)
        coords = list(zip(pts.geometry.x, pts.geometry.y, strict=True))
        sampled = np.array(list(src.sample(coords)), dtype=np.float64)

    finite = np.isfinite(sampled).all(axis=1)
    n_dropped_nan = int((~finite).sum())
    x = sampled[finite]
    kept = train.loc[finite]
    if len(kept) == 0:
        raise MissingDataError(
            f"fit_wheat_classifier: every training label for fold {fold_id} "
            f"fell on a NaN composite pixel ({composite}).",
            stage=_STAGE,
            record_id=str(composite),
            reason_code="no_train_labels",
        )

    y = kept["label"].to_numpy(dtype=np.int8)
    low = (kept["label_confidence"] == "low").to_numpy()
    w_low = float(cfg.cropmask.low_confidence_label_weight)
    sample_weight = np.where(low, w_low, _HIGH_CONFIDENCE_WEIGHT)

    model = RandomForestClassifier(
        n_estimators=int(cfg.cropmask.n_estimators),
        max_depth=cfg.cropmask.max_depth,
        random_state=int(cfg.seed),
        n_jobs=1,
    )
    model.fit(x, y, sample_weight=sample_weight)

    return WheatClassifier(
        model=model,
        feature_bands=bands,
        fold_id=fold_id,
        n_train=len(kept),
        n_train_low_confidence=int(low.sum()),
        low_confidence_weight=w_low,
        n_dropped_nan=n_dropped_nan,
    )
