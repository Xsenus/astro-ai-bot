"""Проверяет согласие, местную дату и однократную отправку сверки."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.month_note import MonthNote
from app.models.personal_month_reminder import PersonalMonthReminder
from app.repositories.birth_profiles import BirthProfileRepository
from app.services.astro import personal_month_reminders as reminders
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.telegram_delivery import TelegramDeliveryService


async def test_personal_month_reminder_delivers_once_at_nine_and_respects_opt_out(session, seeded_bot, monkeypatch):
    """Проверяет шесть независимых согласий и отмену между попыткой и отправкой."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    due = datetime(2028, 2, 29, 2, tzinfo=UTC)
    day = date(2028, 2, 29)
    future_day = date(2028, 3, 31)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    erased = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой аккаунт"))
    profiles = BirthProfileRepository(session)
    enrolled = []
    for title, user in (("Напомнить", owner), ("Отказ", owner), ("Итог записан", owner), ("Отказ при отправке", owner),
                        ("Удалённый аккаунт", erased), ("Без согласия", owner)):
        enrolled.append(await profiles.create(
            bot_id=seeded_bot.id, user_id=user.id, name=title, birth_date=date(1992, 7, 10),
            birth_time=None, birth_city="Новосибирск", timezone="Asia/Novosibirsk",
        ))
    subscribed, cancelled, recorded, changing, removed, silent = enrolled
    early = due - timedelta(days=3)
    for profile in enrolled[:-1]:
        await reminders.set_personal_month_reminder(session, profile, day, True, now=early)
    await reminders.set_personal_month_reminder(session, subscribed, future_day, True, now=early)
    await session.flush()
    await reminders.set_personal_month_reminder(session, cancelled, day, False, now=early)
    session.add(MonthNote(birth_profile_id=recorded.id, period="2028-02", text="Личный итог", revision="2" * 32))
    erased.telegram_id = -erased.id
    erased.first_name = "Удалён"
    await session.commit()
    transport = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", transport)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    assert await reminders.deliver_personal_month_reminders(maker, now=due - timedelta(seconds=1)) == 0
    transport.assert_not_awaited()
    claim = reminders._claim

    async def claim_then_cancel(sessions, profile_id, review_day, now):
        """Воспроизводит отмену напоминания сразу после резервирования доставки."""
        result = await claim(sessions, profile_id, review_day, now)
        if result and profile_id == changing.id:
            async with sessions.begin() as db:
                profile = await db.get(BirthProfile, profile_id)
                await reminders.set_personal_month_reminder(db, profile, review_day, False, now=now)
        return result

    monkeypatch.setattr(reminders, "_claim", claim_then_cancel)
    assert await reminders.deliver_personal_month_reminders(maker, now=due) == 1
    assert await reminders.deliver_personal_month_reminders(maker, now=due + timedelta(minutes=5)) == 0
    transport.assert_awaited_once()
    params = transport.await_args.kwargs
    assert params["telegram_id"] == owner.telegram_id and "Личный итог" not in params["text"]
    assert params["reply_markup"].inline_keyboard[0][0].callback_data == f"pmonth:{subscribed.id}:202802"
    async with maker() as db:
        sent = await db.get(PersonalMonthReminder, (subscribed.id, day))
        assert sent.sent_at and sent.attempted_at
        for profile in (cancelled, recorded, removed):
            assert (await db.get(PersonalMonthReminder, (profile.id, day))).attempted_at is None
        assert (await db.get(PersonalMonthReminder, (changing.id, day))).sent_at is None
        assert await db.get(PersonalMonthReminder, (silent.id, day)) is None
    assert await reminders.deliver_personal_month_reminders(maker, now=datetime(2028, 3, 31, 14, tzinfo=UTC)) == 0
    assert await reminders.deliver_personal_month_reminders(maker, now=datetime(2028, 3, 31, 2, tzinfo=UTC)) == 1
    assert transport.await_count == 2
