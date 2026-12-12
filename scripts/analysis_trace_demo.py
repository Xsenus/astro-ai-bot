#!/usr/bin/env python
"""Русский комментарий: генерирует демонстрационные трассировки анализа без OpenAI.

Документ нужен для поддержки и QA: он показывает, как система проходит local
intent router, локальную базу знаний, сценарную матрицу и quality gate. Скрипт
не включает live OpenAI и не вызывает внешние API.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis import AnalysisContext
from app.services.analysis.analysis_trace import AnalysisTraceService

OUTPUT_JSON = ROOT / "docs" / "analysis_trace_examples.json"
OUTPUT_MD = ROOT / "docs" / "ANALYSIS_TRACE_EXAMPLES.md"
EXAMPLES: tuple[dict[str, object], ...] = (
    {"name": "payment_pending", "text": "Я оплатил, но отчёт не пришёл", "product_code": "finance_report"},
    {"name": "report_resend", "text": "Пришли PDF ещё раз", "product_code": "relationship_report"},
    {"name": "ai_cost", "text": "Как минимизировать расходы OpenAI и использовать кэш?", "product_code": "vip_all_reports"},
    {"name": "docker_health", "text": "health/db падает после docker compose up", "product_code": "free_mini_report"},
    {"name": "unknown_safe", "text": "абракадабра вопрос которого нет", "product_code": "free_mini_report"},
)


async def build_payload() -> dict[str, object]:
    """Русский комментарий: построить JSON payload с offline-трассировками."""

    service = AnalysisTraceService()
    traces: list[dict[str, object]] = []
    for item in EXAMPLES:
        report = await service.trace_message(
            str(item["text"]),
            context=AnalysisContext(bot_id=1, user_id=1, product_code=str(item["product_code"]), language="ru"),
            channel="telegram",
            allow_external_ai=False,
        )
        payload = report.to_dict()
        payload["case"] = item["name"]
        traces.append(payload)
    return {
        "schema_version": 1,
        "case_count": len(traces),
        "ai_used_count": sum(1 for item in traces if item.get("ai_used")),
        "openai_required_count": sum(1 for item in traces if item.get("openai_required")),
        "traces": traces,
    }


def render_markdown(payload: dict[str, object]) -> str:
    """Русский комментарий: отрисовать примеры трассировки в markdown."""

    lines = [
        "# Примеры трассировки анализа ASTRO AI",
        "",
        "Файл сгенерирован командой:",
        "",
        "```bash",
        "python scripts/analysis_trace_demo.py",
        "```",
        "",
        "Все примеры выполняются локально: `allow_external_ai=false`, `ai_used=false`, `openai_required=false`.",
        "",
        "## Summary",
        "",
        "```text",
        f"cases:           {payload['case_count']}",
        f"ai_used:         {payload['ai_used_count']}",
        f"openai_required: {payload['openai_required_count']}",
        "```",
        "",
    ]
    for trace in payload["traces"]:  # type: ignore[index]
        lines.extend(
            [
                f"## {trace['case']}",
                "",
                f"- input: `{trace['input_preview']}`",
                f"- intent: `{trace['intent']}`",
                f"- response_key: `{trace['response_key']}`",
                f"- source: `{trace['source']}`",
                f"- confidence: `{trace['confidence']}`",
                f"- final preview: {trace['final_text_preview']}",
                "",
                "| Шаг | Статус | Деталь |",
                "|---|---:|---|",
            ]
        )
        for step in trace["steps"]:  # type: ignore[index]
            lines.append(f"| `{step['name']}` | `{step['status']}` | {step['detail']} |")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Русский комментарий: CLI-точка входа для генерации/проверки трассировок."""

    parser = argparse.ArgumentParser(description="Build/check offline analysis trace examples.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = asyncio.run(build_payload())
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    rendered = render_markdown(payload)
    if args.check:
        if not OUTPUT_JSON.exists() or not OUTPUT_MD.exists():
            raise SystemExit("analysis trace docs are missing. Run: python scripts/analysis_trace_demo.py")
        if OUTPUT_JSON.read_text(encoding="utf-8") != encoded or OUTPUT_MD.read_text(encoding="utf-8") != rendered:
            raise SystemExit("analysis trace docs are out of sync. Run: python scripts/analysis_trace_demo.py")
        if payload["ai_used_count"] or payload["openai_required_count"]:
            raise SystemExit("analysis trace examples unexpectedly used/required AI")
        print(f"[analysis-trace] in sync: cases={payload['case_count']}")
        return 0
    OUTPUT_JSON.write_text(encoded, encoding="utf-8")
    OUTPUT_MD.write_text(rendered, encoding="utf-8")
    print(f"[analysis-trace] generated: cases={payload['case_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
