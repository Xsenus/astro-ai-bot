"""Календарь видимого движения и смены тропических знаков."""

from calendar import monthrange
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from itertools import pairwise
from math import ceil, floor

from astronomy import SunPosition, Time

from app.services.astro.chart import zodiac_position
from app.services.astro.positions import PLANETS, SOURCE, longitude_track, planet_longitude, unwrap_longitude
from app.services.astro.sky import parse_sky_day

STATION_WINDOW_DAYS = 30
STATION_TIME_NOTE = "Моменты смены видимого движения с Земли рассчитаны приблизительно."


@dataclass(frozen=True, slots=True)
class PlanetStation:
    """Момент, в который начинается ретроградное или прямое движение."""

    planet: str
    at: datetime
    retrograde: bool

    @property
    def direction(self) -> str:
        """Называет направление движения после события."""
        return "начало ретроградного движения" if self.retrograde else "возврат к прямому движению"


@dataclass(frozen=True, slots=True)
class PlanetSignChange:
    """Пересечение границы знаков при видимом движении с Земли."""

    body: str
    at: datetime
    from_sign: str
    to_sign: str
    retrograde: bool


@dataclass(frozen=True, slots=True)
class StationCalendar:
    """Видимое движение в 30-дневном окне по UTC."""

    start: datetime
    end: datetime
    events: tuple[PlanetStation, ...]
    source: str = SOURCE
    sign_changes: tuple[PlanetSignChange, ...] = ()


def _sign_crossings(
    body: str, longitude: Callable[[float], float], track: list[tuple[float, float]],
) -> list[PlanetSignChange]:
    """Находит границы между отсчётами, включая переходы до и после разворота."""
    events = []
    for index, ((left_ut, before), (right_ut, after)) in enumerate(pairwise(track)):
        direct = after > before
        if direct:
            boundaries = range(ceil(before / 30), ceil(after / 30))
        else:
            boundaries = range(floor(before / 30), floor(after / 30), -1)
        for sector in boundaries:
            target = sector * 30
            if before == target:
                if index and (track[index - 1][1] < target) != direct:
                    continue
                crossing = left_ut
            else:
                left, right = left_ut, right_ut
                while right - left > 1 / 86400:
                    middle = (left + right) / 2
                    if (unwrap_longitude(longitude(middle), target) < target) == direct:
                        left = middle
                    else:
                        right = middle
                crossing = (left + right) / 2
            lower = zodiac_position(target - 15)["sign"]
            upper = zodiac_position(target + 15)["sign"]
            origin, destination = (lower, upper) if direct else (upper, lower)
            events.append(PlanetSignChange(body, Time(crossing).Utc().replace(tzinfo=UTC), origin, destination, not direct))
    return events


@lru_cache(maxsize=48)
def _month_motion(year: int, month: int) -> tuple[tuple[PlanetStation, ...], tuple[PlanetSignChange, ...]]:
    """Переиспользует отсчёты долготы для разворотов и переходов в знаки."""
    first = Time.Make(year, month, 1, 0, 0, 0)
    end = first.AddDays(monthrange(year, month)[1])
    first_utc, end_utc = (moment.Utc().replace(tzinfo=UTC) for moment in (first, end))
    events = []
    changes = []
    for name, body in {"Солнце": None, **PLANETS}.items():
        def longitude(ut: float) -> float:
            """Вычисляет геоцентрическую долготу выбранного тела на момент UTC."""
            instant = Time(ut)
            return planet_longitude(body, instant) if body is not None else SunPosition(instant).elon

        samples, stations = longitude_track(longitude, first.ut - 2, end.ut + 2)
        track = sorted([*samples, *((station.ut, station.longitude) for station in stations)])
        events.extend(
            PlanetStation(name, Time(station.ut).Utc().replace(tzinfo=UTC, microsecond=0), station.retrograde)
            for station in stations if first.ut <= station.ut < end.ut
        )
        changes.extend(event for event in _sign_crossings(name, longitude, track) if first_utc <= event.at < end_utc)
    return tuple(sorted(events, key=lambda event: event.at)), tuple(sorted(changes, key=lambda event: event.at))


def station_calendar(moment: datetime) -> StationCalendar:
    """Подбирает события от заданного момента до конца следующих 30 суток."""
    if moment.utcoffset() is None:
        raise ValueError("Для расчёта нужен момент с часовым поясом.")
    start = moment.astimezone(UTC)
    parse_sky_day(start.date().isoformat())
    end = start + timedelta(days=STATION_WINDOW_DAYS)
    months = {(start.year, start.month), (end.year, end.month)}
    # Из последних чисел января окно может захватить февраль целиком и начало марта.
    next_month = start.replace(day=1) + timedelta(days=monthrange(start.year, start.month)[1])
    if next_month < end:
        months.add((next_month.year, next_month.month))
    monthly = [_month_motion(year, month) for year, month in sorted(months)]
    events = tuple(
        event
        for stations, _ in monthly
        for event in stations
        if start <= event.at < end
    )
    sign_changes = tuple(
        event for _, changes in monthly for event in changes if start <= event.at < end
    )
    return StationCalendar(start, end, events, sign_changes=sign_changes)
