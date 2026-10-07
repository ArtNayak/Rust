"""SC1-SC4 shortcut baselines (M13, T-092)."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd
import pytest

from pact.core.exceptions import PactError
from pact.evaluation.aggregate import Result
from pact.featurestore.schema import OPT_FEATURES, SAR_FEATURES
from pact.models.shortcut import (
    SC1_WEATHER_ONLY_FEATURES,
    SC4_METADATA_ONLY_FEATURES,
    evaluate_sc2_geography_only,
    evaluate_sc3_date_only,
)
from pact.splits.regimes import Fold


def _fold(train: list[str], test: list[str], regime: str = "r1_random") -> Fold:
    return Fold(
        regime=regime, fold_id=0, seed=1, train_bag_ids=train, val_bag_ids=[],
        test_bag_ids=test, train_districts=["A"], test_districts=["A"], train_seasons=[1],
        test_seasons=[1], train_parcel_ids=[], group_assignment={},
        created_at="2026-01-01T00:00:00Z", config_hash="x", data_hash="x",
    )  # fmt: skip


def _bags() -> pd.DataFrame:
    # label == district == "late season": SC2 and SC3 must each learn it when seen in train.
    rows = []
    for i in range(8):
        pos = i % 2 == 0
        rows.append(
            {
                "bag_id": f"b{i}",
                "district": "A" if pos else "B",
                "state": "K",
                "season": 2020 + i // 4,
                "tau_start": 500.0 if pos else 100.0,
                "tau_end": 600.0 if pos else 200.0,
                "date_start": pd.Timestamp("2020-02-01" if pos else "2019-12-01").date(),
                "date_end": pd.Timestamp("2020-03-01" if pos else "2019-12-31").date(),
                "label_binary": pos,
            }
        )
    return pd.DataFrame(rows).set_index("bag_id", drop=False)


def test_sc1_sc4_feature_sets_are_disjoint_from_radiometry() -> None:
    assert SC1_WEATHER_ONLY_FEATURES and SC4_METADATA_ONLY_FEATURES
    assert not set(SC1_WEATHER_ONLY_FEATURES) & (set(SAR_FEATURES) | set(OPT_FEATURES))
    assert not set(SC4_METADATA_ONLY_FEATURES) & set(SC1_WEATHER_ONLY_FEATURES)


@pytest.mark.parametrize("fn", [evaluate_sc2_geography_only, evaluate_sc3_date_only])
def test_sc_learns_a_planted_shortcut(
    fn: Callable[[pd.DataFrame, list[Fold]], list[Result]],
) -> None:
    # train on b0-b3 (both districts, season 2020), test b4-b7 (same districts, season 2021)
    res = fn(_bags(), [_fold(["b0", "b1", "b2", "b3"], ["b4", "b5", "b6", "b7"])])
    assert len(res) == 5 and all(r.metrics["balanced_accuracy"] == 1.0 for r in res)


def test_sc2_unseen_district_is_uninformative_by_construction() -> None:
    bags = _bags()
    bags.loc[["b4", "b5", "b6", "b7"], "district"] = "Z"  # unseen; season 2021 also unseen
    res = evaluate_sc2_geography_only(
        bags, [_fold(["b0", "b1", "b2", "b3"], ["b4", "b5", "b6", "b7"], "r4_spatiotemporal")]
    )
    assert res[0].predictions["y_pred"].nunique() == 1  # only the intercept speaks
    assert res[0].metrics["balanced_accuracy"] == 0.5


def test_sc_single_class_train_raises() -> None:
    with pytest.raises(PactError):
        evaluate_sc3_date_only(_bags(), [_fold(["b0", "b2"], ["b1", "b3"])])


def test_sc1_sc4_delegate_to_b6_with_restricted_cols_and_own_model_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pact.models import shortcut

    seen: dict[str, tuple[str, ...]] = {}

    def fake_b6(*_a: object, feature_cols: tuple[str, ...], **_k: object) -> list[Result]:
        seen["cols"] = feature_cols
        preds = pd.DataFrame({"bag_id": ["b"], "y_true": [1], "y_pred": [1], "block_id": [0]})
        return [Result("b6_benchmark", "r1_random", 0, 0, {"balanced_accuracy": 1.0}, preds)]

    monkeypatch.setattr(shortcut, "evaluate_b6", fake_b6)
    sc1 = shortcut.evaluate_sc1_weather_only(_bags(), pd.DataFrame(), [], None)  # type: ignore[arg-type]
    assert sc1[0].model == "sc1_weather" and seen["cols"] == SC1_WEATHER_ONLY_FEATURES
    sc4 = shortcut.evaluate_sc4_metadata_only(_bags(), pd.DataFrame(), [], None)  # type: ignore[arg-type]
    assert sc4[0].model == "sc4_metadata" and seen["cols"] == SC4_METADATA_ONLY_FEATURES
