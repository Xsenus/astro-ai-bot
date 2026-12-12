#!/usr/bin/env python
"""Русский комментарий: строит incident playbook из локального анализатора логов.

Скрипт генерирует Markdown и JSON-документацию по типовым сбоям Docker, staging,
payments, Telegram, AI и storage. Он не вызывает OpenAI и используется как quality
gate, чтобы документация диагностики не расходилась с кодом `IncidentAnalyzerService`.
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

from app.services.analysis.incident_analyzer import IncidentAnalyzerService

DOCS = ROOT / "docs"
JSON_PATH = DOCS / "incident_playbook.json"
MD_PATH = DOCS / "INCIDENT_ANALYSIS_PLAYBOOK.md"

SAMPLES: tuple[tuple[str, str], ...] = (
    ("docker_missing", "[preflight] FAIL docker command not found. Install Docker before running Docker validation."),
    ("dependency_missing", "ModuleNotFoundError: No module named 'asyncpg'"),
    ("db_health", "curl -f http://localhost:8000/health/db returned 500 unhealthy"),
    ("webhook_signature", "POST /webhooks/payments/yookassa/1 -> 403 invalid signature"),
    ("payment_mismatch", "payment processing failed: amount mismatch and bot_id mismatch"),
    ("pdf_fallback", "Executable doesn't exist at chromium path; PDF fallback created"),
    ("live_ai_disabled", "smoke_ai_report: live_ai_calls=false, ALLOW_LIVE_AI_CALLS=false"),
    ("production_secret", "Production configuration validation failed: ADMIN_PASSWORD too short, Fernet key invalid"),
)


def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать JSON-ready playbook из правил и демонстрационных кейсов."""

    service = IncidentAnalyzerService()
    rules = [
        {
            "code": rule.code,
            "component": rule.component,
            "severity": rule.severity,
            "summary": rule.summary,
            "recommendations": list(rule.recommendations),
            "docs": list(rule.docs),
            "pattern_count": len(rule.patterns),
        }
        for rule in service.RULES
    ]
    examples = []
    for name, text in SAMPLES:
        report = service.analyze({"text": text, "command": name, "allow_external_ai": True})
        examples.append({"name": name, **report.to_dict()})
    return {
        "schema_version": "stage7.16.incident_playbook.v1",
        "openai_required": False,
        "rule_count": len(rules),
        "example_count": len(examples),
        "rules": rules,
        "examples": examples,
    }


def render_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: сформировать Markdown-документацию incident analysis."""

    lines = [
        "# Incident analysis playbook",
        "",
        "Русский комментарий: этот playbook описывает локальную диагностику логов и validation output без OpenAI.",
        "",
        "```text",
        f"rules: {payload['rule_count']}",
        f"examples: {payload['example_count']}",
        f"openai_required: {str(payload['openai_required']).lower()}",
        "```",
        "",
        "## Правила",
        "",
        "| Code | Component | Severity | Summary | Docs |",
        "|---|---|---|---|---|",
    ]
    for rule in payload["rules"]:
        docs = ", ".join(rule["docs"]) or "-"
        summary = str(rule["summary"]).replace("|", "\\|")
        lines.append(f"| `{rule['code']}` | `{rule['component']}` | `{rule['severity']}` | {summary} | {docs} |")
    lines.extend(["", "## Проверочные примеры", ""])
    for example in payload["examples"]:
        lines.extend(
            [
                f"### `{example['name']}`",
                "",
                f"- status: `{example['status']}`",
                f"- severity: `{example['severity']}`",
                f"- ai_used: `{example['ai_used']}`",
                f"- openai_required: `{example['openai_required']}`",
                f"- summary: {example['summary']}",
                "- signals: " + ", ".join(f"`{signal['code']}`" for signal in example["signals"]),
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Русский комментарий: CLI-точка генерации или проверки incident playbook."""

    parser = argparse.ArgumentParser(description="Build/check local incident analysis playbook.")
    parser.add_argument("--check", action="store_true", help="fail if docs are out of sync")
    args = parser.parse_args()
    payload = build_payload()
    encoded_json = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    encoded_md = render_markdown(payload)
    if args.check:
        if JSON_PATH.read_text(encoding="utf-8") != encoded_json:
            raise SystemExit(f"{JSON_PATH} is out of sync")
        if MD_PATH.read_text(encoding="utf-8") != encoded_md:
            raise SystemExit(f"{MD_PATH} is out of sync")
        print(f"[incident-playbook] in sync: rules={payload['rule_count']} examples={payload['example_count']}")
        return 0
    DOCS.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(encoded_json, encoding="utf-8")
    MD_PATH.write_text(encoded_md, encoding="utf-8")
    print(f"[incident-playbook] generated rules={payload['rule_count']} examples={payload['example_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
