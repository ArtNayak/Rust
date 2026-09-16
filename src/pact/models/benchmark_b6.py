"""B6 — RustMAE-class re-implementation, the primary comparator (M13, T-068, ADR-0019).

**These are deliberate design choices, not bugs. Do not "improve" them** —
ADR-0019 requires B6 to faithfully represent the published RustMAE-class
architecture so the comparison is meaningful:

1. **Fixed-grid temporal resampling with linear gap-fill** — unlike every
   other module in this codebase (ADR-0008: "no interpolation ... in the
   modelling path"), B6 *is* the deliberate exception the ADR itself names.
2. **Calendar-day positional encoding**, not PACT's continuous thermal-time
   (GDD) encoding.
3. **Hard label broadcast (no MIL), mean pooling** — B6 still processes a
   bag as a set of per-parcel *instances* (ADR-0009's bag/instance framing,
   shared with PACT), it just broadcasts the bag label to every instance
   and mean-pools their independent predictions, instead of PACT's
   gated-attention MIL.
4. **Binary classification head** (not PACT's ordinal CORN head, ADR-0011).
5. **Vanilla random-patch MAE pretraining** — this module provides the
   structural `ReconstructionHead` a later MAE objective needs; the
   masking/loss/optimizer themselves are T-069's job (M13/M14), not built
   here.
6. **Multi-scale attention over 3/7/14 CALENDAR-day windows**, not PACT's
   GDD-equivalent windows.

**Ambiguities in the published description, each resolved explicitly in
B6's favour (ADR-0019's own requirement):**

- *Resampling grid step* — unspecified; resolved to **daily**, the finest
  reasonable resolution (the most information-preserving choice, not a
  coarser one that would starve B6 of signal).
- *Positional-encoding origin* — resolved to **days since the bag's own
  window start** (relative), not day-of-year, avoiding a spurious
  Rabi-season year-wrap discontinuity that would unfairly penalize a
  calendar-native model for no architectural reason.
- *Multi-scale window realization* — resolved to three parallel
  fixed-radius attention masks (±1/±3/±7 days, realizing the stated
  3/7/14-day windows), the most literal reading available without
  inventing an unstated mechanism.

**Instance capping.** Real bags carry 10,000-22,000 parcels. ADR-0019's
fairness protocol ("identical data, parcels, folds, seeds" as PACT) means
B6 must draw the *same* capped instance set PACT does, not an
independently-chosen one — `cap_bag_instances` reproduces `datasets.
bagset._cap_seed`'s hash-keyed-on-`(bag_id, seed)` rule bit-for-bit (ADR-
0009: "a documented sampling rule applied identically at train and eval"),
reimplemented as a standalone function since `bagset`'s version is a
private method bound to `BagDataset.__init__`'s state.

**Parameter count.** Sized to land within ±15% of PACT's own documented
target (`docs/02-MODULES.md` M13: `d_model=192`, depth 8, heads 6, FFN 4x,
≈7.5M params) — PACT's code doesn't exist yet (built after B6, by design,
ADR-0019 item 3), but its target parameter count is already a frozen
design number, so B6 sizes against it now. Verified numerically by
`tests/unit/models/test_benchmark_b6.py`, not just planned.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

import torch  # isort:skip

import numpy as np
import pandas as pd
from torch import nn

from pact.core.exceptions import MissingDataError
from pact.models.baselines import DEFAULT_B3_FEATURE_COLS, NAN_PERMITTED_COLS

if TYPE_CHECKING:
    from collections.abc import Sequence

_STAGE = "models.benchmark_b6"


def cap_bag_instances(bag_id: str, parcel_ids: Sequence[str], cap: int, seed: int) -> list[str]:
    """Deterministic instance subsample — reproduces `datasets.bagset`'s rule.

    Keyed on `(bag_id, seed)` only, never the split, so PACT and B6 see the
    identical capped parcel set at train and eval alike (ADR-0009, ADR-0019
    fairness protocol). Bit-for-bit the same digest/RNG construction as
    `datasets.bagset._cap_seed`/`_cap_parcels` — verified by test against a
    shared fixture, not just described the same way.

    Args:
        bag_id: The bag's id.
        parcel_ids: All real parcel ids in the bag.
        cap: Maximum instances to keep (Q11 default: 64,
            `cfg.datasets.max_instances_per_bag`).
        seed: `cfg.seed`.

    Returns:
        `parcel_ids` unchanged if `len(parcel_ids) <= cap`, else a sorted
        `cap`-sized deterministic subsample.
    """
    ids = sorted(parcel_ids)
    if len(ids) <= cap:
        return ids
    digest = hashlib.sha256(f"{bag_id}:{seed}".encode()).digest()
    rng_seed = int.from_bytes(digest[:8], "big")
    rng = np.random.default_rng(rng_seed)
    picked = rng.choice(ids, size=cap, replace=False)
    return sorted(picked.tolist())


def parcel_calendar_series(
    obs_for_parcel: pd.DataFrame,
    date_start: date,
    date_end: date,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    grid_step_days: int = 1,
) -> np.ndarray:
    """B6's fixed-grid calendar-day resampling for one instance (parcel).

    Real acquisitions inside `[date_start, date_end]` are aggregated to one
    median value per distinct calendar day, then linearly interpolated
    (`np.interp` — edge-constant beyond the observed range) onto a fixed
    daily grid. This is the deliberate gap-filling B6 is meant to do (see
    module docstring) — the calendar-native counterpart of T-067's
    `resample_bag_series`, keyed on real dates instead of `tau_gdd`.

    Args:
        obs_for_parcel: C-05 rows for one parcel-instance (its own real
            observations, plus its bag's district-scale `met` rows already
            merged in by the caller — `met`'s synthetic parcel_id carries
            no dates of its own to filter differently).
        date_start: Bag window start (C-02 `date_start`).
        date_end: Bag window end (C-02 `date_end`).
        feature_cols: Which raw C-05 columns to resample.
        grid_step_days: Fixed grid spacing in days (default: 1, daily).

    Returns:
        `array[T, len(feature_cols)]`, `T = (date_end - date_start).days //
        grid_step_days + 1`.

    Raises:
        MissingDataError: no observation at all in `[date_start, date_end]`
            (`reason_code="no_observations_in_window"`), or a specific
            column has zero real values in-window and is not one of C-05's
            documented NaN-permitted columns (`reason_code=
            "no_observations_for_column"`) — never silently zero-filled.
    """
    acq = pd.DatetimeIndex(obs_for_parcel["acquisition_time"])
    if acq.tz is not None:
        acq = acq.tz_localize(None)
    acq = acq.normalize()
    start_ts, end_ts = pd.Timestamp(date_start), pd.Timestamp(date_end)
    in_window = (acq >= start_ts) & (acq <= end_ts)
    window = obs_for_parcel[in_window]
    if window.empty:
        raise MissingDataError(
            f"parcel_calendar_series: no observation in [{date_start}, {date_end}] "
            "for this instance.",
            stage=_STAGE,
            reason_code="no_observations_in_window",
        )

    n_steps = (date_end - date_start).days // grid_step_days + 1
    grid = np.arange(n_steps, dtype=float) * grid_step_days

    cols = list(feature_cols)
    numeric = window[cols].astype(float).copy()
    numeric["day_offset"] = (acq[in_window] - start_ts).days.to_numpy(dtype=float)
    grouped = numeric.groupby("day_offset")[cols].median().sort_index()

    out = np.empty((n_steps, len(cols)), dtype=float)
    for j, col in enumerate(cols):
        valid = grouped[col].dropna()
        if valid.empty:
            if col not in NAN_PERMITTED_COLS:
                raise MissingDataError(
                    f"parcel_calendar_series: zero real values for column {col!r} in "
                    f"[{date_start}, {date_end}].",
                    stage=_STAGE,
                    reason_code="no_observations_for_column",
                )
            out[:, j] = 0.0
            continue
        out[:, j] = np.interp(grid, valid.index.to_numpy(dtype=float), valid.to_numpy(dtype=float))
    return out


def bag_instance_series(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    cap: int,
    seed: int,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    grid_step_days: int = 1,
) -> dict[str, np.ndarray]:
    """Per-bag stack of capped, calendar-resampled instances, for B6.

    Args:
        bags: C-02 `Bag` frame, indexed by `bag_id`.
        obs: C-05 observations covering every bag's parcels (any modality).
        cap: Max instances per bag (Q11 default 64).
        seed: `cfg.seed`, for `cap_bag_instances`.
        feature_cols: See `parcel_calendar_series`.
        grid_step_days: See `parcel_calendar_series`.

    Returns:
        `{bag_id: array[I, T, len(feature_cols)]}`.
    """
    result: dict[str, np.ndarray] = {}
    for bag_id, row in bags.iterrows():
        parcel_ids = cap_bag_instances(str(bag_id), list(set(row["parcel_ids"])), cap, seed)
        met_rows = obs[
            (obs["modality"] == "met")
            & (obs["district"] == row["district"])
            & (obs["season"] == row["season"])
        ]
        instances = []
        for pid in parcel_ids:
            parcel_obs = obs[obs["parcel_id"] == pid]
            combined = pd.concat([parcel_obs, met_rows], ignore_index=True)
            instances.append(
                parcel_calendar_series(
                    combined, row["date_start"], row["date_end"], feature_cols, grid_step_days
                )
            )
        result[str(bag_id)] = np.stack(instances, axis=0)
    return result


class _SinusoidalCalendarPositionalEncoding(nn.Module):
    """Vaswani-style sinusoidal PE, indexed by day-of-window (not day-of-year)."""

    pe: torch.Tensor

    def __init__(self, d_model: int, max_len: int) -> None:
        super().__init__()
        position = torch.arange(max_len, dtype=torch.float32).unsqueeze(1)
        div_term = torch.exp(
            torch.arange(0, d_model, 2, dtype=torch.float32) * (-np.log(10000.0) / d_model)
        )
        pe = torch.zeros(max_len, d_model)
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term[: pe[:, 1::2].shape[1]])
        self.register_buffer("pe", pe)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.pe[: x.shape[-2]]


def _window_mask(seq_len: int, radius: int, device: torch.device) -> torch.Tensor:
    """`True` = blocked. Token `i` may attend only to `j` with `|i-j| <= radius`."""
    idx = torch.arange(seq_len, device=device)
    return (idx.unsqueeze(0) - idx.unsqueeze(1)).abs() > radius


class _MultiScaleCalendarAttention(nn.Module):
    """Three fixed-radius attention branches (3/7/14-calendar-day windows), concatenated."""

    def __init__(
        self, d_model: int, heads: int, window_radii: tuple[int, ...], dropout: float
    ) -> None:
        super().__init__()
        self.window_radii = window_radii
        self.branches = nn.ModuleList(
            nn.MultiheadAttention(d_model, heads, dropout=dropout, batch_first=True)
            for _ in window_radii
        )
        self.proj = nn.Linear(d_model * len(window_radii), d_model)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        seq_len = x.shape[1]
        outs = []
        for branch, radius in zip(self.branches, self.window_radii, strict=True):
            mask = _window_mask(seq_len, radius, x.device)
            out, _ = branch(x, x, x, attn_mask=mask, need_weights=False)
            outs.append(out)
        return self.proj(torch.cat(outs, dim=-1))


class _B6Block(nn.Module):
    def __init__(
        self, d_model: int, heads: int, ffn_mult: int, window_radii: tuple[int, ...], dropout: float
    ) -> None:
        super().__init__()
        self.norm1 = nn.LayerNorm(d_model)
        self.attn = _MultiScaleCalendarAttention(d_model, heads, window_radii, dropout)
        self.norm2 = nn.LayerNorm(d_model)
        self.ffn = nn.Sequential(
            nn.Linear(d_model, d_model * ffn_mult),
            nn.GELU(),
            nn.Linear(d_model * ffn_mult, d_model),
        )
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x + self.dropout(self.attn(self.norm1(x)))
        return x + self.dropout(self.ffn(self.norm2(x)))


@dataclass
class B6Output:
    """`BenchmarkB6.forward`'s return. `bag_logit` is the binary prediction."""

    bag_logit: torch.Tensor  # [B]
    instance_logits: torch.Tensor  # [B, I]
    recon: torch.Tensor  # [B, I, T, in_channels]
    embeddings: torch.Tensor  # [B, I, T, d_model]


class BenchmarkB6(nn.Module):
    """RustMAE-class comparator (M13, T-068). See module docstring for the six
    deliberate design axes and their documented ambiguity resolutions.

    Args:
        in_channels: Number of raw feature columns per timestep (default:
            `len(DEFAULT_B3_FEATURE_COLS)`, 51).
        d_model, depth, heads, ffn_mult, dropout: Architecture hyperparameters
            (`configs/model/b6_benchmark.yaml`), sized to land within ±15% of
            PACT's ≈7.5M-param target.
        window_radii: Multi-scale attention window radii in calendar days
            (default `(1, 3, 7)`, realizing the paper's 3/7/14-day windows).
        max_len: Maximum resampled sequence length any bag's calendar grid
            can reach (positional encoding buffer size).
    """

    def __init__(
        self,
        in_channels: int = len(DEFAULT_B3_FEATURE_COLS),
        d_model: int = 192,
        depth: int = 8,
        heads: int = 6,
        ffn_mult: int = 4,
        dropout: float = 0.1,
        window_radii: tuple[int, ...] = (1, 3, 7),
        max_len: int = 64,
    ) -> None:
        super().__init__()
        self.input_proj = nn.Linear(in_channels, d_model)
        self.pos_enc = _SinusoidalCalendarPositionalEncoding(d_model, max_len)
        self.blocks = nn.ModuleList(
            _B6Block(d_model, heads, ffn_mult, window_radii, dropout) for _ in range(depth)
        )
        self.instance_head = nn.Linear(d_model, 1)
        self.recon_head = nn.Linear(d_model, in_channels)

    def forward(self, x: torch.Tensor) -> B6Output:
        """Args: `x`: `[B, I, T, in_channels]` (batch, instances, timesteps, features)."""
        b, i, t, _ = x.shape
        h = self.input_proj(x).reshape(b * i, t, -1)
        h = self.pos_enc(h)
        for block in self.blocks:
            h = block(h)
        h = h.reshape(b, i, t, -1)

        # Hard label broadcast + mean pooling (no MIL): every instance is
        # scored as if it independently carried the bag label; the bag
        # prediction is the plain mean of instance logits, not a learned,
        # attention-weighted pool (PACT's GatedAttentionMIL contrast).
        instance_logits = self.instance_head(h.mean(dim=2)).squeeze(-1)  # [B, I]
        bag_logit = instance_logits.mean(dim=1)  # [B]
        recon = self.recon_head(h)  # [B, I, T, in_channels]
        return B6Output(
            bag_logit=bag_logit, instance_logits=instance_logits, recon=recon, embeddings=h
        )
