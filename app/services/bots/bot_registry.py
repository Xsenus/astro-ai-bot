"""Русский комментарий: модуль `app/services/bots/bot_registry.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bot import Bot
from app.repositories.bots import BotRepository
from app.services.bots.telegram_settings import get_bot_webhook_secret, mask_token, normalize_username
from app.services.bots.token_crypto import TokenCrypto

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RegisteredBot:
    """Русский комментарий: класс `RegisteredBot` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    id: int
    slug: str
    name: str
    username: str | None
    token: str | None
    token_mask: str
    language: str
    brand_name: str
    status: str
    webhook_secret: str | None = None
    has_token: bool = False
    runtime_status: str = "loaded"
    runtime_error: str | None = None

    @property
    def safe_log_label(self) -> str:
        """Русский комментарий: функция `safe_log_label` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return f"bot_id={self.id} slug={self.slug} username={self.username or '-'}"


class BotRegistry:
    """Русский комментарий: класс `BotRegistry` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Runtime registry of active bots.

    It loads active bots from the database, decrypts tokens only in memory,
    indexes bots by id/slug/username/webhook secret, and never logs token values.
    Broken or incomplete bot records are marked as misconfigured instead of
    breaking other bots or the API/admin runtime.
    """

    def __init__(self, token_crypto: TokenCrypto | None = None):
        """Русский комментарий: функция `__init__` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.token_crypto = token_crypto or TokenCrypto()
        self._bots_by_id: dict[int, RegisteredBot] = {}
        self._bots_by_slug: dict[str, RegisteredBot] = {}
        self._bots_by_username: dict[str, RegisteredBot] = {}
        self._bots_by_webhook_secret: dict[str, RegisteredBot] = {}

    async def load_active_bots(self, session: AsyncSession) -> list[RegisteredBot]:
        """Русский комментарий: функция `load_active_bots` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.clear()
        repo = BotRepository(session)
        bots = await repo.list_active()
        registered: list[RegisteredBot] = []
        for bot in bots:
            registered_bot = await self._to_registered_bot(session, bot)
            self.register(registered_bot)
            registered.append(registered_bot)
        return registered

    async def load_bot(self, session: AsyncSession, bot_id: int) -> RegisteredBot | None:
        """Русский комментарий: функция `load_bot` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        bot = await BotRepository(session).get(bot_id)
        if bot is None or bot.status != "active":
            return None
        registered_bot = await self._to_registered_bot(session, bot)
        self.register(registered_bot)
        return registered_bot

    def clear(self) -> None:
        """Русский комментарий: функция `clear` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._bots_by_id.clear()
        self._bots_by_slug.clear()
        self._bots_by_username.clear()
        self._bots_by_webhook_secret.clear()

    def register(self, bot: RegisteredBot) -> None:
        """Русский комментарий: функция `register` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._bots_by_id[bot.id] = bot
        self._bots_by_slug[bot.slug] = bot
        if bot.username:
            self._bots_by_username[normalize_username(bot.username) or bot.username] = bot
        if bot.webhook_secret:
            self._bots_by_webhook_secret[bot.webhook_secret] = bot

    def get_by_id(self, bot_id: int) -> RegisteredBot | None:
        """Русский комментарий: функция `get_by_id` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._bots_by_id.get(bot_id)

    def get_by_slug(self, slug: str) -> RegisteredBot | None:
        """Русский комментарий: функция `get_by_slug` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._bots_by_slug.get(slug)

    def get_by_telegram_username(self, username: str | None) -> RegisteredBot | None:
        """Русский комментарий: функция `get_by_telegram_username` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        normalized = normalize_username(username)
        return self._bots_by_username.get(normalized or "")

    def get_by_webhook_secret(self, secret: str | None) -> RegisteredBot | None:
        """Русский комментарий: функция `get_by_webhook_secret` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not secret:
            return None
        return self._bots_by_webhook_secret.get(secret)

    def get_by_webhook_path(self, bot_id: int, secret: str | None = None) -> RegisteredBot | None:
        """Русский комментарий: функция `get_by_webhook_path` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        bot = self.get_by_id(bot_id)
        if bot is None:
            return None
        if secret is not None and bot.webhook_secret != secret:
            return None
        return bot

    def unregister(self, bot_id: int) -> None:
        """Русский комментарий: функция `unregister` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        bot = self._bots_by_id.pop(bot_id, None)
        if bot:
            self._bots_by_slug.pop(bot.slug, None)
            if bot.username:
                self._bots_by_username.pop(normalize_username(bot.username) or bot.username, None)
            if bot.webhook_secret:
                self._bots_by_webhook_secret.pop(bot.webhook_secret, None)

    async def _to_registered_bot(self, session: AsyncSession, bot: Bot) -> RegisteredBot:
        """Русский комментарий: функция `_to_registered_bot` в `app/services/bots/bot_registry.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        token: str | None = None
        token_mask = "—"
        has_token = bool(bot.telegram_token_encrypted)
        runtime_status = "loaded"
        runtime_error: str | None = None
        if bot.telegram_token_encrypted:
            try:
                token = self.token_crypto.decrypt(bot.telegram_token_encrypted)
                token_mask = mask_token(token)
                if not token:
                    runtime_status = "misconfigured"
                    runtime_error = "Telegram token decrypt returned an empty value."
            except Exception as exc:  # noqa: BLE001 - never reveal secret value
                token = None
                token_mask = "encrypted/invalid"
                runtime_status = "misconfigured"
                runtime_error = "Telegram token could not be decrypted."
                logger.warning("Could not decrypt Telegram token for bot_id=%s slug=%s: %s", bot.id, bot.slug, exc)
        else:
            runtime_status = "misconfigured"
            runtime_error = "Telegram token is not configured."
        return RegisteredBot(
            id=bot.id,
            slug=bot.slug,
            name=bot.name,
            username=normalize_username(bot.telegram_username),
            token=token,
            token_mask=token_mask,
            language=bot.default_language,
            brand_name=bot.brand_name,
            status=bot.status,
            webhook_secret=await get_bot_webhook_secret(session, bot_id=bot.id),
            has_token=has_token and bool(token),
            runtime_status=runtime_status,
            runtime_error=runtime_error,
        )
