"""Русский комментарий: модуль `app/services/payments/completion.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment
from app.models.report import Report
from app.repositories.orders import OrderRepository
from app.repositories.payments import PaymentRepository
from app.services.reports.order_report_service import OrderReportService
from app.services.telegram_delivery import TelegramDeliveryService


@dataclass(frozen=True)
class PaymentCompletionResult:
    """Русский комментарий: класс `PaymentCompletionResult` в `app/services/payments/completion.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payment: Payment
    report: Report
    already_completed: bool


class PaymentCompletionService:
    """Русский комментарий: класс `PaymentCompletionService` в `app/services/payments/completion.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Idempotently complete mock payments and generate the order report."""

    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/payments/completion.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def complete_mock_payment(
        self, payment_id: int, *, send_to_telegram: bool = False, defer_delivery: bool = False,
    ) -> PaymentCompletionResult:
        """Русский комментарий: функция `complete_mock_payment` в `app/services/payments/completion.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        payments = PaymentRepository(self.session)
        payment = await payments.get(payment_id, for_update=True)
        if payment is None:
            raise ValueError("Payment not found")
        if payment.provider != "mock":
            raise ValueError("Only mock payments can be completed from this endpoint")
        order = await OrderRepository(self.session).get_with_details(payment.order_id, for_update=True)
        if order is None or order.user is None or order.user.is_anonymized or order.amount <= 0:
            raise ValueError("Тестовый заказ недоступен.")
        if order.status == "refunded" or payment.status == "refunded":
            raise ValueError("Тестовый заказ недоступен.")

        already_completed = payment.status == "succeeded"
        if not already_completed:
            if payment.status != "pending" or order.status != "awaiting_payment":
                raise ValueError("Тестовый счёт закрыт.")
            await payments.mark_succeeded_idempotently(payment, raw_payload={"mock_paid": True})
        reports = OrderReportService(self.session)
        await reports.enqueue_paid_report(order, queue_for_telegram=send_to_telegram or defer_delivery)
        await self.session.commit()
        report = await reports.finish_paid_report(order_id=order.id, bot_id=order.bot_id, user_id=order.user_id)
        if report is None:
            raise ValueError("Тестовый заказ недоступен.")
        if send_to_telegram and not order.web_payment_method:
            await TelegramDeliveryService(self.session).complete_paid_report(
                report, first_confirmation=not already_completed,
            )
        return PaymentCompletionResult(payment=payment, report=report, already_completed=already_completed)
