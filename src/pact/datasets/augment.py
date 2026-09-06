"""Training-time augmentation — M11, T-059.

Five primitives plus `augment_sequence`, the split-gated orchestrator. All
are **seed-reproducible** (every source of randomness comes from the passed
`rng`) and every one is a **no-op outside training** — `augment_sequence`
returns its input unchanged when `split != "train"` (M11: "augmentation
applied at eval time → forbidden").

`speckle_perturb` and `radiometric_jitter` work in the **dB domain on raw
γ⁰** — they are applied to observations *before* `tokenize_parcel`
normalizes them, so they are not part of `augment_sequence` (which acts on
an already-normalized `TokenSequence`). The training loop (T-084) wires them
in with its per-epoch RNG.

The three sequence-level primitives preserve the C-09 invariants —
especially **τ strictly increasing within a modality**: `temporal_subsample`
only drops tokens, `tau_jitter` shifts every τ by one shared offset (a
sowing-date error is global, not per-acquisition), `modality_dropout`
removes whole modalities.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import torch

from pact.datasets.tokenize import TokenSequence

if TYPE_CHECKING:
    from omegaconf import DictConfig

_LINEAR_TO_DB = 10.0 / np.log(10.0)


def speckle_perturb(sar: torch.Tensor, looks: float, rng: np.random.Generator) -> torch.Tensor:
    """Multiplicative `looks`-look gamma speckle, applied in the dB domain.

    Speckle multiplies linear-intensity backscatter by `g ~ Gamma(L, 1/L)`
    (mean 1, variance `1/L`); in dB that is an additive `10·log10(g)`. `sar`
    is a tensor of γ⁰ values **in dB**. Lower `looks` → stronger speckle.
    """
    if looks <= 0:
        raise ValueError(f"speckle_perturb: looks must be > 0, got {looks}.")
    g = rng.gamma(shape=looks, scale=1.0 / looks, size=tuple(sar.shape))
    return sar + torch.from_numpy(_LINEAR_TO_DB * np.log(g)).to(sar.dtype)


def radiometric_jitter(x: torch.Tensor, sigma_db: float, rng: np.random.Generator) -> torch.Tensor:
    """Add zero-mean Gaussian calibration noise of `sigma_db` dB to `x` (dB)."""
    noise = rng.normal(0.0, sigma_db, size=tuple(x.shape))
    return x + torch.from_numpy(noise).to(x.dtype)


def _take(seq: TokenSequence, idx: np.ndarray) -> TokenSequence:
    """Rebuild a `TokenSequence` keeping only the tokens at `idx` (in order)."""
    keep = torch.as_tensor(np.sort(idx), dtype=torch.int64)
    return TokenSequence(
        features=seq.features[keep],
        modality=seq.modality[keep],
        tau=seq.tau[keep],
        quality=seq.quality[keep],
        available=seq.available[keep],
        parcel_id=seq.parcel_id,
    )


def temporal_subsample(
    seq: TokenSequence, keep_frac: float, rng: np.random.Generator
) -> TokenSequence:
    """Randomly drop tokens, keeping a `keep_frac` fraction (at least one).

    Only removes real acquisitions — never fills or interpolates. Doubles as
    training-time exposure to sparse-revisit conditions.
    """
    if not 0.0 < keep_frac <= 1.0:
        raise ValueError(f"temporal_subsample: keep_frac must be in (0, 1], got {keep_frac}.")
    n = len(seq)
    k = max(1, round(n * keep_frac))
    if k >= n:
        return seq
    idx = rng.choice(n, size=k, replace=False)
    return _take(seq, idx)


def tau_jitter(seq: TokenSequence, sigma_gdd: float, rng: np.random.Generator) -> TokenSequence:
    """Shift every τ by one shared `N(0, sigma_gdd)` offset.

    Models sowing-date estimation error, which displaces the whole
    parcel-season on the thermal axis by a single amount — so monotonicity
    within a modality is preserved by construction.
    """
    delta = float(rng.normal(0.0, sigma_gdd))
    return TokenSequence(
        features=seq.features,
        modality=seq.modality,
        tau=seq.tau + delta,
        quality=seq.quality,
        available=seq.available,
        parcel_id=seq.parcel_id,
    )


def modality_dropout(seq: TokenSequence, p: float, rng: np.random.Generator) -> TokenSequence:
    """Drop each present modality's tokens independently with probability `p`.

    Never drops the last surviving modality — an empty sequence is not a
    valid instance.
    """
    if not 0.0 <= p <= 1.0:
        raise ValueError(f"modality_dropout: p must be in [0, 1], got {p}.")
    codes = seq.modality.unique().tolist()
    if len(codes) <= 1:
        return seq
    drop = {c for c in codes if rng.random() < p}
    if not drop:
        return seq
    if len(drop) >= len(codes):
        survivor = sorted(drop)[int(rng.integers(len(drop)))]  # keep one at random
        drop.discard(survivor)
    idx = np.flatnonzero(~np.isin(seq.modality.numpy(), list(drop)))
    return _take(seq, idx)


def augment_sequence(
    seq: TokenSequence, split: str, cfg: DictConfig, rng: np.random.Generator
) -> TokenSequence:
    """Apply the sequence-level augmentations — **train split only**.

    Returns `seq` unchanged for any `split != "train"` or when
    `cfg.datasets.augment.enabled` is false. `speckle_perturb` /
    `radiometric_jitter` are not applied here (they act on raw dB γ⁰ before
    tokenization); the training loop wires those in.
    """
    a = cfg.datasets.augment
    if split != "train" or not a.enabled:
        return seq
    seq = temporal_subsample(seq, float(a.temporal_keep_frac), rng)
    seq = tau_jitter(seq, float(a.tau_jitter_sigma_gdd), rng)
    seq = modality_dropout(seq, float(a.modality_dropout_p), rng)
    return seq
