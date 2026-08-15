"""Global seeding for reproducibility — M01, ADR-0023.

`set_all_seeds` seeds every RNG source the pipeline touches (Python, NumPy,
Torch, CUDA) from a single seed, so two runs with the same seed produce
byte-identical output on a given stochastic op. `seed_worker` reseeds a
DataLoader worker process, which otherwise forks with duplicated RNG state
(see https://pytorch.org/docs/stable/notes/randomness.html#dataloader).
"""

from __future__ import annotations

import random

import numpy as np
import torch


def set_all_seeds(seed: int, deterministic: bool = True) -> None:
    """Seed Python, NumPy, Torch, and CUDA RNGs from a single seed.

    Args:
        seed: Seed value. Comes from config, never hardcoded (`07-CONVENTIONS.md` §4).
        deterministic: If True, also request deterministic Torch algorithms
            and disable cuDNN's non-deterministic autotuner. Costs some
            throughput; ADR-0023 accepts that trade for reproducibility.
            Uses `warn_only=True`: some cuDNN kernels have no deterministic
            variant, and ADR-0023 says that case is recorded (via warning),
            not silently ignored and not a hard crash.
    """
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    if deterministic:
        torch.use_deterministic_algorithms(True, warn_only=True)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def seed_worker(worker_id: int) -> None:
    """Reseed NumPy/Python RNGs inside a DataLoader worker process.

    Pass as `DataLoader(..., worker_init_fn=seed_worker)`. Without this,
    worker processes inherit RNG state via fork and can produce correlated
    "random" augmentations across workers.

    Args:
        worker_id: Worker index, supplied by DataLoader.
    """
    worker_seed = torch.initial_seed() % 2**32
    np.random.seed(worker_seed)
    random.seed(worker_seed)
