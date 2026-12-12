"""Русский комментарий: модуль `app/bot/middlewares/database.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy.ext.asyncio import async_sessionmaker


class DatabaseSessionMiddleware(BaseMiddleware):
    """Русский комментарий: класс `DatabaseSessionMiddleware` в `app/bot/middlewares/database.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session_factory: async_sessionmaker):
        """Русский комментарий: функция `__init__` в `app/bot/middlewares/database.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session_factory = session_factory

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """Русский комментарий: функция `__call__` в `app/bot/middlewares/database.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        async with self.session_factory() as session:
            data["session"] = session
            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise
