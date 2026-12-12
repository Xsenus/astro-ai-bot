"""Проверяет согласие, местное время и однократную отправку сверки по дому."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.models.order import Order
from app.models.report import Report
from app.models.report_house_note import ReportHouseNote, ReportHouseReminder
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.ephemeris import natal_ephemeris, report_chart_data
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.reports import house_reminders as reminders
from app.services.reports.house_notes import house_reading_key, save_house_note
from app.services.telegram_delivery import TelegramDeliveryService


async def test_house_reminder_respects_local_day_and_cancellations(session, seeded_bot, monkeypatch):
    """Отправляет только одно подтверждённое уведомление даже при отмене после резервирования."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example.com")
    day = date(2028, 2, 29)
    due = datetime(2028, 2, 29, 2, tzinfo=UTC)
    early = due - timedelta(days=2)
    key = house_reading_key("natal", 7)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    profile = {"birth_date": "1992-07-10", "birth_city": "Новосибирск", "birth_time": "08:45"}
    snapshot = report_chart_data(natal_ephemeris(profile))
    snapshot["calculation_reference"] = {"timezone": "Asia/Novosibirsk"}

    async def create_review():
        """Создаёт купленный текст с незавершённым наблюдением без доступного PDF."""
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status="completed",
        )
        report = Report(bot_id=seeded_bot.id, order_id=order.id, user_id=owner.id, product_code=product.code,
                        title="Отношения", status="ready", quality_status="passed", content_text="## Разговор\nУпражнение.",
                        chart_data=snapshot)
        session.add(report)
        await session.flush()
        note = ReportHouseNote(report_id=report.id, house_key=key, initial="Личный текст", follow_up="",
                               review_on=day, revision="a" * 32)
        session.add(note)
        await session.flush()
        return report, order, note

    active, opted_out, moved, recorded, late_change, refunded, uncertain_delivery, never_enabled = [await create_review() for _ in range(8)]
    for report, order, _ in (active, opted_out, moved, recorded, late_change, refunded, uncertain_delivery):
        view = await reminders.set_house_reminder(session, report, order, key, day, True, now=early)
        assert view["enabled"] and view["timezone"] == "Asia/Novosibirsk" and not view["sent"]
    cancelled = await reminders.set_house_reminder(session, opted_out[0], opted_out[1], key, day, False, now=early)
    assert not cancelled["enabled"] and cancelled["available"]
    for (report, _, note), new_day, follow_up in ((moved, day + timedelta(days=1), ""), (recorded, day, "Повтор записан")):
        applied, entry = await save_house_note(session, report.id, key, note.initial, follow_up, note.revision,
                                               review_on=new_day, keep_review_on=False)
        assert applied and entry["review_on"] == new_day.isoformat()
    refunded[1].status = "refunded"
    await session.commit()

    transport = AsyncMock(side_effect=[SimpleNamespace(ok=True), TimeoutError])
    monkeypatch.setattr(TelegramDeliveryService, "send_message", transport)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    assert await reminders.deliver_house_reminders(maker, now=due - timedelta(seconds=1)) == 0
    transport.assert_not_awaited()
    claim = reminders._claim

    async def claim_then_finish(sessions, report_id, house, review_day, moment):
        """Воспроизводит запись результата между резервированием и отправкой."""
        result = await claim(sessions, report_id, house, review_day, moment)
        if result and report_id == late_change[0].id:
            async with sessions.begin() as db:
                note = await db.get(ReportHouseNote, (report_id, house))
                applied, _ = await save_house_note(db, report_id, house, note.initial, "Сверка уже завершена", note.revision,
                                                   review_on=review_day, keep_review_on=False)
                assert applied
        return result

    monkeypatch.setattr(reminders, "_claim", claim_then_finish)
    assert await reminders.deliver_house_reminders(maker, now=due) == 1
    assert await reminders.deliver_house_reminders(maker, now=due + timedelta(minutes=5)) == 0
    assert await reminders.deliver_house_reminders(maker, now=due + timedelta(hours=12)) == 0
    assert transport.await_count == 2
    params = transport.await_args_list[0].kwargs
    assert params["telegram_id"] == owner.telegram_id and "Личный текст" not in params["text"]
    url = params["reply_markup"].inline_keyboard[0][0].web_app.url
    assert parse_qs(urlsplit(url).query) == {"view": ["library"], "report": [str(active[0].id)],
                                           "section": ["reading"], "house": [key]}
    failed_url = transport.await_args_list[1].kwargs["reply_markup"].inline_keyboard[0][0].web_app.url
    assert parse_qs(urlsplit(failed_url).query)["report"] == [str(uncertain_delivery[0].id)]
    async with maker() as db:
        sent = await db.get(ReportHouseReminder, (active[0].id, key, day))
        assert sent.attempted_at and sent.sent_at
        for report, _, _ in (opted_out, moved, recorded, refunded):
            assert (await db.get(ReportHouseReminder, (report.id, key, day))).attempted_at is None
        interrupted = await db.get(ReportHouseReminder, (late_change[0].id, key, day))
        assert interrupted.attempted_at and interrupted.sent_at is None
        uncertain = await db.get(ReportHouseReminder, (uncertain_delivery[0].id, key, day))
        assert uncertain.attempted_at and uncertain.sent_at is None
        assert await db.get(ReportHouseReminder, (never_enabled[0].id, key, day)) is None
        current_order = await db.get(Order, active[1].id)
        views = await reminders.house_reminder_views(
            db, active[0], current_order, {key: {"initial": "Личный текст", "review_on": day.isoformat()}}, now=due,
        )
        assert views[key]["sent"] and not views[key]["enabled"]
