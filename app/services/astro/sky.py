"""Положения небесных тел, ближайшие лунные фазы и смена знака Луны."""

from calendar import monthrange
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from itertools import islice
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from astronomy import (
    Body,
    Direction,
    EclipticGeoMoon,
    Equator,
    Horizon,
    Illumination,
    KM_PER_AU,
    MoonPhase,
    NextMoonQuarter,
    Observer,
    Refraction,
    SearchAltitude,
    SearchMoonQuarter,
    SearchRiseSet,
    Time,
)

from app.services.astro.chart import zodiac_position
from app.services.astro.local_birth_time import birth_day_utc
from app.services.astro.locations import BirthPlace
from app.services.astro.positions import (
    PLANETS,
    SOURCE,
    body_longitudes,
    next_moon_sign_boundary,
    planet_calculation,
    planet_retrograde_status,
)

_QUARTERS = ("Новолуние", "Первая четверть", "Полнолуние", "Последняя четверть")
_QUARTER_ICONS = ("🌑", "🌓", "🌕", "🌗")
_TWILIGHT_ALTITUDES = (-6, -12, -18)
_PHASES = (
    ("🌒", "Растущий серп"),
    ("🌔", "Растущая Луна"),
    ("🌖", "Убывающая Луна"),
    ("🌘", "Убывающий серп"),
)


@dataclass(frozen=True)
class LunarEvent:
    """Одна основная фаза и момент её наступления в UTC."""

    name: str
    at: datetime
    icon: str


@dataclass(frozen=True)
class MoonSignChange:
    """Момент входа Луны в следующий сектор тропического зодиака."""

    sign: str
    at: datetime


@dataclass(frozen=True)
class LunarDay:
    """Снимок Луны на местный полдень, если календарная дата существовала."""

    day: date
    phase: str | None = None
    icon: str | None = None
    illuminated_percent: float | None = None
    sign: str | None = None


@dataclass(frozen=True)
class LunarMonth:
    """Дневные снимки, основные фазы и смены знака Луны за местный месяц."""

    days: tuple[LunarDay, ...]
    events: tuple[LunarEvent, ...]
    sign_changes: tuple[MoonSignChange, ...]


@dataclass(frozen=True)
class SkyPosition:
    """Долгота и знак небесного тела, признак ретроградности для планет и Плутона."""

    name: str
    sign: str
    longitude: float
    retrograde: bool | None = None


@dataclass(frozen=True, slots=True)
class Twilight:
    """Переходы через заданную высоту центра Солнца за местные сутки."""

    altitude: int
    dawns: tuple[datetime, ...]
    dusks: tuple[datetime, ...]


@dataclass(frozen=True, slots=True)
class PlanetDay:
    """Местные восходы и заходы за сутки, включая дни без пересечений."""

    name: str
    rises: tuple[datetime, ...]
    sets: tuple[datetime, ...]
    above_all_day: bool | None = None


@dataclass(frozen=True)
class Daylight:
    """События у горизонта и световой день за местные сутки."""

    city: str
    day: date
    sunrises: tuple[datetime, ...]
    sunsets: tuple[datetime, ...]
    minutes: int
    moonrises: tuple[datetime, ...] = ()
    moonsets: tuple[datetime, ...] = ()
    twilight: tuple[Twilight, ...] = ()
    planets: tuple[PlanetDay, ...] = ()


@dataclass(frozen=True, slots=True)
class HorizonPosition:
    """Направление от севера и угловая высота центра объекта в градусах."""

    name: str
    azimuth: float
    altitude: float


@dataclass(frozen=True)
class SkySnapshot:
    """Геоцентрический снимок на один момент и ближайшие основные фазы."""

    calculated_at: datetime
    phase: str
    icon: str
    illuminated_percent: float
    events: tuple[LunarEvent, ...]
    positions: tuple[SkyPosition, ...]
    source: str
    moon_distance_km: int
    moon_sign_change: MoonSignChange | None = None
    daylight: Daylight | None = None
    local_calculated_at: datetime | None = None
    place_id: int | None = None
    horizon: tuple[HorizonPosition, ...] = ()


def parse_sky_day(value: str) -> date:
    """Проверяет календарную дату для снимка неба и личных транзитов."""
    try:
        day = datetime.strptime(value, "%d.%m.%Y").date() if "." in value else date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Выбери существующую дату.") from exc
    if not 1900 <= day.year <= 2100:
        raise ValueError("Выбери дату с 1900 по 2100 год.")
    return day


def sky_event_query(moment: datetime) -> str | None:
    """Формирует ссылку на общие положения по минуте события в UTC."""
    if moment.utcoffset() is None or not 1899 <= moment.year <= 2101:
        return None
    utc = moment.astimezone(UTC)
    if not 1900 <= utc.year <= 2100:
        return None
    return urlencode({"view": "sky", "on": utc.date().isoformat(), "at": utc.strftime("%H:%M")})


def sky_aspect_comparison_query(
    birth_at: datetime, transit_at: datetime, *, natal: str, transit: str,
) -> str | None:
    """Открывает два снимка и выделяет именно точки рассчитанного аспекта."""
    bodies = ("Солнце", "Луна", *PLANETS)
    if natal not in bodies or transit not in bodies:
        return None
    if not (birth_query := sky_event_query(birth_at)) or not sky_event_query(transit_at):
        return None
    second = transit_at.astimezone(UTC)
    comparison = urlencode({
        "compare_on": second.date().isoformat(), "compare_at": second.strftime("%H:%M"),
        "compare_natal": natal, "compare_transit": transit,
    })
    return f"{birth_query}&{comparison}"


def _astronomy_time(moment: datetime) -> Time:
    """Переводит момент UTC в представление Astronomy Engine."""
    return Time.Parse(moment.isoformat().replace("+00:00", "Z"))


def _moon_phase(moment: Time) -> tuple[str, str, float, int]:
    """Определяет четверть цикла, освещённость и расстояние между центрами."""
    icon, name = _PHASES[int(MoonPhase(moment) // 90)]
    moon = Illumination(Body.Moon, moment)
    distance_km = round(moon.geo_dist * KM_PER_AU / 100) * 100
    return icon, name, round(100 * moon.phase_fraction, 1), distance_km


def _moon_quarters(start: Time) -> Iterator[LunarEvent]:
    """Последовательно вычисляет основные фазы, начиная с заданного момента."""
    quarter = SearchMoonQuarter(start)
    while True:
        index = quarter.quarter
        yield LunarEvent(_QUARTERS[index], quarter.time.Utc().replace(tzinfo=UTC), _QUARTER_ICONS[index])
        quarter = NextMoonQuarter(quarter)


def _next_moon_sign_change(start: Time, longitude: float) -> MoonSignChange | None:
    """Ищет ближайшее пересечение границы знака по долготе Луны."""
    result = next_moon_sign_boundary(start, longitude)
    if result is None:
        return None
    crossing, boundary = result
    return MoonSignChange(zodiac_position(boundary)["sign"], crossing.Utc().replace(tzinfo=UTC))


@lru_cache(maxsize=96)
def lunar_month(year: int, month: int, zone: ZoneInfo) -> LunarMonth:
    """Считает снимки на полдень и распределяет точные фазы по местным месяцам."""
    first = date(year, month, 1)
    length = monthrange(year, month)[1]
    following = first + timedelta(days=length)
    start = datetime.combine(first, time.min, zone).astimezone(UTC)
    end = datetime.combine(following, time.min, zone).astimezone(UTC)
    days = []
    for offset in range(length):
        day = first + timedelta(days=offset)
        utc = datetime.combine(day, time(12), zone).astimezone(UTC)
        if utc.astimezone(zone).date() != day:
            days.append(LunarDay(day))
            continue
        moment = _astronomy_time(utc)
        icon, phase, light, _ = _moon_phase(moment)
        sign = zodiac_position(EclipticGeoMoon(moment).lon)["sign"]
        days.append(LunarDay(day, phase, icon, light, sign))
    events = []
    # Берём небольшой запас, чтобы включить событие ровно на границе местного месяца.
    for event in _moon_quarters(_astronomy_time(start - timedelta(minutes=1))):
        if event.at >= end:
            break
        if event.at.astimezone(zone).date() >= first:
            events.append(event)
    sign_changes = []
    search_from = _astronomy_time(start - timedelta(minutes=1))
    while event := _next_moon_sign_change(search_from, EclipticGeoMoon(search_from).lon):
        if event.at >= end:
            break
        if event.at >= start:
            sign_changes.append(event)
        # Сдвиг больше погрешности поиска, чтобы не найти ту же границу снова.
        search_from = _astronomy_time(event.at + timedelta(seconds=1))
    return LunarMonth(tuple(days), tuple(events), tuple(sign_changes))


def _horizon_crossings(
    body: Body, observer: Observer, start: Time, end: Time, direction: Direction,
    *, altitude: int | None = None,
) -> list[datetime]:
    """Ищет все пересечения одной направленности, в том числе за длинные местные сутки."""
    crossings = []
    while start.ut < end.ut:
        limit = end.ut - start.ut
        with planet_calculation(body):
            if altitude is None:
                event = SearchRiseSet(body, observer, direction, start, limit)
            else:
                event = SearchAltitude(body, observer, direction, start, limit, altitude)
        if event is None or event.ut >= end.ut:
            break
        crossings.append(event.Utc().replace(tzinfo=UTC))
        start = event.AddDays(1 / 86400)
    return crossings


def _planet_day(observer: Observer, start: Time, end: Time, zone: ZoneInfo) -> tuple[PlanetDay, ...]:
    """Собирает пересечения горизонта и отмечает объекты без восхода и захода."""
    middle = Time((start.ut + end.ut) / 2)
    planets = []
    for name, body in PLANETS.items():
        rises = _horizon_crossings(body, observer, start, end, Direction.Rise)
        sets = _horizon_crossings(body, observer, start, end, Direction.Set)
        above_all_day = None
        if not rises and not sets:
            with planet_calculation(body):
                equator = Equator(body, middle, observer, True, True)
            altitude = Horizon(middle, observer, equator.ra, equator.dec, Refraction.Airless).altitude
            # Та же стандартная рефракция у горизонта, что в SearchRiseSet.
            above_all_day = altitude >= -34 / 60
        planets.append(PlanetDay(
            name, tuple(at.astimezone(zone) for at in rises), tuple(at.astimezone(zone) for at in sets),
            above_all_day,
        ))
    return tuple(planets)


def daylight_for_place(place: BirthPlace, moment: datetime, day: date | None = None) -> Daylight:
    """Считает события у открытого горизонта по координатам и местной дате."""
    zone = ZoneInfo(place.timezone)
    return _daylight_for_local_day(place, day or moment.astimezone(zone).date())


@lru_cache(maxsize=256)
def _daylight_for_local_day(place: BirthPlace, day: date) -> Daylight:
    """Переиспользует дневной расчёт при смене времени снимка в том же городе."""
    zone = ZoneInfo(place.timezone)
    start, end = birth_day_utc(day, zone)
    observer = Observer(float(place.latitude), float(place.longitude), 0)
    first, last = _astronomy_time(start), _astronomy_time(end)
    rises = _horizon_crossings(Body.Sun, observer, first, last, Direction.Rise)
    sets = _horizon_crossings(Body.Sun, observer, first, last, Direction.Set)
    crossings = sorted([(at, True) for at in rises] + [(at, False) for at in sets])
    if crossings:
        visible = not crossings[0][1]
    else:
        middle = Time((first.ut + last.ut) / 2)
        sun = Equator(Body.Sun, middle, observer, True, True)
        altitude = Horizon(middle, observer, sun.ra, sun.dec, Refraction.Airless).altitude
        # Стандартная граница USNO для верхнего края Солнца с рефракцией у горизонта.
        visible = altitude >= -50 / 60
    seconds = 0.0
    previous = start
    for at, rises_here in [*crossings, (end, False)]:
        if visible:
            seconds += (at - previous).total_seconds()
        previous, visible = at, rises_here
    moonrises = _horizon_crossings(Body.Moon, observer, first, last, Direction.Rise)
    moonsets = _horizon_crossings(Body.Moon, observer, first, last, Direction.Set)
    twilight = []
    for altitude in _TWILIGHT_ALTITUDES:
        dawns = _horizon_crossings(Body.Sun, observer, first, last, Direction.Rise, altitude=altitude)
        dusks = _horizon_crossings(Body.Sun, observer, first, last, Direction.Set, altitude=altitude)
        twilight.append(Twilight(
            altitude, tuple(at.astimezone(zone) for at in dawns), tuple(at.astimezone(zone) for at in dusks),
        ))
    return Daylight(
        place.label, day, tuple(at.astimezone(zone) for at in rises),
        tuple(at.astimezone(zone) for at in sets), round(seconds / 60),
        tuple(at.astimezone(zone) for at in moonrises), tuple(at.astimezone(zone) for at in moonsets),
        tuple(twilight), _planet_day(observer, first, last, zone),
    )


def _horizon_positions(place: BirthPlace, moment: Time) -> tuple[HorizonPosition, ...]:
    """Считает положения для наблюдателя в городе без учёта преломления света."""
    observer = Observer(float(place.latitude), float(place.longitude), 0)
    positions = []
    for name, body in {"Солнце": Body.Sun, "Луна": Body.Moon, **PLANETS}.items():
        with planet_calculation(body):
            equator = Equator(body, moment, observer, True, True)
        position = Horizon(moment, observer, equator.ra, equator.dec, Refraction.Airless)
        positions.append(HorizonPosition(
            name, round(position.azimuth, 2) % 360, round(position.altitude, 2) or 0.0,
        ))
    return tuple(positions)


def sky_snapshot(moment: datetime | None = None, *, place: BirthPlace | None = None) -> SkySnapshot:
    """Считает снимок на один момент и местный горизонт, если задан город."""
    moment = moment or datetime.now(UTC)
    if moment.utcoffset() is None:
        raise ValueError("Для расчёта нужен момент с часовым поясом")
    utc = moment.astimezone(UTC)
    t = _astronomy_time(utc)
    icon, phase, illumination, distance_km = _moon_phase(t)
    events = tuple(islice(_moon_quarters(t), len(_QUARTERS)))
    positions = []
    longitudes = body_longitudes(t)
    retrograde = planet_retrograde_status(t)
    for name, longitude in longitudes.items():
        position = zodiac_position(longitude)
        positions.append(SkyPosition(name, position["sign"], position["longitude"], retrograde.get(name)))
    return SkySnapshot(
        utc, phase, icon, illumination, events, tuple(positions), SOURCE,
        moon_distance_km=distance_km,
        moon_sign_change=_next_moon_sign_change(t, longitudes["Луна"]),
        horizon=_horizon_positions(place, t) if place is not None else (),
    )
