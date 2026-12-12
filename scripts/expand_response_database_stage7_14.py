#!/usr/bin/env python
"""Русский комментарий: расширяет локальную БД ответов Stage 7.14.

Скрипт добавляет детерминированные prepared responses для пользовательских
формулировок, операционных ошибок и астрологических FAQ. Цель — закрыть больше
свободного текста локально, не отправляя неизвестные сообщения в OpenAI. Повторный
запуск идемпотентен: ключи и intent names не дублируются.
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

USER_MOODS: tuple[tuple[str, str], ...] = (
    ("anxious", "переживаю и хочу понять результат"),
    ("skeptical", "сомневаюсь и хочу объяснение без мистики"),
    ("hurry", "тороплюсь и хочу короткий ответ"),
    ("confused", "запутался в меню и шагах"),
    ("privacy", "беспокоюсь о персональных данных"),
    ("discount", "ищу скидку или промокод"),
    ("refund", "думаю о возврате"),
    ("data_error", "ошибся в дате или времени рождения"),
    ("gift", "хочу оформить отчёт в подарок"),
    ("compare", "хочу сравнить варианты отчётов"),
)

CHANNELS: tuple[tuple[str, str], ...] = (
    ("telegram", "Telegram"),
    ("admin", "админка"),
    ("support", "поддержка"),
)

COMPONENTS: tuple[tuple[str, str], ...] = (
    ("docker_compose", "docker compose"),
    ("app_container", "контейнер app"),
    ("postgres", "PostgreSQL"),
    ("redis", "Redis"),
    ("alembic", "Alembic"),
    ("pytest", "pytest"),
    ("pdf", "PDF generator"),
    ("storage", "storage/reports"),
    ("telegram_webhook", "Telegram webhook"),
    ("telegram_delivery", "Telegram delivery"),
    ("payment_webhook", "payment webhook"),
    ("mock_payment", "mock payment"),
    ("yookassa", "YooKassa"),
    ("prodamus", "Prodamus"),
    ("telegram_stars", "Telegram Stars"),
    ("openai_provider", "OpenAI provider"),
    ("ai_cache", "AI cache"),
    ("answer_quality", "answer quality gate"),
)

FAILURES: tuple[tuple[str, str], ...] = (
    ("config", "ошибка конфигурации"),
    ("timeout", "таймаут"),
    ("permission", "нет прав на файл или директорию"),
    ("connection", "нет соединения"),
    ("signature", "неверная подпись"),
    ("mismatch", "несовпадение amount/currency/bot_id"),
    ("duplicate", "повторное событие"),
    ("missing_env", "не хватает env-переменной"),
    ("health", "healthcheck не прошёл"),
    ("fallback", "включился fallback"),
    ("quality", "quality gate заблокировал ответ"),
    ("staging", "блокер staging validation"),
)

ASTRO_TERMS: tuple[tuple[str, str], ...] = (
    ("sun", "Солнце"),
    ("moon", "Луна"),
    ("ascendant", "асцендент"),
    ("mercury", "Меркурий"),
    ("venus", "Венера"),
    ("mars", "Марс"),
    ("jupiter", "Юпитер"),
    ("saturn", "Сатурн"),
    ("uranus", "Уран"),
    ("neptune", "Нептун"),
    ("pluto", "Плутон"),
    ("houses", "дома гороскопа"),
    ("aspects", "аспекты"),
    ("retrograde", "ретроградность"),
    ("elements", "стихии"),
    ("modalities", "кресты"),
    ("nodes", "лунные узлы"),
    ("solar", "соляр"),
    ("synastry", "синастрия"),
    ("transits", "транзиты"),
)

QUESTION_TYPES: tuple[tuple[str, str], ...] = (
    ("what", "что это значит"),
    ("why", "почему это важно"),
    ("how_report", "как это используется в отчёте"),
    ("accuracy", "насколько это точно"),
    ("no_birth_time", "что делать без точного времени рождения"),
)


def _load_payload() -> dict:
    """Русский комментарий: загрузить существующий JSON-каталог."""

    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _escape_words(*values: str) -> list[str]:
    """Русский комментарий: экранировать слова для безопасных regex-patterns."""

    return [re.escape(value.lower()) for value in values if value]


def _add_message(messages: dict[str, str], key: str, text: str) -> None:
    """Русский комментарий: добавить сообщение только если ключ ещё не занят."""

    messages.setdefault(key, text)


def _add_intent(intents: list[dict], existing: set[str], intent: str, response_key: str, patterns: Iterable[str]) -> None:
    """Русский комментарий: добавить intent rule идемпотентно."""

    if intent in existing:
        return
    intents.append({"intent": intent, "response_key": response_key, "patterns": [str(pattern) for pattern in patterns]})
    existing.add(intent)


def _product_mood_text(product_label: str, mood_label: str, channel_label: str, zodiac_label: str) -> str:
    """Русский комментарий: собрать ответ для продуктового пользовательского состояния."""

    return (
        f"Сценарий {channel_label}: {product_label}, знак/акцент: {zodiac_label}, запрос пользователя: {mood_label}. "
        "Сначала используем локальный каталог, статус заказа и готовый PDF. OpenAI не нужен для ответа на этот вопрос. "
        "Если вопрос связан с оплатой, персональными данными или ошибкой отчёта, проверь /my_reports или передай кейс в поддержку."
    )


def _ops_text(component_label: str, failure_label: str, audience_label: str) -> str:
    """Русский комментарий: собрать безопасный operational troubleshooting ответ."""

    return (
        f"Диагностика: {component_label}, симптом: {failure_label}, аудитория: {audience_label}. "
        "Порядок: 1) проверь безопасные health/status endpoints; 2) сравни bot_id/order_id/report_id; "
        "3) не раскрывай секреты в логах; 4) повторяй только идемпотентные операции; 5) staging-ready ставь только после Docker validation."
    )


def _astro_text(term_label: str, question_label: str, product_label: str) -> str:
    """Русский комментарий: собрать локальное объяснение астрологического термина."""

    return (
        f"{term_label}: {question_label}. В продукте «{product_label}» этот фактор используется как символический контекст, "
        "а не как медицинский, юридический или финансовый диагноз. При отсутствии точного времени рождения часть показателей может быть менее детальной."
    )


def expand_payload(payload: dict) -> dict:
    """Русский комментарий: добавить Stage 7.14 контент в payload каталога."""

    messages = {str(item["key"]): str(item["text"]) for item in payload.get("messages", [])}
    intents = list(payload.get("intents", []))
    existing_intents = {str(item["intent"]) for item in intents}

    # Русский комментарий: самый частый тревожный вопрос про Овна и финансы
    # должен срабатывать раньше общего finance_product, поэтому добавляем
    # приоритетное правило в начало списка intent rules.
    priority_key = "stage714_priority_aries_finance_anxious"
    _add_message(
        messages,
        priority_key,
        "Овен и финансовый отчёт: если ты переживаешь из-за денег или карьеры, начни с проверки профиля рождения и выбери финансовый отчёт. OpenAI не нужен: ответ берётся из локального каталога, а отчёт проходит quality-check и не обещает доход или точный финансовый результат.",
    )
    if priority_key not in existing_intents:
        intents.insert(
            0,
            {
                "intent": priority_key,
                "response_key": priority_key,
                "patterns": [
                    r"овен.*финансов(ый|ого|ом).*отч[её]т.*(переживаю|тревожно|страшно|волнуюсь)",
                    r"(переживаю|тревожно|страшно|волнуюсь).*овен.*финансов",
                ],
            },
        )
        existing_intents.add(priority_key)

    docker_priority_key = "stage714_priority_docker_compose_health_logs"
    _add_message(
        messages,
        docker_priority_key,
        "Docker Compose healthcheck падает: сначала проверь docker compose ps, затем docker compose logs app/postgres/redis и /health/db. Live OpenAI не нужен для этой диагностики; фиксируй stdout/stderr и исправляй только конкретную причину сбоя.",
    )
    if docker_priority_key not in existing_intents:
        intents.insert(
            1,
            {
                "intent": docker_priority_key,
                "response_key": docker_priority_key,
                "patterns": [
                    r"docker compose.*healthcheck.*(лог|logs|падает|ошибка)",
                    r"healthcheck.*docker compose.*(лог|logs|падает|ошибка)",
                ],
            },
        )
        existing_intents.add(docker_priority_key)

    for zodiac_key, zodiac_label in ZODIACS:
        for product_key, product_label in PRODUCTS:
            for mood_key, mood_label in USER_MOODS:
                for channel_key, channel_label in CHANNELS:
                    key = f"stage714_{zodiac_key}_{product_key}_{mood_key}_{channel_key}"
                    _add_message(messages, key, _product_mood_text(product_label, mood_label, channel_label, zodiac_label))
                    tokens = _escape_words(zodiac_label, product_label, mood_label.split()[0], channel_label)
                    _add_intent(
                        intents,
                        existing_intents,
                        key,
                        key,
                        [
                            rf"({tokens[0]}).*(?:{tokens[1]}).*(?:{tokens[2]})",
                            rf"(?:{tokens[2]}).*(?:{tokens[1]}|{tokens[0]})",
                        ],
                    )

    audiences = (("admin", "администратор"), ("support", "поддержка"), ("developer", "разработчик"), ("user", "пользователь"))
    for component_key, component_label in COMPONENTS:
        for failure_key, failure_label in FAILURES:
            for audience_key, audience_label in audiences:
                key = f"stage714_ops_{component_key}_{failure_key}_{audience_key}"
                _add_message(messages, key, _ops_text(component_label, failure_label, audience_label))
                component, failure = _escape_words(component_label, failure_label)
                _add_intent(
                    intents,
                    existing_intents,
                    key,
                    key,
                    [rf"({component}).*({failure}|ошиб|проблем)", rf"({failure}).*({component}|{re.escape(audience_label)})"],
                )

    for term_key, term_label in ASTRO_TERMS:
        for question_key, question_label in QUESTION_TYPES:
            for product_key, product_label in PRODUCTS:
                key = f"stage714_astro_{term_key}_{question_key}_{product_key}"
                _add_message(messages, key, _astro_text(term_label, question_label, product_label))
                term, question = _escape_words(term_label, question_label)
                _add_intent(
                    intents,
                    existing_intents,
                    key,
                    key,
                    [rf"({term}).*({question}|знач|важн|точн)", rf"({question}).*({term}|{re.escape(product_label.lower())})"],
                )

    exported_intents = [
        {"intent": str(item["intent"]), "response_key": str(item["response_key"]), "patterns": [str(pattern) for pattern in item.get("patterns", [])]}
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
    """Русский комментарий: CLI entrypoint для расширения Stage 7.14 БД ответов."""

    payload = _load_payload()
    expanded = expand_payload(payload)
    CATALOG_PATH.write_text(json.dumps(expanded, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        "[stage7.14-catalog] "
        f"messages={expanded['message_count']} intents={expanded['intent_count']} patterns={expanded['pattern_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
