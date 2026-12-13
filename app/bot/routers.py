"""Русский комментарий: модуль `app/bot/routers.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from aiogram import Dispatcher
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers import build_root_router
from app.bot.languages import localize_update
from app.bot.middlewares.bot_context import BotContextMiddleware
from app.bot.middlewares.database import DatabaseSessionMiddleware
from app.bot.middlewares.logging import UpdateLoggingMiddleware


def setup_dispatcher(dispatcher: Dispatcher, *, bot_id: int, session_factory: async_sessionmaker) -> Dispatcher:
    """Русский комментарий: функция `setup_dispatcher` в `app/bot/routers.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    dispatcher.update.outer_middleware(DatabaseSessionMiddleware(session_factory))
    dispatcher.update.outer_middleware(BotContextMiddleware(bot_id=bot_id, session_factory=session_factory))
    dispatcher.update.outer_middleware(localize_update)
    dispatcher.update.outer_middleware(UpdateLoggingMiddleware())
    dispatcher.include_router(build_root_router())
    return dispatcher
