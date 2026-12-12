"""Русский комментарий: модуль `app/services/astro/timezone.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations


def infer_timezone(city: str | None, explicit_timezone: str | None = None) -> str:
    """Русский комментарий: функция `infer_timezone` в `app/services/astro/timezone.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if explicit_timezone:
        return explicit_timezone
    key = (city or "").strip().lower()
    if key in {"amsterdam", "амстердам", "berlin", "берлин"}:
        return "Europe/Amsterdam" if key in {"amsterdam", "амстердам"} else "Europe/Berlin"
    if key in {"london", "лондон"}:
        return "Europe/London"
    if key in {"москва", "moscow"}:
        return "Europe/Moscow"
    if key in {"санкт-петербург", "петербург", "saint petersburg"}:
        return "Europe/Moscow"
    if key in {"новосибирск", "novosibirsk", "искитим", "iskitim", "бердск", "berdsk"}:
        return "Asia/Novosibirsk"
    return "UTC"
