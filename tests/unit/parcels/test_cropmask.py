"""Unit tests for `pact.parcels.cropmask` — T-039 (OBS-022 slice)."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import xarray as xr
from omegaconf import OmegaConf
from rasterio.transform import from_origin, xy
from shapely.geometry import Point

from pact.core.exceptions import MissingDataError, PactError
from pact.parcels import cropmask
from pact.parcels.cropmask import (
    fit_wheat_classifier,
    mask_accuracy_report,
    predict_wheat_mask,
)
from pact.preprocess_optical import chain

# Composite in EPSG:4326 so label points (also 4326) need no reprojection.
_TRANSFORM = from_origin(west=70.0, north=20.0, xsize=0.001, ysize=0.001)
_CRS = "EPSG:4326"
_CFG = OmegaConf.create(
    {
        "seed": 42,
        "cropmask": {"low_confidence_label_weight": 0.1, "n_estimators": 200, "max_depth": None},
    }
)


def _write_composite(path: Path, ndvi: np.ndarray) -> None:
    das = {"ndvi": xr.DataArray(ndvi.astype(np.float32), dims=("y", "x"))}
    chain._write_interim_geotiff(path, das, _CRS, _TRANSFORM)


def _labels(rows: list[dict]) -> gpd.GeoDataFrame:
    """rows: {r, c, label, label_confidence, fold, split}."""
    recs = []
    for i, rr in enumerate(rows):
        x, y = xy(_TRANSFORM, rr["r"], rr["c"])
        recs.append(
            {
                "label_id": f"t_{i}",
                "state": "Karnataka",
                "district": rr.get("district", "Dharwad"),
                "season": rr.get("season", 2019),
                "geometry": Point(x, y),
                "label": rr["label"],
                "label_source": "claude_visual_review",
                "label_confidence_note": None,
                "label_confidence": rr["label_confidence"],
                "crop_raw": None,
                "ndvi": None,
                "split": rr.get("split", "train"),
                "fold": rr["fold"],
            }
        )
    return gpd.GeoDataFrame(recs, geometry="geometry", crs=_CRS)


# 60x60, one NDVI band. Left third is dense wheat, the rest is bare/sparse
# Rabi cover whose NDVI ranges 0.05-0.30 -- the "contested" band at cols
# 24-35 is drawn from the SAME bare distribution (it really is non-wheat),
# it just sits at the high end where a tired reviewer might call it wheat.
_RNG = np.random.default_rng(0)


def _grid_ndvi() -> np.ndarray:
    ndvi = _RNG.uniform(0.05, 0.30, size=(60, 60)).astype(np.float32)
    ndvi[:, :20] = _RNG.uniform(0.60, 0.90, size=(60, 20)).astype(np.float32)
    return ndvi


def _clean_rows(conf_for_contested: str) -> list[dict]:
    rng = np.random.default_rng(1)
    rows: list[dict] = []
    for _ in range(40):
        rows.append(
            {
                "r": int(rng.integers(60)),
                "c": int(rng.integers(20)),
                "label": 1,
                "label_confidence": "high",
                "fold": 0,
            }  # clean wheat
        )
        rows.append(
            {
                "r": int(rng.integers(60)),
                "c": int(rng.integers(38, 60)),
                "label": 0,
                "label_confidence": "high",
                "fold": 0,
            }  # clean bare
        )
    # 12 contested points: TRUE class bare, MISLABELLED wheat
    for _ in range(12):
        rows.append(
            {
                "r": int(rng.integers(60)),
                "c": int(rng.integers(24, 36)),
                "label": 1,
                "label_confidence": conf_for_contested,
                "fold": 0,
            }
        )
    return rows


def test_fit_wheat_classifier_low_confidence_labels_have_less_influence(tmp_path: Path) -> None:
    # OBS-022 acceptance test. The contested region is truly bare; its training
    # points are mislabelled wheat. Down-weighting them (label_confidence="low")
    # must corrupt the fit less than trusting them fully -- measured as accuracy
    # on held-out contested pixels (true label 0).
    composite = tmp_path / "composite.tif"
    grid = _grid_ndvi()
    _write_composite(composite, grid)

    clf_high = fit_wheat_classifier(composite, _labels(_clean_rows("high")), fold_id=99, cfg=_CFG)
    clf_low = fit_wheat_classifier(composite, _labels(_clean_rows("low")), fold_id=99, cfg=_CFG)

    probe = grid[:, 24:36].reshape(-1, 1).astype(np.float64)  # every contested pixel, true label 0
    acc_high = (clf_high.model.predict(probe) == 0).mean()
    acc_low = (clf_low.model.predict(probe) == 0).mean()

    assert acc_low > acc_high + 0.1
    assert clf_low.n_train_low_confidence == 12
    assert clf_high.n_train_low_confidence == 0


def test_fit_wheat_classifier_deterministic_under_fixed_seed(tmp_path: Path) -> None:
    composite = tmp_path / "composite.tif"
    _write_composite(composite, _grid_ndvi())
    rows = _clean_rows("low")

    a = fit_wheat_classifier(composite, _labels(rows), fold_id=99, cfg=_CFG)
    b = fit_wheat_classifier(composite, _labels(rows), fold_id=99, cfg=_CFG)

    probe = np.linspace(0.0, 1.0, 20).reshape(-1, 1)
    assert np.array_equal(a.model.predict_proba(probe), b.model.predict_proba(probe))


def test_fit_wheat_classifier_excludes_held_out_fold(tmp_path: Path) -> None:
    composite = tmp_path / "composite.tif"
    _write_composite(composite, _grid_ndvi())
    rows = [
        {"r": 0, "c": 2, "label": 1, "label_confidence": "high", "fold": 0},
        {"r": 3, "c": 2, "label": 1, "label_confidence": "high", "fold": 0},
        {"r": 6, "c": 25, "label": 0, "label_confidence": "high", "fold": 0},
        {"r": 9, "c": 25, "label": 0, "label_confidence": "high", "fold": 1},  # held out
        {
            "r": 12,
            "c": 25,
            "label": 0,
            "label_confidence": "high",
            "fold": 0,
            "split": "holdout",
        },  # reserved
    ]
    clf = fit_wheat_classifier(composite, _labels(rows), fold_id=1, cfg=_CFG)
    assert clf.n_train == 3  # fold-1 row and the holdout row both excluded


def test_fit_wheat_classifier_raises_without_fold_column(tmp_path: Path) -> None:
    composite = tmp_path / "composite.tif"
    _write_composite(composite, _grid_ndvi())
    labels = _labels([{"r": 0, "c": 2, "label": 1, "label_confidence": "high", "fold": 0}])
    with pytest.raises(PactError, match="fold"):
        fit_wheat_classifier(composite, labels.drop(columns=["fold"]), fold_id=0, cfg=_CFG)


def test_fit_wheat_classifier_drops_nan_pixel_labels(tmp_path: Path) -> None:
    ndvi = _grid_ndvi()
    ndvi[0, 2] = np.nan  # a clean-wheat training point will land here
    composite = tmp_path / "composite.tif"
    _write_composite(composite, ndvi)
    rows = [
        {"r": 0, "c": 2, "label": 1, "label_confidence": "high", "fold": 0},  # on the NaN pixel
        {"r": 3, "c": 2, "label": 1, "label_confidence": "high", "fold": 0},
        {"r": 6, "c": 25, "label": 0, "label_confidence": "high", "fold": 0},
    ]
    clf = fit_wheat_classifier(composite, _labels(rows), fold_id=99, cfg=_CFG)
    assert clf.n_dropped_nan == 1
    assert clf.n_train == 2


def test_fit_wheat_classifier_raises_when_no_train_rows(tmp_path: Path) -> None:
    composite = tmp_path / "composite.tif"
    _write_composite(composite, _grid_ndvi())
    rows = [{"r": 0, "c": 2, "label": 1, "label_confidence": "high", "fold": 5}]
    with pytest.raises(MissingDataError):
        fit_wheat_classifier(composite, _labels(rows), fold_id=5, cfg=_CFG)


# --- T-039 completion: predict_wheat_mask, mask_accuracy_report, leakage/refit ---


def _clean_only_rows() -> list[dict]:
    """Correctly-labelled wheat / bare points only — no contested mislabels."""
    rng = np.random.default_rng(1)
    rows: list[dict] = []
    for _ in range(40):
        rows.append(
            {
                "r": int(rng.integers(60)),
                "c": int(rng.integers(18)),
                "label": 1,
                "label_confidence": "high",
                "fold": 0,
            }
        )
        rows.append(
            {
                "r": int(rng.integers(60)),
                "c": int(rng.integers(40, 60)),
                "label": 0,
                "label_confidence": "high",
                "fold": 0,
            }
        )
    return rows


def _fitted(tmp_path: Path) -> tuple[object, np.ndarray]:
    composite = tmp_path / "composite.tif"
    grid = _grid_ndvi()
    _write_composite(composite, grid)
    clf = fit_wheat_classifier(composite, _labels(_clean_only_rows()), fold_id=99, cfg=_CFG)
    return clf, grid


def test_predict_wheat_mask_shape_and_class_regions(tmp_path: Path) -> None:
    clf, grid = _fitted(tmp_path)
    composite = tmp_path / "composite.tif"
    mask = predict_wheat_mask(clf, composite)

    assert mask.shape == grid.shape
    assert set(np.unique(mask)).issubset({0, 1})
    assert mask[:, :20].mean() > 0.9  # wheat third
    assert (mask[:, 38:] == 0).mean() > 0.9  # clean bare region


def test_predict_wheat_mask_row_tiling_matches_untiled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # predict_wheat_mask row-tiles the raster (a full district is ~10^7 px);
    # force a 1-row tile so the tile loop runs many iterations incl. NaN rows,
    # and check the result is identical to a single-tile pass.
    clf, grid = _fitted(tmp_path)
    composite = tmp_path / "composite.tif"

    untiled = predict_wheat_mask(clf, composite)
    monkeypatch.setattr(cropmask, "_PREDICT_TILE_TARGET_CELLS", 1)
    tiled = predict_wheat_mask(clf, composite)

    np.testing.assert_array_equal(tiled, untiled)


def test_predict_wheat_mask_flags_nan_pixels(tmp_path: Path) -> None:
    clf, _ = _fitted(tmp_path)
    grid = _grid_ndvi()
    grid[5, 5] = np.nan
    composite = tmp_path / "with_nan.tif"
    _write_composite(composite, grid)

    mask = predict_wheat_mask(clf, composite)
    assert mask[5, 5] == -1
    assert (mask == -1).sum() == 1


def test_predict_wheat_mask_raises_on_band_mismatch(tmp_path: Path) -> None:
    clf, _ = _fitted(tmp_path)
    other = tmp_path / "evi.tif"
    das = {"evi": xr.DataArray(_grid_ndvi(), dims=("y", "x"))}
    chain._write_interim_geotiff(other, das, _CRS, _TRANSFORM)
    with pytest.raises(PactError, match="band"):
        predict_wheat_mask(clf, other)


def _holdout_rows() -> gpd.GeoDataFrame:
    rng = np.random.default_rng(7)
    recs = []
    combos = [("Dharwad", 2019), ("Gadag", 2019)]
    for i in range(60):
        district, season = combos[i % 2]
        wheat = i % 2 == 0  # Dharwad rows wheat, Gadag rows bare -- clean separation
        r = int(rng.integers(60))
        c = int(rng.integers(0, 18)) if wheat else int(rng.integers(40, 60))
        x, y = xy(_TRANSFORM, r, c)
        recs.append(
            {
                "label_id": f"h_{i}",
                "state": "Karnataka",
                "district": district,
                "season": season,
                "geometry": Point(x, y),
                "label": 1 if wheat else 0,
                "label_source": "claude_visual_review",
                "label_confidence_note": None,
                "label_confidence": "high",
                "crop_raw": None,
                "ndvi": None,
                "split": "holdout",
                "fold": 0,
            }
        )
    return gpd.GeoDataFrame(recs, geometry="geometry", crs=_CRS)


def test_mask_accuracy_report_per_district_season(tmp_path: Path) -> None:
    clf, _ = _fitted(tmp_path)
    composite = tmp_path / "composite.tif"
    report = mask_accuracy_report(clf, composite, _holdout_rows())

    per = report["per_district_season"]
    assert set(per) == {"Dharwad/2019", "Gadag/2019"}
    assert report["n_dropped_nan"] == 0
    for group in (*per.values(), report["overall"]):
        assert 0.0 <= group["accuracy"] <= 1.0
        assert group["tp"] + group["tn"] + group["fp"] + group["fn"] == group["n"]
    assert per["Dharwad/2019"]["n"] + per["Gadag/2019"]["n"] == report["overall"]["n"] == 60
    assert report["overall"]["balanced_accuracy"] > 0.9  # clean synthetic separation


def test_mask_accuracy_report_drops_nan_holdout_points(tmp_path: Path) -> None:
    clf, _ = _fitted(tmp_path)
    grid = _grid_ndvi()
    rows = _holdout_rows()
    # blank out the pixel under the first holdout point
    first = rows.iloc[0].geometry
    from rasterio.transform import rowcol

    r, c = rowcol(_TRANSFORM, first.x, first.y)
    grid[r, c] = np.nan
    composite = tmp_path / "hnan.tif"
    _write_composite(composite, grid)

    report = mask_accuracy_report(clf, composite, rows)
    assert report["n_dropped_nan"] == 1
    assert report["overall"]["n"] == 59


def test_mask_accuracy_report_raises_when_all_holdout_nan(tmp_path: Path) -> None:
    clf, _ = _fitted(tmp_path)
    grid = np.full((60, 60), np.nan, dtype=np.float32)
    composite = tmp_path / "allnan.tif"
    _write_composite(composite, grid)
    with pytest.raises(MissingDataError):
        mask_accuracy_report(clf, composite, _holdout_rows())


def test_mask_accuracy_report_raises_clearly_when_no_holdout_rows(tmp_path: Path) -> None:
    """OBS-041 regression (T-122, real hit): a label set with no `split ==
    "holdout"` rows (e.g. `split_holdout` never run for a newly-added
    district) must fail loud with a clear reason, not a bare numpy
    AxisError from `_sample_composite` getting a 0-length input.
    """
    clf, _ = _fitted(tmp_path)
    composite = tmp_path / "composite.tif"
    _write_composite(composite, _grid_ndvi())
    rows = _holdout_rows().copy()
    rows["split"] = "train"  # no row has split == "holdout"

    with pytest.raises(MissingDataError) as exc_info:
        mask_accuracy_report(clf, composite, rows)
    assert exc_info.value.reason_code == "no_holdout_rows"


def test_refit_per_fold_excludes_only_that_fold(tmp_path: Path) -> None:
    composite = tmp_path / "composite.tif"
    _write_composite(composite, _grid_ndvi())
    rng = np.random.default_rng(2)
    rows: list[dict] = []
    for _ in range(60):
        fold = int(rng.integers(3))
        wheat = bool(rng.integers(2))
        rows.append(
            {
                "r": int(rng.integers(60)),
                "c": int(rng.integers(20)) if wheat else int(rng.integers(38, 60)),
                "label": 1 if wheat else 0,
                "label_confidence": "high",
                "fold": fold,
            }
        )
    labels = _labels(rows)
    non_holdout = labels  # nothing is holdout here

    clf0 = fit_wheat_classifier(composite, labels, fold_id=0, cfg=_CFG)
    clf1 = fit_wheat_classifier(composite, labels, fold_id=1, cfg=_CFG)

    assert clf0.fold_id == 0 and clf1.fold_id == 1
    assert clf0.n_train == int((non_holdout["fold"] != 0).sum())
    assert clf1.n_train == int((non_holdout["fold"] != 1).sum())
    assert clf0.n_train != len(labels)  # genuinely refit per fold, not refit-once


def test_classifier_never_sees_held_out_fold_labels(tmp_path: Path) -> None:
    # DoD leakage test: adding garbage rows in the held-out fold must not change
    # the fit at all -- proof they never enter it.
    composite = tmp_path / "composite.tif"
    grid = _grid_ndvi()
    _write_composite(composite, grid)
    base = _clean_rows("high")  # all fold 0
    clf_a = fit_wheat_classifier(composite, _labels(base), fold_id=7, cfg=_CFG)

    garbage = [
        {"r": int(i % 60), "c": int(i % 20), "label": 0, "label_confidence": "high", "fold": 7}
        for i in range(60)  # label 0 dumped inside the wheat third, held-out fold
    ]
    clf_b = fit_wheat_classifier(composite, _labels(base + garbage), fold_id=7, cfg=_CFG)

    probe = np.linspace(0.0, 1.0, 25).reshape(-1, 1)
    assert np.array_equal(clf_a.model.predict_proba(probe), clf_b.model.predict_proba(probe))
    assert clf_a.n_train == clf_b.n_train


def test_lodo_multi_composite_samples_each_label_from_its_own_cell(tmp_path: Path) -> None:
    # ADR-0006 3rd amendment (T-120): a leave-one-district-out mask trains on
    # several districts, each with its own composite. `district` == `fold` index
    # here: Dharwad=0, Bagalkot=1, Gadag=2.
    wheat, bare = _grid_ndvi(), _RNG.uniform(0.05, 0.30, size=(60, 60)).astype(np.float32)
    comps = {
        ("Dharwad", 2019): tmp_path / "Dharwad_2019.tif",
        ("Bagalkot", 2019): tmp_path / "Bagalkot_2019.tif",
        ("Gadag", 2019): tmp_path / "Gadag_2019.tif",
    }
    _write_composite(comps[("Dharwad", 2019)], wheat)
    _write_composite(comps[("Bagalkot", 2019)], wheat)
    _write_composite(comps[("Gadag", 2019)], bare)

    rng = np.random.default_rng(5)
    rows: list[dict] = []
    for district, fold in (("Dharwad", 0), ("Bagalkot", 1), ("Gadag", 2)):
        for _ in range(40):
            w = bool(rng.integers(2))
            rows.append(
                {
                    "r": int(rng.integers(60)),
                    "c": int(rng.integers(20)) if w else int(rng.integers(38, 60)),
                    "label": 1 if w else 0,
                    "label_confidence": "high",
                    "fold": fold,
                    "district": district,
                    "season": 2019,
                }
            )
    labels = _labels(rows)

    # hold out Dharwad (fold 0): trains on Bagalkot + Gadag only
    clf = fit_wheat_classifier(comps, labels, fold_id=0, cfg=_CFG)
    assert clf.fold_id == 0
    assert clf.n_train == 80  # 40 Bagalkot + 40 Gadag, 0 Dharwad

    # garbage in the held-out district must not move the fit (leakage proof)
    garbage = [
        {
            "r": i % 60,
            "c": i % 20,
            "label": 0,
            "label_confidence": "high",
            "fold": 0,
            "district": "Dharwad",
            "season": 2019,
        }
        for i in range(60)
    ]
    clf_b = fit_wheat_classifier(comps, _labels(rows + garbage), fold_id=0, cfg=_CFG)
    probe = np.linspace(0.0, 1.0, 25).reshape(-1, 1)
    assert np.array_equal(clf.model.predict_proba(probe), clf_b.model.predict_proba(probe))
