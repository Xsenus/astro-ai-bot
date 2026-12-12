"""Проверяет общий календарь и добровольные напоминания из чата Telegram."""

from datetime import UTC, date, datetime, timedelta
from itertools import count
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers import practice_schedule
from app.config import settings
from app.database import get_session
from app.main import create_app
from app.repositories.birth_profiles import BirthProfileRepository
from app.services.bots.bot_manager import BotManager
from app.services.reports.practice_reminders import deliver_practice_reminders
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryService
from app.utils.dates import parse_practice_date
from tests.test_miniapp_checkout import TOKEN, signed_init_data
from tests.test_practice_reminders import ready_reports


def test_practice_dates_accept_leap_and_relative_days():
    """Разбирает полные даты и слова относительно местного сегодняшнего дня."""
    today = date(2028, 2, 28)
    samples = (
        ("завтра", date(2028, 2, 29)), ("Сегодня", today), ("29.02.2028", date(2028, 2, 29)),
        ("29 февраля 2028", date(2028, 2, 29)), ("2028-02-29", date(2028, 2, 29)),
        ("29/02/2028", date(2028, 2, 29)), ("29022028", date(2028, 2, 29)),
    )
    for raw, expected in samples:
        assert parse_practice_date(raw, today) == expected
    for invalid in ("29 февраля 2027", "01.12.26", "2028-13-01"):
        with pytest.raises(ValueError):
            parse_practice_date(invalid, today)


async def test_telegram_schedule_reminder_and_calendar_match_miniapp(session, seeded_bot, monkeypatch):
    """Проходит расписание, файл, конфликт редактирования и отзыв согласия."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    seeded_bot.telegram_username = "astro_fixture_bot"
    [(report, order)] = await ready_reports(session, seeded_bot, 1)
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id, user_id=order.user_id, name="Анна", birth_date=date(1992, 7, 10),
        birth_time=None, birth_city="Новосибирск", timezone="Asia/Novosibirsk",
    )
    order.birth_profile_id = profile.id
    await session.commit()

    class LocalClock:
        """Даёт следующий календарный день в зоне анкеты, пока в UTC ещё вчера."""

        @staticmethod
        def now(tz):
            """Фиксирует время для действия «Начать сегодня»."""
            return datetime(2026, 12, 1, 20, 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(practice_schedule, "datetime", LocalClock)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    sent = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", sent)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(maker)._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(value, *, callback=False, actor=12345, group=False):
        """Передаёт кнопку или дату обычному диспетчеру Telegram."""
        number = next(serial)
        user = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": 1796126400, "from": user,
                   "chat": {"id": -123 if group else actor, "type": "group" if group else "private"},
                   "text": "Кнопка" if callback else value}
        update = {"update_id": number}
        if callback:
            update["callback_query"] = {"id": str(number), "from": user, "message": message,
                                        "chat_instance": "practice-schedule-test", "data": value}
        else:
            update["message"] = message
        await dispatcher.feed_update(bot, Update.model_validate(update, context={"bot": bot}))
        return requests.await_args.args[1]

    def button(message, label):
        """Возвращает данные нужного действия в карточке."""
        return next(item.callback_data for row in message.reply_markup.inline_keyboard for item in row if item.text == label)

    app = create_app()

    async def fixture_session():
        """Подключает те же данные к подписанным запросам Mini App."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    path = f"/miniapp/{seeded_bot.id}/reports/{report.id}/practice"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    try:
        initial = await feed(f"rplan:{report.id}:1", callback=True)
        key = button(initial, "Расписание")
        assert (await feed(key, callback=True, actor=67890)).show_alert
        assert (await feed(key, callback=True, group=True)).show_alert
        schedule = await feed(key, callback=True)
        assert "Часовой пояс · Asia/Novosibirsk" in schedule.text
        quick = button(schedule, "Начать сегодня")
        current = await feed(quick, callback=True)
        assert "Начало · 02.12.2026" in current.text and "Неделя 1 · 08.12.2026" in current.text
        assert "Напоминания выключены" in current.text
        assert "Начало · 02.12.2026" in (await feed(quick, callback=True)).text

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
            plan = (await client.get(path, headers=auth)).raise_for_status().json()
            assert plan["starts_on"] == "2026-12-02" and plan["reminder_timezone"] is None
            form = {"plan_key": plan["plan_key"]}
            (await client.put(path + "/1", headers=auth, json={**form, "completed": True})).raise_for_status()
            (await client.put(path + "/2/result", headers=auth, json={
                **form, "text": "Итог остаётся при переносе плана.", "revision": None,
            })).raise_for_status()
            export = button(current, "Скачать календарь (.ics)")
            assert (await feed(export, callback=True, actor=67890)).show_alert
            sent_calendar = await feed(export, callback=True)
            data = sent_calendar.document.data
            http_calendar = (await client.get(path + "-calendar.ics", headers=auth)).raise_for_status()
            assert sent_calendar.document.filename == "astro-ai-practice.ics" and data == http_calendar.content
            unfolded = data.decode().replace("\r\n ", "")
            assert unfolded.count("BEGIN:VEVENT") == 4 and f"?start=plan_{report.id}_w4" in unfolded
            assert "Анна" not in unfolded and "Итог остаётся" not in unfolded

            edit = button(current, "Изменить дату")
            await feed(edit, callback=True)
            invalid = await feed("31 февраля 2027")
            assert "Проверь дату" in invalid.text
            moved = await feed("29 февраля 2028")
            assert "Начало · 29.02.2028" in moved.text and "Неделя 1 · 06.03.2028" in moved.text
            persisted = (await client.get(path, headers=auth)).raise_for_status().json()
            assert persisted["weeks"][0]["completed"] and "Итог остаётся" in persisted["weeks"][1]["entry"]["text"]
            assert "Расписание уже изменилось" in (await feed(quick, callback=True)).text
            await feed(button(moved, "Изменить дату"), callback=True)
            (await client.put(path, headers=auth, json={**form, "day": "2026-12-02"})).raise_for_status()
            conflict = await feed("9.01.2027")
            assert "Расписание уже изменилось" in conflict.text
            current = await feed(button(conflict, "Открыть расписание"), callback=True)
            assert "Начало · 02.12.2026" in current.text

            enabled = await feed(button(current, "Включить напоминания"), callback=True)
            assert "Напоминания включены" in enabled.text
            assert (await client.get(path, headers=auth)).json()["reminder_timezone"] == "Asia/Novosibirsk"
            due = datetime(2026, 12, 15, 2, tzinfo=UTC)
            assert await deliver_practice_reminders(maker, now=due - timedelta(seconds=1)) == 0
            assert await deliver_practice_reminders(maker, now=due) == 1
            assert await deliver_practice_reminders(maker, now=due + timedelta(minutes=1)) == 0
            actual = sent.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
            assert actual.callback_data == f"rplan:{report.id}:2"
            assert "Неделя 2" in (await feed(actual.callback_data, callback=True)).text
            off = button(enabled, "Выключить напоминания")
            (await client.put(path + "/reminders", headers=auth, json={**form, "timezone": "Europe/Moscow"})).raise_for_status()
            assert "Europe/Moscow" in (await feed(key, callback=True)).text
            monkeypatch.setattr(settings, "practice_reminders_enabled", False)
            assert "Отправка напоминаний приостановлена" in (await feed(key, callback=True)).text
            disabled = await feed(off, callback=True)
            assert requests.await_args_list[-2].args[1].text == "Напоминания выключены."
            assert all(item.text != "Выключить напоминания" for row in disabled.reply_markup.inline_keyboard for item in row)
            assert (await client.get(path, headers=auth)).json()["reminder_timezone"] is None
            monkeypatch.setattr(settings, "practice_reminders_enabled", True)
            assert await deliver_practice_reminders(maker, now=due + timedelta(days=7, hours=4)) == 0
            order.status = "refunded"
            await session.commit()
            assert (await feed(key, callback=True)).show_alert and (await feed(export, callback=True)).show_alert
    finally:
        await bot.session.close()
