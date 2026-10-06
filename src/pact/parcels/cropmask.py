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

`predict_wheat_mask` runs the fitted classifier over a whole composite;
`mask_accuracy_report` scores it against the reserved holdout labels, per
district-season, as a pipeline metric reported in the paper (ADR-0006).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from omegaconf import DictConfig
from rasterio.windows import Window
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score

from pact.core.exceptions import MissingDataError, PactError

_STAGE = "parcels"

_HIGH_CONFIDENCE_WEIGHT = 1.0
_NODATA = -1  # predict_wheat_mask sentinel for a pixel with any NaN band (R7)
# predict_wheat_mask row-tile size: ~4M cells/tile keeps the per-tile float32
# feature array well under 1 GB regardless of district size or band count.
_PREDICT_TILE_TARGET_CELLS = 4_000_000


def _composite_bands(src: rasterio.io.DatasetReader, composite: Path) -> tuple[str, ...]:
    bands = tuple(src.descriptions)
    if not all(bands):
        raise PactError(
            f"{composite}: composite has unnamed bands {src.descriptions}.",
            stage=_STAGE,
            record_id=str(composite),
            reason_code="unnamed_composite_bands",
        )
    return bands


def _sample_composite(composite: Path, pts: gpd.GeoDataFrame) -> tuple[np.ndarray, tuple[str, ...]]:
    """Sample every composite band at each point. Returns (n_pts, n_bands) f64."""
    with rasterio.open(composite) as src:
        bands = _composite_bands(src, composite)
        reproj = pts.to_crs(src.crs)
        coords = list(zip(reproj.geometry.x, reproj.geometry.y, strict=True))
        sampled = np.array(list(src.sample(coords)), dtype=np.float64)
    return sampled, bands


def _sample_by_cell(
    composites: dict[tuple[str, int], Path], pts: gpd.GeoDataFrame
) -> tuple[np.ndarray, tuple[str, ...]]:
    """Sample each label from *its own* `(district, season)` composite, in `pts` order.

    For a leave-one-district-out mask the training labels span several
    districts, each with its own composite; a point sampled from the wrong
    district's raster falls outside its extent and is silently lost. All
    composites must carry the identical band set (name + order).
    """
    out = np.full((len(pts), 0), np.nan)
    bands: tuple[str, ...] | None = None
    for key, grp_df in pts.groupby(["district", "season"], sort=False):
        district, season = key
        grp = gpd.GeoDataFrame(grp_df, geometry="geometry", crs=pts.crs)
        comp = composites.get((str(district), int(str(season))))
        if comp is None:
            raise PactError(
                f"fit_wheat_classifier: no composite supplied for training cell "
                f"{district}/{season}.",
                stage=_STAGE,
                reason_code="missing_train_composite",
            )
        sampled, b = _sample_composite(comp, grp)
        if bands is None:
            bands = b
            out = np.full((len(pts), sampled.shape[1]), np.nan)
        elif b != bands:
            raise PactError(
                f"fit_wheat_classifier: composite {comp} bands {b} != {bands} — "
                "every training composite must share the band set.",
                stage=_STAGE,
                reason_code="composite_band_mismatch",
            )
        out[pts.index.get_indexer(grp.index)] = sampled
    assert bands is not None
    return out, bands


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
    composite: Path | dict[tuple[str, int], Path],
    labels: gpd.GeoDataFrame,
    fold_id: int,
    cfg: DictConfig,
) -> WheatClassifier:
    """Fit the wheat mask classifier on one fold's training labels.

    Args:
        composite: a single multi-date S2 composite GeoTIFF (all training
            labels sampled from it), **or** a `{(district, season): path}`
            map — each training label sampled from its own cell's composite,
            for a leave-one-district-out mask whose train labels span several
            districts (ADR-0006 3rd amendment, T-120). Every band is a
            feature; names come from the GeoTIFF band descriptions.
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

    if isinstance(composite, dict):
        sampled, bands = _sample_by_cell(composite, train)
    else:
        sampled, bands = _sample_composite(composite, train)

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
        # balanced-accuracy is the reported metric (ADR-0020) and the label
        # sets run ~35/65 wheat/non-wheat — without this the RF chases plain
        # accuracy and under-calls wheat (T-109 pilot: +0.05–0.10 bal-acc).
        # Multiplies with `sample_weight`, so the confidence down-weighting
        # still applies.
        class_weight="balanced",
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


def _check_bands(clf: WheatClassifier, bands: tuple[str, ...], composite: Path) -> None:
    if bands != clf.feature_bands:
        raise PactError(
            f"{composite}: composite bands {bands} do not match the classifier's "
            f"feature bands {clf.feature_bands} (name and order must agree).",
            stage=_STAGE,
            record_id=str(composite),
            reason_code="composite_band_mismatch",
        )


def predict_wheat_mask(clf: WheatClassifier, composite: Path) -> np.ndarray:
    """Run the fitted classifier over every pixel of a composite.

    Args:
        clf: A `WheatClassifier` from `fit_wheat_classifier`.
        composite: A multi-date S2 composite GeoTIFF whose bands match
            `clf.feature_bands` exactly (name and order).

    Returns:
        An ``int8`` ``(height, width)`` array: ``1`` wheat, ``0`` non-wheat,
        ``-1`` where any band is NaN (R7 — nodata is flagged, never imputed;
        downstream `segment_parcels` treats ``-1`` as outside the mask).

    Raises:
        PactError: composite bands differ from `clf.feature_bands`
            (`reason_code="composite_band_mismatch"`).
    """
    with rasterio.open(composite) as src:
        _check_bands(clf, _composite_bands(src, composite), composite)
        height, width = src.height, src.width
        # Row-tiled: a full district composite is ~10^7 px x 21 bands -- read
        # + RF-predict the whole thing at once is a multi-GB float array plus
        # a 10^7-row predict that pushed a real district to hours (T-039). Read
        # and classify one row band at a time; float32 (the composite's own
        # dtype) not float64 -- sklearn predicts on it fine.
        rows_per_tile = max(1, _PREDICT_TILE_TARGET_CELLS // width)
        out = np.full((height, width), _NODATA, dtype=np.int8)
        for row0 in range(0, height, rows_per_tile):
            row1 = min(row0 + rows_per_tile, height)
            tile = src.read(window=Window(0, row0, width, row1 - row0)).astype(np.float32)
            flat = tile.reshape(tile.shape[0], -1).T
            finite = np.isfinite(flat).all(axis=1)
            if finite.any():
                pred = clf.model.predict(flat[finite]).astype(np.int8)
                band = np.full(flat.shape[0], _NODATA, dtype=np.int8)
                band[finite] = pred
                out[row0:row1] = band.reshape(row1 - row0, width)
    return out


def _score(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    tn = int(((y_true == 0) & (y_pred == 0)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    n = int(y_true.size)
    single_class = len(np.unique(y_true)) < 2
    return {
        "n": n,
        "accuracy": float((y_true == y_pred).mean()),
        "balanced_accuracy": None
        if single_class
        else float(balanced_accuracy_score(y_true, y_pred)),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "note": "single class in y_true — balanced_accuracy undefined" if single_class else None,
    }


def mask_accuracy_report(clf: WheatClassifier, composite: Path, holdout: gpd.GeoDataFrame) -> dict:
    """Score the mask against reserved holdout labels, per district-season.

    Mask error propagates straight into MIL label noise (ADR-0006), so this is
    a reported pipeline metric, not an internal detail. Balanced accuracy is
    the headline (ADR-0020); plain accuracy and confusion counts are also
    reported.

    Args:
        clf: The fitted classifier for this composite's fold.
        composite: The composite `clf` was fitted on (bands must match).
        holdout: C-15 rows with ``split == "holdout"`` for this composite's
            district-season(s). Must carry ``label``, ``district``, ``season``.

    Returns:
        ``{"per_district_season": {"<district>/<season>": {...}}, "overall":
        {...}, "n_dropped_nan": int}`` — each inner dict from `_score`
        (``n``, ``accuracy``, ``balanced_accuracy``, ``tp/tn/fp/fn``).

    Raises:
        PactError: composite bands differ from `clf.feature_bands`.
        MissingDataError: every holdout point fell on a NaN composite pixel
            (`reason_code="no_holdout_labels"`).
    """
    rows = holdout[holdout["split"] == "holdout"]
    if len(rows) == 0:
        # OBS-041: with 0 rows, `_sample_composite`'s `np.array(list(...))`
        # returns a 1-D empty array, and the `.all(axis=1)` below then raises
        # a cryptic numpy.AxisError that hides the real cause (no holdout
        # rows for this composite -- e.g. `split` never assigned, real hit:
        # T-122). Fail loud with the actual reason instead (R7).
        raise MissingDataError(
            f"mask_accuracy_report: no rows with split=='holdout' for this composite "
            f"({composite}) -- was split_holdout ever run for this label set?",
            stage=_STAGE,
            record_id=str(composite),
            reason_code="no_holdout_rows",
        )
    sampled, bands = _sample_composite(composite, rows)
    _check_bands(clf, bands, composite)

    finite = np.isfinite(sampled).all(axis=1)
    n_dropped_nan = int((~finite).sum())
    kept = rows.loc[finite]
    if len(kept) == 0:
        raise MissingDataError(
            f"mask_accuracy_report: every holdout label fell on a NaN composite "
            f"pixel ({composite}).",
            stage=_STAGE,
            record_id=str(composite),
            reason_code="no_holdout_labels",
        )

    y_pred = clf.model.predict(sampled[finite]).astype(np.int8)
    y_true = kept["label"].to_numpy(dtype=np.int8)

    per: dict[str, dict] = {}
    for (district, season), idx in kept.groupby(["district", "season"]).groups.items():
        pos = kept.index.get_indexer(idx)
        per[f"{district}/{season}"] = _score(y_true[pos], y_pred[pos])

    return {
        "per_district_season": per,
        "overall": _score(y_true, y_pred),
        "n_dropped_nan": n_dropped_nan,
    }
