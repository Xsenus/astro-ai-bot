"""Русский комментарий: модуль `tests/test_audit_cost_minimization.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from pathlib import Path

from app.config import Settings
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import get_catalog


ROOT = Path(__file__).resolve().parents[1]


def test_response_catalog_is_machine_readable_and_non_empty():
    """Русский комментарий: функция `test_response_catalog_is_machine_readable_and_non_empty` в `tests/test_audit_cost_minimization.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    catalog = get_catalog()
    assert catalog.get("unknown_command")
    assert catalog.export_payload()["message_count"] >= 50
    assert catalog.export_payload()["intent_count"] >= 20


def test_local_intent_router_handles_payment_duplicate_without_ai():
    """Русский комментарий: функция `test_local_intent_router_handles_payment_duplicate_without_ai` в `tests/test_audit_cost_minimization.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    result = LocalIntentRouter().classify("Кажется, оплатил два раза, что делать?")
    assert result.intent == "payment_duplicate"
    assert result.text


def test_public_storage_mount_removed_from_main():
    """Русский комментарий: функция `test_public_storage_mount_removed_from_main` в `tests/test_audit_cost_minimization.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    main_source = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert 'app.mount("/storage"' not in main_source
    assert 'app.mount("/report-assets"' in main_source


def test_state_changing_mock_webhook_get_removed():
    """Русский комментарий: функция `test_state_changing_mock_webhook_get_removed` в `tests/test_audit_cost_minimization.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    webhooks_source = (ROOT / "app/api/routes/webhooks.py").read_text(encoding="utf-8")
    assert 'mock-payment/{provider_payment_id}/succeed' not in webhooks_source


def test_production_defaults_are_rejected():
    """Русский комментарий: функция `test_production_defaults_are_rejected` в `tests/test_audit_cost_minimization.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    settings = Settings(
        app_env="production",
        debug=False,
        base_url="https://example.com",
        log_level="INFO",
        database_url="postgresql+asyncpg://astro:astro@postgres:5432/astro_ai_bot",
        redis_url="redis://redis:6379/0",
        secret_key="short",
        token_encryption_key="not-a-fernet-key",
        admin_username="admin",
        admin_password="admin",
        admin_session_secret="short",
        bot_polling_enabled=False,
        bot_webhook_enabled=False,
        allow_live_telegram_calls=False,
        telegram_webhook_base_url="https://example.com",
        telegram_webhook_secret="change-me",
        telegram_delivery_enabled=True,
        ai_provider="mock",
        openai_model="gpt-4o-mini",
        openai_timeout_seconds=60,
        allow_live_ai_calls=False,
        ai_max_input_tokens=12000,
        ai_max_output_tokens=6000,
        ai_report_temperature=0.7,
        ai_cost_tracking_enabled=True,
        ai_call_policy="hybrid",
        ai_external_product_codes="vip_all_reports",
        ai_cache_enabled=True,
        ai_cache_ttl_days=365,
        ai_fallback_cache_ttl_hours=6,
        ai_max_retries=0,
        ai_store_prompt_payloads=False,
        default_payment_provider="mock",
        file_storage_path="storage",
        seed_demo_data=True,
        allow_live_payment_calls=False,
        payment_webhook_base_url="https://example.com",
    )
    try:
        settings.validate_runtime()
    except RuntimeError as exc:
        assert "Production configuration error" in str(exc)
    else:
        raise AssertionError("production defaults must be rejected")

from datetime import UTC, date, datetime, timedelta, time as dtime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_cache import AIReportCache
from app.models.report import AIGeneration
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.services.ai.cache import AIReportCacheService
from app.services.reports.generation import ReportGenerationService


async def _create_paid_order(session: AsyncSession, bot, *, telegram_id: int) -> object:
    """Русский комментарий: функция `_create_paid_order` в `tests/test_audit_cost_minimization.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=bot.id,
        telegram_id=telegram_id,
        username=f"cache_{telegram_id}",
        first_name="Анна",
        last_name="Cache",
    )
    profile = await BirthProfileRepository(session).create(
        bot_id=bot.id,
        user_id=user.id,
        name="Анна",
        birth_date=date(1992, 8, 14),
        birth_time=dtime(8, 45),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=bot.id)
    return await OrderRepository(session).create(
        bot_id=bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="paid",
    )


@pytest.mark.asyncio
async def test_second_equivalent_report_uses_application_cache(session, seeded_bot):
    """Русский комментарий: функция `test_second_equivalent_report_uses_application_cache` в `tests/test_audit_cost_minimization.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    first_order = await _create_paid_order(session, seeded_bot, telegram_id=910001)
    first_report = await ReportGenerationService(session).generate_for_order(order=first_order, create_pdf=False)
    assert first_report.status == "ready"

    second_order = await _create_paid_order(session, seeded_bot, telegram_id=910002)
    second_report = await ReportGenerationService(session).generate_for_order(order=second_order, create_pdf=False)
    assert second_report.status == "ready"

    generation = (
        await session.execute(select(AIGeneration).where(AIGeneration.report_id == second_report.id))
    ).scalar_one()
    assert generation.generation_source == "application_cache"
    assert generation.input_tokens == 0
    assert generation.output_tokens == 0

    cache = (await session.execute(select(AIReportCache))).scalars().first()
    assert cache is not None
    assert (cache.hit_count or 0) >= 1


@pytest.mark.asyncio
async def test_ai_cache_accepts_sqlite_naive_expiry_datetime(session, seeded_bot):
    """Русский комментарий: функция `test_ai_cache_accepts_sqlite_naive_expiry_datetime` в `tests/test_audit_cost_minimization.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    cache = AIReportCache(
        bot_id=seeded_bot.id,
        fingerprint="naive-expiry-test",
        product_code="finance_report",
        language="ru",
        provider="mock",
        model="mock-astro-v1",
        content_text="Анна. Денежный стиль. Сильные стороны. Риски. Форматы работы. Рекомендации. Ближайший фокус. Дисклеймер.",
        quality_status="passed",
        quality_score=90,
        expires_at=(datetime.now(UTC) + timedelta(days=1)).replace(tzinfo=None),
    )
    session.add(cache)
    await session.flush()

    result = await AIReportCacheService(session).get_valid("naive-expiry-test")
    assert result is not None
