"""Русский комментарий: модуль `tests/test_stage2_flow.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import httpx
from sqlalchemy import select

from app.database import get_session
from app.main import create_app
from app.models.report import Report
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.mock_flow import MockPaymentFlowService


async def _paid_order(session, seeded_bot) -> SimpleNamespace:
    """Русский комментарий: функция `_paid_order` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=seeded_bot.id,
        telegram_id=1001,
        username="stage2_user",
        first_name="Анна",
    )
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Анна",
        birth_date=date(1992, 8, 15),
        birth_time=time(14, 30),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order = await OrderRepository(session).create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="awaiting_payment",
    )
    payment = await PaymentProviderManager(session).create_payment(
        bot_id=seeded_bot.id,
        order_id=order.id,
        amount=Decimal(product.price),
        currency=product.currency,
        description="test order",
    )
    return SimpleNamespace(user=user, profile=profile, product=product, order=order, payment=payment)


async def test_start_user_creation(session, seeded_bot):
    """Русский комментарий: функция `test_start_user_creation` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = await BotFlowService(session).upsert_user(
        bot_id=seeded_bot.id,
        telegram_user=TelegramUserData(telegram_id=42, username="alice", first_name="Alice"),
    )
    await session.commit()

    assert user.bot_id == seeded_bot.id
    assert user.telegram_id == 42
    assert user.username == "alice"


async def test_birth_profile_creation(session, seeded_bot):
    """Русский комментарий: функция `test_birth_profile_creation` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = User(bot_id=seeded_bot.id, telegram_id=43)
    session.add(user)
    await session.flush()

    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Иван",
        birth_date=date(1991, 5, 10),
        birth_time=time(9, 15),
        birth_city="Казань",
    )

    assert profile.bot_id == seeded_bot.id
    assert profile.user_id == user.id
    assert profile.birth_city == "Казань"


async def test_products_loaded_from_seed(session, seeded_bot):
    """Русский комментарий: функция `test_products_loaded_from_seed` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    products = await ProductRepository(session).list_for_bot(seeded_bot.id)
    codes = {product.code for product in products}

    assert {
        "free_mini_report",
        "finance_report",
        "relationship_report",
        "child_report",
        "solar_year_report",
        "vip_all_reports",
    }.issubset(codes)


async def test_create_order_with_bot_id(session, seeded_bot):
    """Русский комментарий: функция `test_create_order_with_bot_id` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    fixture = await _paid_order(session, seeded_bot)

    assert fixture.order.bot_id == seeded_bot.id
    assert fixture.order.status == "awaiting_payment"
    assert fixture.order.birth_profile_id == fixture.profile.id


async def test_mock_payment_creation(session, seeded_bot):
    """Русский комментарий: функция `test_mock_payment_creation` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    fixture = await _paid_order(session, seeded_bot)

    assert fixture.payment.bot_id == seeded_bot.id
    assert fixture.payment.provider == "mock"
    assert fixture.payment.status == "pending"
    assert f"/mock-payments/{fixture.payment.id}" in fixture.payment.payment_url


async def test_mock_payment_success(session, seeded_bot):
    """Русский комментарий: функция `test_mock_payment_success` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    fixture = await _paid_order(session, seeded_bot)

    result = await MockPaymentFlowService(session).succeed(fixture.payment.id, send_pdf=True)

    assert result.payment.status == "succeeded"
    assert result.report.status == "ready"
    assert result.report.order_id == fixture.order.id


async def test_payment_idempotency(session, seeded_bot):
    """Русский комментарий: функция `test_payment_idempotency` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    fixture = await _paid_order(session, seeded_bot)

    first = await MockPaymentFlowService(session).succeed(fixture.payment.id, send_pdf=True)
    second = await MockPaymentFlowService(session).succeed(fixture.payment.id, send_pdf=True)
    reports = list((await session.execute(select(Report).where(Report.order_id == fixture.order.id))).scalars())

    assert first.report.id == second.report.id
    assert len(reports) == 1


async def test_report_generation_after_payment(session, seeded_bot):
    """Русский комментарий: функция `test_report_generation_after_payment` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    fixture = await _paid_order(session, seeded_bot)

    result = await MockPaymentFlowService(session).succeed(fixture.payment.id, send_pdf=True)

    assert result.report.bot_id == seeded_bot.id
    assert result.report.user_id == fixture.user.id
    assert result.report.product_code == "finance_report"


async def test_pdf_created(session, seeded_bot, tmp_path):
    """Русский комментарий: функция `test_pdf_created` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    fixture = await _paid_order(session, seeded_bot)

    result = await MockPaymentFlowService(session).succeed(fixture.payment.id, send_pdf=True)

    assert result.report.pdf_file_path
    assert result.report.pdf_file_path.endswith(".pdf")
    assert Path(result.report.pdf_file_path).exists()


async def test_user_reports_list(session, seeded_bot):
    """Русский комментарий: функция `test_user_reports_list` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    fixture = await _paid_order(session, seeded_bot)
    result = await MockPaymentFlowService(session).succeed(fixture.payment.id, send_pdf=True)

    reports = await ReportRepository(session).list_for_user(bot_id=seeded_bot.id, user_id=fixture.user.id)

    assert result.report.id in {report.id for report in reports}


async def test_admin_pages_available(session):
    """Русский комментарий: функция `test_admin_pages_available` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: функция `override_get_session` в `tests/test_stage2_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        login = await client.get("/admin/login")
        health = await client.get("/healthz")
        admin_without_auth = await client.get("/admin")

    assert login.status_code == 200
    assert health.status_code == 200
    assert admin_without_auth.status_code == 401
