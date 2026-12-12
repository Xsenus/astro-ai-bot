"""Поиск места рождения в локальном наборе GeoNames с уточнением страны и региона."""

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from importlib.resources import files
from threading import Lock

from geonamescache import GeonamesCache

from app.services.runtime_index import Lookup, runtime_index
from app.utils.dates import ValidationError

_geonames = GeonamesCache(min_city_population=500)
_index_lock = Lock()
_legacy_place_ids = {
    "москва": 524901, "moscow": 524901, "санкт-петербург": 498817, "петербург": 498817,
    "saint petersburg": 498817, "амстердам": 2759794, "amsterdam": 2759794, "лондон": 2643743,
    "london": 2643743, "берлин": 2950159, "berlin": 2950159, "новосибирск": 1496747,
    "novosibirsk": 1496747, "искитим": 1505429, "iskitim": 1505429, "бердск": 1510350,
    "berdsk": 1510350,
}
_country_ru = {
    "RU": "Россия", "US": "США", "GB": "Великобритания", "CA": "Канада", "NL": "Нидерланды",
    "DE": "Германия", "FR": "Франция", "IE": "Ирландия", "UA": "Украина", "BY": "Беларусь",
    "KZ": "Казахстан", "UZ": "Узбекистан", "GE": "Грузия", "AM": "Армения", "TJ": "Таджикистан",
    "AZ": "Азербайджан", "KG": "Кыргызстан", "MD": "Молдова", "TM": "Туркменистан",
    "TR": "Турция", "RS": "Сербия", "IT": "Италия", "ES": "Испания", "PT": "Португалия",
    "CZ": "Чехия", "PL": "Польша", "FI": "Финляндия", "SE": "Швеция", "NO": "Норвегия",
    "LV": "Латвия", "LT": "Литва", "EE": "Эстония", "AU": "Австралия", "JP": "Япония",
    "CN": "Китай", "IN": "Индия", "AE": "ОАЭ", "IL": "Израиль", "TH": "Таиланд",
    "NZ": "Новая Зеландия", "BR": "Бразилия", "WS": "Самоа", "KI": "Кирибати",
}
_region_ru = {
    "RU.01": "Адыгея", "RU.03": "Республика Алтай", "RU.04": "Алтайский край",
    "RU.05": "Амурская область", "RU.06": "Архангельская область", "RU.07": "Астраханская область",
    "RU.08": "Башкортостан", "RU.09": "Белгородская область", "RU.10": "Брянская область",
    "RU.11": "Бурятия", "RU.12": "Чечня", "RU.13": "Челябинская область",
    "RU.15": "Чукотский автономный округ", "RU.16": "Чувашия", "RU.17": "Дагестан",
    "RU.19": "Ингушетия", "RU.20": "Иркутская область", "RU.21": "Ивановская область",
    "RU.22": "Кабардино-Балкария", "RU.23": "Калининградская область", "RU.24": "Калмыкия",
    "RU.25": "Калужская область", "RU.27": "Карачаево-Черкесия", "RU.28": "Карелия",
    "RU.29": "Кемеровская область", "RU.30": "Хабаровский край", "RU.31": "Хакасия",
    "RU.32": "Ханты-Мансийский автономный округ", "RU.33": "Кировская область", "RU.34": "Коми",
    "RU.37": "Костромская область", "RU.38": "Краснодарский край", "RU.40": "Курганская область",
    "RU.41": "Курская область", "RU.42": "Ленинградская область", "RU.43": "Липецкая область",
    "RU.44": "Магаданская область", "RU.45": "Марий Эл", "RU.46": "Мордовия",
    "RU.47": "Московская область", "RU.48": "Москва", "RU.49": "Мурманская область",
    "RU.50": "Ненецкий автономный округ", "RU.51": "Нижегородская область", "RU.52": "Новгородская область",
    "RU.53": "Новосибирская область", "RU.54": "Омская область", "RU.55": "Оренбургская область",
    "RU.56": "Орловская область", "RU.57": "Пензенская область", "RU.59": "Приморский край",
    "RU.60": "Псковская область", "RU.61": "Ростовская область", "RU.62": "Рязанская область",
    "RU.63": "Республика Саха", "RU.64": "Сахалинская область", "RU.65": "Самарская область",
    "RU.66": "Санкт-Петербург", "RU.67": "Саратовская область", "RU.68": "Северная Осетия — Алания",
    "RU.69": "Смоленская область", "RU.70": "Ставропольский край", "RU.71": "Свердловская область",
    "RU.72": "Тамбовская область", "RU.73": "Татарстан", "RU.75": "Томская область",
    "RU.76": "Тульская область", "RU.77": "Тверская область", "RU.78": "Тюменская область",
    "RU.79": "Тыва", "RU.80": "Удмуртия", "RU.81": "Ульяновская область",
    "RU.83": "Владимирская область", "RU.84": "Волгоградская область", "RU.85": "Вологодская область",
    "RU.86": "Воронежская область", "RU.87": "Ямало-Ненецкий автономный округ", "RU.88": "Ярославская область",
    "RU.89": "Еврейская автономная область", "RU.90": "Пермский край", "RU.91": "Красноярский край",
    "RU.92": "Камчатский край", "RU.93": "Забайкальский край",
    "US.TX": "Техас", "US.TN": "Теннесси", "US.IL": "Иллинойс", "US.KY": "Кентукки", "US.NY": "Нью-Йорк",
    "US.ME": "Мэн", "US.AR": "Арканзас", "US.MO": "Миссури", "US.ID": "Айдахо", "US.PA": "Пенсильвания",
}
_name_prefix = re.compile(r"^(?:(?:г|с|д|пос|пгт)\.\s*|(?:город|село|деревня|пос[её]лок|станица|пгт)\s+)", re.I)
_coordinates_suffix = re.compile(r"\s*\((-?\d{1,2}\.\d{5})°,\s*(-?\d{1,3}\.\d{5})°\)$")
_punctuation = str.maketrans("ё‐‑–—’", "е----'")
_region_aliases = {
    "RU.29": ("Кузбасс",),
    "RU.32": ("ХМАО", "Югра"),
    "RU.47": ("Подмосковье",),
    "RU.53": ("НСО",),
    "RU.63": ("Якутия", "Республика Саха (Якутия)"),
    "RU.87": ("ЯНАО",),
}


@dataclass(frozen=True, slots=True)
class _City:
    """Поля для поиска и расчёта без хранения исходных списков псевдонимов."""

    name: str
    country: str
    region_key: str
    population: int
    timezone: str
    latitude: float
    longitude: float


@dataclass(frozen=True, slots=True)
class _Directory:
    """Сопоставляет идентификаторы и нормализованные названия GeoNames."""

    cities: dict[int, _City] | Lookup
    names: dict[str, int | list[int]] | Lookup
    regions: dict[str, frozenset[str]]


@dataclass(frozen=True, slots=True)
class BirthPlace:
    """Одна запись справочника с географическими координатами и зоной IANA."""

    geonames_id: int
    name: str
    country: str
    region: str
    timezone: str
    latitude: Decimal
    longitude: Decimal
    needs_coordinates: bool = False

    @property
    def label(self) -> str:
        """Формирует подпись, по которой можно различить одноимённые города."""
        country = _country_ru.get(self.country, self.country)
        base = ", ".join(part for part in (self.name, self.region, country) if part)
        return f"{base} ({self._coordinates_label})" if self.needs_coordinates else base

    @property
    def telegram_label(self) -> str:
        """Сохраняет координаты в длине кнопки при совпадающей подписи."""
        if self.needs_coordinates:
            suffix = f" ({self._coordinates_label})"
            return self.name[:64 - len(suffix)] + suffix
        return self.label[:64]

    @property
    def _coordinates_label(self) -> str:
        """Различает места с одинаковым названием в одном регионе."""
        return f"{self.latitude:.5f}°, {self.longitude:.5f}°"


class PlaceSelectionError(ValidationError):
    """Предлагает варианты справочника, когда город нужно уточнить."""

    def __init__(self, message: str, choices: tuple[BirthPlace, ...] = ()):
        """Прикрепляет к ошибке только варианты для исходного запроса."""
        super().__init__(message)
        self.choices = choices[:8]


@lru_cache(maxsize=1)
def _regions() -> dict[str, str]:
    """Читает локальный снимок административных регионов GeoNames."""
    return json.loads(files(__package__).joinpath("geonames_regions.json").read_text(encoding="utf-8"))


def _normalize(value: str) -> str:
    """Приводит названия и сокращения к сопоставимому виду."""
    text = unicodedata.normalize("NFKC", value).casefold().translate(_punctuation)
    return " ".join(text.strip('«»"').split())


def _qualifier(value: str) -> str:
    """Нормализует распространённые русские обозначения региона."""
    text = _normalize(value)
    text = re.sub(r"^штат\s+", "", text)
    text = re.sub(r"^респ\.\s*", "республика ", text)
    return re.sub(r"\bобл\.?$", "область", text)


@lru_cache(maxsize=1)
def _load_directory() -> _Directory:
    """Читает набор cities500 один раз и строит индекс по точным названиям."""
    archive = runtime_index()
    if archive is not None:
        regions = json.loads(archive.read("regions.json"))
        return _Directory(
            Lookup(archive, "cities", _City), Lookup(archive, "names"),
            {k: frozenset(v) for k, v in regions.items()},
        )
    return _build_directory()


def _build_directory() -> _Directory:
    """Собирает исходный справочник на машине сборки или при обычном запуске."""
    cities = {}
    names: dict[str, int | list[int]] = {}
    regions = {}
    countries = _geonames.get_countries()
    for item in _geonames.get_cities().values():
        if not item.get("timezone"):
            continue
        city_id, country = item["geonameid"], item["countrycode"]
        key = f"{country}.{item['admin1code']}"
        cities[city_id] = _City(
            item["name"], country, key, item["population"], item["timezone"], item["latitude"], item["longitude"],
        )
        if key not in regions:
            official = _regions().get(key, "")
            translated = _region_ru.get(key, "")
            country_name = countries.get(country, {}).get("name", "")
            aliases = {country, country_name, _country_ru.get(country, ""), official,
                       translated, key.replace(".", "-"), item["admin1code"], *_region_aliases.get(key, ())}
            if translated:
                aliases.add(re.sub(r"^Республика\s+|\s+(область|край)$", "", translated))
            regions[key] = frozenset(_qualifier(alias) for alias in aliases if alias)
        for alias in {_normalize(value) for value in (item["name"], *item["alternatenames"]) if value}:
            if not alias:
                continue
            previous = names.get(alias)
            if previous is None:
                names[alias] = city_id
            elif isinstance(previous, int):
                names[alias] = [previous, city_id]
            else:
                previous.append(city_id)
    return _Directory(cities, names, regions)


def _directory() -> _Directory:
    """Не дублирует загрузку большого справочника при одновременных запросах."""
    with _index_lock:
        return _load_directory()


def warm_birth_place_index() -> None:
    """Готовит офлайн-поиск к первому запросу анкеты."""
    _directory()


def _to_place(city_id: int, city: _City, name: str, *, needs_coordinates: bool = False) -> BirthPlace:
    """Формирует результат, сохраняя точные координаты и зону выбранной записи."""
    return BirthPlace(
        geonames_id=city_id, name=name, country=city.country,
        region=_region_ru.get(city.region_key) or _regions().get(city.region_key, ""), timezone=city.timezone,
        latitude=Decimal(str(city.latitude)), longitude=Decimal(str(city.longitude)),
        needs_coordinates=needs_coordinates,
    )


def birth_place_by_id(geonames_id: int, display_name: str | None = None) -> BirthPlace | None:
    """Получает выбранный город по неизменяемому идентификатору справочника."""
    city = _directory().cities.get(geonames_id)
    return _to_place(geonames_id, city, display_name or city.name) if city else None


@lru_cache(maxsize=4096)
def find_birth_places(query: str) -> tuple[BirthPlace, ...]:
    """Ищет точное название или псевдоним и учитывает уточнения после запятой."""
    if len(query) > 255:
        return ()
    match = _coordinates_suffix.search(query)
    coordinate_pair = match.groups() if match else None
    if match:
        query = query[:match.start()]
    name, *qualifiers = (part.strip() for part in re.split(r"[,;]", query))
    name = _name_prefix.sub("", unicodedata.normalize("NFKC", name).strip('«»"'))
    lookup_name = _normalize(name)
    if not lookup_name:
        return ()
    known = _legacy_place_ids.get(lookup_name)
    if known and not qualifiers and not coordinate_pair:
        place = birth_place_by_id(known, name)
        return (place,) if place else ()
    directory = _directory()
    requested = {_qualifier(label) for label in qualifiers if label}
    ids = directory.names.get(lookup_name, ())
    candidates = (ids,) if isinstance(ids, int) else ids
    matches = [
        (city_id, directory.cities[city_id]) for city_id in candidates
        if requested <= directory.regions[directory.cities[city_id].region_key]
    ]
    duplicate_regions = defaultdict(int)
    for _, city in matches:
        duplicate_regions[city.region_key] += 1
    return tuple(
        _to_place(city_id, city, name, needs_coordinates=duplicate_regions[city.region_key] > 1 or bool(coordinate_pair))
        for city_id, city in sorted(matches, key=lambda match: (-match[1].population, match[0]))
        if not coordinate_pair or coordinate_pair == (f"{city.latitude:.5f}", f"{city.longitude:.5f}")
    )


def select_birth_place(query: str, geonames_id: int | None = None) -> BirthPlace:
    """Выбирает однозначное место или возвращает варианты для уточнения."""
    places = find_birth_places(query)
    if geonames_id is not None:
        selected = next((p for p in places if p.geonames_id == geonames_id), None)
        if selected:
            return selected
        raise PlaceSelectionError("Название места изменилось. Выбери его заново.", places)
    if len(places) == 1:
        return places[0]
    if places:
        message = "Нашёл несколько населённых пунктов. Выбери нужный или уточни регион и страну через запятую."
        raise PlaceSelectionError(message, places)
    raise PlaceSelectionError("Населённый пункт не найден. Проверь название или добавь регион и страну через запятую.")
