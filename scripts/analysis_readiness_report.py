#!/usr/bin/env python
"""Русский комментарий: генерирует отчёт готовности offline/online анализа ASTRO AI.

Скрипт не вызывает OpenAI, Telegram и платёжные API. Он нужен для README, CI и
server-runbook: быстро подтверждает, что базовые вопросы пользователя закрываются
локальными правилами, сценарной матрицей и quality gate без генеративного AI.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis.readiness import AnalysisReadinessService

JSON_PATH = ROOT / "docs" / "analysis_readiness_report.json"
MD_PATH = ROOT / "docs" / "ANALYSIS_READINESS_REPORT.md"


async def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать машинный self-check анализатора без live API."""

    report = await AnalysisReadinessService().build_report()
    return {"schema_version": 1, **report.to_dict()}


def build_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: собрать человекочитаемый Markdown из JSON-отчёта."""

    lines = [
        "# Analysis Readiness Report",
        "",
        "Документ генерируется командой `python scripts/analysis_readiness_report.py`.",
        "Проверка полностью локальная: OpenAI, Telegram и платёжные API не вызываются.",
        "",
        "## Итог",
        "",
        f"- status: `{payload['status']}`",
        f"- passed: `{str(payload['passed']).lower()}`",
        f"- catalog_messages: `{payload['catalog_messages']}`",
        f"- catalog_intents: `{payload['catalog_intents']}`",
        f"- catalog_patterns: `{payload['catalog_patterns']}`",
        f"- scenario_count: `{payload['scenario_count']}`",
        f"- offline_cases: `{payload['offline_cases_passed']}/{payload['offline_cases_checked']}`",
        f"- ai_runtime_enabled: `{str(payload['ai_runtime_enabled']).lower()}`",
        f"- openai_required_for_core_flows: `{str(payload['openai_required_for_core_flows']).lower()}`",
        "",
        "## Контрольные offline-кейсы",
        "",
        "| case | passed | intent | source | ai_used | quality | actions |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in payload.get("case_results", []):
        actions = ", ".join(case.get("ui_actions") or [])
        lines.append(
            f"| `{case.get('name')}` | `{str(case.get('passed')).lower()}` | "
            f"`{case.get('intent')}` | `{case.get('source')}` | `{str(case.get('ai_used')).lower()}` | "
            f"`{case.get('quality_status')}` | {actions} |"
        )
    lines.extend(["", "## Findings", ""])
    findings = payload.get("findings") or []
    if not findings:
        lines.append("Критичных проблем readiness-check не найдено.")
    else:
        lines.append("| severity | code | message | evidence |")
        lines.append("| --- | --- | --- | --- |")
        for finding in findings:
            message = str(finding.get("message", "")).replace("|", "\\|")[:180]
            evidence = str(finding.get("evidence", "")).replace("|", "\\|")[:120]
            lines.append(f"| `{finding.get('severity')}` | `{finding.get('code')}` | {message} | `{evidence}` |")
    lines.extend(
        [
            "",
            "## Как использовать",
            "",
            "- Если `openai_required_for_core_flows=false`, базовая поддержка пользователя не зависит от OpenAI.",
            "- Если кейс падает, расширяй локальный каталог/intent-router или исправляй quality gate, а не включай live AI.",
            "- Этот отчёт не заменяет Docker `./scripts/staging_check.sh`; staging-ready ставится только после Docker validation.",
            "",
        ]
    )
    return "\n".join(lines)


def write_reports(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать JSON и Markdown readiness-report."""

    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(build_markdown(payload), encoding="utf-8")


async def amain(argv: list[str] | None = None) -> int:
    """Русский комментарий: async CLI entrypoint для генерации и проверки отчёта."""

    parser = argparse.ArgumentParser(description="Build/check offline/online analysis readiness docs.")
    parser.add_argument("--check", action="store_true", help="fail if generated docs are out of sync")
    args = parser.parse_args(argv)
    payload = await build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = build_markdown(payload)
    if args.check:
        if not payload.get("passed"):
            print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[analysis-readiness] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[analysis-readiness] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(
            "[analysis-readiness] in sync: "
            f"cases={payload['offline_cases_passed']}/{payload['offline_cases_checked']} "
            f"openai_required={payload['openai_required_for_core_flows']}"
        )
        return 0
    write_reports(payload)
    print(
        "[analysis-readiness] generated: "
        f"status={payload['status']} cases={payload['offline_cases_passed']}/{payload['offline_cases_checked']}"
    )
    return 0 if payload.get("passed") else 1


def main() -> int:
    """Русский комментарий: синхронная точка входа, удобная для shell scripts."""

    return asyncio.run(amain())


if __name__ == "__main__":
    raise SystemExit(main())
