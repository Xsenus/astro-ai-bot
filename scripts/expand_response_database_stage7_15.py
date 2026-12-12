#!/usr/bin/env python
"""Русский комментарий: расширяет локальную БД ответов Stage 7.15.

Скрипт добавляет дополнительные offline-first ответы для edge cases поддержки,
астрологических вопросов, режимов AI off/on и эксплуатационных ситуаций. Повторный
запуск идемпотентен: одинаковые ключи и intent names не дублируются.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CATALOG_PATH = ROOT / "docs" / "response_catalog.json"

PRODUCTS: tuple[tuple[str, str], ...] = (
    ("free_mini_report", "мини-отчёт"),
    ("finance_report", "финансовый отчёт"),
    ("relationship_report", "отчёт про отношения"),
    ("child_report", "детский отчёт"),
    ("solar_year_report", "соляр на год"),
    ("vip_all_reports", "VIP-пакет"),
)

ORDER_STATES: tuple[tuple[str, str], ...] = (
    ("new", "заказ создан"),
    ("pending_payment", "ожидает оплату"),
    ("paid", "оплачен"),
    ("completed", "завершён"),
    ("cancelled", "отменён"),
    ("failed", "ошибка обработки"),
    ("refunded", "возврат"),
    ("duplicate", "повторное событие"),
    ("mismatch", "несовпадение данных"),
    ("manual_review", "нужна ручная проверка"),
)

PERSONAS: tuple[tuple[str, str], ...] = (
    ("new_user", "новый пользователь"),
    ("returning_user", "вернувшийся пользователь"),
    ("anxious_user", "тревожный пользователь"),
    ("skeptical_user", "скептичный пользователь"),
    ("gift_buyer", "покупатель подарка"),
    ("admin_operator", "оператор админки"),
    ("support_agent", "сотрудник поддержки"),
    ("privacy_request", "запрос по персональным данным"),
)

CHANNELS: tuple[tuple[str, str], ...] = (
    ("telegram", "Telegram"),
    ("admin", "админка"),
    ("support", "поддержка"),
    ("docs", "документация"),
)

QUESTION_STAGES: tuple[tuple[str, str], ...] = (
    ("before_order", "до оформления заказа"),
    ("after_order", "после создания заказа"),
    ("after_payment", "после оплаты"),
    ("after_report", "после готовности отчёта"),
    ("error_state", "при ошибке"),
    ("privacy_state", "при запросе privacy"),
)

ZODIACS: tuple[tuple[str, str], ...] = (
    ("aries", "Овен"),
    ("taurus", "Телец"),
    ("gemini", "Близнецы"),
    ("cancer", "Рак"),
    ("leo", "Лев"),
    ("virgo", "Дева"),
    ("libra", "Весы"),
    ("scorpio", "Скорпион"),
    ("sagittarius", "Стрелец"),
    ("capricorn", "Козерог"),
    ("aquarius", "Водолей"),
    ("pisces", "Рыбы"),
)

PLANETS: tuple[tuple[str, str], ...] = (
    ("sun", "Солнце"),
    ("moon", "Луна"),
    ("mercury", "Меркурий"),
    ("venus", "Венера"),
    ("mars", "Марс"),
    ("jupiter", "Юпитер"),
    ("saturn", "Сатурн"),
    ("uranus", "Уран"),
    ("neptune", "Нептун"),
    ("pluto", "Плутон"),
)

HOUSES: tuple[tuple[str, str], ...] = tuple((f"house_{number}", f"{number} дом") for number in range(1, 13))

OPS_COMPONENTS: tuple[tuple[str, str], ...] = (
    ("docker", "Docker"),
    ("compose", "Docker Compose"),
    ("postgres", "PostgreSQL"),
    ("redis", "Redis"),
    ("alembic", "Alembic"),
    ("pytest", "pytest"),
    ("coverage", "coverage"),
    ("telegram_webhook", "Telegram webhook"),
    ("telegram_delivery", "Telegram delivery"),
    ("payment_webhook", "payment webhook"),
    ("yookassa", "YooKassa"),
    ("prodamus", "Prodamus"),
    ("telegram_stars", "Telegram Stars"),
    ("openai_provider", "OpenAI provider"),
    ("ai_cache", "AI cache"),
    ("pdf", "PDF"),
    ("storage", "storage"),
    ("admin", "admin panel"),
    ("nginx", "Nginx"),
    ("backup", "backup/restore"),
)

FAILURES: tuple[tuple[str, str], ...] = (
    ("missing_env", "не хватает env-переменной"),
    ("invalid_secret", "секрет задан неверно"),
    ("permission_denied", "нет прав на файл"),
    ("timeout", "таймаут"),
    ("connection_failed", "нет соединения"),
    ("invalid_signature", "неверная подпись"),
    ("duplicate_event", "дубликат события"),
    ("mismatch", "несовпадение данных"),
    ("fallback", "включился fallback"),
    ("manual_review", "нужна ручная проверка"),
)

TONES: tuple[tuple[str, str], ...] = (
    ("short", "кратко"),
    ("calm", "спокойно"),
    ("technical", "технически"),
    ("supportive", "поддерживающе"),
)

AI_MODES: tuple[tuple[str, str], ...] = (
    ("ai_disabled", "AI выключен"),
    ("ai_enabled_guarded", "AI разрешён, но guarded"),
    ("cache_hit", "cache hit"),
    ("cache_miss", "cache miss"),
    ("template_only", "только локальный шаблон"),
    ("quality_blocked", "quality gate заблокировал"),
)


def _load_payload() -> dict:
    """Русский комментарий: загрузить JSON-каталог из docs."""

    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _add_message(messages: dict[str, str], key: str, text: str) -> None:
    """Русский комментарий: добавить prepared message без дублей."""

    messages.setdefault(key, text)


def _add_intent(intents: list[dict], existing: set[str], intent: str, response_key: str, patterns: Iterable[str]) -> None:
    """Русский комментарий: добавить intent rule без дублей."""

    if intent in existing:
        return
    intents.append({"intent": intent, "response_key": response_key, "patterns": [str(pattern) for pattern in patterns]})
    existing.add(intent)


def _rx(*parts: str) -> str:
    """Русский комментарий: собрать безопасный regex из ключевых слов."""

    return ".*".join(re.escape(part.lower()) for part in parts if part)


def expand_payload(payload: dict) -> dict:
    """Русский комментарий: добавить Stage 7.15 ответы и intent rules."""

    messages = {str(item["key"]): str(item["text"]) for item in payload.get("messages", [])}
    intents = list(payload.get("intents", []))
    existing = {str(item["intent"]) for item in intents}

    # Русский комментарий: приоритетные правила идут с префиксом 000, потому что
    # часть генераторов сортирует catalog intent names. Они защищают golden-cases
    # от более общих правил по словам `failed` или `storage`.
    _add_message(
        messages,
        "stage715_priority_prodamus_failed_payment",
        "Prodamus failed: проверь provider_payment_id, raw_payload, webhook signature и статус order/payment. Пользователю покажи заказ и поддержку; OpenAI не нужен для диагностики неуспешной оплаты.",
    )
    _add_intent(
        intents,
        existing,
        "000_stage715_priority_payment_prodamus_failed",
        "stage715_priority_prodamus_failed_payment",
        [r"prodamus.*(failed|ошиб|не прош|плат[её]ж)", r"продамус.*(ошиб|не прош|failed)"],
    )
    _add_message(
        messages,
        "stage715_priority_pdf_storage_report",
        "PDF/storage: проверь ready-report, путь storage/reports, права на запись и PDF renderer. Если текст отчёта уже quality-approved, пересобирай только PDF и используй повторную отправку без нового AI-запроса.",
    )
    _add_intent(
        intents,
        existing,
        "000_stage715_priority_report_pdf_storage",
        "stage715_priority_pdf_storage_report",
        [r"pdf.*storage", r"storage/reports.*pdf", r"pdf.*не созда", r"отч[её]т.*storage"],
    )

    for product_code, product_label in PRODUCTS:
        for state_code, state_label in ORDER_STATES:
            for persona_code, persona_label in PERSONAS:
                for stage_code, stage_label in QUESTION_STAGES:
                    key = f"stage715_flow_{product_code}_{state_code}_{persona_code}_{stage_code}"
                    _add_message(
                        messages,
                        key,
                        (
                            f"Сценарий: {product_label}, состояние «{state_label}», аудитория «{persona_label}», этап «{stage_label}». "
                            "Сначала проверь bot_id, order/payment/report status и готовый PDF. OpenAI не нужен для статуса, повтора отправки, "
                            "privacy-запроса или диагностики оплаты. При чувствительном кейсе передай обращение оператору без раскрытия секретов."
                        ),
                    )
                    _add_intent(
                        intents,
                        existing,
                        key,
                        key,
                        [
                            _rx(product_label, state_label, persona_label),
                            _rx(product_label, stage_label, "что делать"),
                        ],
                    )

    for zodiac_code, zodiac_label in ZODIACS:
        for planet_code, planet_label in PLANETS:
            for house_code, house_label in HOUSES:
                key = f"stage715_astro_{zodiac_code}_{planet_code}_{house_code}"
                _add_message(
                    messages,
                    key,
                    (
                        f"{zodiac_label}, {planet_label}, {house_label}: локальное объяснение используется как символический контекст отчёта. "
                        "Это не медицинский, юридический или финансовый диагноз. Если время рождения неточное, детали домов и асцендента могут быть менее точными."
                    ),
                )
                _add_intent(
                    intents,
                    existing,
                    key,
                    key,
                    [_rx(zodiac_label, planet_label, house_label), _rx(planet_label, house_label, "что значит")],
                )

    for component_code, component_label in OPS_COMPONENTS:
        for failure_code, failure_label in FAILURES:
            for tone_code, tone_label in TONES:
                key = f"stage715_ops_{component_code}_{failure_code}_{tone_code}"
                _add_message(
                    messages,
                    key,
                    (
                        f"Диагностика {component_label}: {failure_label}. Формат ответа: {tone_label}. "
                        "Проверь безопасные health/status команды, не печатай секреты, не повторяй неидемпотентные операции и не ставь staging-ready без Docker validation."
                    ),
                )
                _add_intent(
                    intents,
                    existing,
                    key,
                    key,
                    [_rx(component_label, failure_label), _rx(component_label, tone_label, "ошибка")],
                )

    for mode_code, mode_label in AI_MODES:
        for product_code, product_label in PRODUCTS:
            for channel_code, channel_label in CHANNELS:
                key = f"stage715_ai_mode_{mode_code}_{product_code}_{channel_code}"
                _add_message(
                    messages,
                    key,
                    (
                        f"Режим AI: {mode_label}, продукт: {product_label}, канал: {channel_label}. "
                        "Локальный каталог, кэш, готовый отчёт и PDF-rerender всегда проверяются раньше внешнего AI. "
                        "OpenAI допустим только при явном allowlist, включённом live-флаге и отсутствии cache hit."
                    ),
                )
                _add_intent(
                    intents,
                    existing,
                    key,
                    key,
                    [_rx(mode_label, product_label), _rx("openai", product_label, channel_label)],
                )

    payload["messages"] = [{"key": key, "text": messages[key]} for key in sorted(messages)]
    priority_names = {"000_stage715_priority_payment_prodamus_failed", "000_stage715_priority_report_pdf_storage"}
    priority_intents = [item for item in intents if item.get("intent") in priority_names]
    regular_intents = [item for item in intents if item.get("intent") not in priority_names]
    payload["intents"] = [*priority_intents, *regular_intents]
    payload["message_count"] = len(payload["messages"])
    payload["intent_count"] = len(payload["intents"])
    payload["pattern_count"] = sum(len(item.get("patterns", [])) for item in payload["intents"])
    return payload


def main() -> int:
    """Русский комментарий: CLI entrypoint для Stage 7.15 expansion."""

    payload = expand_payload(_load_payload())
    CATALOG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"[stage7.15-catalog] messages={payload['message_count']} intents={payload['intent_count']} patterns={payload['pattern_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
