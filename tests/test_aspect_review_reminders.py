"""Проверяет согласия, отмену и однократную доставку по аспектам."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.models.payment import Payment
from app.models.report import Report
from app.models.report_aspect_note import ReportAspectNote, ReportAspectReminder
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.ephemeris import natal_ephemeris, report_chart_data
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.payments.base import PaymentWebhookEvent
from app.services.payments.processing import PaymentProcessingService
from app.services.reports.aspect_notes import AspectNoteInput, save_aspect_note
from app.services.reports.aspect_reminders import aspect_reminders, deliver_aspect_reminders
from app.services.reports.chart_figure import chart_review
from app.services.reports.report_review_reminders import ReportReviewReminders
from app.services.telegram_delivery import TelegramDeliveryService


async def test_aspect_reminders_respect_explicit_date_and_recheck_after_claim(session, seeded_bot, monkeypatch):
    """Отправляет датированную сверку без текста и пропускает отмену даже после резервирования."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example.com")
    day, due = date(2028, 2, 29), datetime(2028, 2, 29, 2, tzinfo=UTC)
    owner = await BotFlowService(session).upsert_user(seeded_bot.id, identity=TelegramUserData(12345))
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    profile = {"birth_date": "1992-07-10", "birth_city": "Новосибирск", "birth_time": "08:45"}
    snapshot = report_chart_data(natal_ephemeris(profile))
    snapshot["calculation_reference"] = {"timezone": "Asia/Novosibirsk"}
    partner = chart_review({**snapshot, "partner": snapshot["natal"]})[1]
    key = partner["aspects"][0]["key"]
    snapshot["partner"] = snapshot["natal"]

    async def create_review(status="completed"):
        """Добавляет оплаченный отчёт и сверку без обязательного первого текста."""
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status=status,
        )
        report = Report(bot_id=seeded_bot.id, order_id=order.id, user_id=owner.id, product_code=product.code,
                        title="Отношения", status="ready", quality_status="passed", content_text="## Разговор\nУпражнение.",
                        chart_data=snapshot)
        session.add(report)
        await session.flush()
        current = ReportAspectNote(report_id=report.id, aspect_key=key, initial="", follow_up="", review_on=day, revision="a" * 32)
        session.add(current)
        await session.flush()
        return report, order

    active, disabled, moved, completed, refunded, interrupted, uncertain, never = [await create_review() for _ in range(8)]
    for report, order in (active, disabled, moved, completed, refunded, interrupted, uncertain):
        view = await aspect_reminders.set(session, report, order, key, day, True, now=due - timedelta(days=1))
        assert view["enabled"] and view["timezone"] == "Asia/Novosibirsk"
    assert not (await aspect_reminders.set(session, *disabled, key, day, False, now=due))["enabled"]
    for (report, _), date_value, outcome in ((moved, (day + timedelta(days=1)).isoformat(), ""),
                                             (completed, day.isoformat(), "Личный итог")):
        applied, entry = await save_aspect_note(session, report.id, key, AspectNoteInput(
            initial="Личная запись", follow_up=outcome, review_on=date_value, revision="a" * 32,
        ))
        assert applied
        if report is moved[0]:
            assert (await save_aspect_note(session, report.id, key, AspectNoteInput(
                **{**entry, "review_on": day.isoformat()},
            )))[0]
    session.add(Payment(bot_id=seeded_bot.id, order_id=refunded[1].id,
                        provider="mock", provider_payment_id="aspect-verified-refund", status="succeeded"))
    await session.flush()
    refund = await PaymentProcessingService(session).process_event(PaymentWebhookEvent(
        provider="mock", provider_payment_id="aspect-verified-refund", status="refunded",
        raw_payload={}, signature_verified=True,
    ), send_to_telegram=False)
    assert refund.status == "refunded"
    await session.commit()

    sender = AsyncMock(side_effect=[SimpleNamespace(ok=True), TimeoutError])
    monkeypatch.setattr(TelegramDeliveryService, "send_message", sender)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    assert await deliver_aspect_reminders(maker, now=due - timedelta(seconds=1)) == 0
    claim = ReportReviewReminders.claim

    async def claim_then_finish(service, sessions, report_id, aspect, review_day, moment):
        """Сохраняет частный итог между резервированием и сетевой попыткой."""
        reserved = await claim(service, sessions, report_id, aspect, review_day, moment)
        if reserved and report_id == interrupted[0].id:
            async with sessions.begin() as db:
                note = await db.get(ReportAspectNote, (report_id, aspect))
                assert (await save_aspect_note(db, report_id, aspect, AspectNoteInput(
                    initial="", follow_up="Закрыли сверку", review_on=review_day.isoformat(), revision=note.revision,
                )))[0]
        return reserved

    monkeypatch.setattr(ReportReviewReminders, "claim", claim_then_finish)
    assert await deliver_aspect_reminders(maker, now=due) == 1
    assert await deliver_aspect_reminders(maker, now=due + timedelta(minutes=1)) == 0
    assert sender.await_count == 2
    message = sender.await_args_list[0].kwargs
    assert message["telegram_id"] == owner.telegram_id and "Личная" not in message["text"]
    url = message["reply_markup"].inline_keyboard[0][0].web_app.url
    assert parse_qs(urlsplit(url).query) == {"view": ["library"], "report": [str(active[0].id)],
                                           "section": ["reading"], "aspect": [key]}
    async with maker() as db:
        sent = await db.get(ReportAspectReminder, (active[0].id, key, day))
        assert sent.attempted_at and sent.sent_at
        for report, _ in (disabled, moved, completed, refunded):
            row = await db.get(ReportAspectReminder, (report.id, key, day))
            assert row.attempted_at is None and row.timezone is None
        for report, _ in (interrupted, uncertain):
            row = await db.get(ReportAspectReminder, (report.id, key, day))
            assert row.attempted_at and not row.sent_at
        assert await db.get(ReportAspectReminder, (never[0].id, key, day)) is None
