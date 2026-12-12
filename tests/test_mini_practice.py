"""Проверяет одну личную запись пробной недели в чате и Mini App."""

from datetime import UTC, date, datetime, time, timedelta
from itertools import count
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import httpx
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.order import Order
from app.models.report_practice import PracticeReminderDelivery, ReportPracticeProgress
from app.services.ai.report_generator import ReportGenerator
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.reports.mini_practice import DEFAULT_ACTION
from app.services.reports.month_journal import report_month_local_day
from app.services.reports.practice_reminders import deliver_practice_reminders
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data


async def test_mini_practice_round_trip_between_chat_and_app(session, seeded_bot, monkeypatch):
    """Проверяет старт, замеры, совместное редактирование, отказ в доступе и календарь."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "astro_week_fixture_bot"
    app = create_app()

    async def test_session():
        """Открывает запросам приложения изолированную сессию теста."""
        yield session

    app.dependency_overrides[get_session] = test_session
    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
    serial = count(1)
    flow = BotFlowService(session)
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой аккаунт"))
    await session.commit()

    async def feed(value, *, callback=False, actor=12345, group=False):
        """Проводит команду или действие кнопки через настоящий диспетчер."""
        number = next(serial)
        user = {"id": actor, "first_name": "Анна", "is_bot": False}
        message = {
            "message_id": number, "date": int(datetime.now(UTC).timestamp()), "from": user,
            "chat": {"id": -123 if group else actor, "type": "group" if group else "private"},
            "text": "Кнопка" if callback else value,
        }
        update = {"update_id": number, "callback_query": {
            "id": str(number), "from": user, "message": message, "chat_instance": "mini-week", "data": value,
        }} if callback else {"update_id": number, "message": message}
        await dispatcher.feed_update(bot, Update.model_validate(update, context={"bot": bot}))
        return requests.await_args.args[1]

    base = f"/miniapp/{seeded_bot.id}"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(user_id=67890)}
    fields = {"name": "Анна", "birth_date": "10.07.1992", "birth_time": "08:45", "birth_city": "Новосибирск"}
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
            created = (await client.post(base + "/profile", headers=headers, json=fields)).raise_for_status().json()
            report_id = created["mini_report_id"]
            profile_id = created["profile"]["id"]
            baseline = await session.scalar(select(func.count(Order.id)))
            generator = AsyncMock(side_effect=AssertionError("Открытие недельной пробы вызвало генерацию"))
            monkeypatch.setattr(ReportGenerator, "generate", generator)
            reopened = (await client.get(f"{base}/mini-report/{profile_id}", headers=headers)).raise_for_status().json()
            assert reopened == {"mini_report": created["mini_report"], "mini_report_id": report_id, "has_mini_chart": True}
            url = f"{base}/mini-practice/{report_id}"
            get = (await client.get(url, headers=headers)).raise_for_status()
            assert "no-store" in get.headers["cache-control"]
            initial = get.json()
            assert initial["starts_on"] is None and initial["review_on"] is None
            assert initial["action"] != DEFAULT_ACTION and initial["action"] in created["mini_report"]
            assert "Марс в знаке «Телец»" in initial["action"] and "подготовь нужные материалы" in initial["action"]
            assert await session.get(ReportPracticeProgress, report_id) is None
            assert (await client.get(url)).status_code == 401
            assert (await client.get(url, headers=other)).status_code == 404
            assert (await client.get(url + "/calendar.ics", headers=headers)).status_code == 404

            action = f"mweek:{report_id}"
            deep_link = f"/start miniweek_{report_id}"
            cards = await feed("/week")
            assert cards.reply_markup.inline_keyboard[0][0].callback_data == action
            assert "недоступна" in (await feed(deep_link, actor=67890)).text
            assert (await feed(action, callback=True, group=True)).show_alert
            assert initial["action"] in (await feed(deep_link)).text
            assert "Итоговая сверка" in (await feed(action + ":start", callback=True)).text

            start_form = {"plan_key": initial["plan_key"]}
            started = (await client.put(url + "/start", headers=headers, json=start_form)).raise_for_status().json()
            first_day = date.fromisoformat(started["starts_on"])
            assert first_day == report_month_local_day({"timezone": "Asia/Novosibirsk"}, datetime.now(UTC))
            assert started["review_on"] == (first_day + timedelta(days=6)).isoformat()
            assert (await client.put(url + "/start", headers=headers, json=start_form)).json() == started
            assert (await client.put(url + "/start", headers=other, json=start_form)).status_code == 404
            assert (await client.put(url + "/start", headers=headers, json={"plan_key": "0" * 64})).status_code == 409
            assert "Напоминание включено" in (await feed(action + ":remind", callback=True)).text
            enabled = (await client.get(url, headers=headers)).raise_for_status().json()["reminder"]
            assert enabled["enabled"] and enabled["timezone"] == "Asia/Novosibirsk"
            disables = await client.put(url + "/reminders", headers=headers, json={**start_form, "enabled": False})
            assert not disables.raise_for_status().json()["enabled"]
            assert "Можно включить" in (await feed(action, callback=True)).text

            assert "Обычный подход" in (await feed(action + ":0", callback=True)).text
            assert "Пять минут" in (await feed("Пять минут")).text
            from_chat = (await client.get(url, headers=headers)).raise_for_status().json()
            assert [field["value"] for field in from_chat["fields"]] == ["Пять минут", "", ""]
            await feed(action + ":1", callback=True)
            note = {**start_form, "answers": ["Пять минут", "Две минуты", ""], "revision": from_chat["revision"]}
            stored = (await client.put(url + "/note", headers=headers, json=note)).raise_for_status().json()
            assert stored["revision"] != from_chat["revision"]
            assert "Две минуты" in (await feed("Три минуты")).text
            assert (await client.put(url + "/note", headers=headers, json={
                **note, "answers": ["Пять минут", "Три минуты", ""],
            })).status_code == 409
            text_note = {**note, "revision": stored["revision"]}
            assert [item["value"] for item in stored["timings"]] == [None, None]
            assert "Минуты до старта" in (await feed(f"{action}:{first_day}:time0", callback=True)).text
            assert "Укажи целое число" in (await feed("1,5")).text
            assert "5 мин" in (await feed("5 минут")).text
            first_measurement = (await client.get(url, headers=headers)).raise_for_status().json()
            assert [item["value"] for item in first_measurement["timings"]] == [5, None]
            assert first_measurement["comparison"] is None and not first_measurement["can_compare_reports"]
            assert (await client.put(url + "/note", headers=headers, json={**text_note, "start_minutes": [5, 1]})).status_code == 409
            text_note["revision"] = first_measurement["revision"]
            for invalid in ([True, 0], [5, 1441], [5], [5, 0.5]):
                assert (await client.put(url + "/note", headers=headers, json={**text_note, "start_minutes": invalid})).status_code == 422
            measured = (await client.put(url + "/note", headers=headers,
                                         json={**text_note, "start_minutes": [5, 0]})).raise_for_status().json()
            assert [item["value"] for item in measured["timings"]] == [5, 0]
            assert "на 5 мин меньше" in measured["comparison"] and "за первые 10 минут" in measured["comparison"]
            assert not measured["can_compare_reports"]
            assert measured["comparison"] in (await feed(deep_link)).text

            calendar = (await client.get(url + "/calendar.ics", headers=headers)).raise_for_status()
            ical = calendar.text.replace("\r\n ", "")
            assert "no-store" in calendar.headers["cache-control"]
            assert f"DTSTART;VALUE=DATE:{(first_day + timedelta(days=6)):%Y%m%d}" in ical
            assert f"https://t.me/astro_week_fixture_bot?start=miniweek_{report_id}" in ical
            assert "Пять минут" not in ical and "Анна" not in ical
            assert (await client.get(url + "/calendar.ics", headers=headers)).text == calendar.text
            document = await feed(action + ":calendar", callback=True)
            assert document.document.data == calendar.content
            finish = {**note, "answers": ["Пять минут", "Две минуты", "Записать первый шаг"], "revision": measured["revision"]}
            finished = (await client.put(url + "/note", headers=headers, json=finish)).raise_for_status().json()
            assert not finished["can_repeat"] and not finished["history_count"]
            assert finished["comparison"] == measured["comparison"] and finished["can_compare_reports"]
            assert finished["profile_id"] == profile_id
            summary = await feed(deep_link)
            picker, = [item for row in summary.reply_markup.inline_keyboard for item in row
                       if item.text == "Сравнить полные отчёты"]
            assert picker.web_app.url == f"https://miniapp.example{base}?view=choose-report&profile={profile_id}"
            assert (await client.put(url + "/repeat", headers=headers, json=start_form)).status_code == 409
            second_day = first_day + timedelta(days=1)
            monkeypatch.setattr("app.services.reports.mini_practice.report_month_local_day", lambda *_: second_day)
            assert (await client.put(url + "/repeat", headers=other, json=start_form)).status_code == 404
            repeated = (await client.put(url + "/repeat", headers=headers, json=start_form)).raise_for_status().json()
            assert repeated["history_count"] == 1 and repeated["starts_on"] == second_day.isoformat()
            assert repeated["plan_key"] != start_form["plan_key"] and not repeated["reminder"]["enabled"]
            assert all(not entry["value"] for entry in repeated["fields"])
            assert all(item["value"] is None for item in repeated["timings"]) and not repeated["can_compare_reports"]
            assert (await client.put(url + "/repeat", headers=headers, json=start_form)).status_code == 409
            assert (await client.put(url + "/note", headers=headers, json=finish)).status_code == 409
            assert (await client.put(url + "/reminders", headers=headers,
                                     json={**start_form, "enabled": False})).status_code == 409
            assert (await client.get(url + "/history", headers=other)).status_code == 404
            history = (await client.get(url + "/history", headers=headers)).raise_for_status()
            assert history.headers["cache-control"] == "private, no-store"
            archived, = history.json()["attempts"]
            assert archived["starts_on"] == first_day.isoformat()
            assert [entry["value"] for entry in archived["fields"]] == finish["answers"]
            assert archived["comparison"] == measured["comparison"] and [item["value"] for item in archived["timings"]] == [5, 0]
            old_summary = (await feed(action + ":history:0", callback=True)).text
            assert "Записать первый шаг" in old_summary and archived["comparison"] in old_summary
            assert "Прошлая проба" in (await feed(f"{deep_link}_{first_day}")).text
            assert (await feed(f"{action}:{first_day}:remind", callback=True)).show_alert
            assert (await client.get(url + "/calendar.ics", headers=headers, params={"starts_on": first_day.isoformat()})).status_code == 409
            new_calendar = (await client.get(url + "/calendar.ics", headers=headers)).raise_for_status().text
            assert f"DTSTART;VALUE=DATE:{(second_day + timedelta(days=6)):%Y%m%d}" in new_calendar
            assert new_calendar.split("UID:", 1)[1].splitlines()[0] != ical.split("UID:", 1)[1].splitlines()[0]
            assert "Записать первый шаг" not in new_calendar
            second_note = {"plan_key": repeated["plan_key"], "answers": ["", "", ""], "start_minutes": [0, 0]}
            tied = (await client.put(url + "/note", headers=headers, json=second_note)).raise_for_status().json()
            assert "одинаковое время" in tied["comparison"]
            await feed(f"{action}:{second_day}:time1", callback=True)
            assert "на 4 мин больше" in (await feed("4")).text
            await feed(f"{action}:{second_day}:time0", callback=True)
            assert "на 4 мин больше" not in (await feed("-")).text
            third_day = second_day + timedelta(days=7)
            monkeypatch.setattr("app.services.reports.mini_practice.report_month_local_day", lambda *_: third_day)
            from_telegram = await feed(f"{action}:{second_day}:repeat", callback=True)
            assert "История проб" in [button.text for row in from_telegram.reply_markup.inline_keyboard for button in row]
            third = (await client.get(url, headers=headers)).raise_for_status().json()
            assert third["starts_on"] == third_day.isoformat()
            longest = {"plan_key": third["plan_key"], "answers": ["я" * third["field_limit"]] * 3,
                       "start_minutes": [third["minute_limit"]] * 2}
            complete = (await client.put(url + "/note", headers=headers, json=longest)).raise_for_status().json()
            assert [field["value"] for field in complete["fields"]] == longest["answers"]
            assert [item["value"] for item in complete["timings"]] == longest["start_minutes"]
            attempts = (await client.get(url + "/history", headers=headers)).raise_for_status().json()["attempts"]
            assert [item["starts_on"] for item in attempts] == [second_day.isoformat(), first_day.isoformat()]
            older_page = await feed(action + ":history:1", callback=True)
            newer = older_page.reply_markup.inline_keyboard[0][0]
            assert newer.text == "← Новее" and newer.callback_data == action + ":history:0"
            assert (await session.scalar(select(func.count(ReportPracticeProgress.report_id)))) == 1
            assert (await session.scalar(select(func.count(Order.id)))) == baseline
            generator.assert_not_awaited()
    finally:
        await bot.session.close()


async def test_free_mini_reminder_delivers_once(session, seeded_bot, monkeypatch):
    """Проверяет явное согласие, время, отмену, готовые итоги и повторный обход."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    zone = ZoneInfo("Asia/Novosibirsk")
    today = datetime.now(zone).date()
    monkeypatch.setattr("app.services.reports.mini_practice.report_month_local_day", lambda *_: today)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    app = create_app()

    async def test_session():
        """Привязывает запросы к анкетам теста."""
        yield session

    app.dependency_overrides[get_session] = test_session
    flow = BotFlowService(session)
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой аккаунт"))
    await session.commit()
    transport = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", transport)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    base = f"/miniapp/{seeded_bot.id}"
    form = {"name": "Фикстура", "birth_date": "10.07.1992", "birth_time": "08:45", "birth_city": "Новосибирск"}
    review = today + timedelta(days=6)
    due = datetime.combine(review, time(9), zone).astimezone(UTC)
    subscribed = None
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        for mode in ("deliver", "cancel", "finished", "independent"):
            profile = (await client.post(f"{base}/profile", headers=headers, json=form)).raise_for_status().json()
            report_id = profile["mini_report_id"]
            url = f"{base}/mini-practice/{report_id}"
            data = (await client.get(url, headers=headers)).raise_for_status().json()
            key = {"plan_key": data["plan_key"]}
            reminder = {**key, "enabled": True}
            assert not data["reminder"]["available"]
            assert (await client.put(url + "/reminders", headers=headers, json=reminder)).status_code == 409
            started = (await client.put(url + "/start", headers=headers, json=key)).raise_for_status().json()
            assert started["review_on"] == review.isoformat()
            assert started["reminder"]["available"] and not started["reminder"]["enabled"]
            if mode == "independent":
                continue
            assert (await client.put(url + "/reminders", headers=other, json=reminder)).status_code == 404
            assert (await client.put(url + "/reminders", json=reminder)).status_code == 401
            result = (await client.put(url + "/reminders", headers=headers, json=reminder)).raise_for_status()
            assert result.headers["cache-control"] == "private, no-store" and result.json()["enabled"]
            if mode == "cancel":
                stopped = await client.put(url + "/reminders", headers=headers, json={**key, "enabled": False})
                assert not stopped.raise_for_status().json()["enabled"]
            elif mode == "finished":
                saved = await client.put(url + "/note", headers=headers, json={
                    **key, "answers": ["Пять минут", "Три минуты", "Записывать первый шаг"], "revision": None,
                })
                status = saved.raise_for_status().json()["reminder"]
                assert not status["enabled"] and not status["available"]
            else:
                subscribed = (url, report_id, reminder)
        assert subscribed
        assert await deliver_practice_reminders(maker, now=due - timedelta(seconds=1)) == 0
        assert await deliver_practice_reminders(maker, now=due + timedelta(hours=12)) == 0
        assert await deliver_practice_reminders(maker, now=due) == 1
        assert await deliver_practice_reminders(maker, now=due + timedelta(minutes=1)) == 0
        assert await deliver_practice_reminders(maker, now=due + timedelta(days=7)) == 0
        url, report_id, reminder = subscribed
        assert (await client.put(url + "/reminders", headers=headers, json=reminder)).status_code == 409
    transport.assert_awaited_once()
    notice = transport.await_args.kwargs
    assert notice["telegram_id"] == 12345 and "итог пробной недели" in notice["text"]
    assert "Фикстура" not in notice["text"]
    assert notice["reply_markup"].inline_keyboard[0][0].callback_data == f"mweek:{report_id}:{today}"
    delivery, = (await session.scalars(select(PracticeReminderDelivery))).all()
    assert (delivery.report_id, delivery.week, delivery.review_on) == (report_id, 1, review)
