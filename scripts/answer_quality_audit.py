#!/usr/bin/env python
"""Русский комментарий: CLI-аудит качества локальных ответов ASTRO AI.

Скрипт запускает `AnswerQualityService` по всему `docs/response_catalog.json`,
проверяет отсутствие секретов, критичных обещаний, битых regex и отсутствующих
response_key. В обычном режиме пересобирает JSON/Markdown отчёт, а в `--check`
проверяет синхронизацию для CI и local validation.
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

from app.services.analysis.answer_quality import AnswerQualityService
from app.services.content.response_catalog import ResponseCatalog

CATALOG_PATH = ROOT / "docs" / "response_catalog.json"
JSON_PATH = ROOT / "docs" / "answer_quality_audit.json"
MD_PATH = ROOT / "docs" / "ANSWER_QUALITY_AUDIT.md"


def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать машинный отчёт по качеству каталога."""

    catalog = ResponseCatalog.load(CATALOG_PATH)
    report = AnswerQualityService().evaluate_catalog(catalog)
    issues_by_severity: dict[str, int] = {}
    for issue in report.issues:
        issues_by_severity[issue.severity] = issues_by_severity.get(issue.severity, 0) + 1
    return {
        "schema_version": 1,
        "status": report.status,
        "score": report.score,
        "passed": report.passed,
        "checked_items": report.checked_items,
        "message_count": len(catalog.messages),
        "intent_count": len(catalog.intents),
        "pattern_count": sum(len(rule.patterns) for rule in catalog.intents),
        "issues_by_severity": issues_by_severity,
        "issues": [issue.to_dict() for issue in report.issues[:200]],
        "truncated_issues": max(0, len(report.issues) - 200),
    }


def build_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: превратить JSON-аудит в читаемый Markdown-документ."""

    lines = [
        "# Answer Quality Audit",
        "",
        "Документ генерируется скриптом `python scripts/answer_quality_audit.py`.",
        "Проверка локальная: OpenAI, Telegram и платёжные API не вызываются.",
        "",
        "## Итог",
        "",
        f"- status: `{payload['status']}`",
        f"- score: `{payload['score']}`",
        f"- passed: `{str(payload['passed']).lower()}`",
        f"- checked_items: `{payload['checked_items']}`",
        f"- messages: `{payload['message_count']}`",
        f"- intents: `{payload['intent_count']}`",
        f"- patterns: `{payload['pattern_count']}`",
        "",
        "## Findings by severity",
        "",
    ]
    severities = payload.get("issues_by_severity", {}) or {}
    if severities:
        for severity, count in sorted(severities.items()):
            lines.append(f"- {severity}: `{count}`")
    else:
        lines.append("- findings: `0`")
    lines.extend(["", "## Первые findings", ""])
    issues = payload.get("issues", []) or []
    if not issues:
        lines.append("Критичных проблем качества локального каталога не найдено.")
    else:
        lines.append("| severity | code | message | evidence |")
        lines.append("| --- | --- | --- | --- |")
        for issue in issues[:50]:
            message = str(issue.get("message", "")).replace("|", "\\|")[:160]
            evidence = str(issue.get("evidence", "")).replace("|", "\\|")[:120]
            lines.append(f"| {issue.get('severity')} | `{issue.get('code')}` | {message} | `{evidence}` |")
    lines.extend([
        "",
        "## Как читать результат",
        "",
        "`passed=true` означает, что audit не нашёл error/critical findings. Warning findings допустимы, но требуют review.",
        "Если audit падает, нужно исправлять конкретный response text, intent pattern или ссылку response_key, а не подключать OpenAI.",
        "",
    ])
    return "\n".join(lines)


def write_reports(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать JSON и Markdown отчёты."""

    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(build_markdown(payload), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Русский комментарий: CLI entrypoint для генерации или проверки audit-файлов."""

    parser = argparse.ArgumentParser(description="Build/check local answer quality audit docs.")
    parser.add_argument("--check", action="store_true", help="fail if generated docs are out of sync")
    args = parser.parse_args(argv)

    payload = build_payload()
    if not payload["passed"]:
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = build_markdown(payload)
    if args.check:
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[answer-quality] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[answer-quality] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(f"[answer-quality] in sync: messages={payload['message_count']} issues={len(payload['issues'])}")
        return 0
    write_reports(payload)
    print(f"[answer-quality] generated: messages={payload['message_count']} score={payload['score']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
