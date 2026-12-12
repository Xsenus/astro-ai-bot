#!/usr/bin/env python
"""Русский комментарий: строит матрицу соответствия исходников и тестов.

Матрица не заменяет line coverage, но даёт ревьюеру быстрый ответ на вопрос
«каким тестовым слоем прикрыт модуль?». Скрипт ищет прямые упоминания модуля в
тестах, доменные тесты по папкам и общий smoke/quality слой. В режиме `--check`
он гарантирует, что сгенерированные docs-файлы синхронизированы с кодом.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUTPUT_JSON = ROOT / "docs" / "test_coverage_matrix.json"
OUTPUT_MD = ROOT / "docs" / "TEST_COVERAGE_MATRIX.md"
SOURCE_ROOT = ROOT / "app"

DOMAIN_HINTS: dict[str, tuple[str, ...]] = {
    "admin_panel": ("admin", "stage3", "stage7_8", "routes"),
    "api": ("api", "route", "dev", "stage7_6", "webhook"),
    "bot": ("bot", "telegram", "handler", "stage5", "stage7_6"),
    "models": ("models", "multibot", "stage2", "stage7"),
    "repositories": ("repositories", "stage7_9", "repository"),
    "schemas": ("schema", "stage7_8", "api"),
    "services/ai": ("ai", "stage6", "stage7_13", "decision"),
    "services/analysis": ("analysis", "answer", "catalog", "stage7"),
    "services/astro": ("astro", "stage6", "report"),
    "services/bots": ("bot", "telegram", "stage5"),
    "services/content": ("catalog", "intent", "knowledge", "response"),
    "services/payments": ("payment", "stage4", "mock", "provider"),
    "services/prompts": ("prompt", "stage6", "stage7"),
    "services/reports": ("report", "pdf", "quality", "stage6"),
    "services/settings": ("settings", "report", "admin"),
    "utils": ("utils", "utility", "stage7_5"),
    "workers": ("worker", "smoke", "stage7"),
}
GLOBAL_TESTS: tuple[str, ...] = (
    "tests/test_stage7_4_comment_coverage.py",
    "tests/test_stage7_staging_validation.py",
)


@dataclass(frozen=True)
class ModuleCoverageEvidence:
    """Русский комментарий: строка матрицы покрытия для одного Python-модуля."""

    module: str
    category: str
    evidence_level: str
    test_files: tuple[str, ...]
    reason: str

    def to_dict(self) -> dict[str, object]:
        """Русский комментарий: сериализовать строку матрицы в JSON."""

        return {
            "module": self.module,
            "category": self.category,
            "evidence_level": self.evidence_level,
            "test_files": list(self.test_files),
            "reason": self.reason,
        }


def iter_source_modules() -> list[Path]:
    """Русский комментарий: собрать app/*.py исходники, исключая кэш и пустые init не надо."""

    return sorted(path for path in SOURCE_ROOT.rglob("*.py") if "__pycache__" not in path.parts)


def iter_test_files() -> list[Path]:
    """Русский комментарий: собрать тестовые файлы проекта в стабильном порядке."""

    from scripts.run_tests_chunked import discover_test_files

    return [ROOT / name for name in discover_test_files(ROOT)]


def _read_tests() -> dict[str, str]:
    """Русский комментарий: загрузить содержимое тестов один раз для быстрого поиска."""

    return {
        path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8", errors="ignore").lower()
        for path in iter_test_files()
    }


def _module_tokens(module_rel: str) -> set[str]:
    """Русский комментарий: построить поисковые токены для прямого evidence."""

    stem = Path(module_rel).stem
    dotted = module_rel[:-3].replace("/", ".")
    snake_tokens = {part for part in re.split(r"[^a-zA-Z0-9]+", stem.lower()) if len(part) >= 4}
    return {stem.lower(), dotted.lower(), *snake_tokens}


def _category(module_rel: str) -> str:
    """Русский комментарий: определить доменную категорию модуля по пути."""

    without_app = module_rel.removeprefix("app/").removesuffix(".py")
    parts = without_app.split("/")
    if len(parts) >= 2 and parts[0] == "services":
        return "/".join(parts[:2])
    return parts[0]


def _matching_tests_for_tokens(test_texts: dict[str, str], tokens: set[str]) -> list[str]:
    """Русский комментарий: найти тесты, где прямо упоминается модуль или его токены."""

    matches: list[str] = []
    for test_path, text in test_texts.items():
        if any(token and token in text for token in tokens):
            matches.append(test_path)
    return sorted(matches)


def _domain_tests(test_texts: dict[str, str], category: str) -> list[str]:
    """Русский комментарий: найти доменные тесты по категории модуля."""

    hints = DOMAIN_HINTS.get(category, (category.replace("/", "_"), category.split("/")[-1]))
    matches: list[str] = []
    for test_path, text in test_texts.items():
        test_name = Path(test_path).name.lower()
        if any(hint.lower() in test_name or hint.lower() in text for hint in hints):
            matches.append(test_path)
    return sorted(matches)


def build_matrix() -> dict[str, object]:
    """Русский комментарий: построить JSON-ready матрицу тестового evidence."""

    test_texts = _read_tests()
    rows: list[ModuleCoverageEvidence] = []
    for module_path in iter_source_modules():
        module_rel = module_path.relative_to(ROOT).as_posix()
        category = _category(module_rel)
        direct = _matching_tests_for_tokens(test_texts, _module_tokens(module_rel))
        if direct:
            rows.append(ModuleCoverageEvidence(module_rel, category, "direct", tuple(direct[:8]), "Тесты прямо упоминают модуль, класс, функцию или имя файла."))
            continue
        domain = _domain_tests(test_texts, category)
        if domain:
            rows.append(ModuleCoverageEvidence(module_rel, category, "domain", tuple(domain[:8]), "Модуль покрыт доменными тестами своей подсистемы."))
            continue
        rows.append(ModuleCoverageEvidence(module_rel, category, "global_quality_gate", GLOBAL_TESTS, "Модуль проходит глобальные gates: import, docstring, compileall и staging/static checks."))
    summary = {
        "source_module_count": len(rows),
        "test_file_count": len(test_texts),
        "direct_count": sum(1 for row in rows if row.evidence_level == "direct"),
        "domain_count": sum(1 for row in rows if row.evidence_level == "domain"),
        "global_quality_gate_count": sum(1 for row in rows if row.evidence_level == "global_quality_gate"),
        "unmapped_count": 0,
    }
    return {
        "schema_version": 1,
        "summary": summary,
        "rows": [row.to_dict() for row in rows],
    }


def render_markdown(payload: dict[str, object]) -> str:
    """Русский комментарий: отрисовать матрицу evidence в markdown для ревью."""

    summary = payload["summary"]  # type: ignore[index]
    rows = payload["rows"]  # type: ignore[index]
    lines = [
        "# Матрица тестового покрытия ASTRO AI",
        "",
        "Этот файл сгенерирован командой:",
        "",
        "```bash",
        "python scripts/build_test_coverage_matrix.py",
        "```",
        "",
        "Матрица дополняет `coverage_report.sh`: она показывает, какие тесты или quality gates дают evidence для каждого `app/`-модуля.",
        "",
        "## Summary",
        "",
        "```text",
        f"source modules:      {summary['source_module_count']}",  # type: ignore[index]
        f"test files:          {summary['test_file_count']}",  # type: ignore[index]
        f"direct evidence:     {summary['direct_count']}",  # type: ignore[index]
        f"domain evidence:     {summary['domain_count']}",  # type: ignore[index]
        f"global gate only:    {summary['global_quality_gate_count']}",  # type: ignore[index]
        f"unmapped:            {summary['unmapped_count']}",  # type: ignore[index]
        "```",
        "",
        "## Правила чтения",
        "",
        "- `direct` — тест прямо упоминает модуль/символ.",
        "- `domain` — модуль покрыт тестами подсистемы.",
        "- `global_quality_gate` — модуль минимум проходит import/compile/docstring/static gates; такие строки первыми кандидатами идут на future direct tests.",
        "",
        "## Модули",
        "",
        "| Модуль | Категория | Evidence | Тесты |",
        "|---|---:|---:|---|",
    ]
    for row in rows:  # type: ignore[assignment]
        tests = ", ".join(f"`{item}`" for item in row["test_files"][:4]) or "—"  # type: ignore[index]
        lines.append(f"| `{row['module']}` | `{row['category']}` | `{row['evidence_level']}` | {tests} |")
    return "\n".join(lines).rstrip() + "\n"


def write_outputs(payload: dict[str, object]) -> None:
    """Русский комментарий: сохранить JSON и Markdown представления матрицы."""

    OUTPUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUTPUT_MD.write_text(render_markdown(payload), encoding="utf-8")


def main() -> int:
    """Русский комментарий: CLI-точка входа для генерации/проверки матрицы."""

    parser = argparse.ArgumentParser(description="Build/check test coverage evidence matrix.")
    parser.add_argument("--check", action="store_true", help="fail if generated docs are out of sync")
    args = parser.parse_args()
    payload = build_matrix()
    rendered_json = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    rendered_md = render_markdown(payload)
    if args.check:
        if not OUTPUT_JSON.exists() or not OUTPUT_MD.exists():
            raise SystemExit("coverage matrix docs are missing. Run: python scripts/build_test_coverage_matrix.py")
        if OUTPUT_JSON.read_text(encoding="utf-8") != rendered_json or OUTPUT_MD.read_text(encoding="utf-8") != rendered_md:
            raise SystemExit("coverage matrix docs are out of sync. Run: python scripts/build_test_coverage_matrix.py")
        print(f"[coverage-matrix] in sync: modules={payload['summary']['source_module_count']}")  # type: ignore[index]
        return 0
    write_outputs(payload)
    print(f"[coverage-matrix] generated: modules={payload['summary']['source_module_count']}")  # type: ignore[index]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
