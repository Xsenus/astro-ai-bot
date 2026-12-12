"""Русский комментарий: модуль `app/repositories/prompts.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from sqlalchemy import case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.prompt import Prompt


class PromptRepository:
    """Русский комментарий: класс `PromptRepository` в `app/repositories/prompts.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/repositories/prompts.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get_active(self, *, code: str, bot_id: int | None = None) -> Prompt | None:
        """Русский комментарий: функция `get_active` в `app/repositories/prompts.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Prompt).where(Prompt.code == code, Prompt.is_active.is_(True))
        if bot_id is not None:
            stmt = stmt.where(or_(Prompt.bot_id == bot_id, Prompt.bot_id.is_(None))).order_by(
                case((Prompt.bot_id == bot_id, 0), else_=1),
                Prompt.created_at.desc(),
            )
        else:
            stmt = stmt.where(Prompt.bot_id.is_(None)).order_by(Prompt.created_at.desc())
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list(self, bot_id: int | None = None) -> list[Prompt]:
        """Русский комментарий: функция `list` в `app/repositories/prompts.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Prompt).order_by(Prompt.code, Prompt.version)
        if bot_id is not None:
            stmt = stmt.where(or_(Prompt.bot_id == bot_id, Prompt.bot_id.is_(None)))
        result = await self.session.execute(stmt)
        return list(result.scalars())
