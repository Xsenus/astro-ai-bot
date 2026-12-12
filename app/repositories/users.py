"""Русский комментарий: модуль `app/repositories/users.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class UserRepository:
    """Русский комментарий: класс `UserRepository` в `app/repositories/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/repositories/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get(self, user_id: int) -> User | None:
        """Русский комментарий: функция `get` в `app/repositories/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.get(User, user_id)

    async def get_by_telegram_id(self, bot_id: int, telegram_id: int) -> User | None:
        """Русский комментарий: функция `get_by_telegram_id` в `app/repositories/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(User).where(User.bot_id == bot_id, User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_or_create_telegram_user(
        self,
        *,
        bot_id: int,
        telegram_id: int,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> User:
        """Русский комментарий: функция `get_or_create_telegram_user` в `app/repositories/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        user = await self.get_by_telegram_id(bot_id, telegram_id)
        if user:
            user.username = username
            user.first_name = first_name
            user.last_name = last_name
            await self.session.flush()
            return user
        user = User(
            bot_id=bot_id,
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
        )
        self.session.add(user)
        await self.session.flush()
        return user

    async def list_by_bot(self, bot_id: int) -> list[User]:
        """Русский комментарий: функция `list_by_bot` в `app/repositories/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(User).where(User.bot_id == bot_id).order_by(User.created_at.desc())
        )
        return list(result.scalars())

    async def list(self, bot_id: int | None = None) -> list[User]:
        """Русский комментарий: функция `list` в `app/repositories/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(User).order_by(User.created_at.desc())
        if bot_id is not None:
            stmt = stmt.where(User.bot_id == bot_id)
        result = await self.session.execute(stmt)
        return list(result.scalars())
