"""Русский комментарий: модуль `app/repositories/orders.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.localization import language, locale
from app.models.order import Order


class OrderRepository:
    """Русский комментарий: класс `OrderRepository` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get(self, order_id: int) -> Order | None:
        """Русский комментарий: функция `get` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.get(Order, order_id)

    async def get_with_details(
        self, order_id: int, *, for_update: bool = False, bot_id: int | None = None, user_id: int | None = None,
    ) -> Order | None:
        """Русский комментарий: функция `get_with_details` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        statement = (
            select(Order)
            .options(
                selectinload(Order.user),
                selectinload(Order.product),
                selectinload(Order.birth_profile),
                selectinload(Order.partner_profile),
                selectinload(Order.payments),
                selectinload(Order.reports),
            )
            .where(Order.id == order_id)
        )
        if bot_id is not None:
            statement = statement.where(Order.bot_id == bot_id)
        if user_id is not None:
            statement = statement.where(Order.user_id == user_id)
        if for_update:
            statement = statement.with_for_update(key_share=True).execution_options(populate_existing=True)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_with_relations(self, order_id: int) -> Order | None:
        """Русский комментарий: функция `get_with_relations` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.get_with_details(order_id)

    async def create(
        self,
        *,
        bot_id: int,
        user_id: int,
        product_id: int,
        amount: Decimal,
        currency: str = "RUB",
        birth_profile_id: int | None = None,
        status: str = "awaiting_payment",
        solar_options: dict | None = None,
        cover_theme: str | None = None,
        finance_focus: str | None = None,
        finance_trial: dict | None = None,
        source_trial_id: int | None = None,
        child_focus: str | None = None,
        partner_profile_id: int | None = None,
        terms_accepted_url: str | None = None,
    ) -> Order:
        """Русский комментарий: функция `create` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        order = Order(
            report_language=locale(language.get()),
            bot_id=bot_id,
            user_id=user_id,
            product_id=product_id,
            birth_profile_id=birth_profile_id,
            amount=amount,
            currency=currency,
            status=status,
            solar_options=solar_options,
            cover_theme=cover_theme,
            finance_focus=finance_focus,
            finance_trial=finance_trial,
            source_trial_id=source_trial_id,
            child_focus=child_focus,
            partner_profile_id=partner_profile_id,
            terms_accepted_url=terms_accepted_url,
            terms_accepted_at=datetime.now(UTC) if terms_accepted_url else None,
        )
        self.session.add(order)
        await self.session.flush()
        return order

    async def mark_paid(self, order: Order) -> Order:
        """Русский комментарий: функция `mark_paid` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if order.status not in {"paid", "completed"}:
            order.status = "paid"
            order.paid_at = datetime.now(UTC)
            await self.session.flush()
        return order

    async def mark_completed(self, order: Order) -> Order:
        """Русский комментарий: функция `mark_completed` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if order.status != "completed":
            if order.paid_at is None:
                order.paid_at = datetime.now(UTC)
            order.status = "completed"
            order.completed_at = datetime.now(UTC)
            await self.session.flush()
        return order

    async def list(self, bot_id: int | None = None, status: str | None = None) -> list[Order]:
        """Русский комментарий: функция `list` в `app/repositories/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Order).order_by(Order.created_at.desc(), Order.id.desc())
        if bot_id is not None:
            stmt = stmt.where(Order.bot_id == bot_id)
        if status:
            stmt = stmt.where(Order.status == status)
        result = await self.session.execute(stmt)
        return list(result.scalars())
