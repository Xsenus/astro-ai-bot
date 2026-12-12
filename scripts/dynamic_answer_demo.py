#!/usr/bin/env python
"""Русский комментарий: генерирует примеры динамических offline-ответов.

Скрипт показывает, как `DynamicAnswerBuilder` закрывает свободные формулировки
без OpenAI, если regex-каталог не дал точного intent. Документы используются как
readiness evidence и помогают оператору понять, почему ответ считается безопасным.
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

from app.services.analysis.dynamic_answer_builder import DynamicAnswerBuilder

JSON_PATH = ROOT / "docs" / "dynamic_answer_examples.json"
MD_PATH = ROOT / "docs" / "DYNAMIC_ANSWER_BUILDER.md"

EXAMPLES: tuple[tuple[str, dict[str, Any]], ...] = (
    ("YooKassa webhook 403 и подпись не проходит", {"conversation_stage": "support"}),
    ("Docker health/db падает после alembic upgrade", {"conversation_stage": "staging"}),
    ("как уменьшить расходы OpenAI и использовать cache", {"product_code": "vip_all_reports"}),
    ("у меня Овен и хочу финансовый отчёт без точного времени рождения", {"product_code": "finance_report"}),
    ("PDF отчёт готов но не отправился в Telegram", {"conversation_stage": "report_delivery"}),
    ("хочу удалить персональные данные и AI payloads", {"conversation_stage": "privacy"}),
)


def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать машинно-читаемый набор примеров."""

    builder = DynamicAnswerBuilder()
    cases: list[dict[str, Any]] = []
    for text, context in EXAMPLES:
        answer = builder.build(text, context=context)
        if answer is None:
            cases.append({"text": text, "matched": False})
            continue
        cases.append(
            {
                "text": text,
                "matched": True,
                "intent": answer.intent,
                "topic": answer.topic,
                "confidence": answer.confidence,
                "entities": answer.entities,
                "suggested_actions": list(answer.suggested_actions),
                "openai_used": False,
                "answer_preview": answer.answer_text[:260],
            }
        )
    return {
        "schema_version": "stage7.15.dynamic_answer_examples.v1",
        "case_count": len(cases),
        "matched_count": sum(1 for case in cases if case.get("matched")),
        "openai_used": False,
        "cases": cases,
    }


def build_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: собрать человекочитаемую документацию по динамическому builder."""

    lines = [
        "# Динамический локальный конструктор ответов",
        "",
        "`DynamicAnswerBuilder` используется после строгого regex-каталога и token-search базы знаний.",
        "Он не вызывает OpenAI: ответ собирается из локальных словарей сущностей и безопасных шаблонов.",
        "",
        "## Когда он нужен",
        "",
        "- пользователь написал свободную формулировку, которую не поймал точный intent;",
        "- в тексте есть продукт, провайдер, runtime-компонент, проблема, знак или астрологический термин;",
        "- нужно дать безопасный следующий шаг без сетевого AI-вызова;",
        "- нельзя подменять доменные решения фантазийным AI-ответом.",
        "",
        "## Правила безопасности",
        "",
        "- OpenAI не вызывается;",
        "- секреты и полные payloads не используются;",
        "- платежные решения остаются за payment processing service;",
        "- staging-ready не выставляется без Docker validation;",
        "- астрологические ответы формулируются как символический контекст, а не диагноз или гарантия.",
        "",
        "## Примеры",
        "",
    ]
    for case in payload["cases"]:
        lines.extend(
            [
                f"### {case['text']}",
                "",
                f"- matched: `{case.get('matched')}`",
                f"- intent: `{case.get('intent', '-')}`",
                f"- topic: `{case.get('topic', '-')}`",
                f"- confidence: `{case.get('confidence', 0)}`",
                f"- suggested_actions: `{', '.join(case.get('suggested_actions', []))}`",
                f"- preview: {case.get('answer_preview', '')}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Русский комментарий: CLI-точка генерации или проверки docs artefacts."""

    parser = argparse.ArgumentParser(description="Build/check dynamic answer examples.")
    parser.add_argument("--check", action="store_true", help="fail if generated docs are out of sync")
    args = parser.parse_args()
    payload = build_payload()
    encoded_json = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    encoded_md = build_markdown(payload)
    if args.check:
        if JSON_PATH.read_text(encoding="utf-8") != encoded_json:
            raise SystemExit(f"{JSON_PATH} is out of sync")
        if MD_PATH.read_text(encoding="utf-8") != encoded_md:
            raise SystemExit(f"{MD_PATH} is out of sync")
        print(f"[dynamic-answer-demo] in sync: cases={payload['case_count']} matched={payload['matched_count']}")
        return 0
    JSON_PATH.write_text(encoded_json, encoding="utf-8")
    MD_PATH.write_text(encoded_md, encoding="utf-8")
    print(f"[dynamic-answer-demo] generated cases={payload['case_count']} matched={payload['matched_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
