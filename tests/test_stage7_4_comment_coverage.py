"""Русский комментарий: модуль `tests/test_stage7_4_comment_coverage.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

"""Русский комментарий: тест проверяет наличие русских описаний во всех Python-файлах."""

import ast
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOTS = [ROOT / "app", ROOT / "scripts", ROOT / "tests", ROOT / "migrations"]


def _python_files() -> list[Path]:
    """Русский комментарий: собирает исходники, исключая кэши и виртуальные артефакты."""

    files: list[Path] = []
    for root in SOURCE_ROOTS:
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            files.append(path)
    return sorted(files)


def test_all_python_files_have_russian_module_docstring():
    """Русский комментарий: функция `test_all_python_files_have_russian_module_docstring` в `tests/test_stage7_4_comment_coverage.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    missing: list[str] = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        doc = ast.get_docstring(tree) or ""
        has_cyrillic = any("а" <= ch.lower() <= "я" or ch == "ё" for ch in doc)
        if not doc or not has_cyrillic:
            missing.append(str(path.relative_to(ROOT)))
    assert missing == []


def test_documentation_core_files_exist_and_are_non_empty():
    """Русский комментарий: функция `test_documentation_core_files_exist_and_are_non_empty` в `tests/test_stage7_4_comment_coverage.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    docs = [
        "docs/OFFLINE_ONLINE_ANALYSIS_ENGINE.md",
        "docs/CODE_COMMENTS_AND_COVERAGE.md",
        "docs/LOCAL_RESPONSE_DATABASE_EXPANSION.md",
        "docs/RESPONSE_CATALOG.md",
        "docs/AI_COST_MINIMIZATION.md",
        "docs/AI_OPERATING_RUNBOOK.md",
        "docs/DOCUMENTATION_INDEX.md",
        "docs/DOMAIN_ANALYSIS_ENGINE.md",
        "docs/TESTING_AND_QUALITY_GATES.md",
    ]
    for rel in docs:
        content = (ROOT / rel).read_text(encoding="utf-8")
        assert len(content) > 500, rel
        assert "OpenAI" in content or "AI" in content or "ИИ" in content


def test_coverage_script_exists_and_is_documented():
    """Русский комментарий: проверяет наличие wrapper для ручного coverage-аудита."""

    script = ROOT / "scripts/coverage_report.sh"
    assert script.exists()
    assert script.read_text(encoding="utf-8").startswith("#!/usr/bin/env bash\n")
    if os.name != "nt":
        assert script.stat().st_mode & 0o111
    assert "coverage_report.sh" in (ROOT / "docs/CODE_COMMENTS_AND_COVERAGE.md").read_text(encoding="utf-8")


def test_all_public_classes_and_functions_have_russian_docstrings():
    """Русский комментарий: проверяет, что классы и функции описаны русскими docstring."""

    import ast

    missing: list[str] = []
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node) or ""
                has_cyrillic = any("а" <= ch.lower() <= "я" or ch == "ё" for ch in doc)
                if not has_cyrillic:
                    rel = path.relative_to(ROOT)
                    missing.append(f"{rel}:{node.lineno}:{node.name}")
    assert missing == []
