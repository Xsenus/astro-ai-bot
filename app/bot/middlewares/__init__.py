"""Русский комментарий: модуль `app/bot/middlewares/__init__.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from app.bot.middlewares.bot_context import BotContextMiddleware
from app.bot.middlewares.database import DatabaseSessionMiddleware
from app.bot.middlewares.logging import UpdateLoggingMiddleware

LoggingMiddleware = UpdateLoggingMiddleware

__all__ = ["BotContextMiddleware", "DatabaseSessionMiddleware", "UpdateLoggingMiddleware", "LoggingMiddleware"]
