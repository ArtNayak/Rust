"""Stage staleness detection and manifest writing — M01, ADR-0026, contract C-14.

A stage re-runs iff its `input_hash`, `config_hash`, or `code_version`
differs from what's recorded in its last manifest — C-14's invariant. No
manifest yet means the stage has never run, so it is stale.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from omegaconf import DictConfig

from pact.core.config import config_hash
from pact.core.manifest import git_commit, hash_dataset
from pact.core.paths import get_paths


def _manifest_path(stage: str, cfg: DictConfig) -> Path:
    data_root = get_paths(cfg).raw.parent  # data/raw -> data/
    return data_root / stage / ".manifest.json"


def stage_is_stale(stage: str, inputs: list[Path], cfg: DictConfig) -> bool:
    """Whether `stage` must re-run, per C-14's invariant.

    Args:
        stage: Stage name, e.g. `"sar_calibration"`. Doubles as the
            manifest's storage subdirectory (`data/<stage>/.manifest.json`).
        inputs: Files the stage reads, for `input_hash`.
        cfg: The composed config for this run.

    Returns:
        True if the stage has never run, or if `input_hash`, `config_hash`,
        or `code_version` differs from the last recorded manifest.
    """
    manifest_path = _manifest_path(stage, cfg)
    if not manifest_path.exists():
        return True
    manifest = json.loads(manifest_path.read_text())
    return (
        manifest.get("input_hash") != hash_dataset(inputs)
        or manifest.get("config_hash") != config_hash(cfg)
        or manifest.get("code_version") != git_commit()
    )


def write_stage_manifest(
    stage: str, inputs: list[Path], outputs: list[Path], cfg: DictConfig
) -> None:
    """Write `stage`'s manifest (C-14) after a successful run.

    `n_records`/`n_quarantined` are written as `null`, not `0` — this
    generic writer has no visibility into record counts, and a fabricated
    zero would misreport "unknown" as "definitely none quarantined"
    (ADR-0028: never impute silently). The stage that actually knows the
    counts is responsible for updating them.

    Args:
        stage: Stage name — see `stage_is_stale`.
        inputs: Files the stage read, for `input_hash`.
        outputs: Files the stage wrote. Recorded as paths, not hashed.
        cfg: The composed config for this run.
    """
    manifest_path = _manifest_path(stage, cfg)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "stage": stage,
        "input_hash": hash_dataset(inputs),
        "config_hash": config_hash(cfg),
        "code_version": git_commit(),
        "outputs": [str(p) for p in outputs],
        "created_at": datetime.now(UTC).isoformat(),
        "n_records": None,
        "n_quarantined": None,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2))
