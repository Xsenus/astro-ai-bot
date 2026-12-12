"""Русский комментарий: модуль `tests/conftest.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import os

import importlib.util
import sys

if importlib.util.find_spec("aiosqlite") is None:
    from tests._compat import aiosqlite_stub as _aiosqlite_stub

    sys.modules.setdefault("aiosqlite", _aiosqlite_stub)

if importlib.util.find_spec("aiogram") is None:
    from tests._compat.aiogram_stub import install as _install_aiogram_stub

    _install_aiogram_stub()

from collections.abc import AsyncGenerator
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Tests must be deterministic even when executed through docker compose, where
# application .env values are already present. Use SQLite for unit tests and
# disable real Telegram/payment integrations unconditionally.
os.environ.update(
    {
        "APP_ENV": "test",
        "DEBUG": "true",
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "SECRET_KEY": "test-secret",
        "TOKEN_ENCRYPTION_KEY": "replace-with-fernet-key",
        "ADMIN_USERNAME": "admin",
        "ADMIN_PASSWORD": "password",
        "BASE_URL": "http://testserver",
        "BOT_POLLING_ENABLED": "false",
        "BOT_WEBHOOK_ENABLED": "false",
        "ALLOW_LIVE_TELEGRAM_CALLS": "false",
        "TELEGRAM_WEBHOOK_BASE_URL": "http://testserver",
        "TELEGRAM_WEBHOOK_SECRET": "test-webhook-secret",
        "TELEGRAM_DELIVERY_ENABLED": "true",
        "BOT_TEST_MODE": "true",
        "AI_PROVIDER": "mock",
        "OPENAI_API_KEY": "",
        "OPENAI_BASE_URL": "https://api.openai.com/v1",
        "OPENAI_MODEL": "gpt-4o-mini",
        "OPENAI_TIMEOUT_SECONDS": "60",
        "ALLOW_LIVE_AI_CALLS": "false",
        "AI_MAX_INPUT_TOKENS": "12000",
        "AI_MAX_OUTPUT_TOKENS": "6000",
        "AI_REPORT_TEMPERATURE": "0.7",
        "AI_COST_TRACKING_ENABLED": "true",
        "DEFAULT_PAYMENT_PROVIDER": "mock",
        "ALLOW_LIVE_PAYMENT_CALLS": "false",
        "YOOKASSA_TEST_SHOP_CALLS": "false",
        "CRYPTO_PAY_TESTNET_CALLS": "false",
        "PAYMENT_WEBHOOK_BASE_URL": "http://testserver",
        "PRODAMUS_TEST_MODE": "true",
        "TELEGRAM_STARS_TEST_MODE": "true",
        "TELEGRAM_STARS_LIVE_PILOT": "null",
        "TELEGRAM_API_TEST_ENVIRONMENT": "false",
        "ASTRO_EPHEMERIS_ENABLED": "false",
        "MINIAPP_PUBLIC_URL": "",
        "PRACTICE_REMINDERS_ENABLED": "false",
        "WEB_SHOP_ENABLED": "false",
        "PDF_RENDERER": "fallback",
        "FILE_STORAGE_PATH": "storage",
        "PDF_RENDER_ENGINE": "fallback",
        "PDF_ENGINE": "fallback",
    }
)

from app.database import Base  # noqa: E402
import app.models  # noqa: E402,F401
from app.models.bot import Bot, BotPaymentSetting, BotReportSetting  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.models.prompt import Prompt  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Не даёт тестовым заказам перезаписать отчёты и логотипы рабочего бота."""
    from app.config import settings

    root = tmp_path / "storage"
    monkeypatch.setattr(settings, "file_storage_path", root)
    monkeypatch.setattr(settings, "storage_path", root)
    monkeypatch.setattr(settings, "reports_storage_path", root / "reports")
    monkeypatch.setattr(settings, "logos_storage_path", root / "logos")


@pytest.fixture()
async def session() -> AsyncGenerator[AsyncSession, None]:
    """Русский комментарий: функция `session` в `tests/conftest.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as db:
        yield db
    await engine.dispose()


@pytest.fixture()
async def seeded_bot(session: AsyncSession) -> Bot:
    """Русский комментарий: функция `seeded_bot` в `tests/conftest.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = Bot(
        name="Demo Astro Bot",
        slug="demo-astro",
        status="active",
        default_language="ru",
        brand_name="ASTRO AI",
        brand_primary_color="#7C3AED",
        brand_secondary_color="#F5D0FE",
        welcome_text="Привет! Я помогу подготовить персональный астрологический мини-разбор по твоим данным рождения. Это займёт пару минут.",
    )
    session.add(bot)
    await session.flush()
    session.add(BotPaymentSetting(bot_id=bot.id, provider="mock", is_active=True))
    session.add(
        BotReportSetting(
            bot_id=bot.id,
            pdf_theme="cosmic_luxury",
            primary_color="#7C3AED",
            secondary_color="#F5D0FE",
            footer_text="ASTRO AI · персональный цифровой отчёт",
        )
    )
    products = [
        ("free_mini_report", "Бесплатный мини-отчёт", Decimal("0"), 10),
        ("finance_report", "Финансы", Decimal("990"), 20),
        ("relationship_report", "Отношения", Decimal("990"), 30),
        ("child_report", "Детский гороскоп", Decimal("1290"), 40),
        ("solar_year_report", "Соляр на год", Decimal("1490"), 50),
        ("vip_all_reports", "VIP-пакет", Decimal("2990"), 60),
    ]
    for code, title, price, sort_order in products:
        session.add(
            Product(
                bot_id=None,
                code=code,
                title=title,
                description=title,
                price=price,
                currency="RUB",
                is_active=True,
                sort_order=sort_order,
            )
        )
        session.add(
            Prompt(
                bot_id=None,
                code=code,
                version="v1",
                system_prompt="Ты бережный астрологический аналитик.",
                user_prompt_template=f"Создай отчёт {code} для {{name}}. Astro: {{astro_json}}",
                safety_rules="Без медицинских диагнозов, финансовых гарантий и фатализма.",
                output_structure="Разделы отчёта, рекомендации и дисклеймер.",
                is_active=True,
            )
        )
    await session.flush()
    return bot
