"""Unit tests for `pact.training.masking` — T-072 (M14, ADR-0017)."""

from __future__ import annotations

import numpy as np
import torch

from pact.datasets.tokenize import TokenSequence
from pact.training.masking import (
    SPECTRAL_GROUPS,
    compose_masks,
    date_block_mask,
    modality_mask,
    random_token_mask,
    spectral_group_mask,
)

_CODE = {"sar": 0, "opt": 1, "met": 2}


def _seq(mods: list[str], taus: list[float]) -> TokenSequence:
    n = len(mods)
    return TokenSequence(
        features=torch.ones(n, 28),
        modality=torch.tensor([_CODE[m] for m in mods], dtype=torch.int64),
        tau=torch.tensor(taus, dtype=torch.float32),
        quality=torch.zeros(n, dtype=torch.int64),
        available=torch.ones(n, dtype=torch.bool),
        parcel_id="p0",
    )


def _runs(hidden: np.ndarray) -> list[int]:
    out, cur = [], 0
    for h in hidden:
        if h:
            cur += 1
        elif cur:
            out.append(cur)
            cur = 0
    return out + ([cur] if cur else [])


def test_random_token_rate_exact() -> None:
    seq = _seq(["sar"] * 50, list(range(50)))
    m = random_token_mask(seq, np.random.default_rng(0))
    assert m.shape == (50, 28)
    assert m.all(dim=1).sum() == 30 and (m.any(dim=1) == m.all(dim=1)).all()


def test_date_block_rate_and_contiguity() -> None:
    seq = _seq(["sar"] * 40, list(range(40)))
    mean_runs = []
    for s in range(200):
        hidden = date_block_mask(seq, np.random.default_rng(s)).all(dim=1).numpy()
        assert hidden.sum() == 10  # 25% of 40 dates, exactly
        runs = _runs(hidden)
        mean_runs.append(np.mean(runs))
    # Scattered 25% tokens average ~1.33-long runs; blocks of 1-3 average far more.
    assert np.mean(mean_runs) > 1.8


def test_date_block_runs_are_whole_blocks() -> None:
    seq = _seq(["sar"] * 40, list(range(40)))
    for s in range(50):
        hidden = date_block_mask(seq, np.random.default_rng(s), rate=0.225, run_len=(3, 3))
        runs = _runs(hidden.all(dim=1).numpy())
        assert sum(runs) == 9 and all(r % 3 == 0 for r in runs)


def test_date_block_masks_all_modalities_at_a_date() -> None:
    seq = _seq(["sar", "opt", "sar", "opt", "sar", "opt", "sar", "opt"], [1, 1, 2, 2, 3, 3, 4, 4])
    m = date_block_mask(seq, np.random.default_rng(1), rate=0.5)
    hidden = m.all(dim=1)
    assert (hidden[0::2] == hidden[1::2]).all() and hidden.sum() == 4


def test_modality_mask_rate_over_samples() -> None:
    seq = _seq(["sar", "opt", "sar", "opt"], [1, 1, 2, 2])
    rng = np.random.default_rng(0)
    hit = [modality_mask(seq, rng).any().item() for _ in range(4000)]
    assert abs(np.mean(hit) - 0.15) < 0.02


def test_modality_mask_hides_whole_single_modality_only() -> None:
    seq = _seq(["sar", "opt", "sar", "opt", "met"], [1, 1, 2, 2, 2])
    rng = np.random.default_rng(0)
    seen = set()
    for _ in range(300):
        m = modality_mask(seq, rng, rate=1.0)
        hidden = set(seq.modality[m.all(dim=1)].tolist())
        assert len(hidden) == 1 and hidden <= {0, 1}
        assert m.any(dim=1).sum() == m.all(dim=1).sum()  # whole rows only
        seen |= hidden
    assert seen == {0, 1}


def test_modality_mask_noop_without_both_modalities() -> None:
    seq = _seq(["sar", "sar"], [1, 2])
    assert not modality_mask(seq, np.random.default_rng(0), rate=1.0).any()


def test_spectral_group_rate_and_scope() -> None:
    seq = _seq(["opt"] * 50 + ["sar"] * 50, list(range(100)))
    m = spectral_group_mask(seq, np.random.default_rng(0))
    assert m[50:].sum() == 0  # SAR untouched
    touched = m[:50].any(dim=1)
    assert touched.sum() == 10  # 20% of 50 optical tokens
    groups = list(SPECTRAL_GROUPS.values())
    for row in m[:50][touched]:
        cols = set(torch.nonzero(row).flatten().tolist())
        assert any(cols == set(range(g.start, g.stop)) for g in groups)
    assert not m[:, 23:25].any()  # quality pair never masked


def test_spectral_group_no_optical_tokens() -> None:
    assert not spectral_group_mask(
        _seq(["sar"] * 5, list(range(5))), np.random.default_rng(0)
    ).any()


def test_seed_reproducible() -> None:
    seq = _seq(["sar", "opt"] * 20, [t for t in range(20) for _ in (0, 1)])
    for f in (random_token_mask, date_block_mask, spectral_group_mask):
        assert torch.equal(f(seq, np.random.default_rng(7)), f(seq, np.random.default_rng(7)))


def test_compose_is_or_and_does_not_mutate() -> None:
    seq = _seq(["sar"] * 10, list(range(10)))
    a = random_token_mask(seq, np.random.default_rng(0), rate=0.3)
    b = random_token_mask(seq, np.random.default_rng(1), rate=0.3)
    a0 = a.clone()
    c = compose_masks(a, b)
    assert torch.equal(c, a | b) and torch.equal(a, a0)
    assert c.sum() >= max(a.sum(), b.sum())
