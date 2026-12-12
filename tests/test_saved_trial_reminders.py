"""Проверяет часы отправки, запрет повторов и отзыв согласия после резервирования."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.models.saved_report_trial import SavedReportTrial, SavedTrialReminder
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.reports import trial_reminders as reminders
from app.services.telegram_delivery import TelegramDeliveryService


async def test_trial_reminders_deliver_at_most_once_and_recheck_the_original_date(session, seeded_bot, monkeypatch):
    """Отправляет только в местный день согласованной пробы и пропускает отменённую сверку."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example.com")
    day = date(2028, 2, 29)
    due = datetime(2028, 2, 29, 2, tzinfo=UTC)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    profile = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Анна", "14.08.1992", "08:45", "Новосибирск",
    ))
    trials = [SavedReportTrial(user_id=owner.id, profile_id=profile.id, fingerprint=f"{index:064x}", snapshot={},
                               text="Личная запись", revision="a" * 32, review_on=day) for index in range(7)]
    active, uncertain, late_finish, opted_out, moved, never_enabled, outdated = trials
    session.add_all(trials)
    await session.flush()
    for trial in trials[:5]:
        view = await reminders.set_trial_reminder(session, trial, owner, day, True, now=due - timedelta(days=2))
        assert view["available"] and view["enabled"] and view["timezone"] == "Asia/Novosibirsk"
    view = await reminders.set_trial_reminder(session, opted_out, owner, day, False)
    assert not view["enabled"]
    await reminders.cancel_trial_reminder(session, moved)
    moved.review_on += timedelta(days=1)
    await reminders.set_trial_reminder(session, outdated, owner, day, True, now=due - timedelta(days=2))
    # Перенос в старом клиенте без отзыва согласия всё равно не позволяет отправить сообщение.
    outdated.review_on -= timedelta(days=1)
    await session.commit()

    transport = AsyncMock(side_effect=[SimpleNamespace(ok=True), TimeoutError])
    monkeypatch.setattr(TelegramDeliveryService, "send_message", transport)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    assert await reminders.deliver_trial_reminders(maker, now=due - timedelta(seconds=1)) == 0
    transport.assert_not_awaited()
    claim = reminders._claim

    async def claim_then_finish(sessions, trial_id, review_day, moment):
        """Записывает итог в отдельной транзакции, пока доставка ещё не началась."""
        reserved = await claim(sessions, trial_id, review_day, moment)
        if reserved and trial_id == late_finish.id:
            async with sessions.begin() as db:
                trial = await db.get(SavedReportTrial, trial_id)
                await reminders.cancel_trial_reminder(db, trial)
                trial.review_text = "Уже проверено"
        return reserved

    monkeypatch.setattr(reminders, "_claim", claim_then_finish)
    assert await reminders.deliver_trial_reminders(maker, now=due) == 1
    assert await reminders.deliver_trial_reminders(maker, now=due + timedelta(minutes=1)) == 0
    assert await reminders.deliver_trial_reminders(maker, now=due + timedelta(days=1)) == 0
    assert transport.await_count == 2
    for trial, sent in zip((active, uncertain), transport.await_args_list, strict=True):
        kwargs = sent.kwargs
        assert kwargs["telegram_id"] == owner.telegram_id and kwargs["bot_id"] == seeded_bot.id
        assert "Личная запись" not in kwargs["text"]
        url = kwargs["reply_markup"].inline_keyboard[0][0].web_app.url
        assert parse_qs(urlsplit(url).query) == {"view": ["trials"], "trial": [str(trial.id)]}

    async with maker() as db:
        successful = await db.get(SavedTrialReminder, (active.id, day))
        assert successful.attempted_at and successful.sent_at
        for trial in (uncertain, late_finish):
            row = await db.get(SavedTrialReminder, (trial.id, day))
            assert row.attempted_at and row.sent_at is None
        for trial in (opted_out, moved, outdated):
            row = await db.get(SavedTrialReminder, (trial.id, day))
            assert row.attempted_at is None
        assert await db.get(SavedTrialReminder, (never_enabled.id, day)) is None
