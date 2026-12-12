"""Проверяет бесплатный личный месяц и общий дневник в Telegram и Mini App."""

from datetime import UTC, date, datetime, time, timedelta
from itertools import count
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers.personal_day import DayChoice, DayWeekChoice
from app.bot.keyboards.main import BTN_PERSONAL_MONTH
from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.daily_practice_note import DailyPracticeNote
from app.models.month_note import MonthNote
from app.models.order import Order
from app.repositories.birth_profiles import BirthProfileRepository
from app.services.astro.numerology import month_review_day, personal_month_plan, personal_month_practice, recent_day_practices
from app.services.astro.personal_month_journal import personal_year_month_comparison
from app.services.astro.personal_year_reflections import save_personal_year_reflection
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.telegram.dry_run import DryRunTelegramSession
from tests.test_miniapp_checkout import TOKEN, signed_init_data


def test_personal_month_follows_profile_timezone_at_new_year():
    """На границе года выбор месяца зависит от зоны анкеты."""
    instant = datetime(2026, 12, 31, 18, tzinfo=UTC)
    birth = date(1992, 7, 10)
    current, months = personal_month_plan(birth, "Asia/Novosibirsk", "2026-12", now=instant)
    assert current == "2027-01"
    assert [entry["period"] for entry in months[:2]] == ["2026-12", "2027-01"]
    assert len(months) == 13 and months[-1]["period"] == "2027-12"
    assert personal_month_plan(birth, "UTC", now=instant)[0] == "2026-12"


async def test_personal_year_reflection_respects_the_local_year_boundary(session, seeded_bot):
    """Проверяет обе анкеты в один момент на границе местного года."""
    owner = await BotFlowService(session).upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Тест"))
    profiles = BirthProfileRepository(session)
    profile = await profiles.create(
        bot_id=seeded_bot.id, user_id=owner.id, name="Анкета", birth_date=date(1992, 7, 10),
        birth_time=None, birth_city="Новосибирск", timezone="UTC",
    )
    instant = datetime(2026, 12, 31, 18, tzinfo=UTC)
    session.add_all([MonthNote(birth_profile_id=profile.id, period=period, text=f"Запись {period}", revision="a" * 32)
                     for period in ("2026-02", "2026-12", "2027-01", "2027-02")])
    await session.flush()
    with pytest.raises(ValueError, match="текущий или прошедший год"):
        await personal_year_month_comparison(session, profile, 2027, now=instant)
    with pytest.raises(ValueError, match="текущий или прошедший год"):
        await save_personal_year_reflection(session, profile, 2027, "Что получилось", "", None, now=instant)
    profile.timezone = "Asia/Novosibirsk"
    saved = await save_personal_year_reflection(session, profile, 2027, "Что получилось", "", None, now=instant)
    assert saved.year == saved.practice["year"] == 2027
    assert await personal_year_month_comparison(session, profile, 2027, now=instant) is None
    archived = await personal_year_month_comparison(session, profile, 2026, now=instant)
    assert [item["period"] for item in archived["entries"]] == ["2026-02", "2026-12"]
    assert all(item["theme"] is None for item in archived["entries"])


async def test_telegram_personal_month_keeps_the_miniapp_journal_in_sync(session, seeded_bot, monkeypatch):
    """Проводит выбор анкеты, запись, сверку версий и переход из файла календаря."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "astro_fixture_bot"
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    other = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой аккаунт"))
    channels = async_sessionmaker(session.bind, expire_on_commit=False)
    dispatcher = BotManager(channels)._build_dispatcher(seeded_bot.id)
    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    telegram = Bot(token=TOKEN, session=transport)
    serial = count(1)

    async def feed(text, *, callback=False, actor=12345, shared=False):
        """Передаёт сообщение или кнопку через штатный диспетчер Telegram."""
        number = next(serial)
        sender = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {
            "message_id": number, "date": int(datetime.now(UTC).timestamp()), "from": sender,
            "chat": {"id": -123 if shared else actor, "type": "group" if shared else "private"},
            "text": "Кнопка" if callback else text,
        }
        if not callback and text.startswith("/"):
            message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        data = {"update_id": number}
        if callback:
            data["callback_query"] = {"id": str(number), "from": sender, "message": message,
                                      "chat_instance": "personal-month-test", "data": text}
        else:
            data["message"] = message
        await dispatcher.feed_update(telegram, Update.model_validate(data, context={"bot": telegram}))
        return requests.await_args.args[1]

    try:
        assert "/profile" in (await feed("/month")).text
        assert "личном чате" in (await feed("/month", shared=True)).text
        assert "/profile" in (await feed("/day")).text
        assert "личном чате" in (await feed("/day", shared=True)).text
        question = "Как понять мой личный месяц?"
        first_visit = await feed(question)
        assert "К числу личного года прибавляем номер месяца" in first_visit.text and "/profile" in first_visit.text
        assert "личном чате" in (await feed(question, shared=True)).text
        profiles = BirthProfileRepository(session)
        primary = await profiles.create(
            bot_id=seeded_bot.id, user_id=user.id, name="Анна", birth_date=date(1992, 7, 10),
            birth_time=None, birth_city="Новосибирск", timezone="Asia/Novosibirsk",
        )
        await session.commit()
        assert "Анна" in (await feed("/month")).text
        daily_card = await feed("/day")
        assert "Анна" in daily_card.text and "Расчёт дня" in daily_card.text and daily_card.protect_content
        explained = await feed(question)
        assert "К числу личного года" in explained.text and "Расчёт месяца" in explained.text
        for number in range(6):
            await profiles.create(
                bot_id=seeded_bot.id, user_id=user.id, name=f"Анкета {number + 1}",
                birth_date=date(2000, 1, number + 1), birth_city="Москва", birth_time=None,
            )
        await session.commit()
        choice = await feed(BTN_PERSONAL_MONTH)
        assert "Выбери анкету" in choice.text
        assert "Выбери анкету" in (await feed(question)).text
        assert choice.reply_markup.inline_keyboard[-1][0].callback_data == "pmonth:pick:6"
        page = await feed("pmonth:pick:6", callback=True)
        button = page.reply_markup.inline_keyboard[0][0]
        assert "Анна" in button.text and button.callback_data == f"pmonth:{primary.id}"
        viewed = await feed(button.callback_data, callback=True)
        current, months = personal_month_plan(primary.birth_date, primary.timezone)
        assert all(value in viewed.text for value in (months[0]["question"], months[0]["formula"], months[0]["year_formula"]))
        assert f"Сверка месяца · {month_review_day(current):%d.%m.%Y}" in viewed.text
        assert "укажи точное время рождения" in viewed.text
        assert all(button.web_app is None for row in viewed.reply_markup.inline_keyboard for button in row)
        earlier = (date.fromisoformat(current + "-01") - timedelta(days=1)).isoformat()[:7]
        earlier_key = f"pmonth:{primary.id}:{earlier.replace('-', '')}"
        prior_key = f"pmonth:{primary.id}:{current.replace('-', '')}:previous"
        other_profile = await profiles.create(
            bot_id=seeded_bot.id, user_id=other.id, name="Чужая анкета", birth_date=date(1988, 1, 8),
            birth_city="Москва", birth_time=None, timezone="Europe/Moscow",
        )
        session.add(MonthNote(birth_profile_id=other_profile.id, period=earlier, text="Чужое наблюдение", revision="a" * 32))
        await session.commit()
        assert (await feed(prior_key, callback=True)).show_alert
        await feed(earlier_key + ":write", callback=True)
        await feed(question)
        month_card = await feed(prior_key.removesuffix(":previous"), callback=True)
        assert question not in month_card.text
        assert any(button.callback_data == prior_key for row in month_card.reply_markup.inline_keyboard for button in row)
        previous = await feed(prior_key, callback=True)
        assert question in previous.text and "Чужое наблюдение" not in previous.text
        assert previous.protect_content and previous.link_preview_options.is_disabled
        assert any(button.callback_data == earlier_key for row in previous.reply_markup.inline_keyboard for button in row)
        assert (await feed(prior_key, callback=True, actor=67890)).show_alert
        assert (await feed(prior_key, callback=True, shared=True)).show_alert
        assert (await feed(earlier_key + ":previous", callback=True)).show_alert
        future_key = f"pmonth:{primary.id}:{months[1]['period'].replace('-', '')}"
        future = await feed(future_key, callback=True)
        assert "когда начнётся этот месяц" in future.text
        assert not any(button.callback_data.endswith(":write") for row in future.reply_markup.inline_keyboard for button in row)
        assert (await feed(future_key + ":write", callback=True)).show_alert
        assert any(button.callback_data == future_key + ":remind" for row in future.reply_markup.inline_keyboard for button in row)
        assert (await feed(future_key + ":remind", callback=True, actor=67890)).show_alert
        assert (await feed(future_key + ":remind", callback=True, shared=True)).show_alert
        enabled = await feed(future_key + ":remind", callback=True)
        assert "Напоминание с 09:00" in enabled.text
        assert any(button.callback_data == future_key + ":off" for row in enabled.reply_markup.inline_keyboard for button in row)
        key = f"pmonth:{primary.id}:{current.replace('-', '')}"
        assert (await feed(key + ":write", callback=True, actor=67890)).show_alert
        assert (await feed(key + ":write", callback=True, shared=True)).show_alert
        await feed(key + ":write", callback=True)
        original = "Попробовала другой распорядок.\nСверю результат через неделю."
        await feed(original)
        visible = await feed(key + ":read", callback=True)
        assert original in visible.text and visible.protect_content and visible.link_preview_options.is_disabled
        assert (await feed(key + ":read", callback=True, actor=67890)).show_alert
        assert (await feed(key + ":read", callback=True, shared=True)).show_alert

        app = create_app()

        async def fixture_session():
            """Подключает Mini App к тому же хранилищу заметок."""
            yield session

        app.dependency_overrides[get_session] = fixture_session
        base = f"/miniapp/{seeded_bot.id}"
        journal = f"{base}/journal/{primary.id}"
        auth = {"X-Telegram-Init-Data": signed_init_data()}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
            path = f"{base}/numerology/{primary.id}"
            day = next(item for item in recent_day_practices(primary.birth_date, primary.timezone)["days"]
                       if item["day"].startswith(current))
            saved_day = f"{base}/daily-notes/{primary.id}/{day['day']}"
            daily_text = "Сравнила два способа начала работы."
            daily_view = DayChoice(profile_id=primary.id, day=day["day"]).pack()
            daily_write = DayChoice(profile_id=primary.id, day=day["day"], write=True).pack()
            assert (await feed(daily_view, callback=True, actor=67890)).show_alert
            assert (await feed(daily_write, callback=True, shared=True)).show_alert
            daily_card = await feed(daily_view, callback=True)
            assert day["formula"] in daily_card.text and day["question"] in daily_card.text
            assert any(button.callback_data == daily_write for row in daily_card.reply_markup.inline_keyboard for button in row)
            assert len(daily_write.encode()) <= 64
            assert "600 символов" in (await feed(daily_write, callback=True)).text
            assert "600 символов" in (await feed("а" * 601)).text
            await feed("/cancel")
            assert (await client.get(saved_day, headers=auth)).raise_for_status().json()["day"] is None
            await feed(daily_write, callback=True)
            response = await feed(daily_text)
            assert "Запись сохранена" in response.text and daily_text in response.text and response.protect_content
            original_day = (await client.get(saved_day, headers=auth)).raise_for_status().json()["day"]
            assert original_day["entry"]["text"] == daily_text and original_day["question"] == day["question"]
            await feed(daily_write, callback=True)
            revised = (await client.put(saved_day, headers=auth, json={
                "text": "Уточнила критерий в Mini App.", "revision": original_day["entry"]["revision"],
            })).raise_for_status().json()["day"]
            conflict = await feed("Эта копия устарела.")
            assert "успели изменить" in conflict.text and revised["entry"]["text"] in conflict.text
            assert "Эта копия устарела" not in conflict.text
            await feed(daily_write, callback=True)
            await feed(daily_text)
            daily = (await client.get(saved_day, headers=auth)).raise_for_status().json()["day"]
            assert daily["entry"]["text"] == daily_text and daily["entry"]["revision"] != revised["entry"]["revision"]
            assert daily["question"] == original_day["question"]
            anchor = date.fromisoformat(day["day"])
            week_start = anchor - timedelta(days=anchor.weekday())
            archive_date = week_start - timedelta(days=20)
            archive_practice = recent_day_practices(
                primary.birth_date, primary.timezone, now=datetime.combine(archive_date, time(12), UTC),
            )["days"][0]
            session.add(DailyPracticeNote(
                birth_profile_id=primary.id, day=archive_date, text="Наблюдение несколько недель назад.",
                practice=archive_practice, revision="9" * 32,
            ))
            await session.commit()
            week_button = DayWeekChoice(profile_id=primary.id, on=day["day"]).pack()
            assert any(button.callback_data == week_button for row in
                       (await feed(daily_view, callback=True)).reply_markup.inline_keyboard for button in row)
            assert (await feed(week_button, callback=True, actor=67890)).show_alert
            assert (await feed(week_button, callback=True, shared=True)).show_alert
            week = await feed(week_button, callback=True)
            assert week.protect_content and week.link_preview_options.is_disabled and daily_text in week.text
            assert daily["question"] in week.text and f"{week_start:%d.%m.%Y}" in week.text
            buttons = {button.text: button.callback_data for row in week.reply_markup.inline_keyboard for button in row}
            assert buttons[anchor.strftime("%d.%m")] == daily_view
            assert buttons["К итогу месяца"] == key
            assert buttons["‹ Неделя с записями"] == DayWeekChoice(profile_id=primary.id, on=archive_date.isoformat()).pack()
            archive = await feed(buttons["‹ Неделя с записями"], callback=True)
            assert "Наблюдение несколько недель назад." in archive.text and daily_text not in archive.text
            assert any(button.text == "Неделя с записями ›" for row in archive.reply_markup.inline_keyboard for button in row)
            day_list_key = key + ":days"
            day_key = key + ":day" + day["day"][-2:]
            card = await feed(key, callback=True)
            assert any(button.callback_data == day_list_key for row in card.reply_markup.inline_keyboard for button in row)
            day_list = await feed(day_list_key, callback=True)
            assert "Какое наблюдение стоит повторить" in day_list.text and daily_text not in day_list.text
            assert any(button.callback_data == day_key for row in day_list.reply_markup.inline_keyboard for button in row)
            selected_day = await feed(day_key, callback=True)
            assert daily_text in selected_day.text and day["question"] in selected_day.text
            assert selected_day.protect_content and selected_day.link_preview_options.is_disabled
            assert any(button.callback_data == daily_view for row in selected_day.reply_markup.inline_keyboard for button in row)
            assert (await feed(day_key, callback=True, actor=67890)).show_alert
            assert (await feed(day_list_key, callback=True, shared=True)).show_alert
            assert (await feed(future_key + ":days", callback=True)).show_alert
            draft_key = next(button.callback_data for row in selected_day.reply_markup.inline_keyboard for button in row
                             if button.text == "Добавить к итогу")
            daily_card = await feed(daily_view, callback=True)
            assert any(button.callback_data == draft_key and button.text == "Добавить к итогу месяца"
                       for row in daily_card.reply_markup.inline_keyboard for button in row)
            preview = await feed(draft_key, callback=True)
            assert preview.protect_content and preview.link_preview_options.is_disabled
            assert original in preview.text and daily_text in preview.text and "Черновик итога" in preview.text
            confirm = preview.reply_markup.inline_keyboard[0][0].callback_data
            assert len(confirm.encode()) <= 64
            assert (await feed(confirm, callback=True, actor=67890)).show_alert
            assert (await feed(confirm, callback=True, shared=True)).show_alert
            note_url = f"{journal}/{current}"
            existing = (await client.get(journal, headers=auth, params={"period": current})).raise_for_status().json()["selected_entry"]
            assert existing["text"] == original
            changed = (await client.put(note_url, headers=auth, json={
                "text": original + "\nДополнено в Mini App.", "revision": existing["revision"],
            })).raise_for_status().json()["entry"]
            assert "Открой новый предпросмотр" in (await feed(confirm, callback=True)).text
            preview = await feed(draft_key, callback=True)
            confirm = preview.reply_markup.inline_keyboard[0][0].callback_data
            updated_day = (await client.put(saved_day, headers=auth, json={
                "text": daily_text + " Уточнила результат.", "revision": daily["entry"]["revision"],
            })).raise_for_status().json()["day"]
            assert "Открой новый предпросмотр" in (await feed(confirm, callback=True)).text
            preview = await feed(draft_key, callback=True)
            confirm = preview.reply_markup.inline_keyboard[0][0].callback_data
            assert "Дополнено в Mini App" in preview.text and updated_day["entry"]["text"] in preview.text
            assert "Наблюдение добавлено к итогу" in (await feed(confirm, callback=True)).text
            assert "уже есть в итоге" in (await feed(confirm, callback=True)).text
            monthly = (await client.get(f"{base}/daily-notes/{primary.id}/month", headers=auth,
                                        params={"period": current})).raise_for_status().json()
            excerpt = next(item["month_excerpt"] for item in monthly["days"] if item["day"] == day["day"])
            saved_month = (await client.get(journal, headers=auth, params={"period": current})).raise_for_status().json()["selected_entry"]
            assert saved_month["text"] == changed["text"] + "\n\n" + excerpt
            assert saved_month["practice"] == existing["practice"]
            assert (await client.get(saved_day, headers=auth)).raise_for_status().json()["day"] == updated_day
            (await client.put(note_url, headers=auth, json={"text": "я" * 1200, "revision": saved_month["revision"]})).raise_for_status()
            assert "не хватает места" in (await feed(draft_key, callback=True)).text
            latest = (await client.get(journal, headers=auth, params={"period": current})).raise_for_status().json()["selected_entry"]
            (await client.put(note_url, headers=auth, json={"text": original, "revision": latest["revision"]})).raise_for_status()
            (await client.put(saved_day, headers=auth, json={
                "text": "", "revision": updated_day["entry"]["revision"],
            })).raise_for_status()
            assert (await feed(day_key, callback=True)).show_alert
            assert (await feed(draft_key, callback=True)).show_alert
            period = months[1]["period"]
            request = {"params": {"period": period}, "json": {"enabled": False}}
            assert (await client.put(path + "/reminders", **request)).status_code == 401
            foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
            assert (await client.put(path + "/reminders", headers=foreign, **request)).status_code == 404
            overview = (await client.get(path, headers=auth, params={"view": "overview", "period": period})).raise_for_status()
            assert overview.json()["reminder"]["enabled"]
            assert overview.json()["previous_entry"]["text"] == original
            current_overview = (await client.get(path, headers=auth, params={"view": "overview", "period": current})).raise_for_status()
            assert current_overview.headers["cache-control"] == "private, no-store"
            assert current_overview.json()["previous_entry"]["period"] == earlier
            assert current_overview.json()["previous_entry"]["text"] == question
            assert (await client.get(path, headers=foreign, params={"view": "overview", "period": current})).status_code == 404
            disabled = (await client.put(path + "/reminders", headers=auth, **request)).raise_for_status()
            assert disabled.headers["cache-control"] == "private, no-store"
            assert not disabled.json()["enabled"] and disabled.json()["available"]
            visible_month = await feed(future_key, callback=True)
            assert any(button.callback_data == future_key + ":remind" for row in visible_month.reply_markup.inline_keyboard for button in row)
            notes = (await client.get(journal, headers=auth)).raise_for_status().json()["entries"]
            note, old_note = notes
            assert note["text"] == original and note["period"] == current
            assert note["practice"]["formula"] == months[0]["formula"]
            assert note["practice"]["question"] == months[0]["question"]
            await feed(key + ":write", callback=True)
            changed = (await client.put(f"{journal}/{current}", headers=auth, json={
                "text": "Пересмотрела итог через Mini App.", "revision": note["revision"],
            })).raise_for_status().json()["entry"]
            await feed("Этот черновик устарел.")
            assert any("изменилась в другом окне" in (getattr(request.args[1], "text", "") or "")
                       for request in requests.await_args_list)
            assert changed["text"] in (await feed(key + ":read", callback=True)).text
            assert changed["practice"] == note["practice"]
            (await client.put(f"{journal}/{earlier}", headers=auth, json={
                "text": "", "revision": old_note["revision"],
            })).raise_for_status()
            assert (await feed(prior_key, callback=True)).show_alert
            refreshed = (await client.get(path, headers=auth, params={"view": "overview", "period": current})).raise_for_status()
            assert refreshed.json()["previous_entry"] is None
            calendar = (await client.get(f"{base}/numerology/{primary.id}/calendar.ics", headers=auth)).raise_for_status()
            assert f"URL:https://t.me/astro_fixture_bot?start=month_{primary.id}_{current.replace('-', '')}" in calendar.text
            last_year = f"{int(current[:4]) - 1}-11"
            older = "В ноябре отметила результат."
            last_year_entry = (await client.put(f"{journal}/{last_year}", headers=auth, json={
                "text": older, "revision": None,
            })).raise_for_status().json()["entry"]
            another = f"{last_year[:4]}-02"
            far = f"{int(current[:4]) - 12}-09"
            for archived_period in (another, far):
                (await client.put(f"{journal}/{archived_period}", headers=auth, json={
                    "text": "Архивное наблюдение.", "revision": None,
                })).raise_for_status()
            for header, status in (({}, 401), (foreign, 404)):
                assert (await client.get(path, headers=header, params={"view": "year"})).status_code == status
            review = (await client.get(path, headers=auth, params={"view": "year"})).raise_for_status()
            assert review.headers["cache-control"] == "private, no-store"
            data = review.json()
            selected = next(year for year in data["years"] if year["year"] == data["reference_year"])
            assert selected["number"] == months[0]["year_number"] and selected["journal"]["period"] == current
            assert data["previous_journal"]["period"] == last_year
            assert [item["period"] for item in data["previous_journal"]["periods"]] == [last_year, another]
            archive = (await client.get(path, headers=auth, params={"view": "year", "period": far})).raise_for_status().json()
            selected_old = next(year for year in archive["years"] if year["year"] == int(far[:4]))
            assert selected_old["journal_navigation"]["newer"] == another
            assert older not in review.text and "Чужое наблюдение" not in review.text
            year_card = await feed(key + ":year", callback=True)
            assert selected["evidence"] in year_card.text and year_card.protect_content
            saved_button = f"pmonth:{primary.id}:{last_year.replace('-', '')}:read"
            assert any(button.callback_data == saved_button for row in year_card.reply_markup.inline_keyboard for button in row)
            older_card = await feed(saved_button, callback=True)
            assert older in older_card.text and last_year_entry["practice"]["formula"] in older_card.text
            archive_key = f"pmonth:{primary.id}:{last_year.replace('-', '')}:year"
            earlier_card = await feed(archive_key, callback=True)
            earlier_buttons = [button.callback_data for row in earlier_card.reply_markup.inline_keyboard for button in row]
            assert saved_button in earlier_buttons and f"pmonth:{primary.id}:{another.replace('-', '')}:read" in earlier_buttons
            assert f"pmonth:{primary.id}:{far.replace('-', '')}:year" in earlier_buttons
            compare_key = archive_key.removesuffix(":year") + ":ycompare"
            assert compare_key in earlier_buttons
            params = {"view": "year-compare", "period": last_year}
            for header, status in (({}, 401), (foreign, 404)):
                assert (await client.get(path, headers=header, params=params)).status_code == status
            assert (await feed(compare_key, callback=True, actor=67890)).show_alert
            assert (await feed(compare_key, callback=True, shared=True)).show_alert
            past_first = (await client.get(journal, headers=auth, params={"period": another})).json()["selected_entry"]
            long_note = "Начало наблюдения. " + "я" * 1100 + " Конец наблюдения."
            (await client.put(f"{journal}/{another}", headers=auth, json={
                "text": long_note, "revision": past_first["revision"],
            })).raise_for_status()
            middle = last_year[:4] + "-06"
            middle_entry = (await client.put(f"{journal}/{middle}", headers=auth, json={
                "text": "Промежуточная запись.", "revision": None,
            })).raise_for_status().json()["entry"]
            compare_response = (await client.get(path, headers=auth, params=params)).raise_for_status()
            assert compare_response.headers["cache-control"] == "private, no-store"
            comparison = compare_response.json()["comparison"]
            assert comparison["year"] == int(last_year[:4])
            first, last = comparison["entries"]
            assert first["period"] == another and first["excerpt"] == long_note[:360] + "…"
            assert first["theme"] == past_first["practice"]["theme"]
            assert last["period"] == last_year and last["excerpt"] == older
            assert [month["period"] for month in comparison["months"]] == [another, middle, last_year]
            requested = {**params, "compare_first": last_year, "compare_second": middle}
            custom = (await client.get(path, headers=auth, params=requested)).raise_for_status().json()["comparison"]
            assert [item["period"] for item in custom["entries"]] == [middle, last_year]
            assert custom["entries"][0]["excerpt"] == "Промежуточная запись."
            assert custom["entries"][0]["theme"] == middle_entry["practice"]["theme"]
            for invalid in (
                {**params, "compare_first": middle},
                {**requested, "compare_second": last_year},
                {**requested, "compare_second": current},
                {**requested, "compare_second": last_year[:4] + "-10"},
            ):
                assert (await client.get(path, headers=auth, params=invalid)).status_code == 422
            assert (await client.get(path, headers=foreign, params=requested)).status_code == 404
            comparison_card = await feed(compare_key, callback=True)
            assert comparison_card.protect_content and comparison_card.link_preview_options.is_disabled
            assert first["excerpt"] in comparison_card.text and "Конец наблюдения" not in comparison_card.text
            assert older in comparison_card.text and comparison["question"] in comparison_card.text
            compare_actions = {item.text: item.callback_data for row in comparison_card.reply_markup.inline_keyboard for item in row}
            assert long_note in (await feed(compare_actions[f"Открыть · {first['label']}"], callback=True)).text
            assert compare_actions["К личному году"] == archive_key
            chooser = await feed(compare_actions["Выбрать другие месяцы"], callback=True)
            assert chooser.protect_content and "Выбери первый месяц" in chooser.text
            first_choice = next(item.callback_data for row in chooser.reply_markup.inline_keyboard for item in row
                                if item.text == last["label"])
            second_chooser = await feed(first_choice, callback=True)
            assert last["label"] in second_chooser.text and "Выбери второй месяц" in second_chooser.text
            second_choice = next(item.callback_data for row in second_chooser.reply_markup.inline_keyboard for item in row
                                 if item.text == custom["entries"][0]["label"])
            chosen = await feed(second_choice, callback=True)
            assert chosen.protect_content and chosen.text.index("Промежуточная запись.") < chosen.text.index(older)
            assert "Начало наблюдения" not in chosen.text
            assert (await feed(second_choice, callback=True, actor=67890)).show_alert
            chosen_actions = {item.text: item.callback_data for row in chosen.reply_markup.inline_keyboard for item in row}
            assert "Что сработало" in (await feed(chosen_actions["Записать вывод"], callback=True)).text
            assert "Теперь проверяю результат по пятницам." in (await feed("Теперь проверяю результат по пятницам.")).text
            (await client.put(f"{journal}/{middle}", headers=auth, json={
                "text": "", "revision": middle_entry["revision"],
            })).raise_for_status()
            assert (await feed(second_choice, callback=True)).show_alert
            assert (await client.get(path, headers=auth, params=requested)).status_code == 422
            assert (await client.get(path, headers=auth, params={"view": "year-compare", "period": far})).json() == {"comparison": None}
            far_compare = f"pmonth:{primary.id}:{far.replace('-', '')}:ycompare"
            assert "два месяца одного года" in (await feed(far_compare, callback=True)).text
            assert (await feed(key + ":year", callback=True, actor=67890)).show_alert
            assert (await feed(key + ":year", callback=True, shared=True)).show_alert
            year = int(current[:4])
            reflection_year = int(far[:4]) - 2
            reflection_url = f"{journal}/{reflection_year}-01"
            new_body = {"kind": "year", "summary": "Два раза записала наблюдение.",
                        "next_step": "В следующий раз отмечу дату.", "revision": None}
            assert (await client.put(reflection_url, json=new_body)).status_code == 401
            assert (await client.put(reflection_url, headers=foreign, json=new_body)).status_code == 404
            assert (await client.put(f"{journal}/{year+1}-01", headers=auth, json=new_body)).status_code == 422
            assert (await client.put(f"{journal}/{reflection_year}-02", headers=auth, json=new_body)).status_code == 422
            reflection = (await client.put(reflection_url, headers=auth, json=new_body)).raise_for_status().json()["reflection"]
            assert reflection["practice"]["year"] == reflection_year
            readonly = (await client.get(path, headers=auth, params={"view": "year", "period": far})).raise_for_status().json()
            selected_far = next(item for item in readonly["years"] if item["year"] == int(far[:4]))
            assert selected_far["journal_navigation"]["older"] == f"{reflection_year}-01"
            assert selected_far["previous_reflection"]["next_step"] == new_body["next_step"]
            same = await feed(key + ":year", callback=True)
            assert new_body["next_step"] in same.text and same.protect_content
            prior_key = f"pmonth:{primary.id}:{reflection_year}12"
            assert any(button.callback_data == prior_key + ":year" for row in same.reply_markup.inline_keyboard for button in row)
            assert (await feed(prior_key + ":ysummary", callback=True, actor=67890)).show_alert
            await feed(prior_key + ":ysummary", callback=True)
            update = {**new_body, "summary": "Снова сверила наблюдение.", "revision": reflection["revision"]}
            saved = (await client.put(reflection_url, headers=auth, json=update)).raise_for_status().json()["reflection"]
            card = await feed("Этот итог должен остаться черновиком.")
            assert saved["summary"] in card.text and "должен остаться черновиком" not in card.text
            assert any("Итог года изменился" in (getattr(call.args[1], "text", "") or "") for call in requests.await_args_list)
            assert saved["practice"] == reflection["practice"]
            await feed(key + ":ystep", callback=True)
            current_card = await feed("Оставлю десять минут для сверки.")
            assert current_card.protect_content and "Оставлю десять минут" in current_card.text
            export = (await client.get(journal + "/export.txt?include_practice=1", headers=auth)).raise_for_status()
            assert saved["summary"] in export.text and "Оставлю десять минут" in export.text
            assert saved["practice"]["formula"] in export.text and "Архивное наблюдение" in export.text
            empty = (await client.put(reflection_url, headers=auth, json={
                "kind": "year", "summary": "", "next_step": "", "revision": saved["revision"],
            })).raise_for_status().json()
            assert empty["reflection"] is None
            (await client.put(f"{journal}/{last_year}", headers=auth, json={
                "text": "", "revision": last_year_entry["revision"],
            })).raise_for_status()
            for archived_period in (another, far):
                archived_entry = (await client.get(journal, headers=auth, params={"period": archived_period})).json()["selected_entry"]
                (await client.put(f"{journal}/{archived_period}", headers=auth, json={
                    "text": "", "revision": archived_entry["revision"],
                })).raise_for_status()

            year, month = map(int, current.split("-"))
            matching_periods = []
            for offset in range(1, 36):
                candidate_year, candidate_month_index = divmod(year * 12 + month - 1 - offset, 12)
                practice = personal_month_practice(primary.birth_date, candidate_year, candidate_month_index + 1)
                if practice["number"] == months[0]["number"]:
                    matching_periods.append(practice["period"])
            matching_period, older_match = matching_periods[:2]
            for saved_period, text in (
                (older_match, "Первый месяц с этой темой."),
                (matching_period, "Второй месяц с этой темой."),
            ):
                (await client.put(f"{journal}/{saved_period}", headers=auth, json={
                    "text": text, "revision": None,
                })).raise_for_status()
            params = {"view": "overview", "period": current}
            combined = (await client.get(path, headers=auth, params=params)).raise_for_status().json()
            assert combined["previous_entry"]["period"] == matching_period
            assert combined["previous_entry"]["same_number"] and combined["same_number_entry"] is None
            combined_card = await feed(key, callback=True)
            assert any("то же число" in button.text for row in combined_card.reply_markup.inline_keyboard for button in row)
            matching_key = key + ":matching"
            assert (await feed(matching_key, callback=True)).show_alert
            (await client.put(f"{journal}/{earlier}", headers=auth, json={
                "text": "Недавняя запись на другую тему.", "revision": None,
            })).raise_for_status()
            separated = (await client.get(path, headers=auth, params=params)).raise_for_status().json()
            assert separated["previous_entry"]["period"] == earlier and not separated["previous_entry"]["same_number"]
            assert separated["same_number_entry"]["period"] == matching_period
            assert "по какому признаку" in separated["same_number_entry"]["question"]
            assert separated["same_number_entry"]["practice"]["action"]
            month_card = await feed(key, callback=True)
            assert any(button.callback_data == matching_key for row in month_card.reply_markup.inline_keyboard for button in row)
            matching_card = await feed(matching_key, callback=True)
            assert "Второй месяц с этой темой." in matching_card.text and "Первый месяц" not in matching_card.text
            assert separated["same_number_entry"]["practice"]["action"] in matching_card.text
            assert matching_card.protect_content and matching_card.link_preview_options.is_disabled
            assert (await feed(matching_key, callback=True, actor=67890)).show_alert
            assert (await feed(matching_key, callback=True, shared=True)).show_alert
            public = await client.get(path, params=params)
            assert public.status_code == 401 and "Второй месяц" not in public.text
            comparison_key = next(button.callback_data for row in matching_card.reply_markup.inline_keyboard for button in row
                                  if button.text == "Сравнить и записать итог")
            assert comparison_key == key + ":compare" + matching_period.replace("-", "")
            assert (await feed(comparison_key, callback=True, actor=67890)).show_alert
            assert (await feed(comparison_key, callback=True, shared=True)).show_alert
            assert (await feed(key + ":compare" + earlier.replace("-", ""), callback=True)).show_alert
            older_card = await feed(key + ":compare" + older_match.replace("-", ""), callback=True)
            assert "Первый месяц с этой темой." in older_card.text and "Второй месяц" not in older_card.text
            comparison_card = await feed(comparison_key, callback=True)
            assert comparison_card.protect_content
            assert "Второй месяц с этой темой." in comparison_card.text
            assert months[0]["action"] in comparison_card.text and "по какому признаку" in comparison_card.text
            assert comparison_card.text.count(months[0]["action"]) == 1
            await feed("Повторю прежний шаг и сверю результат через неделю.")
            previous_after = (await client.get(journal, headers=auth, params={"period": matching_period})).json()
            current_after = (await client.get(journal, headers=auth, params={"period": current})).json()
            assert previous_after["selected_entry"]["text"] == "Второй месяц с этой темой."
            assert current_after["selected_entry"]["text"] == "Повторю прежний шаг и сверю результат через неделю."
        opened = await feed(f"/start month_{primary.id}_{current.replace('-', '')}")
        assert months[0]["question"] in opened.text
        assert "Анкета недоступна" in (await feed(f"/start month_{primary.id}_{current.replace('-', '')}", actor=67890)).text
        exact = await profiles.create(
            bot_id=seeded_bot.id, user_id=user.id, name="Точная анкета", birth_date=date(1992, 7, 10),
            birth_time=time(8, 45), birth_city="Санкт-Петербург", timezone="Europe/Moscow",
        )
        await session.commit()
        past = await feed(f"pmonth:{exact.id}:202402", callback=True)
        assert "Сверка месяца · 29.02.2024" in past.text and "Точные аспекты · Europe/Moscow" in past.text
        assert len(past.text.split("Точные аспекты · Europe/Moscow\n", 1)[1].splitlines()) == 3
        assert not (await session.scalars(select(Order.id))).all()
    finally:
        await telegram.session.close()
