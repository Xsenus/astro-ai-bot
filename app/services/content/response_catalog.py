"""Русский комментарий: модуль `app/services/content/response_catalog.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path
from typing import Any, ParamSpec, TypeVar

from app.services.runtime_index import runtime_index

DEFAULT_UNKNOWN_RESPONSE_KEY = "unknown_command"
SCHEMA_VERSION = 1
_LOOKUP_PARAMETERS = ParamSpec("_LOOKUP_PARAMETERS")
_LOOKUP_RESULT = TypeVar("_LOOKUP_RESULT")
_ANSWER_WORKERS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="astro-answers")


async def run_catalog_lookup(
    function: Callable[_LOOKUP_PARAMETERS, _LOOKUP_RESULT], /,
    *args: _LOOKUP_PARAMETERS.args, **kwargs: _LOOKUP_PARAMETERS.kwargs,
) -> _LOOKUP_RESULT:
    """Оставляет цикл Telegram и общий пул I/O свободными во время поиска ответа."""
    lookup = partial(copy_context().run, function, *args, **kwargs)
    return await asyncio.get_running_loop().run_in_executor(_ANSWER_WORKERS, lookup)


@lru_cache(maxsize=8192)
def compile_catalog_pattern(pattern: str) -> re.Pattern[str] | None:
    """Компилирует правило для общего кэша точного и мягкого поиска."""
    try:
        return re.compile(pattern, flags=re.IGNORECASE | re.UNICODE)
    except re.error:
        return None


@lru_cache(maxsize=65_536)
def _catalog_pattern_error(pattern: str) -> str | None:
    """Хранит результат проверки шаблона без хранения скомпилированного regex."""
    try:
        re.compile(pattern, flags=re.IGNORECASE | re.UNICODE)
    except re.error as exc:
        return str(exc)
    return None


def invalid_catalog_patterns(entries: Iterable[tuple[str, str]]) -> Iterator[tuple[str, str, str]]:
    """Проверяет каждый шаблон один раз и сообщает об ошибке у каждого правила."""
    checked: dict[str, str | None] = {}
    for intent, pattern in entries:
        if pattern not in checked:
            checked[pattern] = _catalog_pattern_error(pattern)
        if (error := checked[pattern]) is not None:
            yield intent, pattern, error


# Minimal built-in fallback used only if docs/response_catalog.json is absent.
_BUILTIN_MESSAGES: dict[str, str] = {
    "unknown_command": (
        "Я могу помочь с профилем рождения, отчётами, оплатой и повторной отправкой PDF. "
        "Используй /start, /profile, /reports, /my_reports или /support."
    ),
    "faq_payment_pending": (
        "Если оплата прошла, но отчёт ещё не пришёл, подожди несколько минут и проверь /my_reports. "
        "Если отчёта нет, напиши в поддержку и укажи номер заказа."
    ),
    "faq_report_resend": "Готовые отчёты можно повторно получить через /my_reports. Повторная отправка не запускает новую AI-генерацию.",
    "faq_ai_privacy": (
        "По умолчанию live OpenAI отключён. Сначала используются локальные ответы, шаблоны и кэш. "
        "Если внешний AI когда-либо включат отдельно, в запрос не нужно отправлять платёжные данные или Telegram-токен."
    ),
}
_BUILTIN_INTENTS: list[dict[str, Any]] = [
    {"intent": "payment_pending", "response_key": "faq_payment_pending", "patterns": [r"оплат.*(нет|не приш|жду|где)"]},
    {"intent": "report_resend", "response_key": "faq_report_resend", "patterns": [r"(пришли|отправь).*(pdf|отчет|отчёт|еще|ещё)"]},
    {"intent": "ai_privacy", "response_key": "faq_ai_privacy", "patterns": [r"(openai|gpt|ии|ai).*(данн|хран|отправ)"]},
]


@dataclass(frozen=True)
class ResponseMessage:
    """Русский комментарий: класс `ResponseMessage` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    key: str
    text: str


@dataclass(frozen=True)
class IntentRuleExport:
    """Русский комментарий: класс `IntentRuleExport` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    intent: str
    response_key: str
    patterns: list[str]


class ResponseCatalog:
    """Русский комментарий: класс `ResponseCatalog` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Catalog of local, prepared responses.

    The catalog is loaded from docs/response_catalog.json when present so product
    teams can review/export it. The runtime path remains local and deterministic.
    """

    def __init__(self, messages: dict[str, str], intents: list[IntentRuleExport]):
        """Русский комментарий: функция `__init__` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.messages = dict(messages)
        self.intents = list(intents)

    @classmethod
    def load(cls, path: Path | None = None) -> "ResponseCatalog":
        """Русский комментарий: функция `load` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        source = path or Path("docs/response_catalog.json")
        if source.exists():
            payload = json.loads(source.read_text(encoding="utf-8"))
            messages = {str(item["key"]): str(item["text"]) for item in payload.get("messages", [])}
            intents = [
                IntentRuleExport(
                    intent=str(item["intent"]),
                    response_key=str(item["response_key"]),
                    patterns=[str(pattern) for pattern in item.get("patterns", [])],
                )
                for item in payload.get("intents", [])
            ]
            if DEFAULT_UNKNOWN_RESPONSE_KEY not in messages:
                messages[DEFAULT_UNKNOWN_RESPONSE_KEY] = _BUILTIN_MESSAGES[DEFAULT_UNKNOWN_RESPONSE_KEY]
            return cls(messages=messages, intents=intents)
        return cls(
            messages=_BUILTIN_MESSAGES,
            intents=[IntentRuleExport(**item) for item in _BUILTIN_INTENTS],
        )

    def get(self, key: str, **kwargs: Any) -> str:
        """Русский комментарий: функция `get` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        text = self.messages.get(key) or self.messages[DEFAULT_UNKNOWN_RESPONSE_KEY]
        try:
            return text.format(**kwargs)
        except Exception:
            return text

    def export_payload(self) -> dict[str, Any]:
        """Русский комментарий: функция `export_payload` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        messages = [{"key": key, "text": self.messages[key]} for key in sorted(self.messages)]
        intents = [
            {"intent": item.intent, "response_key": item.response_key, "patterns": item.patterns}
            for item in self.intents
        ]
        return {
            "schema_version": SCHEMA_VERSION,
            "default_unknown_response_key": DEFAULT_UNKNOWN_RESPONSE_KEY,
            "message_count": len(messages),
            "intent_count": len(intents),
            "pattern_count": sum(len(item["patterns"]) for item in intents),
            "messages": messages,
            "intents": intents,
        }


@lru_cache(maxsize=1)
def get_catalog() -> ResponseCatalog:
    """Русский комментарий: функция `get_catalog` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    archive = runtime_index()
    if archive is None:
        return ResponseCatalog.load()
    with archive.open("messages.jsonl") as stream:
        messages = dict(json.loads(line) for line in stream)
    # Повторяющиеся строки правил разделяют память. Текст сообщений не дублируется.
    strings = {k: k for k in messages}
    intents = []
    with archive.open("intents.jsonl") as stream:
        for line in stream:
            intent, key, patterns = json.loads(line)
            intents.append(IntentRuleExport(
                strings.setdefault(intent, intent), strings.setdefault(key, key),
                [strings.setdefault(p, p) for p in patterns],
            ))
    return ResponseCatalog(messages, intents)



def get_response_catalog() -> ResponseCatalog:
    """Русский комментарий: совместимый alias для явного получения каталога ответов."""
    return get_catalog()

def get_response(key: str, **kwargs: Any) -> str:
    """Русский комментарий: функция `get_response` в `app/services/content/response_catalog.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return get_catalog().get(key, **kwargs)
