"""Проверяет сохранение квитанции независимо от подготовки отчёта."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.bot import Bot
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import AIGeneration, Report
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.ai.report_generator import ReportGenerator
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.base import PaymentWebhookEvent
from app.services.payments.processing import PaymentProcessingService
from app.services.reports.order_history import QUEUED_REPORT, REPORT_NEEDS_HELP, RETRYABLE_REPORT
from app.services.reports.order_report_service import OrderReportService
from app.services.reports.paid_recovery import recover_queued_paid_reports
from app.services.reports.renderer import ReportRenderer
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data


@pytest.mark.parametrize("interruption", ["error", "cancelled", "twice"])
async def test_confirmed_report_recovery(session, seeded_bot, monkeypatch, tmp_path, interruption):
    """Квитанция переживает ошибку и отмену задачи, а повтор доступен владельцу."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", False)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    users = BotFlowService(session)
    owner = await users.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await users.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    profile = await users.create_birth_profile(
        seeded_bot.id, owner.id, BirthProfileInput("Анна", "14.08.1992", "08:45", "Новосибирск"),
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order = await OrderRepository(session).create(
        bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id,
        birth_profile_id=profile.id, amount=Decimal("599"),
    )
    payment = Payment(
        bot_id=seeded_bot.id, order_id=order.id, provider="yookassa",
        provider_payment_id="receipt-synthetic", status="pending",
    )
    session.add(payment)
    await session.commit()
    order_id, payment_id, bot_id = order.id, payment.id, seeded_bot.id
    event = PaymentWebhookEvent(
        provider="yookassa", provider_payment_id="receipt-synthetic", status="succeeded",
        bot_id=bot_id, order_id=order_id, user_id=owner.id,
        amount=Decimal("599"), currency="RUB", signature_verified=True, raw_payload={"fixture": True},
    )
    original = ReportGenerator.generate
    calls = 0

    async def generate(generator, **values):
        """Останавливает первую попытку и возвращает генератор для повтора."""
        nonlocal calls
        calls += 1
        if calls == 1 and interruption == "cancelled":
            raise asyncio.CancelledError
        if calls == 1 or interruption == "twice":
            raise RuntimeError("Synthetic generator interruption")
        return await original(generator, **values)

    monkeypatch.setattr(ReportGenerator, "generate", generate)
    pdf = tmp_path / "recovered.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    render = AsyncMock(return_value=pdf)
    monkeypatch.setattr(ReportRenderer, "render_pdf", render)
    processor = PaymentProcessingService(session)
    if interruption == "cancelled":
        with pytest.raises(asyncio.CancelledError):
            await processor.process_event(event, send_to_telegram=False, defer_delivery=True)
        await session.rollback()
        order = await session.get(Order, order_id)
        report = await session.scalar(select(Report).where(Report.order_id == order_id))
        assert report.status == QUEUED_REPORT
        order.paid_at = datetime.now(UTC) - timedelta(minutes=2)
    else:
        result = await processor.process_event(event, send_to_telegram=False, defer_delivery=True)
        assert result.status == "succeeded" and result.report.status == RETRYABLE_REPORT
        duplicate = await processor.process_event(event, send_to_telegram=False, defer_delivery=True)
        assert duplicate.duplicate and duplicate.report.id == result.report.id
        assert duplicate.report.status == RETRYABLE_REPORT
        report = duplicate.report
    assert calls == 1 and not report.content_text
    report_id = report.id
    await session.commit()
    assert (await session.get(Payment, payment_id)).status == "succeeded"
    assert (await session.get(Order, order_id)).status == "paid"

    async def test_session():
        """Передаёт мини-приложению сессию с тестовой квитанцией."""
        yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    orders = f"/miniapp/{bot_id}/orders"
    retry = f"{orders}/{order_id}/resume-report"
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.post(retry)).status_code == 401
        assert (await client.post(retry, headers=foreign)).status_code == 404
        order_status = (await client.get(orders, headers=signed)).json()["orders"][0]
        assert order_status["status"] == "resume_report"
        first = await client.post(retry, headers=signed)
        assert first.status_code == 200 and first.headers["cache-control"] == "private, no-store"
        repeat = await client.post(retry, headers=signed)
        if interruption == "twice":
            assert first.json() == {"report_id": None, "status": "needs_help"}
            assert repeat.status_code == 409
            assert (await session.get(Report, report_id)).status == REPORT_NEEDS_HELP
            render.assert_not_awaited()
        else:
            assert first.json() == repeat.json() == {"report_id": report_id, "status": "ready"}
            download = await client.get(f"/miniapp/{bot_id}/reports/{report_id}", headers=signed)
            assert download.content == pdf.read_bytes()
            render.assert_awaited_once()
    assert calls == 2
    records = (await session.scalars(select(Payment).where(Payment.order_id == order_id))).all()
    assert [record.status for record in records] == ["succeeded"]
    generations = (await session.scalars(select(AIGeneration.id).where(AIGeneration.order_id == order_id))).all()
    assert len(generations) == int(interruption != "twice")


async def test_recovery_scans_only_abandoned_paid_queue(session, seeded_bot, monkeypatch, tmp_path):
    """Проверяет ограничение партии, право на восстановление и доставку."""
    now = datetime.now(UTC)
    seeded_bot.status = "active"
    inactive = Bot(name="Неактивный бот", brand_name="Неактивный бот", slug="idle-recovery", status="inactive")
    session.add(inactive)
    await session.flush()
    flow = BotFlowService(session)
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    cases = (
        ("Сбой", 390, "paid", "succeeded", QUEUED_REPORT, True),
        ("Телеграм", 325, "paid", "succeeded", QUEUED_REPORT, True),
        ("Витрина", 260, "paid", "succeeded", QUEUED_REPORT, False),
        ("Недавний", 40, "paid", "succeeded", QUEUED_REPORT, True),
        ("Без квитанции", 240, "paid", "pending", QUEUED_REPORT, True),
        ("Возвращён", 220, "refunded", "refunded", QUEUED_REPORT, True),
        ("Уже была ошибка", 215, "paid", "succeeded", RETRYABLE_REPORT, True),
        ("Анкета удалена", 210, "paid", "succeeded", QUEUED_REPORT, True),
        ("Неактивный", 200, "paid", "succeeded", QUEUED_REPORT, True),
    )
    ids = {}
    for user_number, (name, seconds, order_status, payment_status, report_status, telegram) in enumerate(cases, 220001):
        bot_id = inactive.id if name == "Неактивный" else seeded_bot.id
        person = await flow.upsert_user(bot_id, identity=TelegramUserData(user_number, first_name=name))
        profile = await flow.create_birth_profile(
            bot_id, person.id, BirthProfileInput(name, "14.08.1992", "08:45", "Новосибирск"),
        )
        order = await OrderRepository(session).create(
            bot_id=bot_id, user_id=person.id, product_id=product.id,
            birth_profile_id=profile.id, amount=Decimal("599"), status=order_status,
        )
        if not telegram:
            order.web_payment_method = "sbp"
            person.telegram_id = None
        order.paid_at = now - timedelta(seconds=seconds)
        session.add(Payment(bot_id=bot_id, order_id=order.id, provider="mock", status=payment_status))
        report = await OrderReportService(session).enqueue_paid_report(order, queue_for_telegram=telegram)
        report.status = report_status
        if name == "Анкета удалена":
            person.telegram_id = -person.id
            person.first_name = "Удалён"
        ids[name] = report.id
    await session.commit()
    assert session.bind is not None
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    monkeypatch.setattr("app.services.reports.paid_recovery.RECOVERY_BATCH_SIZE", 2)
    pdf = tmp_path / "restored.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    monkeypatch.setattr(ReportRenderer, "render_pdf", AsyncMock(return_value=pdf))
    generated = []
    original = ReportGenerator.generate

    async def generate(generator, **values):
        """Фиксирует порядок и останавливает только один выбранный отчёт."""
        name = values["profile"]["name"]
        generated.append(name)
        if name == "Сбой":
            raise RuntimeError("Synthetic interruption")
        return await original(generator, **values)

    async def deliver(report_id):
        """Проверяет готовность файла после фиксации транзакции."""
        async with sessions() as separate:
            saved = await separate.get(Report, report_id)
            assert saved.status == "ready" and saved.pdf_file_path == str(pdf)

    sender = AsyncMock(side_effect=deliver)
    monkeypatch.setattr(ReportGenerator, "generate", generate)
    monkeypatch.setattr(TelegramDeliveryService, "deliver_pending_pdf", sender)
    assert await recover_queued_paid_reports(sessions, now=now) == 1
    assert generated == ["Сбой", "Телеграм"]
    assert await recover_queued_paid_reports(sessions, now=now) == 1
    assert generated == ["Сбой", "Телеграм", "Витрина"]
    assert await recover_queued_paid_reports(sessions, now=now) == 0
    sender.assert_awaited_once()
    assert sender.await_args.args == (ids["Телеграм"],)
    async with sessions() as check:
        first = await check.get(Report, ids["Сбой"])
        assert first.status == RETRYABLE_REPORT
        for name in ("Недавний", "Без квитанции", "Возвращён", "Анкета удалена", "Неактивный"):
            saved = await check.get(Report, ids[name])
            assert saved.status == QUEUED_REPORT
