"""Годовой календарь астрономических событий по UTC."""

from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from astronomy import (
    Body,
    EclipseKind,
    NextGlobalSolarEclipse,
    NextLunarEclipse,
    NextLocalSolarEclipse,
    Observer,
    Search,
    SearchGlobalSolarEclipse,
    SearchLocalSolarEclipse,
    SearchLunarEclipse,
    SearchMaxElongation,
    SearchRelativeLongitude,
    Seasons,
    SunPosition,
    Time,
    Visibility,
)

from app.services.astro.locations import BirthPlace
from app.services.astro.positions import SOURCE, planet_longitude

SKY_YEAR_MIN, SKY_YEAR_MAX = 1900, 2100
ECLIPSE_VISIBILITY = "Для затмений указан момент максимума. Видимость зависит от места наблюдения."
OPPOSITION_NOTE = "В противостоянии разница видимых долгот планеты и Солнца составляет 180°."
ELONGATION_NOTE = "Видимость Меркурия и Венеры зависит от местного горизонта и погоды."
OPPOSITION_PLANETS = {
    Body.Mars: "Марса",
    Body.Jupiter: "Юпитера",
    Body.Saturn: "Сатурна",
    Body.Uranus: "Урана",
    Body.Neptune: "Нептуна",
}
LOCAL_SOLAR_NAMES = {
    EclipseKind.Partial: "Частное солнечное затмение",
    EclipseKind.Annular: "Кольцеобразное солнечное затмение",
    EclipseKind.Total: "Полное солнечное затмение",
}


@dataclass(frozen=True, slots=True)
class SkyYearEvent:
    """Расчётный момент события годового календаря."""

    kind: Literal["season", "solar_eclipse", "lunar_eclipse", "opposition", "elongation"]
    name: str
    at: datetime
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class LocalSolarEvent:
    """Местный максимум, доля закрытого диска и положение Солнца над горизонтом."""

    name: str
    at: datetime
    obscuration_percent: float
    sun_above_horizon: bool


@dataclass(frozen=True, slots=True)
class LocalSolarCalendar:
    """Солнечные затмения для координат выбранного города."""

    city: str
    timezone: str
    events: tuple[LocalSolarEvent, ...]


@dataclass(frozen=True, slots=True)
class SkyYear:
    """Все события календарного года по UTC, упорядоченные по времени."""

    year: int
    events: tuple[SkyYearEvent, ...]
    source: str = SOURCE
    local_solar: LocalSolarCalendar | None = None


def _opposition_distance(body: Body, moment: Time) -> float:
    """Возвращает возрастающее отклонение от 180° вблизи противостояния."""
    return (SunPosition(moment).elon - planet_longitude(body, moment)) % 360 - 180


def _planet_oppositions(start: Time, end: Time) -> list[SkyYearEvent]:
    """Находит противостояния в пределах года по видимым геоцентрическим долготам."""
    events = []
    for body, name in OPPOSITION_PLANETS.items():
        # По гелиоцентрическому приближению выбираем окно для точного поиска с Земли.
        estimate = SearchRelativeLongitude(body, 0, start.AddDays(-1))
        while estimate.ut < end.ut + 1:
            moment = Search(_opposition_distance, body, estimate.AddDays(-1), estimate.AddDays(1), 0.1)
            if moment is None:
                raise RuntimeError(f"Не удалось уточнить противостояние {name}.")
            if start.ut <= moment.ut < end.ut:
                at = moment.Utc().replace(tzinfo=UTC)
                events.append(SkyYearEvent("opposition", f"Противостояние {name}", at))
            estimate = SearchRelativeLongitude(body, 0, estimate.AddDays(2))
    return events


def _inner_planet_elongations(start: Time, end: Time) -> list[SkyYearEvent]:
    """Находит наибольшие видимые углы между Меркурием или Венерой и Солнцем."""
    events = []
    for body, name in ((Body.Mercury, "Меркурий"), (Body.Venus, "Венера")):
        maximum = SearchMaxElongation(body, start)
        while maximum is not None and maximum.time.ut < end.ut:
            at = maximum.time.Utc().replace(tzinfo=UTC)
            angle = f"{maximum.elongation:.1f}".replace(".", ",")
            if maximum.visibility == Visibility.Morning:
                detail = f"{angle}° к западу от Солнца. Ищи перед восходом."
            else:
                detail = f"{angle}° к востоку от Солнца. Ищи после заката."
            events.append(SkyYearEvent("elongation", f"{name} дальше всего от Солнца на небе", at, detail))
            maximum = SearchMaxElongation(body, maximum.time.AddDays(1))
        if maximum is None:
            raise RuntimeError(f"Не удалось рассчитать следующий угол до Солнца для планеты {name}.")
    return events


@lru_cache(maxsize=32)
def sky_year(year: int) -> SkyYear:
    """Считает смены сезонов, максимумы затмений и события для наблюдения планет."""
    if not SKY_YEAR_MIN <= year <= SKY_YEAR_MAX:
        raise ValueError(f"Выбери год с {SKY_YEAR_MIN} по {SKY_YEAR_MAX}.")
    start = Time.Make(year, 1, 1, 0, 0, 0)
    end = Time.Make(year + 1, 1, 1, 0, 0, 0)
    seasons = Seasons(year)
    events = [
        SkyYearEvent("season", name, moment.Utc().replace(tzinfo=UTC))
        for name, moment in (
            ("Мартовское равноденствие", seasons.mar_equinox),
            ("Июньское солнцестояние", seasons.jun_solstice),
            ("Сентябрьское равноденствие", seasons.sep_equinox),
            ("Декабрьское солнцестояние", seasons.dec_solstice),
        )
    ]
    solar = SearchGlobalSolarEclipse(start)
    while solar.peak.ut < end.ut:
        events.append(SkyYearEvent("solar_eclipse", "Солнечное затмение", solar.peak.Utc().replace(tzinfo=UTC)))
        solar = NextGlobalSolarEclipse(solar.peak)
    lunar = SearchLunarEclipse(start)
    while lunar.peak.ut < end.ut:
        events.append(SkyYearEvent("lunar_eclipse", "Лунное затмение", lunar.peak.Utc().replace(tzinfo=UTC)))
        lunar = NextLunarEclipse(lunar.peak)
    events.extend(_planet_oppositions(start, end))
    events.extend(_inner_planet_elongations(start, end))
    return SkyYear(year, tuple(sorted(events, key=lambda event: event.at)))


@lru_cache(maxsize=128)
def local_solar_calendar(year: int, place: BirthPlace) -> LocalSolarCalendar:
    """Ищет солнечные затмения, хотя бы часть которых видна по расчёту для города."""
    zone = ZoneInfo(place.timezone)
    start = datetime(year, 1, 1, tzinfo=zone).astimezone(UTC)
    end = datetime(year + 1, 1, 1, tzinfo=zone).astimezone(UTC)
    # Новолуние и местный максимум могут оказаться по разные стороны полуночи.
    observer = Observer(float(place.latitude), float(place.longitude), 0)
    first = Time.Parse(start.strftime("%Y-%m-%dT%H:%M:%SZ")).AddDays(-2)
    eclipse = SearchLocalSolarEclipse(first, observer)
    events = []
    while (peak := eclipse.peak.time.Utc().replace(tzinfo=UTC)) < end:
        if peak >= start:
            events.append(LocalSolarEvent(
                LOCAL_SOLAR_NAMES[eclipse.kind], peak.astimezone(zone),
                round(eclipse.obscuration * 100, 1), eclipse.peak.altitude > 0,
            ))
        eclipse = NextLocalSolarEclipse(eclipse.peak.time, observer)
    return LocalSolarCalendar(place.label, place.timezone, tuple(events))
