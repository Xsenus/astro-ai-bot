#!/usr/bin/env python
"""Русский комментарий: проверяет полноту Markdown-документации ASTRO AI.

Аудит гарантирует, что ключевые runbook/QA/AI/privacy документы существуют,
не пустые и перечислены в общем индексе документации. Скрипт не проверяет стиль
текста и не вызывает сеть; он нужен как быстрый quality gate для репозитория.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DOCS = ROOT / "docs"
JSON_PATH = DOCS / "documentation_audit.json"
MD_PATH = DOCS / "DOCUMENTATION_AUDIT.md"
INDEX_PATH = DOCS / "DOCUMENTATION_INDEX.md"
MIN_DOC_SIZE = 80
CRITICAL_DOCS = (
    "README.md",
    "AI_COST_MINIMIZATION.md",
    "AI_DECISION_ENGINE.md",
    "ANSWER_QUALITY_AND_SAFETY.md",
    "ANSWER_TRACE_EXAMPLES.md",
    "BACKUP_RESTORE.md",
    "DOCUMENTATION_INDEX.md",
    "LOCAL_RESPONSE_DATABASE_EXPANSION.md",
    "OFFLINE_ONLINE_ANALYSIS_ENGINE.md",
    "PRIVACY_AND_TERMS_NOTES.md",
    "PROJECT_QA_MANIFEST.md",
    "RESPONSE_CATALOG.md",
    "SECURITY_NOTES.md",
    "STAGING_DEPLOYMENT.md",
    "TESTING_AND_QUALITY_GATES.md",
)


def _doc_text(name: str) -> str:
    """Русский комментарий: прочитать документ из docs/ или корневой README."""

    path = ROOT / name if name == "README.md" else DOCS / name
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать findings по документации проекта."""

    docs_files = sorted(path.name for path in DOCS.glob("*.md"))
    index_text = _doc_text("DOCUMENTATION_INDEX.md")
    findings: list[dict[str, str]] = []
    for name in CRITICAL_DOCS:
        text = _doc_text(name)
        if not text:
            findings.append({"severity": "critical", "code": "missing_doc", "document": name, "message": "Документ отсутствует."})
        elif len(text.strip()) < MIN_DOC_SIZE:
            findings.append({"severity": "error", "code": "too_short_doc", "document": name, "message": "Документ слишком короткий."})
    missing_from_index = [name for name in docs_files if name not in index_text and name != "DOCUMENTATION_AUDIT.md"]
    for name in missing_from_index:
        findings.append({"severity": "warning", "code": "not_in_index", "document": name, "message": "Документ не перечислен в DOCUMENTATION_INDEX.md."})
    payload = {
        "schema_version": 1,
        "stage": "7.14",
        "docs_markdown_files": len(docs_files),
        "critical_docs_checked": len(CRITICAL_DOCS),
        "missing_from_index_count": len(missing_from_index),
        "findings": findings,
        "passed": not any(item["severity"] in {"critical", "error"} for item in findings),
    }
    return payload


def build_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: собрать Markdown-отчёт документационного аудита."""

    lines = [
        "# Documentation audit",
        "",
        "Документ подтверждает наличие ключевых runbook, security, AI, QA и catalog-документов.",
        "",
        f"- Stage: `{payload.get('stage')}`",
        f"- Markdown docs: `{payload.get('docs_markdown_files')}`",
        f"- Critical docs checked: `{payload.get('critical_docs_checked')}`",
        f"- Missing from index warnings: `{payload.get('missing_from_index_count')}`",
        f"- Passed: `{str(payload.get('passed')).lower()}`",
        "",
    ]
    findings = payload.get("findings") or []
    if not findings:
        lines.append("Критичных замечаний по документации не найдено.")
    else:
        lines.extend(["| severity | code | document | message |", "| --- | --- | --- | --- |"])
        for item in findings:
            lines.append(f"| `{item.get('severity')}` | `{item.get('code')}` | `{item.get('document')}` | {item.get('message')} |")
    lines.extend(["", "## Проверка", "", "```bash", "python scripts/documentation_audit.py --check", "```", ""])
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать JSON и Markdown audit-файлы."""

    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(build_markdown(payload), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Русский комментарий: CLI entrypoint для documentation audit."""

    parser = argparse.ArgumentParser(description="Build/check documentation audit.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    payload = build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = build_markdown(payload)
    if args.check:
        if not payload.get("passed"):
            print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[documentation-audit] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[documentation-audit] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(f"[documentation-audit] passed: docs={payload['docs_markdown_files']} warnings={payload['missing_from_index_count']}")
        return 0
    write_outputs(payload)
    print(f"[documentation-audit] generated: passed={payload['passed']} docs={payload['docs_markdown_files']}")
    return 0 if payload.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
