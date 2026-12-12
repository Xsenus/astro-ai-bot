"""Русский комментарий: модуль `app/bot/middlewares/logging.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

logger = logging.getLogger(__name__)


class UpdateLoggingMiddleware(BaseMiddleware):
    """Русский комментарий: класс `UpdateLoggingMiddleware` в `app/bot/middlewares/logging.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """Русский комментарий: функция `__call__` в `app/bot/middlewares/logging.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        bot_id = data.get("bot_id")
        try:
            return await handler(event, data)
        except Exception:
            logger.exception("Telegram update failed for bot_id=%s", bot_id)
            raise


LoggingMiddleware = UpdateLoggingMiddleware
