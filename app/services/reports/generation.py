"""Русский комментарий: модуль `app/services/reports/generation.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order
from app.models.report import Report
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.reports.order_report_service import OrderReportService, ReportGenerationError
from app.services.telegram_delivery import TelegramDeliveryService


class ReportGenerationService:
    """Русский комментарий: класс `ReportGenerationService` в `app/services/reports/generation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Stage 2 facade used by API, admin, payment flow, bot flow and tests."""

    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/reports/generation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def generate_for_order(
        self,
        order_id: int | None = None,
        *,
        order: Order | None = None,
        create_pdf: bool = True,
        send_to_telegram: bool = False,
        **_: object,
    ) -> Report:
        """Русский комментарий: функция `generate_for_order` в `app/services/reports/generation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        service = OrderReportService(self.session)
        if order is not None:
            report = await service.generate(order=order, create_pdf=create_pdf)
        else:
            if order_id is None:
                raise ReportGenerationError("order_id is required")
            report = await service.generate_for_order(order_id, create_pdf=create_pdf)
        if send_to_telegram:
            await self.try_send_pdf_to_user(report.id)
        return report

    async def generate_free_mini_report(
        self,
        *,
        bot_id: int,
        user_id: int,
        birth_profile_id: int,
        send_to_telegram: bool = False,
    ) -> Report:
        """Русский комментарий: функция `generate_free_mini_report` в `app/services/reports/generation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        """Compatibility helper for test/dev flows without direct Telegram API calls."""
        product = await ProductRepository(self.session).get_by_code(code="free_mini_report", bot_id=bot_id)
        if product is None:
            raise ReportGenerationError("Free mini report product is not configured")
        order = await OrderRepository(self.session).create(
            bot_id=bot_id,
            user_id=user_id,
            birth_profile_id=birth_profile_id,
            product_id=product.id,
            amount=Decimal(product.price),
            currency=product.currency,
            status="completed",
        )
        return await self.generate_for_order(order.id, create_pdf=False, send_to_telegram=send_to_telegram)

    async def generate_full_report_for_order(
        self,
        order_id: int,
        *,
        send_pdf: bool = False,
        send_to_telegram: bool | None = None,
    ) -> Report:
        """Русский комментарий: функция `generate_full_report_for_order` в `app/services/reports/generation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        should_send = send_pdf if send_to_telegram is None else send_to_telegram
        return await self.generate_for_order(order_id, create_pdf=True, send_to_telegram=should_send)

    async def try_send_pdf_to_user(self, report_id: int) -> bool:
        """Русский комментарий: функция `try_send_pdf_to_user` в `app/services/reports/generation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        report = await self.session.get(Report, report_id)
        if report is None:
            return False
        return await TelegramDeliveryService(self.session).send_report_pdf_from_db_token(report)


__all__ = ["ReportGenerationError", "ReportGenerationService"]
