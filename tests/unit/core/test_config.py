"""Tests for pact.core.config — load_config, config_hash (T-003)."""

from omegaconf import OmegaConf

from pact.core.config import config_hash, load_config

_GROUPS = ("paths", "region", "data", "features", "model", "training", "split")


def test_load_config_composes_every_group() -> None:
    """config.yaml's defaults pull in all 7 declared config groups (T-003 DoD)."""
    cfg = load_config()
    for group in _GROUPS:
        assert group in cfg, f"missing group: {group}"


def test_load_config_overrides_from_cli() -> None:
    """A dotlist override changes the composed value (T-003 DoD)."""
    cfg = load_config(["seed=999"])
    assert cfg.seed == 999


def test_load_config_default_seed_unaffected_by_other_overrides() -> None:
    """Edge case: an unrelated override leaves the default seed untouched."""
    cfg = load_config(["model=pact"])
    assert cfg.seed == 42


def test_config_hash_stable_under_key_reordering() -> None:
    """Two configs with identical content in different key order hash identically (T-003 DoD)."""
    a = OmegaConf.create({"x": 1, "y": {"b": 2, "a": 3}})
    b = OmegaConf.create({"y": {"a": 3, "b": 2}, "x": 1})
    assert config_hash(a) == config_hash(b)


def test_config_hash_changes_with_content() -> None:
    """Regression guard: the hash must reflect content, not be a constant."""
    a = OmegaConf.create({"x": 1})
    b = OmegaConf.create({"x": 2})
    assert config_hash(a) != config_hash(b)


def test_config_hash_is_12_char_hex() -> None:
    """Matches the M01 API contract: "stable 12-char hash"."""
    h = config_hash(OmegaConf.create({"x": 1}))
    assert len(h) == 12
    assert all(c in "0123456789abcdef" for c in h)
