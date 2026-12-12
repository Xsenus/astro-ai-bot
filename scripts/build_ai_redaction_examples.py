#!/usr/bin/env python
"""Русский комментарий: генерирует примеры redaction перед внешним AI.

Скрипт документирует, какие типы PII/секретов заменяются перед optional OpenAI
prompt. Он использует только синтетические значения, не вызывает сеть и работает в
режимах generate/check для local validation и CI.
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

from app.services.ai.redaction import AITextRedactor

JSON_PATH = ROOT / "docs" / "ai_redaction_examples.json"
MD_PATH = ROOT / "docs" / "AI_REDACTION_POLICY.md"

SAMPLES: tuple[dict[str, str], ...] = (
    {
        "case_id": "contact_and_birth_data",
        "text": "Пользователь test@example.com, телефон +7 999 123-45-67, дата 12.03.1990 и время 14:30.",
    },
    {
        "case_id": "telegram_and_openai_tokens",
        "text": "В логе встретились bot token 123456789:ABCdefGHIjklMNOpqrstUVWxyz1234567890 и ключ sk-1234567890abcdef.",
    },
    {
        "case_id": "database_and_fernet",
        "text": "DATABASE_URL=postgresql://user:pass@localhost/db TOKEN_ENCRYPTION_KEY=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
    },
    {
        "case_id": "url_secret_and_coordinates",
        "text": "Webhook https://example.test/callback?secret=abc123&token=xyz и координаты 55.7558, 37.6173.",
    },
)


def build_payload() -> dict[str, Any]:
    """Русский комментарий: собрать JSON-примеры редакции без live API."""

    redactor = AITextRedactor()
    cases = []
    for sample in SAMPLES:
        result = redactor.redact_text(sample["text"])
        cases.append(
            {
                "case_id": sample["case_id"],
                "redacted_text": result.redacted_text,
                "metadata": result.to_metadata(),
                "safe_for_external_ai": redactor.safe_for_external_ai(result.redacted_text),
            }
        )
    return {
        "schema_version": 1,
        "case_count": len(cases),
        "all_changed": all(case["metadata"]["changed"] for case in cases),
        "all_safe_after_redaction": all(case["safe_for_external_ai"] for case in cases),
        "cases": cases,
    }


def render_markdown(payload: dict[str, Any]) -> str:
    """Русский комментарий: отрисовать политику redaction в Markdown."""

    lines = [
        "# Политика redaction перед внешним AI",
        "",
        "Этот документ описывает Stage 7.16 слой защиты prompt-ов. Он нужен только для режима, когда внешний OpenAI-compatible provider явно включён. По умолчанию live OpenAI отключён, а пользовательские сообщения закрываются локальным каталогом, knowledge-base и dynamic answer builder.",
        "",
        "## Что заменяется",
        "",
        "```text",
        "OpenAI API keys",
        "Telegram bot tokens",
        "Fernet keys",
        "DATABASE_URL / Redis URL",
        "SECRET_KEY / ADMIN_PASSWORD / TOKEN_ENCRYPTION_KEY assignments",
        "email / phone",
        "точные даты и время рождения",
        "координаты",
        "URL с token/secret/password/signature query",
        "```",
        "",
        "## Проверенные synthetic examples",
        "",
        "| Case | Redactions | Safe after redaction |",
        "|---|---:|---:|",
    ]
    for case in payload["cases"]:
        counts = case["metadata"]["redaction_counts"]
        counts_text = ", ".join(f"{key}={value}" for key, value in sorted(counts.items()))
        lines.append(f"| `{case['case_id']}` | {counts_text} | `{str(case['safe_for_external_ai']).lower()}` |")
    lines.extend(
        [
            "",
            "## Контракт безопасности",
            "",
            "- Redaction не разрешает внешний AI сам по себе: решение остаётся за `AIExecutionDecisionService` и runtime settings.",
            "- В prompt уходит redacted-текст и счётчики замен, а не исходные секреты.",
            "- Если local intent или local knowledge нашли ответ, внешний AI не вызывается даже при `allow_external_ai=true`.",
            "- Этот документ пересобирается командой `python scripts/build_ai_redaction_examples.py` и проверяется в `validate_local.sh`.",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Русский комментарий: CLI entrypoint для генерации/check redaction docs."""

    parser = argparse.ArgumentParser(description="Build/check AI redaction examples.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = build_payload()
    encoded = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    markdown = render_markdown(payload)
    if args.check:
        if not JSON_PATH.exists() or JSON_PATH.read_text(encoding="utf-8") != encoded:
            raise SystemExit("docs/ai_redaction_examples.json is out of sync. Run: python scripts/build_ai_redaction_examples.py")
        if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != markdown:
            raise SystemExit("docs/AI_REDACTION_POLICY.md is out of sync. Run: python scripts/build_ai_redaction_examples.py")
        if not payload["all_safe_after_redaction"]:
            raise SystemExit("redaction examples are not safe after redaction")
        print(f"[ai-redaction] in sync: cases={payload['case_count']}")
        return 0
    JSON_PATH.write_text(encoded, encoding="utf-8")
    MD_PATH.write_text(markdown, encoding="utf-8")
    print(f"[ai-redaction] generated: cases={payload['case_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
