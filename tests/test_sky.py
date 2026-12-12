"""Проверяет астрономическую основу и общедоступность календаря Луны."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta, timezone
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import httpx
import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import Update
from astronomy import astronomy as astronomy_core

from app.bot.handlers.sky import build_router, show_sky
from app.bot.handlers.start import build_router as build_start_router
from app.config import settings
from app.database import get_session
from app.main import create_app
from app.services.astro.locations import select_birth_place
from app.services.astro.planet_stations import PlanetSignChange, PlanetStation, _sign_crossings, station_calendar
from app.services.astro.positions import longitude_track
from app.services.astro.sky import daylight_for_place, lunar_month, sky_snapshot
from app.services.astro.sky_year import local_solar_calendar, sky_year
from app.services.reports.practice_links import parse_sky_start, report_sky_event_url
from app.services.telegram.dry_run import DryRunTelegramSession


def test_lunar_sky_matches_reference_and_advances_after_quarter():
    """Сверяет четыре фазы и переход к следующему событию."""
    # Опорные моменты US Naval Observatory, таблица основных фаз на 2026 год.
    moment = datetime(2026, 11, 30, 19, tzinfo=timezone(timedelta(hours=7)))
    sky = sky_snapshot(moment)
    references = (
        datetime(2026, 12, 1, 6, 8, tzinfo=UTC),
        datetime(2026, 12, 9, 0, 52, tzinfo=UTC),
        datetime(2026, 12, 17, 5, 42, tzinfo=UTC),
        datetime(2026, 12, 24, 1, 28, tzinfo=UTC),
    )
    assert sky.calculated_at == moment
    assert 58 < sky.illuminated_percent < 59
    assert sky.phase == "Убывающая Луна"
    assert [event.name for event in sky.events] == [
        "Последняя четверть", "Новолуние", "Первая четверть", "Полнолуние",
    ]
    for event, reference in zip(sky.events, references, strict=True):
        assert abs(event.at - reference) < timedelta(minutes=2)
    assert sky_snapshot(sky.events[0].at + timedelta(minutes=1)).events[0].name == "Новолуние"


def test_sky_longitudes_match_jpl_horizons():
    """Сверяет долготы из центра Земли для одного момента."""
    sky = sky_snapshot(datetime(2026, 11, 30, 12, tzinfo=UTC))
    # JPL Horizons: 500@399, OBSERVER, QUANTITIES=31, JD UTC 2461375.0.
    reference = {
        "Солнце": 248.2851772, "Луна": 148.7314645, "Меркурий": 231.3222662,
        "Венера": 207.7226408, "Марс": 151.7475313, "Юпитер": 146.7690423,
        "Сатурн": 8.0311897, "Уран": 63.4844533, "Нептун": 1.6573590, "Плутон": 303.5481552,
    }
    assert {position.name for position in sky.positions} == reference.keys()
    for position in sky.positions:
        assert abs(position.longitude - reference[position.name]) < 1 / 60


@pytest.mark.parametrize(("day", "reference_km"), [(4, 392554.371), (14, 401908.301)])
def test_moon_distance_matches_rounded_jpl_horizons_reference(day, reference_km):
    """Сверяет расстояние от центра Земли в снимке до указанной точности."""
    # JPL Horizons: Moon (301), центр 500@399, OBSERVER, QUANTITIES=20, результат в а. е.
    sky = sky_snapshot(datetime(2026, 12, day, 12, tzinfo=UTC))
    assert sky.moon_distance_km == round(reference_km / 100) * 100


def test_concurrent_city_and_sky_calculations_wait_for_pluto_cache(monkeypatch):
    """Восходы и снимок неба используют общий сегмент эфемериды Плутона."""
    moment = datetime(2026, 12, 3, 12, tzinfo=UTC)
    place = select_birth_place("Новосибирск")
    monkeypatch.setattr(astronomy_core, "_pluto_cache", [None] * len(astronomy_core._pluto_cache))
    simulate = astronomy_core._GravSim
    building = Event()
    resume = Event()

    def paused_simulation(*args):
        """Даёт второму расчёту время обратиться к ещё незаполненному сегменту."""
        if not building.is_set():
            building.set()
            if not resume.wait(timeout=5):
                raise TimeoutError("Не возобновилось заполнение кэша Плутона")
        return simulate(*args)

    monkeypatch.setattr(astronomy_core, "_GravSim", paused_simulation)
    with ThreadPoolExecutor(max_workers=2) as workers:
        sky = workers.submit(sky_snapshot, moment)
        try:
            assert building.wait(timeout=5)
            city = workers.submit(daylight_for_place, place, moment)
            with pytest.raises(TimeoutError):
                city.result(timeout=0.25)
        finally:
            resume.set()
        assert any(position.name == "Плутон" for position in sky.result(timeout=5).positions)
        assert any(planet.name == "Плутон" for planet in city.result(timeout=5).planets)


def test_city_horizon_matches_jpl_horizons():
    """Сверяет направление и высоту для наблюдателя на поверхности Земли."""
    place = select_birth_place("Новосибирск")
    moment = datetime(2026, 12, 1, 12, tzinfo=UTC)
    snapshot = sky_snapshot(moment, place=place)
    # JPL Horizons: coord@399, GEODETIC 82.93175,55.02259,0, AIRLESS, QUANTITIES=4, JD UTC 2461376.0.
    reference = {
        "Солнце": (253.703855, -15.356381),
        "Луна": (348.825102, -29.815944),
        "Юпитер": (4.168876, -21.561687),
    }
    horizon = {point.name: point for point in snapshot.horizon}
    assert horizon.keys() == {point.name for point in snapshot.positions}
    assert all(0 <= point.azimuth < 360 and -90 <= point.altitude <= 90 for point in horizon.values())
    assert horizon["Сатурн"].altitude > 0
    for name, coordinates in reference.items():
        assert (horizon[name].azimuth, horizon[name].altitude) == pytest.approx(coordinates, abs=0.02)


@pytest.mark.parametrize(("day", "expected"), [
    (date(2026, 11, 4), (True, False, True, True)),
    (date(2026, 12, 2), (False, False, True, True)),
    (date(2026, 12, 9), (False, False, True, True)),
    (date(2026, 12, 20), (False, True, True, False)),
])
def test_sky_retrograde_motion_matches_jpl_horizons(day, expected):
    """Сверяет направление до и после разворотов по геоцентрическим долготам JPL."""
    # QUANTITIES=31, CENTER=500@399, 11:55 и 12:05 UTC.
    sky = sky_snapshot(datetime(day.year, day.month, day.day, 12, tzinfo=UTC))
    status = {point.name: point.retrograde for point in sky.positions}
    assert status["Солнце"] is status["Луна"] is None
    assert tuple(status[name] for name in ("Меркурий", "Юпитер", "Уран", "Нептун")) == expected


@pytest.mark.parametrize(("planet", "reference", "retrograde"), [
    ("Меркурий", datetime(2026, 11, 13, 15, 54, tzinfo=UTC), False),
    ("Сатурн", datetime(2026, 12, 10, 23, 28, tzinfo=UTC), False),
    ("Нептун", datetime(2026, 12, 12, 22, 18, tzinfo=UTC), False),
    ("Юпитер", datetime(2026, 12, 13, 0, 54, tzinfo=UTC), True),
])
def test_planet_stations_match_jpl_horizons(planet, reference, retrograde):
    """Сверяет экстремумы часовых долгот JPL и фактическое изменение признака в «Небе»."""
    # JPL Horizons: 500@399, QUANTITIES=31, STEP_SIZE=1 h, квадратичная интерполяция.
    calendar = station_calendar(reference - timedelta(days=8))
    event = next(item for item in calendar.events if item.planet == planet)
    assert abs(event.at - reference) < timedelta(minutes=10)
    assert event.retrograde is retrograde
    for delta, motion in ((-30, not retrograde), (30, retrograde)):
        sky = sky_snapshot(event.at + timedelta(minutes=delta))
        assert next(point.retrograde for point in sky.positions if point.name == planet) is motion


def test_station_calendar_spans_short_month_and_uses_exact_window(monkeypatch):
    """Проверяет выборку трёх месяцев и полуоткрытые границы периода."""
    start = datetime(2027, 1, 31, 12, tzinfo=UTC)
    end = start + timedelta(days=30)
    fixtures = {
        1: (PlanetStation("Марс", start - timedelta(seconds=1), False), PlanetStation("Уран", start, False)),
        2: (PlanetStation("Меркурий", datetime(2027, 2, 10, tzinfo=UTC), True),),
        3: (PlanetStation("Венера", end - timedelta(seconds=1), True), PlanetStation("Юпитер", end, False)),
    }
    monkeypatch.setattr("app.services.astro.planet_stations._month_motion", lambda year, month: (
        fixtures[month], tuple(PlanetSignChange(event.planet, event.at, "Рыбы", "Овен", event.retrograde)
                               for event in fixtures[month]),
    ))
    calendar = station_calendar(start.astimezone(timezone(timedelta(hours=7))))
    assert calendar.start == start and calendar.end == end
    assert [event.planet for event in calendar.events] == ["Уран", "Меркурий", "Венера"]
    assert [event.body for event in calendar.sign_changes] == ["Уран", "Меркурий", "Венера"]


@pytest.mark.parametrize(("body", "reference", "signs", "retrograde"), [
    ("Солнце", datetime(2027, 3, 20, 20, 24, 43, tzinfo=UTC), ("Рыбы", "Овен"), False),
    ("Меркурий", datetime(2027, 2, 18, 12, 15, 32, tzinfo=UTC), ("Рыбы", "Водолей"), True),
    ("Венера", datetime(2026, 12, 4, 8, 12, 42, tzinfo=UTC), ("Весы", "Скорпион"), False),
])
def test_sign_crossings_match_jpl_horizons(body, reference, signs, retrograde):
    """Сверяет переход через 360°, обратный переход и смену знака Венеры."""
    # JPL Horizons: 500@399, QUANTITIES=31, STEP_SIZE=1 m, линейная интерполяция.
    calendar = station_calendar(reference - timedelta(days=3))
    event, = [entry for entry in calendar.sign_changes if entry.body == body and entry.to_sign == signs[1]]
    assert abs(event.at - reference) < timedelta(minutes=3)
    assert event.retrograde is retrograde
    for delta, expected in zip((-5, 5), signs):
        sky = sky_snapshot(event.at + timedelta(minutes=delta))
        assert next(point.sign for point in sky.positions if point.name == body) == expected


def test_sign_crossings_distinguish_a_double_crossing_from_a_touch():
    """Проверяет разворот между суточными отсчётами у самой границы знака."""
    def longitude(ut):
        """Задаёт разворот немного за нулевой границей знака."""
        return (360.1 - (ut - 0.5) ** 2) % 360

    events = _sign_crossings("Меркурий", longitude, [(0, 359.85), (0.5, 360.1), (1, 359.85)])
    assert [(event.from_sign, event.to_sign, event.retrograde) for event in events] == [
        ("Рыбы", "Овен", False), ("Овен", "Рыбы", True),
    ]
    assert _sign_crossings("Меркурий", longitude, [(0, 359.85), (0.5, 360), (1, 359.85)]) == []


def test_longitude_track_handles_equal_daily_samples_at_zero_degrees():
    """Находит один максимум между равными отсчётами вблизи перехода через 360°."""
    _, stations = longitude_track(lambda ut: (0.1 - (ut - 1.5) ** 2) % 360, 0, 3)
    assert len(stations) == 1 and stations[0].retrograde
    assert abs(stations[0].ut - 1.5) < 1 / 1440
    assert stations[0].longitude % 360 == pytest.approx(0.1, abs=1e-6)


@pytest.mark.parametrize(("start", "reference", "previous_sign", "next_sign"), [
    (datetime(2026, 11, 30, 12, tzinfo=UTC), datetime(2026, 11, 30, 14, 12, 39, tzinfo=UTC), "Лев", "Дева"),
    (datetime(2026, 12, 17, 12, tzinfo=UTC), datetime(2026, 12, 17, 14, 34, 22, tzinfo=UTC), "Рыбы", "Овен"),
])
def test_moon_sign_change_matches_jpl_horizons(start, reference, previous_sign, next_sign):
    """Сверяет обычный переход и границу 360° с минутными долготами JPL."""
    # Horizons: COMMAND=301, CENTER=500@399, QUANTITIES=31, STEP_SIZE=1 m.
    change = sky_snapshot(start).moon_sign_change
    assert change is not None and change.sign == next_sign
    assert abs(change.at - reference) < timedelta(seconds=15)
    before = sky_snapshot(change.at - timedelta(seconds=2))
    after = sky_snapshot(change.at + timedelta(seconds=2))
    assert next(point.sign for point in before.positions if point.name == "Луна") == previous_sign
    assert next(point.sign for point in after.positions if point.name == "Луна") == next_sign
    assert after.moon_sign_change is not None and after.moon_sign_change.sign != next_sign


def test_daylight_matches_usno_and_uses_the_citys_date():
    """Сверяет восход и закат с USNO и проверяет местную дату после полуночи."""
    place = select_birth_place("Новосибирск")
    local_offset = timezone(timedelta(hours=7))
    daylight = daylight_for_place(place, datetime(2026, 11, 30, 19, tzinfo=UTC))
    assert daylight.day == date(2026, 12, 1)
    rise, = daylight.sunrises
    sunset, = daylight.sunsets
    assert rise.utcoffset() == sunset.utcoffset() == timedelta(hours=7)
    # USNO rstt/oneday, 55.02259 N, 82.93175 E, tz=7.
    assert abs(rise - datetime(2026, 12, 1, 9, 29, tzinfo=local_offset)) < timedelta(minutes=1)
    assert abs(sunset - datetime(2026, 12, 1, 17, 5, tzinfo=local_offset)) < timedelta(minutes=1)
    assert daylight.minutes == 456


def test_planet_hours_match_published_city_times_and_handle_no_crossings():
    """Сверяет местные события и обе полярные ситуации без восхода или захода."""
    day = date(2026, 12, 3)
    moment = datetime(2026, 12, 2, 19, tzinfo=UTC)
    daylight = daylight_for_place(select_birth_place("Новосибирск"), moment)
    assert daylight.day == day and len(daylight.planets) == 8
    planets = {item.name: item for item in daylight.planets}
    # В местной таблице timeanddate берём утренний заход из предыдущей ночи.
    expected = {"Меркурий": ("07:57", "16:28"), "Венера": ("05:23", "15:39"), "Сатурн": ("15:04", "03:23")}
    for name, (rise_time, set_time) in expected.items():
        planet = planets[name]
        rise, = planet.rises
        setting, = planet.sets
        for event, clock in ((rise, rise_time), (setting, set_time)):
            assert event.date() == day and event.utcoffset() == timedelta(hours=7)
            assert abs(event - datetime.fromisoformat(f"{day}T{clock}:00+07:00")) < timedelta(minutes=1)
        assert planet.above_all_day is None
    later = daylight_for_place(select_birth_place("Новосибирск"), moment + timedelta(days=1))
    assert later.planets[0].rises[0].date() == day + timedelta(days=1)

    polar = daylight_for_place(select_birth_place("Мурманск"), moment, day)
    polar_planets = {item.name: item for item in polar.planets}
    for name, above in (("Уран", True), ("Плутон", False)):
        assert polar_planets[name].rises == polar_planets[name].sets == ()
        assert polar_planets[name].above_all_day is above


def test_twilight_matches_published_local_times_for_three_solar_altitudes():
    """Сверяет шесть переходов и их принадлежность местной дате."""
    moment = datetime(2026, 11, 30, 19, tzinfo=UTC)
    daylight = daylight_for_place(select_birth_place("Новосибирск"), moment)
    # Гражданские сумерки по USNO rstt/oneday, остальные по timeanddate за 1 декабря 2026.
    expected = [(-6, "08:45", "17:49"), (-12, "07:58", "18:35"), (-18, "07:14", "19:19")]
    assert [band.altitude for band in daylight.twilight] == [row[0] for row in expected]
    for band, (_, morning, evening) in zip(daylight.twilight, expected, strict=True):
        dawn, = band.dawns
        dusk, = band.dusks
        for actual, display in ((dawn, morning), (dusk, evening)):
            reference = datetime.fromisoformat(f"2026-12-01T{display}:00+07:00")
            assert actual.date() == date(2026, 12, 1)
            assert actual.utcoffset() == timedelta(hours=7)
            assert abs(actual - reference) < timedelta(minutes=1)
    assert daylight.twilight[0].dawns[0] < daylight.sunrises[0]
    assert daylight.twilight[0].dusks[0] > daylight.sunsets[0]


def test_daylight_counts_polar_day_and_night_without_crossings():
    """Отличает полярный день от полярной ночи без вымышленных событий."""
    place = select_birth_place("Мурманск")
    moment = datetime(2026, 12, 1, tzinfo=UTC)
    summer = daylight_for_place(place, moment, date(2026, 6, 21))
    winter = daylight_for_place(place, moment, date(2026, 12, 21))
    assert summer.minutes == 1440 and winter.minutes == 0
    assert summer.sunrises == summer.sunsets == winter.sunrises == winter.sunsets == ()
    assert all(not band.dawns and not band.dusks for band in summer.twilight)
    assert all(band.dawns and band.dusks for band in winter.twilight)


def test_moonrise_and_moonset_use_local_civil_day_and_match_usno():
    """Сверяет обычный день и местные сутки, на которые не приходится восход Луны."""
    moment = datetime(2026, 11, 30, 21, tzinfo=UTC)
    novosibirsk = daylight_for_place(select_birth_place("Новосибирск"), moment)
    murmansk = daylight_for_place(select_birth_place("Мурманск"), moment)
    assert novosibirsk.day == murmansk.day == date(2026, 12, 1)
    rise, = novosibirsk.moonrises
    setting, = novosibirsk.moonsets
    local = timezone(timedelta(hours=7))
    # USNO rstt/oneday, 55.02259 N, 82.93175 E, tz=7.
    assert rise.utcoffset() == setting.utcoffset() == timedelta(hours=7)
    assert abs(rise - datetime(2026, 12, 1, 0, 5, tzinfo=local)) < timedelta(minutes=1)
    assert abs(setting - datetime(2026, 12, 1, 14, 8, tzinfo=local)) < timedelta(minutes=1)
    assert murmansk.moonrises == ()
    polar_setting, = murmansk.moonsets
    # USNO rstt/oneday, 68.97917 N, 33.09251 E, tz=3.
    assert abs(polar_setting - datetime.fromisoformat("2026-12-01T13:56:00+03:00")) < timedelta(minutes=1)


async def test_miniapp_sky_is_current_without_telegram_identity(session, seeded_bot):
    """Проверяет свежесть календаря и изоляцию личных разделов."""
    app = create_app()

    async def test_session():
        """Передаёт маршруту базу из тестовой фикстуры."""
        yield session

    app.dependency_overrides[get_session] = test_session
    before = datetime.now(UTC)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://local") as client:
        response = await client.get(f"/miniapp/{seeded_bot.id}/sky")
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        data = response.json()
        assert before <= datetime.fromisoformat(data["calculated_at"]) <= datetime.now(UTC)
        assert 0 <= data["illuminated_percent"] <= 100
        assert 350_000 <= data["moon_distance_km"] <= 410_000
        assert data["moon_distance_km"] % 100 == 0
        assert len(data["events"]) == 4
        assert len(data["positions"]) == 10
        assert all(0 <= item["longitude"] < 360 for item in data["positions"])
        assert data["source"].startswith("Astronomy Engine")
        assert data["daylight"] is None
        assert data["horizon"] == []
        assert datetime.fromisoformat(data["moon_sign_change"]["at"]) > datetime.fromisoformat(data["calculated_at"])

        from_date = await client.get(f"/miniapp/{seeded_bot.id}/sky", params={"on": "2026-11-30"})
        later = await client.get(f"/miniapp/{seeded_bot.id}/sky", params={"on": "2026-12-10"})
        assert from_date.status_code == later.status_code == 200
        assert from_date.headers["Cache-Control"] == "no-store"
        assert datetime.fromisoformat(from_date.json()["calculated_at"]) == datetime(2026, 11, 30, 12, tzinfo=UTC)
        assert from_date.json()["events"][0]["name"] == "Последняя четверть"
        assert from_date.json()["moon_sign_change"]["sign"] == "Дева"
        assert later.json()["events"][0]["name"] == "Первая четверть"
        assert from_date.json()["positions"] != later.json()["positions"]
        assert from_date.json()["moon_distance_km"] != later.json()["moon_distance_km"]
        motion = {item["name"]: item["retrograde"] for item in from_date.json()["positions"]}
        assert motion["Уран"] is True and motion["Меркурий"] is False and motion["Луна"] is None
        evening = await client.get(f"/miniapp/{seeded_bot.id}/sky", params={"on": "2026-11-30", "at": "23:30"})
        assert evening.status_code == 200
        assert evening.json()["calculated_at"] == "2026-11-30T23:30:00Z"
        assert evening.json()["local_calculated_at"] is None
        assert evening.json()["positions"] != from_date.json()["positions"]
        for params in ({"at": "12:00"}, {"on": "2026-11-30", "at": "24:00"},
                       {"on": "2026-11-30", "at": "12:60"},
                       {"on": "2026-11-30", "at": "14:00", "utc_offset_seconds": 3600}):
            assert (await client.get(f"/miniapp/{seeded_bot.id}/sky", params=params)).status_code == 422
        for valid in ("1900-01-01", "2028-02-29", "2100-12-31"):
            assert (await client.get(f"/miniapp/{seeded_bot.id}/sky", params={"on": valid})).status_code == 200
        for invalid in ("1899-12-31", "2101-01-01", "2026-02-29", "1.12.2026", "0", ""):
            assert (await client.get(f"/miniapp/{seeded_bot.id}/sky", params={"on": invalid})).status_code == 422

        assert (await client.get(f"/miniapp/{seeded_bot.id}/account")).status_code == 401
        assert (await client.get(f"/miniapp/{seeded_bot.id + 100}/sky")).status_code == 404


async def test_miniapp_daylight_resolves_city_choices_without_an_account(session, seeded_bot):
    """Позволяет выбрать регион и защищает расчёт от подмены населённого пункта."""
    app = create_app()

    async def test_session():
        """Передаёт маршруту сессию из изолированной фикстуры."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}/sky"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        params = {"city": "Советск", "on": "2026-12-01"}
        ambiguous = await client.get(path, params=params)
        assert ambiguous.status_code == 422
        assert ambiguous.headers["Cache-Control"] == "no-store"
        choice = next(place for place in ambiguous.json()["places"] if "Калининград" in place["label"])
        response = await client.get(path, params={**params, "place_id": choice["id"]})
        assert response.status_code == 200
        snapshot = response.json()
        assert snapshot["place_id"] == choice["id"]
        daylight = snapshot["daylight"]
        assert daylight["city"] == choice["label"] and daylight["day"] == params["on"]
        assert datetime.fromisoformat(daylight["sunrises"][0]).utcoffset() == timedelta(hours=2)
        for instant in [*daylight["moonrises"], *daylight["moonsets"]]:
            assert instant.startswith("2026-12-01T") and instant.endswith("+02:00")
        assert [band["altitude"] for band in daylight["twilight"]] == [-6, -12, -18]
        for band in daylight["twilight"]:
            dawn, = band["dawns"]
            dusk, = band["dusks"]
            assert all(instant.startswith("2026-12-01T") and instant.endswith("+02:00") for instant in (dawn, dusk))
        assert len(daylight["planets"]) == 8
        for planet in daylight["planets"]:
            assert all(
                instant.startswith("2026-12-01T") and instant.endswith("+02:00")
                for instant in (*planet["rises"], *planet["sets"])
            )
        polar = await client.get(path, params={"city": "Мурманск", "on": "2026-12-01"})
        assert polar.status_code == 200
        assert polar.json()["daylight"]["moonrises"] == []
        assert polar.json()["daylight"]["moonsets"][0].startswith("2026-12-01T13:55")
        assert (await client.get(path, params={"city": "Новосибирск", "place_id": choice["id"]})).status_code == 422
        skipped = await client.get(path, params={"city": "Apia, Samoa", "on": "2011-12-30"})
        assert skipped.status_code == 422 and "местной даты" in skipped.json()["detail"]


async def test_miniapp_sky_uses_historical_local_time_and_lets_user_resolve_clock_changes(session, seeded_bot):
    """Проверяет сдвиг даты UTC и оба момента в час, который встречался дважды."""
    app = create_app()

    async def test_session():
        """Передаёт маршруту сессию из изолированной фикстуры."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}/sky"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        local = await client.get(path, params={"city": "Новосибирск", "on": "2026-12-01", "at": "00:25"})
        assert local.status_code == 200
        assert local.json()["calculated_at"] == "2026-11-30T17:25:00Z"
        assert local.json()["local_calculated_at"] == "2026-12-01T00:25:00+07:00"
        assert local.json()["daylight"]["day"] == "2026-12-01"
        utc = await client.get(path, params={"on": "2026-11-30", "at": "17:25"})
        assert utc.json()["positions"] == local.json()["positions"]
        assert local.json()["horizon"] and not utc.json()["horizon"]

        repeat = {"city": "Berlin, Germany", "on": "2026-10-25", "at": "02:30"}
        ambiguous = await client.get(path, params=repeat)
        assert ambiguous.status_code == 422 and ambiguous.headers["Cache-Control"] == "no-store"
        assert [choice["seconds"] for choice in ambiguous.json()["utc_offsets"]] == [7200, 3600]
        earlier = await client.get(path, params={**repeat, "utc_offset_seconds": 7200})
        later = await client.get(path, params={**repeat, "utc_offset_seconds": 3600})
        assert earlier.json()["calculated_at"] == "2026-10-25T00:30:00Z"
        assert later.json()["calculated_at"] == "2026-10-25T01:30:00Z"
        reopened = await client.get(path, params={
            **repeat, "utc_offset_seconds": 3600, "place_id": later.json()["place_id"],
        })
        assert reopened.json() == later.json()
        assert earlier.json()["positions"] != later.json()["positions"]
        assert earlier.json()["horizon"] != later.json()["horizon"]
        assert earlier.json()["daylight"] == later.json()["daylight"]
        wrong_offset = await client.get(path, params={**repeat, "utc_offset_seconds": 0})
        assert wrong_offset.status_code == 422
        assert "смещение UTC не подходит" in wrong_offset.json()["detail"]
        skipped = await client.get(path, params={**repeat, "on": "2026-03-29"})
        assert skipped.status_code == 422 and not skipped.json()["utc_offsets"]
        assert "Такого местного времени не было" in skipped.json()["detail"]


def test_lunar_month_groups_phases_by_local_date_and_handles_skipped_days():
    """Проверяет переход события через границу месяца при смене пояса."""
    novosibirsk = ZoneInfo("Asia/Novosibirsk")
    west = ZoneInfo("Etc/GMT+12")
    december = lunar_month(2026, 12, novosibirsk)
    assert len(december.days) == 31
    assert all(0 <= day.illuminated_percent <= 100 for day in december.days)
    assert all(day.sign for day in december.days)
    assert december.events[0].name == "Последняя четверть"
    assert december.events[0].at.astimezone(novosibirsk).day == 1
    assert len(december.events) == 5
    reference = datetime(2026, 12, 1, 6, 8, tzinfo=UTC)
    assert abs(december.events[0].at - reference) < timedelta(minutes=2)
    assert abs(lunar_month(2026, 11, west).events[-1].at - december.events[0].at) < timedelta(seconds=1)
    assert len(lunar_month(2026, 12, west).events) == 4
    first_change = december.sign_changes[0]
    assert first_change.sign == "Весы"
    assert first_change.at.date() == date(2026, 12, 2)
    assert first_change.at.astimezone(novosibirsk).date() == date(2026, 12, 3)
    assert [day.sign for day in december.days[1:3]] == ["Дева", "Весы"]
    assert len(december.sign_changes) == 13
    moments = [event.at for event in december.sign_changes]
    assert moments == sorted(set(moments))
    aries = next(event for event in december.sign_changes if event.sign == "Овен")
    for offset, sign in ((-1, "Рыбы"), (1, "Овен")):
        sky = sky_snapshot(aries.at + timedelta(minutes=offset))
        assert next(position.sign for position in sky.positions if position.name == "Луна") == sign
    apia = lunar_month(2011, 12, ZoneInfo("Pacific/Apia"))
    assert [day.day for day in apia.days if not day.phase] == [date(2011, 12, 30)]
    assert apia.days[29].sign is None
    assert all(event.at.astimezone(ZoneInfo("Pacific/Apia")).day != 30 for event in apia.sign_changes)
    assert len(lunar_month(2028, 2, novosibirsk).days) == 29


async def test_miniapp_moon_calendar_exports_same_instants_and_stable_uids(session, seeded_bot):
    """Сопоставляет JSON и выгрузку по местным датам без учётной записи."""
    app = create_app()

    async def test_session():
        """Передаёт маршруту тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}/sky/moon"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        params = {"month": "2026-12", "timezone": "America/New_York"}
        response = await client.get(path, params=params)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        calendar = response.json()
        assert calendar["month"] == "2026-12" and calendar["timezone"] == params["timezone"]
        assert len(calendar["days"]) == 31 and len(calendar["events"]) == 5
        assert calendar["events"][1]["at"].startswith("2026-12-08T19:52")
        assert calendar["days"][2]["sign"] == "Весы"
        assert calendar["sign_changes"][0]["sign"] == "Весы"
        first_change = datetime.fromisoformat(calendar["sign_changes"][0]["at"])
        assert first_change.date() == date(2026, 12, 2)
        assert first_change.utcoffset() == timedelta(hours=-5)
        assert abs(first_change - lunar_month(2026, 12, ZoneInfo("UTC")).sign_changes[0].at) < timedelta(seconds=1)
        moments = [datetime.fromisoformat(event["at"]).astimezone(UTC) for event in calendar["events"]]
        export = await client.get(path, params={**params, "format": "ics"})
        assert export.status_code == 200 and export.headers["content-type"].startswith("text/calendar")
        assert export.headers["access-control-allow-origin"] == "https://web.telegram.org"
        assert export.headers["content-disposition"] == 'attachment; filename="astro-ai-moon-2026-12.ics"'
        assert [line for line in export.text.splitlines() if line.startswith("DTSTART:")] == [
            moment.strftime("DTSTART:%Y%m%dT%H%M%SZ") for moment in moments
        ]
        earlier_zone = await client.get(path, params={"month": "2026-11", "timezone": "Etc/GMT+12", "format": "ics"})
        uid = [line for line in export.text.splitlines() if line.startswith("UID:")]
        assert len(uid) == len(set(uid)) == 5 and uid[0] in earlier_zone.text
        for invalid in ({"timezone": "Unknown/Zone"}, {"month": "2026-13"}, {"month": "2101-01"}):
            assert (await client.get(path, params={**params, **invalid})).status_code == 422
        assert (await client.get(f"/miniapp/{seeded_bot.id + 100}/sky/moon", params=params)).status_code == 404


async def test_telegram_sky_links_to_calendar_only_in_private_chat(monkeypatch):
    """Проверяет кнопку Mini App в личном чате и обычный ответ в группе."""
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example.com")
    answer = AsyncMock()
    message = SimpleNamespace(chat=SimpleNamespace(type="private"), answer=answer)
    await show_sky(message, bot_id=7)
    assert "Следующая смена знака Луны" in answer.await_args.args[0]
    calendar, local_sky = answer.await_args.kwargs["reply_markup"].inline_keyboard
    assert calendar[0].web_app.url == "https://astro.example.com/miniapp/7?view=moon"
    assert local_sky[0].web_app.url == "https://astro.example.com/miniapp/7?view=sky"
    await show_sky(message, bot_id=7, moment=datetime(2026, 12, 10, 7, 27, tzinfo=UTC))
    _, dated_sky = answer.await_args.kwargs["reply_markup"].inline_keyboard
    assert dated_sky[0].web_app.url == "https://astro.example.com/miniapp/7?view=sky&on=2026-12-10&at=07%3A27"
    message.chat.type = "group"
    await show_sky(message, bot_id=7)
    assert answer.await_args.kwargs["reply_markup"] is None


async def test_telegram_sky_command_calculates_the_requested_date_and_time(monkeypatch):
    """Проверяет даты и ошибки команды через диспетчер без внешних вызовов."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    client = Bot(token="123456:test-sky", session=transport)
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router())
    dispatcher.include_router(build_start_router())
    state = dispatcher.fsm.get_context(bot=client, chat_id=1203, user_id=1203)
    await state.set_state("profile:draft")
    await state.set_data({"note": "Черновик"})
    cases = (
        ("/sky 01.12.2026", "01.12.2026, 12:00 UTC", "162,34°"),
        ("/sky 2026-12-04", "04.12.2026, 12:00 UTC", "До Луны около 392\u202f600 км от центра Земли."),
        ("/sky 2026-12-02", "02.12.2026, 12:00 UTC", "175,61°"),
        ("/sky 2026-11-04", "Меркурий · Скорпион · 222,31° · ретроградное движение",
         "При ретроградном движении видимая с Земли долгота планеты уменьшается."),
        ("/sky 2026-12-01 8:45 PM", "01.12.2026, 20:45 UTC", "Небо на выбранную дату"),
        ("/sky 2101-01-01", "Выбери дату с 1900 по 2100 год.", "/sky 01.12.2026 15:30"),
        ("/sky 31.02.2026", "Выбери существующую дату.", "/sky 01.12.2026 15:30"),
        ("/sky 2026-12-01 27:99", "Проверь время.", "/sky 01.12.2026 15:30"),
        ("/start sky_20261201_1200", "01.12.2026, 12:00 UTC", "162,34°"),
        ("/start sky_20261201_2460", "Не получилось открыть эту дату", "/sky 01.12.2026 15:30"),
        ("/start sky_21010101_1200", "Не получилось открыть эту дату", "/sky 01.12.2026 15:30"),
    )
    try:
        for number, (command, *expected) in enumerate(cases, 1):
            update = Update.model_validate({
                "update_id": number,
                "message": {
                    "message_id": number, "date": 1796126400, "text": command,
                    "chat": {"id": 1203, "type": "private"},
                    "from": {"id": 1203, "first_name": "Тест", "is_bot": False},
                    "entities": [{"type": "bot_command", "offset": 0, "length": len(command.split()[0])}],
                },
            }, context={"bot": client})
            await dispatcher.feed_update(client, update, bot_id=7, session=None)
            method = requests.await_args.args[1]
            assert all(part in method.text for part in expected), method.text
            assert method.reply_markup is None
        assert requests.await_count == len(cases)
        assert await state.get_state() == "profile:draft"
        assert await state.get_data() == {"note": "Черновик"}
    finally:
        await client.session.close()


def test_sky_pdf_link_depends_on_purchase_channel(monkeypatch):
    """Проверяет минуту через границу суток, стабильность Telegram и HTTPS веб-заказа."""
    monkeypatch.setattr(settings, "base_url", "https://shop.example")
    monkeypatch.setattr(settings, "miniapp_public_url", "https://test-one.example")
    bot = SimpleNamespace(id=7, telegram_username="astrology_test_bot")
    moment = "2026-12-11T00:03:50+07:00"
    telegram_href = report_sky_event_url(bot, moment)
    assert telegram_href == "https://t.me/astrology_test_bot?start=sky_20261210_1703"
    assert parse_sky_start(telegram_href.split("start=")[1]) == datetime(2026, 12, 10, 17, 3, tzinfo=UTC)
    assert report_sky_event_url(bot, moment, web=True) == "https://shop.example/miniapp/7?view=sky&on=2026-12-10&at=17%3A03"
    monkeypatch.setattr(settings, "miniapp_public_url", "https://test-two.example")
    assert report_sky_event_url(bot, moment) == telegram_href


def test_sky_year_matches_season_and_eclipse_references():
    """Сверяет расчёты UTC с данными USNO и NASA и проверяет границы диапазона."""
    calendar = sky_year(2027)
    seasons = [event.at for event in calendar.events if event.kind == "season"]
    # https://aa.usno.navy.mil/api/seasons?year=2027
    references = (
        datetime(2027, 3, 20, 20, 25, tzinfo=UTC), datetime(2027, 6, 21, 14, 11, tzinfo=UTC),
        datetime(2027, 9, 23, 6, 2, tzinfo=UTC), datetime(2027, 12, 22, 2, 42, tzinfo=UTC),
    )
    assert len(seasons) == len(references)
    assert all(abs(actual - reference) < timedelta(minutes=1) for actual, reference in zip(seasons, references))
    solar = [event.at for event in calendar.events if event.kind == "solar_eclipse"]
    lunar = [event.at for event in calendar.events if event.kind == "lunar_eclipse"]
    assert [at.date() for at in solar] == [date(2027, 2, 6), date(2027, 8, 2)]
    assert [at.date() for at in lunar] == [date(2027, 2, 20), date(2027, 7, 18), date(2027, 8, 17)]
    # https://eclipse.gsfc.nasa.gov/SEbeselm/SEbeselm2001/SE2027Aug02Tbeselm.html
    assert abs(solar[1] - datetime(2027, 8, 2, 10, 6, 37, tzinfo=UTC)) < timedelta(seconds=10)
    for year in (1900, 2026, 2100):
        moments = [event.at for event in sky_year(year).events]
        assert moments == sorted(set(moments)) and all(moment.year == year for moment in moments)
    with pytest.raises(ValueError):
        sky_year(2101)


def test_sky_year_oppositions_use_apparent_longitudes():
    """Сверяет местоположение планет на момент противостояния и учитывает годы без события."""
    events = {event.name: event.at for event in sky_year(2027).events if event.kind == "opposition"}
    assert len(events) == 5
    # JPL Horizons: пересечение 180° по величине 31, центр 500@399, шаг одна минута.
    references = {
        "Противостояние Марса": datetime(2027, 2, 19, 15, 50, 55, tzinfo=UTC),
        "Противостояние Юпитера": datetime(2027, 2, 11, 0, 28, 48, tzinfo=UTC),
    }
    for name, reference in references.items():
        assert abs(events[name] - reference) < timedelta(seconds=90)
    assert events["Противостояние Урана"].date() == date(2027, 11, 30)
    for planet, name in (
        ("Марс", "Марса"), ("Юпитер", "Юпитера"), ("Сатурн", "Сатурна"),
        ("Уран", "Урана"), ("Нептун", "Нептуна"),
    ):
        snapshot = sky_snapshot(events[f"Противостояние {name}"])
        positions = {position.name: position.longitude for position in snapshot.positions}
        assert (positions["Солнце"] - positions[planet]) % 360 == pytest.approx(180, abs=0.0001)
    assert all(event.name != "Противостояние Марса" for event in sky_year(2026).events)


def test_sky_year_morning_and_evening_elongations_match_naoj():
    """Сверяет семь событий с часовой таблицей Национальной обсерватории Японии."""
    events = [event for event in sky_year(2026).events if event.kind == "elongation"]
    # https://eco.mtk.nao.ac.jp/cgi-bin/koyomi/cande/phenomena_fy_en.cgi?year=2026
    # Переводим указанное обсерваторией время UTC+9 в UTC.
    references = (
        (2, 19, 18, "Меркурий", "18,1° к востоку"),
        (4, 3, 22, "Меркурий", "27,8° к западу"),
        (6, 15, 20, "Меркурий", "24,5° к востоку"),
        (8, 2, 8, "Меркурий", "19,5° к западу"),
        (8, 15, 6, "Венера", "45,9° к востоку"),
        (10, 12, 10, "Меркурий", "25,2° к востоку"),
        (11, 20, 23, "Меркурий", "19,6° к западу"),
    )
    assert len(events) == len(references)
    for event, (month, day, hour, name, angle) in zip(events, references, strict=True):
        reference = datetime(2026, month, day, hour, tzinfo=UTC)
        assert abs(event.at - reference) < timedelta(hours=1)
        assert event.name.startswith(name)
        assert event.detail.startswith(angle)


def test_local_solar_calendar_uses_place_time_and_horizon():
    """Сверяет местный максимум в Тарифе и различает видимость и тип для разных городов."""
    tarifa = local_solar_calendar(2027, select_birth_place("Tarifa, Испания"))
    february, august = tarifa.events
    assert tarifa.timezone == "Europe/Madrid" and february.at.date() == date(2027, 2, 6)
    assert february.name == "Частное солнечное затмение" and not february.sun_above_horizon
    assert august.name == "Полное солнечное затмение"
    assert august.sun_above_horizon and august.obscuration_percent == 100
    # https://eclipsescdn.ign.es/eclipse-total-sol-de-2-de-agosto-2027.html
    ign = datetime(2027, 8, 2, 10, 47, 29, tzinfo=ZoneInfo("Europe/Madrid"))
    assert abs(august.at - ign) < timedelta(seconds=30)
    assert august.at.utcoffset() == timedelta(hours=2)
    paris, = local_solar_calendar(2027, select_birth_place("Paris, Франция")).events
    assert paris.name == "Частное солнечное затмение" and 50 < paris.obscuration_percent < 52
    assert not local_solar_calendar(2027, select_birth_place("Новосибирск")).events


async def test_miniapp_year_calendar_resolves_city_without_profile(session, seeded_bot):
    """Отдаёт календарь без анкеты, обрабатывает одноимённые города и оставляет общую выгрузку."""
    app = create_app()

    async def test_session():
        """Передаёт маршруту тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}/sky/year"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        response = await client.get(path, params={"year": 2027, "city": "Tarifa"})
        assert response.status_code == 422
        cities = response.json()["places"]
        assert len(cities) >= 2
        city_id = next(city["id"] for city in cities if "Испания" in city["label"])
        response = await client.get(path, params={"year": 2027, "city": "Tarifa", "place_id": city_id})
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        selected = response.json()
        assert selected["local_solar"]["timezone"] == "Europe/Madrid"
        assert selected["local_solar"]["events"][1]["at"].endswith("+02:00")
        default = (await client.get(path, params={"year": 2027})).json()
        assert default["local_solar"] is None and default["events"] == selected["events"]
        assert (await client.get(path, params={"year": 2027, "place_id": city_id})).status_code == 422
        wrong_place = await client.get(path, params={"year": 2027, "city": "Новосибирск", "place_id": city_id})
        assert wrong_place.status_code == 422
        export = await client.get(path, params={"year": 2027, "format": "ics"})
        assert export.text.count("BEGIN:VEVENT") == len(default["events"])


async def test_sky_year_miniapp_and_telegram_export_the_same_events(session, seeded_bot, monkeypatch):
    """Проверяет общедоступный маршрут, команду и файл с одними расчётными датами."""
    app = create_app()

    async def test_session():
        """Передаёт маршруту тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}/sky/year"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        response = await client.get(path, params={"year": 2027})
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        calendar = response.json()
        assert calendar["year"] == 2027 and len(calendar["events"]) == 21
        assert sum(event["kind"] == "opposition" for event in calendar["events"]) == 5
        assert sum(event["kind"] == "elongation" for event in calendar["events"]) == 7
        venus = next(event for event in calendar["events"] if event["name"].startswith("Венера"))
        assert "47,0° к западу от Солнца. Ищи перед восходом." == venus["detail"]
        assert calendar["source"].startswith("Astronomy Engine")
        export = await client.get(path, params={"year": 2027, "format": "ics"})
        assert export.status_code == 200 and export.headers["content-type"].startswith("text/calendar")
        assert export.headers["content-disposition"] == 'attachment; filename="astro-ai-sky-2027.ics"'
        assert export.headers["access-control-allow-origin"] == "https://web.telegram.org"
        event_lines = [line for line in export.text.splitlines() if line.startswith(("UID:", "DTSTART:"))]
        assert event_lines[1::2] == [
            datetime.fromisoformat(event["at"]).strftime("DTSTART:%Y%m%dT%H%M%SZ") for event in calendar["events"]
        ]
        assert len(set(event_lines[::2])) == len(calendar["events"])
        mars_event = next(
            event for event in export.text.split("BEGIN:VEVENT") if "SUMMARY:Противостояние Марса" in event
        )
        assert "180°" in mars_event.replace("\r\n ", "")
        assert "затмений" not in mars_event
        venus_event = next(event for event in export.text.split("BEGIN:VEVENT") if "SUMMARY:Венера" in event)
        assert venus["detail"] in venus_event.replace("\r\n ", "").replace(r"\,", ",")
        same_day = await client.get(path, params={"year": 2010, "format": "ics"})
        same_day_events = [
            event for event in same_day.text.split("BEGIN:VEVENT")
            if "DTSTART:20100921T" in event and "SUMMARY:Противостояние" in event
        ]
        assert len(same_day_events) == 2
        same_day_uids = {
            line for event in same_day_events for line in event.splitlines() if line.startswith("UID:")
        }
        assert len(same_day_uids) == 2
        assert (await client.get(path, params={"year": 2101})).status_code == 422
        assert (await client.get(f"/miniapp/{seeded_bot.id + 100}/sky/year", params={"year": 2027})).status_code == 404

    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    client = Bot(token="123456:test-sky", session=transport)
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router())
    user = {"id": 1203, "first_name": "Тест", "is_bot": False}
    message = {"message_id": 1, "date": 1796126400, "chat": {"id": 1203, "type": "private"}, "from": user}
    try:
        for update_id, arg, expected in ((1, "2101", "Укажи год"), (2, "2027", "События неба · 2027")):
            update = Update.model_validate({"update_id": update_id, "message": {
                **message, "text": f"/skyyear {arg}", "entities": [{"type": "bot_command", "offset": 0, "length": 8}],
            }}, context={"bot": client})
            await dispatcher.feed_update(client, update, bot_id=7)
            assert expected in requests.await_args.args[1].text
        reply = requests.await_args.args[1]
        assert "02.08 · 10:07 · Солнечное затмение" in reply.text
        assert "19.02 · 15:52 · Противостояние Марса" in reply.text
        assert f"03.01 · 17:56 · {venus['name']}\n{venus['detail']}" in reply.text
        download = reply.reply_markup.inline_keyboard[0][0].callback_data
        pressed = Update.model_validate({"update_id": 3, "callback_query": {
            "id": "sky-year", "from": user, "message": message, "chat_instance": "private", "data": download,
        }}, context={"bot": client})
        await dispatcher.feed_update(client, pressed, bot_id=7)
        document = requests.await_args.args[1].document
        assert document.filename == "astro-ai-sky-2027.ics"
        assert [line for line in document.data.decode().splitlines() if line.startswith(("UID:", "DTSTART:"))] == event_lines
    finally:
        await client.session.close()


async def test_planet_stations_miniapp_and_telegram_share_calendar(session, seeded_bot, monkeypatch):
    """Проверяет время начала, пустое окно, недопустимые даты и одинаковый файл в двух интерфейсах."""
    app = create_app()

    async def test_session():
        """Передаёт маршруту общедоступного календаря тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}/sky/stations"
    after = "2026-12-02T07:00:00+07:00"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        response = await client.get(path, params={"after": after})
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        calendar = response.json()
        assert calendar["start"] == "2026-12-02T00:00:00Z" and calendar["end"] == "2027-01-01T00:00:00Z"
        assert [event["planet"] for event in calendar["events"]] == ["Сатурн", "Нептун", "Юпитер"]
        assert [(event["body"], event["to_sign"]) for event in calendar["sign_changes"]] == [
            ("Венера", "Скорпион"), ("Меркурий", "Стрелец"), ("Солнце", "Козерог"), ("Меркурий", "Козерог"),
        ]
        export = await client.get(path, params={"after": after, "format": "ics"})
        assert export.status_code == 200 and export.headers["content-type"].startswith("text/calendar")
        assert export.headers["access-control-allow-origin"] == "https://web.telegram.org"
        assert export.headers["content-disposition"] == 'attachment; filename="astro-ai-planet-stations.ics"'
        lines = [line for line in export.text.splitlines() if line.startswith(("UID:", "DTSTART:"))]
        assert lines[1::2] == [
            datetime.fromisoformat(event["at"]).strftime("DTSTART:%Y%m%dT%H%M%SZ") for event in calendar["events"]
        ]
        overlap = await client.get(path, params={"after": "2026-12-03T00:00:00Z", "format": "ics"})
        assert [line for line in overlap.text.splitlines() if line.startswith(("UID:", "DTSTART:"))] == lines
        empty = await client.get(path, params={"after": "2026-08-01T00:00:00Z"})
        assert empty.status_code == 200 and empty.json()["events"] == []
        assert (await client.get(path, params={"after": "2026-12-02T00:00:00"})).status_code == 422
        assert (await client.get(path, params={"after": "1899-12-31T00:00:00Z"})).status_code == 422

    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    client = Bot(token="123456:test-stations", session=transport)
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router())
    user = {"id": 1203, "first_name": "Тест", "is_bot": False}
    message = {"message_id": 1, "date": 1796126400, "chat": {"id": 1203, "type": "private"}, "from": user}
    try:
        command = Update.model_validate({"update_id": 1, "message": {
            **message, "text": "/stations 02.12.2026",
            "entities": [{"type": "bot_command", "offset": 0, "length": 9}],
        }}, context={"bot": client})
        await dispatcher.feed_update(client, command, bot_id=7)
        reply = requests.await_args.args[1]
        assert "Юпитер · начало ретроградного движения" in reply.text
        callback = Update.model_validate({"update_id": 2, "callback_query": {
            "id": "station-export", "from": user, "message": message, "chat_instance": "private",
            "data": reply.reply_markup.inline_keyboard[0][0].callback_data,
        }}, context={"bot": client})
        await dispatcher.feed_update(client, callback, bot_id=7)
        document = requests.await_args.args[1].document
        assert document.filename == "astro-ai-planet-stations.ics"
        assert [line for line in document.data.decode().splitlines() if line.startswith(("UID:", "DTSTART:"))] == lines
    finally:
        await client.session.close()
