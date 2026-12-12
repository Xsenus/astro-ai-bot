"""Русский комментарий: модуль `app/repositories/payments.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.order import Order
from app.models.payment import Payment


class PaymentRepository:
    """Русский комментарий: класс `PaymentRepository` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def get(self, payment_id: int, *, for_update: bool = False) -> Payment | None:
        """Русский комментарий: функция `get` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if for_update:
            return await self.session.get(Payment, payment_id, populate_existing=True, with_for_update=True)
        return await self.session.get(Payment, payment_id)

    async def get_with_order(self, payment_id: int) -> Payment | None:
        """Русский комментарий: функция `get_with_order` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(Payment).options(selectinload(Payment.order)).where(Payment.id == payment_id)
        )
        return result.scalar_one_or_none()

    async def get_latest_for_order(self, order_id: int) -> Payment | None:
        """Русский комментарий: функция `get_latest_for_order` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.get_for_order(order_id)

    async def get_for_order(
        self,
        order_id: int | None = None,
        *,
        bot_id: int | None = None,
        provider: str | None = None,
    ) -> Payment | None:
        """Русский комментарий: функция `get_for_order` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if order_id is None:
            raise ValueError("order_id is required")
        stmt = select(Payment).where(Payment.order_id == order_id)
        if bot_id is not None:
            stmt = stmt.where(Payment.bot_id == bot_id)
        if provider is not None:
            stmt = stmt.where(Payment.provider == provider)
        result = await self.session.execute(stmt.order_by(Payment.created_at.desc(), Payment.id.desc()).limit(1))
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        bot_id: int,
        order_id: int,
        provider: str,
        provider_payment_id: str | None,
        status: str = "pending",
        payment_url: str | None = None,
        raw_payload: dict[str, Any] | None = None,
    ) -> Payment:
        """Русский комментарий: функция `create` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        payment = Payment(
            bot_id=bot_id,
            order_id=order_id,
            provider=provider,
            provider_payment_id=provider_payment_id,
            status=status,
            payment_url=payment_url,
            raw_payload=raw_payload,
        )
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def get_by_provider_payment_id(self, provider: str, provider_payment_id: str) -> Payment | None:
        """Русский комментарий: функция `get_by_provider_payment_id` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.session.execute(
            select(Payment).where(
                Payment.provider == provider,
                Payment.provider_payment_id == provider_payment_id,
            )
        )
        return result.scalar_one_or_none()

    async def mark_succeeded_idempotently(
        self,
        payment: Payment,
        raw_payload: dict[str, Any] | None = None,
    ) -> Payment:
        """Русский комментарий: функция `mark_succeeded_idempotently` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if raw_payload is not None:
            payment.raw_payload = {**(payment.raw_payload or {}), **raw_payload}
        if payment.status != "succeeded":
            payment.status = "succeeded"
        order = await self.session.get(Order, payment.order_id)
        if order and order.status not in {"paid", "completed"}:
            order.status = "paid"
            order.paid_at = datetime.now(UTC)
        await self.session.flush()
        return payment

    async def list(
        self,
        bot_id: int | None = None,
        status: str | None = None,
        provider: str | None = None,
    ) -> list[Payment]:
        """Русский комментарий: функция `list` в `app/repositories/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        stmt = select(Payment).order_by(Payment.created_at.desc(), Payment.id.desc())
        if bot_id is not None:
            stmt = stmt.where(Payment.bot_id == bot_id)
        if status:
            stmt = stmt.where(Payment.status == status)
        if provider:
            stmt = stmt.where(Payment.provider == provider)
        result = await self.session.execute(stmt)
        return list(result.scalars())
