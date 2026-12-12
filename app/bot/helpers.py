"""Русский комментарий: модуль `app/bot/helpers.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from aiogram.types import CallbackQuery, Message, User as TelegramUser
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.users import UserRepository


async def get_or_create_user_from_telegram(
    session: AsyncSession,
    *,
    bot_id: int,
    telegram_user: TelegramUser | None,
) -> User:
    """Русский комментарий: функция `get_or_create_user_from_telegram` в `app/bot/helpers.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if telegram_user is None:
        raise ValueError("Telegram user is required")
    return await UserRepository(session).get_or_create_telegram_user(
        bot_id=bot_id,
        telegram_id=telegram_user.id,
        username=telegram_user.username,
        first_name=telegram_user.first_name,
        last_name=telegram_user.last_name,
    )


async def user_from_message(session: AsyncSession, bot_id: int, message: Message) -> User:
    """Русский комментарий: функция `user_from_message` в `app/bot/helpers.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await get_or_create_user_from_telegram(session, bot_id=bot_id, telegram_user=message.from_user)


async def user_from_callback(session: AsyncSession, bot_id: int, callback: CallbackQuery) -> User:
    """Русский комментарий: функция `user_from_callback` в `app/bot/helpers.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await get_or_create_user_from_telegram(session, bot_id=bot_id, telegram_user=callback.from_user)
