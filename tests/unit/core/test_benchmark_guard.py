"""Tests for the `benchmark-locked` guard (2026-10-08 protocol amendment)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from pact.core import manifest
from pact.core.exceptions import PactError
from pact.core.manifest import require_benchmark_locked

_REAL_HASH = "a1b2c3d4e5f6"  # shape of a make_splits hash: 12 hex chars


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def test_real_fold_without_tag_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(manifest, "_tag_exists", lambda *a, **k: False)
    with pytest.raises(PactError) as e:
        require_benchmark_locked(_REAL_HASH)
    assert e.value.reason_code == "benchmark_not_locked"
    assert "benchmark-locked" in str(e.value)


def test_real_fold_with_tag_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(manifest, "_tag_exists", lambda *a, **k: True)
    require_benchmark_locked(_REAL_HASH)


def test_synthetic_fold_passes_without_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(manifest, "_tag_exists", lambda *a, **k: False)
    require_benchmark_locked("synthetic:unit-test")


def test_tag_lookup_against_real_git(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / "f.txt").write_text("x")
    _git(tmp_path, "add", "f.txt")
    _git(tmp_path, "commit", "-q", "-m", "c")
    assert manifest._tag_exists(tmp_path) is False
    _git(tmp_path, "tag", "benchmark-locked-not-yet")  # a lookalike must not count
    assert manifest._tag_exists(tmp_path) is False
    _git(tmp_path, "tag", "benchmark-locked")
    assert manifest._tag_exists(tmp_path) is True


def test_tag_lookup_fails_closed_outside_a_repo(tmp_path: Path) -> None:
    assert manifest._tag_exists(tmp_path) is False


def test_make_splits_hash_can_never_be_synthetic() -> None:
    from pact.splits.regimes import _frame_hash

    h = _frame_hash(pd.DataFrame({"bag_id": ["a", "b"], "x": [1, 2]}))
    assert re.fullmatch(r"[0-9a-f]{12}", h)
    assert not h.startswith(manifest.SYNTHETIC_PREFIX)


def test_pretrain_refuses_real_fold_without_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    from pact.training.pretrain import pretrain

    monkeypatch.setattr(manifest, "_tag_exists", lambda *a, **k: False)
    fold = type("F", (), {"data_hash": _REAL_HASH})()
    # Guard runs before anything else: without it this would be a different error.
    with pytest.raises(PactError) as e:
        pretrain(None, fold, None, None, Path("unused"))  # type: ignore[arg-type]
    assert e.value.reason_code == "benchmark_not_locked"


def test_linear_probe_refuses_real_fold_without_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    from pact.training.pretrain import linear_probe

    monkeypatch.setattr(manifest, "_tag_exists", lambda *a, **k: False)
    fold = type("F", (), {"data_hash": _REAL_HASH})()
    with pytest.raises(PactError) as e:
        linear_probe(None, fold, None, None, None, None)  # type: ignore[arg-type]
    assert e.value.reason_code == "benchmark_not_locked"


def test_waiver_lets_a_real_fold_through_and_warns(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(manifest, "_tag_exists", lambda *a, **k: False)
    with caplog.at_level("WARNING"):
        require_benchmark_locked(_REAL_HASH, "2026-10-08 operator waiver")
    assert any("WAIVED" in r.message for r in caplog.records)


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_waiver_is_not_a_waiver(monkeypatch: pytest.MonkeyPatch, blank: str) -> None:
    monkeypatch.setattr(manifest, "_tag_exists", lambda *a, **k: False)
    with pytest.raises(PactError):
        require_benchmark_locked(_REAL_HASH, blank)


def test_pretrain_reads_waiver_from_cfg(monkeypatch: pytest.MonkeyPatch) -> None:
    from omegaconf import OmegaConf

    from pact.training.pretrain import _waiver

    assert _waiver(None) == ""
    assert _waiver(OmegaConf.create({})) == ""
    assert _waiver(OmegaConf.create({"protocol": {"benchmark_lock_waiver": "w"}})) == "w"
