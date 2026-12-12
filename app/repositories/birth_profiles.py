"""Русский комментарий: модуль `app/repositories/birth_profiles.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile


class BirthProfileRepository:
    """Русский комментарий: класс `BirthProfileRepository` в `app/repositories/birth_profiles.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/repositories/birth_profiles.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get(self, profile_id: int) -> BirthProfile | None:
        """Русский комментарий: функция `get` в `app/repositories/birth_profiles.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.get(BirthProfile, profile_id)

    async def get_for_user(
        self, *, bot_id: int, user_id: int, profile_id: int, for_update: bool = False,
    ) -> BirthProfile | None:
        """Находит анкету в пределах аккаунта и бота."""
        query = select(BirthProfile).where(
            BirthProfile.id == profile_id, BirthProfile.bot_id == bot_id, BirthProfile.user_id == user_id,
        )
        if for_update:
            query = query.with_for_update(of=BirthProfile, key_share=True)
        return await self.session.scalar(query)

    async def resolve_for_checkout(
        self, *, bot_id: int, user_id: int, profile_id: int | None = None,
    ) -> BirthProfile:
        """Разрешает автоматический выбор только при наличии единственной анкеты."""
        if profile_id is not None:
            profile = await self.get_for_user(bot_id=bot_id, user_id=user_id, profile_id=profile_id)
            if profile is None:
                raise ValueError("Анкета недоступна. Выбери одну из своих анкет.")
            return profile
        result = await self.session.scalars(select(BirthProfile).where(
            BirthProfile.bot_id == bot_id, BirthProfile.user_id == user_id,
        ).limit(2))
        profiles = result.all()
        if not profiles:
            raise ValueError("Сначала заполни анкету рождения.")
        if len(profiles) > 1:
            raise ValueError("Выбери, для кого подготовить отчёт.")
        return profiles[0]

    async def resolve_partner(
        self, profile: BirthProfile, partner_profile_id: int | None,
    ) -> BirthProfile | None:
        """Проверяет, что вторая анкета принадлежит покупателю и отличается от первой."""
        if partner_profile_id is None:
            return None
        if partner_profile_id == profile.id:
            raise ValueError("Для сравнения выбери две разные анкеты.")
        partner = await self.get_for_user(bot_id=profile.bot_id, user_id=profile.user_id, profile_id=partner_profile_id)
        if partner is None:
            raise ValueError("Вторая анкета недоступна. Выбери её из своих анкет.")
        return partner

    async def create(
        self,
        *,
        bot_id: int,
        user_id: int,
        name: str,
        birth_date: date,
        birth_time: time | None,
        birth_city: str,
        timezone: str | None = "UTC",
        latitude: Decimal | None = None,
        longitude: Decimal | None = None,
        birth_utc_offset_seconds: int | None = None,
    ) -> BirthProfile:
        """Русский комментарий: функция `create` в `app/repositories/birth_profiles.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        profile = BirthProfile(
            bot_id=bot_id,
            user_id=user_id,
            name=name,
            birth_date=birth_date,
            birth_time=birth_time,
            birth_city=birth_city,
            timezone=timezone,
            latitude=latitude,
            longitude=longitude,
            birth_utc_offset_seconds=birth_utc_offset_seconds,
        )
        self.session.add(profile)
        await self.session.flush()
        return profile

    async def get_latest_for_user(self, *, bot_id: int, user_id: int) -> BirthProfile | None:
        """Русский комментарий: функция `get_latest_for_user` в `app/repositories/birth_profiles.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(BirthProfile)
            .where(BirthProfile.bot_id == bot_id, BirthProfile.user_id == user_id)
            .order_by(BirthProfile.created_at.desc(), BirthProfile.id.desc())
            .limit(1)
        )
        return result.scalars().first()

    async def latest_for_user(self, *, bot_id: int, user_id: int) -> BirthProfile | None:
        """Русский комментарий: функция `latest_for_user` в `app/repositories/birth_profiles.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.get_latest_for_user(bot_id=bot_id, user_id=user_id)

    async def list_for_user(
        self, *, bot_id: int, user_id: int, limit: int | None = None, offset: int | None = None,
    ) -> list[BirthProfile]:
        """Русский комментарий: функция `list_for_user` в `app/repositories/birth_profiles.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(BirthProfile)
            .where(BirthProfile.bot_id == bot_id, BirthProfile.user_id == user_id)
            .order_by(BirthProfile.created_at.desc(), BirthProfile.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars())
