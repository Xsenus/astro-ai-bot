"""Проверяет расписание безопасных повторов и сохранение очереди PDF."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.report import Report
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.telegram_delivery import PDF_RETRY_DELAYS, TelegramDeliveryResult, TelegramDeliveryService

DELIVERY_TIME = datetime(2095, 1, 1, 12, tzinfo=UTC)


async def queued_report(session, bot, path):
    """Создаёт готовый отчёт с ожидающей отправкой на тестовом боте."""
    bot.status = "active"
    user = await BotFlowService(session).upsert_user(bot.id, identity=TelegramUserData(78002, first_name="Анна"))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=bot.id)
    order = await OrderRepository(session).create(
        bot_id=bot.id, user_id=user.id, product_id=product.id, amount=Decimal("599"), status="completed",
    )
    report = Report(
        order_id=order.id, user_id=user.id, bot_id=bot.id, product_code=product.code,
        title="Финансы", status="ready", pdf_file_path=str(path), telegram_pdf_delivery="pending",
    )
    session.add(report)
    await session.commit()
    return report


async def retry_state(session, report_id):
    """Читает сохранённый срок и переводит его в UTC после SQLite."""
    state, count, instant = (await session.execute(
        select(Report.telegram_pdf_delivery, Report.telegram_pdf_attempt_count, Report.telegram_pdf_retry_at)
        .where(Report.id == report_id)
    )).one()
    await session.commit()
    return state, count, instant.replace(tzinfo=UTC) if instant and instant.tzinfo is None else instant


async def test_telegram_pdf_waits_for_retry_after_and_sends_once(session, seeded_bot, monkeypatch, tmp_path):
    """Проверяет срок Telegram, ручной запрос в паузе и одну доставку."""
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    report = await queued_report(session, seeded_bot, tmp_path / "delivery.pdf")
    pdf = AsyncMock(side_effect=[
        TelegramDeliveryResult(ok=False, retryable_before_send=True, retry_after_seconds=75),
        TelegramDeliveryResult(ok=True),
    ])
    monkeypatch.setattr(TelegramDeliveryService, "_send_saved_report", pdf)
    service = TelegramDeliveryService(session)
    await service.recover_pending_pdfs(now=DELIVERY_TIME)
    due = DELIVERY_TIME + timedelta(seconds=75)
    assert await retry_state(session, report.id) == ("pending", 1, due)
    assert (await service.resend_report(report.id)).waiting_for_delivery
    for seconds in (15, 50, 74):
        await service.recover_pending_pdfs(now=DELIVERY_TIME + timedelta(seconds=seconds))
    pdf.assert_awaited_once()
    await service.recover_pending_pdfs(now=due)
    await service.recover_pending_pdfs(now=due + timedelta(days=1))
    assert await retry_state(session, report.id) == ("sent", 2, None)
    assert pdf.await_count == 2


@pytest.mark.parametrize("outcome", ["exhausted", "unknown", "interrupted"])
async def test_telegram_pdf_does_not_retry_exhausted_or_uncertain_delivery(
    session, seeded_bot, monkeypatch, tmp_path, outcome,
):
    """Останавливает автоматическую очередь по лимиту или неизвестному исходу."""
    report = await queued_report(session, seeded_bot, tmp_path / "delivery.pdf")
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    pdf = AsyncMock(return_value=TelegramDeliveryResult(
        ok=False, retryable_before_send=outcome == "exhausted",
    ))
    monkeypatch.setattr(TelegramDeliveryService, "_send_saved_report", pdf)
    service = TelegramDeliveryService(session)
    if outcome == "interrupted":
        report.telegram_pdf_delivery = "sending"
        report.telegram_pdf_attempt_count = 1
        await session.commit()
        assert (await service.resend_report(report.id)).waiting_for_delivery
    else:
        moment = DELIVERY_TIME
        result = await service.deliver_pending_pdf(report.id, now=moment)
        assert result.waiting_for_delivery == (outcome == "exhausted")
        if outcome == "exhausted":
            for attempt, delay in enumerate(PDF_RETRY_DELAYS, 1):
                moment += timedelta(seconds=delay)
                assert await retry_state(session, report.id) == ("pending", attempt, moment)
                await service.recover_pending_pdfs(now=moment)
    for days in (1, 2, 3):
        await service.recover_pending_pdfs(now=DELIVERY_TIME + timedelta(days=days))
    assert await retry_state(session, report.id) == {
        "exhausted": ("not_delivered", 1 + len(PDF_RETRY_DELAYS), None),
        "unknown": ("unconfirmed", 1, None),
        "interrupted": ("sending", 1, None),
    }[outcome]
    assert pdf.await_count == {
        "exhausted": 1 + len(PDF_RETRY_DELAYS), "unknown": 1, "interrupted": 0,
    }[outcome]
