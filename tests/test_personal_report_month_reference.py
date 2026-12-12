"""Проверяет перенос личного наблюдения только в подходящий оплаченный месяц."""

from datetime import UTC, date, datetime
from itertools import count
from unittest.mock import AsyncMock

import httpx
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.daily_practice_note import DailyPracticeNote
from app.models.month_note import MonthNote
from app.models.report_month_note import ReportMonthNote
from app.services.astro.numerology import pair_numerology_snapshot, personal_month_practice, recent_day_practices
from app.services.astro.personal_year_reflections import save_personal_year_reflection
from app.services.bot_flow import BirthProfileInput, BotFlowService
from app.services.bots.bot_manager import BotManager
from app.services.reports import month_journal
from app.services.reports.month_practice import report_numerology
from app.services.reports.practice_links import month_report_callback
from app.services.telegram.dry_run import DryRunTelegramSession
from tests.test_miniapp_checkout import TOKEN, signed_init_data
from tests.test_practice_reminders import ready_reports

PERIOD = "2026-10"
REFERENCE = datetime(2026, 10, 1, 12, tzinfo=UTC)


async def test_paid_personal_month_can_reuse_only_the_owners_matching_observation(session, seeded_bot, monkeypatch):
    """Проверяет область доступа, черновик, версии источника и отдельное сохранение."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    ((report, order), (paired, paired_order)) = await ready_reports(session, seeded_bot, 2)
    flow = BotFlowService(session)
    owner = report.user_id
    profile = await flow.create_birth_profile(
        seeded_bot.id, owner, BirthProfileInput("Анна", "14.08.1992", None, "Новосибирск"),
    )
    second = await flow.create_birth_profile(
        seeded_bot.id, owner, BirthProfileInput("Другой профиль", "10.07.1992", None, "Новосибирск"),
    )
    order.birth_profile_id = paired_order.birth_profile_id = profile.id
    paired_order.partner_profile_id = second.id
    paired.product_code = "relationship_report"
    report.chart_data = {"numerology": report_numerology(profile.birth_date, profile.timezone, report.product_code, now=REFERENCE)}
    paired.chart_data = {"pair_numerology": pair_numerology_snapshot(
        profile.birth_date, second.birth_date, profile.timezone, now=REFERENCE,
    )}
    personal_step = "Проверю один способ подготовки к похожим задачам."
    annual = await save_personal_year_reflection(
        session, profile, 2026, "Личный итог остаётся в исходном дневнике.", personal_step, None, now=REFERENCE,
    )
    await save_personal_year_reflection(session, profile, 2025, "", "Шаг другого года.", None, now=REFERENCE)
    await save_personal_year_reflection(session, second, 2026, "", "Шаг другой анкеты.", None, now=REFERENCE)
    initial = "Попробовала записать один рабочий вопрос заранее."
    long_note = ("Первая попытка за месяц. " * 35).strip()
    source = MonthNote(birth_profile_id=profile.id, period=PERIOD, revision="a" * 32, text=initial)
    day = date(2026, 10, 9)
    later_day = date(2026, 11, 3)

    def practice_for(on):
        """Считает исходный вопрос дневной записи для проверяемой даты."""
        return recent_day_practices(
            profile.birth_date, profile.timezone, now=datetime(on.year, on.month, on.day, 12, tzinfo=UTC),
        )["days"][0]

    daily = DailyPracticeNote(birth_profile_id=profile.id, day=day, revision="1" * 32,
                              practice=practice_for(day), text="Дневное наблюдение октября.")
    later = DailyPracticeNote(birth_profile_id=profile.id, day=later_day, revision="2" * 32,
                              practice=practice_for(later_day), text="Дневное наблюдение ноября.")
    daily_notes = month_journal.personal_month_daily_notes

    async def fixed_daily_notes(session, profile, period, *, now=None):
        """Фиксирует дату проверки, чтобы обе пробные записи были в прошлом."""
        return await daily_notes(session, profile, period, now=now or datetime(2026, 12, 1, 12, tzinfo=UTC))

    monkeypatch.setattr(month_journal, "personal_month_daily_notes", fixed_daily_notes)
    session.add_all([
        source,
        daily, later,
        DailyPracticeNote(birth_profile_id=second.id, day=day, revision="3" * 32,
                          practice=practice_for(day), text="Дневная запись другой анкеты."),
        DailyPracticeNote(birth_profile_id=profile.id, day=date(2026, 10, 10), revision="4" * 32,
                          practice={**practice_for(day), "month_formula": "другая формула"}, text="Другая формула дня."),
        MonthNote(birth_profile_id=profile.id, period="2026-11", revision="b" * 32, text=long_note),
        MonthNote(birth_profile_id=second.id, period=PERIOD, revision="c" * 32, text="Запись другой анкеты."),
    ])
    await session.commit()
    app = create_app()

    async def isolated():
        """Использует изолированное хранилище двух тестовых покупок."""
        yield session

    app.dependency_overrides[get_session] = isolated
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    prefix = f"/miniapp/{seeded_bot.id}/reports"
    url = f"{prefix}/{report.id}/months"
    selected = f"{url}?period={PERIOD}"
    revision = source.revision
    key = month_report_callback(report.id, PERIOD)
    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def press(action, *, actor=12345, shared=False):
        """Передаёт callback через настоящий диспетчер с тестовой доставкой."""
        number = next(serial)
        user = {"id": actor, "first_name": "Проверка", "is_bot": False}
        chat = {"id": -12 if shared else actor, "type": "group" if shared else "private"}
        data = {"update_id": number, "callback_query": {
            "id": str(number), "from": user, "chat_instance": "personal-observation", "data": action,
            "message": {"message_id": number, "date": int(REFERENCE.timestamp()), "from": user, "chat": chat, "text": "Месяц"},
        }}
        await dispatcher.feed_update(bot, Update.model_validate(data, context={"bot": bot}))
        return requests.await_args.args[1]

    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local", headers=headers) as client:
            assert (await client.get(selected, headers={"X-Telegram-Init-Data": signed_init_data(67890)})).status_code == 404
            result = (await client.get(selected)).raise_for_status()
            assert result.headers["cache-control"] == "private, no-store"
            october, november, december = result.json()["periods"][:3]
            assert october["entry"] is None
            assert october["personal_observation"]["draft"] == f"Из «Личного месяца»\n{initial}"
            annual_callback = f"{key}:copy_y{annual.revision}"
            assert october["personal_year_step"] == {"text": personal_step, "reuse_token": f"y{annual.revision}"}
            assert len(f"rmonth:2147483647:202610:copy_y{annual.revision}".encode()) <= 64
            assert all("personal_year_step" not in month for month in (november, december))
            assert all(text not in result.text for text in (annual.summary, "Шаг другого года.", "Шаг другой анкеты."))
            assert november["personal_observation"]["text"] == long_note
            assert november["personal_observation"]["draft"] is None and "personal_observation" not in december
            pair = (await client.get(f"{prefix}/{paired.id}/months?period={PERIOD}")).raise_for_status().json()
            assert all("personal_observation" not in month for month in pair["periods"])
            assert all("personal_year_step" not in month for month in pair["periods"])
            assert "Запись другой анкеты." not in result.text
            assert daily.text not in result.text
            archive = await client.get(url + ".txt")
            assert initial not in archive.text and daily.text not in archive.text
            assert personal_step not in archive.text
            annual_open = await press(key + ":year")
            assert annual_open.protect_content and personal_step in annual_open.text and annual.summary not in annual_open.text
            assert annual_open.reply_markup.inline_keyboard[0][0].callback_data == annual_callback
            assert (await press(annual_callback, actor=67890)).show_alert
            assert (await press(annual_callback, shared=True)).show_alert
            observations = f"{selected}&view=daily-observations"
            days = (await client.get(observations)).raise_for_status()
            assert days.headers["cache-control"] == "private, no-store"
            assert days.json()["observations"] == [{
                "day": day.isoformat(), "label": "09.10.2026", "question": daily.practice["question"],
                "text": daily.text, "revision": daily.revision, "draft": f"Из дневной практики · 09.10.2026\n{daily.text}",
            }]
            assert (await client.get(observations, headers={"X-Telegram-Init-Data": ""})).status_code == 401
            foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
            assert (await client.get(observations, headers=foreign)).status_code == 404
            assert (await client.get(f"{prefix}/{paired.id}/months?period={PERIOD}&view=daily-observations")).json()["observations"] == []
            assert (await client.get(f"{url}?period=2026-09&view=daily-observations")).status_code == 404
            assert (await client.get(f"{url}?view=daily-observations")).status_code == 422
            dates = await press(key + ":days")
            assert dates.protect_content and "09.10" == dates.reply_markup.inline_keyboard[0][0].text
            assert daily.text not in dates.text
            assert (await press(key + ":day09", actor=67890)).show_alert
            assert (await press(key + ":day09", shared=True)).show_alert
            detail = await press(key + ":day09")
            assert daily.text in detail.text and daily.practice["question"] in detail.text
            capture = detail.reply_markup.inline_keyboard[0][0].callback_data
            assert capture == key + ":daily_" + daily.revision
            assert len(f"rmonth:2147483647:202610:daily_{daily.revision}".encode()) <= 64
            daily.revision = "5" * 32
            await session.commit()
            assert (await press(capture)).show_alert
            assert await session.get(ReportMonthNote, (report.id, PERIOD)) is None

            personal = key + ":personal"
            old_callback = key + f":result_{revision}"
            assert len(f"rmonth:2147483647:202610:result_{revision}".encode()) == 64
            assert (await press(personal, actor=67890)).show_alert
            assert (await press(personal, shared=True)).show_alert
            card = await press(key)
            assert initial not in card.text
            assert any(button.callback_data == personal for row in card.reply_markup.inline_keyboard for button in row)
            shown = await press(personal)
            assert shown.protect_content and shown.parse_mode is None and initial in shown.text
            assert shown.reply_markup.inline_keyboard[0][0].callback_data == old_callback
            assert await session.get(ReportMonthNote, (report.id, PERIOD)) is None

            source.text = "Один заранее записанный вопрос убрал лишнее уточнение."
            source.revision = "d" * 32
            await session.commit()
            assert (await press(old_callback)).show_alert
            assert await session.get(ReportMonthNote, (report.id, PERIOD)) is None
            saved = (await client.put(f"{url}/{PERIOD}", json={
                "text": "", "revision": None, "intention": "Проверю на двух похожих задачах.",
                "review_on": "2026-10-20",
            })).raise_for_status().json()
            paid = saved["periods"][0]["entry"]
            confirm = (await press(personal)).reply_markup.inline_keyboard[0][0].callback_data
            assert (await press(confirm, actor=67890)).show_alert
            await press(confirm)
            result = (await client.get(selected)).raise_for_status().json()["periods"][0]["entry"]
            assert result["text"] == "Из «Личного месяца»\n" + source.text
            assert result["intention"] == paid["intention"] and result["review_on"] == paid["review_on"]
            assert (await press(confirm)).show_alert
            assert source.text == "Один заранее записанный вопрос убрал лишнее уточнение."
            assert source.revision == "d" * 32
            nov_url = f"{url}/2026-11"
            nov = (await client.put(nov_url, json={
                "text": "", "revision": None, "intention": "Проверю ещё раз.", "review_on": "2026-11-12",
            })).raise_for_status().json()
            action = (await press(month_report_callback(report.id, "2026-11") + ":day03")).reply_markup.inline_keyboard[0][0].callback_data
            await press(action)
            november = (await client.get(selected)).raise_for_status().json()["periods"][1]["entry"]
            assert november["text"] == f"Из дневной практики · 03.11.2026\n{later.text}"
            assert november["intention"] == nov["periods"][1]["entry"]["intention"] and november["review_on"] == "2026-11-12"
            assert (await press(action)).show_alert
            assert later.revision == "2" * 32

            original_practice = personal_month_practice(profile.birth_date, 2026, 10)
            profile.birth_date = date(1992, 9, 14)
            await session.commit()
            changed = (await client.get(selected)).raise_for_status().json()
            assert all("personal_observation" not in month for month in changed["periods"])
            assert changed["periods"][0]["entry"]["text"] == result["text"]
            assert (await client.get(observations)).raise_for_status().json()["observations"] == []
            source.practice = original_practice
            await session.commit()
            recognized = (await client.get(selected)).raise_for_status().json()["periods"]
            assert recognized[0]["personal_observation"]["text"] == source.text
            assert "personal_observation" not in recognized[1]
            assert recognized[0]["personal_year_step"]["text"] == personal_step
            assert (await press(annual_callback)).show_alert
            cleared = (await client.put(f"{url}/{PERIOD}", json={
                "text": result["text"], "revision": result["revision"], "intention": "",
            })).raise_for_status().json()["periods"][0]["entry"]
            assert "review_on" not in cleared
            original_formula = dict(annual.practice)
            annual.practice = {**original_formula, "formula": "Другая формула."}
            await session.commit()
            assert "personal_year_step" not in (await client.get(selected)).raise_for_status().json()["periods"][0]
            assert (await press(annual_callback)).show_alert
            annual.practice = original_formula
            annual.revision = "e" * 32
            await session.commit()
            assert (await press(annual_callback)).show_alert
            confirmed = (await press(key + ":year")).reply_markup.inline_keyboard[0][0].callback_data
            await press(confirmed)
            carried = (await client.get(selected)).raise_for_status().json()["periods"][0]["entry"]
            assert carried["intention"] == personal_step and carried["text"] == result["text"]
            assert "review_on" not in carried and annual.next_step == personal_step
            assert (await press(confirmed)).show_alert
            order.status = "refunded"
            await session.commit()
            assert (await client.get(observations)).status_code == 404
            assert (await press(confirmed)).show_alert
    finally:
        await bot.session.close()
