"""Unit tests for `pact.datasets.tokenize` — T-057 (M11, ADR-0008)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import torch
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError, PactError
from pact.datasets.tokenize import TokenSequence, pad_and_mask, tokenize_parcel
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.normalize import NORMALIZED_FEATURES, Normalizer

_CFG = OmegaConf.create({})
_ALL_FEATURES = [*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES]
_COV = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})


def _norm(center: float = 0.0, scale: float = 1.0) -> Normalizer:
    return Normalizer(
        regime="r4_spatiotemporal",
        fold_id=0,
        method="robust",
        center={c: center for c in _COV},
        scale={c: scale for c in _COV},
        n_train_rows=1,
        data_hash="x",
    )


def _obs(specs: list[tuple[str, float, int]], parcel: str = "p0") -> pd.DataFrame:
    """specs: (modality, tau_gdd, quality_flag) per row; feature columns get a
    per-row ramp so token slots are non-zero and distinguishable."""
    rows = []
    for i, (mod, tau, q) in enumerate(specs):
        r: dict[str, object] = {
            "obs_id": f"{parcel}_{mod}_{i}",
            "parcel_id": parcel,
            "modality": mod,
            "acquisition_time": pd.Timestamp("2021-01-01") + pd.Timedelta(days=i),
            "tau_gdd": tau,
            "quality_flag": q,
        }
        for c in _ALL_FEATURES:
            r[c] = float(i + 1)
        rows.append(r)
    return pd.DataFrame(rows)


# --- tokenize_parcel ----------------------------------------------


def test_token_count_equals_acquisition_count() -> None:
    obs = _obs([("sar", 100.0, 0), ("opt", 120.0, 0), ("sar", 140.0, 1), ("met", 110.0, 0)])
    seq = tokenize_parcel(obs, _CFG, _norm())
    assert len(seq) == len(obs) == 4
    assert seq.features.shape == (4, 28)


def test_no_interpolation_across_tau_gap() -> None:
    # a 600-GDD gap between two SAR acquisitions stays a gap — no filled tokens
    obs = _obs([("sar", 100.0, 0), ("sar", 700.0, 0)])
    seq = tokenize_parcel(obs, _CFG, _norm())
    assert len(seq) == 2
    assert torch.equal(seq.tau, torch.tensor([100.0, 700.0]))


def test_tau_monotonic_within_modality() -> None:
    obs = _obs([("sar", 300.0, 0), ("opt", 90.0, 0), ("sar", 100.0, 0), ("opt", 200.0, 0)])
    seq = tokenize_parcel(obs, _CFG, _norm())
    for code in seq.modality.unique().tolist():
        tau_m = seq.tau[seq.modality == code]
        assert torch.all(tau_m[1:] > tau_m[:-1])


def test_features_are_normalized_and_tau_is_not() -> None:
    obs = _obs([("opt", 150.0, 0)])
    raw_ndvi = float(obs.loc[0, "ndvi"])
    seq = tokenize_parcel(obs, _CFG, _norm(center=5.0, scale=2.0))
    ndvi_slot = OPT_FEATURES.index("ndvi")
    assert seq.features[0, ndvi_slot].item() == pytest.approx((raw_ndvi - 5.0) / 2.0)
    assert seq.tau[0].item() == pytest.approx(150.0)  # Normalizer never touches tau


def test_per_modality_feature_slots() -> None:
    obs = _obs([("sar", 100.0, 0), ("opt", 110.0, 0), ("met", 120.0, 0)])
    seq = tokenize_parcel(obs, _CFG, _norm())
    sar = seq.features[seq.modality == 0][0]
    opt = seq.features[seq.modality == 1][0]
    met = seq.features[seq.modality == 2][0]
    assert torch.all(sar[len(SAR_FEATURES) :] == 0) and torch.any(sar[: len(SAR_FEATURES)] != 0)
    assert torch.all(met[len(MET_FEATURES) :] == 0) and torch.any(met[: len(MET_FEATURES)] != 0)
    assert torch.all(opt != 0)  # OPT fills all 28 slots


def test_modality_and_quality_codes() -> None:
    obs = _obs([("sar", 100.0, 0), ("opt", 110.0, 1), ("met", 120.0, 2)])
    seq = tokenize_parcel(obs, _CFG, _norm())
    order = seq.modality.tolist()  # met=2, opt=1, sar=0 after the stable sort
    assert order == [2, 1, 0]
    assert seq.quality.tolist() == [2, 1, 0]


def test_null_tau_raises() -> None:
    obs = _obs([("sar", 100.0, 0), ("opt", np.nan, 0)])
    with pytest.raises(MissingDataError, match="unanchored") as exc:
        tokenize_parcel(obs, _CFG, _norm())
    assert exc.value.reason_code == "unanchored_observation"


def test_multi_parcel_obs_raises() -> None:
    obs = pd.concat(
        [_obs([("sar", 100.0, 0)], parcel="p0"), _obs([("sar", 100.0, 0)], parcel="p1")]
    )
    with pytest.raises(PactError, match="spans 2 parcels"):
        tokenize_parcel(obs, _CFG, _norm())


def test_missing_column_raises() -> None:
    obs = _obs([("sar", 100.0, 0)]).drop(columns=["quality_flag"])
    with pytest.raises(PactError, match="missing column") as exc:
        tokenize_parcel(obs, _CFG, _norm())
    assert exc.value.reason_code == "missing_obs_columns"


def test_unknown_modality_raises() -> None:
    obs = _obs([("radar", 100.0, 0)])
    with pytest.raises(PactError, match="unknown modality"):
        tokenize_parcel(obs, _CFG, _norm())


def test_empty_obs_raises() -> None:
    obs = _obs([]).reindex(
        columns=[
            "obs_id",
            "parcel_id",
            "modality",
            "acquisition_time",
            "tau_gdd",
            "quality_flag",
            *_ALL_FEATURES,
        ]
    )
    with pytest.raises(MissingDataError, match="no rows"):
        tokenize_parcel(obs, _CFG, _norm())


def test_nan_feature_passes_through() -> None:
    obs = _obs([("opt", 150.0, 1)])
    obs.loc[0, "self_resid_ndvi"] = np.nan  # C-05 permits NaN in residual columns
    seq = tokenize_parcel(obs, _CFG, _norm())
    assert torch.isnan(seq.features).any()  # never zero-filled


def test_arrow_dtype_obs() -> None:
    obs = _obs([("sar", 100.0, 0), ("opt", 120.0, 0)]).convert_dtypes(dtype_backend="pyarrow")
    seq = tokenize_parcel(obs, _CFG, _norm())
    assert len(seq) == 2


# --- pad_and_mask -----------------------------------------------


def _seq(n: int) -> TokenSequence:
    return tokenize_parcel(_obs([("sar", 100.0 + i, 0) for i in range(n)]), _CFG, _norm())


def test_pad_and_mask_ragged() -> None:
    feats, mask = pad_and_mask([_seq(5), _seq(12), _seq(1)], max_len=128)
    assert feats.shape == (3, 128, 28)
    assert mask.sum(dim=1).tolist() == [5, 12, 1]
    assert torch.all(feats[0, 5:] == 0)  # padded tail is exactly zero


def test_pad_and_mask_exceeds_max_len_raises() -> None:
    with pytest.raises(PactError, match="exceed max_len") as exc:
        pad_and_mask([_seq(200)], max_len=128)
    assert exc.value.reason_code == "sequence_exceeds_max_len"


def test_pad_and_mask_empty_raises() -> None:
    with pytest.raises(PactError, match="no sequences"):
        pad_and_mask([], max_len=128)


def test_pad_and_mask_nan_preserved() -> None:
    obs = _obs([("opt", 150.0, 1)])
    obs.loc[0, "self_resid_ndvi"] = np.nan
    feats, mask = pad_and_mask([tokenize_parcel(obs, _CFG, _norm())], max_len=8)
    assert torch.isnan(feats[0, 0]).any()
    assert mask[0].tolist() == [True, False, False, False, False, False, False, False]
