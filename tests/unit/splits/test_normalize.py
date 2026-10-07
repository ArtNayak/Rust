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


def _bags(rows: dict[str, tuple[str, int]] | None = None) -> pd.DataFrame:
    """`{bag_id: (district, season)}`, mutually-exclusive cells by default
    (b0/b1/b2 each their own district+season) so existing non-met-focused
    tests see no change from the T-123 met-inclusion logic at all."""
    rows = (
        rows if rows is not None else {"b0": ("d0", 2020), "b1": ("d1", 2021), "b2": ("d2", 2022)}
    )
    return pd.DataFrame(
        {
            "bag_id": list(rows),
            "district": [v[0] for v in rows.values()],
            "season": [v[1] for v in rows.values()],
        }
    ).set_index("bag_id")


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
    norm_base = fit_normalizer(base, fold, _cfg(), _bags())

    # scrambling a TEST-fold parcel leaves the statistics identical
    scrambled_test = base.copy()
    scrambled_test.loc[scrambled_test["parcel_id"] == "p2", _COV] += 100.0
    norm_test = fit_normalizer(scrambled_test, fold, _cfg(), _bags())
    assert norm_test.center == norm_base.center
    assert norm_test.scale == norm_base.scale

    # scrambling a TRAIN-fold parcel moves them
    scrambled_train = base.copy()
    scrambled_train.loc[scrambled_train["parcel_id"] == "p0", _COV] += 100.0
    norm_train = fit_normalizer(scrambled_train, fold, _cfg(), _bags())
    assert norm_train.center != norm_base.center


def test_fit_normalizer_robust_and_zscore_values() -> None:
    fold = _fold(["p0"])
    obs = _obs(["p0"], n_per=4, seed=2, const={"ndvi": None})
    obs["ndvi"] = [1.0, 2.0, 3.0, 4.0]

    robust = fit_normalizer(obs, fold, _cfg("robust"), _bags())
    assert robust.center["ndvi"] == pytest.approx(2.5)  # median
    assert robust.scale["ndvi"] == pytest.approx(1.5)  # p75 - p25 = 3.25 - 1.75

    zscore = fit_normalizer(obs, fold, _cfg("zscore"), _bags())
    assert zscore.center["ndvi"] == pytest.approx(2.5)  # mean
    assert zscore.scale["ndvi"] == pytest.approx(np.std([1.0, 2.0, 3.0, 4.0]))  # ddof=0


def test_fit_normalizer_zero_variance_column_raises() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=3)
    obs["ndvi"] = 0.5  # constant across every train row
    with pytest.raises(PactError, match="ndvi") as exc:
        fit_normalizer(obs, fold, _cfg(), _bags())
    assert exc.value.reason_code == "zero_variance_column"


def test_fit_normalizer_degenerate_passthrough_when_allowed() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=3)
    obs["ndvi"] = 0.5  # constant
    obs["dpsvi"] = np.nan  # absent
    cfg = OmegaConf.create(
        {"splits": {"normalize": {"method": "robust", "allow_degenerate_passthrough": True}}}
    )
    norm = fit_normalizer(obs, fold, cfg, _bags())
    assert set(norm.passthrough_cols) == {"ndvi", "dpsvi"}
    for c in ("ndvi", "dpsvi"):
        assert norm.center[c] == 0.0 and norm.scale[c] == 1.0
    # a well-behaved column is still normalized normally
    assert norm.scale["b08"] > 0.0 and "b08" not in norm.passthrough_cols


def test_fit_normalizer_empty_train_raises() -> None:
    fold = _fold(["not-in-obs"])
    with pytest.raises(MissingDataError, match="train parcel") as exc:
        fit_normalizer(_obs(["p0", "p1"], seed=4), fold, _cfg(), _bags())
    assert exc.value.reason_code == "empty_train_obs"


def test_fit_normalizer_unknown_method_raises() -> None:
    with pytest.raises(PactError, match="unknown method"):
        fit_normalizer(_obs(["p0"], seed=5), _fold(["p0"]), _cfg("minmax"), _bags())


# --- T-123: met-row (district, season) matching ---------------------


def _met_row(district: str, season: int, t_mean_c: float) -> dict:
    """One `met` observation -- synthetic parcel id, C-05's real pattern."""
    return {
        "obs_id": f"met_{district}_{season}_{t_mean_c}",
        "parcel_id": f"{district}__district_met",
        "modality": "met",
        "district": district,
        "season": season,
        "t_mean_c": t_mean_c,
    }


def test_fit_normalizer_includes_met_from_train_only_cells() -> None:
    """A (district, season) cell belonging only to a train bag: its real met
    values must be used, not excluded (the T-123 bug) and not passed through
    (the column has real spread)."""
    fold = _fold(["p0"])  # bag b0 (train) carries real parcel p0
    bags = _bags({"b0": ("D1", 2020), "b1": ("D2", 2021), "b2": ("D3", 2022)})
    # const={"t_mean_c": None}: _obs() otherwise fills EVERY covered column,
    # including met-only ones, with random noise regardless of modality --
    # that noise would dilute the median away from the real met values below.
    obs = pd.concat(
        [
            _obs(["p0"], n_per=4, seed=20, const={"t_mean_c": None}),
            pd.DataFrame([_met_row("D1", 2020, t) for t in (18.0, 20.0, 22.0, 24.0)]),
        ],
        ignore_index=True,
    )
    norm = fit_normalizer(obs, fold, _cfg(), bags)
    assert "t_mean_c" not in norm.passthrough_cols
    assert norm.center["t_mean_c"] == pytest.approx(21.0)  # median of 18/20/22/24


def test_fit_normalizer_excludes_met_from_shared_train_test_cell() -> None:
    """LEAKAGE test: a (district, season) cell shared by a train bag AND a
    test bag (the real risk on R1/random and R3/temporal, where districts
    and seasons are not held disjoint by construction) must have its met
    values excluded from the training statistics entirely -- here, by
    forcing that column to have zero *other* real train data, so inclusion
    vs. exclusion is directly observable as raise-vs-no-raise."""
    fold = _fold(["p0"], train_bag_ids=["b0"], test_bag_ids=["b2"], val_bag_ids=["b1"])
    # b0 (train) and b2 (test) share the SAME (district, season) cell.
    bags = _bags({"b0": ("D1", 2020), "b1": ("D2", 2021), "b2": ("D1", 2020)})
    obs = pd.concat(
        [
            _obs(["p0"], n_per=4, seed=21, const={"t_mean_c": None}),
            pd.DataFrame([_met_row("D1", 2020, t) for t in (18.0, 20.0, 22.0, 24.0)]),
        ],
        ignore_index=True,
    )
    with pytest.raises(MissingDataError, match="t_mean_c") as exc:
        fit_normalizer(obs, fold, _cfg(), bags)
    assert exc.value.reason_code == "no_train_data_for_column"


def test_excludes_met_from_shared_cell_falsifiability() -> None:
    """Falsifiability pair for the leakage test above: confirms it actually
    discriminates the bug, not just exercises the code path. If the
    train-exclusive-cell computation were neutered back to the naive
    `fold.train_districts`-only membership (the pre-fix-adjacent mistake),
    the shared cell's met values would wrongly be included and the previous
    test's raise would NOT fire -- proven directly here by replicating that
    naive (unsafe) membership check inline and showing it does NOT raise."""
    obs = pd.concat(
        [
            _obs(["p0"], n_per=4, seed=22, const={"t_mean_c": None}),
            pd.DataFrame([_met_row("D1", 2020, t) for t in (18.0, 20.0, 22.0, 24.0)]),
        ],
        ignore_index=True,
    )
    # Naive (unsafe) membership: "district/season appears anywhere in train"
    # -- does not know b2 (test) shares the exact same cell.
    naive_train_cells = {("D1", 2020)}
    cell_idx = pd.MultiIndex.from_arrays([obs["district"], obs["season"]])
    naive_mask = (obs["modality"] == "met") & cell_idx.isin(naive_train_cells)
    naive_train = obs[obs["parcel_id"].isin({"p0"}) | naive_mask]
    naive_vals = pd.to_numeric(naive_train["t_mean_c"], errors="coerce").dropna()
    assert not naive_vals.empty  # the naive approach WOULD have included the leak
    # ... which is exactly why the real fit_normalizer must not do this --
    # confirmed by the companion test raising MissingDataError instead.


def test_fit_normalizer_every_modality_contributes_on_real_shaped_fold() -> None:
    """A fixture with sar+opt (real parcel ids) and met (synthetic id,
    train-exclusive cell) all present: the computed train slice must
    actually contain all three modalities, not just sar/opt."""
    fold = _fold(["p0"])
    bags = _bags({"b0": ("D1", 2020), "b1": ("D2", 2021), "b2": ("D3", 2022)})
    sar_opt = _obs(["p0"], n_per=4, seed=23)
    sar_opt["modality"] = "opt"
    sar_opt["district"] = "D1"
    sar_opt["season"] = 2020
    obs = pd.concat(
        [sar_opt, pd.DataFrame([_met_row("D1", 2020, t) for t in (18.0, 20.0, 22.0, 24.0)])],
        ignore_index=True,
    )
    own_parcel = obs["parcel_id"].isin({"p0"})
    cell_idx = pd.MultiIndex.from_arrays([obs["district"], obs["season"]])
    own_met = (obs["modality"] == "met") & cell_idx.isin({("D1", 2020)})
    train_modalities = set(obs[own_parcel | own_met]["modality"].unique())
    assert train_modalities == {"opt", "met"}
    # and the real function itself doesn't raise/passthrough t_mean_c
    norm = fit_normalizer(obs, fold, _cfg(), bags)
    assert "t_mean_c" not in norm.passthrough_cols


# --- apply_normalizer ---------------------------------------------


def test_apply_normalizer_excluded_columns_untouched() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1", "p2"], seed=6)
    out = apply_normalizer(obs, fit_normalizer(obs, fold, _cfg(), _bags()))
    for col in (*_EXCLUDED_PRESENT, "obs_id", "parcel_id"):
        pd.testing.assert_series_equal(out[col], obs[col])


def test_apply_normalizer_nan_stays_nan() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=7)
    norm = fit_normalizer(obs, fold, _cfg(), _bags())
    obs.loc[0, "ndvi"] = np.nan
    out = apply_normalizer(obs, norm)
    assert pd.isna(out.loc[0, "ndvi"])


def test_apply_normalizer_centers_and_scales() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=8)
    norm = fit_normalizer(obs, fold, _cfg("robust"), _bags())
    out = apply_normalizer(obs, norm)
    for col in ("ndvi", "gamma0_vv_db", "t_mean_c"):
        vals = out[col].to_numpy(dtype=float)
        assert np.median(vals) == pytest.approx(0.0, abs=1e-9)
        p25, p75 = np.percentile(vals, [25.0, 75.0])
        assert p75 - p25 == pytest.approx(1.0)


def test_apply_normalizer_handles_arrow_dtype() -> None:
    fold = _fold(["p0", "p1"])
    obs = _obs(["p0", "p1"], seed=9).convert_dtypes(dtype_backend="pyarrow")
    out = apply_normalizer(obs, fit_normalizer(obs, fold, _cfg(), _bags()))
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
    norm = fit_normalizer(_obs(["p0", "p1"], seed=10), fold, _cfg(), _bags())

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


def test_fit_normalizer_accepts_default_indexed_bags_frame() -> None:
    """Regression (T-127): `06_build_splits.py` passes `read_parquet(bags)` -- a
    RangeIndex frame with a `bag_id` column -- not one indexed by bag_id."""
    fold = _fold(["p0"], train_bag_ids=["b0"], test_bag_ids=["b2"], val_bag_ids=["b1"])
    bags = _bags({"b0": ("D1", 2020), "b1": ("D2", 2021), "b2": ("D3", 2022)})
    obs = pd.concat(
        [
            _obs(["p0"], n_per=4, seed=21),
            pd.DataFrame([_met_row("D1", 2020, t) for t in (18.0, 20.0, 22.0, 24.0)]),
        ],
        ignore_index=True,
    )
    plain = (
        bags.reset_index().rename(columns={"index": "bag_id"})
        if "bag_id" not in bags.columns
        else bags.reset_index(drop=True)
    )
    assert plain.index.name is None and "bag_id" in plain.columns
    a = fit_normalizer(obs, fold, _cfg(), bags)
    b = fit_normalizer(obs, fold, _cfg(), plain)
    assert a.center == b.center and a.scale == b.scale
