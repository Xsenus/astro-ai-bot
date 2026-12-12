#!/usr/bin/env python
"""Русский комментарий: проверяет полноту документации проекта.

Аудит нужен, чтобы документация не расходилась с кодом и generated-artifacts.
Он проверяет обязательные runbook-файлы, наличие русскоязычного текста, ссылки в
`DOCUMENTATION_INDEX.md` и синхронность машинных JSON/markdown отчётов.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUTPUT_JSON = DOCS / "documentation_completeness_audit.json"
OUTPUT_MD = DOCS / "DOCUMENTATION_COMPLETENESS_AUDIT.md"
CRITICAL_DOCS: tuple[str, ...] = (
    "AI_COST_MINIMIZATION.md",
    "AI_DECISION_ENGINE.md",
    "AI_MODE_ANALYSIS_MATRIX.md",
    "ANSWER_QUALITY_AND_SAFETY.md",
    "ANSWER_SCENARIO_MATRIX.md",
    "ANALYSIS_READINESS_REPORT.md",
    "CODE_COMMENTS_AND_COVERAGE.md",
    "CODE_REFERENCE.md",
    "DOCUMENTATION_INDEX.md",
    "LOCAL_RESPONSE_DATABASE_EXPANSION.md",
    "OFFLINE_ONLINE_ANALYSIS_ENGINE.md",
    "PRODUCTION_READINESS_CHECKLIST.md",
    "RESPONSE_CATALOG.md",
    "SECURITY_NOTES.md",
    "STAGING_DEPLOYMENT.md",
    "TESTING_AND_QUALITY_GATES.md",
    "TEST_COVERAGE_MATRIX.md",
)
CRITICAL_JSON: tuple[str, ...] = (
    "response_catalog.json",
    "answer_scenario_matrix.json",
    "ai_mode_matrix.json",
    "analysis_readiness_report.json",
    "answer_quality_audit.json",
    "test_coverage_matrix.json",
)


@dataclass(frozen=True)
class DocumentationFinding:
    """Русский комментарий: одна проблема или предупреждение документационного аудита."""

    severity: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Русский комментарий: преобразовать finding в JSON."""

        return {"severity": self.severity, "path": self.path, "message": self.message}


def _has_russian_text(text: str) -> bool:
    """Русский комментарий: определить, есть ли в документе кириллица."""

    return any("а" <= char.lower() <= "я" or char == "ё" for char in text)


def _markdown_docs() -> list[Path]:
    """Русский комментарий: собрать markdown-документы, кроме скрытых директорий."""

    return sorted(path for path in DOCS.glob("*.md") if path.is_file())


def _json_docs() -> list[Path]:
    """Русский комментарий: собрать JSON-документы, которые должны быть валидным JSON."""

    return sorted(path for path in DOCS.glob("*.json") if path.is_file())


def build_audit() -> dict[str, object]:
    """Русский комментарий: построить отчёт полноты документации."""

    findings: list[DocumentationFinding] = []
    index_text = (DOCS / "DOCUMENTATION_INDEX.md").read_text(encoding="utf-8") if (DOCS / "DOCUMENTATION_INDEX.md").exists() else ""
    for name in CRITICAL_DOCS:
        path = DOCS / name
        if not path.exists():
            findings.append(DocumentationFinding("error", f"docs/{name}", "обязательный документ отсутствует"))
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if not text.strip():
            findings.append(DocumentationFinding("error", f"docs/{name}", "документ пустой"))
        if not _has_russian_text(text):
            findings.append(DocumentationFinding("error", f"docs/{name}", "нет русскоязычного описания"))
    json_docs = _json_docs()
    available = {path.name for path in json_docs}
    for name in CRITICAL_JSON:
        if name not in available:
            findings.append(DocumentationFinding("error", f"docs/{name}", "обязательный JSON-отчёт отсутствует"))
    for path in _markdown_docs():
        text = path.read_text(encoding="utf-8", errors="ignore")
        if not text.strip():
            findings.append(DocumentationFinding("error", f"docs/{path.name}", "markdown-документ пустой"))
        if not _has_russian_text(text):
            findings.append(DocumentationFinding("warning", f"docs/{path.name}", "документ не содержит кириллицу"))
        if path.name not in {"DOCUMENTATION_INDEX.md", "DOCUMENTATION_COMPLETENESS_AUDIT.md"} and path.name not in index_text:
            findings.append(DocumentationFinding("warning", f"docs/{path.name}", "документ не упомянут в DOCUMENTATION_INDEX.md"))
    for path in json_docs:
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            findings.append(DocumentationFinding("error", f"docs/{path.name}", f"JSON невалиден: {exc}"))
    summary = {
        "markdown_count": len(_markdown_docs()),
        "json_count": len(json_docs),
        "critical_doc_count": len(CRITICAL_DOCS),
        "critical_json_count": len(CRITICAL_JSON),
        "error_count": sum(1 for item in findings if item.severity == "error"),
        "warning_count": sum(1 for item in findings if item.severity == "warning"),
    }
    return {"schema_version": 1, "summary": summary, "findings": [item.to_dict() for item in findings]}


def render_markdown(payload: dict[str, object]) -> str:
    """Русский комментарий: отрисовать отчёт аудита документации в markdown."""

    summary = payload["summary"]  # type: ignore[index]
    findings = payload["findings"]  # type: ignore[index]
    lines = [
        "# Аудит полноты документации ASTRO AI",
        "",
        "Этот файл сгенерирован командой:",
        "",
        "```bash",
        "python scripts/documentation_completeness_audit.py",
        "```",
        "",
        "## Summary",
        "",
        "```text",
        f"markdown docs: {summary['markdown_count']}",  # type: ignore[index]
        f"json docs:     {summary['json_count']}",  # type: ignore[index]
        f"errors:        {summary['error_count']}",  # type: ignore[index]
        f"warnings:      {summary['warning_count']}",  # type: ignore[index]
        "```",
        "",
    ]
    if findings:
        lines.extend(["## Findings", "", "| Severity | Path | Message |", "|---|---:|---|"])
        for item in findings:  # type: ignore[assignment]
            lines.append(f"| `{item['severity']}` | `{item['path']}` | {item['message']} |")
    else:
        lines.append("Документационный аудит не нашёл ошибок или предупреждений.")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Русский комментарий: CLI-точка входа для генерации или проверки аудита."""

    parser = argparse.ArgumentParser(description="Build/check documentation completeness audit.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = build_audit()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    rendered = render_markdown(payload)
    if args.check:
        if not OUTPUT_JSON.exists() or not OUTPUT_MD.exists():
            raise SystemExit("documentation audit docs are missing. Run: python scripts/documentation_completeness_audit.py")
        if OUTPUT_JSON.read_text(encoding="utf-8") != encoded or OUTPUT_MD.read_text(encoding="utf-8") != rendered:
            raise SystemExit("documentation audit docs are out of sync. Run: python scripts/documentation_completeness_audit.py")
        error_count = payload["summary"]["error_count"]  # type: ignore[index]
        if error_count:
            raise SystemExit(f"documentation audit has {error_count} errors")
        print(f"[documentation-audit] in sync: markdown={payload['summary']['markdown_count']}")  # type: ignore[index]
        return 0
    OUTPUT_JSON.write_text(encoded, encoding="utf-8")
    OUTPUT_MD.write_text(rendered, encoding="utf-8")
    print(f"[documentation-audit] generated: markdown={payload['summary']['markdown_count']}")  # type: ignore[index]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
