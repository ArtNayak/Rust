"""Hydra config composition and content hashing — M01, ADR-0022.

`load_config` composes `configs/config.yaml` and its declared groups into a
single config, anchored on this file's location rather than the process's
working directory (Hydra's cwd-relative behaviour is an explicit footgun —
ADR-0022's consequence). `config_hash` gives every run a stable identifier
for the provenance record (ADR-0023), independent of key order.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml
from hydra import compose, initialize_config_dir
from omegaconf import DictConfig, OmegaConf

# src/pact/core/config.py -> core -> pact -> src -> repo root -> configs/
_CONFIG_DIR = Path(__file__).resolve().parents[3] / "configs"


def load_config(overrides: list[str] | None = None) -> DictConfig:
    """Compose the Hydra config tree rooted at `configs/config.yaml`.

    Args:
        overrides: Hydra dotlist overrides, e.g. `["model=b6_benchmark", "seed=7"]`.

    Returns:
        The fully composed config.
    """
    with initialize_config_dir(config_dir=str(_CONFIG_DIR), version_base=None):
        return compose(config_name="config", overrides=overrides or [])


def config_hash(cfg: DictConfig) -> str:
    """Stable 12-character hash of a config, independent of key order.

    Serializes `cfg` to a canonical (key-sorted) YAML string and hashes it,
    so two configs with identical content composed in a different order —
    or with overrides applied in a different sequence — hash identically.

    Args:
        cfg: A composed (or partial) Hydra config. Every interpolation must
            be resolvable; an unresolved mandatory (`???`) value raises,
            since hashing an incomplete config would be meaningless.

    Returns:
        12-character lowercase hex prefix of the SHA-256 digest.
    """
    container = OmegaConf.to_container(cfg, resolve=True)
    canonical = yaml.safe_dump(container, sort_keys=True, default_flow_style=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
