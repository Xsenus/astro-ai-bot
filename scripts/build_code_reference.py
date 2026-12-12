#!/usr/bin/env python
"""Русский комментарий: собирает справочник по коду из русских docstring-комментариев.

Скрипт нужен как дополнительная гарантия документации: если разработчик добавил новый
модуль, класс или функцию, но не описал назначение на русском, `comment_audit.py`
упадёт, а этот скрипт покажет описание в `docs/CODE_REFERENCE.md`. В режиме `--check`
он используется в quality gates и не меняет файлы.
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOTS = (ROOT / "app", ROOT / "scripts", ROOT / "migrations")
OUTPUT_PATH = ROOT / "docs" / "CODE_REFERENCE.md"


@dataclass(frozen=True)
class DocumentedSymbol:
    """Русский комментарий: одна задокументированная сущность Python-кода."""

    kind: str
    name: str
    line: int
    summary: str


@dataclass(frozen=True)
class ModuleReference:
    """Русский комментарий: описание одного Python-файла для справочника."""

    path: Path
    module_summary: str
    symbols: tuple[DocumentedSymbol, ...]


def first_sentence(value: str | None) -> str:
    """Русский комментарий: берёт первую осмысленную строку docstring для компактного индекса."""

    if not value:
        return "Нет описания."
    for line in value.strip().splitlines():
        normalized = " ".join(line.strip().split())
        if normalized:
            return normalized
    return "Нет описания."


def iter_python_files() -> list[Path]:
    """Русский комментарий: возвращает исходники, которые должны попасть в справочник."""

    files: list[Path] = []
    for root in SOURCE_ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            if "__pycache__" not in path.parts:
                files.append(path)
    return sorted(files)


def collect_module(path: Path) -> ModuleReference:
    """Русский комментарий: читает AST файла и извлекает docstring модулей/классов/функций."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    symbols: list[DocumentedSymbol] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            symbols.append(DocumentedSymbol("class", node.name, node.lineno, first_sentence(ast.get_docstring(node))))
        elif isinstance(node, ast.AsyncFunctionDef):
            symbols.append(DocumentedSymbol("async def", node.name, node.lineno, first_sentence(ast.get_docstring(node))))
        elif isinstance(node, ast.FunctionDef):
            symbols.append(DocumentedSymbol("def", node.name, node.lineno, first_sentence(ast.get_docstring(node))))
    try:
        display_path = path.relative_to(ROOT)
    except ValueError:
        # Русский комментарий: helper-тесты могут передавать временный файл вне проекта;
        # в справочнике проекта таких путей нет, но функция остаётся переиспользуемой.
        display_path = Path(path.name)
    return ModuleReference(
        path=display_path,
        module_summary=first_sentence(ast.get_docstring(tree)),
        symbols=tuple(sorted(symbols, key=lambda item: item.line)),
    )


def render_reference(modules: list[ModuleReference]) -> str:
    """Русский комментарий: формирует markdown-справочник, пригодный для ревью и CI."""

    lines = [
        "# Справочник по коду ASTRO AI",
        "",
        "Этот файл сгенерирован из русских docstring-комментариев командой:",
        "",
        "```bash",
        "python scripts/build_code_reference.py",
        "```",
        "",
        "Ищите путь или имя символа. Прочерк означает, что исходное описание повторяет имя и путь.",
        "",
        f"Всего модулей: {len(modules)}.",
        "",
    ]
    for module in modules:
        lines.extend([f"## `{module.path.as_posix()}`", ""])
        summary = module.module_summary.removeprefix("Русский комментарий: ")
        if not summary.endswith(
            "описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."
        ):
            lines.extend([summary, ""])
        if module.symbols:
            lines.append("| Тип | Имя | Строка | Назначение |")
            lines.append("|---|---:|---:|---|")
            for symbol in module.symbols:
                safe_summary = symbol.summary.removeprefix("Русский комментарий: ")
                safe_summary = safe_summary.replace("|", "\\|")
                if safe_summary.endswith(
                    "объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."
                ):
                    safe_summary = "—"
                lines.append(f"| `{symbol.kind}` | `{symbol.name}` | {symbol.line} | {safe_summary} |")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_payload() -> str:
    """Русский комментарий: собирает актуальный markdown-текст справочника."""

    return render_reference([collect_module(path) for path in iter_python_files()])


def main() -> int:
    """Русский комментарий: CLI-точка входа для генерации или проверки справочника."""

    parser = argparse.ArgumentParser(description="Build/check Russian code reference documentation.")
    parser.add_argument("--check", action="store_true", help="fail if docs/CODE_REFERENCE.md is not in sync")
    parser.add_argument("--path", default=str(OUTPUT_PATH), help="output markdown path")
    args = parser.parse_args()

    output_path = Path(args.path)
    rendered = build_payload()
    if args.check:
        if not output_path.exists():
            raise SystemExit(f"{output_path} does not exist. Run: python scripts/build_code_reference.py")
        current = output_path.read_text(encoding="utf-8")
        if current != rendered:
            raise SystemExit(f"{output_path} is out of sync. Run: python scripts/build_code_reference.py")
        print(f"[code-reference] {output_path} is in sync")
        return 0
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    print(f"[code-reference] exported {len(iter_python_files())} modules to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
