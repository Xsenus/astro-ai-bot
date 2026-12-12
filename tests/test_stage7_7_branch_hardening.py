"""Русский комментарий: Stage 7.7 добавляет branch-тесты для сервисов с низким покрытием.

Здесь проверяются безопасные ветки PDF, Telegram delivery, payment providers,
prompt lifecycle и lazy-import пакетов. Тесты не выполняют live Telegram,
платёжные или OpenAI-запросы: все внешние клиенты заменены локальными fake/stub
объектами.
"""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import aiogram
import pytest
from sqlalchemy import select

from app.config import settings
from app.models.admin_log import AdminLog
from app.models.bot import BotPaymentSetting
from app.models.order import Order
from app.models.prompt import Prompt
from app.models.report import Report
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.services.bots.bot_manager import BotManager
from app.services.bots.session_factory import ExistingSessionFactory
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.base import PaymentCreateRequest
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.security import hmac_sha256_hex, lowercase_headers, secure_compare
from app.services.payments.telegram_stars_provider import TelegramStarsProvider, _stars_amount
from app.services.payments.yookassa_provider import YooKassaProvider, _decimal_or_none, _int_or_none, _money
from app.services.prompts.service import PromptService, SafeFormatDict
from app.services.reports.pdf_generator import PDFGenerator
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryService


@pytest.mark.asyncio
async def test_lazy_payment_package_exports_and_unknown_attribute():
    """Русский комментарий: проверяет lazy imports в app.services.payments."""
    import app.services.payments as payments

    assert payments.PaymentProviderManager is PaymentProviderManager
    assert payments.PaymentCompletionService.__name__ == "PaymentCompletionService"
    assert payments.MockPaymentFlowService.__name__ == "MockPaymentFlowService"
    assert payments.PaymentProcessingService.__name__ == "PaymentProcessingService"
    with pytest.raises(AttributeError):
        getattr(payments, "UnknownPaymentService")


@pytest.mark.asyncio
async def test_pdf_generator_aliases_timeout_and_playwright_failure(tmp_path, monkeypatch):
    """Проверяет явный тестовый режим и отсутствие файла при сбое Chromium."""
    generator = PDFGenerator(storage_root=tmp_path)

    monkeypatch.setenv("PDF_RENDER_ENGINE", "minimal")
    out = await generator.generate_from_html("<h1>Привет</h1>", tmp_path / "minimal.pdf")
    assert out.exists()
    assert out.read_bytes().startswith(b"%PDF-1.4")

    monkeypatch.delenv("PDF_RENDER_ENGINE", raising=False)
    monkeypatch.setenv("PDF_ENGINE", "fallback")
    assert generator._renderer_name() == "fallback"

    monkeypatch.delenv("PDF_ENGINE", raising=False)
    monkeypatch.setenv("PDF_RENDERER", "mock")
    assert generator._renderer_name() == "mock"

    monkeypatch.setenv("PDF_RENDER_ENGINE", "playwright")
    monkeypatch.setenv("PDF_RENDER_TIMEOUT_SECONDS", "bad-number")
    assert generator._timeout_seconds() == 20.0
    monkeypatch.setenv("PDF_RENDER_TIMEOUT_SECONDS", "0.1")
    assert generator._timeout_seconds() == 1.0

    async def boom_generate(**kwargs):
        """Русский комментарий: fake Playwright генератор всегда падает."""
        raise RuntimeError("browser unavailable")

    monkeypatch.setattr(generator, "_generate_with_playwright", boom_generate)
    output_path = tmp_path / "failed-report.pdf"
    with pytest.raises(RuntimeError, match="browser unavailable"):
        await generator.generate_from_html("<p>HTML</p>", output_path)
    assert not output_path.exists()


async def test_pdf_publication_keeps_previous_file_when_replace_fails(tmp_path, monkeypatch):
    """Проверяет готовность временного PDF и сохранность файла при сбое публикации."""
    monkeypatch.setenv("PDF_RENDER_ENGINE", "minimal")
    generator = PDFGenerator(storage_root=tmp_path)
    output = tmp_path / "issued.pdf"
    previous = b"%PDF-1.4\nPrevious version\n%%EOF"
    output.write_bytes(previous)

    def unavailable(staged, destination):
        """Имитирует ошибку финальной операции после записи PDF."""
        assert destination == output and staged.parent == output.parent and staged != output
        assert staged.read_bytes().endswith(b"%%EOF")
        assert destination.read_bytes() == previous
        raise PermissionError("Unable to publish PDF")

    monkeypatch.setattr(Path, "replace", unavailable)
    with pytest.raises(PermissionError, match="Unable to publish PDF"):
        await generator.generate_from_html("<p>Новый PDF</p>", output)
    assert output.read_bytes() == previous and list(tmp_path.iterdir()) == [output]


@pytest.mark.asyncio
async def test_yookassa_provider_branches(monkeypatch):
    """Русский комментарий: проверяет blocked/live/credentials/signature ветки YooKassa."""
    provider = YooKassaProvider()
    request = PaymentCreateRequest(
        bot_id=10,
        order_id=20,
        user_id=30,
        product_code="finance_report",
        amount=Decimal("990.00"),
        currency="RUB",
        description="Тест YooKassa",
        metadata={"extra": "value"},
    )

    monkeypatch.setattr(settings, "allow_live_payment_calls", False)
    monkeypatch.setattr(settings, "payment_webhook_base_url", "http://pay.test")
    simulated = await provider.create_payment(request, {"test_mode": True})
    assert simulated.status == "pending"
    assert simulated.provider_payment_id.startswith("yookassa_sim_20_")
    assert simulated.raw_payload["request_payload"]["metadata"]["extra"] == "value"

    blocked = await provider.create_payment(request, {"test_mode": False})
    assert blocked.status == "failed"
    assert blocked.error_code == "live_calls_disabled"

    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    invalid = await provider.create_payment(request, {"test_mode": False, "shop_id": "", "secret_key": "change-me"})
    assert invalid.error_code == "invalid_credentials"

    captured = {}

    class FakeResponse:
        """Русский комментарий: fake YooKassa response без реального HTTP."""

        def raise_for_status(self):
            """Русский комментарий: успешный ответ не выбрасывает исключение."""
            return None

        def json(self):
            """Русский комментарий: вернуть минимальный payload YooKassa."""
            return {
                "id": "yk_live_1",
                "status": "waiting_for_capture",
                "amount": {"value": "990.00", "currency": "RUB"},
                "confirmation": {"confirmation_url": "https://checkout.example/yk_live_1"},
            }

    class FakeClient:
        """Русский комментарий: fake httpx.AsyncClient фиксирует payload запроса."""

        def __init__(self, *args, **kwargs):
            """Русский комментарий: параметры клиента не нужны для fake."""
            captured["client_kwargs"] = kwargs

        async def __aenter__(self):
            """Русский комментарий: async context manager возвращает себя."""
            return self

        async def __aexit__(self, exc_type, exc, tb):
            """Русский комментарий: закрытие fake клиента ничего не делает."""
            return False

        async def post(self, path, auth, headers, json):
            """Русский комментарий: сохраняет параметры live-запроса."""
            captured.update({"path": path, "auth": auth, "headers": headers, "json": json})
            return FakeResponse()

    import app.services.payments.yookassa_provider as yk_module

    monkeypatch.setattr(yk_module.httpx, "AsyncClient", FakeClient)
    live = await provider.create_payment(request, {"test_mode": False, "shop_id": "shop", "secret_key": "secret"})
    assert live.provider_payment_id == "yk_live_1"
    assert live.status == "pending"
    assert live.payment_url == "https://checkout.example/yk_live_1"
    assert captured["headers"]["Idempotence-Key"] == "astro-yookassa-order-20"

    payload = {"object": {"id": "yk1", "status": "succeeded", "metadata": {"bot_id": "10", "order_id": "20"}}}
    signature = hmac_sha256_hex(payload, "hook-secret")
    assert await provider.verify_webhook_signature(payload, {"X-YooKassa-Signature": signature}, {"webhook_secret": "hook-secret"})
    assert await provider.verify_webhook_signature(payload, {"X-Webhook-Secret": "hook-secret"}, {"webhook_secret": "hook-secret"})
    assert not await provider.verify_webhook_signature(payload, {"signature": "bad"}, {"webhook_secret": "hook-secret"})
    assert await provider.verify_webhook_signature(payload, {}, {"test_mode": True})
    assert not await provider.verify_webhook_signature(payload, {}, {"test_mode": False})

    monkeypatch.setattr(settings, "allow_live_payment_calls", False)
    event = await provider.parse_webhook(
        {
            "object": {
                "id": "yk_bad_numbers",
                "status": "refund.succeeded",
                "amount": {"value": "bad", "currency": "RUB"},
                "metadata": {"bot_id": "bad", "order_id": "20", "user_id": ""},
            }
        },
        {},
        {"test_mode": True},
    )
    assert event.status == "refunded"
    assert event.bot_id is None
    assert event.order_id == 20
    assert event.user_id is None
    assert event.amount is None
    assert _money(Decimal("12")) == "12.00"
    assert _int_or_none("bad") is None
    assert _decimal_or_none("bad") is None


@pytest.mark.asyncio
async def test_telegram_stars_provider_edge_branches():
    """Русский комментарий: проверяет payload parsing, подпись и edge cases Telegram Stars."""
    provider = TelegramStarsProvider()
    secret = "stars-secret"
    payload = provider.create_invoice_payload(
        bot_id=1,
        order_id=2,
        user_id=None,
        product_code="vip_all_reports",
        amount=Decimal("42"),
        currency="XTR",
        secret=secret,
    )
    parsed = provider.parse_invoice_payload(payload, secret)
    assert parsed["bot_id"] == 1
    assert parsed["user_id"] is None

    with pytest.raises(ValueError):
        provider.parse_invoice_payload("bad-format", secret)
    with pytest.raises(ValueError):
        provider.parse_invoice_payload(payload.rsplit(":", 1)[0] + ":bad-signature", secret)

    packed_list = base64.urlsafe_b64encode(json.dumps(["not", "dict"]).encode()).decode().rstrip("=")
    bad_data_payload = f"{provider.payload_prefix}:{packed_list}:{hmac_sha256_hex(packed_list, secret)}"
    with pytest.raises(ValueError):
        provider.parse_invoice_payload(bad_data_payload, secret)

    successful_root = {
        "successful_payment": {
            "invoice_payload": payload,
            "total_amount": "bad-decimal",
            "currency": "XTR",
            "telegram_payment_charge_id": "tg-charge",
        }
    }
    assert await provider.verify_webhook_signature(successful_root, {}, {"payload_secret": secret})
    event = await provider.parse_webhook(successful_root, {}, {"payload_secret": secret})
    assert event.status == "succeeded"
    assert event.amount is None
    assert event.event_id == "tg-charge"

    successful_nested = {"message": {"successful_payment": {"invoice_payload": payload, "total_amount": 42}}}
    nested = await provider.parse_webhook(successful_nested, {}, {"payload_secret": secret})
    assert nested.amount == Decimal("42")
    assert await provider.verify_webhook_signature({"message": {}}, {}, {"payload_secret": secret}) is False
    assert provider.normalize_status("successful_payment") == "succeeded"
    assert _stars_amount(Decimal("0")) == 0
    assert _stars_amount(Decimal("0.5")) == 1


@pytest.mark.asyncio
async def test_prompt_service_lifecycle_and_safe_format(session, seeded_bot):
    """Русский комментарий: закрывает ветки create/update/activate/deactivate/copy/render."""
    service = PromptService(session)

    inactive = await service.create_version(
        code="finance_report",
        version="branch-v1",
        system_prompt="system {known}",
        user_prompt_template="Hello {known} {missing}",
        bot_id=seeded_bot.id,
        is_active=False,
    )
    assert inactive.is_active is False

    await service.update_prompt(
        inactive.id,
        code="finance_report",
        version="branch-v2",
        system_prompt="system2",
        user_prompt_template="user2",
        bot_id=seeded_bot.id,
        is_active=True,
        safety_rules="safe",
        output_structure="structure",
    )
    active = await service.resolve_prompt(code="finance_report", bot_id=seeded_bot.id)
    assert active.prompt_id == inactive.id
    assert active.source == "bot_specific"
    assert active.safety_rules == "safe"

    await service.deactivate(inactive.id)
    assert (await session.get(Prompt, inactive.id)).is_active is False

    global_prompt = await service.create_version(
        code="solar_year_report",
        version="v9-bot",
        system_prompt="global",
        user_prompt_template="global {name}",
        bot_id=None,
        is_active=True,
    )
    copied = await service.copy_global_to_bot(prompt_id=global_prompt.id, target_bot_id=seeded_bot.id)
    assert copied.version == "v9-bot"
    assert copied.bot_id == seeded_bot.id

    rendered = service.render_user_prompt("Привет {name}, {unknown}", {"name": "Анна"})
    assert rendered == "Привет Анна, {unknown}"
    assert SafeFormatDict({"x": 1})["missing"] == "{missing}"

    with pytest.raises(ValueError):
        await service.update_prompt(999999, code="x", version="v", system_prompt="s", user_prompt_template="u")
    with pytest.raises(ValueError):
        await service.activate(999999)
    with pytest.raises(ValueError):
        await service.deactivate(999999)
    with pytest.raises(ValueError):
        await service.copy_global_to_bot(prompt_id=999999, target_bot_id=seeded_bot.id)


@pytest.mark.asyncio
async def test_telegram_delivery_error_and_disabled_branches(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: проверяет безопасные ошибки Telegram delivery без сетевых вызовов."""
    service = TelegramDeliveryService(session)

    monkeypatch.setattr(settings, "telegram_delivery_enabled", False)
    disabled = await service.send_message(bot_id=seeded_bot.id, telegram_id=1001, text="hello")
    assert disabled.ok is False
    assert disabled.simulated is True
    assert "disabled" in disabled.message.lower()

    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    missing_bot = await service.send_message(bot_id=999999, telegram_id=1001, text="hello")
    assert missing_bot.ok is False
    assert missing_bot.message == "Bot not found"

    missing_pdf = await service.send_document(bot_id=seeded_bot.id, telegram_id=1001, file_path="missing.pdf")
    assert missing_pdf.ok is False
    assert missing_pdf.message == "PDF file is missing"

    inside = tmp_path / "reports"
    inside.mkdir()
    monkeypatch.setattr(settings, "reports_storage_path", inside)
    outside = tmp_path / "outside-astro-report.pdf"
    outside.write_bytes(b"%PDF-1.4\n%%EOF")
    outside_result = await service.send_document(bot_id=seeded_bot.id, telegram_id=1001, file_path=outside)
    assert outside_result.ok is False

    assert (await service.resend_report(999999)).message == "Report not found"
    assert (await service.notify_payment_success(999999)).message == "Order not found"
    assert (await service.notify_generation_failed(999999)).message == "Order not found"

    report = Report(
        bot_id=seeded_bot.id,
        order_id=12345,
        user_id=12345,
        product_code="finance_report",
        status="ready",
        title="No user",
        content_text="content",
    )
    session.add(report)
    await session.flush()
    no_user = await service.resend_report(report.id)
    assert no_user.message == "Telegram user not found"

    user = User(bot_id=seeded_bot.id, telegram_id=1002, first_name="Delivery")
    session.add(user)
    await session.flush()
    order = Order(bot_id=seeded_bot.id, user_id=user.id, product_id=1, amount=Decimal("0"), currency="RUB", status="paid")
    session.add(order)
    await session.flush()
    notify = await service.notify_payment_success(order.id)
    assert notify.ok is True
    failed_notice = await service.notify_generation_failed(order.id)
    assert failed_notice.ok is True

    no_tg_order = Order(bot_id=seeded_bot.id, user_id=user.id, product_id=1, amount=Decimal("0"), currency="RUB", status="paid")
    session.add(no_tg_order)
    await session.flush()
    user.telegram_id = None
    with session.no_autoflush:
        assert (await service.notify_payment_success(no_tg_order.id)).message == "Telegram user not found"
        assert (await service.notify_generation_failed(no_tg_order.id)).message == "Telegram user not found"


@pytest.mark.asyncio
async def test_telegram_delivery_live_stub_and_token_errors(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: live-ветка проверяется через aiogram stub без Telegram API."""
    crypto = TokenCrypto()
    seeded_bot.telegram_token_encrypted = crypto.encrypt("123456:valid_test_token")
    await session.flush()
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    transport = DryRunTelegramSession()
    monkeypatch.setattr(aiogram, "Bot", partial(aiogram.Bot, session=transport))
    service = TelegramDeliveryService(session)

    live_message = await service.send_message(bot_id=seeded_bot.id, telegram_id=1003, text="live-stub")
    assert live_message.ok is True
    assert live_message.simulated is False

    pdf = tmp_path / "live.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF")
    live_document = await service.send_document(bot_id=seeded_bot.id, telegram_id=1003, file_path=pdf, caption="PDF")
    assert live_document.ok is True
    assert live_document.simulated is False
    assert [call["method"] for call in transport.calls] == ["SendMessage", "SendDocument"]

    seeded_bot.telegram_token_encrypted = None
    await session.flush()
    missing_token = await service.send_message(bot_id=seeded_bot.id, telegram_id=1003, text="live-stub")
    assert missing_token.ok is False
    assert missing_token.message == "Telegram token is not configured"

    class BadCrypto:
        """Русский комментарий: fake crypto имитирует ошибку расшифровки токена."""

        def decrypt(self, value):
            """Русский комментарий: всегда падает при расшифровке."""
            raise ValueError("bad key")

    seeded_bot.telegram_token_encrypted = "broken-token"
    await session.flush()
    bad_crypto_result = await TelegramDeliveryService(session, token_crypto=BadCrypto()).send_message(
        bot_id=seeded_bot.id,
        telegram_id=1003,
        text="hello",
    )
    assert bad_crypto_result.message == "Telegram token decrypt failed"


@pytest.mark.asyncio
async def test_telegram_delivery_report_helpers(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: проверяет send_report_pdf helper paths и secure path resolution."""
    service = TelegramDeliveryService(session)
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=seeded_bot.id,
        telegram_id=2001,
        username="helper",
        first_name="Helper",
        last_name="Test",
    )
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    pdf = tmp_path / "helper.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF")
    report = Report(
        bot_id=seeded_bot.id,
        order_id=2222,
        user_id=user.id,
        product_code="finance_report",
        status="ready",
        title="Helper report",
        content_text="Текст отчёта",
        pdf_file_path=str(pdf),
    )
    session.add(report)
    await session.flush()

    assert service._normalize_path("") is None
    assert service._resolve_pdf_path(Report(bot_id=seeded_bot.id, order_id=1, user_id=user.id, product_code="x", title="x")) is None
    assert await service.send_report_pdf(bot=SimpleNamespace(id=seeded_bot.id), user=user, report=report) is True
    user.telegram_id = None
    assert await service.send_report_pdf(bot=SimpleNamespace(id=seeded_bot.id), user=user, report=report) is False

    user.telegram_id = 2001
    dry_bot = SimpleNamespace(session=DryRunTelegramSession())
    assert await service.send_report_pdf_with_bot(dry_bot, 2001, report) is True
    missing_report = Report(bot_id=seeded_bot.id, order_id=1, user_id=user.id, product_code="x", title="x")
    assert await service.send_report_pdf_with_bot(dry_bot, 2001, missing_report) is False
    assert await service.send_report_pdf_from_db_token(report) is True


@pytest.mark.asyncio
async def test_bot_manager_additional_runtime_branches(session, seeded_bot, monkeypatch):
    """Русский комментарий: закрывает дополнительные ветки BotManager без live polling."""
    manager = BotManager(ExistingSessionFactory(session))

    monkeypatch.setattr(settings, "bot_polling_enabled", False)
    await manager.start_polling()
    assert manager._polling_tasks == {}

    monkeypatch.setattr(settings, "bot_polling_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", True)
    await manager.start_polling()
    assert manager._polling_tasks == {}

    result_missing = await manager.process_update(bot_id=999999, payload={"update_id": 1})
    assert result_missing.error == "bot_not_found"

    seeded_bot.telegram_token_encrypted = None
    await session.flush()
    monkeypatch.setattr(settings, "bot_test_mode", False)
    missing_token = await manager.process_update(bot_id=seeded_bot.id, payload={"update_id": 2})
    assert missing_token.error == "telegram_token_missing"

    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    prepared = await manager.set_webhook_prepared_only(bot_id=seeded_bot.id, url="https://example.test/hook", secret="secret")
    assert prepared["secret_token"] == "masked"
    with pytest.raises(ValueError):
        await manager.set_webhook_prepared_only(bot_id=999999, url="https://example.test/hook", secret="secret")

    class FakeBot:
        """Русский комментарий: fake bot с закрываемой сессией для stop_bot."""

        def __init__(self):
            """Русский комментарий: хранит факт закрытия сессии."""
            self.closed = False
            self.session = self

        async def close(self):
            """Русский комментарий: помечает fake-сессию закрытой."""
            self.closed = True

    fake_bot = FakeBot()
    manager.telegram_bots[seeded_bot.id] = fake_bot
    manager.dispatchers[seeded_bot.id] = object()
    await manager.stop_bot(seeded_bot.id)
    assert fake_bot.closed is True
    assert manager.registry.get_by_id(seeded_bot.id) is None


@pytest.mark.asyncio
async def test_repositories_and_report_generation_edge_branches(session, seeded_bot, monkeypatch, tmp_path):
    """Русский комментарий: закрывает edge-ветки репозиториев и order report service."""
    from app.repositories.orders import OrderRepository
    from app.repositories.products import ProductRepository
    from app.repositories.prompts import PromptRepository
    from app.repositories.reports import ReportRepository
    from app.repositories.users import UserRepository
    from app.services.reports.order_report_service import OrderReportService, ReportGenerationError

    user_repo = UserRepository(session)
    user = await user_repo.get_or_create_telegram_user(bot_id=seeded_bot.id, telegram_id=3001, first_name="Repo")
    same_user = await user_repo.get_or_create_telegram_user(bot_id=seeded_bot.id, telegram_id=3001, username="repo2")
    assert same_user.id == user.id
    assert same_user.username == "repo2"
    assert await user_repo.get_by_telegram_id(bot_id=seeded_bot.id, telegram_id=404) is None

    products = await ProductRepository(session).list_for_bot(bot_id=seeded_bot.id)
    assert products
    assert await ProductRepository(session).get_by_code(code="missing", bot_id=seeded_bot.id) is None

    prompt = await PromptRepository(session).get_active(code="finance_report", bot_id=seeded_bot.id)
    assert prompt is not None
    assert await PromptRepository(session).get_active(code="missing", bot_id=seeded_bot.id) is None

    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Repo User",
        birth_date=datetime(1991, 1, 1, tzinfo=UTC).date(),
        birth_time=datetime(1991, 1, 1, 12, 0, tzinfo=UTC).time(),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    order = Order(
        bot_id=seeded_bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="paid",
    )
    session.add(order)
    await session.flush()
    assert await OrderRepository(session).get_with_details(order.id) is not None
    assert await OrderRepository(session).get_with_details(999999) is None
    assert await ReportRepository(session).get_by_order(order.id, bot_id=999999) is None

    service = OrderReportService(session)
    with pytest.raises(ReportGenerationError):
        await service.generate_for_order(999999)

    report = Report(
        bot_id=seeded_bot.id,
        order_id=order.id,
        user_id=user.id,
        product_code=product.code,
        status="generating",
        title="Existing",
        content_text="existing",
    )
    session.add(report)
    await session.flush()
    assert (await service.generate(order=order, create_pdf=False)).id == report.id

    report.status = "failed_quality_check"
    await session.flush()
    assert (await service.generate(order=order, create_pdf=False)).status == "failed_quality_check"

    report.status = "pdf_failed"
    report.quality_status = "passed"
    report.content_text = "Текст отчёта с дисклеймером: не заменяет специалиста.\nРаздел\nРекомендации"
    await session.flush()

    async def fake_render_pdf(self, **kwargs):
        """Создаёт временный PDF для проверки повторной сборки."""
        path = tmp_path / "rerender.pdf"
        path.write_bytes(b"%PDF-1.4\n%%EOF")
        return path

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr("app.services.reports.renderer.ReportRenderer.render_pdf", fake_render_pdf)
    rerendered = await service.generate(order=order, create_pdf=True)
    assert rerendered.status == "ready"
    assert Path(rerendered.pdf_file_path).exists()


@pytest.mark.asyncio
async def test_security_helpers_and_manager_unknown_provider(session, seeded_bot):
    """Русский комментарий: проверяет небольшие utility ветки security и manager."""
    assert lowercase_headers({"X-Test": "1", "CONTENT-TYPE": "json"}) == {"x-test": "1", "content-type": "json"}
    assert secure_compare("abc", "abc") is True
    assert secure_compare(None, "abc") is False
    assert secure_compare("abc", None) is False

    bad_setting = (await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == seeded_bot.id))).scalars().first()
    bad_setting.provider = "unknown_provider"
    await session.flush()
    with pytest.raises(ValueError):
        await PaymentProviderManager(session).get_provider_for_bot(seeded_bot.id)


@pytest.mark.asyncio
async def test_report_ready_without_pdf_returns_existing_when_no_pdf_requested(session, seeded_bot):
    """Русский комментарий: existing ready report не запускает новую генерацию при create_pdf=False."""
    from app.services.reports.order_report_service import OrderReportService

    user = await UserRepository(session).get_or_create_telegram_user(bot_id=seeded_bot.id, telegram_id=4001, first_name="Ready")
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order = Order(
        bot_id=seeded_bot.id,
        user_id=user.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="paid",
    )
    session.add(order)
    await session.flush()
    report = Report(
        bot_id=seeded_bot.id,
        order_id=order.id,
        user_id=user.id,
        product_code=product.code,
        status="ready",
        title="Ready without PDF",
        content_text="Готовый текст",
    )
    session.add(report)
    await session.flush()

    returned = await OrderReportService(session).generate(order=order, create_pdf=False)
    assert returned.id == report.id
    assert order.status == "completed"


@pytest.mark.asyncio
async def test_admin_log_written_for_delivery(session, seeded_bot):
    """Русский комментарий: delivery пишет безопасный admin log без секретов."""
    before = len((await session.execute(select(AdminLog))).scalars().all())
    await TelegramDeliveryService(session).send_message(bot_id=seeded_bot.id, telegram_id=5050, text="лог")
    after = len((await session.execute(select(AdminLog))).scalars().all())
    assert after == before + 1
