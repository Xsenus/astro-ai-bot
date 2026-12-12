"""Русский комментарий: модуль `app/repositories/bots.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bot import Bot, BotPaymentSetting, BotReportSetting


class BotRepository:
    """Русский комментарий: класс `BotRepository` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get(self, bot_id: int) -> Bot | None:
        """Русский комментарий: функция `get` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.get(Bot, bot_id)

    async def get_by_slug(self, slug: str) -> Bot | None:
        """Русский комментарий: функция `get_by_slug` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(select(Bot).where(Bot.slug == slug))
        return result.scalar_one_or_none()

    async def list(self, status: str | None = None) -> list[Bot]:
        """Русский комментарий: функция `list` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Bot).order_by(Bot.id)
        if status:
            stmt = stmt.where(Bot.status == status)
        result = await self.session.execute(stmt)
        return list(result.scalars())

    async def list_active(self) -> list[Bot]:
        """Русский комментарий: функция `list_active` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.list(status="active")

    async def create(self, bot: Bot) -> Bot:
        """Русский комментарий: функция `create` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session.add(bot)
        await self.session.flush()
        return bot

    async def get_active_payment_setting(self, bot_id: int) -> BotPaymentSetting | None:
        """Русский комментарий: функция `get_active_payment_setting` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(BotPaymentSetting).where(
                BotPaymentSetting.bot_id == bot_id,
                BotPaymentSetting.is_active.is_(True),
            )
        )
        return result.scalars().first()

    async def get_report_setting(self, bot_id: int) -> BotReportSetting | None:
        """Русский комментарий: функция `get_report_setting` в `app/repositories/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(BotReportSetting).where(BotReportSetting.bot_id == bot_id)
        )
        return result.scalar_one_or_none()
