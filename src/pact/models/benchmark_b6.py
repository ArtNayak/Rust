"""B6 — RustMAE-class re-implementation, the primary comparator (M13, T-068, ADR-0019).

**These are deliberate design choices, not bugs. Do not "improve" them** —
ADR-0019 requires B6 to faithfully represent the published RustMAE-class
architecture so the comparison is meaningful:

1. **Fixed-grid temporal resampling with linear gap-fill** — unlike every
   other module in this codebase (ADR-0008: "no interpolation ... in the
   modelling path"), B6 *is* the deliberate exception the ADR itself names.
2. **Relative frame-index positional encoding** — sinusoidal encoding over
   each bag's own resampled sequence position (day-offset since that bag's
   window start, never an absolute calendar date/day-of-year), not PACT's
   continuous thermal-time (GDD) encoding. (Corrected 2026-10-07, T-124:
   earlier revisions of this docstring said "calendar-day positional
   encoding," which the actual code never did and could be misread as
   absolute-date encoding — `_SinusoidalPositionalEncoding` only ever sees
   `torch.arange(max_len)`, a relative sequence index, confirmed by reading
   the class itself, not assumed.)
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
import optuna
import pandas as pd
from torch import nn

from pact.core.exceptions import MissingDataError, PactError
from pact.datasets.augment import radiometric_jitter
from pact.evaluation.aggregate import Result
from pact.evaluation.metrics import balanced_accuracy
from pact.featurestore.schema import OPT_RADIOMETRIC_FEATURES, SAR_RADIOMETRIC_FEATURES
from pact.models.baselines import DEFAULT_B3_FEATURE_COLS, DEFAULT_SEEDS, NAN_PERMITTED_COLS
from pact.splits.blocks import spatial_blocks
from pact.splits.normalize import apply_normalizer, fit_normalizer

if TYPE_CHECKING:
    from collections.abc import Sequence

    from omegaconf import DictConfig

    from pact.splits.regimes import Fold

_STAGE = "models.benchmark_b6"
_B6_INT_PARAMS = {"epochs"}
_B6_LOG_PARAMS = {"lr", "weight_decay"}


def _jitter_column_indices(feature_cols: tuple[str, ...]) -> tuple[list[int], list[int]]:
    """Positions of SAR/optical *radiometric* columns within `feature_cols`.

    T-124: B6's radiometric-jitter equivalent (ADR-0019's real Table 10
    finding) applies only to raw sensor radiometric channels -- SAR gamma0
    (dB) and optical reflectance/index values (0-1) -- never `MET_FEATURES`
    (a derived reanalysis product, not a sensor channel) and never the
    metadata/geometry columns that also live in `SAR_FEATURES`/`OPT_FEATURES`
    (orbit id, pass-direction flag, incidence angle, quality fractions --
    real bug, caught while scoping T-092's SC4: an earlier version of this
    function matched the *whole* SAR_FEATURES/OPT_FEATURES lists, which would
    have added Gaussian "calibration noise" to things like `relative_orbit`,
    physically meaningless for a non-radiometric column). Looked up by name,
    not a fixed slice, so a caller passing a non-default `feature_cols`
    subset or reordering still jitters the right columns.
    """
    sar = set(SAR_RADIOMETRIC_FEATURES)
    opt = set(OPT_RADIOMETRIC_FEATURES)
    sar_idx = [i for i, c in enumerate(feature_cols) if c in sar]
    opt_idx = [i for i, c in enumerate(feature_cols) if c in opt]
    return sar_idx, opt_idx


def _apply_b6_jitter(
    x: torch.Tensor,
    feature_cols: tuple[str, ...],
    sigma_db: float,
    sigma_refl: float,
    rng: np.random.Generator,
) -> torch.Tensor:
    """Radiometric-jitter B6's SAR/optical channels, leave MET untouched.

    `x`: `[N, I, T, d]`, `d` ordered per `feature_cols`. Returns a new
    tensor (never mutates `x`) so repeated calls across epochs don't
    compound noise onto an already-jittered base. No-op (returns `x`
    unchanged) when both sigmas are 0.0 -- the default, preserving every
    existing caller's exact behaviour.
    """
    if sigma_db <= 0.0 and sigma_refl <= 0.0:
        return x
    # radiometric_jitter adds its numpy-built noise directly to its input
    # tensor, so the input itself must already be CPU -- its existing
    # (CPU-only) caller never needed this, but B6 trains on CUDA. Real bug,
    # caught live (T-124): calling it on a CUDA slice raised "Expected all
    # tensors to be on the same device" *inside* the shared function, before
    # any device-move on our side could run. Move the slice to CPU first,
    # jitter, then move the result back -- the shared primitive itself stays
    # untouched (it has its own, CPU-only, caller elsewhere).
    sar_idx, opt_idx = _jitter_column_indices(feature_cols)
    out = x.clone()
    if sigma_db > 0.0 and sar_idx:
        out[..., sar_idx] = radiometric_jitter(out[..., sar_idx].cpu(), sigma_db, rng).to(x.device)
    if sigma_refl > 0.0 and opt_idx:
        out[..., opt_idx] = radiometric_jitter(out[..., opt_idx].cpu(), sigma_refl, rng).to(
            x.device
        )
    return out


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


def stack_b6_batch(
    bag_ids: Sequence[str], series: dict[str, np.ndarray]
) -> tuple[np.ndarray, np.ndarray]:
    """Stack per-bag `[I_i, T, d]` arrays into one `[N, I_max, T, d]` batch + instance mask.

    `T` and `d` must match across every bag (same `feature_cols`/`grid_step_days`
    call produced `series`, and the real corpus has uniform 30-day bag windows --
    T-068's own verification, reconfirmed for T-069 on the current 24-bag/4-district
    corpus). `I_i` (real instance count per bag, after capping) is allowed to
    differ -- smaller bags are zero-padded up to `I_max`, with `mask[n, :I_i] =
    True` and the rest `False`, for `BenchmarkB6.forward`'s masked instance-mean
    reduction. On the real corpus every bag already has `I_i == cap == 64` after
    `cap_bag_instances`, so padding never actually triggers there -- this is a
    correctness guarantee for the general case, not something the real run
    exercises differently.

    Args:
        bag_ids: Bag order for the batch (row order of the returned arrays).
        series: `{bag_id: array[I_i, T, d]}`, e.g. from `bag_instance_series`.

    Returns:
        `(x, mask)`: `x` is `float64 [N, I_max, T, d]` (zero-padded), `mask` is
        `bool [N, I_max]`.

    Raises:
        PactError: bags in `bag_ids` have differing `T` or `d`
            (`reason_code="ragged_bag_windows"`) -- same failure mode as
            `baselines._stack_bag_series` for B4/B5; never silently padded
            or truncated along the time axis.
    """
    arrays = [series[bid] for bid in bag_ids]
    td_shapes = {a.shape[1:] for a in arrays}
    if len(td_shapes) > 1:
        raise PactError(
            f"stack_b6_batch: bags have differing (T, d) shapes {sorted(td_shapes)} -- "
            "cannot stack into one batch.",
            stage=_STAGE,
            reason_code="ragged_bag_windows",
        )
    t, d = next(iter(td_shapes))
    i_max = max(a.shape[0] for a in arrays)
    n = len(arrays)
    x = np.zeros((n, i_max, t, d), dtype=np.float64)
    mask = np.zeros((n, i_max), dtype=bool)
    for row, a in enumerate(arrays):
        x[row, : a.shape[0]] = a
        mask[row, : a.shape[0]] = True
    return x, mask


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

    def forward(self, x: torch.Tensor, instance_mask: torch.Tensor | None = None) -> B6Output:
        """Args:
        x: `[B, I, T, in_channels]` (batch, instances, timesteps, features).
        instance_mask: optional `[B, I]` bool, `True` = real instance,
            `False` = padding (a batch of bags with differing real
            instance counts, stacked to a common `I` -- T-069's
            cross-bag batching). `None` (default) means every instance
            is real, matching the original per-bag-call behaviour
            exactly. Padded instances still flow through the transformer
            blocks (harmless -- attention is per-instance along `T`
            only, never across instances, so a padded instance cannot
            contaminate a real one's representation) but MUST be
            excluded from the instance-mean bag-level reduction below,
            or a bag's score would be diluted by however many padding
            slots it received relative to other bags in the batch.
        """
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
        if instance_mask is None:
            bag_logit = instance_logits.mean(dim=1)  # [B]
        else:
            mask = instance_mask.to(instance_logits.dtype)
            bag_logit = (instance_logits * mask).sum(dim=1) / mask.sum(dim=1)
        recon = self.recon_head(h)  # [B, I, T, in_channels]
        return B6Output(
            bag_logit=bag_logit, instance_logits=instance_logits, recon=recon, embeddings=h
        )


@dataclass(frozen=True)
class B6Model:
    """A fitted B6 (T-069): the trained module plus the winning search hyperparameters."""

    module: nn.Module
    best_params: dict[str, float | int]


def _sample_b6_params(trial: optuna.Trial, search_space: dict[str, tuple[float, float]]) -> dict:
    """B6's tuning search space: `epochs` (int), `lr`/`weight_decay` (log-uniform).

    Architecture is deliberately excluded (see module docstring / PROGRESS.md T-069) --
    only the optimization schedule is tuned.
    """
    params: dict[str, float | int] = {}
    for name, (lo, hi) in search_space.items():
        if name in _B6_INT_PARAMS:
            params[name] = trial.suggest_int(name, int(lo), int(hi))
        elif name in _B6_LOG_PARAMS:
            params[name] = trial.suggest_float(name, float(lo), float(hi), log=True)
        else:
            params[name] = trial.suggest_float(name, float(lo), float(hi))
    return params


def _train_b6(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    bag_ids: Sequence[str],
    arch_kwargs: dict,
    cap: int,
    cap_seed: int,
    init_seed: int,
    lr: float,
    weight_decay: float,
    epochs: int,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    grid_step_days: int = 1,
    device: str = "cpu",
    series: dict[str, np.ndarray] | None = None,
    jitter_sigma_db: float = 0.0,
    jitter_sigma_refl: float = 0.0,
    jitter_seed: int | None = None,
) -> nn.Module:
    """Full-batch Adam/BCE training of one `BenchmarkB6` on `bag_ids`.

    All bags are stacked into one `[N, I_max, T, d]` tensor (`stack_b6_batch`,
    zero-padded + instance-masked for bags with fewer real instances than
    `I_max`) and run through a single forward pass per epoch -- not a
    per-bag Python loop. This is a real throughput requirement, not an
    optimization nicety: a one-bag-at-a-time loop measured at ~2.8x GPU
    speedup over CPU on this project's real corpus (T-069, 2026-09-25),
    because the GPU never saw enough parallel work per call to amortize
    kernel-launch overhead. Batching does not change the loss/gradients for
    any bag (verified: identical loss/logits to the old per-bag loop on a
    uniform-I fixture, and the masked instance-mean for a padded bag matches
    that same bag run alone, unpadded -- see
    `tests/unit/models/test_benchmark_b6.py::TestTrainB6Batched`).

    Args:
        bags: C-02 `Bag` frame indexed by `bag_id`.
        obs: C-05 observations covering `bag_ids`'s parcels.
        bag_ids: Bags to train on (`fold.train_bag_ids`).
        arch_kwargs: `BenchmarkB6` constructor kwargs excluding `in_channels`.
        cap: Max instances per bag (`cfg.datasets.max_instances_per_bag`).
        cap_seed: Seed for `cap_bag_instances`/`bag_instance_series` -- fixed
            (`cfg.seed`) across every evaluation seed, ADR-0009's "identical
            parcels" fairness requirement.
        init_seed: `torch.manual_seed` before construction -- varies per
            evaluation seed (Q14), the only source of model stochasticity.
        lr, weight_decay: Adam hyperparameters (the tuned axes).
        epochs: Fixed epoch count for this fit (the third tuned axis).
        feature_cols: See `parcel_calendar_series`.
        grid_step_days: See `parcel_calendar_series`.
        device: `"cpu"` (default) or `"cuda"` -- model and per-bag tensors are
            moved once at construction; the capping/resampling stays on CPU
            (numpy), since only the network itself benefits from the GPU.
        series: Precomputed `bag_instance_series` output covering (at least)
            `bag_ids`, reused across every search trial/seed refit within one
            fold instead of recomputing the same resample on every call
            (T-069: `bag_instance_series` measured at 81.7s for 16 bags, and
            was being rebuilt from scratch 5+ times per fold). `None`
            (default) computes it fresh, unchanged from the original
            behaviour -- callers outside `fit_b6`/`evaluate_b6` (tests, direct
            use) need pass nothing.
        jitter_sigma_db, jitter_sigma_refl: B6's radiometric-jitter
            equivalent (T-124, ADR-0019's real Table 10 finding) -- additive
            Gaussian noise applied fresh each epoch to the SAR gamma0 (dB)
            and optical reflectance (0-1) channels respectively, never
            `MET_FEATURES`. Both default to `0.0`, an exact no-op that
            reproduces the pre-T-124 behaviour bit-for-bit (verified by
            test) -- every existing caller is unaffected unless it opts in.
        jitter_seed: Seed for the jitter RNG. `None` (default) seeds from
            `init_seed` so a jitter-enabled run is still fully reproducible
            without callers needing a fourth seed to track.

    Returns:
        The trained model, in `eval()` mode, left on `device`.

    Raises:
        PactError: `bag_ids` has only one `label_binary` class present
            (`reason_code="degenerate_train_labels"`).
    """
    train_bags = bags.loc[list(bag_ids)]
    labels = train_bags["label_binary"].astype(bool)
    if labels.nunique() < 2:
        raise PactError(
            "_train_b6: train split has only one label_binary class -- cannot fit a classifier.",
            stage=_STAGE,
            reason_code="degenerate_train_labels",
        )
    if series is None:
        series = bag_instance_series(
            train_bags,
            obs,
            cap=cap,
            seed=cap_seed,
            feature_cols=feature_cols,
            grid_step_days=grid_step_days,
        )

    torch.manual_seed(init_seed)
    model = BenchmarkB6(in_channels=len(feature_cols), **arch_kwargs).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)
    loss_fn = nn.BCEWithLogitsLoss()
    bag_order = list(train_bags.index)
    y_t = torch.tensor(labels.astype(int).to_numpy(), dtype=torch.float32, device=device)
    x_np, mask_np = stack_b6_batch([str(bid) for bid in bag_order], series)
    x_t = torch.tensor(x_np, dtype=torch.float32, device=device)
    mask_t = torch.tensor(mask_np, dtype=torch.bool, device=device)
    jitter_rng = np.random.default_rng(jitter_seed if jitter_seed is not None else init_seed)

    model.train()
    for _ in range(epochs):
        optimizer.zero_grad()
        x_epoch = _apply_b6_jitter(
            x_t, feature_cols, jitter_sigma_db, jitter_sigma_refl, jitter_rng
        )
        logits = model(x_epoch, instance_mask=mask_t).bag_logit
        loss = loss_fn(logits, y_t)
        loss.backward()
        optimizer.step()
    model.eval()
    return model


def predict_b6(
    model: nn.Module,
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    cap: int,
    cap_seed: int,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    grid_step_days: int = 1,
    device: str = "cpu",
    series: dict[str, np.ndarray] | None = None,
) -> pd.Series:
    """Apply a fitted B6 model to `bags`. Returns int 0/1, indexed by `bag_id` (str).

    `model` must already live on `device` (as `_train_b6` leaves it). All bags
    are batched into one forward pass (`stack_b6_batch`), same as `_train_b6`.
    `series`: precomputed `bag_instance_series` output covering `bags` -- see
    `_train_b6`'s docstring; `None` (default) computes it fresh."""
    if series is None:
        series = bag_instance_series(
            bags,
            obs,
            cap=cap,
            seed=cap_seed,
            feature_cols=feature_cols,
            grid_step_days=grid_step_days,
        )
    bag_order = [str(bag_id) for bag_id in bags.index]
    x_np, mask_np = stack_b6_batch(bag_order, series)
    x_t = torch.tensor(x_np, dtype=torch.float32, device=device)
    mask_t = torch.tensor(mask_np, dtype=torch.bool, device=device)
    model.eval()
    with torch.no_grad():
        logits = model(x_t, instance_mask=mask_t).bag_logit
        pred = (torch.sigmoid(logits) >= 0.5).int().cpu().numpy()
    return pd.Series(pred, index=bag_order, name="y_pred")


def _b6_arch_kwargs(b6_cfg: DictConfig) -> dict:
    return {
        "d_model": int(b6_cfg.d_model),
        "depth": int(b6_cfg.depth),
        "heads": int(b6_cfg.heads),
        "ffn_mult": int(b6_cfg.ffn_mult),
        "dropout": float(b6_cfg.dropout),
        "window_radii": tuple(int(r) for r in b6_cfg.window_radii_days),
    }


def fit_b6(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    fold: Fold,
    cfg: DictConfig,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    device: str = "cpu",
    series: dict[str, np.ndarray] | None = None,
) -> B6Model:
    """Search `{lr, weight_decay, epochs}` + fit B6 on `fold.train_bag_ids` (T-069).

    Runs an Optuna TPE search of `cfg.model.b6_benchmark.n_trials` trials
    (Q13 default: 30) over `cfg.model.b6_benchmark.search_space`,
    deterministic at `cfg.seed`, each trial scored by `balanced_accuracy` on
    `fold.val_bag_ids`. Architecture is fixed (see module docstring); only
    the optimization schedule is searched. The final model is the winning
    params refit on the train bags.

    Args:
        bags: C-02 `Bag` frame indexed by `bag_id`.
        obs: C-05 observations covering the fold's train/val bags' parcels.
        fold: The C-07 `Fold` to fit on.
        cfg: Composed config; reads `cfg.seed`, `cfg.datasets.
            max_instances_per_bag`, `cfg.model.b6_benchmark`.
        feature_cols: Which raw C-05 columns to resample (default:
            `DEFAULT_B3_FEATURE_COLS`).
        series: Precomputed `bag_instance_series` output covering (at least)
            `fold.train_bag_ids` + `fold.val_bag_ids`, reused for every
            search trial and the final refit instead of recomputing the
            same resample repeatedly (T-069). `None` (default) computes it
            once here, at the top of this call, from `fold`'s own `obs` --
            still a single computation per `fit_b6` call either way, never
            once per trial. Callers with a bigger precomputed set spanning
            multiple `fit_b6`/`evaluate_b6` calls (see `evaluate_b6`) pass
            their own dict; the cache key is implicit in Python scoping, not
            an explicit lookup key, so it cannot go stale across fold/obs
            boundaries -- a fresh dict is always used per fold.

    Returns:
        The fitted `B6Model`.

    Raises:
        PactError: `fold.train_bag_ids` has only one `label_binary` class
            (`reason_code="degenerate_train_labels"`), or `fold.val_bag_ids`
            is empty (`reason_code="empty_val_split"`).
    """
    train_labels = bags.loc[fold.train_bag_ids, "label_binary"].astype(bool)
    if train_labels.nunique() < 2:
        raise PactError(
            f"fit_b6: {fold.regime}/fold_{fold.fold_id} train split has only one label_binary "
            "class -- cannot fit a classifier.",
            stage=_STAGE,
            reason_code="degenerate_train_labels",
        )
    if not fold.val_bag_ids:
        raise PactError(
            f"fit_b6: {fold.regime}/fold_{fold.fold_id} has no val_bag_ids -- cannot score a "
            "hyperparameter search.",
            stage=_STAGE,
            reason_code="empty_val_split",
        )

    b6_cfg = cfg.model.b6_benchmark
    arch_kwargs = _b6_arch_kwargs(b6_cfg)
    cap = int(cfg.datasets.max_instances_per_bag)
    seed = int(cfg.seed)
    grid_step_days = int(b6_cfg.grid_step_days)
    search_space = {name: (bounds[0], bounds[1]) for name, bounds in b6_cfg.search_space.items()}
    # T-124: B6's radiometric-jitter equivalent (ADR-0019's real Table 10
    # finding). Both default 0.0 -- an exact no-op, every config predating
    # this change (or a test's bare DictConfig) behaves identically.
    jitter_sigma_db = float(b6_cfg.get("jitter_sigma_db", 0.0))
    jitter_sigma_refl = float(b6_cfg.get("jitter_sigma_refl", 0.0))

    val_bags = bags.loc[fold.val_bag_ids]
    y_val = val_bags["label_binary"].astype(int).to_numpy()

    if series is None:
        fit_bag_ids = list(dict.fromkeys([*fold.train_bag_ids, *fold.val_bag_ids]))
        series = bag_instance_series(
            bags.loc[fit_bag_ids],
            obs,
            cap=cap,
            seed=seed,
            feature_cols=feature_cols,
            grid_step_days=grid_step_days,
        )

    def objective(trial: optuna.Trial) -> float:
        params = _sample_b6_params(trial, search_space)
        model = _train_b6(
            bags,
            obs,
            fold.train_bag_ids,
            arch_kwargs,
            cap,
            seed,
            seed,
            lr=params["lr"],
            weight_decay=params["weight_decay"],
            epochs=int(params["epochs"]),
            feature_cols=feature_cols,
            grid_step_days=grid_step_days,
            device=device,
            series=series,
            jitter_sigma_db=jitter_sigma_db,
            jitter_sigma_refl=jitter_sigma_refl,
        )
        y_pred = predict_b6(
            model,
            val_bags,
            obs,
            cap,
            seed,
            feature_cols,
            grid_step_days,
            device=device,
            series=series,
        )
        return balanced_accuracy(y_val, y_pred.to_numpy())

    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=seed))
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study.optimize(objective, n_trials=int(b6_cfg.n_trials))

    final_model = _train_b6(
        bags,
        obs,
        fold.train_bag_ids,
        arch_kwargs,
        cap,
        seed,
        seed,
        lr=study.best_params["lr"],
        weight_decay=study.best_params["weight_decay"],
        epochs=int(study.best_params["epochs"]),
        feature_cols=feature_cols,
        grid_step_days=grid_step_days,
        device=device,
        series=series,
        jitter_sigma_db=jitter_sigma_db,
        jitter_sigma_refl=jitter_sigma_refl,
    )
    return B6Model(module=final_model, best_params=dict(study.best_params))


def evaluate_b6(
    bags: pd.DataFrame,
    obs: pd.DataFrame,
    folds: Sequence[Fold],
    cfg: DictConfig,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    normalize: bool = True,
    feature_cols: tuple[str, ...] = DEFAULT_B3_FEATURE_COLS,
    device: str = "cpu",
) -> list[Result]:
    """Search once per fold, then fit-on-train / predict-on-test per seed (T-069).

    Mirrors `baselines.evaluate_b3_xgboost`'s pattern: the >=5 seed rows are
    not identical -- each seed refits `_train_b6` fresh with
    `torch.manual_seed(seed)`, reusing the fold's winning hyperparameters, so
    seed-to-seed variance reflects the network's own real init/training
    stochasticity. The instance-cap seed stays fixed at `cfg.seed` across
    every evaluation seed (ADR-0009 fairness -- see module docstring).

    Args:
        bags: C-02 `Bag` frame, indexed by `bag_id`.
        obs: C-05 observations covering every bag's parcels.
        folds: One regime's `Fold`s (or several regimes' -- each carries its
            own `regime`).
        cfg: Composed config; see `fit_b6`.
        seeds: Q14 default: `DEFAULT_SEEDS`, 5.
        normalize: Apply the fold's leakage-safe `Normalizer` (T-115) before
            resampling -- the real production path. `False` only for a small
            test fixture, same convention as `evaluate_b4_cnn`/`evaluate_b5_lstm`.
        feature_cols: Which raw C-05 columns to resample.

    Returns:
        One `Result` per `(fold, seed)`, ready for `aggregate_seeds`/
        `pool_paired_decisions`.
    """
    block_id = spatial_blocks(bags.reset_index())
    b6_cfg = cfg.model.b6_benchmark
    arch_kwargs = _b6_arch_kwargs(b6_cfg)
    cap = int(cfg.datasets.max_instances_per_bag)
    cap_seed = int(cfg.seed)
    grid_step_days = int(b6_cfg.grid_step_days)
    jitter_sigma_db = float(b6_cfg.get("jitter_sigma_db", 0.0))
    jitter_sigma_refl = float(b6_cfg.get("jitter_sigma_refl", 0.0))

    results: list[Result] = []
    for fold in folds:
        fold_obs = apply_normalizer(obs, fit_normalizer(obs, fold, cfg, bags)) if normalize else obs
        # Computed once per fold, from this fold's own `fold_obs` -- reused for
        # every search trial, the final refit (inside fit_b6), and every seed's
        # train+predict below. No explicit cache key: a fresh local dict per
        # fold iteration can never be served across a fold/obs boundary where
        # cap/seed/feature_cols/grid_step_days or the normalized values differ,
        # because there is no persistent cache for a wrong key to reach into.
        fold_bag_ids = list(
            dict.fromkeys([*fold.train_bag_ids, *fold.val_bag_ids, *fold.test_bag_ids])
        )
        fold_series = bag_instance_series(
            bags.loc[fold_bag_ids],
            fold_obs,
            cap=cap,
            seed=cap_seed,
            feature_cols=feature_cols,
            grid_step_days=grid_step_days,
        )
        fitted = fit_b6(
            bags, fold_obs, fold, cfg, feature_cols=feature_cols, device=device, series=fold_series
        )
        test_bags = bags.loc[fold.test_bag_ids]
        y_true = test_bags["label_binary"].astype(int)

        for seed in seeds:
            model = _train_b6(
                bags,
                fold_obs,
                fold.train_bag_ids,
                arch_kwargs,
                cap,
                cap_seed,
                seed,
                lr=fitted.best_params["lr"],
                weight_decay=fitted.best_params["weight_decay"],
                epochs=int(fitted.best_params["epochs"]),
                feature_cols=feature_cols,
                grid_step_days=grid_step_days,
                device=device,
                series=fold_series,
                jitter_sigma_db=jitter_sigma_db,
                jitter_sigma_refl=jitter_sigma_refl,
            )
            y_pred = predict_b6(
                model,
                test_bags,
                fold_obs,
                cap,
                cap_seed,
                feature_cols,
                grid_step_days,
                device=device,
                series=fold_series,
            )
            predictions = pd.DataFrame(
                {
                    "bag_id": test_bags.index.astype(str),
                    "y_true": y_true.to_numpy(),
                    "y_pred": y_pred.reindex(test_bags.index.astype(str)).to_numpy(),
                    "block_id": block_id.loc[test_bags.index].to_numpy(),
                }
            )
            results.append(
                Result(
                    model="b6_benchmark",
                    regime=fold.regime,
                    fold_id=fold.fold_id,
                    seed=seed,
                    metrics={
                        "balanced_accuracy": balanced_accuracy(
                            y_true.to_numpy(), predictions["y_pred"].to_numpy()
                        )
                    },
                    predictions=predictions,
                )
            )
    return results
