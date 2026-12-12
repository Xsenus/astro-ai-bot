"""Русский комментарий: модуль `app/bot/middlewares/bot_context.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.repositories.bots import BotRepository


class BotContextMiddleware(BaseMiddleware):
    """Русский комментарий: класс `BotContextMiddleware` в `app/bot/middlewares/bot_context.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Inject the internal multi-bot tenant context into every Telegram update."""

    def __init__(self, bot_id: int, session_factory: async_sessionmaker | None = None):
        """Русский комментарий: функция `__init__` в `app/bot/middlewares/bot_context.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.bot_id = bot_id
        self.session_factory = session_factory

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """Русский комментарий: функция `__call__` в `app/bot/middlewares/bot_context.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        data["bot_id"] = self.bot_id
        existing_session: AsyncSession | None = data.get("session")
        if existing_session is not None:
            current_bot = await BotRepository(existing_session).get(self.bot_id)
            data["current_bot"] = current_bot
            data["bot"] = current_bot
            return await handler(event, data)

        if self.session_factory is None:
            data.setdefault("current_bot", None)
            data.setdefault("bot", data.get("current_bot"))
            return await handler(event, data)

        async with self.session_factory() as session:
            data["session"] = session
            current_bot = await BotRepository(session).get(self.bot_id)
            data["current_bot"] = current_bot
            data["bot"] = current_bot
            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise
