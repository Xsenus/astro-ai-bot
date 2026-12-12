"""Проверяет сравнение финансовых замеров и сохранение в недельном итоге."""

from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.report_finance_note import ReportFinanceNote
from app.models.report_practice import ReportPracticeProgress
from app.services.astro.ephemeris import natal_ephemeris
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS
from app.services.reports.finance_followup_reminders import deliver_finance_followup_reminders
from app.services.reports.finance_measurements import (
    compare_measurements,
    measurement_values,
    normalize_measurements,
)
from app.services.reports.finance_notes import attach_finance_notes
from app.services.reports.finance_worksheet import finance_trial_worksheet, vip_finance_worksheet
from app.services.reports.interactive_practice import interactive_practice, practice_payload
from app.services.reports.month_practice import report_numerology
from app.services.reports.practice_exercises import practice_exercises, render_exercise_note
from app.services.reports.practice_links import PracticeLink
from app.services.reports.practice_plan import practice_plan
from app.services.reports.renderer import ReportRenderer
from app.services.reports.snapshot import report_snapshot
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import signed_init_data
from tests.test_practice_reminders import ready_reports


async def test_finance_previous_notes_follow_topic_date_and_purchase(session, seeded_bot):
    """Проверяет прежние записи в пересекающихся диапазонах и изоляцию покупок."""
    [(report, _), (other, _)] = await ready_reports(session, seeded_bot, 2)
    spending, work = "Расходы", "Рабочие договорённости"
    fixture = (
        (report.id, "2026-09-22", spending, "Старая запись до диапазона"),
        (report.id, "2026-10-04", spending, "Ближайшая запись до диапазона"),
        (other.id, "2026-10-05", spending, "Запись другой покупки"),
        (report.id, "2026-10-05", work, "Запись другой темы"),
        (report.id, "2026-10-08", spending, "Итог из пересекающегося диапазона"),
        (report.id, "2026-10-10", spending, "Итог текущей даты"),
        (report.id, "2026-10-15", spending, "Более поздний итог"),
    )
    notes = [
        ReportFinanceNote(report_id=id_, day=date.fromisoformat(day), start_on=date.fromisoformat(day),
                          topic=topic, text=text, revision="a" * 32)
        for id_, day, topic, text in fixture
    ]
    session.add_all(notes)
    await session.commit()
    planned = [
        {"day": f"2026-10-{day:02d}", "topic": topic, "published": published}
        for day, topic, published in ((6, spending, False), (10, spending, False), (13, spending, False), (9, work, True))
    ]
    calendar = {"events": planned}
    await attach_finance_notes(session, report.id, calendar)
    assert [event["previous_note"]["text"] for event in planned[:3]] == [
        "Ближайшая запись до диапазона", "Итог из пересекающегося диапазона", "Итог текущей даты",
    ]
    assert planned[1]["note"]["text"] == "Итог текущей даты"
    assert "previous_note" not in planned[3]
    await session.delete(notes[4])
    await session.commit()
    await attach_finance_notes(session, report.id, calendar)
    assert planned[1]["previous_note"]["day"] == "2026-10-04"


async def test_finance_checkin_reminder_is_private_bound_to_revision_and_sent_once(session, seeded_bot, monkeypatch):
    """Проверяет согласие владельца, его отмену, редакцию, часы и повторный обход очереди."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    push = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", push)
    [(report, _)] = await ready_reports(session, seeded_bot, 1)
    day = datetime.now(UTC).date() + timedelta(days=7)
    moment = datetime.combine(day, time(2), tzinfo=UTC)
    report.content_text = "Сохранённый финансовый план."
    report.chart_data = {
        **report.chart_data, "finance_worksheet": finance_trial_worksheet("spending"),
        "calculation_reference": {"timezone": "Asia/Novosibirsk"},
    }
    await session.commit()
    app = create_app()

    async def test_session():
        """Подставляет тестовую сессию для проверки согласия владельца."""
        yield session

    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}/reports/{report.id}/practice"
    endpoint = base + "/finance-followup/reminder"
    owner = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        practice = (await client.get(base, headers=owner)).raise_for_status().json()
        values = ["Сравню меню", "Не более 2 500 ₽", day.strftime("%d.%m.%Y"), ""]
        followup = {"plan_key": practice["plan_key"], "revision": None, "values": values}
        followup_url = base + "/3/finance-followup"
        saved = (await client.put(followup_url, headers=owner, json=followup)).raise_for_status().json()
        consent = saved["finance_followup_reminder"]
        form = {"day": day.isoformat(), "revision": consent["revision"], "enabled": True}
        assert (await client.put(endpoint, json=form)).status_code == 401
        assert (await client.put(endpoint, headers=foreign, json=form)).status_code == 404
        assert await deliver_finance_followup_reminders(maker, now=moment) == 0
        response = (await client.put(endpoint, headers=owner, json=form)).raise_for_status()
        assert response.headers["cache-control"] == "private, no-store" and response.json()["enabled"]
        assert await deliver_finance_followup_reminders(maker, now=moment - timedelta(seconds=1)) == 0
        disabled = (await client.put(endpoint, headers=owner, json={**form, "enabled": False})).raise_for_status()
        assert not disabled.json()["enabled"]
        assert await deliver_finance_followup_reminders(maker, now=moment) == 0
        (await client.put(endpoint, headers=owner, json=form)).raise_for_status()
        values[1] = "Не более 2 200 ₽"
        followup["revision"] = consent["revision"]
        edited = (await client.put(followup_url, headers=owner, json=followup)).raise_for_status().json()
        assert not edited["finance_followup_reminder"]["enabled"]
        assert (await client.put(endpoint, headers=owner, json=form)).status_code == 409
        assert await deliver_finance_followup_reminders(maker, now=moment) == 0
        form["revision"] = edited["finance_followup_reminder"]["revision"]
        (await client.put(endpoint, headers=owner, json=form)).raise_for_status()
        assert await deliver_finance_followup_reminders(maker, now=moment) == 1
        assert await deliver_finance_followup_reminders(maker, now=moment) == 0
    push.assert_awaited_once()
    sent = push.await_args.kwargs
    button = sent["reply_markup"].inline_keyboard[0][0]
    assert sent["telegram_id"] == 12345 and button.callback_data == f"rexercise:{report.id}:fincheck"
    assert all(value not in sent["text"] for value in values[:2])


@pytest.mark.parametrize(("focus", "first", "second", "deltas"), [
    ("standard", ["45"], ["35"], ["-10 мин"]),
    ("spending", ["2 800,50", "6"], ["2\u202f350,50", "3"], ["-450 ₽", "-3", "+316,75 ₽"]),
    ("spending", ["1", "6"], ["1", "3"], ["0 ₽", "-3", "+0,16 ₽"]),
    ("work", ["90", "4"], ["70", "2"], ["-20 мин", "-2"]),
    ("income", ["5", "2"], ["10", "3"], ["+5", "+1", "-10 п. п."]),
    ("capacity", ["60", "85"], ["60", "65"], ["0 мин", "-20 мин", "-20 мин"]),
])
def test_finance_comparison_uses_actual_measurements(focus, first, second, deltas):
    """Сравнивает деньги, время, число действий и долю, когда группы разного размера."""
    rows = compare_measurements(focus, measurement_values(focus, first), measurement_values(focus, second))
    assert [row["delta"] for row in rows] == deltas


def test_finance_measures_distinguish_zero_from_missing_value():
    """Ноль участвует в сравнении, а отсутствующее или неверное число сохраняет пропуск."""
    assert normalize_measurements("spending", ["2\u00a0350,50", "0"]) == ["2350.50", "0"]
    no_purchases = measurement_values("spending", ["0", "0"])
    no_charge = measurement_values("spending", ["0", "1"])
    assert compare_measurements("spending", no_purchases, no_charge)[-1] == {
        "label": "Средняя сумма покупки", "first": "—", "second": "0 ₽", "delta": "—",
    }
    first = measurement_values("income", ["0", "0"])
    second = measurement_values("income", ["10", "0"])
    assert compare_measurements("income", first, second)[-1] == {
        "label": "Доля проявивших интерес", "first": "—", "second": "0 %", "delta": "—",
    }
    for values in (["1 2", "0"], ["2", "3"], ["5", "1,5"], ["5", "-1"]):
        with pytest.raises(ValueError):
            measurement_values("income", values)


@pytest.mark.parametrize(("point", "expected"), [
    ("Венера", "spending"), ("Меркурий", "work"), ("Юпитер", "income"), ("Сатурн", "capacity"), (None, "standard"),
])
def test_vip_worksheet_uses_the_same_point_as_the_finance_calendar(point, expected):
    """Одна и та же тема применяется в начале плана и при завершении месяца."""
    events = [{"natal": "Луна"}, {"natal": point}] if point else []
    worksheet = vip_finance_worksheet({"finance_calendar": {"events": events}})
    assert worksheet["focus"] == expected
    assert worksheet["measurement_weeks"] == [1, 4]
    assert [item["week"] for item in worksheet["note_templates"]] == [1, 4]


def test_vip_saved_worksheet_and_legacy_plan_share_phases_and_links():
    """Проверяет реальные положения, старый ключ плана и выходы из PDF."""
    profile = {"name": "Вымышленная анкета", "birth_date": date(1990, 6, 14), "birth_time": time(8, 45),
               "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
    product = "vip_all_reports"
    observed = natal_ephemeris(profile, product_code=product, as_of=date(2026, 12, 1))
    snapshot = report_snapshot(observed, profile, product_code=product)
    assert snapshot["finance_worksheet"]["focus"] == "capacity"
    assert "Сатурн" in snapshot["practice_plan"][0]["basis"]
    original = SimpleNamespace(status="ready", pdf_file_path="ready.pdf", product_code=product, chart_data=snapshot)
    current_plan = interactive_practice(original, None, paired=False)
    original.chart_data = {key: value for key, value in snapshot.items() if key != "finance_worksheet"}
    older_plan = interactive_practice(original, None, paired=False)
    assert current_plan.key == older_plan.key and "finance_worksheet" not in original.chart_data
    phases = practice_payload(older_plan, None)["finance_measurements"]["phases"]
    assert [phase["week"] for phase in phases] == [1, 4]
    first = next(sheet for sheet in practice_exercises(older_plan) if sheet.key == "fin1")
    progress = ReportPracticeProgress(
        report_id=1, plan_key=older_plan.key, completed_mask=0, starts_on=date(2026, 12, 1),
        week_results=[{"week": 1, "plan_key": older_plan.key, "revision": "revision",
                       "text": render_exercise_note(first, "", ["40", "55"])}],
    )
    assert practice_payload(older_plan, progress)["finance_repeat"] == {"week": 4, "review_on": "2026-12-28"}
    progress.completed_mask = 1 << 3
    assert practice_payload(older_plan, progress)["finance_repeat"] is None
    followup = next(sheet for sheet in practice_exercises(older_plan) if sheet.key == "fincheck")
    assert followup.week == 4
    repeat = next(sheet for sheet in practice_exercises(older_plan) if sheet.key == "fin4")
    repeat_note = render_exercise_note(repeat, "", ["60", "65"])
    entry = {"week": 4, "plan_key": older_plan.key, "revision": "older", "text": repeat_note}
    control = next(sheet for sheet in practice_exercises(older_plan, {4: entry}) if sheet.key == "fincontrol")
    assert control.week == 4
    progress.week_results = [*progress.week_results, {**entry, "text": render_exercise_note(control, repeat_note, ["60", "58"])}]
    figures = practice_payload(older_plan, progress)["finance_measurements"]
    assert [row["delta"] for row in figures["review"]["control"]["comparison"]] == ["0 мин", "-7 мин", "-7 мин"]
    report = ReportRenderer().render_html(
        bot=None, product_code=product, title="VIP", content_text="Пример разбора",
        profile=profile, chart_data=snapshot, practice_link=PracticeLink("https://example.test/practice", web=True),
    )
    for week in (1, 4):
        assert f'https://example.test/practice?measurements=1#finance-measurement-{week}' in report
    assert "Превышение сократилось с 25 до 5 минут." in report


def test_legacy_finance_can_open_the_worksheet_without_changing_plan():
    """Делает рабочий лист доступным по старому PDF и сохраняет редакцию плана."""
    old_snapshot = {"finance_focus": {"code": "work", "label": FINANCE_FOCUS_LABELS["work"]}}
    report = SimpleNamespace(
        status="ready", pdf_file_path="ready.pdf", product_code="finance_report", chart_data=old_snapshot,
    )
    fallback = interactive_practice(report, None, paired=False)
    report.chart_data = {**old_snapshot, "finance_worksheet": finance_trial_worksheet("work")}
    with_worksheet = interactive_practice(report, None, paired=False)
    assert fallback.key == with_worksheet.key
    assert "finance_worksheet" not in old_snapshot
    assert fallback.finance_worksheet["focus"] == "work"
    assert [sheet.week for sheet in practice_exercises(fallback)] == [1, 3, 3]


def test_finance_experiment_without_time_uses_stable_venus_and_measures_spending():
    """Сопоставляет пробу, план и рабочий лист для двух реально рассчитанных знаков."""
    product = "finance_report"
    samples = ((date(1992, 8, 14), "Дева", "короткий список"),
               (date(1990, 7, 10), "Близнецы", "два подходящих варианта"))
    for birth_date, sign, rule in samples:
        profile = {"name": "Пример", "birth_date": birth_date, "birth_time": None,
                   "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
        astro = natal_ephemeris(profile, product_code=product)
        snapshot = report_snapshot(astro, profile, product_code=product)
        assert snapshot["practice_plan"][0]["basis"].endswith(f"Венера в знаке «{sign}»")
        assert all(rule in step["action"] for step in snapshot["practice_plan"][:2])
        assert "finance_calendar" not in snapshot
        assert snapshot["finance_worksheet"]["focus"] == "spending"
        assert rule in snapshot["finance_worksheet"]["setup"]
        report = SimpleNamespace(status="ready", pdf_file_path="ready.pdf", product_code=product, chart_data=snapshot)
        plan = interactive_practice(report, None, paired=False)
        assert plan.finance_worksheet["focus"] == "spending"
        assert [sheet.week for sheet in practice_exercises(plan)] == [1, 3, 3]
        html = ReportRenderer().render_html(
            bot=None, product_code=product, title="Финансы", content_text="Пример разбора", profile=profile,
            chart_data=snapshot,
        )
        assert rule in html and "Неделя с изменением" in html
        assert "Сохрани первый замер в личном плане" in html

        selected = report_snapshot(astro, profile, product_code=product, finance_focus="work")
        assert selected["finance_worksheet"]["focus"] == "work"
        assert selected["practice_plan"][0]["basis"] == "Выбранная задача · Уточнить условия работы"

    astro["chart"]["positions"].pop("Венера")
    without_venus = report_snapshot(astro, profile, product_code=product)
    assert without_venus["finance_worksheet"]["focus"] == "spending"
    assert "basis" not in without_venus["practice_plan"][0]


@pytest.mark.parametrize(("point", "focus", "first", "comparison"), [
    ("Венера", "spending", "сумма и число покупок", "Разница в сумме и числе покупок"),
    ("Меркурий", "work", "фактическое время работы и число уточнений", "Время и число уточнений"),
    ("Юпитер", "income", "ответили", "Сравни доли"),
    ("Сатурн", "capacity", "сколько минут запланировал", "Отклонение в минутах"),
])
def test_finance_calendar_matches_weekly_tasks_and_paid_worksheet(point, focus, first, comparison):
    """Сверяет все четыре темы, переходы из PDF и прежний стандартный рабочий лист."""
    product = "finance_report"
    profile = {"name": "Пример", "birth_date": date(1990, 6, 14), "birth_time": time(8, 45),
               "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
    observed = natal_ephemeris(profile, product_code=product, as_of=date(2026, 12, 1))
    observed["finance_calendar"]["events"] = [
        {"local_date": "2026-12-02", "transit": "Меркурий", "natal": point, "aspect": "секстиль", "topic": "Проверка", "question": "Что сравнить?"},
    ]
    snapshot = report_snapshot(observed, profile, product_code=product)
    worksheet = snapshot["finance_worksheet"]
    assert worksheet["focus"] == focus and worksheet["measurement_weeks"] == [1, 3]
    assert f"натальной точке {point}" in snapshot["practice_plan"][0]["basis"]
    assert first in snapshot["practice_plan"][0]["result"]
    assert comparison in snapshot["practice_plan"][2]["result"]
    html = ReportRenderer().render_html(
        bot=None, product_code=product, title="Финансы", content_text="Пример разбора", profile=profile,
        chart_data=snapshot, practice_link=PracticeLink("https://example.test/practice", web=True),
    )
    for week in (1, 3):
        assert f'https://example.test/practice?measurements=1#finance-measurement-{week}' in html
    assert worksheet["example"] in html
    legacy = {**snapshot, "finance_worksheet": finance_trial_worksheet(None)}
    legacy["practice_plan"] = practice_plan(product, snapshot=legacy)
    original = SimpleNamespace(status="ready", pdf_file_path="ready.pdf", product_code=product, chart_data=legacy)
    assert interactive_practice(original, None, paired=False).finance_worksheet["focus"] == "standard"


async def test_paid_measurements_merge_existing_note_and_reject_stale_revision(session, seeded_bot):
    """Сверяет владельца, содержимое заметки, редакции и выгрузку результатов."""
    [(report, order)] = await ready_reports(session, seeded_bot, 1)
    worksheet = finance_trial_worksheet("spending")
    worksheet.pop("focus")
    report.chart_data = {
        **report.chart_data, "finance_focus": {"code": "spending"}, "finance_worksheet": worksheet,
        "numerology": report_numerology(date(1992, 8, 14), "Asia/Novosibirsk", report.product_code),
    }
    await session.commit()
    app = create_app()

    async def test_session():
        """Подставляет изолированную сессию в маршруты."""
        yield session

    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}/reports/{report.id}/practice"
    journal_path = f"/miniapp/{seeded_bot.id}/reports/{report.id}/months"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        practice = (await client.get(base, headers=headers)).raise_for_status().json()
        key = practice["plan_key"]
        source = {"plan_key": key, "revision": None, "text": "Сравниваю обеды за две недели."}
        saved = (await client.put(base + "/1/result", headers=headers, json=source)).raise_for_status().json()
        revision = saved["weeks"][0]["entry"]["revision"]
        first = {"plan_key": key, "revision": revision, "values": ["2 800,50", "6"]}
        assert (await client.put(base + "/1/measurements", json=first)).status_code == 401
        assert (await client.put(base + "/1/measurements", headers=other, json=first)).status_code == 404
        assert (await client.put(base + "/2/measurements", headers=headers, json=first)).status_code == 422
        assert (await client.put(base + "/1/measurements", headers=headers,
                                 json={**first, "values": ["2 80", "6"]})).status_code == 422
        one = (await client.put(base + "/1/measurements", headers=headers, json=first)).raise_for_status().json()
        assert source["text"] in one["weeks"][0]["entry"]["text"]
        assert one["finance_measurements"]["comparison"][0] == {
            "label": "Обычные расходы", "first": "2\u202f800,50 ₽", "second": "—", "delta": "—",
        }
        assert one["finance_measurements"]["review"] is None
        assert (await client.put(base + "/3/measurements", headers=headers, json={
            "plan_key": key, "revision": None, "values": ["0", "0"], "control": True,
        })).status_code == 422
        initial = (await client.get(journal_path, headers=headers)).raise_for_status().json()
        assert initial["finance_reference"] is None
        assert (await client.put(base + "/1/measurements", headers=headers,
                                 json={**first, "values": ["2900", "6"]})).status_code == 409
        second = {"plan_key": key, "revision": None, "values": ["2 350,50", "3"]}
        response = (await client.put(base + "/3/measurements", headers=headers, json=second)).raise_for_status()
        assert response.headers["cache-control"] == "private, no-store"
        result = response.json()
        assert [row["delta"] for row in result["finance_measurements"]["comparison"]] == [
            "-450 ₽", "-3", "+316,75 ₽",
        ]
        review = result["finance_measurements"]["review"]
        assert review["week"] == 3 and not review["saved"]
        recap = (await client.get(journal_path, headers=headers)).raise_for_status().json()["finance_reference"]
        assert recap["rows"] == result["finance_measurements"]["comparison"] and recap["revision"] is None
        followup = review["note_template"].replace("Что сделаю дальше —", "Что сделаю дальше — Сравню меню")
        existing = result["weeks"][2]["entry"]
        request = {"plan_key": key, "revision": existing["revision"], "text": f"{existing['text']}\n\n{followup}"}
        updated = (await client.put(base + "/3/result", headers=headers, json=request)).raise_for_status().json()
        assert updated["finance_measurements"]["review"]["fields"][0]["value"] == "Сравню меню"
        first_month, next_month = [month["period"] for month in initial["periods"][:2]]
        (await client.put(f"{journal_path}/{first_month}", headers=headers, json={
            "revision": None, "intention": "Собственный шаг месяца.", "text": "Итог месяца.",
        })).raise_for_status()
        recap = (await client.get(journal_path, headers=headers, params={"period": next_month})).raise_for_status().json()
        assert recap["finance_reference"]["step"] == "Сравню меню"
        assert recap["finance_reference"]["revision"] == updated["weeks"][2]["entry"]["revision"]
        assert recap["periods"][1]["entry"] is None
        assert (await client.get(journal_path, headers=other)).status_code == 404
        archive = (await client.get(journal_path + ".txt", headers=headers)).raise_for_status().text
        assert "Собственный шаг месяца." in archive and "Итог месяца." in archive
        assert "Сравню меню" not in archive and "316,75" not in archive
        text = (await client.get(base + "-results.txt", headers=headers)).raise_for_status().text
        assert all(value in text for value in ("разница -450 ₽", "+316,75 ₽", "Сравню меню", source["text"]))
        revised = result["weeks"][0]["entry"]["revision"]
        cleared = (await client.put(base + "/1/measurements", headers=headers,
                                    json={**first, "revision": revised, "values": ["", ""]})).raise_for_status().json()
        assert cleared["weeks"][0]["entry"]["text"] == source["text"]
        assert cleared["finance_measurements"]["comparison"][0]["delta"] == "—"
        assert cleared["finance_measurements"]["review"]["saved"]
        recap = (await client.get(journal_path, headers=headers)).raise_for_status().json()["finance_reference"]
        assert recap["rows"] == [] and recap["step"] == "Сравню меню"
        calendar_url = base + "-calendar.ics?period=finance-followup"
        followup_url = base + "/3/finance-followup"
        followup_form = {
            "plan_key": key, "revision": cleared["weeks"][2]["entry"]["revision"],
            "values": ["Сравню меню", "До 2 500 ₽", "15 декабря 2026", ""],
        }
        assert (await client.get(calendar_url, headers=headers)).status_code == 404
        assert (await client.put(followup_url, json=followup_form)).status_code == 401
        assert (await client.put(followup_url, headers=other, json=followup_form)).status_code == 404
        assert (await client.put(base + "/4/finance-followup", headers=headers, json=followup_form)).status_code == 422
        scheduled = (await client.put(followup_url, headers=headers, json=followup_form)).raise_for_status().json()
        assert scheduled["finance_measurements"]["review"]["checkin"] == {"day": "2026-12-15", "week": 3}
        assert scheduled["finance_followup_review"]["next_review_on"] == "2026-12-15"
        exported = (await client.get(calendar_url, headers=headers)).raise_for_status()
        assert exported.headers["cache-control"] == "private, no-store"
        assert "DTSTART;VALUE=DATE:20261215" in exported.text and exported.text.count("BEGIN:VEVENT") == 1
        assert "Сравню меню" not in exported.text and "2 500" not in exported.text
        assert (await client.get(calendar_url, headers=other)).status_code == 404
        replay = (await client.put(followup_url, headers=headers, json=followup_form)).raise_for_status().json()
        assert replay["weeks"][2]["entry"]["revision"] == scheduled["weeks"][2]["entry"]["revision"]
        stale = {**followup_form, "values": [*followup_form["values"][:2], "16.12.2026", ""]}
        assert (await client.put(followup_url, headers=headers, json=stale)).status_code == 409
        followup_form["revision"] = scheduled["weeks"][2]["entry"]["revision"]
        followup_form["values"][-1] = "Вышло 2 400 ₽ за неделю."
        finished = (await client.put(followup_url, headers=headers, json=followup_form)).raise_for_status().json()
        assert finished["finance_measurements"]["review"]["completed"]
        assert finished["finance_followup_review"] is None
        assert finished["finance_measurements"]["comparison"] == cleared["finance_measurements"]["comparison"]
        assert (await client.get(calendar_url, headers=headers)).status_code == 404
        recap = (await client.get(journal_path, headers=headers)).raise_for_status().json()["finance_reference"]
        assert recap["outcome"] == followup_form["values"][-1]
        control = {"plan_key": key, "revision": finished["weeks"][2]["entry"]["revision"],
                   "values": ["2 100,25", "3"], "control": True}
        route = base + "/3/measurements"
        assert (await client.put(route, json=control)).status_code == 401
        assert (await client.put(route, headers=other, json=control)).status_code == 404
        assert (await client.put(base + "/1/measurements", headers=headers, json=control)).status_code == 422
        applied = (await client.put(route, headers=headers, json=control)).raise_for_status().json()
        marker = applied["finance_measurements"]["review"]["control"]
        assert [row["delta"] for row in marker["comparison"]] == ["-250,25 ₽", "0", "-83,42 ₽"]
        assert applied["finance_measurements"]["comparison"] == finished["finance_measurements"]["comparison"]
        assert followup_form["values"][-1] in applied["weeks"][2]["entry"]["text"]
        assert (await client.put(route, headers=headers, json={**control, "values": ["0", "0"]})).status_code == 409
        recap = (await client.get(journal_path, headers=headers)).raise_for_status().json()["finance_reference"]
        assert recap["control_rows"] == marker["comparison"]
        history = (await client.get(base + "-results.txt", headers=headers)).raise_for_status().text
        assert "Повторный и контрольный замеры" in history and "-250,25 ₽" in history
        revised = {**control, "revision": marker["revision"], "values": ["", "0"]}
        partial = (await client.put(route, headers=headers, json=revised)).raise_for_status().json()
        comparison = partial["finance_measurements"]["review"]["control"]["comparison"]
        assert comparison[0]["second"] == "—" and comparison[1]["second"] == "0"
        order.status = "refunded"
        await session.commit()
        assert (await client.put(base + "/3/measurements", headers=headers, json=second)).status_code == 404
        assert (await client.get(journal_path, headers=headers)).status_code == 404
