#!/usr/bin/env python
"""Русский комментарий: расширяет локальную базу ответов Stage 7.13.

Скрипт добавляет детерминированные ответы для operational-analysis сценариев:
компонент системы × тип проблемы × аудитория × тон. Это снижает вероятность
unknown fallback и помогает поддержке отвечать без OpenAI. Повторный запуск
идемпотентен: уже существующие ключи не дублируются.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "docs" / "response_catalog.json"

COMPONENTS: tuple[tuple[str, str], ...] = (
    ("telegram_runtime", "Telegram runtime"),
    ("telegram_webhook", "Telegram webhook"),
    ("payment_processing", "обработка платежей"),
    ("yookassa", "YooKassa"),
    ("prodamus", "Prodamus"),
    ("telegram_stars", "Telegram Stars"),
    ("ai_provider", "AI provider"),
    ("ai_cache", "AI cache"),
    ("report_pdf", "PDF отчёт"),
    ("report_quality", "quality check отчёта"),
    ("admin_panel", "админка"),
    ("docker_runtime", "Docker runtime"),
    ("postgres", "PostgreSQL"),
    ("redis", "Redis"),
    ("alembic", "Alembic миграции"),
    ("storage", "storage директория"),
    ("backup_restore", "backup/restore"),
    ("privacy", "privacy/anonymization"),
)

PROBLEMS: tuple[tuple[str, str], ...] = (
    ("not_started", "не стартует"),
    ("timeout", "таймаут"),
    ("permission_denied", "нет прав доступа"),
    ("invalid_signature", "неверная подпись"),
    ("missing_env", "не хватает env-переменной"),
    ("duplicate_event", "повторное событие"),
    ("idempotency_check", "проверка идемпотентности"),
    ("fallback_used", "использован fallback"),
    ("health_failed", "healthcheck падает"),
    ("manual_review", "нужна ручная проверка"),
    ("safe_retry", "безопасный повтор"),
    ("staging_blocker", "блокер staging validation"),
)

AUDIENCES: tuple[tuple[str, str], ...] = (
    ("user", "пользователь"),
    ("support", "поддержка"),
    ("admin", "администратор"),
    ("developer", "разработчик"),
)

TONES: tuple[tuple[str, str], ...] = (
    ("short", "кратко"),
    ("detailed", "подробно"),
)


def _load_payload() -> dict:
    """Русский комментарий: загрузить JSON-каталог как обычный dict."""

    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _message_text(component_label: str, problem_label: str, audience_label: str, tone_label: str) -> str:
    """Русский комментарий: собрать безопасный prepared-response без секретов."""

    base = (
        f"Сценарий: {component_label}, проблема: {problem_label}, аудитория: {audience_label}. "
        "Сначала проверь локальные статусы, логи без секретов и идемпотентность. "
        "Live Telegram, live payments и live OpenAI не включай для диагностики без отдельного решения."
    )
    if tone_label == "подробно":
        return (
            base
            + " Алгоритм: 1) определить bot_id/order_id/report_id, если они есть; "
            "2) проверить безопасный status endpoint или admin detail; "
            "3) повторить только идемпотентный шаг; 4) если причина не ясна, передать кейс оператору."
        )
    return base + " При сомнении передай кейс в поддержку и не раскрывай технические секреты."


def _patterns(component_label: str, problem_label: str, audience_label: str) -> list[str]:
    """Русский комментарий: создать regex-patterns через re.escape, чтобы избежать битых правил."""

    component = re.escape(component_label.lower())
    problem = re.escape(problem_label.lower())
    audience = re.escape(audience_label.lower())
    return [
        rf"({component}).*({problem}|ошибка|проблема)",
        rf"({problem}).*({component}|{audience})",
    ]


def expand_payload(payload: dict) -> dict:
    """Русский комментарий: добавить Stage 7.13 сообщения и intent-правила идемпотентно."""

    messages = {str(item["key"]): str(item["text"]) for item in payload.get("messages", [])}
    existing_intents = {str(item["intent"]) for item in payload.get("intents", [])}
    intents = list(payload.get("intents", []))
    for component_key, component_label in COMPONENTS:
        for problem_key, problem_label in PROBLEMS:
            for audience_key, audience_label in AUDIENCES:
                for tone_key, tone_label in TONES:
                    key = f"stage713_{component_key}_{problem_key}_{audience_key}_{tone_key}"
                    messages.setdefault(key, _message_text(component_label, problem_label, audience_label, tone_label))
                    intent_name = key
                    if intent_name not in existing_intents:
                        intents.append(
                            {
                                "intent": intent_name,
                                "response_key": key,
                                "patterns": _patterns(component_label, problem_label, audience_label),
                            }
                        )
                        existing_intents.add(intent_name)
    exported_intents = [
        {
            "intent": str(item["intent"]),
            "response_key": str(item["response_key"]),
            "patterns": [str(pattern) for pattern in item.get("patterns", [])],
        }
        for item in intents
    ]
    return {
        "schema_version": payload.get("schema_version", 1),
        "default_unknown_response_key": payload.get("default_unknown_response_key", "unknown_command"),
        "message_count": len(messages),
        "intent_count": len(exported_intents),
        "pattern_count": sum(len(item["patterns"]) for item in exported_intents),
        "messages": [{"key": key, "text": messages[key]} for key in sorted(messages)],
        "intents": exported_intents,
    }


def main() -> int:
    """Русский комментарий: CLI entrypoint для расширения локальной базы ответов."""

    payload = _load_payload()
    expanded = expand_payload(payload)
    CATALOG_PATH.write_text(json.dumps(expanded, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        "[stage7.13-catalog] "
        f"messages={expanded['message_count']} intents={expanded['intent_count']} patterns={expanded['pattern_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
