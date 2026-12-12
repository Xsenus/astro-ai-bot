"""Русский комментарий: модуль `app/services/admin/secrets.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import json
from typing import Any

from app.services.bots.token_crypto import TokenCrypto

SENSITIVE_KEYS = {"token", "secret", "secret_key", "webhook_secret", "payload_secret", "password", "key"}


def encrypt_json(payload: dict[str, Any] | None, crypto: TokenCrypto | None = None) -> str | None:
    """Русский комментарий: функция `encrypt_json` в `app/services/admin/secrets.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not payload:
        return None
    return (crypto or TokenCrypto()).encrypt(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def decrypt_json(encrypted: str | None, crypto: TokenCrypto | None = None) -> dict[str, Any]:
    """Русский комментарий: функция `decrypt_json` в `app/services/admin/secrets.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not encrypted:
        return {}
    raw = (crypto or TokenCrypto()).decrypt(encrypted)
    if not raw:
        return {}
    try:
        decoded = json.loads(raw)
        return decoded if isinstance(decoded, dict) else {}
    except json.JSONDecodeError:
        return {}


def mask_secret(value: str | None, *, visible: int = 4) -> str:
    """Русский комментарий: функция `mask_secret` в `app/services/admin/secrets.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not value:
        return "—"
    value = str(value)
    if len(value) <= visible:
        return "••••"
    return "••••" + value[-visible:]


def mask_encrypted_secret(value: str | None, crypto: TokenCrypto | None = None) -> str:
    """Русский комментарий: функция `mask_encrypted_secret` в `app/services/admin/secrets.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not value:
        return "—"
    try:
        return mask_secret((crypto or TokenCrypto()).decrypt(value))
    except Exception:
        return "•••• encrypted"


def mask_mapping(payload: dict[str, Any]) -> dict[str, Any]:
    """Русский комментарий: функция `mask_mapping` в `app/services/admin/secrets.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    masked: dict[str, Any] = {}
    for key, value in payload.items():
        key_lower = str(key).lower()
        if any(marker in key_lower for marker in SENSITIVE_KEYS):
            masked[key] = mask_secret(str(value) if value is not None else None)
        else:
            masked[key] = value
    return masked


def mask_encrypted_json(value: str | None, crypto: TokenCrypto | None = None) -> dict[str, Any]:
    """Русский комментарий: функция `mask_encrypted_json` в `app/services/admin/secrets.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return mask_mapping(decrypt_json(value, crypto))
