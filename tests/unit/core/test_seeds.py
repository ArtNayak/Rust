"""Tests for pact.core.seeds — set_all_seeds, seed_worker (T-004)."""

import numpy as np
import torch

from pact.core.seeds import seed_worker, set_all_seeds


def test_set_all_seeds_numpy_determinism() -> None:
    """Two runs, same seed, byte-identical NumPy draw (T-004 DoD)."""
    set_all_seeds(42)
    a = np.random.rand(5)
    set_all_seeds(42)
    b = np.random.rand(5)
    assert np.array_equal(a, b)


def test_set_all_seeds_torch_determinism() -> None:
    """Two runs, same seed, byte-identical Torch draw (T-004 DoD)."""
    set_all_seeds(42)
    a = torch.rand(5)
    set_all_seeds(42)
    b = torch.rand(5)
    assert torch.equal(a, b)


def test_set_all_seeds_different_seeds_diverge() -> None:
    """Regression guard: different seeds must not coincidentally match."""
    set_all_seeds(1)
    a = np.random.rand(5)
    set_all_seeds(2)
    b = np.random.rand(5)
    assert not np.array_equal(a, b)


def test_seed_worker_deterministic_given_same_torch_seed() -> None:
    """Same set_all_seeds + seed_worker(0) twice → identical downstream draw.

    Regression guard: fails if seed_worker is a no-op (worker_id ignored,
    or torch.initial_seed() not actually consulted).
    """
    set_all_seeds(42)
    seed_worker(0)
    a = np.random.rand(3)

    set_all_seeds(42)
    seed_worker(0)
    b = np.random.rand(3)

    assert np.array_equal(a, b)


def test_seed_worker_depends_on_current_torch_seed() -> None:
    """seed_worker's reseed must track torch.initial_seed(), not a constant.

    Regression guard: a seed_worker that ignores torch.initial_seed() (e.g.
    hardcodes worker_seed) would pass test_seed_worker_deterministic_given_
    same_torch_seed trivially, since it compares a broken constant against
    itself. This test fails on that bug because two different global seeds
    must feed seed_worker two different values.
    """
    set_all_seeds(1)
    seed_worker(0)
    a = np.random.rand(3)

    set_all_seeds(2)
    seed_worker(0)
    b = np.random.rand(3)

    assert not np.array_equal(a, b)
