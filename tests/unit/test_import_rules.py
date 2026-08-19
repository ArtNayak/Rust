"""Enforces the dependency rules in 01-ARCHITECTURE.md §6 — M01, ADR-0002, T-008.

AST-based, no import side effects. Scoped to **absolute** `pact.*` imports —
the convention every module has used so far (`from pact.core.x import y`);
no relative import appears anywhere in `src/pact` today.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PACT_ROOT = _REPO_ROOT / "src" / "pact"

_FOLD_AGNOSTIC_MODULES = (
    "groundtruth",
    "acquisition",
    "preprocess_sar",
    "preprocess_optical",
    "meteo",
    "parcels",
    "featurestore",
)
_FORBIDDEN_FOR_FOLD_AGNOSTIC = {"splits", "datasets", "training", "experiments"}

# ADR-0008: "composites" (M05, T-034) is the single narrow exception to
# "no compositing anywhere in the modelling path" -- used only by M07 crop
# masking/segmentation. M11/M13/M14 don't exist yet, so this can't be a
# runtime test; it's the same "static-check what will eventually be built"
# reasoning the fold-aware checks above already use.
_MODELLING_PATH_MODULES = ("datasets", "models", "training")


def _imported_top_modules(py_file: Path) -> set[str]:
    """Top-level `pact.<module>` names `py_file` imports (absolute imports only)."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    tops: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("pact."):
                    tops.add(alias.name.split(".")[1])
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.module.startswith("pact."):
                tops.add(node.module.split(".")[1])
            elif node.module == "pact":
                tops.update(alias.name for alias in node.names)
    return tops


def _imports_of_module(pact_root: Path, module: str) -> set[str]:
    """Union of top-level `pact.*` modules imported anywhere under `pact_root/module`."""
    tops: set[str] = set()
    for py_file in (pact_root / module).rglob("*.py"):
        tops |= _imported_top_modules(py_file)
    tops.discard(module)
    return tops


def test_core_imports_nothing_from_project() -> None:
    assert _imports_of_module(_PACT_ROOT, "core") == set()


@pytest.mark.parametrize("module", _FOLD_AGNOSTIC_MODULES)
def test_fold_agnostic_modules_do_not_import_fold_aware(module: str) -> None:
    violations = _imports_of_module(_PACT_ROOT, module) & _FORBIDDEN_FOR_FOLD_AGNOSTIC
    assert not violations, f"{module} imports fold-aware module(s): {violations}"


def test_models_does_not_import_training() -> None:
    assert "training" not in _imports_of_module(_PACT_ROOT, "models")


def test_evaluation_does_not_import_models() -> None:
    assert "models" not in _imports_of_module(_PACT_ROOT, "evaluation")


def test_src_never_imports_notebooks() -> None:
    for py_file in _PACT_ROOT.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert not any(a.name.startswith("notebooks") for a in node.names), py_file
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module and node.module.startswith("notebooks")), py_file


def _imports_composites(py_file: Path) -> bool:
    """Whether `py_file` imports `pact.preprocess_optical.composites` specifically."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == "pact.preprocess_optical" and any(
                a.name == "composites" for a in node.names
            ):
                return True
            if node.module == "pact.preprocess_optical.composites":
                return True
        elif isinstance(node, ast.Import):
            if any(a.name == "pact.preprocess_optical.composites" for a in node.names):
                return True
    return False


def test_composites_never_imported_by_modelling_path() -> None:
    violations = [
        str(py_file.relative_to(_PACT_ROOT))
        for module in _MODELLING_PATH_MODULES
        if (_PACT_ROOT / module).exists()
        for py_file in (_PACT_ROOT / module).rglob("*.py")
        if _imports_composites(py_file)
    ]
    assert not violations, f"modelling-path file(s) import composites: {violations}"


def test_composites_checker_detects_violation_synthetic_fixture(tmp_path: Path) -> None:
    """ADR-0008: proven to actually fail on a violating import, not just never triggered."""
    bad_file = tmp_path / "leaky.py"
    bad_file.write_text("from pact.preprocess_optical import composites\n")
    assert _imports_composites(bad_file)

    bad_file.write_text("from pact.preprocess_optical import chain\n")
    assert not _imports_composites(bad_file)


def test_checker_detects_violation_synthetic_fixture(tmp_path: Path) -> None:
    """ADR-0002: 'fails when a violating import is introduced' — proven on a
    synthetic fixture, not just the (currently clean) real tree, so this
    guard is demonstrated to actually fail, not merely never triggered.
    """
    fake_root = tmp_path / "pact"
    bad_module = fake_root / "groundtruth"
    bad_module.mkdir(parents=True)
    (bad_module / "__init__.py").write_text("")
    (bad_module / "leaky.py").write_text("import pact.training\n")

    violations = _imports_of_module(fake_root, "groundtruth") & _FORBIDDEN_FOR_FOLD_AGNOSTIC
    assert violations == {"training"}
