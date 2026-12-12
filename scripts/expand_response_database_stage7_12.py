#!/usr/bin/env python
"""Русский комментарий: расширяет локальную БД ответов Stage 7.12.

Скрипт добавляет детерминированные ответы для качества, troubleshooting,
AI/offline-mode и support-сценариев. Он не вызывает сеть и не меняет бизнес-
логику: только пополняет `docs/response_catalog.json`, чтобы больше вопросов
закрывались локально без OpenAI.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "docs" / "response_catalog.json"


@dataclass(frozen=True)
class CatalogMessage:
    """Русский комментарий: одно локальное сообщение Stage 7.12."""

    key: str
    text: str


@dataclass(frozen=True)
class CatalogIntent:
    """Русский комментарий: одно локальное intent-правило Stage 7.12."""

    intent: str
    response_key: str
    patterns: tuple[str, ...]


PRODUCTS: tuple[tuple[str, str], ...] = (
    ("free_mini_report", "мини-отчёт"),
    ("finance_report", "финансовый отчёт"),
    ("relationship_report", "отчёт отношений"),
    ("child_report", "детский отчёт"),
    ("solar_year_report", "соляр"),
    ("vip_all_reports", "VIP-пакет"),
)
CHANNELS: tuple[tuple[str, str], ...] = (("telegram", "Telegram"), ("admin", "админке"), ("support", "поддержке"))
QUALITY_STATES: tuple[tuple[str, str], ...] = (
    ("passed", "quality check пройден"),
    ("warning", "есть предупреждения quality check"),
    ("failed_quality_check", "quality check не пройден"),
    ("pdf_failed", "PDF не собран, но текст отчёта сохранён"),
    ("cache_hit", "использован готовый AI cache"),
    ("cache_miss", "готового AI cache не найдено"),
)
OPERATIONS: tuple[tuple[str, str], ...] = (
    ("docker_config", "docker compose config"),
    ("docker_build", "docker compose build"),
    ("postgres_start", "запуск PostgreSQL"),
    ("redis_start", "запуск Redis"),
    ("alembic_upgrade", "alembic upgrade head"),
    ("seed", "python -m app.seed"),
    ("pytest_docker", "pytest внутри Docker"),
    ("health", "health endpoint"),
    ("health_db", "health/db"),
    ("smoke_api", "smoke_api.sh"),
    ("smoke_payment", "smoke_mock_payment.sh"),
    ("smoke_telegram", "smoke_telegram_flow.sh"),
    ("smoke_ai", "smoke_ai_report.sh"),
    ("nginx", "Nginx reverse proxy"),
    ("backup", "backup_postgres.sh"),
    ("restore", "restore_postgres.sh"),
    ("pdf", "PDF renderer"),
    ("storage", "storage/reports"),
)
FAILURES: tuple[tuple[str, str, str], ...] = (
    ("timeout", "таймаут", "увеличить timeout только после проверки логов и состояния контейнера"),
    ("permission", "ошибка прав", "проверить владельца volume и права на storage/backups"),
    ("env", "ошибка env", "сверить .env с .env.staging.example и не включать live-флаги"),
    ("dependency", "ошибка зависимости", "исправлять requirements/Dockerfile, а не бизнес-логику"),
    ("connection", "ошибка подключения", "проверить hostname compose service и readiness postgres/redis"),
    ("signature", "ошибка подписи", "сравнить webhook secret и payload без логирования секрета"),
    ("idempotency", "ошибка идемпотентности", "проверить повторный webhook и уникальность report/order flow"),
    ("data_mismatch", "несовпадение данных", "сверить bot_id, order_id, amount, currency и product_code"),
)
AI_MODES: tuple[tuple[str, str], ...] = (
    ("offline", "без OpenAI"),
    ("hybrid", "hybrid с локальным ответом первым"),
    ("openai_allowed", "OpenAI явно разрешён"),
    ("openai_disabled", "OpenAI выключен настройками"),
    ("cache_first", "cache-first"),
    ("fallback_local", "локальный fallback после ошибки AI"),
)
SUPPORT_TONES: tuple[tuple[str, str], ...] = (
    ("calm", "спокойно и без давления"),
    ("technical", "технически и по шагам"),
    ("brief", "коротко для Telegram"),
    ("admin", "с деталями для администратора"),
)


def _slug(value: str) -> str:
    """Русский комментарий: привести фрагмент ключа к безопасному slug."""

    return re.sub(r"[^a-z0-9_]+", "_", value.lower()).strip("_")


def _message(key: str, text: str) -> CatalogMessage:
    """Русский комментарий: создать сообщение Stage 7.12 с единым prefix."""

    return CatalogMessage(key=f"stage712_{_slug(key)}", text=text)


def _intent(intent: str, response_key: str, patterns: Iterable[str]) -> CatalogIntent:
    """Русский комментарий: создать intent Stage 7.12 с tuple patterns."""

    return CatalogIntent(intent=f"stage712_{_slug(intent)}", response_key=response_key, patterns=tuple(patterns))


def build_entries() -> tuple[list[CatalogMessage], list[CatalogIntent]]:
    """Русский комментарий: построить новые ответы и regex-правила Stage 7.12."""

    messages: list[CatalogMessage] = []
    intents: list[CatalogIntent] = []
    for product_code, product_label in PRODUCTS:
        for state_code, state_label in QUALITY_STATES:
            for channel_code, channel_label in CHANNELS:
                key = f"quality_{product_code}_{state_code}_{channel_code}"
                msg = _message(
                    key,
                    f"Сценарий качества для «{product_label}» в канале {channel_label}: {state_label}. "
                    "Сначала проверяем существующий отчёт, кэш, PDF-файл и статус quality check. "
                    "Новый OpenAI-вызов не нужен для resend, повторной проверки статуса или пересборки PDF.",
                )
                messages.append(msg)
                intents.append(
                    _intent(
                        key,
                        msg.key,
                        (
                            rf"{re.escape(product_label)}.*{re.escape(state_label.split()[0])}.*{re.escape(channel_label.lower())}",
                            rf"{re.escape(channel_label.lower())}.*{re.escape(product_label)}.*(quality|кеш|кэш|pdf|отчет|отчёт)",
                        ),
                    )
                )
    for operation_code, operation_label in OPERATIONS:
        for failure_code, failure_label, advice in FAILURES:
            for tone_code, tone_label in SUPPORT_TONES:
                key = f"ops_{operation_code}_{failure_code}_{tone_code}"
                msg = _message(
                    key,
                    f"Если шаг «{operation_label}» дал сбой типа «{failure_label}», отвечаем {tone_label}: "
                    f"зафиксировать точную команду, stdout/stderr и затем {advice}. "
                    "Не добавлять новые фичи и не включать live Telegram/payments/OpenAI до зелёной проверки.",
                )
                messages.append(msg)
                intents.append(
                    _intent(
                        key,
                        msg.key,
                        (
                            rf"{re.escape(operation_label.lower())}.*{re.escape(failure_label)}",
                            rf"{re.escape(failure_label)}.*{re.escape(operation_label.lower())}",
                            rf"{operation_code}.*{failure_code}",
                        ),
                    )
                )
    for ai_mode_code, ai_mode_label in AI_MODES:
        for product_code, product_label in PRODUCTS:
            for tone_code, tone_label in SUPPORT_TONES:
                key = f"ai_mode_{ai_mode_code}_{product_code}_{tone_code}"
                msg = _message(
                    key,
                    f"Режим анализа «{ai_mode_label}» для продукта «{product_label}»: отвечаем {tone_label}. "
                    "Алгоритм: local intent → локальная база знаний → scenario matrix → quality audit. "
                    "Внешний AI допустим только при явном allow_external_ai и ALLOW_LIVE_AI_CALLS=true.",
                )
                messages.append(msg)
                intents.append(
                    _intent(
                        key,
                        msg.key,
                        (
                            rf"{re.escape(ai_mode_label.lower())}.*{re.escape(product_label)}",
                            rf"{re.escape(product_label)}.*(openai|ии|ai|кеш|кэш|fallback|offline|hybrid)",
                            rf"{ai_mode_code}.*{product_code}",
                        ),
                    )
                )
    return messages, intents


def load_payload() -> dict[str, object]:
    """Русский комментарий: прочитать текущий JSON-каталог."""

    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def apply_entries(payload: dict[str, object], messages: list[CatalogMessage], intents: list[CatalogIntent]) -> bool:
    """Русский комментарий: идемпотентно добавить entries и вернуть факт изменений."""

    changed = False
    message_list = list(payload.get("messages") or [])
    intent_list = list(payload.get("intents") or [])
    message_keys = {str(item.get("key")) for item in message_list if isinstance(item, dict)}
    intent_keys = {str(item.get("intent")) for item in intent_list if isinstance(item, dict)}
    for msg in messages:
        if msg.key not in message_keys:
            message_list.append({"key": msg.key, "text": msg.text})
            message_keys.add(msg.key)
            changed = True
    for rule in intents:
        if rule.intent not in intent_keys:
            intent_list.append({"intent": rule.intent, "response_key": rule.response_key, "patterns": list(rule.patterns)})
            intent_keys.add(rule.intent)
            changed = True
    payload["messages"] = sorted(message_list, key=lambda item: str(item["key"]))
    payload["intents"] = intent_list
    payload["message_count"] = len(message_list)
    payload["intent_count"] = len(intent_list)
    payload["pattern_count"] = sum(len(item.get("patterns", [])) for item in intent_list if isinstance(item, dict))
    return changed


def main() -> int:
    """Русский комментарий: CLI entrypoint для расширения локальной БД ответов."""

    if not CATALOG_PATH.exists():
        print(f"{CATALOG_PATH} not found", file=sys.stderr)
        return 1
    payload = load_payload()
    messages, intents = build_entries()
    changed = apply_entries(payload, messages, intents)
    CATALOG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"[stage7.12 catalog] changed={changed} messages={payload['message_count']} "
        f"intents={payload['intent_count']} patterns={payload['pattern_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
