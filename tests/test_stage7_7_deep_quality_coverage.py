"""Русский комментарий: Stage 7.7 усиливает покрытие веток доставки, runtime, AI и payment provider.

Тесты ниже не добавляют live-интеграции. Все сетевые Telegram/OpenAI/платёжные
части подменяются локальными fake-классами, чтобы проверить поведение без
обращений наружу и зафиксировать fail-safe ветки.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.models.admin_log import AdminLog
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.order import Order
from app.models.product import Product
from app.models.report import Report
from app.models.user import User
from app.services.ai.base import AIReportResponse
from app.services.ai.report_generator import ReportGenerator
from app.services.bots.bot_manager import BotManager, DRY_RUN_TOKEN, RegisteredBot
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.base import PaymentCreateRequest, PaymentWebhookEvent
from app.services.payments.processing import PaymentProcessingError, PaymentProcessingService
from app.services.payments.prodamus_provider import ProdamusProvider
from app.services.payments.telegram_stars_provider import TelegramStarsProvider
from app.services.payments.yookassa_provider import YooKassaProvider
from app.services.prompts.service import PromptService, SafeFormatDict
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryService


async def _make_domain(session, bot: Bot, *, product_code: str = "finance_report"):
    """Русский комментарий: создать пользователя, профиль, продукт и заказ для unit-тестов."""

    user = User(bot_id=bot.id, telegram_id=700700, username="stage77", first_name="Stage", last_name="Seven")
    session.add(user)
    await session.flush()
    profile = BirthProfile(
        bot_id=bot.id,
        user_id=user.id,
        name="Stage Seven",
        birth_date=date(1992, 8, 14),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    session.add(profile)
    product = Product(bot_id=bot.id, code=product_code, title="Stage 7.7 Product", price=Decimal("777.00"), currency="RUB", is_active=True)
    session.add(product)
    await session.flush()
    order = Order(
        bot_id=bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=product.price,
        currency=product.currency,
        status="awaiting_payment",
    )
    session.add(order)
    await session.flush()
    return user, profile, product, order


@pytest.mark.asyncio
async def test_telegram_delivery_disabled_and_missing_pdf_are_logged(session, seeded_bot, monkeypatch):
    """Русский комментарий: проверяет отключённую доставку и безопасную ошибку отсутствующего PDF."""

    service = TelegramDeliveryService(session)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", False)
    disabled = await service.send_message(bot_id=seeded_bot.id, telegram_id=123, text="Тест")
    assert disabled.ok is False
    assert disabled.simulated is True
    assert "disabled" in disabled.message.lower()

    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    missing = await service.send_document(bot_id=seeded_bot.id, telegram_id=123, file_path="storage/reports/missing.pdf")
    assert missing.ok is False
    assert missing.simulated is True
    assert missing.message == "PDF file is missing"

    logs = list((await session.execute(select(AdminLog).where(AdminLog.entity_type == "telegram"))).scalars())
    assert len(logs) >= 2


@pytest.mark.asyncio
async def test_telegram_delivery_token_edge_cases_and_resend_paths(session, seeded_bot, monkeypatch):
    """Русский комментарий: покрывает missing/decrypt token, resend без PDF и helper send_report_pdf."""

    service = TelegramDeliveryService(session)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    no_token = await service.send_message(bot_id=seeded_bot.id, telegram_id=456, text="Live требует токен")
    assert no_token.ok is False
    assert "token" in no_token.message.lower()

    seeded_bot.telegram_token_encrypted = "broken-token"
    await session.flush()
    bad_token = await service.send_message(bot_id=seeded_bot.id, telegram_id=456, text="Live требует валидный токен")
    assert bad_token.ok is False
    assert "decrypt" in bad_token.message.lower()

    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    seeded_bot.telegram_token_encrypted = None
    user, _profile, _product, order = await _make_domain(session, seeded_bot)
    report = Report(
        bot_id=seeded_bot.id,
        order_id=order.id,
        user_id=user.id,
        product_code="finance_report",
        status="ready",
        title="Отчёт без PDF",
        content_text="Текстовый отчёт без файла PDF",
    )
    session.add(report)
    await session.flush()

    text_resend = await service.resend_report(report.id)
    assert text_resend.ok is True
    assert text_resend.report_id == report.id
    assert await service.send_report_pdf(bot=seeded_bot, user=SimpleNamespace(id=user.id, telegram_id=None), report=report) is False
    assert await service.send_report_pdf_from_db_token(report) is True


@pytest.mark.asyncio
async def test_telegram_delivery_live_branches_are_fake_and_safe(session, seeded_bot, monkeypatch):
    """Русский комментарий: live-ветки Telegram покрываются fake Bot без сети."""

    class FakeSession:
        """Русский комментарий: fake session закрывается как настоящая aiogram-сессия."""

        async def close(self):
            """Русский комментарий: закрытие fake-сессии ничего не делает."""

            return None

    class FakeBot:
        """Русский комментарий: fake Bot имитирует успешную отправку сообщения и документа."""

        def __init__(self, token, default=None):
            """Русский комментарий: сохраняет токен и session для совместимости."""

            self.token = token
            self.default = default
            self.session = FakeSession()

        async def send_message(self, chat_id, text):
            """Русский комментарий: fake отправка сообщения без сети."""

            assert chat_id == 999
            assert text
            return True

        async def send_document(self, chat_id, document, caption=None):
            """Русский комментарий: fake отправка документа без сети."""

            assert chat_id == 999
            assert getattr(document, "path", None)
            return True

    class FakeDefault:
        """Русский комментарий: fake DefaultBotProperties."""

        def __init__(self, parse_mode=None):
            """Русский комментарий: сохраняет parse_mode."""

            self.parse_mode = parse_mode

    class FakeFile:
        """Русский комментарий: fake FSInputFile с путём к PDF."""

        def __init__(self, path):
            """Русский комментарий: сохраняет путь."""

            self.path = path

    import aiogram
    import aiogram.client.default as default_mod
    import aiogram.types as types_mod

    monkeypatch.setattr(aiogram, "Bot", FakeBot)
    monkeypatch.setattr(default_mod, "DefaultBotProperties", FakeDefault)
    monkeypatch.setattr(types_mod, "FSInputFile", FakeFile)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt("123456:abcdefABCDEF")
    await session.flush()

    reports_root = settings.reports_storage_path
    reports_root.mkdir(parents=True, exist_ok=True)
    pdf = reports_root / "stage77_live_fake.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%fake\n")

    service = TelegramDeliveryService(session)
    message = await service.send_message(bot_id=seeded_bot.id, telegram_id=999, text="Live fake")
    document = await service.send_document(bot_id=seeded_bot.id, telegram_id=999, file_path=pdf, caption="PDF")
    assert message.ok is True and message.simulated is False
    assert document.ok is True and document.simulated is False


@pytest.mark.asyncio
async def test_telegram_delivery_live_exception_and_path_boundary(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: проверяет live exception branch и запрет файлов вне storage/reports."""

    class FailingSession:
        """Русский комментарий: fake session закрывается после ошибки."""

        async def close(self):
            """Русский комментарий: закрытие fake-сессии."""

            return None

    class FailingBot:
        """Русский комментарий: fake Bot всегда падает при отправке."""

        def __init__(self, token, default=None):
            """Русский комментарий: совместимый конструктор."""

            self.session = FailingSession()

        async def send_message(self, chat_id, text):
            """Русский комментарий: имитирует Telegram API error."""

            raise RuntimeError("telegram down")

    import aiogram

    monkeypatch.setattr(aiogram, "Bot", FailingBot)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt("123456:abcdefABCDEF")
    await session.flush()

    service = TelegramDeliveryService(session)
    failed = await service.send_message(bot_id=seeded_bot.id, telegram_id=999, text="Падает")
    assert failed.ok is False
    assert "telegram down" in failed.message

    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"%PDF-1.4\n")
    assert service._normalize_path(outside) is None


@pytest.mark.asyncio
async def test_bot_manager_dry_run_and_error_paths(session, seeded_bot, monkeypatch):
    """Русский комментарий: покрывает manager refresh/start/process/error без live Telegram."""

    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    manager = BotManager(maker)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    monkeypatch.setattr(settings, "bot_polling_enabled", False)
    loaded = await manager.refresh()
    assert loaded
    await manager.start_polling()
    assert manager.telegram_bots == {}

    payload = {
        "update_id": 7701,
        "message": {
            "message_id": 1,
            "date": 1,
            "chat": {"id": 700700, "type": "private"},
            "from": {"id": 700700, "is_bot": False, "first_name": "Stage"},
            "text": "/start",
        },
    }
    result = await manager.process_update(bot_id=seeded_bot.id, payload=payload)
    assert result.ok is True
    assert result.mode == "dev-simulation"
    assert result.live_call_allowed is False

    missing = await manager.handle_webhook_update(bot_id=999999, payload=payload, require_secret=False)
    assert missing.ok is False
    assert missing.error == "bot_not_found"

    prepared = await manager.set_webhook_prepared_only(bot_id=seeded_bot.id, url="https://example.test/hook", secret="secret")
    assert prepared["secret_token"] == "masked"
    await manager.shutdown()


@pytest.mark.asyncio
async def test_bot_manager_live_missing_token_and_dry_run_bot_fallback(session, seeded_bot, monkeypatch):
    """Русский комментарий: проверяет live missing-token и fallback при ошибке создания dry-run Bot."""

    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    manager = BotManager(maker)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)

    payload = {"update_id": 1, "message": {"chat": {"id": 1, "type": "private"}, "from": {"id": 1, "is_bot": False}, "text": "/start"}}
    missing = await manager.process_update(bot_id=seeded_bot.id, payload=payload)
    assert missing.ok is False
    assert missing.error == "telegram_token_missing"

    registered = RegisteredBot(
        id=seeded_bot.id,
        slug=seeded_bot.slug,
        name=seeded_bot.name,
        username=None,
        token=None,
        token_mask="—",
        language="ru",
        brand_name="ASTRO AI",
        status="active",
    )

    class SometimesFailingBot:
        """Русский комментарий: первый вызов падает, второй создаёт dry-run bot."""

        calls = 0

        def __init__(self, token, session=None, default=None):
            """Русский комментарий: имитирует ошибку конструктора aiogram Bot."""

            type(self).calls += 1
            if type(self).calls == 1:
                raise RuntimeError("bad token")
            self.token = token
            self.session = session
            self.default = default

    monkeypatch.setattr("app.services.bots.bot_manager.AiogramBot", SometimesFailingBot)
    bot = manager._create_aiogram_bot(registered, dry_run=True)
    assert bot.token == DRY_RUN_TOKEN
    assert isinstance(bot.session, DryRunTelegramSession)


@pytest.mark.asyncio
async def test_payment_provider_additional_edges(monkeypatch):
    """Русский комментарий: закрывает дополнительные ветки YooKassa/Prodamus/Telegram Stars."""

    request = PaymentCreateRequest(bot_id=1, order_id=22, user_id=33, product_code="vip_all_reports", amount=Decimal("2990"), currency="RUB", description="Stage 7.7 payment")
    monkeypatch.setattr(settings, "allow_live_payment_calls", False)
    yookassa = YooKassaProvider()
    blocked = await yookassa.create_payment(request, {"test_mode": False})
    invalid_credentials = await yookassa.create_payment(request, {"test_mode": False, "shop_id": "", "secret_key": ""})
    assert blocked.status == "failed"
    assert invalid_credentials.error_code == "live_calls_disabled"
    assert yookassa.normalize_status("waiting_for_capture") == "pending"
    assert yookassa.normalize_status("refund.succeeded") == "refunded"

    prodamus = ProdamusProvider()
    event = await prodamus.parse_webhook({"order_id": "bad", "amount": "bad", "status": "unknown"}, {}, {"test_mode": True})
    assert event.order_id is None
    assert event.amount is None
    assert event.status == "pending"

    stars = TelegramStarsProvider()
    with pytest.raises(ValueError):
        await stars.parse_webhook({"message": {"successful_payment": {"invoice_payload": "broken", "currency": "XTR"}}}, {}, {"test_mode": True})
    assert stars.normalize_status("paid") == "succeeded"
    assert stars.normalize_status("refunded") == "refunded"


@pytest.mark.asyncio
async def test_payment_processing_validation_and_send_skip(session, seeded_bot):
    """Русский комментарий: покрывает mismatch validation и skip Telegram delivery для неготового отчёта."""

    user, _profile, product, order = await _make_domain(session, seeded_bot)
    from app.models.payment import Payment

    payment = Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock", provider_payment_id="stage77_payment", status="pending")
    session.add(payment)
    report = Report(
        bot_id=seeded_bot.id,
        order_id=order.id,
        user_id=user.id,
        product_code=product.code,
        status="failed_quality_check",
        title="Плохой отчёт",
        content_text="нет pdf",
    )
    session.add(report)
    await session.flush()

    service = PaymentProcessingService(session)
    for event in [
        PaymentWebhookEvent(provider="mock", provider_payment_id="stage77_payment", status="succeeded", raw_payload={}, signature_verified=False),
        PaymentWebhookEvent(provider="mock", provider_payment_id="stage77_payment", status="succeeded", raw_payload={}, signature_verified=True, bot_id=999),
        PaymentWebhookEvent(provider="mock", provider_payment_id="stage77_payment", status="succeeded", raw_payload={}, signature_verified=True, order_id=999),
        PaymentWebhookEvent(provider="mock", provider_payment_id="stage77_payment", status="succeeded", raw_payload={}, signature_verified=True, amount=Decimal("1.00")),
        PaymentWebhookEvent(provider="mock", provider_payment_id="stage77_payment", status="succeeded", raw_payload={}, signature_verified=True, currency="USD"),
        PaymentWebhookEvent(provider="mock", provider_payment_id="stage77_payment", status="succeeded", raw_payload={}, signature_verified=True, product_code="wrong"),
    ]:
        with pytest.raises(PaymentProcessingError):
            await service.process_event(event)

    assert await service._send_if_enabled(report, first_confirmation=False) is False


@pytest.mark.asyncio
async def test_report_generator_external_error_falls_back_and_sanitizes(session, seeded_bot, monkeypatch):
    """Русский комментарий: внешний AI error branch должен дать локальный fallback без секретов."""

    class FailingExternalProvider:
        """Русский комментарий: fake external provider возвращает ошибку без сети."""

        provider_name = "openai"
        model = "fake-external"

        async def generate_report(self, request):
            """Русский комментарий: возвращает пустой ответ с ошибкой для fallback path."""

            return AIReportResponse(
                text="",
                provider="openai",
                model="fake-external",
                raw_payload={"client_request_id": "cli", "server_request_id": "srv", "Authorization": "secret"},
                input_tokens=10,
                output_tokens=0,
                cost_estimate=Decimal("0.01"),
                error_code="timeout",
                error_message="timeout",
            )

    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_call_policy", "openai_only")
    monkeypatch.setattr(ReportGenerator, "get_provider", lambda self, product_code: (FailingExternalProvider(), "external_provider"))

    result = await ReportGenerator(session).generate(
        bot_id=seeded_bot.id,
        product_code="finance_report",
        language="ru",
        profile={"name": "Мария", "birth_date": "1992-08-14", "birth_city": "Москва"},
    )
    assert result.provider == "mock"
    assert result.generation_source == "local_fallback"
    assert result.raw_payload["external_raw"] == {"client_request_id": "cli", "server_request_id": "srv"}
    assert "Мария" in result.text


@pytest.mark.asyncio
async def test_prompt_service_lifecycle_and_safe_format(session, seeded_bot):
    """Русский комментарий: покрывает create/update/activate/deactivate/copy и safe formatting."""

    service = PromptService(session)
    prompt = await service.create_version(
        code="stage77_prompt",
        version="v1",
        system_prompt="Система",
        user_prompt_template="Привет {name}, неизвестно {missing}",
        is_active=True,
    )
    resolved = await service.resolve_prompt(code="stage77_prompt", bot_id=seeded_bot.id)
    assert resolved.source == "global"
    assert service.render_user_prompt(prompt.user_prompt_template, {"name": "Анна"}) == "Привет Анна, неизвестно {missing}"

    copied = await service.copy_global_to_bot(prompt_id=prompt.id, target_bot_id=seeded_bot.id)
    await service.update_prompt(
        copied.id,
        code=copied.code,
        version="v2-bot",
        system_prompt="Bot system",
        user_prompt_template="Bot {name}",
        bot_id=seeded_bot.id,
        is_active=True,
        safety_rules="Без фатализма",
        output_structure="Структура",
    )
    resolved_bot = await service.resolve_prompt(code="stage77_prompt", bot_id=seeded_bot.id)
    assert resolved_bot.source == "bot_specific"
    assert resolved_bot.version == "v2-bot"

    deactivated = await service.deactivate(copied.id)
    assert deactivated.is_active is False
    with pytest.raises(ValueError):
        await service.activate(999999)
    with pytest.raises(ValueError):
        await service.update_prompt(999999, code="x", version="v", system_prompt="s", user_prompt_template="u")
    with pytest.raises(ValueError):
        await service.copy_global_to_bot(prompt_id=999999, target_bot_id=seeded_bot.id)
    assert SafeFormatDict({"x": "y"}).__missing__("z") == "{z}"
