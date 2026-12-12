"""Проверка и фиксация параметров солнечного возвращения при оформлении заказа."""

from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from astronomy import SunPosition

from app.models.birth_profile import BirthProfile
from app.services.astro.ephemeris import _astronomy_time, birth_coordinates, birth_profile_context, birth_time_utc, solar_return
from app.services.astro.interpretation import SOLAR_HOUSE_FOCUSES
from app.services.astro.locations import select_birth_place
from app.services.astro.positions import SOURCE

SOLAR_PRODUCTS = frozenset({"solar_year_report", "vip_all_reports"})


@dataclass(frozen=True, slots=True)
class SolarSelection:
    """Выбор пользователя до поиска города и преобразования в параметры заказа."""

    year: int | None = None
    city: str | None = None
    geonames_id: int | None = None


def solar_year_limits(profile: BirthProfile) -> tuple[int, int]:
    """Поддерживает завершённые циклы и ближайшие десять календарных лет."""
    return profile.birth_date.year + 1, datetime.now(UTC).year + 10


def validate_solar_year(profile: BirthProfile, year: int) -> int:
    """Проверяет год цикла относительно возраста анкеты и доступного горизонта."""
    minimum, maximum = solar_year_limits(profile)
    if type(year) is not int or not minimum <= year <= maximum:
        raise ValueError(f"Введи год с {minimum} по {maximum}.")
    return year


def _selected_solar_return(profile: BirthProfile, selection: SolarSelection) -> tuple[dict, dict, datetime, str]:
    """Находит момент возвращения и карту, используя координаты будущего заказа."""
    natal = birth_profile_context(profile)
    if profile.birth_time is None:
        raise ValueError("Для расчёта соляра укажи точное время рождения в анкете.")
    instant, birth_zone = birth_time_utc(natal)
    city = selection.city or profile.birth_city
    if selection.year is not None:
        validate_solar_year(profile, selection.year)
    if selection.city:
        query = selection.city.strip()
        if not 2 <= len(query) <= 255:
            raise ValueError("Напиши название города соляра, например «Париж, Франция».")
        place = select_birth_place(query, selection.geonames_id)
        city, zone = place.label, place.timezone
        coordinates = float(place.latitude), float(place.longitude)
    else:
        if selection.geonames_id is not None:
            raise ValueError("Введи название города соляра.")
        zone = birth_zone
        coordinates = birth_coordinates(natal, birth_zone)
        if coordinates is None:
            raise ValueError("Для соляра выбери город с известными координатами.")

    coordinates = round(coordinates[0], 6), round(coordinates[1], 6)
    solar = solar_return(
        natal_longitude=SunPosition(_astronomy_time(instant)).elon,
        birth_utc=instant, zone=birth_zone, coordinates=coordinates,
        as_of=datetime.now(ZoneInfo(zone)).date(), year=selection.year, return_zone=zone,
    )
    if solar is None:
        raise ValueError("Не удалось рассчитать солнечное возвращение для этой даты. Проверь год.")
    options = {
        "year": solar["year"], "city": city, "timezone": zone,
        "latitude": coordinates[0], "longitude": coordinates[1],
    }
    return options, solar, instant, birth_zone


def resolve_solar_options(profile: BirthProfile, selection: SolarSelection) -> dict:
    """Фиксирует выбранный год, координаты и зону в параметрах будущего отчёта."""
    options, _, _, _ = _selected_solar_return(profile, selection)
    return options


def _solar_location_card(solar: dict, city: str, heading: str) -> dict:
    """Показывает местное время и тему дома Солнца без выдачи полного отчёта."""
    chart = solar["chart"]
    house = chart["positions"]["Солнце"].get("house")
    local = datetime.fromisoformat(solar["local_time"])
    return {
        "heading": heading, "city": city, "local_time": f"{local:%d.%m.%Y, %H:%M:%S}",
        "timezone": solar["timezone"], "ascendant": chart.get("ascendant"),
        "sun_house": house, "focus": SOLAR_HOUSE_FOCUSES[house - 1] if house else None,
    }


def compare_solar_locations(profile: BirthProfile, selection: SolarSelection) -> dict:
    """Сравнивает выбранное место и место рождения на одном солнечном возвращении."""
    options, selected, birth_utc, birth_zone = _selected_solar_return(profile, selection)
    chosen_place = options["latitude"], options["longitude"]
    birth_place = birth_coordinates(birth_profile_context(profile), birth_zone)
    if birth_place is not None:
        birth_place = round(birth_place[0], 6), round(birth_place[1], 6)
    same_place = chosen_place == birth_place and options["timezone"] == birth_zone
    places = [_solar_location_card(selected, options["city"], "Город рождения" if same_place else "Город для отчёта")]
    if birth_place is not None and not same_place:
        birth_solar = solar_return(
            natal_longitude=SunPosition(_astronomy_time(birth_utc)).elon, birth_utc=birth_utc,
            zone=birth_zone, coordinates=birth_place, as_of=datetime.now(UTC).date(), year=selected["year"],
        )
        if birth_solar is not None:
            places.append(_solar_location_card(birth_solar, profile.birth_city, "Город рождения"))
    utc = datetime.fromisoformat(selected["utc"])
    return {"year": selected["year"], "utc": f"{utc:%d.%m.%Y, %H:%M:%S} UTC", "places": places, "source": SOURCE}
