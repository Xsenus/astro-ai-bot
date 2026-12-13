"""Русский комментарий: Stage 7.7 закрывает совместимые wrapper-модули, схемы и простые utils.

Эти тесты нужны не ради бизнес-фич, а чтобы устаревшие import aliases,
queue-заглушки и маленькие helper-функции оставались проверенными и не снижали
общий coverage gate.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import importlib
import importlib.util
import sys
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.helpers import get_or_create_user_from_telegram, user_from_callback, user_from_message
from app.bot.languages import localize_update
from app.bot.middlewares.bot_context import BotContextMiddleware
from app.bot.middlewares.database import DatabaseSessionMiddleware
from app.bot.middlewares.logging import UpdateLoggingMiddleware
from app.bot.mock_flow import MockOrderPaymentResult, MockTelegramFlow
from app.bot.routers import setup_dispatcher
from app.schemas.admin import AdminDashboardStats
from app.schemas.payments import PaymentRead
from app.services.admin.permissions import PERMISSIONS, has_permission
from app.services.payments.flow import PaymentFlowError, PaymentFlowService
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.payment_provider_manager import PaymentProviderManager as CompatPaymentProviderManager
from app.services.pdf import PDFGenerator as PDFGeneratorFromPackage
from app.services.pdf.generator import PDFGenerator as PDFGeneratorFromCompat
from app.services.reports.pdf_generator import PDFGenerator
from app.services.reports.renderer import ReportRenderer
from app.services.reports.report_renderer import ReportRenderer as ReportRendererCompat
from app.services.reports.report_theme import DEFAULT_DISCLAIMER, ReportTheme, build_theme
from app.services.telegram.delivery import TelegramDeliveryService as TelegramDeliveryCompat
from app.services.telegram_delivery import TelegramDeliveryService
from app.utils.files import ensure_dir, unique_filename
from app.utils.money import format_money
from app.utils.security import mask_secret, sha256_hex, verify_secret


class FakeTelegramUser:
    """Русский комментарий: минимальная модель Telegram user для helper-тестов."""

    id = 88001
    username = "helper_user"
    first_name = "Helper"
    last_name = "User"


@pytest.mark.asyncio
async def test_bot_helpers_create_user_from_message_and_callback(session, seeded_bot):
    """Русский комментарий: проверяет helper-функции создания пользователя из Telegram объектов."""

    telegram_user = FakeTelegramUser()
    user = await get_or_create_user_from_telegram(session, bot_id=seeded_bot.id, telegram_user=telegram_user)
    assert user.telegram_id == telegram_user.id

    message = SimpleNamespace(from_user=telegram_user)
    callback = SimpleNamespace(from_user=telegram_user)
    assert (await user_from_message(session, seeded_bot.id, message)).id == user.id
    assert (await user_from_callback(session, seeded_bot.id, callback)).id == user.id
    with pytest.raises(ValueError):
        await get_or_create_user_from_telegram(session, bot_id=seeded_bot.id, telegram_user=None)


@pytest.mark.asyncio
async def test_mock_telegram_flow_happy_path_and_payment_flow(session, seeded_bot):
    """Русский комментарий: покрывает dev/mock Telegram flow helper без реального Telegram."""

    flow = MockTelegramFlow(session)
    user = await flow.start(bot_id=seeded_bot.id, telegram_id=88002, username="mockflow", first_name="Mock")
    profile = await flow.create_birth_profile(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Mock Flow",
        birth_date=datetime(1992, 8, 14, tzinfo=UTC).date(),
        birth_time=None,
        birth_city="Москва",
    )
    text = await flow.generate_free_mini_report(bot_id=seeded_bot.id, profile=profile)
    assert "Mock Flow" in text
    result = await flow.create_order_and_payment(bot_id=seeded_bot.id, user_id=user.id, product_code="finance_report")
    assert isinstance(result, MockOrderPaymentResult)
    report = await flow.pay(result.payment.id)
    assert report.status == "ready"
    with pytest.raises(ValueError):
        await flow.create_order_and_payment(bot_id=seeded_bot.id, user_id=user.id, product_code="missing_product")


@pytest.mark.asyncio
async def test_payment_flow_service_success_and_error(session, seeded_bot):
    """Русский комментарий: проверяет совместимый PaymentFlowService поверх нового processing слоя."""

    flow = MockTelegramFlow(session)
    user = await flow.start(bot_id=seeded_bot.id, telegram_id=88003)
    await flow.create_birth_profile(bot_id=seeded_bot.id, user_id=user.id, name="Pay Flow", birth_date=datetime(1990, 1, 1, tzinfo=UTC).date(), birth_time=None, birth_city="Москва")
    order_payment = await flow.create_order_and_payment(bot_id=seeded_bot.id, user_id=user.id, product_code="finance_report")
    payment, report = await PaymentFlowService(session).succeed_mock_payment(order_payment.payment.id, send_telegram=False)
    assert payment.status == "succeeded"
    assert report is not None and report.status == "ready"
    with pytest.raises(PaymentFlowError):
        await PaymentFlowService(session).succeed_mock_payment(999999, send_telegram=False)


@pytest.mark.asyncio
async def test_dispatcher_setup_and_compat_imports(session):
    """Русский комментарий: проверяет router setup и совместимые import aliases."""

    from aiogram import Dispatcher

    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    dispatcher = setup_dispatcher(Dispatcher(), bot_id=1, session_factory=maker)
    database, tenant, language, logging = list(dispatcher.update.outer_middleware)[-4:]
    assert type(database) is DatabaseSessionMiddleware
    assert type(tenant) is BotContextMiddleware
    assert language is localize_update
    assert type(logging) is UpdateLoggingMiddleware
    assert dispatcher.sub_routers
    assert CompatPaymentProviderManager is PaymentProviderManager
    assert PDFGeneratorFromPackage is PDFGenerator
    assert PDFGeneratorFromCompat is PDFGenerator
    assert ReportRendererCompat is ReportRenderer
    assert TelegramDeliveryCompat is TelegramDeliveryService
    assert isinstance(build_theme(SimpleNamespace(brand_name="ASTRO AI")), ReportTheme)
    assert "не заменяет" in DEFAULT_DISCLAIMER.lower()


def test_schemas_permissions_utils_and_workers(tmp_path, monkeypatch):
    """Русский комментарий: покрывает pydantic-схемы, permissions, utils и celery task stubs."""

    stats = AdminDashboardStats(bots_count=1, users_count=2, orders_count=3, payments_count=4, reports_count=5)
    assert stats.reports_count == 5
    payment = PaymentRead(
        id=1,
        bot_id=2,
        order_id=3,
        provider="mock",
        provider_payment_id="pay_1",
        status="pending",
        payment_url="http://pay.local",
        raw_payload={"safe": True},
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    assert payment.provider == "mock"
    assert PERMISSIONS
    assert has_permission("admin", "reports.manage") is True
    assert has_permission("", "reports.manage") is False
    assert has_permission("admin", "") is False

    directory = ensure_dir(tmp_path / "nested")
    assert directory.exists()
    generated = unique_filename("report", "pdf")
    assert generated.startswith("report_") and generated.endswith(".pdf")
    assert format_money(Decimal("990.00")) == "990 ₽"
    assert format_money(Decimal("990.50"), "USD") == "990.50 USD"
    assert sha256_hex("abc") == sha256_hex("abc")
    assert verify_secret("secret", "secret") is True
    assert verify_secret("secret", "wrong") is False
    assert mask_secret(None) is None
    assert mask_secret("abc") == "***"
    assert mask_secret("abcdefghijk", visible=3).startswith("abc…")

    if importlib.util.find_spec("celery") is None:
        class FakeCelery:
            """Русский комментарий: минимальный Celery shim для sandbox без зависимости."""

            def __init__(self, *args, **kwargs):
                """Русский комментарий: совместимый конструктор fake Celery."""

                self.conf = SimpleNamespace(update=lambda **kw: None)

            def task(self, name=None):
                """Русский комментарий: возвращает decorator, добавляющий метод run."""

                def decorator(func):
                    """Русский комментарий: wrapper сохраняет исходную функцию как run."""

                    return SimpleNamespace(run=func, name=name)

                return decorator

        monkeypatch.setitem(sys.modules, "celery", SimpleNamespace(Celery=FakeCelery))

    tasks = importlib.import_module("app.workers.tasks")
    assert tasks.generate_report_task.run(42) == {"status": "queued", "order_id": 42}
    assert tasks.send_report_to_user_task.run(24) == {"status": "queued", "report_id": 24}
