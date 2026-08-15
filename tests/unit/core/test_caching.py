"""Tests for pact.core.caching — stage_is_stale, write_stage_manifest (T-006)."""

import json
from pathlib import Path

from omegaconf import DictConfig, OmegaConf

from pact.core.caching import stage_is_stale, write_stage_manifest


def _cfg(tmp_path: Path, seed: int = 42) -> DictConfig:
    return OmegaConf.create({"paths": {"root": str(tmp_path)}, "seed": seed})


def _input_file(tmp_path: Path, content: str = "v1") -> list[Path]:
    p = tmp_path / "input.txt"
    p.write_text(content)
    return [p]


def test_stage_is_stale_true_when_no_manifest(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    inputs = _input_file(tmp_path)
    assert stage_is_stale("demo_stage", inputs, cfg) is True


def test_stage_is_stale_false_when_nothing_changed(tmp_path: Path) -> None:
    """T-006 DoD: not triggered when nothing changed."""
    cfg = _cfg(tmp_path)
    inputs = _input_file(tmp_path)
    write_stage_manifest("demo_stage", inputs, outputs=[], cfg=cfg)
    assert stage_is_stale("demo_stage", inputs, cfg) is False


def test_stage_is_stale_true_on_input_change(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    inputs = _input_file(tmp_path, "v1")
    write_stage_manifest("demo_stage", inputs, outputs=[], cfg=cfg)
    inputs[0].write_text("v2")
    assert stage_is_stale("demo_stage", inputs, cfg) is True


def test_stage_is_stale_true_on_config_change(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, seed=42)
    inputs = _input_file(tmp_path)
    write_stage_manifest("demo_stage", inputs, outputs=[], cfg=cfg)
    changed_cfg = _cfg(tmp_path, seed=999)
    assert stage_is_stale("demo_stage", inputs, changed_cfg) is True


def test_stage_is_stale_true_on_code_change(tmp_path: Path, monkeypatch) -> None:
    cfg = _cfg(tmp_path)
    inputs = _input_file(tmp_path)
    monkeypatch.setattr("pact.core.caching.git_commit", lambda: "commit-a")
    write_stage_manifest("demo_stage", inputs, outputs=[], cfg=cfg)
    monkeypatch.setattr("pact.core.caching.git_commit", lambda: "commit-b")
    assert stage_is_stale("demo_stage", inputs, cfg) is True


def test_write_stage_manifest_matches_c14_schema(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    inputs = _input_file(tmp_path)
    outputs = [tmp_path / "out.parquet"]
    write_stage_manifest("demo_stage", inputs, outputs, cfg)

    manifest_path = tmp_path / "data" / "demo_stage" / ".manifest.json"
    manifest = json.loads(manifest_path.read_text())
    assert set(manifest) == {
        "stage",
        "input_hash",
        "config_hash",
        "code_version",
        "outputs",
        "created_at",
        "n_records",
        "n_quarantined",
    }
    assert manifest["stage"] == "demo_stage"
    assert manifest["outputs"] == [str(outputs[0])]
