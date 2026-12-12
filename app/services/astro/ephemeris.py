"""Локальные эфемериды для отчёта по дате и местному времени рождения."""

from calendar import monthrange
from datetime import UTC, date, datetime, time, timedelta
from math import isfinite
from typing import TYPE_CHECKING, Any, Literal
from zoneinfo import ZoneInfo

from astronomy import SearchSunLongitude, Time

from app.services.astro.chart import (
    ascendant_longitude,
    longitude_aspect,
    natal_aspects,
    whole_sign_houses,
    zodiac_position,
)
from app.services.astro.locations import find_birth_places
from app.services.astro.local_birth_time import birth_day_utc, format_utc_offset, load_birth_zone, resolve_birth_time
from app.services.astro.positions import SOURCE, body_longitudes, next_moon_sign_boundary
from app.services.astro.sky import sky_event_query
from app.services.astro.transit_calendar import (
    CURRENT_ASPECT_LIMIT,
    NATAL_POINTS,
    build_finance_calendar,
    build_month_highlights,
    build_transit_calendar,
    build_weekly_calendar,
    closest_current_aspect,
    personal_calendar_periods,
)
from app.services.astro.transit_practice import transit_practice
from app.utils.dates import parse_birth_date, parse_birth_time

if TYPE_CHECKING:
    from app.models.birth_profile import BirthProfile

EPHEMERIS_MODE = "local_natal_ephemeris"
DATE_ONLY_MODE = "date_only_natal_ephemeris"
UNAVAILABLE_MODE = "natal_ephemeris_unavailable"


def _birth_zone(profile: dict[str, Any]) -> ZoneInfo:
    """Использует сохранённую зону или однозначно находит её по городу."""
    stored_zone = profile.get("timezone")
    # Старые анкеты сохраняли UTC как запасное значение для неизвестных городов.
    if stored_zone and stored_zone != "UTC":
        return load_birth_zone(str(stored_zone))
    places = find_birth_places(str(profile.get("birth_city") or ""))
    if len(places) == 1:
        return load_birth_zone(places[0].timezone)
    if places:
        raise ValueError("Есть несколько городов с таким названием. Уточни страну или регион.")
    raise ValueError("Для расчёта нужен часовой пояс места рождения. Уточни город и регион.")


def _birth_date(profile: dict[str, Any]) -> date:
    """Читает дату анкеты независимо от наличия точного времени."""
    birthday = profile.get("birth_date")
    if isinstance(birthday, datetime):
        return birthday.date()
    return birthday if isinstance(birthday, date) else parse_birth_date(str(birthday or ""))


def birth_time_utc(profile: dict[str, Any]) -> tuple[datetime, str]:
    """Переводит местное время рождения в UTC с историческими правилами IANA."""
    zone = _birth_zone(profile)
    birthtime = profile.get("birth_time")
    try:
        birthday = _birth_date(profile)
        if not isinstance(birthtime, time):
            value = str(birthtime or "")
            try:
                birthtime = time.fromisoformat(value)
            except ValueError:
                birthtime = parse_birth_time(value)
        if birthtime is None or birthtime.tzinfo is not None:
            raise ValueError("Требуется местное время")
    except ValueError as exc:
        raise ValueError("Для расчёта нужны дата и часы с минутами по местному времени.") from exc
    return resolve_birth_time(birthday, birthtime, zone, profile.get("birth_utc_offset_seconds")), zone.key


def birth_profile_context(profile: "BirthProfile") -> dict[str, Any]:
    """Передаёт расчётам географию анкеты и сохранённый выбор смещения."""
    result = {
        "birth_date": profile.birth_date, "birth_time": profile.birth_time, "birth_city": profile.birth_city,
        "timezone": profile.timezone, "latitude": profile.latitude, "longitude": profile.longitude,
    }
    if profile.birth_utc_offset_seconds is not None:
        result["birth_utc_offset_seconds"] = profile.birth_utc_offset_seconds
    return result


def validate_birth_chart(profile: dict[str, Any]) -> None:
    """Проверяет, позволяет ли анкета рассчитать полную карту или карту по дате."""
    if profile.get("birth_time") in (None, ""):
        birth_day_utc(_birth_date(profile), _birth_zone(profile))
    else:
        birth_time_utc(profile)


def _date_only_chart(profile: dict[str, Any]) -> dict:
    """Оставляет только знаки, устойчивые на протяжении местной даты рождения."""
    zone = _birth_zone(profile)
    day = _birth_date(profile)
    start, end = birth_day_utc(day, zone)
    hours = int((end - start).total_seconds() // 3600)
    moments = [start + timedelta(hours=i) for i in range(hours + 1)]
    if moments[-1] != end:
        moments.append(end)
    samples = [_positions(_astronomy_time(moment)) for moment in moments]
    stable = {}
    uncertain = []
    for name in samples[0]:
        observed = [sample[name] for sample in samples]
        signs = {value["sign"] for value in observed}
        # Запас меньше часового шага для медленных планет и больше шага для Луны.
        buffer = .8 if name == "Луна" else .18
        angles = [value["longitude"] % 30 for value in observed]
        if len(signs) == 1 and min(min(angle, 30 - angle) for angle in angles) > buffer:
            stable[name] = {"sign": observed[0]["sign"]}
        else:
            uncertain.append(name)
    chart = {
        "positions": stable, "signs_uncertain": uncertain,
        "sun_sign": stable.get("Солнце", {}).get("sign"), "moon_sign": stable.get("Луна", {}).get("sign"),
    }
    if "Луна" in uncertain and (event := next_moon_sign_boundary(
        _astronomy_time(start), samples[0]["Луна"]["longitude"], end=_astronomy_time(end),
    )):
        crossing, boundary = event
        moment = crossing.Utc().replace(tzinfo=UTC)
        if start < moment < end:
            chart["moon_sign_transition"] = {
                "before": zodiac_position(boundary - 1)["sign"], "after": zodiac_position(boundary)["sign"],
                "local_time": moment.astimezone(zone).isoformat(timespec="seconds"),
            }
    return {
        "calculation_mode": DATE_ONLY_MODE,
        "source": SOURCE,
        "input": {"date": day.isoformat(), "timezone": zone.key},
        "chart": chart,
    }


def _astronomy_time(moment: datetime) -> Time:
    """Готовит точное время UTC для астрономической библиотеки."""
    return Time.Make(
        moment.year, moment.month, moment.day, moment.hour, moment.minute,
        moment.second + moment.microsecond / 1_000_000,
    )


def _positions(t: Time) -> dict[str, Any]:
    """Собирает долготы десяти объектов в одной системе координат."""
    return {label: zodiac_position(angle) for label, angle in body_longitudes(t).items()}


def birth_coordinates(profile: dict, zone: str) -> tuple[float, float] | None:
    """Получает координаты сохранённого или однозначно найденного города."""
    try:
        lat, lon = float(profile["latitude"]), float(profile["longitude"])
        if isfinite(lat) and isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180:
            return lat, lon
    except (KeyError, TypeError, ValueError):
        pass
    candidates = [p for p in find_birth_places(str(profile.get("birth_city") or "")) if p.timezone == zone]
    if len(candidates) == 1:
        return float(candidates[0].latitude), float(candidates[0].longitude)
    return None


def _chart(t: Time, coordinates: tuple[float, float] | None) -> dict:
    """Возвращает положения, аспекты и, при наличии места, Асцендент и дома."""
    positions = _positions(t)
    result = {
        "sun_sign": positions["Солнце"]["sign"], "moon_sign": positions["Луна"]["sign"],
        "positions": positions, "aspects": natal_aspects(positions),
    }
    ascendant = ascendant_longitude(t, *coordinates) if coordinates else None
    if ascendant is not None:
        asc = zodiac_position(ascendant)
        houses = whole_sign_houses(ascendant)
        home = {house["sign"]: house["number"] for house in houses}
        for item in positions.values():
            item["house"] = home[item["sign"]]
        result.update(ascendant=asc["sign"], ascendant_position=asc, houses=houses, house_system="whole_sign")
    return result


def _solar_time(sun: float, birthday: date, year: int) -> Time | None:
    """Ищет возврат Солнца к натальной долготе в интервале вокруг дня рождения."""
    nominal = date(year, birthday.month, min(birthday.day, monthrange(year, birthday.month)[1]))
    start = datetime.combine(nominal - timedelta(days=4), time(), UTC)
    return SearchSunLongitude(sun, _astronomy_time(start), 9)


def solar_return(
    *, natal_longitude: float, birth_utc: datetime, zone: str, coordinates: tuple[float, float] | None,
    as_of: date, year: int | None = None, return_zone: str | None = None,
) -> dict | None:
    """Рассчитывает следующее или выбранное солнечное возвращение."""
    birthday = birth_utc.astimezone(ZoneInfo(zone)).date()
    tz = ZoneInfo(return_zone or zone)
    year_of_return = year if year is not None else max(as_of.year, birthday.year + 1)
    if not birthday.year < year_of_return < 9999:
        return None
    event = _solar_time(natal_longitude, birthday, year_of_return)
    if event is None:
        return None
    instant = event.Utc().replace(tzinfo=UTC)
    if year is None and instant.astimezone(tz).date() < as_of:
        year_of_return += 1
        event = _solar_time(natal_longitude, birthday, year_of_return)
        if event is None:
            return None
        instant = event.Utc().replace(tzinfo=UTC)
    local = instant.astimezone(tz)
    return {"year": year_of_return, "utc": instant.isoformat(timespec="seconds"),
            "local_time": local.isoformat(timespec="seconds"), "timezone": tz.key,
            "chart": _chart(event, coordinates)}


def _transits(natal_positions: dict, day: date) -> dict:
    """Сопоставляет натальные долготы с положениями на 00:00 UTC дня отчёта."""
    positions = _positions(_astronomy_time(datetime.combine(day, time(), UTC)))
    aspects = []
    for name, position in positions.items():
        for natal_name, natal in natal_positions.items():
            match = longitude_aspect(position["longitude"], natal["longitude"])
            if match and match["orb"] <= 2:
                aspects.append({"transit": name, "natal": natal_name, **match})
    aspects.sort(key=lambda item: (item["orb"], item["transit"], item["natal"]))
    return {"date": day.isoformat(), "utc_hour": 0, "aspects": aspects[:6]}


def solar_cycle_calendar(chart: dict, *, starts_at: str, zone: str) -> dict | None:
    """Считает транзиты между двумя солнечными возвращениями по сохранённой карте."""
    start = _astronomy_time(datetime.fromisoformat(starts_at).astimezone(UTC))
    end = SearchSunLongitude(chart["positions"]["Солнце"]["longitude"], start.AddDays(360), 12)
    return build_transit_calendar(chart, start=start, end=end, zone=zone) if end else None


def natal_ephemeris(
    profile: dict[str, Any], *, product_code: str = "", as_of: date | None = None,
    include_yearly_calendar: bool = True, reference_at: datetime | None = None,
    include_finance_calendar: bool = True, include_birth_time_comparison: bool = False,
) -> dict[str, Any]:
    """Рассчитывает натальную карту и нужные выбранному продукту данные."""
    try:
        if profile.get("birth_time") in (None, ""):
            return _date_only_chart(profile)
        instant, zone = birth_time_utc(profile)
    except ValueError as exc:
        return {"calculation_mode": UNAVAILABLE_MODE, "calculation_message": str(exc), "chart": {}}
    coordinates = birth_coordinates(profile, zone)
    chart = _chart(_astronomy_time(instant), coordinates)
    result = {
        "calculation_mode": EPHEMERIS_MODE,
        "source": SOURCE,
        "input": {"birth_utc": instant.isoformat(), "timezone": zone},
        "chart": chart,
    }
    if profile.get("birth_utc_offset_seconds") is not None:
        result["input"]["birth_utc_offset_seconds"] = profile["birth_utc_offset_seconds"]
    if include_birth_time_comparison:
        result["birth_time_comparison"] = _chart_time_comparison(
            instant, load_birth_zone(zone), coordinates, minutes=15, center_chart=chart,
        )
    reference = reference_at or datetime.now(UTC)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=UTC)
    day = as_of or reference.astimezone(ZoneInfo(zone)).date()
    if include_finance_calendar and product_code in {"finance_report", "vip_all_reports"}:
        result["finance_calendar"] = build_finance_calendar(chart, day=day, zone=zone)
    if product_code in {"solar_year_report", "vip_all_reports"}:
        natal_sun = chart["positions"]["Солнце"]["longitude"]
        options = profile.get("solar_options")
        return_zone = options["timezone"] if options else zone
        return_coordinates = (options["latitude"], options["longitude"]) if options else coordinates
        solar = solar_return(
            natal_longitude=natal_sun, birth_utc=instant, zone=zone, coordinates=return_coordinates,
            as_of=as_of or reference.astimezone(ZoneInfo(return_zone)).date(),
            year=options["year"] if options else None, return_zone=return_zone,
        )
        if solar and options:
            solar["city"] = options["city"]
        result["solar_return"] = solar
        result["transits"] = _transits(chart["positions"], day)
        if solar and include_yearly_calendar:
            if calendar := solar_cycle_calendar(chart, starts_at=solar["utc"], zone=return_zone):
                result["transit_calendar"] = calendar
    return result


def compare_birth_times(profile: dict[str, Any], *, minutes: int) -> dict:
    """Сравнивает три физических момента вокруг выбранного местного времени."""
    instant, zone_name = birth_time_utc(profile)
    return _chart_time_comparison(
        instant, load_birth_zone(zone_name), birth_coordinates(profile, zone_name), minutes=minutes,
    )


def _chart_time_comparison(
    instant: datetime, zone: ZoneInfo, coordinates: tuple[float, float] | None, *,
    minutes: int, center_chart: dict | None = None,
) -> dict:
    """Сравнивает карты вокруг разрешённого момента и использует готовый центральный снимок."""
    samples = []
    charts = []
    for offset in (-minutes, 0, minutes):
        moment = instant + timedelta(minutes=offset)
        local = moment.astimezone(zone)
        chart = center_chart if offset == 0 and center_chart is not None else _chart(_astronomy_time(moment), coordinates)
        charts.append(chart)
        samples.append({
            "offset_minutes": offset, "local_time": local.isoformat(timespec="minutes"),
            "utc_offset": format_utc_offset(int(local.utcoffset().total_seconds())),
            "ascendant": chart.get("ascendant_position"), "moon": chart["positions"]["Луна"],
        })

    changes = []
    for name in charts[0]["positions"]:
        points = [chart["positions"][name] for chart in charts]
        signs = [point["sign"] for point in points]
        houses = [point.get("house") for point in points]
        if len(set(signs)) > 1 or len(set(houses)) > 1:
            changes.append({"name": name, "signs": signs, "houses": houses})
    return {"source": SOURCE, "timezone": zone.key, "samples": samples, "changes": changes}


def _transit_observation(chart: dict, *, reference: datetime, zone: ZoneInfo) -> dict:
    """Готовит упражнение и проверяемый момент для карточки и дневника."""
    aspect = closest_current_aspect(chart, moment=_astronomy_time(reference))
    return {
        "local_time": reference.astimezone(zone).isoformat(timespec="minutes"),
        "utc_minute": reference.strftime("%Y-%m-%dT%H:%MZ"),
        "sky_query": sky_event_query(reference),
        "threshold_degrees": CURRENT_ASPECT_LIMIT,
        "aspect": aspect,
        "practice": transit_practice(aspect["natal"], aspect["degrees"]) if aspect else None,
    }


def personal_transit_observation(profile: dict, *, moment: datetime) -> dict:
    """Восстанавливает упражнение по сохранённому моменту и точной карте анкеты."""
    natal = natal_ephemeris(profile)
    if natal["calculation_mode"] != EPHEMERIS_MODE:
        raise ValueError("Уточни город и местное время рождения в анкете.")
    zone = load_birth_zone(natal["input"]["timezone"])
    reference = moment.astimezone(UTC).replace(second=0, microsecond=0)
    if reference.astimezone(zone).date() < _birth_date(profile):
        raise ValueError("Выбери день начиная с даты рождения.")
    return _transit_observation(natal["chart"], reference=reference, zone=zone)


def weekly_transits(
    profile: dict[str, Any], *, now: datetime | None = None, start_on: date | None = None,
    week_offset: int = 0, weeks: Literal[1, 4, 12] = 1,
) -> dict:
    """Сравнивает движение планет за выбранный период с натальной картой."""
    natal = natal_ephemeris(profile)
    mode = natal["calculation_mode"]
    if mode == UNAVAILABLE_MODE:
        raise ValueError(natal["calculation_message"])
    zone = load_birth_zone(natal["input"]["timezone"])
    reference = (now or datetime.now(UTC)).astimezone(UTC).replace(second=0, microsecond=0)
    local_now = reference.astimezone(zone)
    reference_day = start_on or local_now.date()
    day = reference_day + timedelta(weeks=week_offset)
    chart = natal["chart"]
    result = {
        "source": natal["source"], "timezone": zone.key, "start_date": day.isoformat(),
        "end_date": (day + timedelta(weeks=weeks, days=-1)).isoformat(), "mode": mode,
    }
    if mode == DATE_ONLY_MODE:
        result["stable_signs"] = [
            {"name": name, "sign": chart["positions"][name]["sign"]}
            for name in NATAL_POINTS if name in chart["positions"]
        ]
    elif weeks == 1:
        result["events"] = build_weekly_calendar(chart, day=day, zone=zone)
    else:
        result["periods"] = personal_calendar_periods(chart, day=day, zone=zone, longer=weeks == 12)
    if mode == EPHEMERIS_MODE and day == local_now.date():
        result["current_sky"] = _transit_observation(chart, reference=reference, zone=zone)
    return result


def monthly_transit_highlights(profile: dict, *, review_day: date, now: datetime, enabled: bool) -> dict:
    """Показывает короткий список точных транзитов для личного обзора."""
    if not enabled:
        return {"status": "disabled"}
    if profile.get("birth_time") in (None, ""):
        return {"status": "date_only"}
    if not 1900 <= review_day.year <= 2100:
        return {"status": "unavailable"}
    natal = natal_ephemeris(profile)
    if natal["calculation_mode"] != EPHEMERIS_MODE:
        return {"status": "unavailable"}
    zone = load_birth_zone(natal["input"]["timezone"])
    today = now.astimezone(zone).date()
    first = review_day.replace(day=1)
    start = today if first <= today <= review_day else first
    return {
        "status": "calculated", "source": natal["source"], "timezone": zone.key,
        "start_date": start.isoformat(), "end_date": review_day.isoformat(),
        "events": build_month_highlights(natal["chart"], start=start, end=review_day, zone=zone),
    }


def report_chart_data(astro: dict) -> dict | None:
    """Сохраняет для PDF рассчитанные положения без копии исходной анкеты."""
    mode = astro.get("calculation_mode")
    if mode not in {EPHEMERIS_MODE, DATE_ONLY_MODE}:
        return None

    def chart_for_pdf(chart: dict) -> dict:
        """Сохраняет все рассчитанные аспекты для тематических практик и читалки."""
        positions = {name: dict(item) for name, item in chart["positions"].items()}
        if ascendant := chart.get("ascendant_position"):
            positions["Асцендент"] = dict(ascendant)
        view = {"positions": positions, "aspects": list(chart.get("aspects", []))}
        if "signs_uncertain" in chart:
            view["signs_uncertain"] = list(chart["signs_uncertain"])
        if "moon_sign_transition" in chart:
            view["moon_sign_transition"] = dict(chart["moon_sign_transition"])
        return view

    data = {"source": astro["source"], "mode": mode, "natal": chart_for_pdf(astro["chart"])}
    if mode == EPHEMERIS_MODE and (birth_utc := (astro.get("input") or {}).get("birth_utc")):
        data["natal"]["birth_utc"] = birth_utc
    if comparison := astro.get("birth_time_comparison"):
        data["natal"]["birth_time_comparison"] = comparison
    if calendar := astro.get("finance_calendar"):
        data["finance_calendar"] = calendar
    if transits := astro.get("transits"):
        day = date.fromisoformat(transits["date"])
        data["transit_reference"] = datetime.combine(day, time(transits["utc_hour"]), UTC).isoformat()
    if solar := astro.get("solar_return"):
        data["solar"] = {
            **chart_for_pdf(solar["chart"]),
            "year": solar["year"],
            "city": solar.get("city"),
            "local_time": solar["local_time"],
            "timezone": solar["timezone"],
        }
    return data
