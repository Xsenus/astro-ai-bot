"""Русский комментарий: модуль `app/services/bots/telegram_settings.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.bot import Bot, BotSetting
from app.services.bots.token_crypto import TokenCrypto

TELEGRAM_WEBHOOK_SECRET_KEY = "telegram_webhook_secret_encrypted"
TELEGRAM_LAST_RUNTIME_ERROR_KEY = "telegram_last_runtime_error"
TELEGRAM_LAST_UPDATE_AT_KEY = "telegram_last_update_at"


def normalize_username(username: str | None) -> str | None:
    """Русский комментарий: функция `normalize_username` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not username:
        return None
    normalized = username.strip().lstrip("@").lower()
    return normalized or None


def mask_token(token: str | None) -> str:
    """Русский комментарий: функция `mask_token` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not token:
        return "—"
    if len(token) <= 8:
        return "••••"
    return f"{token[:4]}••••{token[-4:]}"


def mask_secret(secret: str | None) -> str:
    """Русский комментарий: функция `mask_secret` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not secret:
        return "not set"
    if len(secret) <= 8:
        return "••••"
    return f"{secret[:3]}••••{secret[-3:]}"


def generate_webhook_secret() -> str:
    """Русский комментарий: функция `generate_webhook_secret` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return secrets.token_urlsafe(32)


async def get_bot_setting(session: AsyncSession, *, bot_id: int, key: str) -> BotSetting | None:
    """Русский комментарий: функция `get_bot_setting` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return (
        await session.execute(
            select(BotSetting).where(BotSetting.bot_id == bot_id, BotSetting.key == key).limit(1)
        )
    ).scalar_one_or_none()


async def set_bot_setting(session: AsyncSession, *, bot_id: int, key: str, value: str | None) -> BotSetting:
    """Русский комментарий: функция `set_bot_setting` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await get_bot_setting(session, bot_id=bot_id, key=key)
    if setting is None:
        setting = BotSetting(bot_id=bot_id, key=key, value=value)
        session.add(setting)
    else:
        setting.value = value
    await session.flush()
    return setting


async def get_bot_webhook_secret(session: AsyncSession, *, bot_id: int) -> str:
    """Русский комментарий: функция `get_bot_webhook_secret` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await get_bot_setting(session, bot_id=bot_id, key=TELEGRAM_WEBHOOK_SECRET_KEY)
    if setting and setting.value:
        try:
            decrypted = TokenCrypto().decrypt(setting.value)
            if decrypted:
                return decrypted
        except Exception:
            # Backward-compatible fallback if an earlier version stored plain text.
            return setting.value
    return settings.telegram_webhook_secret


async def set_bot_webhook_secret(session: AsyncSession, *, bot_id: int, secret: str | None = None) -> str:
    """Русский комментарий: функция `set_bot_webhook_secret` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    new_secret = secret or generate_webhook_secret()
    await set_bot_setting(
        session,
        bot_id=bot_id,
        key=TELEGRAM_WEBHOOK_SECRET_KEY,
        value=TokenCrypto().encrypt(new_secret),
    )
    return new_secret


async def get_bot_runtime_error(session: AsyncSession, *, bot_id: int) -> str | None:
    """Русский комментарий: функция `get_bot_runtime_error` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await get_bot_setting(session, bot_id=bot_id, key=TELEGRAM_LAST_RUNTIME_ERROR_KEY)
    return setting.value if setting else None


async def set_bot_runtime_error(session: AsyncSession, *, bot_id: int, error: str | None) -> None:
    """Русский комментарий: функция `set_bot_runtime_error` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await set_bot_setting(session, bot_id=bot_id, key=TELEGRAM_LAST_RUNTIME_ERROR_KEY, value=error or "")


async def mark_bot_update_processed(session: AsyncSession, *, bot_id: int) -> None:
    """Русский комментарий: функция `mark_bot_update_processed` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await set_bot_setting(
        session,
        bot_id=bot_id,
        key=TELEGRAM_LAST_UPDATE_AT_KEY,
        value=datetime.now(UTC).isoformat(),
    )


async def get_bot_last_update_at(session: AsyncSession, *, bot_id: int) -> str | None:
    """Русский комментарий: функция `get_bot_last_update_at` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await get_bot_setting(session, bot_id=bot_id, key=TELEGRAM_LAST_UPDATE_AT_KEY)
    return setting.value if setting and setting.value else None


@dataclass(frozen=True)
class TelegramRuntimeInfo:
    """Русский комментарий: класс `TelegramRuntimeInfo` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot_id: int
    has_token: bool
    token_mask: str
    webhook_url: str
    webhook_url_with_secret: str
    webhook_secret_mask: str
    polling_allowed: bool
    webhook_enabled: bool
    live_calls_allowed: bool
    delivery_enabled: bool
    runtime_status: str
    last_runtime_error: str | None
    last_update_at: str | None


async def build_telegram_runtime_info(session: AsyncSession, bot: Bot) -> TelegramRuntimeInfo:
    """Русский комментарий: функция `build_telegram_runtime_info` в `app/services/bots/telegram_settings.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    secret = await get_bot_webhook_secret(session, bot_id=bot.id)
    has_token = bool(bot.telegram_token_encrypted)
    token_mask = "—"
    if has_token:
        try:
            token_mask = mask_token(TokenCrypto().decrypt(bot.telegram_token_encrypted))
        except Exception:
            token_mask = "encrypted/invalid"
    base = settings.telegram_webhook_base_url.rstrip("/")
    webhook_url = f"{base}/telegram/webhook/{bot.id}"
    webhook_url_with_secret = f"{webhook_url}/<secret-hidden>"
    runtime_error = await get_bot_runtime_error(session, bot_id=bot.id)
    if bot.status != "active":
        runtime_status = "inactive"
    elif not has_token and settings.allow_live_telegram_calls:
        runtime_status = "misconfigured"
        runtime_error = runtime_error or "Telegram token is missing."
    elif settings.bot_polling_enabled and not settings.allow_live_telegram_calls:
        runtime_status = "dry-run"
        runtime_error = runtime_error or "Polling requested, but ALLOW_LIVE_TELEGRAM_CALLS=false."
    elif settings.bot_webhook_enabled:
        runtime_status = "webhook-ready"
    elif settings.bot_polling_enabled:
        runtime_status = "polling-ready"
    else:
        runtime_status = "configured"
    return TelegramRuntimeInfo(
        bot_id=bot.id,
        has_token=has_token,
        token_mask=token_mask,
        webhook_url=webhook_url,
        webhook_url_with_secret=webhook_url_with_secret,
        webhook_secret_mask=mask_secret(secret),
        polling_allowed=bool(settings.bot_polling_enabled and settings.allow_live_telegram_calls),
        webhook_enabled=settings.bot_webhook_enabled,
        live_calls_allowed=settings.allow_live_telegram_calls,
        delivery_enabled=settings.telegram_delivery_enabled,
        runtime_status=runtime_status,
        last_runtime_error=runtime_error or None,
        last_update_at=await get_bot_last_update_at(session, bot_id=bot.id),
    )
