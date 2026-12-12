"""Русский комментарий: модуль `tests/test_stage2_telegram_flow.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select

from app.models.report import Report
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.payments.mock_flow import MockPaymentFlowService


async def create_user_and_profile(session, bot_id: int):
    """Русский комментарий: функция `create_user_and_profile` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    flow = BotFlowService(session)
    user = await flow.upsert_user(
        bot_id=bot_id,
        telegram_user=TelegramUserData(telegram_id=1001, username="astro_user", first_name="Анна"),
    )
    result = await flow.create_birth_profile_and_mini_report(
        bot_id=bot_id,
        user=user,
        payload=BirthProfileInput(
            name="Анна",
            birth_date="14.08.1992",
            birth_time="08:45",
            birth_city="Москва",
        ),
    )
    return user, result.birth_profile, result.report


async def test_start_user_creation(session, seeded_bot):
    """Русский комментарий: функция `test_start_user_creation` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = await BotFlowService(session).upsert_user(
        bot_id=seeded_bot.id,
        telegram_user=TelegramUserData(telegram_id=42, username="alice", first_name="Alice"),
    )
    await session.flush()

    assert user.id is not None
    assert user.bot_id == seeded_bot.id
    assert user.telegram_id == 42
    assert user.username == "alice"


async def test_birth_profile_creation(session, seeded_bot):
    """Русский комментарий: функция `test_birth_profile_creation` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user, profile, mini_report = await create_user_and_profile(session, seeded_bot.id)

    latest = await BirthProfileRepository(session).get_latest_for_user(bot_id=seeded_bot.id, user_id=user.id)
    assert latest.id == profile.id
    assert profile.bot_id == seeded_bot.id
    assert profile.name == "Анна"
    assert mini_report.bot_id == seeded_bot.id
    assert mini_report.product_code == "free_mini_report"
    assert mini_report.status == "ready"


async def test_products_loaded_from_seed(session, seeded_bot):
    """Русский комментарий: функция `test_products_loaded_from_seed` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    products = await BotFlowService(session).list_paid_products(bot_id=seeded_bot.id)
    codes = [p.code for p in products]

    assert codes == [
        "finance_report",
        "relationship_report",
        "child_report",
        "solar_year_report",
        "vip_all_reports",
    ]


async def test_create_order_with_bot_id(session, seeded_bot):
    """Русский комментарий: функция `test_create_order_with_bot_id` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user, profile, _ = await create_user_and_profile(session, seeded_bot.id)
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    result = await BotFlowService(session).create_order_and_payment(
        bot_id=seeded_bot.id,
        user=user,
        product_id=product.id,
        birth_profile_id=profile.id,
    )

    assert result.order.bot_id == seeded_bot.id
    assert result.order.user_id == user.id
    assert result.order.birth_profile_id == profile.id
    assert result.order.status == "awaiting_payment"


async def test_mock_payment_creation(session, seeded_bot):
    """Русский комментарий: функция `test_mock_payment_creation` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user, profile, _ = await create_user_and_profile(session, seeded_bot.id)
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    result = await BotFlowService(session).create_order_and_payment(
        bot_id=seeded_bot.id,
        user=user,
        product_id=product.id,
        birth_profile_id=profile.id,
    )

    assert result.payment.bot_id == seeded_bot.id
    assert result.payment.provider == "mock"
    assert result.payment.status == "pending"
    assert result.payment.payment_url.endswith(f"/mock-payments/{result.payment.id}")


async def test_mock_payment_success(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_mock_payment_success` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    user, profile, _ = await create_user_and_profile(session, seeded_bot.id)
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    result = await BotFlowService(session).create_order_and_payment(
        bot_id=seeded_bot.id,
        user=user,
        product_id=product.id,
        birth_profile_id=profile.id,
    )

    paid = await MockPaymentFlowService(session).succeed(result.payment.id)
    order = await OrderRepository(session).get(result.order.id)

    assert paid.payment.status == "succeeded"
    assert order.status == "completed"
    assert paid.report.status == "ready"


async def test_payment_idempotency(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_payment_idempotency` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    user, profile, _ = await create_user_and_profile(session, seeded_bot.id)
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    result = await BotFlowService(session).create_order_and_payment(
        bot_id=seeded_bot.id,
        user=user,
        product_id=product.id,
        birth_profile_id=profile.id,
    )

    first = await MockPaymentFlowService(session).succeed(result.payment.id)
    second = await MockPaymentFlowService(session).succeed(result.payment.id)
    report_count = (await session.execute(select(func.count()).select_from(Report).where(Report.order_id == result.order.id))).scalar()

    assert first.report.id == second.report.id
    assert report_count == 1
    assert second.already_succeeded is True


async def test_report_generation_after_payment(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_report_generation_after_payment` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    user, profile, _ = await create_user_and_profile(session, seeded_bot.id)
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    order_payment = await BotFlowService(session).create_order_and_payment(
        bot_id=seeded_bot.id,
        user=user,
        product_id=product.id,
        birth_profile_id=profile.id,
    )
    result = await MockPaymentFlowService(session).succeed(order_payment.payment.id)

    assert result.report.bot_id == seeded_bot.id
    assert result.report.user_id == user.id
    assert result.report.order_id == order_payment.order.id
    assert result.report.product_code == "relationship_report"


async def test_pdf_created(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_pdf_created` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    user, profile, _ = await create_user_and_profile(session, seeded_bot.id)
    product = await ProductRepository(session).get_by_code(code="solar_year_report", bot_id=seeded_bot.id)
    order_payment = await BotFlowService(session).create_order_and_payment(
        bot_id=seeded_bot.id,
        user=user,
        product_id=product.id,
        birth_profile_id=profile.id,
    )
    result = await MockPaymentFlowService(session).succeed(order_payment.payment.id)

    assert result.report.pdf_file_path
    assert Path(result.report.pdf_file_path).exists()
    assert result.report.pdf_file_path.endswith(".pdf")


async def test_user_reports_list(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_user_reports_list` в `tests/test_stage2_telegram_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    user, profile, mini_report = await create_user_and_profile(session, seeded_bot.id)
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order_payment = await BotFlowService(session).create_order_and_payment(
        bot_id=seeded_bot.id,
        user=user,
        product_id=product.id,
        birth_profile_id=profile.id,
    )
    paid = await MockPaymentFlowService(session).succeed(order_payment.payment.id)
    reports = await ReportRepository(session).list_for_user(bot_id=seeded_bot.id, user_id=user.id)
    report_ids = {report.id for report in reports}

    assert mini_report.id in report_ids
    assert paid.report.id in report_ids
