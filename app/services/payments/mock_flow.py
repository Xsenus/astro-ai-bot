"""Русский комментарий: модуль `app/services/payments/mock_flow.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment
from app.models.report import Report
from app.services.payments.completion import PaymentCompletionService


@dataclass(frozen=True)
class MockPaymentSuccessResult:
    """Русский комментарий: класс `MockPaymentSuccessResult` в `app/services/payments/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payment: Payment
    report: Report
    already_succeeded: bool

    @property
    def report_created_or_ready(self) -> bool:
        """Русский комментарий: функция `report_created_or_ready` в `app/services/payments/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return True

    def __getattr__(self, name: str):
        """Русский комментарий: функция `__getattr__` в `app/services/payments/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        """Backward compatibility: allow old tests to treat the result as Payment."""
        return getattr(self.payment, name)


class MockPaymentFlowService:
    """Русский комментарий: класс `MockPaymentFlowService` в `app/services/payments/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Mock payment flow used by Telegram callback, HTML mock page, API and tests."""

    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/payments/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def succeed(
        self,
        payment_id: int,
        *,
        send_pdf: bool = True,
        send_to_telegram: bool | None = None,
    ) -> MockPaymentSuccessResult:
        """Русский комментарий: функция `succeed` в `app/services/payments/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        completion = await PaymentCompletionService(self.session).complete_mock_payment(
            payment_id,
            send_to_telegram=bool(send_pdf if send_to_telegram is None else send_to_telegram),
        )
        return MockPaymentSuccessResult(
            payment=completion.payment,
            report=completion.report,
            already_succeeded=completion.already_completed,
        )

    async def succeed_with_report(self, payment_id: int, *, send_pdf: bool = True) -> MockPaymentSuccessResult:
        """Русский комментарий: функция `succeed_with_report` в `app/services/payments/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.succeed(payment_id, send_pdf=send_pdf)


MockPaymentFlow = MockPaymentFlowService
