#!/usr/bin/env python
"""Русский комментарий: генерирует аудит полноты локальной базы ответов.

Аудит проверяет, что response catalog содержит ключевые продуктовые, астрологические,
операционные, privacy и AI-cost темы. Скрипт не вызывает внешние API и не работает
с пользовательскими данными.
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
JSON_PATH = DOCS / "response_database_completeness.json"
MD_PATH = DOCS / "RESPONSE_DATABASE_COMPLETENESS.md"

from app.services.analysis.response_database_completeness import ResponseDatabaseCompletenessService


def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать JSON payload аудита полноты."""

    return ResponseDatabaseCompletenessService().evaluate().to_dict()


def render_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: собрать Markdown-отчёт по полноте базы."""

    lines = [
        "# Аудит полноты локальной базы ответов",
        "",
        "Документ показывает, что response catalog покрывает обязательные темы для offline-first поддержки без OpenAI.",
        "",
        "```text",
        f"messages:       {payload['message_count']}",
        f"intents:        {payload['intent_count']}",
        f"patterns:       {payload['pattern_count']}",
        f"covered topics: {payload['covered_topics']}/{payload['topic_count']}",
        f"passed:         {str(payload['passed']).lower()}",
        "```",
        "",
        "| topic | covered | required | missing | passed |",
        "|---|---:|---:|---|---:|",
    ]
    for topic in payload["topics"]:
        missing = ", ".join(topic["missing_items"]) or "—"
        lines.append(
            f"| `{topic['topic']}` | `{topic['covered_count']}` | `{topic['required_count']}` | {missing} | `{str(topic['passed']).lower()}` |"
        )
    lines.extend([
        "",
        "## Проверка",
        "",
        "```bash",
        "python scripts/build_response_database_completeness.py --check",
        "```",
        "",
    ])
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any]) -> None:
    """Русский комментарий: записать Markdown/JSON аудит."""

    DOCS.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MD_PATH.write_text(render_markdown(payload), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Русский комментарий: CLI entrypoint для генерации/проверки completeness-аудита."""

    parser = argparse.ArgumentParser(description="Build/check response database completeness docs.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    payload = build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    markdown = render_markdown(payload)
    if args.check:
        if not payload.get("passed"):
            print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            print(f"[response-db-completeness] {JSON_PATH} is out of sync", file=sys.stderr)
            return 1
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            print(f"[response-db-completeness] {MD_PATH} is out of sync", file=sys.stderr)
            return 1
        print(f"[response-db-completeness] passed: topics={payload['covered_topics']}/{payload['topic_count']}")
        return 0
    write_outputs(payload)
    print(f"[response-db-completeness] generated: passed={payload['passed']}")
    return 0 if payload.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
