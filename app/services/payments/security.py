"""Русский комментарий: модуль `app/services/payments/security.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import hmac
import json
from hashlib import sha256
from typing import Any


def _stringify(value: Any) -> Any:
    """Русский комментарий: функция `_stringify` в `app/services/payments/security.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if isinstance(value, dict):
        return {str(key): _stringify(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [_stringify(item) for item in value]
    if value is None:
        return ""
    return str(value)


def canonical_json(payload: dict[str, Any], *, escape_slashes: bool = False) -> str:
    """Русский комментарий: функция `canonical_json` в `app/services/payments/security.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    prepared = _stringify(payload)
    dumped = json.dumps(prepared, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return dumped.replace("/", r"\/") if escape_slashes else dumped


def hmac_sha256_hex(payload: dict[str, Any] | str | bytes, secret: str, *, escape_slashes: bool = False) -> str:
    """Русский комментарий: функция `hmac_sha256_hex` в `app/services/payments/security.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if isinstance(payload, dict):
        message = canonical_json(payload, escape_slashes=escape_slashes).encode("utf-8")
    elif isinstance(payload, str):
        message = payload.encode("utf-8")
    else:
        message = payload
    return hmac.new(secret.encode("utf-8"), message, sha256).hexdigest()


def secure_compare(left: str | None, right: str | None) -> bool:
    """Русский комментарий: функция `secure_compare` в `app/services/payments/security.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not left or not right:
        return False
    left = left.removeprefix("sha256=")
    right = right.removeprefix("sha256=")
    return hmac.compare_digest(left, right)


def lowercase_headers(headers: dict[str, str]) -> dict[str, str]:
    """Русский комментарий: функция `lowercase_headers` в `app/services/payments/security.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return {str(key).lower(): str(value) for key, value in headers.items()}
