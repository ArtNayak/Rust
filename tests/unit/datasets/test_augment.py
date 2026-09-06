"""Unit tests for `pact.datasets.augment` — T-059 (M11)."""

from __future__ import annotations

import numpy as np
import pytest
import torch
from omegaconf import OmegaConf

from pact.datasets.augment import (
    augment_sequence,
    modality_dropout,
    radiometric_jitter,
    speckle_perturb,
    tau_jitter,
    temporal_subsample,
)
from pact.datasets.tokenize import TokenSequence

_CFG = OmegaConf.create(
    {
        "datasets": {
            "augment": {
                "enabled": True,
                "temporal_keep_frac": 0.7,
                "tau_jitter_sigma_gdd": 30.0,
                "modality_dropout_p": 0.15,
            }
        }
    }
)


def _seq(mods: list[str], taus: list[float]) -> TokenSequence:
    code = {"sar": 0, "opt": 1, "met": 2}
    n = len(mods)
    return TokenSequence(
        features=torch.arange(n * 28, dtype=torch.float32).reshape(n, 28),
        modality=torch.tensor([code[m] for m in mods], dtype=torch.int64),
        tau=torch.tensor(taus, dtype=torch.float32),
        quality=torch.zeros(n, dtype=torch.int64),
        available=torch.ones(n, dtype=torch.bool),
        parcel_id="p0",
    )


def _equal(a: TokenSequence, b: TokenSequence) -> bool:
    return (
        torch.equal(a.features, b.features)
        and torch.equal(a.modality, b.modality)
        and torch.equal(a.tau, b.tau)
        and torch.equal(a.quality, b.quality)
        and torch.equal(a.available, b.available)
        and a.parcel_id == b.parcel_id
    )


# --- augment_sequence: the no-op-at-eval DoD ------------------------


def test_augment_sequence_noop_on_eval() -> None:
    seq = _seq(["sar", "sar", "opt", "met"], [100.0, 200.0, 150.0, 120.0])
    for split in ("val", "test"):
        out = augment_sequence(seq, split, _CFG, np.random.default_rng(0))
        assert _equal(out, seq)


def test_augment_sequence_noop_when_disabled() -> None:
    seq = _seq(["sar", "opt"], [100.0, 150.0])
    cfg = OmegaConf.merge(_CFG, {"datasets": {"augment": {"enabled": False}}})
    assert _equal(augment_sequence(seq, "train", cfg, np.random.default_rng(0)), seq)


def test_augment_sequence_changes_on_train() -> None:
    seq = _seq(["sar"] * 6 + ["opt"] * 6, list(range(12)))
    cfg = OmegaConf.merge(_CFG, {"datasets": {"augment": {"temporal_keep_frac": 0.5}}})
    out = augment_sequence(seq, "train", cfg, np.random.default_rng(1))
    assert len(out) < len(seq)  # subsampled


def test_augment_sequence_seed_reproducible() -> None:
    seq = _seq(["sar"] * 5 + ["opt"] * 5, list(range(10)))
    a = augment_sequence(seq, "train", _CFG, np.random.default_rng(7))
    b = augment_sequence(seq, "train", _CFG, np.random.default_rng(7))
    assert _equal(a, b)


# --- speckle_perturb: consistent with the number of looks ----------


@pytest.mark.parametrize("looks", [2.0, 8.0])
def test_speckle_perturb_consistent_with_looks(looks: float) -> None:
    sar = torch.zeros(200_000)  # dB
    out = speckle_perturb(sar, looks, np.random.default_rng(0))
    g = 10.0 ** (out.numpy() / 10.0)  # recover the multiplicative factor
    assert abs(g.mean() - 1.0) < 0.01
    assert abs(g.var() - 1.0 / looks) < 0.1 / looks  # within 10%


def test_speckle_perturb_seed_reproducible() -> None:
    sar = torch.zeros(1000)
    a = speckle_perturb(sar, 4.0, np.random.default_rng(3))
    b = speckle_perturb(sar, 4.0, np.random.default_rng(3))
    assert torch.equal(a, b)


def test_speckle_perturb_bad_looks_raises() -> None:
    with pytest.raises(ValueError, match="looks"):
        speckle_perturb(torch.zeros(4), 0.0, np.random.default_rng(0))


# --- radiometric_jitter -------------------------------------------


def test_radiometric_jitter_stats() -> None:
    x = torch.zeros(100_000)
    out = radiometric_jitter(x, 0.5, np.random.default_rng(0))
    d = out.numpy()
    assert abs(d.mean()) < 0.01 and abs(d.std() - 0.5) < 0.01


def test_radiometric_jitter_seed_reproducible() -> None:
    x = torch.zeros(500)
    a = radiometric_jitter(x, 0.5, np.random.default_rng(2))
    b = radiometric_jitter(x, 0.5, np.random.default_rng(2))
    assert torch.equal(a, b)


# --- temporal_subsample ------------------------------------------


def test_temporal_subsample_only_removes() -> None:
    seq = _seq(["sar"] * 10, [float(i) for i in range(10)])
    out = temporal_subsample(seq, 0.7, np.random.default_rng(0))
    assert len(out) == 7
    kept = set(out.tau.tolist())
    assert kept.issubset(set(seq.tau.tolist()))  # nothing fabricated
    assert torch.all(out.tau[1:] > out.tau[:-1])  # order preserved


def test_temporal_subsample_keeps_at_least_one() -> None:
    seq = _seq(["sar"] * 5, [1.0, 2.0, 3.0, 4.0, 5.0])
    assert len(temporal_subsample(seq, 0.01, np.random.default_rng(0))) == 1


def test_temporal_subsample_full_keep_is_identity() -> None:
    seq = _seq(["sar", "opt"], [1.0, 2.0])
    assert _equal(temporal_subsample(seq, 1.0, np.random.default_rng(0)), seq)


def test_temporal_subsample_bad_frac_raises() -> None:
    with pytest.raises(ValueError, match="keep_frac"):
        temporal_subsample(_seq(["sar"], [1.0]), 0.0, np.random.default_rng(0))


# --- tau_jitter --------------------------------------------------


def test_tau_jitter_is_one_global_offset() -> None:
    seq = _seq(["sar", "sar", "opt", "met"], [100.0, 300.0, 150.0, 120.0])
    out = tau_jitter(seq, 30.0, np.random.default_rng(0))
    deltas = (out.tau - seq.tau).tolist()
    assert max(deltas) - min(deltas) < 1e-4  # every token shifted the same
    # monotonic within each modality preserved (same shift can't reorder)
    for c in out.modality.unique().tolist():
        t = out.tau[out.modality == c]
        assert torch.all(t[1:] >= t[:-1])


def test_tau_jitter_seed_reproducible() -> None:
    seq = _seq(["sar", "opt"], [1.0, 2.0])
    a = tau_jitter(seq, 30.0, np.random.default_rng(5))
    b = tau_jitter(seq, 30.0, np.random.default_rng(5))
    assert torch.equal(a.tau, b.tau)


# --- modality_dropout ------------------------------------------


def test_modality_dropout_removes_a_whole_modality() -> None:
    seq = _seq(["sar", "sar", "opt", "opt", "met"], [1.0, 2.0, 3.0, 4.0, 5.0])
    # find a seed that drops exactly one modality
    for s in range(50):
        out = modality_dropout(seq, 0.4, np.random.default_rng(s))
        present = set(out.modality.tolist())
        if present != {0, 1, 2}:
            missing = {0, 1, 2} - present
            assert present.isdisjoint(missing) and 0 < len(out) < 5
            # every surviving token belongs to a surviving modality
            assert set(out.modality.tolist()) == present
            return
    raise AssertionError("no seed dropped a modality")


def test_modality_dropout_never_empties() -> None:
    seq = _seq(["sar", "opt", "met"], [1.0, 2.0, 3.0])
    for s in range(30):
        out = modality_dropout(seq, 1.0, np.random.default_rng(s))
        assert len(out) >= 1
        assert len(out.modality.unique()) == 1  # p=1 → exactly one survives


def test_modality_dropout_single_modality_is_noop() -> None:
    seq = _seq(["sar", "sar", "sar"], [1.0, 2.0, 3.0])
    assert _equal(modality_dropout(seq, 1.0, np.random.default_rng(0)), seq)


def test_modality_dropout_bad_p_raises() -> None:
    with pytest.raises(ValueError, match="p must be"):
        modality_dropout(_seq(["sar", "opt"], [1.0, 2.0]), 1.5, np.random.default_rng(0))
