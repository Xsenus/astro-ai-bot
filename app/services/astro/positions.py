"""Геоцентрические долготы и видимое движение небесных тел."""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from threading import Lock

from astronomy import Body, Ecliptic, EclipticGeoMoon, GeoVector, Search, SunPosition, Time

SOURCE = "Astronomy Engine 2.1.19"
PLANETS = {
    "Меркурий": Body.Mercury, "Венера": Body.Venus, "Марс": Body.Mars, "Юпитер": Body.Jupiter,
    "Сатурн": Body.Saturn, "Уран": Body.Uranus, "Нептун": Body.Neptune, "Плутон": Body.Pluto,
}
_PLUTO_CACHE_LOCK = Lock()


def planet_calculation(body: Body) -> AbstractContextManager[object]:
    """Плутон в Astronomy Engine 2.1.19 публикует сегмент кэша до конца его заполнения."""
    return _PLUTO_CACHE_LOCK if body == Body.Pluto else nullcontext()


@dataclass(frozen=True, slots=True)
class LongitudeStation:
    """Экстремум долготы и направление движения после него."""

    ut: float
    longitude: float
    retrograde: bool


def planet_longitude(body: Body, moment: Time) -> float:
    """Возвращает видимую геоцентрическую долготу планеты."""
    with planet_calculation(body):
        vector = GeoVector(body, moment, True)
    return Ecliptic(vector).elon


def _planet_longitudes(moment: Time) -> dict[str, float]:
    """Возвращает долготы планет и Плутона на один момент."""
    return {name: planet_longitude(body, moment) for name, body in PLANETS.items()}


def body_longitudes(moment: Time) -> dict[str, float]:
    """Возвращает долготы в градусах в плоскости эклиптики даты."""
    return {
        "Солнце": SunPosition(moment).elon,
        "Луна": EclipticGeoMoon(moment).lon,
        **_planet_longitudes(moment),
    }


def unwrap_longitude(angle: float, reference: float) -> float:
    """Переносит долготу на ближайший к опорному оборот."""
    return reference + ((angle - reference + 180) % 360 - 180)


def next_moon_sign_boundary(start: Time, longitude: float, *, end: Time | None = None) -> tuple[Time, int] | None:
    """Возвращает момент перехода Луны и долготу границы в пределах интервала."""
    boundary = (int(longitude // 30) + 1) * 30

    def distance(target: float, moment: Time) -> float:
        """Сохраняет непрерывность угла на переходе через нулевую долготу."""
        return unwrap_longitude(EclipticGeoMoon(moment).lon, target) - target

    crossing = Search(distance, boundary, start, end if end is not None else start.AddDays(4), 0.1)
    return (crossing, boundary) if crossing is not None else None


def longitude_track(
    longitude: Callable[[float], float], start: float, end: float,
) -> tuple[list[tuple[float, float]], list[LongitudeStation]]:
    """Снимает долготу по суткам и уточняет развороты до минуты расчётного времени."""
    samples = [(start, longitude(start))]
    while samples[-1][0] < end:
        day, previous = samples[-1]
        day = min(day + 1, end)
        samples.append((day, unwrap_longitude(longitude(day), previous)))
    stations = []
    for (left, before), (_, middle), (right, after) in zip(samples, samples[1:], samples[2:]):
        if before < middle >= after:
            direction = 1
        elif before > middle <= after:
            direction = -1
        else:
            continue
        while right - left > 1 / 1440:
            step = (right - left) / 3
            first, second = left + step, right - step
            first_angle = unwrap_longitude(longitude(first), middle)
            second_angle = unwrap_longitude(longitude(second), middle)
            if direction * (first_angle - second_angle) < 0:
                left = first
            else:
                right = second
        ut = (left + right) / 2
        stations.append(LongitudeStation(ut, unwrap_longitude(longitude(ut), middle), direction == 1))
    return samples, stations


def planet_retrograde_status(moment: Time) -> dict[str, bool]:
    """Определяет видимое направление движения по долготе вокруг момента расчёта."""
    half_interval = 5 / (24 * 60)
    before = _planet_longitudes(moment.AddDays(-half_interval))
    after = _planet_longitudes(moment.AddDays(half_interval))
    return {
        name: unwrap_longitude(after[name], longitude) < longitude
        for name, longitude in before.items()
    }
