"""Tests for pact.core.paths — get_paths (T-004)."""

from pathlib import Path

from omegaconf import OmegaConf

from pact.core.paths import get_paths

# tests/unit/core/test_paths.py -> core -> unit -> tests -> repo root
_REPO_ROOT = Path(__file__).resolve().parents[3]


def test_get_paths_all_seven_fields(tmp_path: Path) -> None:
    cfg = OmegaConf.create({"paths": {"root": str(tmp_path)}})
    paths = get_paths(cfg)
    assert paths.raw == tmp_path / "data" / "raw"
    assert paths.interim == tmp_path / "data" / "interim"
    assert paths.processed == tmp_path / "data" / "processed"
    assert paths.featurestore == tmp_path / "data" / "featurestore"
    assert paths.quarantine == tmp_path / "data" / "quarantine"
    assert paths.outputs == tmp_path / "outputs"
    assert paths.runs == tmp_path / "outputs" / "runs"


def test_get_paths_relative_root_anchored_to_repo_root() -> None:
    cfg = OmegaConf.create({"paths": {"root": "."}})
    paths = get_paths(cfg)
    assert paths.raw == _REPO_ROOT / "data" / "raw"


def test_get_paths_identical_from_different_cwd(tmp_path: Path, monkeypatch) -> None:
    cfg = OmegaConf.create({"paths": {"root": "."}})
    before = get_paths(cfg)
    monkeypatch.chdir(tmp_path)
    after = get_paths(cfg)
    assert before == after
