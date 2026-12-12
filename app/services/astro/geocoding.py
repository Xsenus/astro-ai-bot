"""Русский комментарий: модуль `app/services/astro/geocoding.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

KNOWN_CITIES: dict[str, tuple[Decimal, Decimal]] = {
    "москва": (Decimal("55.755800"), Decimal("37.617300")),
    "санкт-петербург": (Decimal("59.934300"), Decimal("30.335100")),
    "amsterdam": (Decimal("52.367600"), Decimal("4.904100")),
    "амстердам": (Decimal("52.367600"), Decimal("4.904100")),
    "london": (Decimal("51.507400"), Decimal("-0.127800")),
    "berlin": (Decimal("52.520000"), Decimal("13.405000")),
}


def geocode_birth_city(city: str | None) -> dict[str, Any]:
    """Русский комментарий: функция `geocode_birth_city` в `app/services/astro/geocoding.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """MVP geocoder with safe mock fallback.

    TODO: replace with a real geocoding provider once API keys, caching and
    provider terms are configured. The fallback is intentionally explicit so the
    report does not claim professional calculation precision.
    """
    key = (city or "").strip().lower()
    lat, lon = KNOWN_CITIES.get(key, (Decimal("55.755800"), Decimal("37.617300")))
    return {
        "birth_city": city or "не указан",
        "latitude": lat,
        "longitude": lon,
        "source": "known_city_mock" if key in KNOWN_CITIES else "safe_mock_default",
    }
