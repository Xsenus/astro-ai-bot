"""Русский комментарий: Stage 7.9 добирает quality-gates, catalog audit и repository branches.

Файл не включает live Telegram, live payments или live OpenAI. Все проверки работают
на SQLite/fake paths и доказывают, что новые скрипты и низкоуровневые сервисы можно
проверять локально без внешних API.
"""

from __future__ import annotations

import json
import sys
from datetime import date, time
from decimal import Decimal
from pathlib import Path

import pytest

from app.models.bot import Bot
from app.models.product import Product
from app.models.prompt import Prompt
from app.models.report import Report
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.prompts import PromptRepository
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import get_catalog
from app.services.reports import ReportGenerationError, ReportGenerationService, ReportRenderer
from app.services.settings.report_settings import ReportSettingsService
from scripts.catalog_quality_audit import audit_catalog, main as catalog_audit_main


@pytest.mark.asyncio
async def test_stage79_repository_filters_and_state_transitions(session, seeded_bot) -> None:
    """Русский комментарий: покрывает фильтры репозиториев и paid/completed переходы заказа."""

    user_repo = UserRepository(session)
    order_repo = OrderRepository(session)
    report_repo = ReportRepository(session)
    product_repo = ProductRepository(session)
    prompt_repo = PromptRepository(session)
    birth_repo = BirthProfileRepository(session)

    user = await user_repo.get_or_create_telegram_user(bot_id=seeded_bot.id, telegram_id=79001, first_name="Repo79")
    product = await product_repo.get_by_code(code="finance_report", bot_id=seeded_bot.id)
    assert product is not None
    profile = await birth_repo.create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Repo79",
        birth_date=date(1990, 5, 17),
        birth_time=time(7, 30),
        birth_city="Москва",
        timezone="Europe/Moscow",
        latitude=Decimal("55.75"),
        longitude=Decimal("37.61"),
    )
    assert await birth_repo.get(profile.id) is not None
    assert (await birth_repo.latest_for_user(bot_id=seeded_bot.id, user_id=user.id)).id == profile.id
    assert len(await birth_repo.list_for_user(bot_id=seeded_bot.id, user_id=user.id)) == 1

    order = await order_repo.create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        product_id=product.id,
        birth_profile_id=profile.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="awaiting_payment",
    )
    assert (await order_repo.get(order.id)).id == order.id
    assert any(item.id == order.id for item in await order_repo.list(bot_id=seeded_bot.id, status="awaiting_payment"))

    paid = await order_repo.mark_paid(order)
    assert paid.status == "paid"
    assert paid.paid_at is not None
    paid_again = await order_repo.mark_paid(order)
    assert paid_again.paid_at == paid.paid_at
    completed = await order_repo.mark_completed(order)
    assert completed.status == "completed"
    assert completed.completed_at is not None

    report = await report_repo.create(
        Report(
            bot_id=seeded_bot.id,
            order_id=order.id,
            user_id=user.id,
            product_code=product.code,
            status="ready",
            title="Repo79 report",
            content_text="Текст отчёта с дисклеймером.",
            quality_status="passed",
        )
    )
    assert (await report_repo.get(report.id)).id == report.id
    assert (await report_repo.get_for_user(report_id=report.id, bot_id=seeded_bot.id, user_id=user.id)).id == report.id
    assert await report_repo.get_for_user(report_id=report.id, bot_id=seeded_bot.id, user_id=999999) is None
    assert (await report_repo.get_by_order_id(order.id)).id == report.id
    assert (await report_repo.get_by_order(order.id, bot_id=seeded_bot.id, product_code=product.code)).id == report.id
    with pytest.raises(ValueError):
        await report_repo.get_by_order(None)
    assert any(item.id == report.id for item in await report_repo.list(bot_id=seeded_bot.id, user_id=user.id, status="ready"))
    assert any(item.id == report.id for item in await report_repo.list_for_user(bot_id=seeded_bot.id, user_id=user.id))

    assert len(await user_repo.list_by_bot(seeded_bot.id)) >= 1
    assert len(await user_repo.list(bot_id=seeded_bot.id)) >= 1
    assert len(await user_repo.list()) >= 1
    assert await prompt_repo.get_active(code="finance_report", bot_id=None) is not None
    assert any(prompt.code == "finance_report" for prompt in await prompt_repo.list())


@pytest.mark.asyncio
async def test_stage79_product_override_and_report_settings_creation(session, seeded_bot) -> None:
    """Русский комментарий: проверяет bot-specific product override и создание report settings для нового бота."""

    second_bot = Bot(
        name="Stage79 Bot",
        slug="stage79-bot",
        status="active",
        default_language="ru",
        brand_name="STAGE79",
        brand_primary_color="#111111",
        brand_secondary_color="#222222",
        support_url="https://example.test/support",
    )
    session.add(second_bot)
    await session.flush()
    override = Product(
        bot_id=second_bot.id,
        code="finance_report",
        title="Финансы Stage79",
        description="Bot-specific override",
        price=Decimal("777"),
        currency="RUB",
        is_active=True,
        sort_order=1,
    )
    await ProductRepository(session).create(override)
    session.add(
        Prompt(
            bot_id=second_bot.id,
            code="finance_report",
            version="stage79",
            system_prompt="Локальный stage79 prompt.",
            user_prompt_template="Сформируй отчёт для {name}.",
            is_active=True,
        )
    )
    await session.flush()

    products = await ProductRepository(session).list_for_bot(bot_id=second_bot.id, only_active=True, include_free=False)
    by_code = {product.code: product for product in products}
    assert by_code["finance_report"].id == override.id
    assert (await ProductRepository(session).get_by_code(code="finance_report", bot_id=second_bot.id)).id == override.id
    assert await ProductRepository(session).get(product_id=override.id) is not None

    setting = await ReportSettingsService(session).get_or_create(second_bot.id)
    assert setting.primary_color == "#111111"
    assert setting.contact_text == "https://example.test/support"

    prompt = await PromptRepository(session).get_active(code="finance_report", bot_id=second_bot.id)
    assert prompt is not None
    assert prompt.version == "stage79"
    assert any(item.id == prompt.id for item in await PromptRepository(session).list(bot_id=second_bot.id))


def test_stage79_report_lazy_exports_and_unknown_attribute() -> None:
    """Русский комментарий: проверяет lazy exports report package и безопасный AttributeError."""

    assert ReportGenerationError.__name__ == "ReportGenerationError"
    assert ReportGenerationService.__name__ == "ReportGenerationService"
    assert ReportRenderer.__name__ == "ReportRenderer"
    import app.services.reports as reports_package

    with pytest.raises(AttributeError):
        getattr(reports_package, "UnknownReportService")


def test_stage79_catalog_quality_audit_and_cli(monkeypatch, capsys) -> None:
    """Русский комментарий: проверяет новый catalog quality gate и JSON-CLI режим."""

    result = audit_catalog(min_messages=8000, min_intents=7800)
    assert result.passed is True
    assert result.message_count >= 7800
    assert result.intent_count >= 7800
    assert result.pattern_count >= 15000
    assert not result.invalid_patterns
    assert not result.missing_response_keys

    monkeypatch.setattr(sys, "argv", ["catalog_quality_audit.py", "--json", "--min-messages", "8000", "--min-intents", "7800"])
    assert catalog_audit_main() == 0
    output = capsys.readouterr().out
    payload = json.loads(output)
    assert payload["passed"] is True
    assert payload["message_count"] == result.message_count


def test_stage79_expanded_catalog_answers_deep_matrix_locally() -> None:
    """Русский комментарий: проверяет новые глубокие sign/house/planet/aspect ответы без OpenAI."""

    catalog = get_catalog()
    payload = catalog.export_payload()
    assert payload["message_count"] >= 7800
    assert payload["intent_count"] >= 7800
    assert payload["pattern_count"] >= 15000

    router = LocalIntentRouter()
    examples = [
        "Венера в Телец для финансовый отчёт",
        "Овен 2 дом финансовый отчёт",
        "Марс 10 дом VIP-пакет",
        "Луна Сатурн оппозиция детский отчёт",
        "docker compose build timeout",
    ]
    for text in examples:
        result = router.classify(text)
        assert result.intent != "unknown", text
        assert result.text


def test_stage79_coverage_wrapper_uses_chunked_pytest_cov_to_avoid_sandbox_oom() -> None:
    """Русский комментарий: фиксирует chunked coverage wrapper для большой базы ответов."""

    text = Path("scripts/coverage_report.sh").read_text(encoding="utf-8")
    runner = Path("scripts/run_tests_chunked.py").read_text(encoding="utf-8")
    assert "run_tests_chunked.py --coverage" in text
    assert "coverage run" not in text
    assert "--cov=app" in runner
    assert "--cov=scripts" in runner
    assert "pytest_cov.plugin" in runner
