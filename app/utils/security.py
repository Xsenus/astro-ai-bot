"""Русский комментарий: модуль `app/utils/security.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import hashlib
import secrets


def sha256_hex(value: str) -> str:
    """Русский комментарий: функция `sha256_hex` в `app/utils/security.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return hashlib.sha256(value.encode()).hexdigest()


def verify_secret(value: str, expected: str) -> bool:
    """Русский комментарий: функция `verify_secret` в `app/utils/security.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return secrets.compare_digest(value or "", expected or "")


def mask_secret(value: str | None, visible: int = 4) -> str | None:
    """Русский комментарий: функция `mask_secret` в `app/utils/security.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not value:
        return None
    if len(value) <= visible:
        return "*" * len(value)
    return f"{value[:visible]}…{'*' * 8}"
