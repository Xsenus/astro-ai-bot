"""Русский комментарий: модуль `app/services/bots/token_crypto.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from base64 import urlsafe_b64encode
from hashlib import sha256

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


class TokenCrypto:
    """Русский комментарий: класс `TokenCrypto` в `app/services/bots/token_crypto.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Encrypts Telegram tokens and provider secrets before DB storage."""

    def __init__(self, key: str | None = None):
        """Русский комментарий: функция `__init__` в `app/services/bots/token_crypto.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raw_key = key or settings.token_encryption_key
        if raw_key and raw_key != "replace-with-fernet-key":
            self._fernet = Fernet(raw_key.encode())
        else:
            derived = urlsafe_b64encode(sha256(settings.secret_key.encode()).digest())
            self._fernet = Fernet(derived)

    def encrypt(self, value: str | None) -> str | None:
        """Русский комментарий: функция `encrypt` в `app/services/bots/token_crypto.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if value in (None, ""):
            return None
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, value: str | None) -> str | None:
        """Русский комментарий: функция `decrypt` в `app/services/bots/token_crypto.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if value in (None, ""):
            return None
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("Encrypted token cannot be decrypted with current TOKEN_ENCRYPTION_KEY") from exc
