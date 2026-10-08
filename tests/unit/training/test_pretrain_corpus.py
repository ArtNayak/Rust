"""Unit tests for `pact.training.pretrain` corpus — T-071 (M14, ADR-0017)."""

from __future__ import annotations

import dataclasses

import pandas as pd
import pytest
from omegaconf import OmegaConf

from pact.core.exceptions import PactError
from pact.datasets.tokenize import TokenSequence
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.splits.normalize import NORMALIZED_FEATURES, Normalizer
from pact.splits.regimes import Fold
from pact.training.pretrain import PretrainCorpus, build_pretrain_corpus

_ALL = [*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES]
_COV = sorted({c for cols in NORMALIZED_FEATURES.values() for c in cols})
_CFG = OmegaConf.create({"datasets": {"min_pretrain_parcel_seasons": 1}})


def _norm() -> Normalizer:
    return Normalizer(
        regime="r4_spatiotemporal",
        fold_id=0,
        method="robust",
        center={c: 0.0 for c in _COV},
        scale={c: 1.0 for c in _COV},
        n_train_rows=1,
        data_hash="x",
    )


def _fold(**kw) -> Fold:
    base = dict(
        regime="r4_spatiotemporal",
        fold_id=0,
        seed=42,
        train_bag_ids=["b_tr"],
        val_bag_ids=["b_val"],
        test_bag_ids=["b_te"],
        train_districts=["A"],
        test_districts=["B"],
        train_seasons=[2021],
        test_seasons=[2022],
        train_parcel_ids=[],
        group_assignment={},
        created_at="2026-10-07",
        config_hash="c",
        data_hash="synthetic:test",
    )
    base.update(kw)
    return Fold(**base)


def _obs(parcel: str, district: str, season: int, taus=(100.0, 200.0)) -> list[dict]:
    rows = []
    for i, tau in enumerate(taus):
        r: dict[str, object] = {
            "obs_id": f"{parcel}_{season}_{i}",
            "parcel_id": parcel,
            "district": district,
            "season": season,
            "modality": "sar",
            "acquisition_time": pd.Timestamp("2021-01-01") + pd.Timedelta(days=i),
            "tau_gdd": tau,
            "quality_flag": 0,
        }
        r.update({c: float(i + 1) for c in _ALL})
        rows.append(r)
    return rows


def _bags() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"bag_id": "b_tr", "parcel_ids": ["p_train"], "label_severity": 4},
            {"bag_id": "b_val", "parcel_ids": ["p_val"], "label_severity": 0},
            {"bag_id": "b_te", "parcel_ids": ["p_test"], "label_severity": 3},
        ]
    )


def _frame() -> pd.DataFrame:
    rows = (
        _obs("p_train", "A", 2021)  # in domain, labelled-train parcel: kept
        + _obs("p_unlab", "A", 2021)  # in domain, no bag: kept
        + _obs("p_unlab", "A", 2021)[:0]
        + _obs("p_val", "A", 2021)  # in domain but val-bag parcel: excluded
        + _obs("p_test", "A", 2021)  # in domain but test-bag parcel: excluded
        + _obs("p_other_dist", "B", 2021)  # wrong district: excluded
        + _obs("p_other_season", "A", 2022)  # wrong season: excluded
    )
    return pd.DataFrame(rows)


def _build(obs=None, fold=None, cfg=_CFG) -> PretrainCorpus:
    return build_pretrain_corpus(
        _frame() if obs is None else obs, _bags(), fold or _fold(), _norm(), cfg
    )


def test_fold_restriction() -> None:
    """DoD: only train-domain, non-held-out parcel-seasons are in the corpus."""
    corpus = _build()
    assert corpus.keys == [("p_train", 2021), ("p_unlab", 2021)]
    assert len(corpus) == 2


def test_no_val_or_test_parcel_reachable() -> None:
    corpus = _build()
    got = {corpus[i].parcel_id for i in range(len(corpus))}
    assert got.isdisjoint({"p_val", "p_test", "p_other_dist", "p_other_season"})


def test_items_are_unlabelled_token_sequences() -> None:
    """DoD: no label reachable — items are C-09 TokenSequences with no label field."""
    corpus = _build()
    item = corpus[0]
    assert isinstance(item, TokenSequence)
    assert not any("label" in f.name or "sever" in f.name for f in dataclasses.fields(item))
    assert not hasattr(corpus, "_bags") and not hasattr(corpus, "labels")


@pytest.mark.parametrize("col", ["label", "label_severity", "is_positive"])
def test_label_column_in_obs_raises(col: str) -> None:
    obs = _frame().assign(**{col: 1})
    with pytest.raises(PactError) as e:
        _build(obs=obs)
    assert e.value.reason_code == "label_in_pretrain_path"


def test_size_floor_raises() -> None:
    """DoD: corpus size is verified, not assumed."""
    cfg = OmegaConf.create({"datasets": {"min_pretrain_parcel_seasons": 3}})
    with pytest.raises(PactError) as e:
        _build(cfg=cfg)
    assert e.value.reason_code == "corpus_too_small"
    _build(cfg=OmegaConf.create({"datasets": {"min_pretrain_parcel_seasons": 2}}))


def test_unanchored_parcel_season_excluded_and_counted() -> None:
    obs = _frame()
    obs.loc[obs["parcel_id"] == "p_unlab", "tau_gdd"] = float("nan")
    corpus = _build(obs=obs)
    assert corpus.keys == [("p_train", 2021)]
    assert corpus.n_unanchored == 1


def test_missing_key_column_raises() -> None:
    with pytest.raises(PactError) as e:
        _build(obs=_frame().drop(columns=["district"]))
    assert e.value.reason_code == "missing_obs_columns"


def test_each_sequence_is_tokenized_once_not_per_access(monkeypatch: pytest.MonkeyPatch) -> None:
    import pact.training.pretrain as pre

    calls: list[str] = []
    orig = pre.tokenize_parcel

    def counting(obs, cfg, norm):  # noqa: ANN001
        calls.append(str(obs["parcel_id"].iloc[0]))
        return orig(obs, cfg, norm)

    monkeypatch.setattr(pre, "tokenize_parcel", counting)
    corpus = _build()
    for _ in range(3):  # three "epochs"
        for i in range(len(corpus)):
            corpus[i]
    assert len(calls) == len(corpus)  # one tokenization per parcel-season in total
    assert corpus[0] is corpus[0]  # the cached object is returned
