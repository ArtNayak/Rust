"""Tests for the B6 benchmark (`models.benchmark_b6`) — M13, T-068."""

from __future__ import annotations

import hashlib
from datetime import date

import numpy as np
import pandas as pd
import pytest
import torch
from omegaconf import OmegaConf

from pact.core.exceptions import MissingDataError, PactError
from pact.models.benchmark_b6 import (
    BenchmarkB6,
    _apply_b6_jitter,
    _sample_b6_params,
    _train_b6,
    bag_instance_series,
    cap_bag_instances,
    evaluate_b6,
    fit_b6,
    parcel_calendar_series,
    predict_b6,
    stack_b6_batch,
)
from pact.splits.regimes import Fold

_TINY_FEATURE_COLS = ("ndvi", "gamma0_vv_db")

_CFG = OmegaConf.create(
    {
        "seed": 42,
        "datasets": {"max_instances_per_bag": 64},
        "model": {
            "b6_benchmark": {
                "d_model": 8,
                "depth": 1,
                "heads": 2,
                "ffn_mult": 2,
                "dropout": 0.0,
                "window_radii_days": [1, 3, 7],
                "grid_step_days": 1,
                "n_trials": 2,
                "search_space": {
                    "lr": [0.01, 0.05],
                    "weight_decay": [0.00001, 0.0001],
                    "epochs": [1, 2],
                },
            }
        },
    }
)
_TINY_ARCH_KWARGS = {
    "d_model": 8,
    "depth": 1,
    "heads": 2,
    "ffn_mult": 2,
    "dropout": 0.0,
    "window_radii": (1, 3, 7),
}


def _fold(
    train_ids: list[str],
    test_ids: list[str],
    val_ids: list[str] | None = None,
    fold_id: int = 0,
) -> Fold:
    return Fold(
        regime="r2_spatial",
        fold_id=fold_id,
        seed=42,
        train_bag_ids=train_ids,
        val_bag_ids=val_ids if val_ids is not None else [],
        test_bag_ids=test_ids,
        train_districts=["D"],
        test_districts=["D"],
        train_seasons=[2020],
        test_seasons=[2020],
        train_parcel_ids=[],
        group_assignment={},
        created_at="2026-01-01T00:00:00Z",
        config_hash="x",
        data_hash="x",
    )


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

    def test_no_mask_matches_original_unmasked_behaviour(self) -> None:
        """`instance_mask=None` (the default) must reproduce the pre-T-069-batching
        forward exactly -- a plain mean over every instance, no masking applied."""
        model = BenchmarkB6(in_channels=2, d_model=8, depth=1, heads=2, ffn_mult=2, max_len=16)
        model.eval()
        x = torch.randn(2, 5, 6, 2)
        with torch.no_grad():
            out_no_mask = model(x)
            out_all_true = model(x, instance_mask=torch.ones(2, 5, dtype=torch.bool))
        torch.testing.assert_close(out_no_mask.bag_logit, out_all_true.bag_logit)

    def test_masked_instance_mean_equals_unpadded_solo_forward(self) -> None:
        """T-069 batching correctness (analogue of T-060's
        `test_masked_reductions_equal_unpadded`): a bag's own `bag_logit`, computed
        inside a padded multi-bag batch via `instance_mask`, must exactly equal the
        `bag_logit` from running that bag alone with its real (smaller) instance
        count and no padding at all. If padding leaked into the instance-mean
        reduction, these would differ -- proven by the paired falsifiability check
        below, not just asserted."""
        model = BenchmarkB6(in_channels=2, d_model=8, depth=1, heads=2, ffn_mult=2, max_len=16)
        model.eval()
        torch.manual_seed(0)
        x_a = torch.randn(3, 6, 2)  # bag A: 3 real instances
        x_b = torch.randn(5, 6, 2)  # bag B: 5 real instances (ragged vs A)
        i_max = 5
        x_a_padded = torch.zeros(i_max, 6, 2)
        x_a_padded[:3] = x_a
        batch = torch.stack([x_a_padded, x_b])  # [2, 5, 6, 2]
        mask = torch.tensor([[True, True, True, False, False], [True] * 5])
        with torch.no_grad():
            out_batched = model(batch, instance_mask=mask)
            out_a_alone = model(x_a.unsqueeze(0))
            out_b_alone = model(x_b.unsqueeze(0))
        torch.testing.assert_close(out_batched.bag_logit[0], out_a_alone.bag_logit[0])
        torch.testing.assert_close(out_batched.bag_logit[1], out_b_alone.bag_logit[0])

    def test_padding_contamination_falsifiability(self) -> None:
        """Falsifiability pair for the test above: an UNMASKED mean over the same
        padded batch (i.e. what you'd get if the mask were silently ignored) must
        NOT equal the correct unpadded value -- proving the previous test would
        actually catch a masking regression, not just pass vacuously."""
        model = BenchmarkB6(in_channels=2, d_model=8, depth=1, heads=2, ffn_mult=2, max_len=16)
        model.eval()
        torch.manual_seed(0)
        x_a = torch.randn(3, 6, 2)
        i_max = 5
        x_a_padded = torch.zeros(i_max, 6, 2)
        x_a_padded[:3] = x_a
        with torch.no_grad():
            out_padded_unmasked = model(x_a_padded.unsqueeze(0))  # no mask -- the bug this guards
            out_a_alone = model(x_a.unsqueeze(0))
        assert not torch.allclose(out_padded_unmasked.bag_logit, out_a_alone.bag_logit)


def _b6_bags(labels: list[bool]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "bag_id": f"b{i}",
                "parcel_ids": [f"p{i}"],
                "date_start": date(2020, 1, 1),
                "date_end": date(2020, 1, 6),
                "district": "D",
                "season": 2020,
                "state": "S",
                "label_binary": label,
            }
            for i, label in enumerate(labels)
        ]
    ).set_index("bag_id")


# Perfectly separable: label True bags have low ndvi, label False bags high.
_B6_LABELS = [True, False, True, False, True, False, True, False]
_B6_BAGS = _b6_bags(_B6_LABELS)
_B6_OBS = pd.DataFrame(
    [
        _obs_row(f"p{i}", d, ndvi, -10.0)
        for i, (label, ndvi) in enumerate(zip(_B6_LABELS, [0.1, 0.9] * 4, strict=True))
        for d in ("2020-01-01", "2020-01-06")
    ]
)


class TestStackB6Batch:
    def test_uniform_i_no_padding(self) -> None:
        series = {"a": np.zeros((4, 3, 2)), "b": np.ones((4, 3, 2))}
        x, mask = stack_b6_batch(["a", "b"], series)
        assert x.shape == (2, 4, 3, 2)
        assert mask.shape == (2, 4)
        assert mask.all()  # nothing padded -- both bags already at I_max

    def test_ragged_i_pads_and_masks_correctly(self) -> None:
        series = {"a": np.full((2, 3, 2), 7.0), "b": np.full((5, 3, 2), 9.0)}
        x, mask = stack_b6_batch(["a", "b"], series)
        assert x.shape == (2, 5, 3, 2)  # padded to I_max=5
        np.testing.assert_array_equal(mask, [[True, True, False, False, False], [True] * 5])
        np.testing.assert_array_equal(x[0, :2], 7.0)
        np.testing.assert_array_equal(x[0, 2:], 0.0)  # zero-padded, not fabricated
        np.testing.assert_array_equal(x[1], 9.0)

    def test_raises_on_ragged_t(self) -> None:
        series = {"a": np.zeros((3, 3, 2)), "b": np.zeros((3, 4, 2))}  # T=3 vs T=4
        with pytest.raises(PactError, match="ragged_bag_windows"):
            stack_b6_batch(["a", "b"], series)


class TestSampleB6Params:
    def test_epochs_is_int_lr_and_weight_decay_are_log_uniform(self) -> None:
        import optuna

        search_space = {"lr": (1e-4, 1e-2), "weight_decay": (1e-6, 1e-2), "epochs": (2, 5)}
        study = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=0))
        trial = study.ask()
        params = _sample_b6_params(trial, search_space)
        assert isinstance(params["epochs"], int)
        assert 2 <= params["epochs"] <= 5
        assert 1e-4 <= params["lr"] <= 1e-2
        assert 1e-6 <= params["weight_decay"] <= 1e-2


class TestTrainB6:
    def test_raises_on_degenerate_train_labels(self) -> None:
        with pytest.raises(PactError, match="degenerate_train_labels"):
            _train_b6(
                _B6_BAGS,
                _B6_OBS,
                ["b1", "b3"],
                _TINY_ARCH_KWARGS,
                cap=64,
                cap_seed=1,
                init_seed=1,
                lr=0.01,
                weight_decay=0.0,
                epochs=1,
                feature_cols=_TINY_FEATURE_COLS,
            )

    def test_raises_on_ragged_bag_windows(self) -> None:
        """T-069 batching regression guard: before batching, bags with differing
        calendar-window lengths (different `date_end - date_start`) trained fine
        (each got its own independent forward call); after batching them into one
        `[N, I, T, d]` tensor, differing `T` cannot be stacked and must raise loudly
        (`stack_b6_batch`'s `ragged_bag_windows`), never silently truncated/padded
        along the time axis."""
        short_window_bags = _b6_bags([True, False])
        short_window_bags.loc["b1", "date_end"] = date(2020, 1, 4)  # 3 fewer days than b0
        with pytest.raises(PactError, match="ragged_bag_windows"):
            _train_b6(
                short_window_bags,
                _B6_OBS,
                ["b0", "b1"],
                _TINY_ARCH_KWARGS,
                cap=64,
                cap_seed=1,
                init_seed=1,
                lr=0.01,
                weight_decay=0.0,
                epochs=1,
                feature_cols=_TINY_FEATURE_COLS,
            )

    def test_same_seed_same_data_is_deterministic(self) -> None:
        """WORKFLOW's determinism requirement: identical `init_seed` -> byte-identical
        trained weights. Compares raw parameters (not downstream predictions/logits,
        which a tiny separable fixture can converge to the same answer from any init
        and would not actually discriminate whether seeding did anything)."""
        kwargs = dict(
            bags=_B6_BAGS,
            obs=_B6_OBS,
            bag_ids=["b0", "b1", "b2", "b3"],
            arch_kwargs=_TINY_ARCH_KWARGS,
            cap=64,
            cap_seed=1,
            init_seed=7,
            lr=0.02,
            weight_decay=0.0,
            epochs=2,
            feature_cols=_TINY_FEATURE_COLS,
        )
        m1 = _train_b6(**kwargs)
        m2 = _train_b6(**kwargs)
        for (n1, p1), (n2, p2) in zip(
            m1.state_dict().items(), m2.state_dict().items(), strict=True
        ):
            assert n1 == n2
            torch.testing.assert_close(p1, p2, rtol=0, atol=0)

    def test_precomputed_series_matches_fresh_computation(self) -> None:
        """T-069 caching correctness: passing a precomputed `series` (even one
        covering a superset of bags, as `evaluate_b6` does -- train+val+test
        together) must train a bit-identical model to letting `_train_b6`
        compute it fresh internally. Proves the cache is a pure pass-through,
        not a source of divergence."""
        kwargs = dict(
            bags=_B6_BAGS,
            obs=_B6_OBS,
            bag_ids=["b0", "b1", "b2", "b3"],
            arch_kwargs=_TINY_ARCH_KWARGS,
            cap=64,
            cap_seed=1,
            init_seed=7,
            lr=0.02,
            weight_decay=0.0,
            epochs=2,
            feature_cols=_TINY_FEATURE_COLS,
        )
        m_fresh = _train_b6(**kwargs)
        superset_series = bag_instance_series(
            _B6_BAGS, _B6_OBS, cap=64, seed=1, feature_cols=_TINY_FEATURE_COLS
        )
        m_cached = _train_b6(**kwargs, series=superset_series)
        for (n1, p1), (n2, p2) in zip(
            m_fresh.state_dict().items(), m_cached.state_dict().items(), strict=True
        ):
            assert n1 == n2
            torch.testing.assert_close(p1, p2, rtol=0, atol=0)


class TestB6RadiometricJitter:
    """T-124: B6's radiometric-jitter equivalent (ADR-0019's real Table 10 finding)."""

    _KWARGS = dict(
        bags=_B6_BAGS,
        obs=_B6_OBS,
        bag_ids=["b0", "b1", "b2", "b3"],
        arch_kwargs=_TINY_ARCH_KWARGS,
        cap=64,
        cap_seed=1,
        init_seed=7,
        lr=0.02,
        weight_decay=0.0,
        epochs=3,
        feature_cols=_TINY_FEATURE_COLS,
    )

    def test_zero_sigma_is_exact_no_op(self) -> None:
        """Both sigmas defaulting to 0.0 must reproduce the pre-T-124 behaviour
        bit-for-bit -- every caller that predates this change is unaffected."""
        m_default = _train_b6(**self._KWARGS)
        m_explicit_zero = _train_b6(**self._KWARGS, jitter_sigma_db=0.0, jitter_sigma_refl=0.0)
        for (n1, p1), (n2, p2) in zip(
            m_default.state_dict().items(), m_explicit_zero.state_dict().items(), strict=True
        ):
            assert n1 == n2
            torch.testing.assert_close(p1, p2, rtol=0, atol=0)

    def test_nonzero_sigma_changes_trained_weights(self) -> None:
        """Proves jitter is actually wired into the forward pass, not a dead
        parameter -- a non-zero sigma must produce different trained weights
        than sigma=0.0 on the identical data/seed."""
        m_plain = _train_b6(**self._KWARGS)
        m_jittered = _train_b6(**self._KWARGS, jitter_sigma_db=2.0, jitter_sigma_refl=0.1)
        diffs = [
            not torch.equal(p1, p2)
            for p1, p2 in zip(
                m_plain.state_dict().values(), m_jittered.state_dict().values(), strict=True
            )
        ]
        assert any(diffs), "jitter had no effect on any trained weight"

    def test_reproducible_given_same_jitter_seed(self) -> None:
        """Same `jitter_seed` -> byte-identical trained weights, same determinism
        standard as `test_same_seed_same_data_is_deterministic`."""
        m1 = _train_b6(**self._KWARGS, jitter_sigma_db=2.0, jitter_sigma_refl=0.1, jitter_seed=99)
        m2 = _train_b6(**self._KWARGS, jitter_sigma_db=2.0, jitter_sigma_refl=0.1, jitter_seed=99)
        for (n1, p1), (n2, p2) in zip(
            m1.state_dict().items(), m2.state_dict().items(), strict=True
        ):
            assert n1 == n2
            torch.testing.assert_close(p1, p2, rtol=0, atol=0)

    def test_met_columns_untouched_by_jitter(self) -> None:
        """Real hit this guards against: a column-index bug that jitters
        MET_FEATURES (a derived reanalysis product, not a raw sensor channel
        -- ADR-0019's own "radiometric jitter does not apply to it" finding).
        Constructs a tiny 3-column case (ndvi=OPT, gamma0_vv_db=SAR,
        t_mean_c=MET) and diffs `_apply_b6_jitter`'s output directly against
        the input for the MET slice only."""
        feature_cols = ("ndvi", "gamma0_vv_db", "t_mean_c")
        x = torch.zeros(1, 1, 1, len(feature_cols))
        rng = np.random.default_rng(0)
        out = _apply_b6_jitter(x, feature_cols, sigma_db=5.0, sigma_refl=5.0, rng=rng)
        met_idx = feature_cols.index("t_mean_c")
        torch.testing.assert_close(out[..., met_idx], x[..., met_idx], rtol=0, atol=0)
        # sanity: the other two columns *did* change, so this isn't vacuously
        # passing because jitter did nothing at all.
        assert not torch.equal(out[..., 0], x[..., 0])
        assert not torch.equal(out[..., 1], x[..., 1])

    def test_sar_opt_metadata_columns_untouched_by_jitter(self) -> None:
        """Real bug, caught while scoping T-092's SC4: an earlier version of
        `_jitter_column_indices` matched the *whole* SAR_FEATURES/OPT_FEATURES
        lists, which includes non-radiometric metadata/geometry columns
        (orbit id, pass-direction flag, incidence angle, quality fraction).
        Jittering e.g. `relative_orbit` with Gaussian "calibration noise" is
        physically meaningless. Only the genuinely radiometric columns
        (gamma0, reflectance/index values) should ever change.
        """
        feature_cols = (
            "gamma0_vv_db",  # SAR radiometric -- should jitter
            "relative_orbit",  # SAR metadata -- must not jitter
            "pass_direction_code",  # SAR metadata -- must not jitter
            "ndvi",  # OPT radiometric -- should jitter
            "valid_pixel_frac",  # OPT metadata -- must not jitter
        )
        x = torch.zeros(1, 1, 1, len(feature_cols))
        rng = np.random.default_rng(0)
        out = _apply_b6_jitter(x, feature_cols, sigma_db=5.0, sigma_refl=5.0, rng=rng)
        for name in ("relative_orbit", "pass_direction_code", "valid_pixel_frac"):
            idx = feature_cols.index(name)
            torch.testing.assert_close(out[..., idx], x[..., idx], rtol=0, atol=0, msg=name)
        for name in ("gamma0_vv_db", "ndvi"):
            idx = feature_cols.index(name)
            assert not torch.equal(out[..., idx], x[..., idx]), name

    @pytest.mark.skipif(not torch.cuda.is_available(), reason="needs a CUDA device")
    def test_jitter_works_on_cuda(self) -> None:
        """Real bug, caught live (T-124): `radiometric_jitter`'s noise tensor
        is always CPU (built via `torch.from_numpy`); a bare assignment into
        a CUDA tensor raised "Expected all tensors to be on the same device"
        the first time this ran during the real jitter-equipped T-069
        rerun. Skipped (not xfail) where no CUDA device exists, same as this
        project's other hardware-conditional checks -- it must actually run
        wherever a GPU is available, not just assert the code "looks right".
        """
        feature_cols = ("ndvi", "gamma0_vv_db", "t_mean_c")
        x = torch.zeros(1, 1, 1, len(feature_cols), device="cuda")
        rng = np.random.default_rng(0)
        out = _apply_b6_jitter(x, feature_cols, sigma_db=1.0, sigma_refl=1.0, rng=rng)
        assert out.device == x.device


class TestPredictB6:
    def test_returns_int_0_1_indexed_by_bag_id(self) -> None:
        model = _train_b6(
            _B6_BAGS,
            _B6_OBS,
            ["b0", "b1", "b2", "b3"],
            _TINY_ARCH_KWARGS,
            cap=64,
            cap_seed=1,
            init_seed=7,
            lr=0.02,
            weight_decay=0.0,
            epochs=2,
            feature_cols=_TINY_FEATURE_COLS,
        )
        pred = predict_b6(model, _B6_BAGS.loc[["b4", "b5"]], _B6_OBS, 64, 1, _TINY_FEATURE_COLS)
        assert set(pred.index) == {"b4", "b5"}
        assert set(pred.unique()).issubset({0, 1})


class TestFitB6:
    def test_raises_on_degenerate_train_labels(self) -> None:
        fold = _fold(train_ids=["b1", "b3"], test_ids=["b0"], val_ids=["b2"])  # both False
        with pytest.raises(PactError, match="degenerate_train_labels"):
            fit_b6(_B6_BAGS, _B6_OBS, fold, _CFG, feature_cols=_TINY_FEATURE_COLS)

    def test_raises_on_empty_val_split(self) -> None:
        fold = _fold(train_ids=["b0", "b1", "b2", "b3"], test_ids=["b4"], val_ids=[])
        with pytest.raises(PactError, match="empty_val_split"):
            fit_b6(_B6_BAGS, _B6_OBS, fold, _CFG, feature_cols=_TINY_FEATURE_COLS)

    def test_precomputed_series_matches_fresh_computation(self) -> None:
        """Same equivalence proof as `TestTrainB6`, one level up: `fit_b6`'s search
        + final refit must reach the identical winning params and model whether it
        computes `bag_instance_series` itself or is handed a precomputed one."""
        fold = _fold(
            train_ids=["b0", "b1", "b2", "b3"], test_ids=["b6", "b7"], val_ids=["b4", "b5"]
        )
        fitted_fresh = fit_b6(_B6_BAGS, _B6_OBS, fold, _CFG, feature_cols=_TINY_FEATURE_COLS)
        superset_series = bag_instance_series(
            _B6_BAGS, _B6_OBS, cap=64, seed=42, feature_cols=_TINY_FEATURE_COLS
        )
        fitted_cached = fit_b6(
            _B6_BAGS, _B6_OBS, fold, _CFG, feature_cols=_TINY_FEATURE_COLS, series=superset_series
        )
        assert fitted_fresh.best_params == fitted_cached.best_params
        for (n1, p1), (n2, p2) in zip(
            fitted_fresh.module.state_dict().items(),
            fitted_cached.module.state_dict().items(),
            strict=True,
        ):
            assert n1 == n2
            torch.testing.assert_close(p1, p2, rtol=0, atol=0)


class TestEvaluateB6:
    def test_end_to_end_emits_five_seed_rows_per_fold(self) -> None:
        fold = _fold(
            train_ids=["b0", "b1", "b2", "b3"], test_ids=["b6", "b7"], val_ids=["b4", "b5"]
        )
        results = evaluate_b6(
            _B6_BAGS,
            _B6_OBS,
            [fold],
            _CFG,
            seeds=(1, 2, 3, 4, 5),
            normalize=False,
            feature_cols=_TINY_FEATURE_COLS,
        )
        assert len(results) == 5
        assert {r.seed for r in results} == {1, 2, 3, 4, 5}
        for r in results:
            assert r.model == "b6_benchmark"
            assert set(r.predictions.columns) == {"bag_id", "y_true", "y_pred", "block_id"}
            assert set(r.predictions["bag_id"]) == {"b6", "b7"}

    def test_per_fold_series_does_not_leak_across_folds(self) -> None:
        """T-069 caching safety (the operator's explicit requirement): each fold
        computes its own `bag_instance_series` from its own `fold_obs` (per-fold
        `Normalizer`, T-115), scoped as a fresh local variable per fold iteration --
        there is no persistent, explicitly-keyed cache for a wrong/incomplete key to
        reach into. Proven directly: running two folds together in one `evaluate_b6`
        call must give bit-identical per-fold results to running each fold alone,
        fold A's own bag pool never includes -- if fold A's cached series were
        reused for fold B (a real leakage bug, deliberately introduced and
        confirmed to make this test fail), the missing bags would either
        KeyError or (if present with stale values) diverge from the
        single-fold baseline."""
        fold_a = _fold(train_ids=["b0", "b1"], test_ids=["b4", "b5"], val_ids=["b2", "b3"])
        fold_b = _fold(
            train_ids=["b2", "b3"],
            test_ids=["b6", "b7"],  # not in fold_a's bag pool at all
            val_ids=["b4", "b5"],
            fold_id=1,
        )
        combined = evaluate_b6(
            _B6_BAGS,
            _B6_OBS,
            [fold_a, fold_b],
            _CFG,
            seeds=(1,),
            normalize=False,
            feature_cols=_TINY_FEATURE_COLS,
        )
        alone_a = evaluate_b6(
            _B6_BAGS,
            _B6_OBS,
            [fold_a],
            _CFG,
            seeds=(1,),
            normalize=False,
            feature_cols=_TINY_FEATURE_COLS,
        )
        alone_b = evaluate_b6(
            _B6_BAGS,
            _B6_OBS,
            [fold_b],
            _CFG,
            seeds=(1,),
            normalize=False,
            feature_cols=_TINY_FEATURE_COLS,
        )
        combined_a = next(r for r in combined if r.fold_id == 0)
        combined_b = next(r for r in combined if r.fold_id == 1)
        pd.testing.assert_frame_equal(combined_a.predictions, alone_a[0].predictions)
        pd.testing.assert_frame_equal(combined_b.predictions, alone_b[0].predictions)
