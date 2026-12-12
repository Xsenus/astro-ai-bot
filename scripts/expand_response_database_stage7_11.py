#!/usr/bin/env python
"""Русский комментарий: расширяет локальную БД ответов Stage 7.11 без OpenAI.

Скрипт детерминированно добавляет длинный хвост готовых ответов для частых
астрологических, платёжных, privacy, Docker/staging и support-сценариев. Он не
вызывает сеть и не меняет бизнес-логику: только обновляет `docs/response_catalog.json`,
чтобы runtime мог отвечать локально и уменьшать число обращений к OpenAI.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "docs" / "response_catalog.json"


@dataclass(frozen=True)
class GeneratedMessage:
    """Русский комментарий: одна подготовленная фраза для локального каталога."""

    key: str
    text: str


@dataclass(frozen=True)
class GeneratedIntent:
    """Русский комментарий: одно regex-правило, привязанное к подготовленному ответу."""

    intent: str
    response_key: str
    patterns: tuple[str, ...]


ZODIACS: tuple[tuple[str, str], ...] = (
    ("aries", "овен"),
    ("taurus", "телец"),
    ("gemini", "близнецы"),
    ("cancer", "рак"),
    ("leo", "лев"),
    ("virgo", "дева"),
    ("libra", "весы"),
    ("scorpio", "скорпион"),
    ("sagittarius", "стрелец"),
    ("capricorn", "козерог"),
    ("aquarius", "водолей"),
    ("pisces", "рыбы"),
)

PLANETS: tuple[tuple[str, str], ...] = (
    ("sun", "солнце"),
    ("moon", "луна"),
    ("mercury", "меркурий"),
    ("venus", "венера"),
    ("mars", "марс"),
    ("jupiter", "юпитер"),
    ("saturn", "сатурн"),
    ("uranus", "уран"),
    ("neptune", "нептун"),
    ("pluto", "плутон"),
)

PRODUCTS: tuple[tuple[str, str], ...] = (
    ("free_mini_report", "мини-отчёте"),
    ("finance_report", "финансовом отчёте"),
    ("relationship_report", "отчёте отношений"),
    ("child_report", "детском отчёте"),
    ("solar_year_report", "соляре"),
    ("vip_all_reports", "VIP-пакете"),
)

LIFE_AREAS: tuple[tuple[str, str, str], ...] = (
    ("career", "карьера", "делать акцент на роли, ответственности, темпе решений и рабочих привычках"),
    ("money", "деньги", "смотреть на финансовые привычки, риск, стабильность и способы планирования"),
    ("love", "любовь", "говорить о стиле близости, ожиданиях и экологичной коммуникации"),
    ("family", "семья", "учитывать эмоциональные потребности, границы и поддержку близких"),
    ("study", "обучение", "подсветить формат усвоения информации и дисциплину"),
    ("health_safe", "самочувствие", "давать только мягкие wellness-рекомендации без диагнозов и медицинских обещаний"),
    ("stress", "стресс", "помочь распознать перегрузку и выбрать спокойные действия"),
    ("creativity", "творчество", "найти форму самовыражения и регулярность практики"),
    ("relocation", "переезд", "обсудить адаптацию, ресурсы и осторожное планирование"),
    ("business", "бизнес", "смотреть на инициативу, партнёрства и контроль рисков"),
    ("parents", "родители", "сохранять уважительный тон и не давать фатальных прогнозов"),
    ("children", "дети", "говорить поддерживающе и без ярлыков для ребёнка"),
)

ASPECTS: tuple[tuple[str, str], ...] = (
    ("conjunction", "соединение"),
    ("sextile", "секстиль"),
    ("square", "квадрат"),
    ("trine", "трин"),
    ("opposition", "оппозиция"),
)

PAYMENT_PROVIDERS: tuple[tuple[str, str], ...] = (
    ("mock", "mock payment"),
    ("yookassa", "YooKassa"),
    ("prodamus", "Prodamus"),
    ("telegram_stars", "Telegram Stars"),
)

PAYMENT_STATES: tuple[tuple[str, str, str], ...] = (
    ("pending", "ожидает оплаты", "проверить страницу оплаты, статус provider и не создавать второй заказ"),
    ("succeeded", "успешно оплачен", "проверить idempotency, report generation и доставку PDF"),
    ("failed", "завершился ошибкой", "показать безопасный retry и support без повторного списания"),
    ("cancelled", "отменён", "разрешить новый заказ, но не считать старый оплаченным"),
    ("refunded", "возвращён", "обновить статус и объяснить сроки возврата у provider"),
    ("duplicate", "продублирован", "проверить provider_payment_id и не создавать второй отчёт"),
)

RUNTIME_COMPONENTS: tuple[tuple[str, str], ...] = (
    ("docker_build", "docker compose build"),
    ("docker_config", "docker compose config"),
    ("postgres", "PostgreSQL"),
    ("redis", "Redis"),
    ("alembic", "Alembic migrations"),
    ("pytest", "pytest внутри Docker"),
    ("health_db", "health/db"),
    ("smoke_api", "smoke_api.sh"),
    ("smoke_payment", "smoke_mock_payment.sh"),
    ("smoke_telegram", "smoke_telegram_flow.sh"),
    ("smoke_ai", "smoke_ai_report.sh"),
    ("playwright", "Playwright/Chromium"),
    ("pdf_storage", "storage/reports"),
    ("nginx", "Nginx reverse proxy"),
)

FAILURE_TYPES: tuple[tuple[str, str], ...] = (
    ("timeout", "таймаут"),
    ("permission", "ошибка прав доступа"),
    ("env", "ошибка env-переменных"),
    ("connection", "ошибка подключения"),
    ("migration", "ошибка миграции"),
    ("dependency", "ошибка зависимости"),
    ("signature", "ошибка подписи webhook"),
    ("idempotency", "ошибка идемпотентности"),
    ("storage", "ошибка storage"),
)

PRIVACY_TOPICS: tuple[tuple[str, str], ...] = (
    ("delete_data", "удаление персональных данных"),
    ("anonymize", "анонимизация пользователя"),
    ("ai_payload", "что отправляется во внешний AI"),
    ("payment_payload", "что хранится по платежу"),
    ("report_storage", "где лежит PDF отчёт"),
    ("admin_logs", "что пишется в admin logs"),
    ("backup", "как защищаются backup-файлы"),
    ("support", "что можно отправлять в поддержку"),
)

AI_TOPICS: tuple[tuple[str, str], ...] = (
    ("cache_hit", "AI cache hit"),
    ("cache_miss", "AI cache miss"),
    ("local_fallback", "локальный fallback без OpenAI"),
    ("openai_disabled", "OpenAI выключен"),
    ("openai_enabled", "OpenAI включён явно"),
    ("prompt_version", "версия промпта"),
    ("quality_failed", "quality check не пройден"),
    ("cost_limit", "лимит стоимости AI"),
    ("store_false", "store=false"),
    ("request_id", "request id provider-а"),
)


PRIORITY_INTENTS: tuple[GeneratedIntent, ...] = (
    GeneratedIntent(
        intent="stage711_priority_prodamus_failed",
        response_key="stage711_payment_provider_state_prodamus_failed",
        patterns=(r"\bprodamus\b.*(failed|ошиб|не\s*прош|отклон)", r"(failed|ошиб|не\s*прош|отклон).*\bprodamus\b"),
    ),
    GeneratedIntent(
        intent="stage711_priority_pdf_storage_report",
        response_key="faq_report_resend",
        patterns=(r"\bpdf\b.*(storage/reports|не\s*созд|не\s*собир|не\s*генер)", r"storage/reports.*\bpdf\b"),
    ),
)


def _slug(value: str) -> str:
    """Русский комментарий: привести служебный код к безопасному ключу каталога."""

    return re.sub(r"[^a-z0-9_]+", "_", value.lower()).strip("_")


def _message(key: str, text: str) -> GeneratedMessage:
    """Русский комментарий: создать сообщение с единым prefix Stage 7.11."""

    return GeneratedMessage(key=f"stage711_{_slug(key)}", text=text)


def _intent(intent: str, response_key: str, patterns: Iterable[str]) -> GeneratedIntent:
    """Русский комментарий: создать intent с уникальным именем и tuple regex-паттернов."""

    return GeneratedIntent(intent=f"stage711_{_slug(intent)}", response_key=response_key, patterns=tuple(patterns))


def build_stage711_entries() -> tuple[list[GeneratedMessage], list[GeneratedIntent]]:
    """Русский комментарий: собрать все новые prepared messages и intent rules Stage 7.11."""

    messages: list[GeneratedMessage] = []
    intents: list[GeneratedIntent] = []

    for zodiac_slug, zodiac_name in ZODIACS:
        for area_slug, area_name, advice in LIFE_AREAS:
            key = f"zodiac_life_{zodiac_slug}_{area_slug}"
            msg = _message(
                key,
                f"Для темы «{area_name}» знак {zodiac_name.title()} стоит читать как символический акцент: {advice}. "
                "Это не фатальный прогноз и не профессиональная консультация; точнее смотреть весь профиль рождения и выбранный отчёт.",
            )
            messages.append(msg)
            intents.append(
                _intent(
                    key,
                    msg.key,
                    (
                        rf"\b{re.escape(zodiac_name)}\b.*\b{re.escape(area_name)}\b",
                        rf"\b{re.escape(area_name)}\b.*\b{re.escape(zodiac_name)}\b",
                        rf"расскажи.*\b{re.escape(zodiac_name)}\b.*\b{re.escape(area_name)}\b",
                    ),
                )
            )

    for zodiac_slug, zodiac_name in ZODIACS:
        for planet_slug, planet_name in PLANETS:
            for product_code, product_label in PRODUCTS:
                key = f"zodiac_planet_product_{zodiac_slug}_{planet_slug}_{product_code}"
                msg = _message(
                    key,
                    f"В {product_label} сочетание «{planet_name.title()} и {zodiac_name.title()}» объясняется как одна часть карты, "
                    "а не как отдельный приговор. Локальная подсказка: сначала смотрим знак, затем дом, аспекты и общий контекст запроса.",
                )
                messages.append(msg)
                intents.append(
                    _intent(
                        key,
                        msg.key,
                        (
                            rf"\b{re.escape(planet_name)}\b.*\b{re.escape(zodiac_name)}\b.*{re.escape(product_code)}",
                            rf"\b{re.escape(zodiac_name)}\b.*\b{re.escape(planet_name)}\b.*(отчет|отчёт|разбор|{re.escape(product_label)})",
                        ),
                    )
                )

    for house in range(1, 13):
        for planet_slug, planet_name in PLANETS:
            for aspect_slug, aspect_name in ASPECTS:
                key = f"planet_house_aspect_{planet_slug}_house_{house}_{aspect_slug}"
                msg = _message(
                    key,
                    f"Связка «{planet_name.title()} в {house} доме и аспект {aspect_name}» читается через сферу дома, функцию планеты и напряжение/поддержку аспекта. "
                    "В ответе важно избегать фатализма: даём наблюдения, вопросы для самоанализа и мягкие действия.",
                )
                messages.append(msg)
                intents.append(
                    _intent(
                        key,
                        msg.key,
                        (
                            rf"\b{re.escape(planet_name)}\b.*\b{house}\s*(дом|доме)\b.*\b{re.escape(aspect_name)}\b",
                            rf"\b{re.escape(aspect_name)}\b.*\b{re.escape(planet_name)}\b.*\b{house}\s*(дом|доме)\b",
                        ),
                    )
                )


    for house in range(1, 13):
        for zodiac_slug, zodiac_name in ZODIACS:
            for product_code, product_label in PRODUCTS:
                key = f"zodiac_house_product_{zodiac_slug}_house_{house}_{product_code}"
                msg = _message(
                    key,
                    f"В {product_label} сочетание «{zodiac_name.title()} и {house} дом» раскрывает сферу жизни, где проявляется стиль знака. "
                    "Локальный ответ даёт ориентир, но финальная интерпретация должна учитывать планеты, аспекты и качество исходных данных рождения.",
                )
                messages.append(msg)
                intents.append(
                    _intent(
                        key,
                        msg.key,
                        (
                            rf"\b{re.escape(zodiac_name)}\b.*\b{house}\s*(дом|доме)\b.*{re.escape(product_code)}",
                            rf"\b{house}\s*(дом|доме)\b.*\b{re.escape(zodiac_name)}\b.*(отчет|отчёт|разбор|{re.escape(product_label)})",
                        ),
                    )
                )

    for provider_slug, provider_label in PAYMENT_PROVIDERS:
        for state_slug, state_text, action in PAYMENT_STATES:
            key = f"payment_provider_state_{provider_slug}_{state_slug}"
            msg = _message(
                key,
                f"Если {provider_label} показывает статус «{state_text}», безопасный алгоритм такой: {action}. "
                "Система должна сверить bot_id/order_id/amount/currency и не создавать повторный отчёт при duplicate webhook.",
            )
            messages.append(msg)
            intents.append(
                _intent(
                    key,
                    msg.key,
                    (
                        rf"{re.escape(provider_label.lower())}.*{re.escape(state_text.lower())}",
                        rf"{re.escape(state_text.lower())}.*{re.escape(provider_label.lower())}",
                        rf"{re.escape(provider_slug)}.*{re.escape(state_slug)}",
                    ),
                )
            )

    for component_slug, component_label in RUNTIME_COMPONENTS:
        for failure_slug, failure_label in FAILURE_TYPES:
            key = f"ops_failure_{component_slug}_{failure_slug}"
            msg = _message(
                key,
                f"Если на шаге «{component_label}» возникла проблема «{failure_label}», нужно зафиксировать точную команду, stdout/stderr, env без секретов и последний релевантный лог. "
                "Исправлять следует только конкретную причину падения, затем повторить staging_check.sh.",
            )
            messages.append(msg)
            intents.append(
                _intent(
                    key,
                    msg.key,
                    (
                        rf"{re.escape(component_label.lower())}.*{re.escape(failure_label.lower())}",
                        rf"{re.escape(failure_label.lower())}.*{re.escape(component_label.lower())}",
                        rf"{re.escape(component_slug)}.*{re.escape(failure_slug)}",
                    ),
                )
            )

    for privacy_slug, privacy_label in PRIVACY_TOPICS:
        for product_code, product_label in PRODUCTS:
            key = f"privacy_product_{privacy_slug}_{product_code}"
            msg = _message(
                key,
                f"Тема «{privacy_label}» для {product_label}: отвечаем локально, без OpenAI, не раскрываем токены/ключи и объясняем только безопасный порядок действий. "
                "Для удаления данных используется подтверждённая анонимизация, а готовые PDF/HTML доступны только через защищённые маршруты.",
            )
            messages.append(msg)
            intents.append(
                _intent(
                    key,
                    msg.key,
                    (
                        rf"{re.escape(privacy_label.lower())}.*{re.escape(product_code)}",
                        rf"{re.escape(product_label.lower())}.*{re.escape(privacy_label.lower())}",
                    ),
                )
            )

    for ai_slug, ai_label in AI_TOPICS:
        for product_code, product_label in PRODUCTS:
            key = f"ai_policy_{ai_slug}_{product_code}"
            msg = _message(
                key,
                f"Для {product_label} правило «{ai_label}»: сначала проверяем локальный ответ, существующий report и application cache. "
                "Внешний AI возможен только при явном allowlist, ALLOW_LIVE_AI_CALLS=true и cache miss; resend/PDF-rerender никогда не запускает новый AI-запрос.",
            )
            messages.append(msg)
            intents.append(
                _intent(
                    key,
                    msg.key,
                    (
                        rf"{re.escape(ai_label.lower())}.*{re.escape(product_code)}",
                        rf"{re.escape(product_label.lower())}.*{re.escape(ai_label.lower())}",
                    ),
                )
            )

    support_entries = (
        (
            "report_pdf_where",
            "Если ты ищешь PDF-отчёт, открой /my_reports: готовый файл можно отправить повторно без новой AI-генерации и без повторной оплаты. Если отчёта там нет после успешной оплаты, напиши в поддержку номер заказа.",
            (r"(где|найти|получить|не вижу|потерял).*(pdf|отчет|отчёт)", r"(pdf|отчет|отчёт).*(где|найти|получить|не приш|не вижу)", r"мой\s+pdf"),
        ),
        (
            "report_pdf_not_arrived",
            "Если PDF не пришёл после оплаты, сначала проверь /my_reports. Повторная отправка использует уже готовый report и не вызывает OpenAI заново. Если статус заказа оплачен, а файла нет, нужна поддержка с номером заказа.",
            (r"(оплатил|оплата прошла).*(pdf|отчет|отчёт).*(нет|не приш|не появился)", r"(pdf|отчет|отчёт).*(после оплаты).*(нет|не приш)",),
        ),
        (
            "support_unknown_safe",
            "Если вопрос не распознан локальной базой, система не отправляет его автоматически в OpenAI. Безопасный сценарий: показать меню, предложить /support и попросить номер заказа только если вопрос связан с оплатой или отчётом.",
            (r"непонятный вопрос поддержк", r"unknown.*support", r"не распознан.*openai"),
        ),
        (
            "ai_cost_reduce_cache",
            "Чтобы снизить расходы OpenAI, система сначала использует локальный каталог, затем existing report и application cache. Внешний AI разрешается только при ALLOW_LIVE_AI_CALLS=true, allowlist продукта и cache miss; повторная отправка PDF не вызывает OpenAI заново.",
            (r"(снизить|уменьшить|сократить|минимизировать).*(расход|стоимост|токен).*(openai|gpt|ии|ai|кэш|cache)", r"(openai|gpt|ии|ai).*(кэш|cache).*(расход|стоимост|токен)", r"(кэш|cache).*(openai|gpt|ии|ai).*(расход|стоимост|токен)"),
        ),
    )
    for entry_key, entry_text, entry_patterns in support_entries:
        msg = _message(entry_key, entry_text)
        messages.append(msg)
        intents.append(_intent(entry_key, msg.key, entry_patterns))

    return messages, intents


def load_payload(path: Path = CATALOG_PATH) -> dict[str, object]:
    """Русский комментарий: загрузить существующий JSON-каталог ответов."""

    return json.loads(path.read_text(encoding="utf-8"))


def apply_expansion(path: Path = CATALOG_PATH) -> dict[str, int]:
    """Русский комментарий: добавить Stage 7.11 записи идемпотентно и сохранить JSON."""

    payload = load_payload(path)
    messages = list(payload.get("messages", []))
    intents = list(payload.get("intents", []))
    existing_message_keys = {str(item.get("key")) for item in messages}
    existing_intents = {str(item.get("intent")) for item in intents}

    generated_messages, generated_intents = build_stage711_entries()
    added_messages = 0
    added_intents = 0

    for item in generated_messages:
        if item.key not in existing_message_keys:
            messages.append({"key": item.key, "text": item.text})
            existing_message_keys.add(item.key)
            added_messages += 1

    # Русский комментарий: priority-intents ставятся в начало, чтобы узкие
    # provider/PDF правила не перебивались более ранними общими ops-patterns.
    priority_payload = [
        {"intent": item.intent, "response_key": item.response_key, "patterns": list(item.patterns)}
        for item in PRIORITY_INTENTS
    ]
    existing_priority = {item["intent"] for item in priority_payload}
    intents = [item for item in intents if str(item.get("intent")) not in existing_priority]
    intents = [*priority_payload, *intents]
    existing_intents.update(existing_priority)

    for item in generated_intents:
        if item.intent not in existing_intents:
            intents.append({"intent": item.intent, "response_key": item.response_key, "patterns": list(item.patterns)})
            existing_intents.add(item.intent)
            added_intents += 1

    payload["messages"] = messages
    payload["intents"] = intents
    payload["message_count"] = len(messages)
    payload["intent_count"] = len(intents)
    payload["pattern_count"] = sum(len(item.get("patterns", [])) for item in intents)  # type: ignore[union-attr]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"added_messages": added_messages, "added_intents": added_intents, "message_count": len(messages), "intent_count": len(intents), "pattern_count": int(payload["pattern_count"])}


def main() -> int:
    """Русский комментарий: CLI-точка входа для расширения response catalog."""

    result = apply_expansion(CATALOG_PATH)
    print(
        "[stage7.11-catalog] "
        f"added_messages={result['added_messages']} added_intents={result['added_intents']} "
        f"messages={result['message_count']} intents={result['intent_count']} patterns={result['pattern_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
