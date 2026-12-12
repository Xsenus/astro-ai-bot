#!/usr/bin/env python
"""Русский комментарий: детерминированно расширяет локальную базу ответов Stage 7.11.

Скрипт добавляет готовые ответы для сценариев поддержки, продуктовых статусов и
астрологических вопросов. Он не вызывает OpenAI и нужен, чтобы база локальных
ответов покрывала больше свободных формулировок без сетевых запросов.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

CATALOG_PATH = Path("docs/response_catalog.json")
PRODUCTS = {
    "free_mini_report": "бесплатный мини-отчёт",
    "finance_report": "финансовый отчёт",
    "relationship_report": "отчёт об отношениях",
    "child_report": "детский отчёт",
    "solar_year_report": "солярный отчёт",
    "vip_all_reports": "VIP-пакет",
}
CHANNELS = ("telegram", "admin", "support")
INTENTS = (
    "onboarding",
    "birth_profile",
    "payment_pending",
    "payment_duplicate",
    "refund",
    "report_resend",
    "report_not_ready",
    "privacy_delete",
    "ai_cost",
    "cache_hit",
    "webhook_error",
    "staging_blocker",
)
STATUSES = ("draft", "pending_payment", "paid", "generating", "completed", "failed", "cancelled")
ISSUES = (
    "нет отчёта после оплаты",
    "повторная отправка PDF",
    "неверная дата рождения",
    "нет времени рождения",
    "город не найден",
    "двойное списание",
    "нужен возврат",
    "не проходит YooKassa webhook",
    "не проходит Prodamus signature",
    "Telegram Stars successful_payment",
    "ошибка PDF",
    "failed_quality_check",
    "дорогой OpenAI",
    "cache miss",
    "cache hit",
    "удаление данных",
    "анонимизация",
    "backup restore",
    "rollback",
    "docker healthcheck",
    "alembic migration",
    "staging check",
    "production secret",
    "admin login",
)
PHASES = ("принять обращение", "уточнить безопасные данные", "проверить статус", "дать следующий шаг")
TONES = ("кратко", "подробно", "для оператора")
ZODIACS = ("овен", "телец", "близнецы", "рак", "лев", "дева", "весы", "скорпион", "стрелец", "козерог", "водолей", "рыбы")
ASTRO_THEMES = (
    "деньги", "отношения", "карьера", "семья", "здоровые границы", "обучение", "переезд", "творчество", "дети", "привычки",
    "стресс", "уверенность", "коммуникация", "планирование", "самооценка", "партнёрство", "сезон года", "ретроградность", "лунный цикл", "соляр",
)
LEVELS = ("коротко", "развёрнуто", "без ИИ")


def _slug(value: str) -> str:
    """Русский комментарий: привести русский/латинский текст к безопасному ключу."""

    translit = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
    raw = "".join(translit.get(ch, ch) for ch in value.lower())
    return re.sub(r"[^a-z0-9]+", "_", raw).strip("_")


def _add(payload: dict, key: str, text: str, intent: str, patterns: list[str]) -> None:
    """Русский комментарий: добавить сообщение и intent, если ключа ещё нет."""

    messages = {item["key"] for item in payload["messages"]}
    intents = {item["intent"] for item in payload["intents"]}
    if key not in messages:
        payload["messages"].append({"key": key, "text": text})
    if intent not in intents:
        payload["intents"].append({"intent": intent, "response_key": key, "patterns": patterns})


def expand_payload(payload: dict) -> dict:
    """Русский комментарий: выполнить все Stage 7.11 расширения каталога."""

    for channel in CHANNELS:
        for intent in INTENTS:
            for product_code, product_name in PRODUCTS.items():
                for status in STATUSES:
                    key = f"stage711_scenario_{channel}_{intent}_{product_code}_{status}"
                    text = (
                        f"Сценарий {channel}: тема {intent}, продукт «{product_name}», статус {status}. "
                        "Ответьте локально: проверьте профиль, заказ, платёж и отчёт; не запрашивайте карту, токены или API-ключи. "
                        "OpenAI не нужен для этого ответа, используйте готовый сценарий и при необходимости поддержку."
                    )
                    pattern = rf"({re.escape(intent.replace('_', ' '))}|{re.escape(product_name)}).*({re.escape(status)}|статус|сценар)"
                    _add(payload, key, text, key, [pattern])

    for issue in ISSUES:
        for phase in PHASES:
            for tone in TONES:
                key = f"stage711_support_{_slug(issue)}_{_slug(phase)}_{_slug(tone)}"
                text = (
                    f"Поддержка ({tone}). Ситуация: {issue}. Шаг: {phase}. "
                    "Работайте по безопасному алгоритму: сверить bot_id/order_id/payment_id/report_id, не раскрывать секреты, "
                    "не запускать повторный OpenAI-запрос для resend/PDF rerender, фиксировать действие в admin logs."
                )
                _add(payload, key, text, key, [rf"({re.escape(issue)}).*({re.escape(phase)}|{re.escape(tone)})"])

    for zodiac in ZODIACS:
        for theme in ASTRO_THEMES:
            for level in LEVELS:
                key = f"stage711_astro_{_slug(zodiac)}_{_slug(theme)}_{_slug(level)}"
                text = (
                    f"Локальная астрологическая справка: {zodiac} и тема «{theme}» ({level}). "
                    "Используйте это как мягкую интерпретацию и навигацию по отчёту, а не как медицинский, юридический или финансовый прогноз. "
                    "Если нужен персональный PDF, сначала заполните профиль рождения и выберите продукт."
                )
                _add(payload, key, text, key, [rf"({re.escape(zodiac)}).*({re.escape(theme)}).*({re.escape(level)})"])

    payload["messages"] = sorted(payload["messages"], key=lambda item: item["key"])
    payload["intents"] = sorted(payload["intents"], key=lambda item: item["intent"])
    payload["message_count"] = len(payload["messages"])
    payload["intent_count"] = len(payload["intents"])
    payload["pattern_count"] = sum(len(item.get("patterns", [])) for item in payload["intents"])
    return payload


def main() -> int:
    """Русский комментарий: CLI-точка входа расширения JSON-каталога."""

    payload = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    before = (payload["message_count"], payload["intent_count"], payload["pattern_count"])
    payload = expand_payload(payload)
    CATALOG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    after = (payload["message_count"], payload["intent_count"], payload["pattern_count"])
    print(f"[stage7.11-catalog] expanded {before} -> {after}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
