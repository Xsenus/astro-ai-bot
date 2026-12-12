#!/usr/bin/env python
"""Русский комментарий: генерирует отчёт сравнения анализа с AI off/on.

Скрипт показывает, что базовые пользовательские вопросы закрываются локально без
OpenAI, а включение `allow_external_ai` не обходит runtime-защиту и quality gate.
Он не включает live API и не отправляет сетевые запросы.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DOCS = ROOT / "docs"
JSON_PATH = DOCS / "ai_toggle_comparison.json"
MD_PATH = DOCS / "AI_TOGGLE_COMPARISON.md"


def configure_safe_env() -> None:
    """Русский комментарий: гарантирует offline-first режим для генерации docs."""

    os.environ.setdefault("APP_ENV", "test")
    os.environ.setdefault("DEBUG", "true")
    os.environ.setdefault("AI_PROVIDER", "mock")
    os.environ.setdefault("ALLOW_LIVE_AI_CALLS", "false")
    os.environ.setdefault("ALLOW_LIVE_TELEGRAM_CALLS", "false")
    os.environ.setdefault("ALLOW_LIVE_PAYMENT_CALLS", "false")


async def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать JSON payload сравнения AI off/on."""

    configure_safe_env()
    from app.services.analysis.ai_toggle_comparison import AIToggleComparisonService

    service = AIToggleComparisonService()
    results = await service.compare_default_cases()
    rows = [result.to_dict() for result in results]
    return {
        "schema_version": 1,
        "stage": "7.15",
        "case_count": len(rows),
        "passed_count": sum(1 for row in rows if row["passed"]),
        "ai_used_count": sum(1 for row in rows if row["offline_ai_used"] or row["online_ai_used"]),
        "openai_required_count": sum(1 for row in rows if row["offline_openai_required"] or row["online_openai_required"]),
        "passed": all(row["passed"] for row in rows),
        "cases": rows,
    }


def render_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: собрать человекочитаемый отчёт сравнения AI off/on."""

    lines = [
        "# AI toggle comparison",
        "",
        "Документ показывает, как ASTRO AI отвечает на базовые обращения при `allow_external_ai=false` и `allow_external_ai=true`.",
        "Live OpenAI не включается этим тестом: runtime-флаги остаются безопасными.",
        "",
        "```text",
        f"cases:                {payload['case_count']}",
        f"passed:               {payload['passed_count']}/{payload['case_count']}",
        f"ai_used_count:        {payload['ai_used_count']}",
        f"openai_required_count:{payload['openai_required_count']}",
        "```",
        "",
        "| case | offline intent | online intent | offline source | online source | passed |",
        "|---|---|---|---|---|---:|",
    ]
    for row in payload["cases"]:
        lines.append(
            f"| `{row['case_id']}` | `{row['offline_intent']}` | `{row['online_intent']}` | "
            f"`{row['offline_source']}` | `{row['online_source']}` | `{str(row['passed']).lower()}` |"
        )
    lines.extend([
        "",
        "## Проверка",
        "",
        "```bash",
        "python scripts/build_ai_toggle_comparison.py --check",
        "```",
        "",
    ])
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать JSON и Markdown outputs."""

    DOCS.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(render_markdown(payload), encoding="utf-8")


async def async_main(argv: list[str] | None = None) -> int:
    """Русский комментарий: async entrypoint для build/check режима."""

    parser = argparse.ArgumentParser(description="Build/check AI toggle comparison docs.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    payload = await build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = render_markdown(payload)
    if args.check:
        if not payload.get("passed"):
            print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[ai-toggle] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[ai-toggle] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(f"[ai-toggle] passed: cases={payload['case_count']} ai_used={payload['ai_used_count']}")
        return 0
    write_outputs(payload)
    print(f"[ai-toggle] generated: cases={payload['case_count']} passed={payload['passed']}")
    return 0 if payload.get("passed") else 1


def main() -> int:
    """Русский комментарий: sync wrapper для CLI."""

    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
