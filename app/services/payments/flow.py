"""Русский комментарий: модуль `app/services/payments/flow.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment
from app.models.report import Report
from app.services.payments.processing import PaymentProcessingError, PaymentProcessingService


class PaymentFlowError(RuntimeError):
    """Русский комментарий: класс `PaymentFlowError` в `app/services/payments/flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class PaymentFlowService:
    """Русский комментарий: класс `PaymentFlowService` в `app/services/payments/flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession) -> None:
        """Русский комментарий: функция `__init__` в `app/services/payments/flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def succeed_mock_payment(self, payment_id: int, *, send_telegram: bool = True) -> tuple[Payment, Report | None]:
        """Русский комментарий: функция `succeed_mock_payment` в `app/services/payments/flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        try:
            result = await PaymentProcessingService(self.session).succeed_mock_payment(
                payment_id=payment_id,
                send_to_telegram=send_telegram,
            )
        except PaymentProcessingError as exc:
            raise PaymentFlowError(str(exc)) from exc
        return result.payment, result.report
