"""Pretraining — M14. T-071 (this file so far): the unlabelled corpus. ADR-0017.

The corpus is every (parcel, season) whose observations lie in the fold's
**train domain** — `fold.train_districts` × `fold.train_seasons` — minus any
parcel that sits in a val/test bag. It is **input features only**: items are
`TokenSequence`s (C-09, no label field), and the builder refuses an `obs`
frame that carries a label-like column, so no label is reachable from the
pretraining path. Nothing is fitted here; the fold's `Normalizer` is applied
by `tokenize_parcel`. Pretraining sequences are the parcel's *whole season*
(no bag window), real acquisitions only (ADR-0008).

Parcel-seasons with an unanchored row (null `tau_gdd`) cannot be placed on
the thermal axis; they are excluded **and counted** (`n_unanchored`, logged),
never silently dropped or imputed (R7).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from torch.utils.data import Dataset

from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.datasets.tokenize import TokenSequence, tokenize_parcel

if TYPE_CHECKING:
    import pandas as pd
    from omegaconf import DictConfig

    from pact.splits.normalize import Normalizer
    from pact.splits.regimes import Fold

_STAGE = "training"
_LOGGER = get_logger(__name__)
_LABEL_COLS = frozenset(
    {"label", "label_severity", "label_source", "label_confidence", "is_positive", "severity"}
)
_KEY_COLS = ("parcel_id", "district", "season")


class PretrainCorpus(Dataset[TokenSequence]):
    """Unlabelled, fold-restricted parcel-season sequences for MAE pretraining.

    `keys` are the retained `(parcel_id, season)` pairs, sorted; `n_unanchored`
    counts parcel-seasons excluded for null `tau_gdd`.
    """

    def __init__(
        self,
        groups: dict[tuple[str, int], pd.DataFrame],
        normalizer: Normalizer,
        cfg: DictConfig,
        n_unanchored: int,
    ) -> None:
        self._groups = groups
        self.keys = sorted(groups)
        self._normalizer = normalizer
        self._cfg = cfg
        self.n_unanchored = n_unanchored

    def __len__(self) -> int:
        return len(self.keys)

    def __getitem__(self, i: int) -> TokenSequence:
        return tokenize_parcel(self._groups[self.keys[i]], self._cfg, self._normalizer)


def build_pretrain_corpus(
    obs: pd.DataFrame,
    bags: pd.DataFrame,
    fold: Fold,
    normalizer: Normalizer,
    cfg: DictConfig,
) -> PretrainCorpus:
    """Assemble the fold's unlabelled pretraining corpus (T-071).

    Args:
        obs: C-05 observation rows (with `district`, `season`) — may cover
            more than the train domain; it is restricted here.
        bags: C-02 bag frame — used **only** for `parcel_ids` of val/test bags,
            to exclude them. Its labels are never read.
        fold: C-07 `Fold`.
        normalizer: the fold's C-16 `Normalizer`.
        cfg: reads `cfg.datasets.min_pretrain_parcel_seasons`.

    Raises:
        PactError: `obs` has a label-like column (`label_in_pretrain_path`),
            lacks a key column (`missing_obs_columns`), or the corpus is below
            the size floor (`corpus_too_small`).
    """
    leaked = _LABEL_COLS & set(obs.columns)
    if leaked:
        raise PactError(
            f"build_pretrain_corpus: obs carries label column(s) {sorted(leaked)} — "
            "pretraining is input-features-only (ADR-0017).",
            stage=_STAGE,
            reason_code="label_in_pretrain_path",
        )
    missing = [c for c in _KEY_COLS if c not in obs.columns]
    if missing:
        raise PactError(
            f"build_pretrain_corpus: obs missing column(s) {missing}.",
            stage=_STAGE,
            reason_code="missing_obs_columns",
        )

    held_out = set(fold.val_bag_ids) | set(fold.test_bag_ids)
    held_parcels = {
        str(p) for ids in bags.loc[bags["bag_id"].isin(held_out), "parcel_ids"] for p in ids
    }
    in_domain = obs["district"].isin(fold.train_districts) & obs["season"].isin(fold.train_seasons)
    kept = obs[in_domain & ~obs["parcel_id"].astype(str).isin(held_parcels)]

    groups: dict[tuple[str, int], pd.DataFrame] = {}
    n_unanchored = 0
    for (pid, season), g in kept.groupby(["parcel_id", "season"]):
        if g["tau_gdd"].isna().any():
            n_unanchored += 1
            continue
        groups[(str(pid), int(str(season)))] = g

    floor = int(cfg.datasets.min_pretrain_parcel_seasons)
    if len(groups) < floor:
        raise PactError(
            f"build_pretrain_corpus: {len(groups)} parcel-seasons < floor {floor} "
            f"({n_unanchored} excluded as unanchored).",
            stage=_STAGE,
            reason_code="corpus_too_small",
        )
    _LOGGER.info(
        "pretrain corpus: %d parcel-seasons (%d unanchored excluded), fold %s/%d",
        len(groups),
        n_unanchored,
        fold.regime,
        fold.fold_id,
    )
    return PretrainCorpus(groups, normalizer, cfg, n_unanchored)
