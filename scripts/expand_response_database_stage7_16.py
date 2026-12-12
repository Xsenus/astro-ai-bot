#!/usr/bin/env python
"""Русский комментарий: расширяет локальную БД ответов Stage 7.16.

Скрипт добавляет детерминированные ответы для contract-suite, операторских
плейбуков и астро-сценариев. Он идемпотентен: повторный запуск не создаёт дубли
по ключам сообщений и именам intent rules. Live OpenAI, Telegram и платежи не
вызываются.
"""

from __future__ import annotations

import argparse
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

CONTRACT_TOPICS: tuple[tuple[str, str], ...] = (
    ("payment_pending", "оплата прошла, но отчёт не найден"),
    ("duplicate_charge", "двойное списание или повторный webhook"),
    ("report_resend", "повторная отправка PDF без новой AI-генерации"),
    ("privacy_delete", "удаление и анонимизация персональных данных"),
    ("ai_cost_cache", "минимизация OpenAI через кэш и локальные ответы"),
    ("docker_health_db", "Docker health/db и миграции"),
    ("yookassa_signature", "YooKassa webhook signature 403"),
    ("prodamus_failed", "Prodamus failed payment"),
    ("telegram_stars_pdf", "Telegram Stars и доставка PDF"),
    ("child_safety", "безопасность детского отчёта"),
)

AUDIENCES: tuple[tuple[str, str], ...] = (
    ("user", "пользователь"),
    ("support", "поддержка"),
    ("admin", "администратор"),
    ("developer", "разработчик"),
    ("owner", "владелец продукта"),
    ("operator", "оператор"),
)

TONES: tuple[tuple[str, str], ...] = (
    ("short", "кратко"),
    ("calm", "спокойно"),
    ("technical", "технически"),
    ("step_by_step", "пошагово"),
)

STAGES: tuple[tuple[str, str], ...] = (
    ("before_action", "до действия"),
    ("during_action", "во время проверки"),
    ("after_success", "после успешной проверки"),
    ("after_error", "после ошибки"),
    ("manual_review", "при ручном review"),
)

COMPONENTS: tuple[tuple[str, str], ...] = (
    ("telegram_runtime", "Telegram runtime"),
    ("telegram_webhook", "Telegram webhook"),
    ("telegram_delivery", "Telegram delivery"),
    ("payment_processing", "payment processing"),
    ("mock_payment", "mock payment"),
    ("yookassa", "YooKassa"),
    ("prodamus", "Prodamus"),
    ("telegram_stars", "Telegram Stars"),
    ("ai_provider", "AI provider"),
    ("ai_cache", "AI cache"),
    ("answer_quality", "answer quality gate"),
    ("response_catalog", "response catalog"),
    ("dynamic_answer", "dynamic answer builder"),
    ("pdf_renderer", "PDF renderer"),
    ("storage_reports", "storage/reports"),
    ("admin_panel", "admin panel"),
    ("postgres", "PostgreSQL"),
    ("redis", "Redis"),
    ("alembic", "Alembic"),
    ("docker_compose", "Docker Compose"),
    ("nginx", "Nginx"),
    ("backup_restore", "backup/restore"),
)

FAILURES: tuple[tuple[str, str], ...] = (
    ("missing_env", "не хватает env-переменной"),
    ("invalid_secret", "секрет неверный"),
    ("timeout", "таймаут"),
    ("connection_failed", "нет соединения"),
    ("permission_denied", "нет прав доступа"),
    ("invalid_signature", "неверная подпись"),
    ("duplicate_event", "дубликат события"),
    ("mismatch", "несовпадение суммы, валюты, order_id или bot_id"),
    ("quality_blocked", "quality gate заблокировал ответ"),
    ("cache_miss", "cache miss"),
    ("fallback", "включился fallback"),
    ("operator_needed", "нужна ручная проверка"),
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

ASTRO_TOPICS: tuple[tuple[str, str], ...] = (
    ("sun", "Солнце"),
    ("moon", "Луна"),
    ("ascendant", "асцендент"),
    ("venus", "Венера"),
    ("mars", "Марс"),
    ("jupiter", "Юпитер"),
    ("saturn", "Сатурн"),
    ("retrograde", "ретроградность"),
    ("transit", "транзит"),
    ("aspect", "аспект"),
    ("house", "дом гороскопа"),
    ("element", "стихия"),
)

LIFE_CONTEXTS: tuple[tuple[str, str], ...] = (
    ("career", "карьера"),
    ("money", "деньги"),
    ("relationship", "отношения"),
    ("family", "семья"),
    ("child", "ребёнок"),
    ("year", "годовой фокус"),
    ("stress", "стресс"),
    ("decision", "выбор"),
)


def _load_payload() -> dict:
    """Русский комментарий: загрузить response_catalog.json."""

    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _rx(*parts: str) -> str:
    """Русский комментарий: собрать простой regex из безопасно экранированных частей."""

    return ".*".join(re.escape(part.lower()) for part in parts if part)


def _add_message(messages: dict[str, str], key: str, text: str) -> None:
    """Русский комментарий: добавить сообщение без перезаписи ручных правок."""

    messages.setdefault(key, text)


def _add_intent(intents: list[dict], existing: set[str], intent: str, response_key: str, patterns: Iterable[str]) -> None:
    """Русский комментарий: добавить intent rule, если такого имени ещё нет."""

    if intent in existing:
        return
    intents.append({"intent": intent, "response_key": response_key, "patterns": [str(pattern) for pattern in patterns]})
    existing.add(intent)


def expand_payload(payload: dict) -> dict:
    """Русский комментарий: добавить Stage 7.16 knowledge blocks в каталог."""

    messages = {str(item["key"]): str(item["text"]) for item in payload.get("messages", [])}
    intents = list(payload.get("intents", []))
    existing = {str(item["intent"]) for item in intents}

    for topic_code, topic_label in CONTRACT_TOPICS:
        for audience_code, audience_label in AUDIENCES:
            for tone_code, tone_label in TONES:
                for stage_code, stage_label in STAGES:
                    key = f"stage716_contract_{topic_code}_{audience_code}_{tone_code}_{stage_code}"
                    text = (
                        f"{topic_label}: ответ для роли {audience_label}, тон {tone_label}, этап {stage_label}. "
                        "Сначала проверь локальный статус заказа/платежа/отчёта, затем предложи безопасное действие. "
                        "OpenAI для этого сценария не требуется; если данных не хватает, передай кейс в поддержку без раскрытия секретов."
                    )
                    _add_message(messages, key, text)
                    _add_intent(
                        intents,
                        existing,
                        f"stage716_contract_{topic_code}_{audience_code}_{tone_code}_{stage_code}",
                        key,
                        [
                            _rx(topic_label.split()[0], audience_label, stage_label.split()[0]),
                            _rx(topic_code.replace("_", " "), tone_label),
                        ],
                    )

    for component_code, component_label in COMPONENTS:
        for failure_code, failure_label in FAILURES:
            for audience_code, audience_label in AUDIENCES:
                key = f"stage716_runbook_{component_code}_{failure_code}_{audience_code}"
                text = (
                    f"{component_label}: {failure_label}. Для роли {audience_label} безопасный порядок такой: "
                    "1) зафиксировать точную команду и статус; 2) проверить env/config без вывода секретов; "
                    "3) сверить idempotency и bot_id; 4) повторить только конкретный шаг; 5) при риске данных передать оператору. "
                    "Генеративный AI не нужен для первичной диагностики."
                )
                _add_message(messages, key, text)
                _add_intent(
                    intents,
                    existing,
                    f"stage716_runbook_{component_code}_{failure_code}_{audience_code}",
                    key,
                    [
                        _rx(component_label, failure_label.split()[0]),
                        _rx(component_code.replace("_", " "), failure_code.replace("_", " ")),
                    ],
                )

    for zodiac_code, zodiac_label in ZODIACS:
        for topic_code, topic_label in ASTRO_TOPICS:
            for life_code, life_label in LIFE_CONTEXTS:
                for product_code, product_label in PRODUCTS:
                    key = f"stage716_astro_{zodiac_code}_{topic_code}_{life_code}_{product_code}"
                    text = (
                        f"{zodiac_label} + {topic_label} в теме «{life_label}» для продукта «{product_label}»: "
                        "используй это как мягкий символический ориентир, а не как диагноз, гарантию или фатальный прогноз. "
                        "Если нужен персональный отчёт, сначала проверь профиль рождения и готовый PDF; OpenAI вызывается только по явной политике и после cache miss."
                    )
                    _add_message(messages, key, text)
                    _add_intent(
                        intents,
                        existing,
                        f"stage716_astro_{zodiac_code}_{topic_code}_{life_code}_{product_code}",
                        key,
                        [
                            _rx(zodiac_label, topic_label, life_label),
                            _rx(zodiac_code, topic_code, life_code),
                        ],
                    )

    payload["messages"] = [{"key": key, "text": messages[key]} for key in sorted(messages)]
    payload["intents"] = intents
    payload["message_count"] = len(payload["messages"])
    payload["intent_count"] = len(payload["intents"])
    payload["pattern_count"] = sum(len(item.get("patterns", [])) for item in payload["intents"])
    return payload


def main() -> int:
    """Русский комментарий: CLI entrypoint расширения/проверки каталога Stage 7.16."""

    parser = argparse.ArgumentParser(description="Expand/check Stage 7.16 local response database.")
    parser.add_argument("--check", action="store_true", help="fail if response_catalog.json is not already expanded")
    args = parser.parse_args()
    original_text = CATALOG_PATH.read_text(encoding="utf-8")
    payload = expand_payload(json.loads(original_text))
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if original_text != encoded:
            print("[stage7.16-response-db] response_catalog.json is not fully expanded", file=sys.stderr)
            return 1
        print(
            "[stage7.16-response-db] in sync: "
            f"messages={payload['message_count']} intents={payload['intent_count']} patterns={payload['pattern_count']}"
        )
        return 0
    CATALOG_PATH.write_text(encoded, encoding="utf-8")
    print(
        "[stage7.16-response-db] expanded: "
        f"messages={payload['message_count']} intents={payload['intent_count']} patterns={payload['pattern_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
