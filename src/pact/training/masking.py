"""Structured masking for MAE pretraining — M14, T-072, ADR-0017 (lever L6).

A `Mask` is a bool tensor `[n_tokens, d_max]`, **True = hidden** (to be
reconstructed). Token-level strategies set whole rows; the spectral-group
strategy sets feature columns inside optical tokens. All draws come from the
passed `rng`, so a mask is seed-reproducible. Strategies are composed by OR.

Rates are over the unit each strategy names: tokens (random), distinct
acquisition dates (date-block), samples (modality), optical tokens (spectral).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias

import numpy as np
import torch

from pact.core.types import Modality
from pact.datasets.tokenize import _D_MAX, _MOD_CODE
from pact.featurestore.schema import OPT_FEATURES

if TYPE_CHECKING:
    from pact.datasets.tokenize import TokenSequence

Mask: TypeAlias = torch.Tensor  # [n_tokens, d_max] bool, True = masked

# C-05 optical feature order: bands(10), indices(10), heterogeneity(3), quality(2), residuals(3).
# The quality pair is a data-quality flag, not a spectral quantity, so it is not a maskable group.
assert OPT_FEATURES[10] == "ndvi" and OPT_FEATURES[20] == "ndvi_std"  # noqa: S101
assert OPT_FEATURES[25] == "peer_resid_ndvi"  # noqa: S101
SPECTRAL_GROUPS: dict[str, slice] = {
    "bands": slice(0, 10),
    "indices": slice(10, 20),
    "heterogeneity": slice(20, 23),
    "residuals": slice(25, 28),
}


def _empty(seq: TokenSequence) -> Mask:
    return torch.zeros(len(seq), _D_MAX, dtype=torch.bool)


def random_token_mask(seq: TokenSequence, rng: np.random.Generator, rate: float = 0.60) -> Mask:
    """Hide exactly `round(rate * n)` tokens, chosen uniformly at random."""
    m = _empty(seq)
    n = len(seq)
    m[rng.choice(n, size=round(rate * n), replace=False)] = True
    return m


def date_block_mask(
    seq: TokenSequence,
    rng: np.random.Generator,
    rate: float = 0.25,
    run_len: tuple[int, int] = (1, 3),
) -> Mask:
    """Hide `round(rate * D)` of the D distinct acquisition dates, in contiguous runs.

    Runs of `run_len` consecutive dates (in τ order) are placed without
    overlap until the target is met; every token at a hidden date is masked,
    all modalities — simulating a cloud episode or revisit gap.
    """
    m = _empty(seq)
    dates = np.unique(seq.tau.numpy())
    d = len(dates)
    target = round(rate * d)
    hidden = np.zeros(d, dtype=bool)
    while hidden.sum() < target:
        length = min(int(rng.integers(run_len[0], run_len[1] + 1)), target - int(hidden.sum()))
        starts = [s for s in range(d - length + 1) if not hidden[s : s + length].any()]
        while not starts:  # no gap fits this run: shorten it (a length-1 gap always exists)
            length -= 1
            starts = [s for s in range(d - length + 1) if not hidden[s : s + length].any()]
        s = int(rng.choice(starts))
        hidden[s : s + length] = True
    m[torch.from_numpy(np.isin(seq.tau.numpy(), dates[hidden]))] = True
    return m


def modality_mask(seq: TokenSequence, rng: np.random.Generator, rate: float = 0.15) -> Mask:
    """With probability `rate` per sample, hide every token of one modality.

    Only SAR or optical is hidden, and only when the other of the two is also
    present — hiding the sole modality would leave nothing to translate from.
    """
    m = _empty(seq)
    present = set(seq.modality.tolist())
    sar, opt = _MOD_CODE[Modality.SAR], _MOD_CODE[Modality.OPT]
    if {sar, opt} <= present and rng.random() < rate:
        m[seq.modality == (sar, opt)[int(rng.integers(2))]] = True
    return m


def spectral_group_mask(seq: TokenSequence, rng: np.random.Generator, rate: float = 0.20) -> Mask:
    """Hide one spectral feature group in `round(rate * n_opt)` optical tokens."""
    m = _empty(seq)
    opt_idx = torch.nonzero(seq.modality == _MOD_CODE[Modality.OPT]).flatten().numpy()
    if len(opt_idx) == 0:
        return m
    groups = list(SPECTRAL_GROUPS.values())
    for i in rng.choice(opt_idx, size=round(rate * len(opt_idx)), replace=False):
        m[i, groups[int(rng.integers(len(groups)))]] = True
    return m


def compose_masks(*masks: Mask) -> Mask:
    """OR of masks — a cell is hidden if any strategy hides it."""
    out = masks[0].clone()
    for m in masks[1:]:
        out |= m
    return out
