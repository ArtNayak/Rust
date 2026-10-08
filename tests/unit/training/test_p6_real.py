"""Tests for the real-data Phase 6 helpers: `bag_embedder` and `translation_report`."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import torch
from omegaconf import DictConfig, OmegaConf

from pact.datasets.bagset import BagSample
from pact.datasets.collate import collate_bags
from pact.datasets.tokenize import TokenSequence
from pact.featurestore.schema import OPT_FEATURES
from pact.models.pact.model import PACT, PretrainOutput
from pact.training.finetune import bag_embedder
from pact.training.pretrain import translation_report

_ROOT = Path(__file__).resolve().parents[3]
_NDVI = OPT_FEATURES.index("ndvi")


def _cfg() -> DictConfig:
    c = OmegaConf.load(_ROOT / "configs" / "config.yaml")
    assert isinstance(c, DictConfig)
    return c


def _model() -> PACT:
    m = OmegaConf.to_container(OmegaConf.load(_ROOT / "configs" / "model" / "pact.yaml"))
    assert isinstance(m, dict)
    m.update({"d_model": 48, "n_cross": 2, "n_intra": 1, "mil_attn_dim": 16})
    torch.manual_seed(0)
    return PACT(OmegaConf.create(m))


def _seq(seed: int, n: int = 8) -> TokenSequence:
    g = torch.Generator().manual_seed(seed)
    mods = torch.tensor([i % 2 for i in range(n)])  # alternating SAR / optical, tau 10 GDD apart
    return TokenSequence(
        torch.randn(n, 28, generator=g), mods, torch.arange(n, dtype=torch.float32) * 10.0,
        torch.zeros(n, dtype=torch.int64), torch.ones(n, dtype=torch.bool), f"p{seed}",
    )  # fmt: skip


class _Stub(torch.nn.Module):
    """A 'model' whose translation output is whatever `mode` says, to test the metric itself."""

    def __init__(self, mode: str) -> None:
        super().__init__()
        self.mode = mode

    def pretrain_forward(self, features, modality, tau, quality, token_mask, hidden):  # noqa: ANN001
        pred = features.clone() if self.mode == "perfect" else torch.randn_like(features)
        pred = torch.where(
            hidden, torch.full_like(pred, 7.0), pred
        )  # garbage on cells flagged missing
        z = torch.zeros(features.shape[0], 4)
        return PretrainOutput(pred, pred, z, z)


def test_translation_report_perfect_and_noise() -> None:
    seqs = [_seq(i) for i in range(40)]
    good = translation_report(_Stub("perfect"), seqs, _cfg())
    assert good["r_sar_to_opt"] > 0.99 and good["r_opt_to_sar"] > 0.99 and good["r_ndvi"] > 0.99
    assert good["n_pairs_sar_to_opt"] > 0 and good["n_pairs_opt_to_sar"] > 0
    torch.manual_seed(0)
    bad = translation_report(_Stub("noise"), seqs, _cfg())
    assert abs(bad["r_sar_to_opt"]) < 0.2 and abs(bad["r_ndvi"]) < 0.3


def test_translation_report_excludes_missing_target_cells() -> None:
    seqs = [_seq(i) for i in range(40)]
    for k, s in enumerate(seqs):
        opt = torch.nonzero(s.modality == 1).flatten()
        s.features[opt[::2], _NDVI] = float("nan")  # NDVI missing on half the optical tokens
        if k == 0:
            s.features[opt, _NDVI + 1] = float("nan")
    rep = translation_report(_Stub("perfect"), seqs, _cfg())
    # missing cells are flagged to the model (which answers 7.0 there) and must NOT be scored:
    assert rep["r_ndvi"] > 0.99 and rep["r_sar_to_opt"] > 0.99


def test_translation_report_with_no_pairs_is_nan() -> None:
    sar_only = [
        TokenSequence(
            torch.randn(5, 28),
            torch.zeros(5, dtype=torch.int64),
            torch.arange(5.0) * 10,
            torch.zeros(5, dtype=torch.int64),
            torch.ones(5, dtype=torch.bool),
            "p",
        )  # fmt: skip
        for _ in range(4)
    ]
    rep = translation_report(_Stub("perfect"), sar_only, _cfg())
    assert np.isnan(rep["r_sar_to_opt"]) and np.isnan(rep["r_opt_to_sar"])


def test_translation_report_runs_on_the_real_model_and_leaves_it_untouched() -> None:
    model = _model()
    before = {k: v.clone() for k, v in model.state_dict().items()}
    rep = translation_report(model, [_seq(i) for i in range(6)], _cfg())
    assert set(rep) >= {"r_sar_to_opt", "r_opt_to_sar", "r_ndvi"}
    assert all(torch.equal(v, before[k]) for k, v in model.state_dict().items())
    assert not model.training


def test_bag_embedder_is_the_mean_instance_embedding_and_frozen() -> None:
    model = _model()
    bag = BagSample([_seq(i) for i in range(3)], 4, "b", ["a", "b", "c"], {})
    embed = bag_embedder(model, "cpu")
    z = embed(bag)
    assert z.shape == (48,) and np.isfinite(z).all()
    batch = collate_bags([bag])
    with torch.no_grad():
        inst = model.eval()(batch).embeddings["instance"][0]
    assert np.allclose(z, inst.mean(0).numpy(), atol=1e-5)
    assert np.array_equal(z, embed(bag))  # deterministic (eval mode, no dropout)
    assert all(p.grad is None for p in model.parameters())  # no gradient ever reached the encoder
    two = BagSample([_seq(i) for i in range(2)], 4, "b2", ["a", "b"], {})
    assert not np.allclose(embed(two), z)


@pytest.mark.parametrize("n_inst", [1, 5])
def test_bag_embedder_ignores_padding_instances(n_inst: int) -> None:
    model = _model()
    bag = BagSample([_seq(i) for i in range(n_inst)], 0, "b", [str(i) for i in range(n_inst)], {})
    padded = collate_bags(
        [bag, BagSample([_seq(9 + i) for i in range(6)], 0, "o", list("abcdef"), {})]
    )
    with torch.no_grad():
        out = model.eval()(padded).embeddings["instance"][0][padded.instance_mask[0]].mean(0)
    assert np.allclose(bag_embedder(model)(bag), out.numpy(), atol=1e-4)
