"""Русский комментарий: Stage 7.8 покрывает Pydantic schema-модели API."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.schemas.admin import AdminDashboardStats
from app.schemas.bots import BotCreate, BotPaymentSettingRead, BotRead, BotReportSettingRead, BotUpdate
from app.schemas.orders import OrderCreate, OrderRead
from app.schemas.payments import PaymentRead
from app.schemas.products import ProductCreate, ProductRead
from app.schemas.reports import ReportRead
from app.schemas.users import UserRead


def now() -> datetime:
    """Русский комментарий: единая timezone-aware дата для schema-тестов."""

    return datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def test_admin_and_bot_schemas_defaults_and_dump() -> None:
    """Русский комментарий: проверяет defaults и сериализацию admin/bot schemas."""

    stats = AdminDashboardStats(bots_count=1, users_count=2, orders_count=3, payments_count=4, reports_count=5)
    create = BotCreate(name="Demo", slug="demo", brand_name="ASTRO", telegram_token="token")
    update = BotUpdate(status="active", brand_primary_color="#000000")
    read = BotRead(
        id=1,
        name="Demo",
        slug="demo",
        telegram_username="demo_bot",
        status="active",
        default_language="ru",
        brand_name="ASTRO",
        created_at=now(),
        updated_at=now(),
    )
    payment_setting = BotPaymentSettingRead(id=1, bot_id=1, provider="mock", is_active=True, created_at=now(), updated_at=now())
    report_setting = BotReportSettingRead(
        id=1,
        bot_id=1,
        pdf_theme="premium",
        primary_color="#7C3AED",
        secondary_color="#F5D0FE",
        logo_file_path=None,
        footer_text="footer",
        disclaimer_text="disclaimer",
        created_at=now(),
        updated_at=now(),
    )

    assert stats.model_dump()["reports_count"] == 5
    assert create.status == "inactive"
    assert create.default_language == "ru"
    assert update.model_dump(exclude_none=True) == {"status": "active", "brand_primary_color": "#000000"}
    assert read.model_dump()["id"] == 1
    assert payment_setting.provider == "mock"
    assert report_setting.primary_color == "#7C3AED"


def test_order_product_payment_report_user_schemas() -> None:
    """Русский комментарий: проверяет все основные read/create schemas API."""

    order_create = OrderCreate(bot_id=1, user_id=2, product_id=3, amount=Decimal("990"))
    order_read = OrderRead(
        id=10,
        bot_id=1,
        user_id=2,
        birth_profile_id=None,
        product_id=3,
        status="completed",
        amount=Decimal("990"),
        currency="RUB",
        created_at=now(),
        paid_at=now(),
        completed_at=now(),
    )
    product_create = ProductCreate(code="finance_report", title="Финансы", price=Decimal("990"))
    product_read = ProductRead(
        id=3,
        bot_id=None,
        code="finance_report",
        title="Финансы",
        description=None,
        price=Decimal("990"),
        currency="RUB",
        is_active=True,
        sort_order=100,
        created_at=now(),
        updated_at=now(),
    )
    payment_read = PaymentRead(
        id=4,
        bot_id=1,
        order_id=10,
        provider="mock",
        provider_payment_id="pay_1",
        status="succeeded",
        payment_url="http://localhost/mock",
        raw_payload={"safe": True},
        created_at=now(),
        updated_at=now(),
    )
    report_read = ReportRead(
        id=5,
        bot_id=1,
        order_id=10,
        user_id=2,
        product_code="finance_report",
        status="ready",
        title="Отчёт",
        content_text="Текст",
        pdf_file_path="storage/reports/report.pdf",
        ai_model="mock",
        prompt_version="v1",
        quality_status="passed",
        quality_score=100,
        quality_warnings=[],
        quality_errors=[],
        created_at=now(),
        updated_at=now(),
    )
    user_read = UserRead(
        id=2,
        bot_id=1,
        telegram_id=123,
        username="demo",
        first_name="Анна",
        last_name=None,
        created_at=now(),
        updated_at=now(),
    )

    assert order_create.currency == "RUB"
    assert order_read.status == "completed"
    assert product_create.currency == "RUB"
    assert product_read.model_dump()["code"] == "finance_report"
    assert payment_read.raw_payload == {"safe": True}
    assert report_read.quality_score == 100
    assert user_read.first_name == "Анна"
