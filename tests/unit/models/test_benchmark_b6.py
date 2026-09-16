"""Tests for the B6 benchmark (`models.benchmark_b6`) — M13, T-068."""

from __future__ import annotations

import hashlib
from datetime import date

import numpy as np
import pandas as pd
import pytest
import torch

from pact.core.exceptions import MissingDataError
from pact.models.benchmark_b6 import (
    BenchmarkB6,
    bag_instance_series,
    cap_bag_instances,
    parcel_calendar_series,
)

_TINY_FEATURE_COLS = ("ndvi", "gamma0_vv_db")


def _obs_row(parcel_id: str, day: str, ndvi: float, gamma: float) -> dict:
    return {
        "parcel_id": parcel_id,
        "district": "D",
        "season": 2020,
        "modality": "opt",
        "acquisition_time": pd.Timestamp(day, tz="UTC"),
        "ndvi": ndvi,
        "gamma0_vv_db": gamma,
    }


class TestCapBagInstances:
    def test_returns_all_ids_under_cap(self) -> None:
        ids = ["p1", "p0", "p2"]
        assert cap_bag_instances("b0", ids, cap=5, seed=42) == ["p0", "p1", "p2"]

    def test_matches_bagset_seed_formula_bit_for_bit(self) -> None:
        """Falsifiability target: perturbing the digest formula changes the pick."""
        ids = [f"p{i}" for i in range(20)]
        picked = cap_bag_instances("bag-x", ids, cap=5, seed=7)
        digest = hashlib.sha256(b"bag-x:7").digest()
        rng = np.random.default_rng(int.from_bytes(digest[:8], "big"))
        expected = sorted(rng.choice(sorted(ids), size=5, replace=False).tolist())
        assert picked == expected

    def test_same_pick_regardless_of_input_order(self) -> None:
        ids_a = [f"p{i}" for i in range(10)]
        ids_b = list(reversed(ids_a))
        assert cap_bag_instances("b0", ids_a, cap=3, seed=1) == cap_bag_instances(
            "b0", ids_b, cap=3, seed=1
        )


class TestParcelCalendarSeries:
    def test_known_input_output_linear_interpolation(self) -> None:
        obs = pd.DataFrame(
            [_obs_row("p0", "2020-01-01", 0.0, -10.0), _obs_row("p0", "2020-01-11", 2.0, -10.0)]
        )
        series = parcel_calendar_series(
            obs, date(2020, 1, 1), date(2020, 1, 11), feature_cols=_TINY_FEATURE_COLS
        )
        assert series.shape == (11, 2)  # daily grid, 11 days inclusive
        np.testing.assert_allclose(series[:, 0], np.linspace(0.0, 2.0, 11))

    def test_edge_constant_extrapolation(self) -> None:
        obs = pd.DataFrame([_obs_row("p0", "2020-01-05", 5.0, -10.0)])
        series = parcel_calendar_series(
            obs, date(2020, 1, 1), date(2020, 1, 11), feature_cols=_TINY_FEATURE_COLS
        )
        assert np.all(series[:, 0] == 5.0)

    def test_raises_on_no_in_window_observation(self) -> None:
        obs = pd.DataFrame([_obs_row("p0", "2019-01-01", 1.0, -10.0)])
        with pytest.raises(MissingDataError, match="no_observations_in_window"):
            parcel_calendar_series(
                obs, date(2020, 1, 1), date(2020, 1, 11), feature_cols=_TINY_FEATURE_COLS
            )


class TestBagInstanceSeries:
    def test_caps_and_stacks_per_instance(self) -> None:
        bags = pd.DataFrame(
            [
                {
                    "bag_id": "b0",
                    "parcel_ids": ["p0", "p1", "p2"],
                    "date_start": date(2020, 1, 1),
                    "date_end": date(2020, 1, 6),
                    "district": "D",
                    "season": 2020,
                }
            ]
        ).set_index("bag_id")
        obs = pd.DataFrame(
            [
                _obs_row(f"p{i}", d, ndvi, -10.0)
                for i, ndvi in enumerate([0.1, 0.5, 0.9])
                for d in ("2020-01-01", "2020-01-06")
            ]
        )
        result = bag_instance_series(bags, obs, cap=2, seed=42, feature_cols=_TINY_FEATURE_COLS)
        arr = result["b0"]
        assert arr.shape[0] == 2  # capped to 2 of 3 parcels
        assert arr.shape[1] == 6  # daily grid, 6 days inclusive
        assert arr.shape[2] == 2  # 2 feature cols


class TestBenchmarkB6:
    def test_forward_pass_shapes(self) -> None:
        model = BenchmarkB6(in_channels=2, d_model=8, depth=2, heads=2, ffn_mult=2, max_len=16)
        x = torch.randn(3, 4, 10, 2)  # [B=3, I=4, T=10, features=2]
        out = model(x)
        assert out.bag_logit.shape == (3,)
        assert out.instance_logits.shape == (3, 4)
        assert out.recon.shape == (3, 4, 10, 2)

    def test_hard_label_broadcast_mean_pool_not_weighted(self) -> None:
        """Bag logit must be the plain mean of instance logits -- no MIL/gating.
        Falsifiability: replacing .mean() with any weighted pool breaks this."""
        model = BenchmarkB6(in_channels=2, d_model=8, depth=1, heads=2, ffn_mult=2, max_len=16)
        model.eval()
        x = torch.randn(2, 5, 6, 2)
        with torch.no_grad():
            out = model(x)
        np.testing.assert_allclose(
            out.bag_logit.numpy(), out.instance_logits.mean(dim=1).numpy(), atol=1e-6
        )

    def test_default_param_count_within_15pct_of_pact_target(self) -> None:
        """The module-spec-required test: B6 within +/-15% of PACT's ~7.5M target."""
        model = BenchmarkB6()  # default hyperparameters (configs/model/b6_benchmark.yaml)
        n_params = sum(p.numel() for p in model.parameters())
        pact_target = 7_500_000
        assert 0.85 * pact_target <= n_params <= 1.15 * pact_target, n_params

    def test_multiscale_attention_respects_window_radius(self) -> None:
        """A token cannot attend beyond its window's radius (masking correctness)."""
        from pact.models.benchmark_b6 import _window_mask

        mask = _window_mask(seq_len=10, radius=2, device=torch.device("cpu"))
        assert mask[0, 3].item() is True  # distance 3 > radius 2 -- blocked
        assert mask[0, 2].item() is False  # distance 2 == radius 2 -- allowed
