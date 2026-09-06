"""Parcel tokenization — M11, T-057, ADR-0008 / ADR-0016 (lever L1).

One token per real (modality, acquisition). **No interpolation, no
compositing, no gap-filling** (ADR-0008): a date with no acquisition is a
token that does not exist, never a zero-filled or interpolated row.

`tokenize_parcel` turns one parcel's C-05 observation rows into a
`TokenSequence` (C-09): a `[n_tokens, d_max]` feature matrix (each token
carrying only its own modality's features, the rest of the vector zero),
plus per-token thermal time τ, modality code, quality flag, and an
availability flag that is always True here — padding is the only thing that
is ever unavailable, and padding is added later by `pad_and_mask`.

Feature columns are put on the fold's scale first via the M12 `Normalizer`
(T-115): the 42 magnitude columns are centred/scaled, everything else
(categorical codes, [0,1] fractions, the already-relative residuals) passes
through untouched, and τ is never normalized — it stays in GDD units for
the continuous positional encoding.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import torch

from pact.core.exceptions import MissingDataError, PactError
from pact.core.types import Modality
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.normalize import apply_normalizer

if TYPE_CHECKING:
    import pandas as pd
    from omegaconf import DictConfig

    from pact.splits.normalize import Normalizer

_STAGE = "datasets"

_FEATURES_BY_MOD: dict[str, list[str]] = {
    Modality.SAR: SAR_FEATURES,
    Modality.OPT: OPT_FEATURES,
    Modality.MET: MET_FEATURES,
}
_D_MAX: int = max(len(cols) for cols in _FEATURES_BY_MOD.values())
_MOD_CODE: dict[str, int] = {m.value: i for i, m in enumerate(Modality)}
_REQUIRED = ("parcel_id", "modality", "acquisition_time", "tau_gdd", "quality_flag")


@dataclass
class TokenSequence:
    """One parcel's tokens — contract C-09. Not persisted.

    `features` is `[n_tokens, d_max]`, each row holding its modality's
    feature values in the first `len(features_for_that_modality)` slots and
    zero elsewhere. `available` is all-True — a real acquisition is a real
    token; absence is an absent token, not a flagged one.
    """

    features: torch.Tensor  # [n_tokens, d_max]  float32
    modality: torch.Tensor  # [n_tokens]         int64 — Modality index
    tau: torch.Tensor  # [n_tokens]         float32 — GDD since sowing
    quality: torch.Tensor  # [n_tokens]         int64 — QualityFlag code
    available: torch.Tensor  # [n_tokens]         bool — always True here
    parcel_id: str

    def __len__(self) -> int:
        return int(self.features.shape[0])


def tokenize_parcel(obs: pd.DataFrame, cfg: DictConfig, normalizer: Normalizer) -> TokenSequence:
    """Tokenize one parcel's observations into a `TokenSequence` (C-09).

    Args:
        obs: C-05 `ParcelObservation` rows for a **single** `parcel_id` —
            `parcel_id`, `modality`, `acquisition_time`, `tau_gdd`,
            `quality_flag`, and the modality feature columns.
        cfg: Composed config (unused today — reserved for token options a
            later task may add; kept in the signature per `02-MODULES.md`).
        normalizer: The fold's C-16 `Normalizer` (M12). Applied to the
            feature columns before packing; τ is left untouched.

    Returns:
        A `TokenSequence` with one token per row of `obs`, ordered by
        `(modality, tau_gdd)` so τ is strictly increasing within a modality.

    Raises:
        PactError: `obs` is missing a required column
            (`reason_code="missing_obs_columns"`), or carries more than one
            `parcel_id` (`reason_code="multi_parcel_obs"`), or an unknown
            `modality` value (`reason_code="unknown_modality"`).
        MissingDataError: `obs` is empty (`reason_code="no_observations"`)
            or a row has a null `tau_gdd` — unanchored, cannot be placed on
            the thermal axis (`reason_code="unanchored_observation"`).
    """
    del cfg  # reserved; see docstring

    missing = [c for c in _REQUIRED if c not in obs.columns]
    if missing:
        raise PactError(
            f"tokenize_parcel: obs is missing column(s) {missing}.",
            stage=_STAGE,
            reason_code="missing_obs_columns",
        )
    if obs.empty:
        raise MissingDataError(
            "tokenize_parcel: obs has no rows.",
            stage=_STAGE,
            reason_code="no_observations",
        )
    parcels = obs["parcel_id"].unique()
    if len(parcels) != 1:
        raise PactError(
            f"tokenize_parcel: obs spans {len(parcels)} parcels, expected one.",
            stage=_STAGE,
            reason_code="multi_parcel_obs",
        )
    parcel_id = str(parcels[0])

    unknown = set(obs["modality"].astype(str)) - _MOD_CODE.keys()
    if unknown:
        raise PactError(
            f"tokenize_parcel: unknown modality value(s) {sorted(unknown)} for {parcel_id}.",
            stage=_STAGE,
            reason_code="unknown_modality",
        )
    if obs["tau_gdd"].isna().any():
        raise MissingDataError(
            f"tokenize_parcel: {int(obs['tau_gdd'].isna().sum())} unanchored row(s) "
            f"(null tau_gdd) for {parcel_id} — cannot place on the thermal axis.",
            stage=_STAGE,
            reason_code="unanchored_observation",
        )

    scaled = apply_normalizer(obs, normalizer)
    scaled = scaled.sort_values(["modality", "tau_gdd"], kind="stable").reset_index(drop=True)

    n = len(scaled)
    feats = np.zeros((n, _D_MAX), dtype=np.float32)
    for mod, cols in _FEATURES_BY_MOD.items():
        rows = (scaled["modality"].astype(str) == mod).to_numpy()
        if rows.any():
            feats[rows, : len(cols)] = scaled.loc[rows, cols].to_numpy(dtype=np.float32)

    return TokenSequence(
        features=torch.from_numpy(feats),
        modality=torch.tensor(
            [_MOD_CODE[m] for m in scaled["modality"].astype(str)], dtype=torch.int64
        ),
        tau=torch.tensor(scaled["tau_gdd"].to_numpy(dtype=np.float32), dtype=torch.float32),
        quality=torch.tensor(scaled["quality_flag"].to_numpy(dtype=np.int64), dtype=torch.int64),
        available=torch.ones(n, dtype=torch.bool),
        parcel_id=parcel_id,
    )


def pad_and_mask(
    seqs: list[TokenSequence], max_len: int = 128
) -> tuple[torch.Tensor, torch.Tensor]:
    """Stack ragged `TokenSequence`s into `[L, max_len, d_max]` + a bool mask.

    Args:
        seqs: One or more `TokenSequence`s (e.g. the instances of a bag).
        max_len: Fixed token dimension. ADR-0015: 128 per parcel-season.

    Returns:
        `(features, token_mask)` — `features` is `[L, max_len, d_max]`
        float32, zero in the padded tail; `token_mask` is `[L, max_len]`
        bool, True for a real token. **No interpolation** — a short
        sequence is zero-padded and masked, never filled.

    Raises:
        PactError: `seqs` is empty (`reason_code="empty_batch"`), or a
            sequence has more than `max_len` tokens
            (`reason_code="sequence_exceeds_max_len"`) — dropping real
            acquisitions to fit is a modelling decision (temporal
            subsampling, T-059), not something this packer does silently.
    """
    if not seqs:
        raise PactError("pad_and_mask: no sequences.", stage=_STAGE, reason_code="empty_batch")
    over = [(s.parcel_id, len(s)) for s in seqs if len(s) > max_len]
    if over:
        raise PactError(
            f"pad_and_mask: {len(over)} sequence(s) exceed max_len={max_len} "
            f"(e.g. {over[:3]}) — subsample before packing.",
            stage=_STAGE,
            reason_code="sequence_exceeds_max_len",
        )

    features = torch.zeros((len(seqs), max_len, _D_MAX), dtype=torch.float32)
    token_mask = torch.zeros((len(seqs), max_len), dtype=torch.bool)
    for i, s in enumerate(seqs):
        n = len(s)
        features[i, :n] = s.features
        token_mask[i, :n] = True
    return features, token_mask
