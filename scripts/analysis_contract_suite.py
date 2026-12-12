#!/usr/bin/env python
"""Русский комментарий: генерирует контрактный отчёт analysis/answer pipeline.

Скрипт запускает обязательные пользовательские сценарии в двух режимах: строго
offline и `allow_external_ai=true` при выключенном live OpenAI. Это доказывает,
что core-flow не требует внешней генерации, а ответы проходят quality gate.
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

from app.services.analysis.analysis_contracts import AnalysisContractSuiteService

JSON_PATH = ROOT / "docs" / "analysis_contract_suite.json"
MD_PATH = ROOT / "docs" / "ANALYSIS_CONTRACT_SUITE.md"


async def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать JSON-отчёт по offline и AI-allowed контрактам."""

    service = AnalysisContractSuiteService()
    offline = await service.run_default_suite(allow_external_ai=False)
    ai_allowed = await service.run_default_suite(allow_external_ai=True)
    return {
        "schema_version": 1,
        "passed": bool(offline.passed and ai_allowed.passed and offline.openai_required_cases == 0 and ai_allowed.openai_required_cases == 0),
        "offline": offline.to_dict(),
        "ai_allowed_flag": ai_allowed.to_dict(),
        "core_openai_required": bool(offline.openai_required_cases or ai_allowed.openai_required_cases),
    }


def build_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: собрать Markdown-документ из контрактного JSON."""

    lines = [
        "# Analysis Contract Suite",
        "",
        "Документ генерируется командой `python scripts/analysis_contract_suite.py`.",
        "Проверка не вызывает OpenAI, Telegram и платёжные API; она подтверждает, что базовые сценарии анализируются локально и безопасно.",
        "",
        "## Итог",
        "",
        f"- passed: `{str(payload['passed']).lower()}`",
        f"- core_openai_required: `{str(payload['core_openai_required']).lower()}`",
        f"- offline cases: `{payload['offline']['passed_cases']}/{payload['offline']['checked_cases']}`",
        f"- AI-allowed flag cases: `{payload['ai_allowed_flag']['passed_cases']}/{payload['ai_allowed_flag']['checked_cases']}`",
        f"- offline ai_used_cases: `{payload['offline']['ai_used_cases']}`",
        f"- AI-allowed flag ai_used_cases: `{payload['ai_allowed_flag']['ai_used_cases']}`",
        "",
        "## Offline-контракты",
        "",
        "| case | passed | intent | source | ai_used | openai_required | quality | actions | issues |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in payload["offline"].get("case_results", []):
        actions = ", ".join(case.get("ui_actions") or [])
        issues = ", ".join(issue.get("code", "") for issue in case.get("issues", [])) or "—"
        lines.append(
            f"| `{case.get('case_id')}` | `{str(case.get('passed')).lower()}` | `{case.get('intent')}` | "
            f"`{case.get('source')}` | `{str(case.get('ai_used')).lower()}` | "
            f"`{str(case.get('openai_required')).lower()}` | `{case.get('quality_status')}` | {actions} | {issues} |"
        )
    lines.extend(
        [
            "",
            "## Как использовать",
            "",
            "- Если новый сценарий поддержки важен для бизнеса, добавь его в `AnalysisContractSuiteService.default_cases()`.",
            "- Если контракт падает, сначала расширяй локальную БД ответов, router или quality gate; не включай OpenAI как обходной путь.",
            "- `allow_external_ai=true` в этом отчёте проверяет только флаг запроса. Live OpenAI остаётся выключенным настройками окружения.",
            "",
        ]
    )
    return "\n".join(lines)


def write_reports(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать JSON и Markdown отчёты."""

    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(build_markdown(payload), encoding="utf-8")


async def amain(argv: list[str] | None = None) -> int:
    """Русский комментарий: async CLI entrypoint для генерации/проверки contract suite."""

    parser = argparse.ArgumentParser(description="Build/check analysis contract suite docs.")
    parser.add_argument("--check", action="store_true", help="fail if docs are out of sync or contracts fail")
    args = parser.parse_args(argv)
    payload = await build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = build_markdown(payload)
    if args.check:
        if not payload.get("passed"):
            print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[analysis-contract-suite] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[analysis-contract-suite] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(
            "[analysis-contract-suite] in sync: "
            f"offline={payload['offline']['passed_cases']}/{payload['offline']['checked_cases']} "
            f"ai_allowed={payload['ai_allowed_flag']['passed_cases']}/{payload['ai_allowed_flag']['checked_cases']}"
        )
        return 0
    write_reports(payload)
    print(
        "[analysis-contract-suite] generated: "
        f"offline={payload['offline']['passed_cases']}/{payload['offline']['checked_cases']} "
        f"ai_allowed={payload['ai_allowed_flag']['passed_cases']}/{payload['ai_allowed_flag']['checked_cases']}"
    )
    return 0 if payload.get("passed") else 1


def main() -> int:
    """Русский комментарий: синхронная точка входа для shell quality gates."""

    return asyncio.run(amain())


if __name__ == "__main__":
    raise SystemExit(main())
