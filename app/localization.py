"""Локальные переводы интерфейса без запросов к сторонним сервисам."""

import json
import re
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

LANGUAGES = {
    "ru": "Русский",
    "en": "English",
    "de": "Deutsch",
    "zh": "简体中文",
    "ja": "日本語",
    "fr": "Français",
    "es": "Español",
}
language = ContextVar("interface_language", default="ru")
LOCALES = Path(__file__).resolve().parent / "locales"
NOTICE = "Отчёты, образцы PDF и условия покупки пока на русском языке."


def locale(value: str | None, fallback: str = "ru") -> str:
    """Сопоставляет коды Telegram и браузера с поддерживаемыми языками."""
    code = (value or "").lower().replace("_", "-").split("-")[0]
    return code if code in LANGUAGES else fallback if fallback in LANGUAGES else "ru"


@lru_cache(maxsize=6)
def translations(code: str) -> dict[str, str]:
    """Загружает только разрешённый статический словарь."""
    if code not in LANGUAGES or code == "ru":
        return {}
    return json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))


def translate(text: str, code: str | None = None) -> str:
    """Переводит известные подписи целиком, оставляя суммы, команды и ссылки неизменными."""
    words = translations(code or language.get())
    if not words or not text:
        return text

    def label(part: str) -> str:
        """Отделяет значок кнопки и числовой суффикс от подписи."""
        value = part.strip()
        if not value:
            return part
        if value in words:
            return part.replace(value, words[value], 1)
        match = re.fullmatch(
            r"([^\w/]*)([А-Яа-яЁё].*?)(\s*[:…]?|\s+\d+[\d .]*\s*(?:₽|RUB|⭐|XTR)?)", value
        )
        if match and match[2] in words:
            return part.replace(match[2], words[match[2]], 1)
        return part

    return words.get(text) or "".join(
        label(part) for part in re.split(r"(\n+| · |(?<=[.!?]) +)", text)
    )
