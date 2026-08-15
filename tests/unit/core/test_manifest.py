"""Tests for pact.core.manifest — hashing, git_commit, provenance_record (T-006)."""

import re
from pathlib import Path

from omegaconf import OmegaConf

from pact.core.manifest import git_commit, hash_dataset, hash_file, provenance_record

_SHORT_HASH_RE = re.compile(r"^[0-9a-f]{7,}$")


def test_hash_file_same_content_same_hash(tmp_path: Path) -> None:
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("hello")
    b.write_text("hello")
    assert hash_file(a) == hash_file(b)


def test_hash_file_different_content_different_hash(tmp_path: Path) -> None:
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("hello")
    b.write_text("world")
    assert hash_file(a) != hash_file(b)


def test_hash_dataset_order_independent(tmp_path: Path) -> None:
    """T-006 DoD: dataset hash is order-independent."""
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("hello")
    b.write_text("world")
    assert hash_dataset([a, b]) == hash_dataset([b, a])


def test_hash_dataset_changes_with_content(tmp_path: Path) -> None:
    a = tmp_path / "a.txt"
    a.write_text("v1")
    before = hash_dataset([a])
    a.write_text("v2")
    after = hash_dataset([a])
    assert before != after


def test_hash_dataset_empty_list_does_not_raise() -> None:
    assert isinstance(hash_dataset([]), str)


def test_git_commit_returns_short_hash_or_unknown() -> None:
    result = git_commit()
    assert result == "unknown" or _SHORT_HASH_RE.match(result)


def test_provenance_record_has_exactly_five_fields() -> None:
    """C-11's invariant: provenance is complete, all five fields (T-006 DoD)."""
    cfg = OmegaConf.create({"paths": {"root": "."}, "seed": 42})
    record = provenance_record(cfg)
    assert set(record) == {"config_hash", "data_hash", "git_commit", "seed", "env_hash"}
    assert record["seed"] == 42
    assert all(record[k] for k in record)
