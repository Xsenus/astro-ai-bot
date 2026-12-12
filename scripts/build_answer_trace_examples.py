#!/usr/bin/env python
"""Русский комментарий: генерирует примеры трассировки ответов ASTRO AI.

Скрипт нужен для документации и CI: он прогоняет типовые пользовательские фразы
через тот же AnswerOrchestrator, что используется в runtime, и сохраняет безопасные
trace-отчёты без исходных персональных данных, Telegram токенов или OpenAI ключей.
OpenAI не вызывается: все кейсы должны закрываться локально.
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
JSON_PATH = ROOT / "docs" / "answer_trace_examples.json"
MD_PATH = ROOT / "docs" / "ANSWER_TRACE_EXAMPLES.md"

EXAMPLES: tuple[dict[str, Any], ...] = (
    {"name": "payment_pending", "text": "Я оплатил, но отчёт не пришёл", "context": {"product_code": "finance_report", "payment_status": "succeeded", "report_status": "missing"}},
    {"name": "report_resend", "text": "Пришли PDF ещё раз", "context": {"product_code": "relationship_report", "report_status": "ready"}},
    {"name": "privacy_delete", "text": "Удалите мои данные и профиль рождения", "context": {"conversation_stage": "support"}},
    {"name": "ai_cost", "text": "Как вы минимизируете расходы OpenAI и используете кэш?", "context": {"product_code": "vip_all_reports"}},
    {"name": "unknown_safe", "text": "Абырвалг и непонятный вопрос", "context": {"conversation_stage": "unknown"}},
)


async def build_payload() -> dict[str, Any]:
    """Русский комментарий: построить JSON payload trace-примеров без внешних API."""

    from app.services.analysis.answer_trace import AnswerTraceService

    service = AnswerTraceService()
    traces = []
    for example in EXAMPLES:
        report = await service.trace(
            {
                "text": example["text"],
                "context": example.get("context") or {},
                "channel": "telegram",
                "allow_external_ai": False,
            }
        )
        data = report.to_dict()
        data["name"] = example["name"]
        traces.append(data)
    return {
        "schema_version": 1,
        "stage": "7.14",
        "example_count": len(traces),
        "all_ai_free": not any(item.get("ai_used") for item in traces),
        "all_sendable": all(item.get("plan", {}).get("should_send") for item in traces),
        "traces": traces,
    }


def build_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: собрать Markdown-документ для docs/ANSWER_TRACE_EXAMPLES.md."""

    lines = [
        "# Answer trace examples",
        "",
        "Документ показывает, как ASTRO AI объясняет выбор ответа без раскрытия персональных данных и без OpenAI-вызова.",
        "",
        f"- Stage: `{payload.get('stage')}`",
        f"- Примеров: `{payload.get('example_count')}`",
        f"- Все кейсы без AI: `{str(payload.get('all_ai_free')).lower()}`",
        f"- Все ответы отправляемые: `{str(payload.get('all_sendable')).lower()}`",
        "",
    ]
    for trace in payload.get("traces", []):
        plan = trace.get("plan") or {}
        lines.extend(
            [
                f"## {trace.get('name')}",
                "",
                f"- fingerprint: `{trace.get('text_fingerprint')}`",
                f"- intent: `{plan.get('intent')}`",
                f"- source: `{plan.get('source')}`",
                f"- ai_used: `{str(trace.get('ai_used')).lower()}`",
                f"- response_key: `{plan.get('response_key')}`",
                "",
                "| step | status | summary |",
                "| --- | --- | --- |",
            ]
        )
        for step in trace.get("steps", []):
            summary = str(step.get("summary") or "").replace("|", "\\|")
            lines.append(f"| `{step.get('name')}` | `{step.get('status')}` | {summary} |")
        lines.append("")
    lines.extend(
        [
            "## Проверка",
            "",
            "```bash",
            "python scripts/build_answer_trace_examples.py --check",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать JSON и Markdown trace-документы."""

    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(build_markdown(payload), encoding="utf-8")


async def amain(argv: list[str] | None = None) -> int:
    """Русский комментарий: async CLI entrypoint для генерации/проверки trace docs."""

    parser = argparse.ArgumentParser(description="Build/check answer trace examples.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    payload = await build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = build_markdown(payload)
    if args.check:
        if not payload.get("all_ai_free"):
            print("[answer-trace] AI was used in offline trace examples", file=sys.stderr)
            return 1
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[answer-trace] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[answer-trace] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(f"[answer-trace] in sync: examples={payload['example_count']} ai_free={payload['all_ai_free']}")
        return 0
    write_outputs(payload)
    print(f"[answer-trace] generated: examples={payload['example_count']} ai_free={payload['all_ai_free']}")
    return 0


def main() -> int:
    """Русский комментарий: синхронная точка входа для shell quality gates."""

    return asyncio.run(amain())


if __name__ == "__main__":
    raise SystemExit(main())
