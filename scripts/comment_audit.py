#!/usr/bin/env python
"""Русский комментарий: CLI-проверка русских docstring-комментариев во всех Python-исходниках."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOTS = [ROOT / "app", ROOT / "scripts", ROOT / "tests", ROOT / "migrations"]


def has_russian_text(value: str | None) -> bool:
    """Русский комментарий: определяет, есть ли в docstring кириллица."""

    return bool(value) and any("а" <= ch.lower() <= "я" or ch == "ё" for ch in value)


def iter_python_files() -> list[Path]:
    """Русский комментарий: собирает Python-файлы проекта, исключая __pycache__."""

    files: list[Path] = []
    for root in SOURCE_ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            files.append(path)
    return sorted(files)


def audit_file(path: Path) -> list[str]:
    """Русский комментарий: проверяет module/class/function docstrings одного файла."""

    errors: list[str] = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    if not has_russian_text(ast.get_docstring(tree)):
        errors.append(f"{path.relative_to(ROOT)}: missing Russian module docstring")
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if not has_russian_text(ast.get_docstring(node)):
                errors.append(f"{path.relative_to(ROOT)}:{node.lineno}: missing Russian docstring for {node.name}")
    return errors


def main() -> int:
    """Русский комментарий: запускает аудит и возвращает ненулевой код при ошибках."""

    errors: list[str] = []
    files = iter_python_files()
    for path in files:
        errors.extend(audit_file(path))
    if errors:
        print("[comment-audit] failed")
        for error in errors:
            print(error)
        return 1
    print(f"[comment-audit] passed for {len(files)} Python files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
