"""Русский комментарий: модуль `app/bot/runner.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import asyncio
import logging

from app.database import AsyncSessionLocal
from app.services.bots.bot_manager import BotManager

logging.basicConfig(level=logging.INFO)


async def main() -> None:
    """Русский комментарий: функция `main` в `app/bot/runner.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    manager = BotManager(AsyncSessionLocal)
    await manager.start_polling()


if __name__ == "__main__":
    asyncio.run(main())
