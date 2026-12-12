"""Русский комментарий: модуль `app/services/payments/processing.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_log import AdminLog
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import Report
from app.models.report_aspect_note import ReportAspectReminder
from app.repositories.orders import OrderRepository
from app.repositories.payments import PaymentRepository
from app.services.payments.base import PaymentWebhookEvent
from app.services.payments.completion import PaymentCompletionService
from app.services.payments.cryptopay import CRYPTO_PAY_PROVIDERS
from app.services.payments.yoomoney import YOOMONEY
from app.services.reports.order_report_service import OrderReportService
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PaymentSuccessResult:
    """Русский комментарий: класс `PaymentSuccessResult` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payment: Payment
    order: Order
    report: Report
    sent_to_telegram: bool = False
    already_succeeded: bool = False


@dataclass(frozen=True)
class PaymentProcessingResult:
    """Русский комментарий: класс `PaymentProcessingResult` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payment: Payment
    order: Order
    status: str
    report: Report | None = None
    sent_to_telegram: bool = False
    duplicate: bool = False
    message: str = "ok"


class PaymentProcessingError(RuntimeError):
    """Русский комментарий: класс `PaymentProcessingError` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class PaymentProcessingService:
    """Русский комментарий: класс `PaymentProcessingService` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def succeed_mock_payment(
        self, *, payment_id: int, send_to_telegram: bool = True, defer_delivery: bool = False,
    ) -> PaymentSuccessResult:
        """Русский комментарий: функция `succeed_mock_payment` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        try:
            completion = await PaymentCompletionService(self.session).complete_mock_payment(
                payment_id=payment_id,
                send_to_telegram=False,
                defer_delivery=send_to_telegram or defer_delivery,
            )
        except ValueError as exc:
            raise PaymentProcessingError(str(exc)) from exc
        order = await OrderRepository(self.session).get(completion.payment.order_id)
        if order is None:
            raise PaymentProcessingError("Order not found")
        sent = False
        if send_to_telegram and not order.web_payment_method:
            sent = await self._send_if_enabled(
                completion.report, first_confirmation=not completion.already_completed,
            )
        return PaymentSuccessResult(
            payment=completion.payment,
            order=order,
            report=completion.report,
            sent_to_telegram=sent,
            already_succeeded=completion.already_completed,
        )

    async def succeed_provider_payment(
        self,
        *,
        provider: str,
        provider_payment_id: str,
        raw_payload: dict | None = None,
        send_to_telegram: bool = True,
    ) -> PaymentSuccessResult:
        """Русский комментарий: функция `succeed_provider_payment` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        event = PaymentWebhookEvent(
            provider=provider,
            provider_payment_id=provider_payment_id,
            status="succeeded",
            raw_payload=raw_payload or {},
            signature_verified=True,
        )
        result = await self.process_event(event, send_to_telegram=send_to_telegram)
        if result.report is None:
            raise PaymentProcessingError("Report was not generated")
        return PaymentSuccessResult(
            payment=result.payment,
            order=result.order,
            report=result.report,
            sent_to_telegram=result.sent_to_telegram,
            already_succeeded=result.duplicate,
        )

    async def process_event(
        self, event: PaymentWebhookEvent, *, send_to_telegram: bool = True, defer_delivery: bool = False,
    ) -> PaymentProcessingResult:
        """Русский комментарий: функция `process_event` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not event.signature_verified:
            raise PaymentProcessingError("Invalid webhook signature")
        payments = PaymentRepository(self.session)
        payment = await payments.get_by_provider_payment_id(event.provider, event.provider_payment_id)
        if payment is None and event.order_id is not None and event.provider not in {*CRYPTO_PAY_PROVIDERS, YOOMONEY}:
            payment = await payments.get_for_order(event.order_id, bot_id=event.bot_id, provider=event.provider)
        if payment is not None:
            payment = await payments.get(payment.id, for_update=True)
        if payment is None:
            raise PaymentProcessingError("Payment not found")

        order = await OrderRepository(self.session).get_with_details(payment.order_id, for_update=True)
        if order is None or order.user is None:
            raise PaymentProcessingError("Order not found")
        self._validate_event_against_order(event=event, payment=payment, order=order)
        anonymized = order.user.is_anonymized

        if payment.status == "refunded" and event.status != "refunded":
            return PaymentProcessingResult(
                payment=payment, order=order, report=None, status=payment.status,
                sent_to_telegram=False, duplicate=True,
            )
        if payment.status == "succeeded" and (
            event.status == "pending" or (event.status == "cancelled" and event.provider in CRYPTO_PAY_PROVIDERS)
        ):
            return PaymentProcessingResult(
                payment=payment, order=order, report=None, status=payment.status,
                sent_to_telegram=False, duplicate=True,
            )
        duplicate = payment.status == event.status
        payment.raw_payload = (
            {"anonymized": True} if anonymized
            else {**(payment.raw_payload or {}), "last_webhook": event.raw_payload, "last_event_id": event.event_id}
        )

        if event.status == "succeeded":
            if order.status == "refunded":
                return PaymentProcessingResult(payment=payment, order=order, status=payment.status, duplicate=True)
            if payment.status != "succeeded":
                payment.status = "succeeded"
                payment.updated_at = datetime.now(UTC)
            if order.status in {"pending", "awaiting_payment"} or (not duplicate and order.status not in {"paid", "completed"}):
                order.status = "paid"
                order.paid_at = order.paid_at or datetime.now(UTC)
            if anonymized:
                await self._log_system_event(event, payment, order, duplicate=duplicate)
                return PaymentProcessingResult(
                    payment=payment, order=order, status="succeeded", duplicate=duplicate,
                )
            reports = OrderReportService(self.session)
            queued = await reports.enqueue_paid_report(order, queue_for_telegram=send_to_telegram or defer_delivery)
            await self._log_system_event(event, payment, order, report_id=queued.id, duplicate=duplicate)
            await self.session.commit()
            report = await reports.finish_paid_report(order_id=order.id, bot_id=order.bot_id, user_id=order.user_id)
            sent = False
            if report and send_to_telegram and not order.web_payment_method:
                sent = await self._send_if_enabled(report, first_confirmation=not duplicate)
            return PaymentProcessingResult(payment=payment, order=order, report=report, status="succeeded", sent_to_telegram=sent, duplicate=duplicate)

        if event.status in {"failed", "cancelled", "refunded"}:
            payment.status = event.status
            order.status = event.status
            if event.status == "refunded":
                payment.updated_at = datetime.now(UTC)
                if not anonymized:
                    await self.session.execute(update(Report).where(Report.order_id == order.id).values(status="refunded"))
                    await self.session.execute(update(ReportAspectReminder).where(
                        ReportAspectReminder.report_id.in_(select(Report.id).where(Report.order_id == order.id)),
                        ReportAspectReminder.timezone.is_not(None),
                    ).values(timezone=None))
            await self.session.flush()
            await self._log_system_event(event, payment, order, duplicate=duplicate)
            return PaymentProcessingResult(payment=payment, order=order, report=None, status=event.status, duplicate=duplicate)

        payment.status = "pending"
        await self.session.flush()
        await self._log_system_event(event, payment, order, duplicate=duplicate)
        return PaymentProcessingResult(payment=payment, order=order, report=None, status="pending", duplicate=duplicate)

    def _validate_event_against_order(self, *, event: PaymentWebhookEvent, payment: Payment, order: Order) -> None:
        """Русский комментарий: функция `_validate_event_against_order` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if event.bot_id is not None and event.bot_id != payment.bot_id:
            raise PaymentProcessingError("Webhook bot_id mismatch")
        if event.order_id is not None and event.order_id != payment.order_id:
            raise PaymentProcessingError("Webhook order_id mismatch")
        if event.user_id is not None and event.user_id != order.user_id:
            raise PaymentProcessingError("Webhook user_id mismatch")
        if payment.bot_id != order.bot_id:
            raise PaymentProcessingError("Payment/order bot_id mismatch")
        if event.amount is not None and Decimal(event.amount) != Decimal(order.amount):
            raise PaymentProcessingError("Webhook amount mismatch")
        if event.currency is not None and str(event.currency).upper() != str(order.currency).upper():
            raise PaymentProcessingError("Webhook currency mismatch")
        if event.product_code and order.product is not None and event.product_code != order.product.code:
            raise PaymentProcessingError("Webhook product_code mismatch")
        if event.provider == YOOMONEY:
            saved = payment.raw_payload or {}
            if (
                order.web_payment_method != YOOMONEY or event.status != "succeeded"
                or not event.event_id or not saved.get("receiver_tag")
                or saved["receiver_tag"] != event.raw_payload.get("receiver_tag")
                or saved.get("last_event_id", event.event_id) != event.event_id
            ):
                raise PaymentProcessingError("YooMoney transfer mismatch")
        if order.web_payment_method:
            if event.provider_payment_id != payment.provider_payment_id or event.order_id != order.id:
                raise PaymentProcessingError("Web payment reference mismatch")
            if event.test_mode is not order.web_payment_test:
                raise PaymentProcessingError("Web payment mode mismatch")
            if event.status in {"succeeded", "refunded"} and (
                event.payment_method != order.web_payment_method or event.amount is None or event.currency is None
            ):
                raise PaymentProcessingError("Web payment method or amount missing or mismatched")

    async def _log_system_event(
        self,
        event: PaymentWebhookEvent,
        payment: Payment,
        order: Order,
        *,
        report_id: int | None = None,
        duplicate: bool = False,
    ) -> None:
        """Русский комментарий: функция `_log_system_event` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session.add(
            AdminLog(
                bot_id=payment.bot_id,
                admin_username="system",
                action="payment_webhook_processed",
                entity_type="payment",
                entity_id=str(payment.id),
                payload={
                    "provider": event.provider,
                    "status": event.status,
                    "event_id": event.event_id,
                    "order_id": order.id,
                    "report_id": report_id,
                    "duplicate": duplicate,
                },
            )
        )
        await self.session.flush()

    async def _send_if_enabled(self, report: Report, *, first_confirmation: bool) -> bool:
        """Русский комментарий: функция `_send_if_enabled` в `app/services/payments/processing.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        try:
            result = await TelegramDeliveryService(self.session).complete_paid_report(
                report, first_confirmation=first_confirmation,
            )
            return bool(result and result.ok)
        except Exception as exc:  # noqa: BLE001 - sending must not break payment completion
            logger.warning("Telegram PDF delivery skipped/failed for report_id=%s bot_id=%s: %s", report.id, report.bot_id, exc)
            return False
