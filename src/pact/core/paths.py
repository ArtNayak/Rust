"""Filesystem paths derived from `cfg.paths.root` — M01, ADR-0022.

Every path is resolved relative to `cfg.paths.root`, never the process's
working directory. Hydra's cwd-relative behaviour is an explicit footgun
(ADR-0022's consequence), and a script's cwd differs from pytest's — so
anchoring on `os.getcwd()` would make `Paths` resolve differently depending
on how it's invoked.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from omegaconf import DictConfig

# src/pact/core/paths.py -> core -> pact -> src -> repo root
_REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Paths:
    """Absolute directories for every data/output location the pipeline uses."""

    raw: Path
    interim: Path
    processed: Path
    featurestore: Path
    quarantine: Path
    outputs: Path
    runs: Path


def get_paths(cfg: DictConfig) -> Paths:
    """Resolve the project's data/output directories from `cfg.paths.root`.

    `cfg.paths.root` is resolved against the repository root if relative
    (e.g. `.`), or used as-is if absolute. Never falls back to
    `os.getcwd()`, so paths resolve identically whether invoked from the
    CLI or from pytest.

    Args:
        cfg: A composed config with a `paths.root` key.

    Returns:
        A `Paths` with every field an absolute `Path`.
    """
    root = Path(cfg.paths.root)
    if not root.is_absolute():
        root = (_REPO_ROOT / root).resolve()
    data = root / "data"
    outputs = root / "outputs"
    return Paths(
        raw=data / "raw",
        interim=data / "interim",
        processed=data / "processed",
        featurestore=data / "featurestore",
        quarantine=data / "quarantine",
        outputs=outputs,
        runs=outputs / "runs",
    )
