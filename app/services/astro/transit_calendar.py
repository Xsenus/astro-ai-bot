"""Календари аспектов к точкам натальной карты."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache, partial
from hashlib import sha256
from itertools import pairwise
from zoneinfo import ZoneInfo

from astronomy import Body, SunPosition, Time

from app.services.astro.chart import MAJOR_ASPECTS, angular_separation, longitude_aspect
from app.services.astro.positions import body_longitudes, longitude_track, planet_longitude, unwrap_longitude
from app.services.astro.sky import sky_event_query
from app.services.astro.transit_practice import transit_practice

TRANSIT_BODIES = {
    "Юпитер": Body.Jupiter, "Сатурн": Body.Saturn, "Уран": Body.Uranus,
    "Нептун": Body.Neptune, "Плутон": Body.Pluto,
}
NATAL_POINTS = ("Солнце", "Луна", "Меркурий", "Венера", "Марс")
FINANCE_TRANSITS = {"Меркурий": Body.Mercury, "Венера": Body.Venus, "Марс": Body.Mars}
WEEK_TRANSITS = {
    "Солнце": (Body.Sun, "Какую одну задачу хочется довести до понятного результата?"),
    "Меркурий": (Body.Mercury, "Какую договорённость полезно уточнить словами или записать?"),
    "Венера": (Body.Venus, "Какое небольшое занятие хочется оставить в расписании для себя?"),
    "Марс": (Body.Mars, "Какой первый шаг займёт меньше десяти минут?"),
}
LONG_TRANSIT_QUESTIONS = {
    "Юпитер": "Какую возможность можно проверить небольшим шагом и по какому признаку оценить результат?",
    "Сатурн": "Какое обязательство стоит ограничить по времени и когда проверить, помогла ли эта граница?",
    "Уран": "Какой привычный порядок можно поменять на неделю и с чем сравнить результат?",
    "Нептун": "Какое предположение о текущей ситуации стоит проверить разговором или наблюдением?",
    "Плутон": "Какое правило или привычку пора пересмотреть и по каким фактам это станет понятно?",
}
LONG_TRANSITS = {name: (body, LONG_TRANSIT_QUESTIONS[name]) for name, body in TRANSIT_BODIES.items()}
FINANCE_FOCUSES = {
    "Венера": (
        "Расходы", "Какую повторяющуюся трату стоит проверить по выписке за месяц?",
        "Запишите сумму и число операций по одной категории за месяц.",
    ),
    "Меркурий": (
        "Рабочие договорённости", "Какое условие по задаче, цене или сроку стоит уточнить письменно?",
        "Запишите согласованное условие и число уточнений по задаче.",
    ),
    "Юпитер": (
        "Новые возможности", "Как проверить одну идею дохода на маленькой задаче с понятным результатом?",
        "Подсчитайте, сколько людей назвали конкретную задачу или согласились на пробу.",
    ),
    "Сатурн": (
        "Нагрузка", "Сколько часов займёт обязательство и чем придётся пожертвовать в расписании?",
        "Сравните запланированное и фактическое время на одну задачу.",
    ),
}
FINANCE_FOLLOWUPS = {
    "Венера": (
        "Что изменилось в той же категории расходов после одного небольшого изменения?",
        "Сравните сумму и число операций за два отрезка одинаковой длины. "
        "Если первой записи нет, начните с исходного замера.",
    ),
    "Меркурий": (
        "Помогло ли письменное уточнение сократить обсуждение похожей задачи?",
        "Запишите условие и число уточнений. Сравните с прошлой задачей или сохраните исходный результат.",
    ),
    "Юпитер": (
        "Что изменится, если уточнить предложение и повторить пробу идеи дохода?",
        "Предложите пробу сопоставимому числу людей. Сравните, сколько назвали задачу или согласились на пробу. "
        "Если прошлой записи нет, сохраните исходный результат.",
    ),
    "Сатурн": (
        "Как новое ограничение по времени повлияло на похожую задачу?",
        "Запишите план и фактическое время. Сравните разницу в минутах с прошлой задачей или сохраните исходный замер.",
    ),
}
_MINUTE = 1 / 1440
_SECOND = 1 / 86400
LONG_APPROACH_LIMIT = 2
CURRENT_ASPECT_LIMIT = 1


def closest_current_aspect(chart: dict, *, moment: Time) -> dict | None:
    """Ищет ближайший мажорный аспект к пяти точкам карты на один момент."""
    points = {name: chart["positions"][name]["longitude"] for name in NATAL_POINTS}
    candidates = []
    for transit, longitude in body_longitudes(moment).items():
        for natal, position in points.items():
            match = longitude_aspect(longitude, position)
            if match and match["orb"] <= CURRENT_ASPECT_LIMIT:
                candidates.append((match["orb"], transit, natal, match["type"],
                                   match["target_degrees"], angular_separation(longitude, position)))
    if not candidates:
        return None
    deviation, transit, natal, aspect, degrees, separation = min(candidates)
    return {"transit": transit, "natal": natal, "aspect": aspect, "degrees": degrees,
            "separation": round(separation, 2), "deviation": round(deviation, 2)}


def _station_tracks(longitude: Callable[[float], float], start: float, end: float) -> list[tuple[float, float]]:
    """Объединяет суточные отсчёты и развороты для поиска транзитов."""
    samples, stations = longitude_track(longitude, start, end)
    return sorted([*samples, *((station.ut, station.longitude) for station in stations)])


def _aspect_crossings(
    longitude: Callable[[float], float], points: dict[str, float], *, start: float, end: float,
) -> list[tuple[float, str, str, int]]:
    """Уточняет пересечения долготы с углами аспектов до минуты расчётного времени."""
    targets = []
    for name, natal in points.items():
        for aspect_type, angle, _ in MAJOR_ASPECTS:
            offsets = (-angle, angle) if 0 < angle < 180 else (angle,)
            for offset in offsets:
                target = (natal + offset) % 360
                targets.extend((target + turn, name, aspect_type, angle) for turn in (-360, 0, 360))
    targets.sort()
    angles = [item[0] for item in targets]
    crossings = []
    for (day1, angle1), (day2, angle2) in pairwise(_station_tracks(longitude, start, end)):
        if angle1 == angle2:
            continue
        ascending = angle1 < angle2
        if ascending:
            lower, upper = bisect_left(angles, angle1), bisect_left(angles, angle2)
        else:
            lower, upper = bisect_right(angles, angle2), bisect_right(angles, angle1)
        for target, name, aspect, degrees in targets[lower:upper]:
            left, right = day1, day2
            while right - left > _MINUTE:
                middle = (left + right) / 2
                if (unwrap_longitude(longitude(middle), angle1) < target) == ascending:
                    left = middle
                else:
                    right = middle
            crossings.append(((left + right) / 2, name, aspect, degrees))
    return crossings


@lru_cache(maxsize=8192)
def _body_longitude(body: Body, ut: float) -> float:
    """Переиспользует геоцентрическую долготу тела на точный момент UTC между календарями."""
    instant = Time(ut)
    if body == Body.Sun:
        return SunPosition(instant).elon
    return planet_longitude(body, instant)


def _body_crossings(
    body: Body, points: dict[str, float], *, start: Time, end: Time,
) -> list[tuple[float, str, str, int]]:
    """Сопоставляет долготу планеты с выбранными точками карты."""
    return _aspect_crossings(partial(_body_longitude, body), points, start=start.ut, end=end.ut)


def build_transit_calendar(chart: dict, *, start: Time, end: Time, zone: str) -> dict:
    """Подбирает до трёх рассчитанных дат для каждого квартала соляра."""
    tz = ZoneInfo(zone)
    points = {name: chart["positions"][name]["longitude"] for name in NATAL_POINTS if name in chart["positions"]}
    if chart.get("ascendant_position"):
        points["Асцендент"] = chart["ascendant_position"]["longitude"]
    span = (end.ut - start.ut) / 4
    quarterly = defaultdict(list)
    for name, body in TRANSIT_BODIES.items():
        for ut, natal, aspect, degrees in _body_crossings(body, points, start=start, end=end):
            quarter = min(3, int((ut - start.ut) / span))
            quarterly[quarter].append((ut, name, natal, aspect, degrees))

    def local_time(ut: float) -> datetime:
        """Переводит рассчитанный момент в часовой пояс соляра."""
        return Time(ut).Utc().replace(tzinfo=UTC).astimezone(tz)

    quarters = []
    for index in range(4):
        events = quarterly[index]
        # Сначала связи со светилами и асцендентом, затем разнообразие пар планет.
        ordered = sorted(events, key=lambda event: (
            event[2] not in {"Солнце", "Луна", "Асцендент"}, event[4] not in {0, 90, 180}, event[0],
        ))
        distinct_pairs = {}
        for event in ordered:
            distinct_pairs.setdefault((event[1], event[2]), event)
        selected = list(distinct_pairs.values())[:3]
        dated_events = []
        for ut, transit, natal, aspect, degrees in sorted(selected):
            instant = local_time(ut)
            dated_events.append({
                "local_date": instant.date().isoformat(), "local_time": instant.isoformat(timespec="minutes"),
                "transit": transit, "natal": natal, "type": aspect, "target_degrees": degrees,
                "longitudes": {"transit": _body_longitude(TRANSIT_BODIES[transit], ut), "natal": points[natal]},
            })
        quarters.append({
            "number": index + 1,
            "start_date": local_time(start.ut + index * span).date().isoformat(),
            "end_date": local_time(end.ut if index == 3 else start.ut + (index + 1) * span).date().isoformat(),
            "events": dated_events,
        })
    return {"timezone": zone, "quarters": quarters}


def _local_midnight(day: date, zone: ZoneInfo) -> Time:
    """Переводит начало местного дня в момент UTC для расчёта."""
    instant = datetime.combine(day, time(), zone).astimezone(UTC)
    return Time.Parse(instant.strftime("%Y-%m-%dT%H:%M:%SZ"))


def build_weekly_calendar(chart: dict, *, day: date, zone: ZoneInfo) -> list[dict]:
    """Выбирает до четырёх моментов точных аспектов в разные дни недели."""
    return _personal_events(chart, day=day, days=7, zone=zone, transits=WEEK_TRANSITS)


def build_month_highlights(chart: dict, *, start: date, end: date, zone: ZoneInfo) -> list[dict]:
    """Возвращает до трёх точных аспектов на разные дни выбранного месяца."""
    return _personal_events(chart, day=start, days=(end - start).days + 1, zone=zone, transits=WEEK_TRANSITS)[:3]


def _personal_events(
    chart: dict, *, day: date, days: int, zone: ZoneInfo, transits: dict[str, tuple[Body, str]],
) -> list[dict]:
    """Выбирает до четырёх ближайших точных аспектов на разные местные даты."""
    limit = day + timedelta(days=days)
    start, end = _local_midnight(day, zone), _local_midnight(limit, zone)
    points = {name: chart["positions"][name]["longitude"] for name in NATAL_POINTS}
    candidates = []
    for transit, (body, question) in transits.items():
        for ut, natal, aspect, degrees in _body_crossings(body, points, start=start, end=end):
            candidates.append((ut, transit, natal, aspect, degrees, question))

    events = {}
    for ut, transit, natal, aspect, degrees, question in sorted(candidates):
        instant = Time(ut).Utc().replace(tzinfo=UTC).astimezone(zone)
        local_day = instant.date()
        if day <= local_day < limit and local_day not in events:
            local_time = instant.isoformat(timespec="minutes")
            key = sha256(f"{local_time}|{transit}|{natal}|{degrees}".encode()).hexdigest()[:12]
            events[local_day] = {
                "local_time": local_time, "key": key,
                "sky_query": sky_event_query(instant),
                "transit": transit, "natal": natal, "aspect": aspect, "degrees": degrees,
                "question": question, "practice": transit_practice(natal, degrees),
            }
        if len(events) == 4:
            break
    return list(events.values())


def _closest_long_aspect(chart: dict, *, day: date, days: int, zone: ZoneInfo) -> dict | None:
    """Ищет ближайший подход к точному углу в периоде без пересечений."""
    start = _local_midnight(day, zone).ut
    end = _local_midnight(day + timedelta(days=days), zone).ut - _SECOND
    points = {name: chart["positions"][name]["longitude"] for name in NATAL_POINTS}
    candidates = []
    for transit, (body, _) in LONG_TRANSITS.items():
        for ut, longitude in _station_tracks(partial(_body_longitude, body), start, end):
            for natal, position in points.items():
                separation = abs(unwrap_longitude(longitude, position) - position)
                for aspect, degrees, _ in MAJOR_ASPECTS:
                    gap = abs(separation - degrees)
                    if gap <= LONG_APPROACH_LIMIT:
                        candidates.append((gap, ut, transit, natal, aspect, degrees))
    if not candidates:
        return None
    gap, ut, transit, natal, aspect, degrees = min(candidates)
    instant = Time(ut).Utc().replace(tzinfo=UTC).astimezone(zone)
    return {"local_time": instant.isoformat(timespec="minutes"), "sky_query": sky_event_query(instant),
            "transit": transit, "natal": natal,
            "aspect": aspect, "degrees": degrees, "deviation": round(gap, 2),
            "question": LONG_TRANSIT_QUESTIONS[transit], "practice": transit_practice(natal, degrees)}


def personal_calendar_periods(chart: dict, *, day: date, zone: ZoneInfo, longer: bool) -> list[dict]:
    """Группирует ближайшие даты по неделям или по трём периодам в 28 дней."""
    days, blocks, transits = (28, 3, LONG_TRANSITS) if longer else (7, 4, WEEK_TRANSITS)
    periods = []
    for index in range(blocks):
        start = day + timedelta(days=index * days)
        events = _personal_events(chart, day=start, days=days, zone=zone, transits=transits)
        period = {
            "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=days - 1)).isoformat(),
            "events": events,
        }
        if longer and not events:
            closest = _closest_long_aspect(chart, day=start, days=days, zone=zone)
            if closest:
                period["closest"] = closest
        periods.append(period)
    return periods


def build_finance_calendar(chart: dict, *, day: date, zone: str) -> dict:
    """Выбирает до одной даты для каждого из четырёх периодов ближайших 30 дней."""
    tz = ZoneInfo(zone)
    limit = day + timedelta(days=30)
    start, end = _local_midnight(day, tz), _local_midnight(limit, tz)
    points = {name: chart["positions"][name]["longitude"] for name in FINANCE_FOCUSES}
    periods = defaultdict(list)
    for transit, body in FINANCE_TRANSITS.items():
        for ut, natal, aspect, degrees in _body_crossings(body, points, start=start, end=end):
            instant = Time(ut).Utc().replace(tzinfo=UTC).astimezone(tz)
            days_after_start = (instant.date() - day).days
            if 0 <= days_after_start < 30:
                periods[min(days_after_start // 7, 3)].append((instant, transit, natal, aspect, degrees, ut))

    events = []
    last_dates: dict[str, date] = {}
    for period in sorted(periods):
        candidates = periods[period]
        instant, transit, natal, aspect, degrees, ut = min(
            candidates, key=lambda item: (item[2] in last_dates, item),
        )
        event_day = instant.date()
        topic, question, measure = FINANCE_FOCUSES[natal]
        repeat_of = last_dates.get(natal)
        if repeat_of:
            question, measure = FINANCE_FOLLOWUPS[natal]
        last_dates[natal] = event_day
        events.append({
            "local_date": event_day.isoformat(),
            "local_time": instant.isoformat(timespec="seconds"),
            "transit": transit, "natal": natal, "aspect": aspect, "degrees": degrees,
            "longitudes": {"transit": _body_longitude(FINANCE_TRANSITS[transit], ut), "natal": points[natal]},
            "topic": topic, "question": question, "measure": measure,
            **({"repeat_of": repeat_of.isoformat()} if repeat_of else {}),
        })
    return {
        "timezone": zone,
        "start_date": day.isoformat(),
        "end_date": (limit - timedelta(days=1)).isoformat(),
        "events": events,
    }
