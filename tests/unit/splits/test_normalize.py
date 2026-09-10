"""Unit tests for `pact.splits.normalize` — T-115 (M12, ADR-0018 control 6)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError, PactError
from pact.core.paths import Paths
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.normalize import (
    NORMALIZE_EXCLUDED,
    NORMALIZED_FEATURES,
    apply_normalizer,
    fit_normalizer,
    load_normalizer,
    write_normalizer,
)
from pact.splits.regimes import Fold

_COV = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})
_EXCLUDED_PRESENT = (
    "tau_gdd",
    "days_since_sowing",
    "relative_orbit",
    "pass_direction_code",
    "layover_shadow_frac",
    "valid_pixel_frac",
    "peer_resid_ndvi",
    "peer_resid_ndre",
    "self_resid_ndvi",
    "peer_resid_gamma0_vv_db",
    "peer_resid_gamma0_vh_db",
)


def _cfg(method: str = "robust"):
    return OmegaConf.create({"splits": {"normalize": {"method": method}}})


def _fold(train_parcel_ids: list[str], **overrides) -> Fold:
    base = dict(
        regime="r4_spatiotemporal",
        fold_id=0,
        seed=42,
        train_bag_ids=["b0"],
        val_bag_ids=["b1"],
        test_bag_ids=["b2"],
        train_districts=["d0"],
        test_districts=["d1"],
        train_seasons=[2020],
        test_seasons=[2021],
        train_parcel_ids=train_parcel_ids,
        group_assignment={"b0": "g0", "b1": "g0", "b2": "g1"},
        created_at="2026-09-07T00:00:00+00:00",
        config_hash="cfg",
        data_hash="dat",
    )
    base.update(overrides)
    return Fold(**base)


def _obs(
    parcels: list[str], n_per: int = 4, seed: int = 0, const: dict | None = None
) -> pd.DataFrame:
    """`n_per` rows per parcel; every covered column filled with a varied
    spread (so no column is degenerate), every excluded column a constant."""
    rng = np.random.default_rng(seed)
    rows = []
    for pid in parcels:
        for _ in range(n_per):
            r: dict[str, object] = {"parcel_id": pid}
            for c in _COV:
                r[c] = float(rng.normal(10.0, 3.0))
            for c in _EXCLUDED_PRESENT:
                r[c] = 0.25
            if const:
                r.update(const)
            rows.append(r)
    df = pd.DataFrame(rows)
    df.insert(0, "obs_id", [f"o{i}" for i in range(len(df))])
    return df


# --- column scope ---------------------------------------------------


def test_features_partition_schema() -> None:
    feature_cols = {*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES}
    covered = set(_COV)
    assert covered.isdisjoint(NORMALIZE_EXCLUDED)
    assert covered | (NORMALIZE_EXCLUDED & feature_cols) == feature_cols
    # residuals + tau are excluded and never normalized
    for col in (
        "peer_resid_ndvi",
        "peer_resid_ndre",
        "self_resid_ndvi",
        "peer_resid_gamma0_vv_db",
        "peer_resid_gamma0_vh_db",
        "tau_gdd",
    ):
        assert col in NORMALIZE_EXCLUDED
        assert col not in covered


# --- fit_normalizer ------------------------------------------------


def test_fit_normalizer_uses_train_parcels_only() -> None:
    fold = _fold(["p0", "p1"])
    base = _obs(["p0", "p1", "p2"], seed=1)
    norm_base = fit_normalizer(base, fold, _cfg())

    # scrambling a TEST-fold parcel leaves the statistics identical
    scrambled_test = base.copy()
    scrambled_test.loc[scrambled_test["parcel_id"] == "p2", _COV] += 100.0
    norm_test = fit_normalizer(scrambled_test, fold, _cfg())
    assert norm_test.center == norm_base.center
    assert norm_test.scale == norm_base.scale

    # scrambling a TRAIN-fold parcel moves them
    scrambled_train = base.copy()
    scrambled_train.loc[scrambled_train["parcel_id"] == "p0", _COV] += 100.0
    norm_train = fit_normalizer(scrambled_train, fold, _cfg())
    assert norm_train.center != norm_base.center


def test_fit_normalizer_robust_and_zscore_values() -> None:
    fold = _fold(["p0"])
    obs = _obs(["p0"], n_per=4, seed=2, const={"ndvi": None})
    obs["ndvi"] = [1.0, 2.0, 3.0, 4.0]

    robust = fit_normalizer(obs, fold, _cfg("robust"))
    assert robust.center["ndvi"] == pytest.approx(2.5)  # median
    assert robust.scale["ndvi"] == pytest.approx(1.5)  # p75 - p25 = 3.25 - 1.75

    zscore = fit_normalizer(obs, fold, _cfg("zscore"))
    assert zscore.center["ndvi"] == pytest.approx(2.5)  # mean
    assert zscore.scale["ndvi"] == pytest.approx(np.std([1.0, 2.0, 3.0, 4.0]))  # ddof=0


def test_fit_normalizer_zero_variance_column_raises() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=3)
    obs["ndvi"] = 0.5  # constant across every train row
    with pytest.raises(PactError, match="ndvi") as exc:
        fit_normalizer(obs, fold, _cfg())
    assert exc.value.reason_code == "zero_variance_column"


def test_fit_normalizer_degenerate_passthrough_when_allowed() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=3)
    obs["ndvi"] = 0.5  # constant
    obs["dpsvi"] = np.nan  # absent
    cfg = OmegaConf.create(
        {"splits": {"normalize": {"method": "robust", "allow_degenerate_passthrough": True}}}
    )
    norm = fit_normalizer(obs, fold, cfg)
    assert set(norm.passthrough_cols) == {"ndvi", "dpsvi"}
    for c in ("ndvi", "dpsvi"):
        assert norm.center[c] == 0.0 and norm.scale[c] == 1.0
    # a well-behaved column is still normalized normally
    assert norm.scale["b08"] > 0.0 and "b08" not in norm.passthrough_cols


def test_fit_normalizer_empty_train_raises() -> None:
    fold = _fold(["not-in-obs"])
    with pytest.raises(MissingDataError, match="train parcel") as exc:
        fit_normalizer(_obs(["p0", "p1"], seed=4), fold, _cfg())
    assert exc.value.reason_code == "empty_train_obs"


def test_fit_normalizer_unknown_method_raises() -> None:
    with pytest.raises(PactError, match="unknown method"):
        fit_normalizer(_obs(["p0"], seed=5), _fold(["p0"]), _cfg("minmax"))


# --- apply_normalizer ---------------------------------------------


def test_apply_normalizer_excluded_columns_untouched() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1", "p2"], seed=6)
    out = apply_normalizer(obs, fit_normalizer(obs, fold, _cfg()))
    for col in (*_EXCLUDED_PRESENT, "obs_id", "parcel_id"):
        pd.testing.assert_series_equal(out[col], obs[col])


def test_apply_normalizer_nan_stays_nan() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=7)
    norm = fit_normalizer(obs, fold, _cfg())
    obs.loc[0, "ndvi"] = np.nan
    out = apply_normalizer(obs, norm)
    assert pd.isna(out.loc[0, "ndvi"])


def test_apply_normalizer_centers_and_scales() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=8)
    norm = fit_normalizer(obs, fold, _cfg("robust"))
    out = apply_normalizer(obs, norm)
    for col in ("ndvi", "gamma0_vv_db", "t_mean_c"):
        vals = out[col].to_numpy(dtype=float)
        assert np.median(vals) == pytest.approx(0.0, abs=1e-9)
        p25, p75 = np.percentile(vals, [25.0, 75.0])
        assert p75 - p25 == pytest.approx(1.0)


def test_apply_normalizer_handles_arrow_dtype() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=9).convert_dtypes(dtype_backend="pyarrow")
    out = apply_normalizer(obs, fit_normalizer(obs, fold, _cfg()))
    assert out["ndvi"].notna().all()


# --- C-16 disk round-trip ---------------------------------------


def test_normalizer_json_roundtrip(tmp_path) -> None:
    paths = Paths(
        raw=tmp_path / "raw",
        interim=tmp_path / "interim",
        processed=tmp_path / "processed",
        featurestore=tmp_path / "fs",
        quarantine=tmp_path / "q",
        outputs=tmp_path / "out",
        runs=tmp_path / "runs",
    )
    fold = _fold(["p0", "p1"])
    norm = fit_normalizer(_obs(["p0", "p1"], seed=10), fold, _cfg())

    p = write_normalizer(norm, paths)
    assert p.name == "normalizer.json"
    assert load_normalizer(fold.regime, fold.fold_id, paths) == norm

    import json

    on_disk = json.loads(p.read_text())
    assert set(on_disk) == {
        "regime",
        "fold_id",
        "method",
        "center",
        "scale",
        "n_train_rows",
        "data_hash",
        "passthrough_cols",
    }
    assert on_disk["passthrough_cols"] == []  # production fit — nothing degenerate
    assert set(on_disk["center"]) == set(on_disk["scale"]) == set(_COV)
    assert min(on_disk["scale"].values()) > 0
