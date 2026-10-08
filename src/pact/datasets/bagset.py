"""Bag assembly for multiple-instance learning — M11, T-058, ADR-0009.

A **bag** is one survey unit × one reporting window; it carries the label.
An **instance** is one parcel's full multi-modal observation sequence
*within that window* (ADR-0009). `BagDataset` turns the C-02 `Bag` frame
plus the C-05 observation frame into `BagSample`s — a list of
`TokenSequence` instances, the bag's severity label, and the strata that
`T-094` reports on.

Fold-aware: `split` picks `fold.{train,val,test}_bag_ids`. Very large bags
are capped to `cfg.datasets.max_instances_per_bag` (Q11: 64) by a seed rule
keyed on `(bag_id, cfg.seed)` only — **not** on the split — so the identical
parcels are kept whether the dataset is built for training or evaluation
(ADR-0009: "a documented sampling rule applied identically at train and
eval").

No statistic is fitted here. `tokenize_parcel` *applies* the fold's
`Normalizer` (M12, C-16), which is injected. When a fold `overlay` (C-17,
`06_build_splits.py`) is passed, its per-fold `peer_resid_*` columns are
merged into `obs` by `splits.build.merge_fold_overlay` **before** grouping —
the merge is total or it raises (a base row with no overlay is a build
error, never a silent fold-agnostic residual leaking into training). Pass
`overlay=None` only for the deliberately single-fold case (the provisional
pilot, or a synthetic fixture).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from torch.utils.data import Dataset

from pact.core.exceptions import MissingDataError, PactError
from pact.datasets.tokenize import TokenSequence, tokenize_parcel
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.build import merge_fold_overlay

if TYPE_CHECKING:
    from omegaconf import DictConfig

    from pact.splits.normalize import Normalizer
    from pact.splits.regimes import Fold

_STAGE = "datasets"
_FEATURE_COLS = frozenset((*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES))
_SPLITS = {"train": "train_bag_ids", "val": "val_bag_ids", "test": "test_bag_ids"}
_META_COLS = (
    "district",
    "season",
    "prevalence_stratum",
    "has_fallback_anchor",
    "negative_pool",
    "is_positive",
)


@dataclass
class BagSample:
    """One bag — the `BagDataset.__getitem__` return. Not persisted.

    `instances[k]` is the `TokenSequence` for `parcel_ids[k]` (post
    instance-cap). `meta` carries C-02 strata for stratified reporting
    (T-094); it is never a model input.
    """

    instances: list[TokenSequence]
    label: int
    bag_id: str
    parcel_ids: list[str]
    meta: dict[str, object]

    def __len__(self) -> int:
        return len(self.instances)


def _cap_seed(bag_id: str, seed: int) -> int:
    """Deterministic RNG seed for one bag's instance subsampling.

    Keyed on `(bag_id, seed)` only — never the split — so a capped bag keeps
    the same parcels at train and at eval. `hash()` is salted per process,
    so use a stable digest.
    """
    digest = hashlib.sha256(f"{bag_id}:{seed}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


class BagDataset(Dataset[BagSample]):
    """C-02 bags → `BagSample`s for one fold and split (ADR-0009).

    Args:
        bags: C-02 `Bag` frame — `bag_id`, `parcel_ids`, `label_severity`,
            `tau_start`, `tau_end`, plus the strata in `_META_COLS`.
        obs: C-05 `ParcelObservation` rows covering (at least) this split's
            parcels. Grouped by `parcel_id` once at construction.
        fold: The C-07 `Fold` (a `make_splits` output).
        split: `"train"`, `"val"` or `"test"` — selects the fold's bag ids.
        normalizer: The fold's C-16 `Normalizer` (a `fit_normalizer`
            output). Passed straight to `tokenize_parcel`.
        cfg: Composed config. Reads `cfg.seed` and
            `cfg.datasets.max_instances_per_bag`.

    Raises:
        PactError: unknown `split` (`reason_code="unknown_split"`), or a
            fold bag id missing from `bags` (`reason_code="unknown_bag_id"`).
    """

    def __init__(
        self,
        bags: pd.DataFrame,
        obs: pd.DataFrame,
        fold: Fold,
        split: str,
        normalizer: Normalizer,
        cfg: DictConfig,
        overlay: pd.DataFrame | None = None,
    ) -> None:
        if split not in _SPLITS:
            raise PactError(
                f"BagDataset: split={split!r} not in {sorted(_SPLITS)}.",
                stage=_STAGE,
                reason_code="unknown_split",
            )
        self._split = split
        self._fold = fold
        self._normalizer = normalizer
        self._cfg = cfg
        self._cap = int(cfg.datasets.max_instances_per_bag)
        self._seed = int(cfg.seed)
        self._window = str(cfg.datasets.get("bag_window", "tau"))
        self._include_met = bool(cfg.datasets.get("include_met", False))
        self._tau_axis = str(cfg.datasets.get("tau_axis", "gdd"))
        self._gdd_per_day = float(cfg.datasets.get("calendar_gdd_per_day", 12.0))
        self._grid = bool(cfg.datasets.get("resample_grid", False))
        if self._tau_axis not in ("gdd", "calendar"):
            raise PactError(
                f"BagDataset: cfg.datasets.tau_axis={self._tau_axis!r} not in ('gdd', 'calendar').",
                stage=_STAGE,
                reason_code="unknown_tau_axis",
            )
        if self._window not in ("tau", "calendar"):
            raise PactError(
                f"BagDataset: cfg.datasets.bag_window={self._window!r} not in ('tau', 'calendar').",
                stage=_STAGE,
                reason_code="unknown_bag_window",
            )

        bag_ids = list(getattr(fold, _SPLITS[split]))
        indexed = bags.set_index("bag_id")
        unknown = [b for b in bag_ids if b not in indexed.index]
        if unknown:
            raise PactError(
                f"BagDataset: {len(unknown)} {split} bag id(s) absent from the bag frame "
                f"(e.g. {unknown[:3]}).",
                stage=_STAGE,
                reason_code="unknown_bag_id",
            )
        self._bag_ids = bag_ids
        self._bags = indexed.loc[bag_ids]
        if overlay is not None:
            obs = merge_fold_overlay(obs, overlay)
        self._obs_by_parcel = {str(pid): g for pid, g in obs.groupby("parcel_id")}
        # District-scale weather rows (C-05 `met`, synthetic parcel id) are context shared by every
        # parcel of a (district, season); they join each instance as `met` tokens (OBS-052).
        self._met = (
            {k: g for k, g in obs[obs["modality"] == "met"].groupby(["district", "season"])}
            if self._include_met
            else {}
        )

    def __len__(self) -> int:
        return len(self._bag_ids)

    def _in_window(self, p_obs: pd.DataFrame, row: pd.Series) -> pd.DataFrame:
        """The bag's observations: tau window (`tau`) or calendar-date window (`calendar`)."""
        if self._window == "tau":
            return p_obs[p_obs["tau_gdd"].between(float(row["tau_start"]), float(row["tau_end"]))]
        acq = pd.DatetimeIndex(p_obs["acquisition_time"])
        if acq.tz is not None:
            acq = acq.tz_localize(None)
        day = acq.normalize()
        lo, hi = pd.Timestamp(row["date_start"]), pd.Timestamp(row["date_end"])
        return p_obs[(day >= lo) & (day <= hi)]

    @staticmethod
    def _day_offsets(window: pd.DataFrame, row: pd.Series) -> np.ndarray:
        acq = pd.DatetimeIndex(window["acquisition_time"])
        if acq.tz is not None:
            acq = acq.tz_localize(None)
        return (acq.normalize() - pd.Timestamp(row["date_start"])).days.to_numpy(dtype=float)

    def _calendar_tau(self, window: pd.DataFrame, row: pd.Series) -> pd.DataFrame:
        """Ablation A2: replace thermal time by calendar days since the window start (x GDD/day)."""
        out = window.copy()
        out["tau_gdd"] = self._day_offsets(window, row) * self._gdd_per_day
        return out

    def _grid_fill(self, window: pd.DataFrame, row: pd.Series) -> pd.DataFrame:
        """Ablation A1: B6-style daily grid with linear fill, per modality, instead of real tokens.

        For every modality present: one value per calendar day in `[date_start, date_end]`,
        `np.interp` over the per-day medians of the real acquisitions (edge-constant beyond them);
        `tau_gdd` is interpolated the same way. A column with no real value stays NaN (flagged).
        """
        lo, hi = pd.Timestamp(row["date_start"]), pd.Timestamp(row["date_end"])
        n_days = (hi - lo).days + 1
        grid = np.arange(n_days, dtype=float)
        day = self._day_offsets(window, row)
        pid = window["parcel_id"].iloc[0]
        frames = []
        for mod, g in window.assign(_day=day).groupby("modality"):
            feats = [c for c in g.columns if c in _FEATURE_COLS]
            per_day = g.groupby("_day")[[*feats, "tau_gdd"]].median().sort_index()
            data: dict[str, np.ndarray] = {}
            for c in [*feats, "tau_gdd"]:
                valid = per_day[c].dropna()
                data[c] = (
                    np.interp(grid, valid.index.to_numpy(dtype=float), valid.to_numpy(dtype=float))
                    if len(valid)
                    else np.full(n_days, np.nan)
                )
            frame = pd.DataFrame(data)
            frame["modality"] = mod
            frame["parcel_id"] = pid
            frame["quality_flag"] = 0
            frame["acquisition_time"] = lo + pd.to_timedelta(grid, unit="D")
            frames.append(frame)
        return pd.concat(frames, ignore_index=True)

    def _instances_for(self, parcel_ids: list[str], row: pd.Series) -> list[TokenSequence]:
        seqs: list[TokenSequence] = []
        for pid in parcel_ids:
            p_obs = self._obs_by_parcel.get(pid)
            if p_obs is None or p_obs.empty:
                raise MissingDataError(
                    f"BagDataset: no observations for parcel {pid}.",
                    stage=_STAGE,
                    reason_code="no_observations",
                )
            if p_obs["tau_gdd"].isna().any():
                raise MissingDataError(
                    f"BagDataset: parcel {pid} has unanchored row(s) (null tau_gdd) — "
                    "cannot window it onto the thermal axis.",
                    stage=_STAGE,
                    reason_code="unanchored_observation",
                )
            window = self._in_window(p_obs, row)
            if window.empty:
                raise MissingDataError(
                    f"BagDataset: parcel {pid} has no observations in the bag window "
                    f"({self._window} window of bag row).",
                    stage=_STAGE,
                    reason_code="no_observations_in_window",
                )
            if self._include_met:
                met = self._met.get((row["district"], row["season"]))
                if met is None:
                    raise MissingDataError(
                        f"BagDataset: no met rows for district={row['district']!r} "
                        f"season={row['season']!r}.",
                        stage=_STAGE,
                        reason_code="no_met_observations",
                    )
                window = pd.concat(
                    [window, self._in_window(met, row).assign(parcel_id=pid)], ignore_index=True
                )
            if self._grid:
                window = self._grid_fill(window, row)
            if self._tau_axis == "calendar":
                window = self._calendar_tau(window, row)
            seqs.append(tokenize_parcel(window, self._cfg, self._normalizer))
        return seqs

    def _cap_parcels(self, bag_id: str, parcel_ids: list[str]) -> list[str]:
        if len(parcel_ids) <= self._cap:
            return parcel_ids
        rng = np.random.default_rng(_cap_seed(bag_id, self._seed))
        picked = rng.choice(sorted(parcel_ids), size=self._cap, replace=False)
        return sorted(picked.tolist())

    def __getitem__(self, i: int) -> BagSample:
        bag_id = self._bag_ids[i]
        row = self._bags.loc[bag_id]
        parcel_ids = self._cap_parcels(bag_id, [str(p) for p in row["parcel_ids"]])
        instances = self._instances_for(parcel_ids, row)
        meta = {c: row[c] for c in _META_COLS if c in self._bags.columns}
        return BagSample(
            instances=instances,
            label=int(row["label_severity"]),
            bag_id=bag_id,
            parcel_ids=parcel_ids,
            meta=meta,
        )
