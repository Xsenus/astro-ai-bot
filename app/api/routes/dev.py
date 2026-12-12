"""Русский комментарий: модуль `app/api/routes/dev.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.models.report import Report
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.payments import PaymentRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.seed import seed_session
from app.services.payments.manager import PaymentProviderManager

router = APIRouter(prefix="/dev", tags=["dev"])


def require_dev_mode() -> None:
    """Русский комментарий: функция `require_dev_mode` в `app/api/routes/dev.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    app_env = settings.app_env.lower()
    staging_smoke = app_env == "staging" and settings.staging_smoke_enabled
    if not (app_env in {"development", "test"} or settings.debug or staging_smoke):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


@router.post("/create-demo-order")
async def create_demo_order(session: AsyncSession = Depends(get_session)) -> dict:
    """Русский комментарий: функция `create_demo_order` в `app/api/routes/dev.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Create a complete demo order/payment for smoke tests.

    This endpoint is intentionally available only in development/debug mode and
    never calls Telegram or live payment providers.
    """
    require_dev_mode()
    bot = await seed_session(session)
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=bot.id,
        telegram_id=900_000_001,
        username="dev_smoke",
        first_name="Smoke",
        last_name="Tester",
    )
    profile = await BirthProfileRepository(session).create(
        bot_id=bot.id,
        user_id=user.id,
        name="Smoke Tester",
        birth_date=date(1990, 1, 1),
        birth_time=time(12, 0),
        birth_city="Amsterdam",
        timezone="Europe/Amsterdam",
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=bot.id)
    if product is None:
        raise HTTPException(status_code=500, detail="finance_report product is missing")
    order = await OrderRepository(session).create(
        bot_id=bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="awaiting_payment",
    )
    payment = await PaymentProviderManager(session).create_payment(
        bot_id=bot.id,
        order_id=order.id,
        amount=Decimal(product.price),
        currency=product.currency,
        description=f"Smoke test order #{order.id}",
    )
    await session.commit()
    return {
        "bot_id": bot.id,
        "user_id": user.id,
        "birth_profile_id": profile.id,
        "product_id": product.id,
        "order_id": order.id,
        "order_status": order.status,
        "payment_id": payment.id,
        "payment_status": payment.status,
        "payment_url": payment.payment_url,
        "mock_payment_url": f"{settings.base_url}/mock-payments/{payment.id}",
    }


@router.get("/orders/{order_id}/status")
async def demo_order_status(order_id: int, session: AsyncSession = Depends(get_session)) -> dict:
    """Русский комментарий: функция `demo_order_status` в `app/api/routes/dev.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_dev_mode()
    order = await OrderRepository(session).get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    payment = await PaymentRepository(session).get_for_order(order_id=order.id)
    report = await session.scalar(
        select(Report).where(Report.order_id == order.id).order_by(Report.id.desc()).limit(1)
    )
    report_count = int(
        await session.scalar(select(func.count()).select_from(Report).where(Report.order_id == order.id))
        or 0
    )
    pdf_file_path = report.pdf_file_path if report else None
    pdf_path = Path(pdf_file_path) if pdf_file_path else None
    if pdf_path is not None and not pdf_path.is_absolute():
        pdf_path = Path.cwd() / pdf_path
    return {
        "order_id": order.id,
        "order_status": order.status,
        "payment_id": payment.id if payment else None,
        "payment_status": payment.status if payment else None,
        "report_id": report.id if report else None,
        "report_status": report.status if report else None,
        "report_count": report_count,
        "pdf_file_path": pdf_file_path,
        "pdf_file_exists": bool(pdf_path and pdf_path.exists()),
    }


@router.get("/mock-payment-status/{payment_id}")
async def demo_mock_payment_status(payment_id: int, session: AsyncSession = Depends(get_session)) -> dict:
    """Русский комментарий: функция `demo_mock_payment_status` в `app/api/routes/dev.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Return payment/order/report/PDF status for smoke_mock_payment.sh."""
    require_dev_mode()
    payment = await PaymentRepository(session).get(payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    order = await OrderRepository(session).get(payment.order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    report = await session.scalar(
        select(Report).where(Report.order_id == order.id).order_by(Report.id.desc()).limit(1)
    )
    report_count = int(
        await session.scalar(select(func.count()).select_from(Report).where(Report.order_id == order.id))
        or 0
    )
    pdf_file_path = report.pdf_file_path if report else None
    pdf_path = Path(pdf_file_path) if pdf_file_path else None
    if pdf_path is not None and not pdf_path.is_absolute():
        pdf_path = Path.cwd() / pdf_path
    pdf_exists = bool(pdf_path and pdf_path.exists())
    return {
        "payment_id": payment.id,
        "payment_status": payment.status,
        "order_id": order.id,
        "order_status": order.status,
        "report_id": report.id if report else None,
        "report_status": report.status if report else None,
        "report_count": report_count,
        "pdf_file_path": pdf_file_path,
        "pdf_exists": pdf_exists,
        "pdf_file_exists": pdf_exists,
    }


@router.post("/telegram/update/{bot_id}")
async def simulate_telegram_update(
    bot_id: int,
    payload: dict,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Русский комментарий: функция `simulate_telegram_update` в `app/api/routes/dev.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Process a Telegram-like update through the BotManager/aiogram pipeline.

    Development/test only. Uses dry-run Telegram delivery when live calls are disabled.
    """
    require_dev_mode()
    from app.models.user import User
    from app.services.bots.bot_manager import BotManager
    from app.services.bots.session_factory import ExistingSessionFactory

    manager = BotManager(ExistingSessionFactory(session))
    result = await manager.process_update(bot_id=bot_id, payload=payload, mode="dev-simulation")
    if result.error == "bot_not_found":
        raise HTTPException(status_code=404, detail="Bot not found")
    if not result.ok:
        raise HTTPException(status_code=500, detail=result.error or "Telegram update simulation failed")
    await session.commit()
    user_count = int(
        await session.scalar(select(func.count()).select_from(User).where(User.bot_id == bot_id)) or 0
    )
    return {
        "status": "ok",
        "bot_id": bot_id,
        "mode": result.mode,
        "live_call_allowed": result.live_call_allowed,
        "simulated": not result.live_call_allowed,
        "simulated_call_count": len(result.simulated_calls),
        "simulated_calls": result.simulated_calls,
        "user_count": user_count,
    }
