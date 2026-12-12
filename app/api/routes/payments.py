"""Русский комментарий: модуль `app/api/routes/payments.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.services.admin.auth import require_admin
from app.repositories.orders import OrderRepository
from app.repositories.payments import PaymentRepository
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.mock_flow import MockPaymentFlowService
from app.services.telegram_delivery import TelegramDeliveryService

router = APIRouter(prefix="/payments", tags=["payments"], dependencies=[Depends(require_admin)])


@router.get("")
async def list_payments(
    bot_id: int | None = None,
    payment_status: str | None = None,
    provider: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    """Русский комментарий: функция `list_payments` в `app/api/routes/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await PaymentRepository(session).list(bot_id=bot_id, status=payment_status, provider=provider)


@router.post("/for-order/{order_id}", status_code=status.HTTP_201_CREATED)
async def create_payment_for_order(order_id: int, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `create_payment_for_order` в `app/api/routes/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    order = await OrderRepository(session).get(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    payment = await PaymentProviderManager(session).create_payment(
        bot_id=order.bot_id,
        order_id=order.id,
        amount=Decimal(order.amount),
        currency=order.currency,
        description=f"ASTRO AI order #{order.id}",
    )
    await session.commit()
    return payment


@router.post("/{payment_id}/mock-succeed")
async def mock_succeed(payment_id: int, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `mock_succeed` в `app/api/routes/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payment = await PaymentRepository(session).get(payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.provider != "mock":
        raise HTTPException(status_code=400, detail="Only mock payments can be manually succeeded")
    result = await MockPaymentFlowService(session).succeed(payment_id, send_to_telegram=False)
    await TelegramDeliveryService(session).complete_paid_report(
        result.report, first_confirmation=not result.already_succeeded,
    )
    return {
        "payment_id": result.payment.id,
        "payment_status": result.payment.status,
        "report_id": result.report.id,
        "report_status": result.report.status,
        "pdf_file_path": result.report.pdf_file_path,
        "already_succeeded": result.already_succeeded,
    }
