"""Проверяет астрономические данные, исторические часовые пояса и генерацию отчёта."""

from copy import deepcopy
from datetime import UTC, date, datetime, time, timedelta
from math import atan2, degrees, hypot
from types import SimpleNamespace
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

import pytest
from astronomy import Time

from app.config import settings
from app.models.birth_profile import BirthProfile
from app.services.ai.report_generator import ReportGenerator
from app.services.astro import ephemeris
from app.services.astro.chart import MAJOR_ASPECTS
from app.services.astro.ephemeris import (
    DATE_ONLY_MODE, EPHEMERIS_MODE, UNAVAILABLE_MODE, birth_time_utc, compare_birth_times, natal_ephemeris,
    report_chart_data, weekly_transits,
)
from app.services.astro.locations import PlaceSelectionError, find_birth_places, select_birth_place
from app.services.astro.local_birth_time import BirthTimeSelectionError, birth_day_utc, resolve_birth_time
from app.services.astro.numerology import numerology_snapshot
from app.services.astro.positions import body_longitudes
from app.services.astro.relationship import SCENARIOS, compare_birth_charts, pair_practice_evidence
from app.services.astro.sky import sky_snapshot
from app.services.astro.transit_calendar import NATAL_POINTS, _aspect_crossings, _body_longitude
from app.services.astro.transit_practice import transit_practice
from app.services.reports.calendar_export import personal_transits_ical
from app.services.reports.calculation_facts import (
    report_birth_sky, report_calculation_at, report_calculation_facts, report_solar_sky, report_transit_at,
)
from app.services.reports.catalog import _finance_period_example
from app.services.reports.chart_figure import chart_figures, chart_review, relationship_wheel, report_aspect_observations
from app.services.reports.finance_calendar import (
    current_finance_available,
    current_finance_calendar,
    current_finance_calendar_response,
    finance_calendar_payload,
    finance_calendar_response,
)
from app.services.reports.pair_worked_examples import PAIR_WORKED_EXAMPLES, pair_worked_example
from app.services.reports.practice_exercises import pair_conversation_exercise
from app.services.reports.practice_links import PracticeLink
from app.services.reports.renderer import ReportRenderer
from app.services.reports.snapshot import pair_report_snapshot, report_snapshot
from app.services.reports.solar_review import (
    get_solar_months, get_solar_reviews, rebuild_solar_planner_snapshot,
    solar_month_planner, solar_quarter_overview, solar_review_schedule,
)
from app.services.reports.transit_details import transit_details
from app.services.reports.trial import build_report_trial


def test_sky_and_natal_longitudes_agree_with_jpl_horizons():
    """Проверяет долготы в «Небе» и натальной карте по независимому снимку JPL."""
    # JPL Horizons API (https://ssd-api.jpl.nasa.gov/doc/horizons.html):
    # observer ephemeris at Earth's center (500@399), quantity 31, values in degrees.
    reference = {
        "Солнце": (141.6460275, 251.8333149), "Луна": (329.9512980, 194.9823514),
        "Меркурий": (126.0360999, 236.4617075), "Венера": (158.5229811, 209.7835535),
        "Марс": (72.2339406, 153.0206701), "Юпитер": (167.7643004, 146.8911889),
        "Сатурн": (314.6307785, 7.9756225), "Уран": (284.6664642, 63.3385522),
        "Нептун": (286.6823429, 1.6358891), "Плутон": (230.2065009, 303.6218229),
    }
    birth_utc = datetime(1992, 8, 14, 4, 45, tzinfo=UTC)
    sky_utc = datetime(2026, 12, 4, tzinfo=UTC)
    natal = natal_ephemeris({
        "birth_date": "1992-08-14", "birth_time": "08:45", "birth_city": "Москва",
        "timezone": "Europe/Moscow",
    })
    assert datetime.fromisoformat(natal["input"]["birth_utc"]) == birth_utc
    positions = natal["chart"]["positions"]
    sky = sky_snapshot(sky_utc)
    assert sky.calculated_at == sky_utc
    current = {point.name: point.longitude for point in sky.positions}
    assert positions.keys() == current.keys() == reference.keys()
    for name, (historic_longitude, current_longitude) in reference.items():
        assert positions[name]["longitude"] == pytest.approx(historic_longitude, abs=1 / 60), name
        assert current[name] == pytest.approx(current_longitude, abs=1 / 60), name


def test_report_birth_sky_preserves_historical_offset_and_hides_unknown_time(seeded_bot):
    """Проверяет самостоятельные ссылки карт, старые снимки и отсутствие выдуманного времени."""
    seeded_bot.telegram_username = "fixture_astro_bot"
    first = {"birth_date": "2014-10-26", "birth_time": "01:30", "birth_city": "Москва",
             "birth_utc_offset_seconds": 4 * 3600}
    second = {**first, "birth_utc_offset_seconds": 3 * 3600}
    primary = report_chart_data(natal_ephemeris(first, include_birth_time_comparison=True))
    pair = {**primary, **compare_birth_charts(primary, second)}
    assert report_birth_sky(pair) == {
        "natal": "view=sky&on=2014-10-25&at=21%3A30",
        "partner": "view=sky&on=2014-10-25&at=22%3A30",
    }
    old = deepcopy(pair)
    old["natal"].pop("birth_utc")
    old["partner"].pop("birth_utc")
    assert report_birth_sky(old) == {"natal": report_birth_sky(pair)["natal"]}
    unknown = {**second, "birth_time": None, "birth_utc_offset_seconds": None}
    mixed = {**primary, **compare_birth_charts(primary, unknown)}
    assert report_birth_sky(mixed) == report_birth_sky(old)
    assert report_birth_sky(report_chart_data(natal_ephemeris(unknown))) == {}
    html = ReportRenderer().render_html(bot=seeded_bot, product_code="relationship_report", title="Отношения",
                                       profile=first, content_text="## Разговор", chart_data=pair)
    assert html.count(">Небо в минуту рождения</a>") == 2
    for clock in ("2130", "2230"):
        assert f'https://t.me/fixture_astro_bot?start=sky_20141025_{clock}"' in html


@pytest.mark.parametrize("product_code", ("finance_report", "vip_all_reports"))
async def test_current_finance_uses_saved_chart_and_local_today_without_changing_the_report(product_code, monkeypatch):
    """Проверяет текущий горизонт по сохранённой карте и доступные варианты анкет."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    profile = {"birth_date": "2000-01-01", "birth_time": "12:00",
               "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
    saved = report_chart_data(natal_ephemeris(profile, product_code="finance_report", as_of=date(2026, 11, 3)))
    report = SimpleNamespace(product_code=product_code, chart_data=saved)
    before = deepcopy(saved)
    start = datetime(2026, 12, 2, 17, 30, tzinfo=UTC)
    current = await current_finance_calendar(report, now=start)
    assert current["start_date"] == "2026-12-03" and current["end_date"] == "2027-01-01"
    assert current["timezone"] == "Asia/Novosibirsk"
    assert [(event["day"], event["topic"]) for event in current["events"]] == [
        ("2026-12-06", "Рабочие договорённости"),
        ("2026-12-18", "Нагрузка"),
        ("2026-12-27", "Рабочие договорённости"),
    ]
    assert all("week" not in row and "note_template" not in row for row in current["events"])
    assert all(row["transit_details"]["longitude_note"] for row in current["events"])
    first, _, repeat = current["events"]
    assert repeat["repeat_of"] == first["day"] and "Письменное уточнение".lower() in repeat["question"].lower()
    assert repeat["question"] != first["question"] and repeat["measure"] != first["measure"]
    assert report.chart_data == before

    report.chart_data = {**saved, "mode": DATE_ONLY_MODE}
    assert not current_finance_available(report) and await current_finance_calendar(report, now=start) is None
    report.chart_data = {**saved, "natal": {"positions": {}}}
    assert not current_finance_available(report)
    report.chart_data = {**saved, "finance_calendar": {"timezone": "invalid"}}
    assert not current_finance_available(report)
    report.chart_data = {**saved, "finance_calendar": None, "calculation_reference": {"timezone": "Asia/Novosibirsk"}}
    assert await current_finance_calendar(report, now=start) == current
    monkeypatch.setattr("app.services.reports.finance_calendar.build_finance_calendar", lambda *a, **k: {
        "start_date": "2026-12-03", "end_date": "2027-01-01", "timezone": k["zone"], "events": [],
    })
    assert (await current_finance_calendar(report, now=start))["events"] == []
    assert await current_finance_calendar_response(report, start_on=start.date(), link=None) is None


async def test_finance_calendar_export_keeps_uids_between_windows_and_published_report(monkeypatch):
    """Сверяет показанные упражнения, точную дату файла и повторяемость идентификаторов."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    profile = {"birth_date": "2000-01-01", "birth_time": "12:00",
               "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
    published_on = date(2026, 11, 3)
    snapshot = report_chart_data(natal_ephemeris(profile, product_code="finance_report", as_of=published_on))
    report = SimpleNamespace(product_code="finance_report", chart_data=snapshot, id=3, bot_id=1,
                             created_at=datetime(2026, 11, 3, tzinfo=UTC))
    link = PracticeLink("https://shop.example/shop/1/orders/3/practice", web=True)

    def ids(file):
        """Сопоставляет тему и день со стабильным UID после разворачивания строк."""
        text = file.body.decode().replace("\r\n ", "")
        entries = [dict(line.split(":", 1) for line in block.splitlines() if ":" in line)
                   for block in text.split("BEGIN:VEVENT")[1:]]
        return {(item["DTSTART;VALUE=DATE"], item["SUMMARY"]): item["UID"] for item in entries}

    original = finance_calendar_response(report, finance_calendar_payload(report), link=link)
    original_dates = await current_finance_calendar_response(report, start_on=published_on, link=link)
    assert ids(original_dates) == ids(original)
    assert b"finance_day=" in original_dates.body and b"finance_from=" not in original_dates.body

    today = date(2026, 12, 3)
    first = await current_finance_calendar_response(report, start_on=today, link=link)
    second = await current_finance_calendar_response(report, start_on=today + timedelta(days=1), link=link)
    repeated = await current_finance_calendar_response(report, start_on=today, link=link)
    assert repeated.body == first.body
    unfolded = first.body.decode().replace("\r\n ", "")
    assert "?finance_current=1&finance_from=2026-12-03&finance_day=2026-12-06#finance-current-2026-12-06" in unfolded
    latest = (ids(first), ids(second))
    overlapping = latest[0].keys() & latest[1].keys()
    assert overlapping and all(latest[0][event] == latest[1][event] for event in overlapping)
    assert await current_finance_calendar_response(report, start_on=date(2101, 1, 1), link=link) is None


async def test_repeat_finance_uses_published_wording_and_preserves_calendar_identity(monkeypatch):
    """В новом периоде сохраняет ранее опубликованное упражнение даже при смене формулировки."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    profile = {"birth_date": "2000-01-01", "birth_time": "12:00",
               "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
    start = date(2026, 12, 3)
    snapshot = report_chart_data(natal_ephemeris(profile, product_code="finance_report", as_of=start))
    report = SimpleNamespace(product_code="finance_report", chart_data=snapshot, id=3, bot_id=1,
                             created_at=datetime(2026, 12, 3, tzinfo=UTC))
    stored = snapshot["finance_calendar"]["events"]
    assert stored[-1]["repeat_of"] == stored[0]["local_date"]
    repeat_period = finance_calendar_payload(report)
    assert repeat_period["events"][-1]["repeat_of"] == stored[0]["local_date"]
    assert "Предыдущая сверка · 06.12.2026" in repeat_period["events"][-1]["note_template"]
    stored[-1].pop("repeat_of")
    stored[-1].update(question=stored[0]["question"], measure=stored[0]["measure"])
    before = deepcopy(snapshot)
    published = finance_calendar_payload(report)
    current = await current_finance_calendar(report, start_on=start)
    assert all(event["published"] for event in current["events"])
    assert "repeat_of" not in current["events"][-1]
    assert current["events"][-1]["question"] == published["events"][-1]["question"]
    assert current["events"][-1]["transit_details"] == published["events"][-1]["transit_details"]
    assert report.chart_data == before
    link = PracticeLink("https://shop.example/shop/1/orders/3/practice", web=True)
    original = finance_calendar_response(report, published, link=link)
    regenerated = await current_finance_calendar_response(report, start_on=start, link=link)
    assert regenerated.body.replace(b"Current Finance Dates", b"Finance Review Dates") == original.body


async def test_report_calculation_date_follows_local_midnight_and_survives_pdf_restore(session, seeded_bot, monkeypatch):
    """Сверяет общий момент для карты, финансового календаря, нумерологии и обложки."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    profile = {"name": "Анна", "birth_date": date(1992, 8, 14), "birth_time": time(8, 45),
               "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
    instant = datetime(2028, 2, 29, 17, 30, tzinfo=UTC)
    response = await ReportGenerator(session).generate(
        bot_id=seeded_bot.id, product_code="finance_report", language="ru", profile=profile, reference_at=instant,
    )
    stored = response.chart_data
    assert report_calculation_at(stored) == instant
    assert stored["calculation_reference"] == {"at": "2028-03-01T00:30:00+07:00", "timezone": "Asia/Novosibirsk"}
    assert stored["finance_calendar"]["start_date"] == "2028-03-01"
    assert stored["finance_calendar"]["end_date"] == "2028-03-30"
    assert stored["numerology"]["months"][0]["period"] == "2028-03"
    facts = dict(report_calculation_facts(stored))
    assert facts["Дата расчёта"] == "01.03.2028 · Asia/Novosibirsk"
    assert facts["Финансовый календарь"] == "01.03.2028 — 30.03.2028 · Asia/Novosibirsk"
    assert "Astronomy Engine" in facts["Источник положений"]

    partner = {**profile, "name": "Михаил", "birth_date": date(1991, 5, 23),
               "birth_city": "Амстердам", "timezone": "Europe/Amsterdam"}
    paired = pair_report_snapshot(stored, profile, partner)
    assert paired["pair_numerology"]["months"][0]["period"] == "2028-03"
    arguments = dict(bot=seeded_bot, product_code="finance_report", title="Финансы", content_text=response.text,
                     profile=profile, chart_data=stored)
    renderer = ReportRenderer()
    original = renderer.render_html(**arguments)
    restored = renderer.render_html(**arguments, generated_at=instant + timedelta(days=3))
    assert original == restored and "01.03.2028 · Asia/Novosibirsk" in restored
    assert 'class="meta-label">Дата отчёта</div><div class="meta-value">01.03.2028</div>' in restored
    assert report_calculation_at({"calculation_reference": {"at": "2028-03-01"}}) is None


def test_report_transit_moment_normalizes_timezone_and_ignores_missing_offset():
    """Открывает небо по той же минуте UTC, которая подписана в отчёте."""
    stored = {"transit_reference": "2028-03-01T00:30:00+07:00"}
    assert report_transit_at(stored) == datetime(2028, 2, 29, 17, 30, tzinfo=UTC)
    for reference in (None, "2028-03-01", "2028-03-01T00:30:00", "invalid"):
        assert report_transit_at({"transit_reference": reference}) is None
    assert report_transit_at({}) is None


def test_transit_practices_offer_distinct_actions_and_observations_for_all_aspects():
    """Ловит пропуски и одинаковые подсказки для разных точек и углов."""
    practices = [
        transit_practice(natal, degrees)
        for natal in NATAL_POINTS for _, degrees, _ in MAJOR_ASPECTS
    ]
    assert len({practice["action"] for practice in practices}) == 25
    assert len({practice["evidence"] for practice in practices}) == 25
    assert "Сколько уточнений" in transit_practice("Меркурий", 90)["evidence"]
    assert "предложи по одному варианту" in transit_practice("Венера", 180)["action"]


def test_weekly_transits_use_local_week_and_exact_natal_aspects():
    """Пересчитывает показанные углы и проверяет начало недели по местной дате."""
    profile = {"birth_date": "1992-07-10", "birth_time": "08:45",
               "birth_city": "Старая Ладога", "timezone": "Europe/Moscow"}
    now = datetime(2026, 11, 30, 22, tzinfo=UTC)
    snapshot = weekly_transits(profile, now=now)
    natal = natal_ephemeris(profile)["chart"]["positions"]
    assert snapshot["mode"] == EPHEMERIS_MODE and snapshot["timezone"] == "Europe/Moscow"
    assert (snapshot["start_date"], snapshot["end_date"]) == ("2026-12-01", "2026-12-07")
    events = snapshot["events"]
    assert 1 <= len(events) <= 4
    local_days = [event["local_time"][:10] for event in events]
    assert local_days == sorted(set(local_days))
    for event in events:
        instant = datetime.fromisoformat(event["local_time"])
        assert instant.utcoffset() == timedelta(hours=3)
        assert "2026-12-01" <= instant.date().isoformat() <= "2026-12-07"
        longitude = body_longitudes(Time.Parse(instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")))
        separation = abs((longitude[event["transit"]] - natal[event["natal"]]["longitude"] + 180) % 360 - 180)
        assert separation == pytest.approx(event["degrees"], abs=.003)
        assert event["question"].endswith("?")
        assert event["practice"] == transit_practice(event["natal"], event["degrees"])

    following = weekly_transits({**profile, "birth_date": "1992-07-11"}, now=now, week_offset=1)
    assert (following["start_date"], following["end_date"]) == ("2026-12-08", "2026-12-14")
    assert following["events"]
    assert all("2026-12-08" <= event["local_time"][:10] <= "2026-12-14" for event in following["events"])

    for offset in (2, 3):
        snapshot = weekly_transits(profile, now=now, week_offset=offset)
        start = date(2026, 12, 1) + timedelta(weeks=offset)
        end = start + timedelta(days=6)
        assert (snapshot["start_date"], snapshot["end_date"]) == (start.isoformat(), end.isoformat())
        assert snapshot["events"]
        for event in snapshot["events"]:
            instant = datetime.fromisoformat(event["local_time"])
            assert start <= instant.date() <= end
            longitude = body_longitudes(Time.Parse(instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")))
            separation = abs((longitude[event["transit"]] - natal[event["natal"]]["longitude"] + 180) % 360 - 180)
            assert separation == pytest.approx(event["degrees"], abs=.003)

    date_only = weekly_transits({**profile, "birth_time": None}, now=now, week_offset=1)
    assert date_only["mode"] == DATE_ONLY_MODE and "events" not in date_only
    assert {"name": "Солнце", "sign": "Рак"} in date_only["stable_signs"]
    assert all(set(sign) == {"name", "sign"} for sign in date_only["stable_signs"])


def test_live_transit_uses_the_same_minute_as_the_public_sky_link():
    """Сверяет угол и ссылку на небо с одной минутой в местном времени и UTC."""
    profile = {"birth_date": "1992-08-14", "birth_time": "08:45", "birth_city": "Новосибирск",
               "timezone": "Asia/Novosibirsk"}
    now = datetime(2026, 12, 1, 18, 0, 47, tzinfo=UTC)
    current = weekly_transits(profile, now=now)["current_sky"]
    assert current["local_time"] == "2026-12-02T01:00+07:00"
    assert parse_qs(current["sky_query"]) == {"view": ["sky"], "on": ["2026-12-01"], "at": ["18:00"]}
    assert current["threshold_degrees"] == 1
    assert current["aspect"] == {
        "transit": "Венера", "natal": "Луна", "aspect": "трин", "degrees": 120,
        "separation": 119.55, "deviation": .45,
    }
    assert current["practice"] == transit_practice("Луна", 120)
    assert current["utc_minute"] == "2026-12-01T18:00Z"
    transit = body_longitudes(Time.Parse("2026-12-01T18:00:00Z"))["Венера"]
    natal = natal_ephemeris(profile)["chart"]["positions"]["Луна"]["longitude"]
    angle = abs((transit - natal + 180) % 360 - 180)
    assert current["aspect"]["separation"] == round(angle, 2)
    quiet = weekly_transits(profile, now=now + timedelta(days=1))["current_sky"]
    assert quiet["aspect"] is None and quiet["practice"] is None
    assert "current_sky" not in weekly_transits(profile, now=now, week_offset=1)
    assert "current_sky" not in weekly_transits(profile, now=now, start_on=date(2026, 12, 1))
    assert "current_sky" not in weekly_transits({**profile, "birth_time": None}, now=now)


def test_personal_overviews_preserve_weeks_and_calculate_exact_long_transits():
    """Сверяет обзор со всеми неделями и заново проверяет углы медленных планет."""
    profile = {"birth_date": "1994-04-27", "birth_time": "08:45",
               "birth_city": "Берлин", "timezone": "Europe/Berlin"}
    now = datetime(2026, 10, 24, 22, 30, tzinfo=UTC)
    monthly = weekly_transits(profile, now=now, weeks=4)
    assert (monthly["start_date"], monthly["end_date"]) == ("2026-10-25", "2026-11-21")
    assert len(monthly["periods"]) == 4
    for offset, group in enumerate(monthly["periods"]):
        week = weekly_transits(profile, now=now, week_offset=offset)
        assert group == {key: week[key] for key in ("start_date", "end_date", "events")}

    quarterly = weekly_transits(profile, now=now, weeks=12)
    natal_ephemeris(profile, product_code="solar_year_report", as_of=now.date())
    after_solar = _body_longitude.cache_info()
    assert weekly_transits(profile, now=now, weeks=12) == quarterly
    repeated = _body_longitude.cache_info()
    assert repeated.misses == after_solar.misses
    assert repeated.hits > after_solar.hits
    assert (quarterly["start_date"], quarterly["end_date"]) == ("2026-10-25", "2027-01-16")
    assert len(quarterly["periods"]) == 3
    natal = natal_ephemeris(profile)["chart"]["positions"]
    found = []
    for index, group in enumerate(quarterly["periods"]):
        start = date(2026, 10, 25) + timedelta(days=index * 28)
        assert group["start_date"] == start.isoformat()
        assert group["end_date"] == (start + timedelta(days=27)).isoformat()
        days = [event["local_time"][:10] for event in group["events"]]
        assert days == sorted(set(days)) and len(days) <= 4
        assert all(group["start_date"] <= day <= group["end_date"] for day in days)
        for event in group["events"]:
            assert event["transit"] in {"Юпитер", "Сатурн", "Уран", "Нептун", "Плутон"}
            instant = datetime.fromisoformat(event["local_time"])
            assert instant.utcoffset() == instant.astimezone(ZoneInfo("Europe/Berlin")).utcoffset()
            longitude = body_longitudes(Time.Parse(instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")))
            separation = abs((longitude[event["transit"]] - natal[event["natal"]]["longitude"] + 180) % 360 - 180)
            assert separation == pytest.approx(event["degrees"], abs=.003)
            assert event["question"].endswith("?")
            assert event["practice"] == transit_practice(event["natal"], event["degrees"])
            found.append(event)
    assert len(found) >= 1

    another_profile = {**profile, "birth_date": "1992-07-10"}
    other = weekly_transits(another_profile, now=now, weeks=12)
    assert quarterly["periods"] != other["periods"]
    assert not any(group["events"] for group in other["periods"])
    other_natal = natal_ephemeris(another_profile)["chart"]["positions"]
    approach_groups = [group for group in other["periods"] if "closest" in group]
    assert approach_groups
    assert personal_transits_ical(other, bot_id=1, profile_id=1, created_at=now) is None
    for group in approach_groups:
        closest = group["closest"]
        assert group["start_date"] <= closest["local_time"][:10] <= group["end_date"]
        assert 0 < closest["deviation"] <= 2
        assert closest["practice"] == transit_practice(closest["natal"], closest["degrees"])
        moment = datetime.fromisoformat(closest["local_time"]).astimezone(UTC)
        longitude = body_longitudes(Time.Parse(moment.strftime("%Y-%m-%dT%H:%M:%SZ")))[closest["transit"]]
        natal_longitude = other_natal[closest["natal"]]["longitude"]
        separation = abs((longitude - natal_longitude + 180) % 360 - 180)
        assert abs(separation - closest["degrees"]) == pytest.approx(closest["deviation"], abs=.007)


def test_selected_finance_task_selects_own_plan_and_preserves_calculated_data():
    """Сверяет три задачи по одной анкете и отделяет их от расчёта карты."""
    profile = {"birth_date": "1992-07-10", "birth_time": "08:45",
               "birth_city": "Старая Ладога", "timezone": "Europe/Moscow"}
    astro = natal_ephemeris(profile, product_code="finance_report", as_of=date(2026, 12, 1))
    standard = report_snapshot(astro, profile, product_code="finance_report")
    assert "finance_focus" not in standard and "Календарь" in standard["practice_plan"][0]["basis"]
    practiced = []
    for focus in ("spending", "income", "work"):
        selected = report_snapshot(astro, profile, product_code="finance_report", finance_focus=focus)
        assert selected["finance_focus"]["code"] == focus
        assert selected["natal"] == standard["natal"] and selected["finance_calendar"] == standard["finance_calendar"]
        plan = selected["practice_plan"]
        assert len(plan) == 4 and selected["finance_focus"]["label"] in plan[0]["basis"]
        assert selected["finance_worksheet"]["focus"] == focus
        assert plan[0]["basis"].startswith("Выбранная задача")
        if focus != standard["finance_worksheet"]["focus"]:
            assert all(new["action"] != old["action"] for new, old in zip(plan, standard["practice_plan"], strict=True))
        practiced.append(plan)
    assert all(len({step["action"] for step in week}) == 3 for week in zip(*practiced, strict=True))


def test_selected_finance_trial_skips_the_calendar_used_for_standard_and_paid_reports(monkeypatch):
    """Считает календарь только там, где он влияет на упражнение или полный PDF."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    profile = BirthProfile(name="Анна", birth_date=date(1992, 8, 14), birth_time=time(8, 45),
                           birth_city="Новосибирск", timezone="Asia/Novosibirsk")
    build = ephemeris.build_finance_calendar
    requests = []

    def tracked_calendar(chart, *, day, zone):
        """Отмечает вызов календаря с настоящими данными расчёта."""
        requests.append(day)
        return build(chart, day=day, zone=zone)

    monkeypatch.setattr(ephemeris, "build_finance_calendar", tracked_calendar)
    for focus, title in (("spending", "Расходы за неделю"), ("income", "Одна идея и один клиент"),
                         ("work", "Одна рабочая договорённость")):
        trial = build_report_trial("finance_report", profile, finance_focus=focus)
        assert trial.step["title"] == title and trial.worksheet.measurement_focus == focus
        assert trial.calculation.transit is None
    assert requests == []
    build_report_trial("finance_report", profile)
    assert len(requests) == 1
    full = natal_ephemeris(
        ephemeris.birth_profile_context(profile), product_code="finance_report", as_of=date(2026, 12, 3),
    )
    assert full["finance_calendar"]["start_date"] == "2026-12-03" and len(requests) == 2


def test_finance_methodology_example_compares_adjacent_periods_over_new_year():
    """Проверяет границы соседних периодов, первую дату каждого и общую координату карты рождения."""
    example = _finance_period_example(date(2026, 12, 4))
    assert "04.12.2026 — 02.01.2027, первая дата 10.12.2026 · «Расходы»" in example
    assert "03.01.2027 — 01.02.2027, первая дата 07.01.2027 · «Нагрузка»" in example
    assert "Долгота Солнца при рождении в обоих расчётах 283,94°" in example


def test_finance_calendar_contains_personal_aspects_within_thirty_local_days():
    """Пересчитывает углы на выбранные даты и проверяет границы календаря."""
    profile = {"birth_date": "1992-07-10", "birth_time": "08:45",
               "birth_city": "Старая Ладога", "timezone": "Europe/Moscow"}
    day = date(2026, 11, 30)
    astro = natal_ephemeris(profile, product_code="finance_report", as_of=day)
    calendar = astro["finance_calendar"]
    assert calendar["start_date"] == "2026-11-30"
    assert calendar["end_date"] == "2026-12-29"
    assert calendar["timezone"] == "Europe/Moscow"
    assert [event["local_date"] for event in calendar["events"]] == [
        "2026-12-03", "2026-12-13", "2026-12-15", "2026-12-25",
    ]
    assert len({event["topic"] for event in calendar["events"]}) == 4
    for event in calendar["events"]:
        assert event["measure"].endswith(".")
        instant = datetime.fromisoformat(event["local_time"])
        assert instant.date().isoformat() == event["local_date"]
        assert instant.utcoffset() == timedelta(hours=3)
        ut = instant.astimezone(UTC).isoformat().replace("+00:00", "Z")
        transit = body_longitudes(Time.Parse(ut))[event["transit"]]
        natal = astro["chart"]["positions"][event["natal"]]["longitude"]
        separation = abs((transit - natal + 180) % 360 - 180)
        assert separation == pytest.approx(event["degrees"], abs=0.002)
        assert event["longitudes"] == pytest.approx({"transit": transit, "natal": natal}, abs=.00003)
        birth_at = datetime.fromisoformat(astro["input"]["birth_utc"])
        published = transit_details(event, birth_at=birth_at)
        utc = instant.astimezone(UTC)
        assert published["clock"] == instant.strftime("%H:%M") and published["offset"] == "UTC+03:00"
        assert parse_qs(published["sky_query"]) == {
            "view": ["sky"], "on": [utc.date().isoformat()], "at": [utc.strftime("%H:%M")],
        }
        assert "longitude_note" in published
        assert parse_qs(published["comparison_query"]) == {
            "view": ["sky"], "on": ["1992-07-10"], "at": ["04:45"],
            "compare_on": [utc.date().isoformat()], "compare_at": [utc.strftime("%H:%M")],
            "compare_natal": [event["natal"]], "compare_transit": [event["transit"]],
        }
        assert "comparison_query" not in transit_details(event)
        assert "comparison_query" not in transit_details({**event, "longitudes": None}, birth_at=birth_at)
        assert "longitude_note" not in transit_details({**event, "longitudes": None})
        assert "longitude_note" not in transit_details({**event, "longitudes": {"transit": 0, "natal": -1}})
        assert transit_details({**event, "local_time": None}) is None
        assert transit_details({**event, "local_date": "2026-11-30"}) is None


def test_natal_coordinates_match_jpl_horizons():
    """Сверяет геоцентрические долготы на эпоху J2000 с контрольными значениями JPL."""
    profile = {"birth_date": "2000-01-01", "birth_time": "13:00", "birth_city": "Амстердам"}
    context = natal_ephemeris(profile)
    assert context["calculation_mode"] == EPHEMERIS_MODE
    assert context["input"]["birth_utc"] == "2000-01-01T12:00:00+00:00"
    chart = context["chart"]
    assert chart["sun_sign"] == "Козерог" and chart["moon_sign"] == "Скорпион"
    assert len(chart["positions"]) == 10
    # Horizons observer quantity 31, center 500@399, 2000-Jan-01 12:00 UT.
    for label, ref in {"Солнце": 280.3689092, "Луна": 223.3237860, "Марс": 327.9632921}.items():
        assert chart["positions"][label]["longitude"] == pytest.approx(ref, abs=.01)
    assert chart["ascendant"] == "Телец"
    assert chart["ascendant_position"]["longitude"] == pytest.approx(35.666352, abs=.001)
    assert len(chart["houses"]) == 12 and chart["houses"][0]["longitude"] == 30
    assert chart["positions"]["Солнце"]["house"] == 9
    assert all(item["orb"] <= 6 for item in chart["aspects"])


@pytest.mark.parametrize(("moment", "reference"), [
    ("2026-12-01T12:00:00Z", (249.2984245, 162.3383922, 152.1188404, 146.8078893, 8.0131032)),
    ("2027-06-01T12:00:00Z", (70.7903331, 26.8619598, 157.3816454, 140.4803133, 24.0947255)),
])
def test_sky_longitudes_match_jpl_horizons_on_selected_dates(moment, reference):
    """Проверяет расчёт на две даты по JPL Horizons, центр 500@399, величина 31, время UTC."""
    longitudes = body_longitudes(Time.Parse(moment))
    bodies = ("Солнце", "Луна", "Марс", "Юпитер", "Сатурн")
    assert tuple(longitudes[body] for body in bodies) == pytest.approx(reference, abs=0.01)


def test_solar_return_and_daily_transits_use_actual_reference_date():
    """Проверяет возврат Солнца к натальной долготе и фиксированную дату транзитов."""
    profile = {"birth_date": "2000-01-01", "birth_time": "13:00", "birth_city": "Амстердам"}
    context = natal_ephemeris(profile, product_code="solar_year_report", as_of=date(2025, 12, 20))
    solar = context["solar_return"]
    assert solar["year"] == 2026
    assert solar["utc"] == "2025-12-31T19:17:25+00:00"
    assert solar["chart"]["positions"]["Солнце"]["longitude"] == pytest.approx(
        context["chart"]["positions"]["Солнце"]["longitude"], abs=.0001,
    )
    assert context["transits"]["date"] == "2025-12-20"
    assert context["transits"]["aspects"] and all(a["orb"] <= 2 for a in context["transits"]["aspects"])
    calendar = context["transit_calendar"]
    quarters = calendar["quarters"]
    assert calendar["timezone"] == "Europe/Amsterdam"
    assert [quarter["number"] for quarter in quarters] == [1, 2, 3, 4]
    assert quarters[0]["start_date"] == "2025-12-31" and quarters[3]["end_date"] == "2027-01-01"
    for quarter in quarters:
        days = [event["local_date"] for event in quarter["events"]]
        assert days == sorted(days) and len(days) <= 3
        assert all(quarter["start_date"] <= day <= quarter["end_date"] for day in days)
    saturn_square = {
        "local_date": "2026-05-12", "transit": "Сатурн", "natal": "Солнце",
        "type": "квадрат", "target_degrees": 90, "local_time": "2026-05-12T08:15+02:00",
    }
    spring = next(event for event in quarters[1]["events"] if event["local_date"] == saturn_square["local_date"])
    assert {key: spring[key] for key in saturn_square} == saturn_square
    assert spring["longitudes"]["natal"] == context["chart"]["positions"]["Солнце"]["longitude"]
    assert "longitude_note" in transit_details(spring)
    assert "longitude_note" not in transit_details(saturn_square)
    assert parse_qs(transit_details(saturn_square)["sky_query"]) == {
        "view": ["sky"], "on": ["2026-05-12"], "at": ["06:15"],
    }
    autumn = next(event for event in quarters[3]["events"] if event["local_date"] == "2026-10-16")
    assert {key: autumn[key] for key in saturn_square} == {
        **saturn_square, "local_date": "2026-10-16", "local_time": "2026-10-16T13:59+02:00",
    }
    assert autumn["longitudes"]["transit"] == pytest.approx(spring["longitudes"]["transit"], abs=.002)


def test_transit_search_keeps_both_crossings_near_a_retrograde_station():
    """Разворот около 0° даёт две даты даже между суточными отсчётами."""
    def longitude(ut: float) -> float:
        """Моделирует разворот с двойным пересечением начального меридиана."""
        return (.04 - (ut - 2.3) ** 2) % 360

    crossings = _aspect_crossings(longitude, {"Солнце": 0}, start=0, end=5)
    assert [item[0] for item in crossings] == pytest.approx([2.1, 2.5], abs=.001)
    assert all(item[1:] == ("Солнце", "соединение", 0) for item in crossings)


def test_geonames_places_need_disambiguation_and_support_qualified_names():
    """Различает одноимённые города по стране, региону и выбранному идентификатору."""
    assert {row.geonames_id for row in find_birth_places("Киров")} >= {548408, 548410, 1221297}
    regional = select_birth_place("Киров, Кировская область")
    assert regional.timezone == "Europe/Kirov"
    assert select_birth_place("Киров", regional.geonames_id) == regional
    with pytest.raises(PlaceSelectionError) as error:
        select_birth_place("Киров")
    assert any("Калужская область" in city.label for city in error.value.choices)
    with pytest.raises(PlaceSelectionError):
        select_birth_place("Париж, США")
    assert select_birth_place("Париж, штат Техас, США").geonames_id == 4717560
    with pytest.raises(PlaceSelectionError):
        select_birth_place("Киров", select_birth_place("Москва").geonames_id)


def test_small_settlements_and_identical_regional_names():
    """Находит сёла и сохраняет географический выбор для совпадающих названий."""
    ladoga = select_birth_place("с. Старая Ладога, Ленинградская обл.")
    assert ladoga.geonames_id == 489158 and ladoga.timezone == "Europe/Moscow"
    assert ladoga.label == "Старая Ладога, Ленинградская область, Россия"
    kochki = select_birth_place("село Кочки; НСО")
    assert kochki.geonames_id == 1503061 and kochki.timezone == "Asia/Novosibirsk"
    assert select_birth_place("Усть–Кокса, Республика Алтай").geonames_id == 1488167
    with pytest.raises(PlaceSelectionError) as overlap:
        select_birth_place("Бор, Красноярский край")
    choices = overlap.value.choices
    assert {place.geonames_id for place in choices} == {6924525, 1509008}
    assert len({place.telegram_label for place in choices}) == 2
    assert all(select_birth_place(place.label) == place for place in choices)


def test_historical_novosibirsk_offset_adjusts_legacy_profile():
    """Использует историческое смещение города при старом запасном значении UTC."""
    profile = {"birth_date": "1992-08-14", "birth_time": "08:45", "birth_city": "Новосибирск", "timezone": "UTC"}
    instant, zone = birth_time_utc(profile)
    assert instant == datetime(1992, 8, 14, 0, 45, tzinfo=UTC)
    assert zone == "Asia/Novosibirsk"


def test_date_only_chart_omits_precision_and_unstable_signs():
    """Сохраняет только устойчивые знаки, без подстановки вымышленного времени."""
    profile = {"birth_date": "2000-06-21", "birth_city": "Амстердам", "birth_time": None}
    result = natal_ephemeris(profile, product_code="solar_year_report")
    assert result["calculation_mode"] == DATE_ONLY_MODE
    assert "ascendant" not in result["chart"] and "solar_return" not in result
    assert "Солнце" in result["chart"]["signs_uncertain"]
    assert result["chart"]["positions"] and all(
        "longitude" not in item for item in result["chart"]["positions"].values()
    )
    saved = report_chart_data(result)
    facts = dict(report_calculation_facts(saved))
    assert facts["Карта рождения"].startswith("По местной дате рождения.")
    assert "Время нужно уточнить для следующих положений: Солнце" in facts["Карта рождения"]
    assert "дома" not in facts["Карта рождения"] and "Момент соляра" not in facts
    assert "birth_utc" not in saved and "input" not in saved
    review, = chart_review(saved)
    assert review["wheel"] is None and not review["aspects"]
    assert "moon_transition" not in review
    assert {row["name"] for row in review["rows"]} == set(saved["natal"]["positions"])
    assert all(row["longitude"] is None and row["house"] is None and row["question"] for row in review["rows"])


def test_date_only_moon_transition_uses_historical_local_clock_and_survives_snapshot():
    """Сверяет обе стороны перехода и сохраняет описание рядом с нужной картой."""
    profile = {"birth_date": "1992-07-10", "birth_city": "Новосибирск", "birth_time": None}
    raw = natal_ephemeris(profile)
    change = raw["chart"]["moon_sign_transition"]
    assert change["before"] == "Скорпион" and change["after"] == "Стрелец"
    assert change["local_time"].startswith("1992-07-10T20:17:") and change["local_time"].endswith("+08:00")
    assert "Луна" in raw["chart"]["signs_uncertain"] and "Луна" not in raw["chart"]["positions"]
    for clock, sign in (("20:12", "Скорпион"), ("20:22", "Стрелец")):
        exact = natal_ephemeris({**profile, "birth_time": clock})
        assert exact["chart"]["positions"]["Луна"]["sign"] == sign
        assert "moon_sign_transition" not in exact["chart"]
    comparison = compare_birth_times({**profile, "birth_time": "20:17"}, minutes=15)
    assert [sample["local_time"] for sample in comparison["samples"]] == [
        "1992-07-10T20:02+08:00", "1992-07-10T20:17+08:00", "1992-07-10T20:32+08:00",
    ]
    first, _, last = comparison["samples"]
    assert first["moon"]["sign"] == "Скорпион" and last["moon"]["sign"] == "Стрелец"
    lunar_change = next(item for item in comparison["changes"] if item["name"] == "Луна")
    assert lunar_change["signs"] == [sample["moon"]["sign"] for sample in comparison["samples"]]
    assert lunar_change["houses"] == [sample["moon"]["house"] for sample in comparison["samples"]]
    snapshot = report_chart_data(raw)
    figure, = chart_figures(snapshot, birth_city=profile["birth_city"])
    review, = chart_review(snapshot)
    assert review["moon_transition"] == figure["details"]
    assert "около 20:17 (UTC+08:00)" in review["moon_transition"]
    assert "Луна" not in {row["name"] for row in review["rows"]}
    personal = report_chart_data(exact)
    paired = {**personal, **compare_birth_charts(personal, profile)}
    first, second = chart_review(paired)
    assert "moon_transition" not in first and second["moon_transition"] == review["moon_transition"]
    old = {"positions": snapshot["natal"]["positions"], "signs_uncertain": snapshot["natal"]["signs_uncertain"]}
    old_review, = chart_review({**snapshot, "natal": old})
    assert "moon_transition" not in old_review and old_review["rows"] == review["rows"]


def test_same_aspect_angle_uses_both_points_of_each_saved_chart():
    """Сравнивает квадрат Марса к разным точкам в двух рассчитанных картах."""
    def observation(day, city, other):
        """Находит рассчитанный квадрат к нужной точке."""
        profile = {"birth_date": day, "birth_time": "08:45", "birth_city": city}
        snapshot = report_chart_data(natal_ephemeris(profile))
        chart, = chart_review(snapshot)
        aspect = next(item for item in chart["aspects"] if item["type"] == "квадрат"
                      and {item["first"], item["second"]} == {"Марс", other})
        return {record["point"]: record["evidence"] for record in aspect["practice"]["records"]}

    change = observation("1990-06-14", "Томск", "Уран")
    workload = observation("1988-11-21", "Новосибирск", "Сатурн")
    assert change["Марс"] == workload["Марс"] and "через десять минут" in change["Марс"]
    assert "привычный приём" in change["Уран"] and "минут планировал" in workload["Сатурн"]


def test_paid_aspect_observations_use_exact_saved_chart_and_match_pdf(seeded_bot):
    """Сверяет каждую практику и ссылку с читалкой той же карты."""
    profile = {"birth_date": "1992-07-10", "birth_time": "08:45", "birth_city": "Новосибирск"}
    product = "finance_report"
    saved = report_chart_data(natal_ephemeris(profile))
    selected = report_aspect_observations(product, saved)
    assert len(selected) == 3 and all(aspect["chart_key"] == "natal" for aspect in selected)
    assert len({frozenset((aspect["first"], aspect["second"])) for aspect in selected}) == 3
    chart, = chart_review(saved)
    by_key = {aspect["key"]: aspect for aspect in chart["aspects"]}
    assert len(by_key) > len(chart["wheel"]["aspects"]) == 8
    for item in selected:
        angle = by_key[item["key"]]
        assert all(item[key] == angle[key] for key in ("first", "second", "type", "orb", "practice"))
        assert len(item["practice"]["records"]) == 2
    natal = saved["natal"]
    reversed_aspects = [{**item, "first": item["second"], "second": item["first"]} for item in reversed(natal["aspects"])]
    reordered = {**saved, "natal": {**natal, "aspects": reversed_aspects}}
    assert [item["key"] for item in report_aspect_observations(product, reordered)] == [item["key"] for item in selected]
    links = PracticeLink(None, report_aspect_url="https://t.me/astro_fixture_bot?start=reportaspect_42")
    detail = "Орб между точками · 1,23°."
    document = ReportRenderer().render_html(bot=seeded_bot, product_code=product, title="Финансы",
                                           content_text=f"## Обзор\nПример.\n\n## Натальные аспекты\n- {detail}",
                                           profile=profile, chart_data=saved,
                                           practice_link=links)
    assert 'href="#report-aspect-practices"' in document
    assert 'href="#report-calculation-details"' in document
    overview = document.index('id="report-overview"')
    analysis = document.index('id="report-analysis"')
    chart_position = document.index('id="chart-natal-title"')
    calculations = document.index('id="report-calculation-details"')
    assert overview < analysis < chart_position < calculations < document.index(detail)
    assert document.count(detail) == 1
    assert document.count('class="aspect-observation"') == len(selected)
    for item in selected:
        assert links.aspect_url(item["key"]) in document
        assert item["angle"].replace(".", ",") in document
        assert item["practice"]["action"] in document
        assert all(row["evidence"] in document for row in item["practice"]["records"])
    uncertain = report_chart_data(natal_ephemeris({**profile, "birth_time": None}))
    assert not report_aspect_observations(product, uncertain)
    assert not report_aspect_observations("solar_year_report", saved)
    assert not report_aspect_observations("child_report", saved)
    solar = report_chart_data(natal_ephemeris(
        profile, product_code="solar_year_report", as_of=date(2026, 12, 3), include_yearly_calendar=False,
    ))
    practices = report_aspect_observations("solar_year_report", solar)
    assert len(practices) == 3 and all(item["chart_key"] == "solar" for item in practices)


def test_chart_house_guide_reuses_positions_for_each_saved_chart(seeded_bot):
    """Проверяет дома в PDF и читалке, включая неполные и прежние анкеты."""
    from copy import deepcopy

    profile = {"birth_date": "1992-07-10", "birth_city": "Новосибирск", "birth_time": "08:45"}
    raw = natal_ephemeris(profile)
    saved = report_chart_data(raw)
    review, = chart_review(saved)
    figure, = chart_figures(saved, birth_city=profile["birth_city"])
    houses = review["houses"]
    assert houses == figure["houses"] and len(houses) == 12
    assert [(row["number"], row["sign"]) for row in houses] == [
        (row["number"], row["sign"]) for row in raw["chart"]["houses"]
    ]
    assert houses[0]["points"][0] == "Асцендент" and any(not house["points"] for house in houses)
    for name, position in raw["chart"]["positions"].items():
        assert name in houses[position["house"] - 1]["points"]
    html = ReportRenderer().render_html(
        bot=seeded_bot, title="Финансы", product_code="finance_report", profile=profile,
        content_text="## Обзор\nПример финансового отчёта.", chart_data=saved,
    )
    sun_house = raw["chart"]["positions"]["Солнце"]["house"]
    assert "12 домов карты" in html and houses[sun_house - 1]["question"] in html

    pair = {**saved, **compare_birth_charts(saved, {**profile, "birth_time": "20:22"})}
    first, second = chart_review(pair)
    assert first["houses"] == houses and second["houses"][0]["sign"] != houses[0]["sign"]
    partial = {**saved, **compare_birth_charts(saved, {**profile, "birth_time": None})}
    first, second = chart_review(partial)
    assert first["houses"] == houses and second["houses"] == []

    legacy = deepcopy(saved)
    legacy["natal"]["positions"].pop("Асцендент")
    old_review, = chart_review(legacy)
    assert old_review["houses"] == [] and old_review["wheel"]
    inconsistent = deepcopy(saved)
    inconsistent["natal"]["positions"]["Солнце"]["house"] = sun_house % 12 + 1
    assert chart_review(inconsistent)[0]["houses"] == []


@pytest.mark.parametrize(("profile", "message"), [
    ({"birth_city": "Другой город", "timezone": "UTC"}, "часовой пояс"),
    ({"birth_city": "Амстердам", "birth_date": "2024-10-27", "birth_time": "02:30"}, "встречалось дважды"),
    ({"birth_city": "Амстердам", "birth_date": "2024-03-31", "birth_time": "02:30"}, "такого местного времени не было"),
    ({"birth_city": "Москва", "birth_date": "2000-06-21", "birth_time": "днём"}, "часы с минутами"),
])
def test_missing_or_ambiguous_birth_time_does_not_emit_positions(profile, message):
    """Отмечает неопределённость при нехватке данных и переходах времени."""
    context = natal_ephemeris(profile)
    assert context["calculation_mode"] == UNAVAILABLE_MODE
    assert context["chart"] == {}
    assert message in context["calculation_message"]


def test_repeated_birth_time_changes_the_calculated_chart():
    """Сверяет оба момента UTC и проверяет изменение расчёта асцендента."""
    profile = {"birth_city": "Амстердам", "birth_date": "2024-10-27", "birth_time": "02:30"}
    with pytest.raises(BirthTimeSelectionError) as result:
        birth_time_utc(profile)
    assert [choice.seconds for choice in result.value.choices] == [7200, 3600]
    earlier = natal_ephemeris({**profile, "birth_utc_offset_seconds": 7200})
    later = natal_ephemeris({**profile, "birth_utc_offset_seconds": 3600})
    assert earlier["input"]["birth_utc"] == "2024-10-27T00:30:00+00:00"
    assert later["input"]["birth_utc"] == "2024-10-27T01:30:00+00:00"
    assert earlier["chart"]["ascendant_position"] != later["chart"]["ascendant_position"]
    with pytest.raises(BirthTimeSelectionError, match="не подходит"):
        birth_time_utc({**profile, "birth_utc_offset_seconds": 10800})


def test_historical_time_transitions_include_half_hours_and_skipped_dates():
    """Проверяет получасовой перевод часов и целиком пропущенный календарный день."""
    zone = ZoneInfo("Australia/Lord_Howe")
    day = date(2024, 4, 7)
    clock = time(1, 45)
    with pytest.raises(BirthTimeSelectionError) as overlap:
        resolve_birth_time(day, clock, zone)
    assert [choice.seconds for choice in overlap.value.choices] == [39600, 37800]
    assert resolve_birth_time(day, clock, zone, 37800) - resolve_birth_time(day, clock, zone, 39600) == timedelta(minutes=30)
    start, end = birth_day_utc(day, zone)
    assert end - start == timedelta(hours=24, minutes=30)
    with pytest.raises(BirthTimeSelectionError) as skipped:
        birth_day_utc(date(2011, 12, 30), ZoneInfo("Pacific/Apia"))
    assert skipped.value.field == "birth_date" and skipped.value.choices == ()


async def test_local_report_uses_varying_positions_instead_of_demo_values(seeded_bot, session, monkeypatch):
    """Проверяет нормальный путь текстов по двум анкетам и случаю неизвестного города."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    generator = ReportGenerator(session)
    profile = {"name": "Анна", "birth_date": "2000-01-01", "birth_time": "13:00", "birth_city": "Амстердам"}
    options = {"bot_id": seeded_bot.id, "product_code": "free_mini_report", "language": "ru"}
    first = await generator.generate(profile=profile, **options)
    alternate = {**profile, "birth_date": "2000-07-01"}
    second = await generator.generate(profile=alternate, **options)
    unknown = {**profile, "birth_city": "Другой город", "timezone": "UTC"}
    third = await generator.generate(profile=unknown, **options)
    assert "Солнце — Козерог" in first.text
    assert "Солнце — Рак" in second.text
    assert "Astronomy Engine 2.1.19" in first.text
    assert "Асцендент — Телец" in first.text and "условные положения" not in first.text
    assert "срок и первый измеримый результат" in first.text
    assert "спокойнее и действовать" in second.text
    assert "положения пока не рассчитаны" in third.text and "Солнце —" not in third.text
    assert first.provider == second.provider == third.provider == "mock"


async def test_mini_observations_follow_stable_positions_and_week_uses_mars(seeded_bot, session, monkeypatch):
    """Проверяет разный способ начала при одном знаке Солнца и границы точности."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    generator = ReportGenerator(session)
    base = {"name": "Анна", "birth_date": "1992-07-10", "birth_time": "08:45",
            "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
    options = {"bot_id": seeded_bot.id, "product_code": "free_mini_report", "language": "ru"}
    first = (await generator.generate(profile=base, **options)).text
    second = (await generator.generate(profile={**base, "birth_date": "1993-07-10"}, **options)).text
    unknown_time = (await generator.generate(profile={**base, "birth_time": None}, **options)).text
    assert "Приоритет · Солнце — Рак" in first and "Приоритет · Солнце — Рак" in second
    assert "Условия · Луна — Скорпион" in first and "Условия · Луна — Рыбы" in second
    assert "Ясность · Меркурий — Лев" in first and "Ясность · Меркурий — Рак" in second
    assert "Марс в знаке «Телец»" in first and "подготовь нужные материалы" in first
    assert "Марс в знаке «Дева»" in second and "запиши три коротких шага" in second
    assert "Условия. В каких условиях тебе недавно было проще сосредоточиться?" in unknown_time
    assert "Луна —" not in unknown_time and "Марс в знаке «Телец»" in unknown_time
    assert "Ясность · Меркурий — Лев" in unknown_time
    assert "время до первого действия и результат первых десяти минут" in first
    assert all(len(text) < 3000 for text in (first, second, unknown_time))


async def test_finance_exercises_change_with_the_chart(seeded_bot, session, monkeypatch):
    """Проверяет персонализацию денежной главы, а не только блока эфемерид."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    generator = ReportGenerator(session)
    profile = {"name": "Анна", "birth_date": "2000-01-01", "birth_time": "13:00", "birth_city": "Амстердам"}
    options = {"bot_id": seeded_bot.id, "product_code": "finance_report", "language": "ru"}
    january = await generator.generate(profile=profile, **options)
    july = await generator.generate(profile={**profile, "birth_date": "2000-07-01"}, **options)
    first = january.text.split("## Сильные стороны в заработке")[1].split("## Риски в деньгах")[0]
    second = july.text.split("## Сильные стороны в заработке")[1].split("## Риски в деньгах")[0]
    assert "В карте рождения Меркурий — Козерог, дом 9" in first
    assert "измеримом виде" in first
    assert "В карте рождения Меркурий — Рак, дом 11" in second
    assert "говорить о сроках и оплате" in second
    assert january.chart_data["finance_calendar"]["events"] != july.chart_data["finance_calendar"]["events"]
    html = ReportRenderer().render_html(
        bot=seeded_bot, product_code="finance_report", title="Финансы", profile=profile,
        content_text=january.text, chart_data=january.chart_data,
    )
    assert "Финансовый календарь на 30 дней" in html
    assert all(f'datetime="{event["local_date"]}"' in html for event in january.chart_data["finance_calendar"]["events"])
    comparison = january.chart_data["natal"]["birth_time_comparison"]
    assert [sample["local_time"][11:16] for sample in comparison["samples"]] == ["12:45", "13:00", "13:15"]
    assert comparison["samples"][1]["moon"] == january.chart_data["natal"]["positions"]["Луна"]
    assert 'id="chart-natal-time">Что меняют 15 минут' in html
    date_only = {**profile, "birth_time": None}
    report = await generator.generate(profile=date_only, **options)
    assert "finance_calendar" not in report.chart_data
    html = ReportRenderer().render_html(
        bot=seeded_bot, product_code="finance_report", title="Финансы", profile=date_only,
        content_text=report.text, chart_data=report.chart_data,
    )
    assert "Календарь с персональными датами рассчитывается по анкете с точным временем рождения." in html
    assert '<section class="report-section finance-calendar">' not in html
    assert "birth_time_comparison" not in report.chart_data["natal"] and "Что меняют 15 минут" not in html


def test_pair_exercises_are_grounded_in_both_charts(seeded_bot):
    """Проверяет отдельные упражнения по углам, устойчивым знакам и старому снимку."""
    first = {"name": "Анна", "birth_date": "1992-08-14", "birth_time": "08:45", "birth_city": "Новосибирск"}
    second = {"birth_date": "1991-05-23", "birth_time": "16:20", "birth_city": "Томск"}
    primary = report_chart_data(natal_ephemeris(first))
    combined = compare_birth_charts(primary, second)
    pair = combined["comparison"]
    alternative = compare_birth_charts(primary, {**second, "birth_date": "1994-02-17"})["comparison"]
    assert len(pair["practices"]) == 3
    assert [item["basis"] for item in pair["practices"]] != [item["basis"] for item in alternative["practices"]]
    assert len({item["title"] for item in pair["practices"]}) == 3
    assert len({item["review_question"] for item in pair["practices"]}) == 3
    assert len(pair["perspectives"]) == 3
    for topic, body in zip(pair["perspectives"], ("Меркурий", "Луна", "Венера"), strict=True):
        assert topic["people"][0]["basis"] == f"{body} · {primary['natal']['positions'][body]['sign']}"
        second_sign = combined["partner"]["positions"][body]["sign"]
        assert topic["people"][1]["basis"] == f"{body} · {second_sign}"
        assert all(person["question"].endswith("?") for person in topic["people"])
        assert topic["trial"]
    assert [topic["people"][0] for topic in pair["perspectives"]] == [
        topic["people"][0] for topic in alternative["perspectives"]
    ]
    assert [topic["people"][1] for topic in pair["perspectives"]] != [
        topic["people"][1] for topic in alternative["perspectives"]
    ]
    for practice in pair["practices"]:
        assert practice["basis"] in {
            f'{row["first"]} первой карты и {row["second"]} второй · {row["type"]} {row["target_degrees"]}°'
            for row in pair["aspects"]
        }
        assert practice["result"] and practice["question"].endswith("?")

    partial_review = compare_birth_charts(
        primary, {"birth_date": "2000-07-01", "birth_time": None, "birth_city": "Амстердам"},
    )
    partial = partial_review["comparison"]
    assert partial["partial"] and not partial["aspects"] and partial["practices"]
    assert relationship_wheel({**primary, **partial_review}) is None
    assert all("°" not in item["basis"] and "Луна" not in item["basis"] for item in partial["practices"])
    assert all(item["review_question"].endswith("?") for item in partial["practices"])
    sign_evidence = pair_practice_evidence({**primary, **partial_review})
    assert [source["row"] for source in sign_evidence.values()] == [1, 2, 3]
    assert all(source["detail"] is None for source in sign_evidence.values())
    moon = partial["perspectives"][1]["people"]
    assert moon[0]["basis"].startswith("Луна")
    assert moon[1]["basis"] is None and moon[1]["question"] == "Вспомните сложный день. Какая поддержка тогда пригодилась?"
    first_review, second_review = chart_review({**primary, **partial_review})
    assert first_review["wheel"] and second_review["wheel"] is None
    assert second_review["title"] == "Карта второго человека"
    assert "Луна" not in {row["name"] for row in second_review["rows"]}
    legacy = {key: value for key, value in pair.items() if key not in {"practices", "perspectives"}}
    html = ReportRenderer().render_html(
        bot=seeded_bot, title="Отношения", product_code="relationship_report",
        profile={**first, "partner_name": "Михаил"},
        content_text="## Сценарий разговора\nОтчёт использует одну анкету. Проверьте один вопрос.",
        chart_data={"comparison": legacy},
    )
    assert "Вопросы для совместного разговора" in html and legacy["questions"][0] in html
    assert "Два взгляда на одну ситуацию" not in html
    assert "Личный разбор первой анкеты" in html
    assert "Отчёт использует одну анкету" not in html
    assert "Пример разговора и сверки" not in html

    assert PAIR_WORKED_EXAMPLES.keys() == {item[0] for item in SCENARIOS.values()}
    assert len({item.title for item in PAIR_WORKED_EXAMPLES.values()}) == len(SCENARIOS)
    reference = datetime(2026, 12, 4, 12, tzinfo=ZoneInfo("Asia/Novosibirsk"))
    stored = pair_report_snapshot(primary, first, second, now=reference)
    conversation = stored["pair_conversation"]
    example = conversation["worked_example"]
    assert example == pair_worked_example(pair["practices"][0]["title"], date(2026, 12, 11))
    assert example["conversation"][0] != example["conversation"][1] and example["review"][0] != example["review"][1]
    assert stored["relationship_practice"]["example"] == " ".join(example["review"])
    assert any(example["conversation"][2] in paragraph for paragraph in pair_conversation_exercise(conversation).intro)
    renderer = ReportRenderer()
    text = "## Сценарий разговора\nПроверьте один вопрос."
    html = renderer.render_html(
        bot=seeded_bot, title="Отношения", product_code="relationship_report", profile=first,
        content_text=text, chart_data=stored, practice_link=PracticeLink(url="https://example.test/practice", web=True),
    )
    for value in (*example["conversation"], *example["review"]):
        assert value in html
    assert 'href="#pair-worked-example-title"' in html and 'href="#pair-conversation-title"' in html
    assert 'href="https://example.test/practice#pair-conversation"' in html
    assert 'href="https://example.test/practice?pair=1#pair-checkin"' in html
    chapters = renderer.reading_chapters(text, stored, None)
    worked, = [chapter for chapter in chapters if chapter["heading"] == "Пример разговора и сверки"]
    assert [entry["practice_week"] for entry in worked["entries"]] == [2, 4]
    assert example["conversation"][2] in worked["entries"][0]["bullets"][2]
    assert example["review"][2] in worked["entries"][1]["bullets"][2]


def test_relationship_wheel_connects_saved_longitudes_in_report_order(seeded_bot):
    """Проверяет исходные точки обеих карт, линии и резервный режим старого отчёта."""
    first = {"name": "Анна", "birth_date": "1992-08-14", "birth_time": "08:45", "birth_city": "Новосибирск"}
    second = {"birth_date": "1991-05-23", "birth_time": "16:20", "birth_city": "Томск"}
    primary = report_chart_data(natal_ephemeris(first, include_birth_time_comparison=True))
    snapshot = {**primary, **compare_birth_charts(primary, second, include_birth_time_comparison=True)}
    diagram = relationship_wheel(snapshot)
    markers = {(point["ring"], point["name"]): point["point"] for point in diagram["points"]}
    assert len(diagram["sectors"]) == 12 and len(markers) == 10
    for (ring, name), (x, y) in markers.items():
        chart, radius = ("natal", 93) if ring == "first" else ("partner", 138)
        longitude = snapshot[chart]["positions"][name]["longitude"]
        actual = (degrees(atan2(210 - y, x - 210)) - 180) % 360
        assert abs((actual - longitude + 180) % 360 - 180) < .01
        assert hypot(x - 210, y - 210) == pytest.approx(radius, abs=.01)
    for segment, row in zip(diagram["aspects"], snapshot["comparison"]["aspects"], strict=True):
        assert segment["from"] == markers["first", row["first"]]
        assert segment["to"] == markers["second", row["second"]]
        assert segment["name"] == f"{row['first']} и {row['second']} · {row['type']} · {row['orb']:.2f}°"

    renderer = ReportRenderer()
    html = renderer.render_html(bot=seeded_bot, title="Отношения", product_code="relationship_report",
                                profile=first, content_text="## Сценарий разговора", chart_data=snapshot)
    assert html.count('data-pair-line="') == len(diagram["aspects"])
    assert html.count('class="pair-wheel-point ') == 10
    assert 'id="chart-natal-time"' in html and 'id="chart-partner-time"' in html
    assert [sample["local_time"][11:16] for sample in snapshot["partner"]["birth_time_comparison"]["samples"]] == [
        "16:05", "16:20", "16:35",
    ]
    charts = chart_review(snapshot, include_time_comparison=True)
    assert [chart["time_comparison"] for chart in charts] == [
        figure["time_comparison"] for figure in chart_figures(snapshot, birth_city=None)
    ]
    legacy_chart = {key: value for key, value in snapshot["natal"].items() if key != "birth_time_comparison"}
    assert "time_comparison" not in chart_review({**primary, "natal": legacy_chart}, include_time_comparison=True)[0]
    corrupt = {**snapshot["natal"]["birth_time_comparison"]}
    before, middle, after = corrupt["samples"]
    corrupt["samples"] = [{**before, "local_time": middle["local_time"]}, middle, after]
    broken_chart = {**snapshot["natal"], "birth_time_comparison": corrupt}
    assert "time_comparison" not in chart_review({**primary, "natal": broken_chart}, include_time_comparison=True)[0]
    evidence = pair_practice_evidence(snapshot)
    chapters = renderer.reading_chapters("## Сценарий разговора", snapshot, None)
    entries = next(chapter["entries"] for chapter in chapters if chapter["heading"] == "Совместные упражнения")
    assert len(evidence) == len(entries) == 3
    for entry in entries:
        source = evidence[entry["heading"]]
        row_number = source["row"]
        row = snapshot["comparison"]["aspects"][row_number - 1]
        first_longitude = snapshot["natal"]["positions"][row["first"]]["longitude"]
        second_longitude = snapshot["partner"]["positions"][row["second"]]["longitude"]
        difference = abs(first_longitude - second_longitude)
        angle = min(difference, 360 - difference)
        assert source["detail"] == f"Расчётный угол {angle:.2f}° · отклонение {row['orb']:.2f}°"
        assert source["detail"] == entry["calculation_detail"] and source["detail"] in html
        assert f'href="#pair-source-{row_number}"' in html
        assert f'id="pair-source-{row_number}" href="#pair-practice-{row_number}"' in html
    assert not pair_practice_evidence({**snapshot, "partner": {}})
    assert relationship_wheel(primary) is None
    assert relationship_wheel({**snapshot, "partner": {}}) is None


def test_saved_time_comparison_uses_absolute_intervals_at_daylight_saving_change():
    """Третий момент может иметь меньшие местные часы при переходе на зимнее время."""
    profile = {
        "birth_date": "2020-11-01", "birth_time": "01:50", "birth_city": "Нью-Йорк",
        "timezone": "America/New_York", "birth_utc_offset_seconds": -14400,
    }
    snapshot = report_chart_data(natal_ephemeris(profile, include_birth_time_comparison=True))
    chart, = chart_review(snapshot, include_time_comparison=True)
    comparison = chart["time_comparison"]
    assert comparison["common_offset"] is None
    assert [(row["clock"], row["utc_offset"]) for row in comparison["columns"]] == [
        ("01:35", "UTC−04:00"), ("01:50", "UTC−04:00"), ("01:05", "UTC−05:00"),
    ]


async def test_relationship_exercises_skip_uncertain_placements(seeded_bot, session, monkeypatch):
    """При неизвестном времени не делаем вывод из знака Луны на границе суток."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    generator = ReportGenerator(session)
    profile = {"name": "Анна", "birth_date": "2000-07-01", "birth_city": "Амстердам"}
    options = {"bot_id": seeded_bot.id, "product_code": "relationship_report", "language": "ru"}
    report = await generator.generate(profile=profile, **options)
    needs = report.text.split("## Потребности в отношениях")[1].split("## Сильные стороны")[0]
    assert "Назови одно обстоятельство" in needs
    assert "Луна —" not in report.text and "дом 11" not in report.text
    assert "По дате рождения Меркурий — Рак." in report.text
    html = ReportRenderer().render_html(
        bot=seeded_bot, product_code="relationship_report", title="Отношения",
        profile=profile, content_text=report.text, chart_data=report.chart_data,
    )
    assert "Знаки по дате рождения" in html
    assert "class=\"chart-wheel\"" not in html and "<th scope=\"col\">Долгота</th>" not in html
    assert "Луна" not in report.chart_data["natal"]["positions"]


async def test_solar_chapters_use_the_selected_return_chart(seeded_bot, session, monkeypatch):
    """Годовая глава отличает карту соляра от натальной карты той же анкеты."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    profile = {
        "name": "Анна", "birth_date": "2000-01-01", "birth_time": "13:00", "birth_city": "Амстердам",
        "solar_options": {
            "year": 2028, "city": "Палех, Ивановская область, Россия", "timezone": "Europe/Moscow",
            "latitude": 56.80256, "longitude": 41.8562,
        },
    }
    chart = natal_ephemeris(profile, product_code="solar_year_report")
    solar = chart["solar_return"]["chart"]["positions"]
    natal = chart["chart"]["positions"]
    assert solar["Луна"]["sign"] != natal["Луна"]["sign"]
    generator = ReportGenerator(session)
    report = await generator.generate(
        bot_id=seeded_bot.id, product_code="solar_year_report", language="ru", profile=profile,
    )
    assert f"Солнце в доме {solar['Солнце']['house']} карты соляра" in report.text
    assert f"В карте соляра Луна — {solar['Луна']['sign']}, дом {solar['Луна']['house']}" in report.text
    assert f"Луна — {natal['Луна']['sign']}" in report.text
    assert "Начало цикла 2028" in report.text and "Календарь транзитов соляра" in report.text
    natal_figure, solar_figure = chart_figures(report.chart_data, birth_city="Амстердам")
    assert natal_figure["wheel"]["leaders"]["Луна"] != solar_figure["wheel"]["leaders"]["Луна"]
    assert "Палех, Ивановская область" in solar_figure["details"] and "2028" in solar_figure["title"]
    assert report.chart_data["solar"]["positions"]["Луна"] == solar["Луна"]
    reviews = report.chart_data["solar_reviews"]
    assert reviews["timezone"] == "Europe/Moscow"
    assert all(
        original["events"] == reviewed["events"] and reviewed["start_date"] <= reviewed["review_date"] <= reviewed["end_date"]
        for original, reviewed in zip(chart["transit_calendar"]["quarters"], reviews["quarters"], strict=True)
    )
    html = ReportRenderer().render_html(
        bot=seeded_bot, product_code="solar_year_report", title="Соляр", profile=profile,
        content_text=report.text, chart_data=report.chart_data,
    )
    guide, _, body = html.partition("</nav>")
    assert 'href="#solar-reviews-title"' in guide
    assert body.count("Календарь транзитов соляра") == 1 and 'id="solar-reviews-title"' in body
    facts = dict(report_calculation_facts(report.chart_data))
    assert "дома целых знаков" in facts["Карта рождения"]
    assert facts["Срез транзитов"].endswith(", 00:00 UTC")
    assert facts["Момент соляра"].endswith(f"{report.chart_data['solar']['city']} · Europe/Moscow")
    assert facts["Долгота Солнца"].endswith("Разница меньше 1 угловой секунды.")
    assert "при рождении" in facts["Долгота Солнца"] and "в соляре" in facts["Долгота Солнца"]
    assert f"{solar['Солнце']['house']}-й дом" in facts["Тема соляра"]
    assert report.chart_data["solar_months"]["annual_focus"] in facts["Тема соляра"]
    for label in ("Долгота Солнца", "Тема соляра"):
        assert facts[label] in html
    return_time = datetime.fromisoformat(report.chart_data["solar"]["local_time"]).astimezone(UTC)
    assert report_solar_sky(report.chart_data) == f"view=sky&on={return_time:%Y-%m-%d}&at={return_time:%H}%3A{return_time:%M}"
    historical = {**report.chart_data, "solar": {**report.chart_data["solar"], "positions": None}}
    historical_facts = dict(report_calculation_facts(historical))
    assert historical_facts["Момент соляра"] == facts["Момент соляра"]
    assert not ({"Долгота Солнца", "Тема соляра"} & historical_facts.keys())
    assert report_solar_sky({"solar": {"local_time": "2028-08-16T12:00:00"}}) is None
    assert "Как рассчитан этот отчёт" in html and facts["Срез транзитов"] in html
    assert html.count('class="solar-review-card"') == 4
    assert html.count("Время аспекта") == sum(bool(q["review_event"]) for q in reviews["quarters"])
    assert html.count("Долготы ·") == sum(bool(q["review_event"]) for q in reviews["quarters"])
    assert html.count('class="solar-review-card solar-month-card"') == 12
    assert html.count('<p class="solar-review-caption"><strong>Что записать</strong>') == 4
    assert "Планер соляра · первое полугодие" in html and "Планер соляра · второе полугодие" in html
    roadmap = report.chart_data["solar_months"]
    assert roadmap["annual_focus"] in html and html.count('class="solar-roadmap-quarter"') == 4
    assert all(period["roadmap_step"]["action"] in html and period["roadmap_step"]["record"] in html
               for period in roadmap["periods"])
    old_periods = [{key: value for key, value in period.items() if key != "roadmap_step"} for period in roadmap["periods"]]
    previous = SimpleNamespace(status="ready", pdf_file_path="solar.pdf", product_code="solar_year_report", chart_data={
        **report.chart_data, "solar_months": {"timezone": roadmap["timezone"], "periods": old_periods},
    })
    recovered = get_solar_months(previous)
    assert recovered["annual_focus"] == roadmap["annual_focus"] and recovered["periods"] == roadmap["periods"]
    assert "goal_example" not in recovered and roadmap["goal_example"]["focus"] == roadmap["annual_focus"]
    assert all("roadmap_step" not in period for period in old_periods)
    legacy = SimpleNamespace(
        status="ready", pdf_file_path="solar.pdf", product_code="solar_year_report",
        chart_data={key: value for key, value in report.chart_data.items() if key not in {"solar_reviews", "solar_months"}},
    )
    assert await get_solar_reviews(legacy) == reviews
    assert get_solar_months(legacy) is None
    rebuilt = await rebuild_solar_planner_snapshot(legacy, profile["birth_date"])
    assert rebuilt["solar_reviews"] == reviews and rebuilt["solar_months"] == roadmap
    assert "solar_months" not in legacy.chart_data
    assert await rebuild_solar_planner_snapshot(previous, profile["birth_date"]) is None


def test_solar_review_dates_use_midpoint_and_calendar_dates():
    """Сверяет выбор рассчитанной даты и середину периода без аспектов."""
    starts = [date(2028, month, 1) for month in (1, 4, 7, 10)] + [date(2029, 1, 1)]
    quarters = [
        {"number": number, "start_date": start.isoformat(), "end_date": end.isoformat(), "events": []}
        for number, (start, end) in enumerate(zip(starts, starts[1:], strict=False), start=1)
    ]
    event = {"local_date": "2028-02-16", "transit": "Юпитер", "natal": "Луна", "type": "трин", "target_degrees": 120}
    quarters[0]["events"] = [{**event, "local_date": "2028-01-05"}, event]
    reviews = solar_review_schedule({"timezone": "Europe/Kirov", "quarters": quarters})
    assert reviews["quarters"][0]["review_event"] == event
    assert reviews["quarters"][0]["review_date"] == "2028-02-16"
    assert reviews["quarters"][1]["review_date"] == "2028-05-16"
    assert reviews["quarters"][1]["review_event"] is None
    quarters[1]["events"] = [{**event, "local_date": "2028-05-16"}]
    reviewed = solar_review_schedule({"timezone": "Europe/Kirov", "quarters": quarters})
    assert reviewed["quarters"][0]["question"] != reviewed["quarters"][1]["question"]


def test_solar_month_planner_covers_the_cycle_across_leap_day_and_new_year():
    """Сверяет границы местных дней и личный месяц на дату каждой сверки."""
    starts = [date(2027, 11, 17), date(2028, 2, 16), date(2028, 5, 18), date(2028, 8, 18), date(2028, 11, 17)]
    reviews = {"timezone": "Asia/Novosibirsk", "quarters": [
        {"number": number, "start_date": start.isoformat(), "end_date": end.isoformat(),
         "title": f"Цель {number}", "action": f"Проверка {number}",
         "review_date": (start + timedelta(days=31)).isoformat()}
        for number, (start, end) in enumerate(zip(starts, starts[1:], strict=False), start=1)
    ]}
    birth_date = "1992-11-17"
    planner = solar_month_planner(reviews, birth_date)
    assert planner == solar_month_planner(reviews, date.fromisoformat(birth_date))
    periods = planner["periods"]
    assert [period["number"] for period in periods] == list(range(1, 13))
    assert len({period["roadmap_step"]["title"] for period in periods}) == 12
    assert [periods[index]["roadmap_step"]["title"] for index in (0, 3, 6, 9, 11)] == [
        "Выбрать приоритет", "Сделать первую пробу", "Проверить в обычном ритме",
        "Сравнить с началом года", "Подготовить следующий цикл",
    ]
    assert [period["review_date"] for period in periods if period["quarterly"]] == [
        quarter["review_date"] for quarter in reviews["quarters"]
    ]
    overview = solar_quarter_overview(reviews, periods)
    assert list(overview) == [1, 2, 3, 4]
    for number, quarter in overview.items():
        assert [item["number"] for item in periods if item["quarter"] == number] == quarter["periods"]
        anchor = periods[quarter["review_period"] - 1]
        assert anchor["quarterly"] and quarter["review_date"] == anchor["review_date"]
        assert quarter["end_date"] == (starts[number] - timedelta(days=1)).isoformat()
        assert quarter["note_template"].startswith(quarter["note_marker"] + "\n\n")
    assert solar_quarter_overview(None, periods) == {}
    start = starts[0]
    previous = None
    repeated_months = 0
    for period in periods:
        end = date.fromisoformat(period["end_date"])
        review = date.fromisoformat(period["review_date"])
        assert date.fromisoformat(period["start_date"]) == start <= review <= end
        reference = datetime.combine(review, time(12), ZoneInfo(planner["timezone"]))
        personal = period["personal_month"]
        expected = numerology_snapshot(birth_date, planner["timezone"], now=reference)["months"][0]
        assert (personal["period"], personal["number"]) == (expected["period"], expected["number"])
        if previous and personal["period"] == previous["period"]:
            assert personal["action"] != previous["action"] and personal["question"] != previous["question"]
            repeated_months += 1
        previous = personal
        start = end + timedelta(days=1)
    assert start == starts[-1]
    assert repeated_months > 0
    assert solar_month_planner(reviews, None) is None
