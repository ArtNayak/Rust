"""Content hashing and run provenance — M01, ADR-0023.

`hash_file`/`hash_dataset` give every stage and every run a deterministic,
order-independent fingerprint of the data it touched. `provenance_record`
assembles the five identifiers C-11's `RunResult.provenance` requires — the
answer to "where did this number come from?" (ADR-0023).
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from omegaconf import DictConfig

from pact.core.config import config_hash
from pact.core.paths import get_paths

# src/pact/core/manifest.py -> core -> pact -> src -> repo root
_REPO_ROOT = Path(__file__).resolve().parents[3]


def hash_file(p: Path) -> str:
    """SHA-256 hex digest of a file's contents, streamed.

    Args:
        p: Path to an existing, readable file.

    Returns:
        64-character lowercase hex digest.
    """
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_dataset(paths: list[Path]) -> str:
    """Order-independent content hash of a set of files.

    Args:
        paths: Files to hash. The result does not depend on list order —
            each file's `path:content_hash` pair is computed independently,
            then the pairs are sorted before the final digest.

    Returns:
        12-character lowercase hex prefix of the combined SHA-256 digest.
    """
    per_file = sorted(f"{p.as_posix()}:{hash_file(p)}" for p in paths)
    combined = hashlib.sha256("\n".join(per_file).encode("utf-8"))
    return combined.hexdigest()[:12]


def git_commit() -> str:
    """Short hash of the current git commit.

    Returns:
        7-character short commit hash, or `"unknown"` if not inside a git
        repository or there is no commit yet (not a data-integrity failure,
        so this does not raise).
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def provenance_record(cfg: DictConfig) -> dict[str, str | int]:
    """Assemble a run's provenance record (C-11 `RunResult.provenance`, ADR-0023).

    Args:
        cfg: A composed config. `cfg.seed` must be set.

    Returns:
        Dict with exactly the five fields C-11 requires: `config_hash`
        (this config), `data_hash` (order-independent hash of every file
        currently in the feature store — the data a run trains on),
        `git_commit`, `seed` (`cfg.seed`), `env_hash` (hash of `uv.lock`,
        the fully-pinned dependency graph, ADR-0001).
    """
    featurestore = get_paths(cfg).featurestore
    data_files: list[Path] = []
    if featurestore.exists():
        data_files = sorted(p for p in featurestore.rglob("*") if p.is_file())
    return {
        "config_hash": config_hash(cfg),
        "data_hash": hash_dataset(data_files),
        "git_commit": git_commit(),
        "seed": int(cfg.seed),
        "env_hash": hash_file(_REPO_ROOT / "uv.lock")[:12],
    }
