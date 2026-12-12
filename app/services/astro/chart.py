"""Геометрия натальной карты, домов и угловых аспектов."""

from itertools import combinations
from math import atan2, degrees, hypot

from astronomy import Ecliptic, Observer, RotateVector, Rotation_HOR_EQJ, Time, Vector

SIGNS = (
    "Овен", "Телец", "Близнецы", "Рак", "Лев", "Дева",
    "Весы", "Скорпион", "Стрелец", "Козерог", "Водолей", "Рыбы",
)
MAJOR_ASPECTS = (
    ("соединение", 0, 6), ("секстиль", 60, 4), ("квадрат", 90, 5),
    ("трин", 120, 5), ("оппозиция", 180, 6),
)


def zodiac_position(angle: float) -> dict:
    """Классифицирует долготу по тропическому зодиаку."""
    longitude = angle % 360
    sector, degree = divmod(longitude, 30)
    return {
        "sign": SIGNS[int(sector)], "longitude": longitude,
        "near_sign_boundary": min(degree, 30 - degree) < .05,
    }


def ascendant_longitude(t: Time, latitude: float, longitude: float) -> float | None:
    """Находит восточное пересечение эклиптики и геометрического горизонта."""
    if abs(latitude) >= 89.999:
        return None
    rotation = Rotation_HOR_EQJ(t, Observer(latitude, longitude, 0.0))
    zenith = Ecliptic(RotateVector(rotation, Vector(0, 0, 1, t))).vec
    west = Ecliptic(RotateVector(rotation, Vector(0, 1, 0, t))).vec
    x, y = zenith.y, -zenith.x
    west_projection = x * west.x + y * west.y
    if hypot(x, y) < 1e-10 or abs(west_projection) < 1e-10:
        return None
    if west_projection > 0:
        x, y = -x, -y
    return degrees(atan2(y, x)) % 360


def whole_sign_houses(ascendant: float) -> list[dict]:
    """Назначает первый дом знаку асцендента целиком, затем отсчитывает остальные."""
    first = int((ascendant % 360) // 30)
    return [
        {"number": offset + 1, "sign": SIGNS[(first + offset) % 12],
         "longitude": ((first + offset) % 12) * 30}
        for offset in range(12)
    ]


def angular_separation(first: float, second: float) -> float:
    """Возвращает меньший угол между двумя долготами."""
    return abs((first - second + 180) % 360 - 180)


def longitude_aspect(first: float, second: float) -> dict | None:
    """Возвращает ближайший мажорный аспект с явно заданными орбами."""
    angle = angular_separation(first, second)
    for name, target, tolerance in MAJOR_ASPECTS:
        orb = abs(angle - target)
        if orb <= tolerance:
            return {"type": name, "target_degrees": target, "orb": orb}
    return None


def natal_aspects(positions: dict) -> list[dict]:
    """Сводит рассчитанные натальные аспекты от наиболее точного."""
    aspects = []
    for (name, first), (other, second) in combinations(positions.items(), 2):
        match = longitude_aspect(first["longitude"], second["longitude"])
        if match:
            aspects.append({"first": name, "second": other, **match})
    return sorted(aspects, key=lambda item: (item["orb"], item["first"], item["second"]))
