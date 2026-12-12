"""Раскладка схемы эклиптики по рассчитанным координатам отчёта."""

from datetime import datetime, timedelta
from hashlib import blake2s
from math import cos, floor, radians, sin

from app.services.astro.chart import SIGNS, whole_sign_houses
from app.services.astro.ephemeris import DATE_ONLY_MODE, EPHEMERIS_MODE
from app.services.astro.interpretation import ASPECT_QUESTIONS, HOUSE_GUIDE, SIGN_QUESTIONS, aspect_observation
from app.services.astro.local_birth_time import format_utc_offset
from app.services.astro.relationship import BODIES
from app.services.reports.calculation_facts import moon_transition_description

SIGN_LABELS = ("Ов", "Тл", "Бл", "Рк", "Лв", "Дв", "Вс", "Ск", "Ст", "Кз", "Вд", "Рб")
ASPECT_STYLES = {
    "соединение": "aligned",
    "секстиль": "flowing",
    "квадрат": "tense",
    "трин": "flowing",
    "оппозиция": "tense",
}
LABEL_SPACING = 14
PAIR_LABELS = ("Сол", "Лун", "Мер", "Вен", "Мар")
PAIR_RINGS = ((201, "zodiac"), (177, "field"), (138, "second"), (93, "first"))
WHEEL_ASPECT_LIMIT = 8
CHART_TITLES = (
    ("natal", "Карта рождения"), ("partner", "Карта второго человека"), ("solar", "Карта солнечного возвращения"),
)
REPORT_ASPECT_POINTS = {
    "finance_report": ("natal", {"Меркурий", "Венера", "Марс", "Юпитер", "Сатурн"}),
    "relationship_report": ("natal", {"Солнце", "Луна", "Меркурий", "Венера", "Марс"}),
    "solar_year_report": ("solar", {"Солнце", "Луна", "Меркурий", "Марс", "Юпитер", "Сатурн"}),
    "vip_all_reports": ("natal", {"Солнце", "Луна", "Меркурий", "Венера", "Марс", "Юпитер", "Сатурн"}),
}


def _point(longitude: float, radius: float, origin: float) -> tuple[float, float]:
    """Переводит долготу в координаты на круге с заданной ориентацией."""
    angle = radians(longitude - origin + 180)
    return round(210 + radius * cos(angle), 2), round(210 - radius * sin(angle), 2)


def _label_angles(positions: dict, spacing: int = LABEL_SPACING) -> dict[str, float]:
    """Раздвигает подписи близких точек, оставляя маркеры на исходных долготах."""
    ordered = sorted((value["longitude"], name) for name, value in positions.items())
    cut = max(
        range(len(ordered)),
        key=lambda i: ordered[(i + 1) % len(ordered)][0] - ordered[i][0] + (360 if i == len(ordered) - 1 else 0),
    ) + 1
    ordered = ordered[cut:] + [(angle + 360, name) for angle, name in ordered[:cut]]
    # Соседние группы с пересекающимися подписями получают общий центр.
    groups: list[tuple[int, float]] = []
    for index, (angle, _) in enumerate(ordered):
        groups.append((1, angle - index * spacing))
        while len(groups) > 1 and groups[-2][1] > groups[-1][1]:
            count, center = groups.pop()
            previous_count, previous_center = groups.pop()
            total = count + previous_count
            groups.append((total, (center * count + previous_center * previous_count) / total))
    fitted = (center for count, center in groups for _ in range(count))
    return {name: center + i * spacing for i, ((_, name), center) in enumerate(zip(ordered, fitted, strict=True))}


def _wheel(positions: dict, aspects: list[dict]) -> dict:
    """Раскладывает границы знаков, точки и линии между ними."""
    origin = positions.get("Асцендент", {}).get("longitude", 0)
    labels = _label_angles(positions)
    leaders = {
        name: {"point": _point(item["longitude"], 158, origin), "label": _point(labels[name], 131, origin)}
        for name, item in positions.items()
    }
    sectors = [
        {"from": _point(i * 30, 169, origin), "to": _point(i * 30, 194, origin),
         "label_point": _point(i * 30 + 15, 182, origin), "label": label, "name": name}
        for i, (label, name) in enumerate(zip(SIGN_LABELS, SIGNS, strict=True))
    ]
    lines = [
        {"from": _point(positions[item["first"]]["longitude"], 104, origin),
         "to": _point(positions[item["second"]]["longitude"], 104, origin),
         "first": item["first"], "second": item["second"],
         "style": ASPECT_STYLES[item["type"]], "name": f"{item['first']} и {item['second']} — {item['type']}"}
        for item in aspects[:WHEEL_ASPECT_LIMIT]
    ]
    return {"leaders": leaders, "sectors": sectors, "aspects": lines}


def _chart_rows(positions: dict, *, date_only: bool) -> list[dict]:
    """Готовит одинаковую легенду для схемы в PDF и онлайн-отчёте."""
    return [
        {
            "number": "AC" if name == "Асцендент" else str(index),
            "name": name, "sign": item["sign"], "house": None if date_only else item.get("house"),
            "longitude": None if date_only else f"{int(item['longitude'] * 100) / 100:.2f}°",
        }
        for index, (name, item) in enumerate(positions.items(), start=1)
    ]


def _house_guide(positions: dict, rows: list[dict]) -> list[dict]:
    """Восстанавливает схему целых знаков по сохранённому асценденту."""
    ascendant = positions.get("Асцендент", {})
    longitude = ascendant.get("longitude")
    if not _valid_degree(longitude, 360) or not any(row["house"] is not None for row in rows):
        return []
    houses = whole_sign_houses(longitude)
    if ascendant.get("sign") != houses[0]["sign"]:
        return []
    grouped: list[list[str]] = [[] for _ in houses]
    grouped[0].append("Асцендент")
    for row in rows:
        number = row["house"]
        if number is None:
            continue
        if type(number) is not int or not 1 <= number <= 12 or row["sign"] != houses[number - 1]["sign"]:
            return []
        if row["name"] != "Асцендент":
            grouped[number - 1].append(row["name"])
    return [
        {"number": house["number"], "sign": house["sign"], "theme": theme, "question": question, "points": points}
        for house, (theme, question), points in zip(houses, HOUSE_GUIDE, grouped, strict=True)
    ]


def chart_figures(data: dict | None, *, birth_city: str | None) -> list[dict]:
    """Готовит схему и таблицу из сохранённых фактов."""
    if not data:
        return []
    results = []
    for key, title in CHART_TITLES:
        chart = data.get(key)
        if not chart or not chart["positions"]:
            continue
        date_only = chart.get("mode", data["mode"]) == DATE_ONLY_MODE
        if date_only:
            title = "Знаки второй анкеты по дате рождения" if key == "partner" else "Знаки по дате рождения"
        details = moon_transition_description(chart) if date_only else ""
        if key == "solar":
            local = datetime.fromisoformat(chart["local_time"])
            city = chart["city"] or birth_city or chart["timezone"]
            details = f"{local:%d.%m.%Y в %H:%M} · {city}"
            title += f" · {chart['year']}"
        rows = _chart_rows(chart["positions"], date_only=date_only)
        results.append({
            "key": key, "title": title, "details": details,
            "source": data["source"], "rows": rows, "has_houses": any(row["house"] for row in rows),
            "houses": [] if date_only else _house_guide(chart["positions"], rows),
            "wheel": None if date_only else _wheel(chart["positions"], chart["aspects"]),
            "time_comparison": _birth_time_comparison_view(chart) if not date_only and key != "solar" else None,
        })
    return results


def _valid_degree(value: object, stop: float) -> bool:
    """Принимает только конечные числа внутри диапазона угла."""
    return type(value) in (int, float) and 0 <= value < stop


def _birth_time_point(point: object) -> dict | None:
    """Форматирует долготу без округления через границу знака."""
    if not isinstance(point, dict) or point.get("sign") not in SIGNS or not _valid_degree(point.get("longitude"), 360):
        return None
    angle = f"{floor(point['longitude'] * 100) / 100:.2f}".replace(".", ",")
    house = point.get("house")
    return {"sign": point["sign"], "angle": f"{angle}°",
            "house": house if type(house) is int and 1 <= house <= 12 else None}


def _birth_time_comparison_view(chart: dict) -> dict | None:
    """Готовит три колонки сохранённого сравнения для страницы карты."""
    comparison = chart.get("birth_time_comparison")
    if not isinstance(comparison, dict):
        return None
    samples = comparison.get("samples")
    if not isinstance(samples, list) or len(samples) != 3:
        return None
    columns = []
    moments = []
    for sample, offset in zip(samples, (-15, 0, 15), strict=True):
        if not isinstance(sample, dict) or sample.get("offset_minutes") != offset:
            return None
        try:
            moment = datetime.fromisoformat(sample["local_time"])
        except (KeyError, TypeError, ValueError):
            return None
        shift = moment.utcoffset()
        moon = _birth_time_point(sample.get("moon"))
        if shift is None or moon is None:
            return None
        moments.append(moment)
        columns.append({"utc_offset": format_utc_offset(int(shift.total_seconds())),
                        "ascendant": _birth_time_point(sample.get("ascendant")), "moon": moon})
    if moments[1] - moments[0] != timedelta(minutes=15) or moments[2] - moments[1] != timedelta(minutes=15):
        return None
    same_day = len({moment.date() for moment in moments}) == 1
    same_zone = len({column["utc_offset"] for column in columns}) == 1
    labels = ("15 минут раньше", "Время анкеты", "15 минут позже")
    for column, moment, label in zip(columns, moments, labels, strict=True):
        column["label"] = label
        column["clock"] = moment.strftime("%H:%M" if same_day else "%d.%m %H:%M")
    ascendants = {column["ascendant"]["sign"] for column in columns if column["ascendant"]}
    affected_signs = ["Асцендент"] if len(ascendants) > 1 else []
    changed_houses = 0
    changes = comparison.get("changes")
    for entry in changes if isinstance(changes, list) else ():
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or name not in chart["positions"]:
            continue
        signs, houses = entry.get("signs"), entry.get("houses")
        if isinstance(signs, list) and all(sign in SIGNS for sign in signs) and len(set(signs)) > 1:
            affected_signs.append(name)
        if isinstance(houses, list) and all(type(house) is int and 1 <= house <= 12 for house in houses):
            changed_houses += int(len(set(houses)) > 1)
    return {"columns": columns, "signs": ", ".join(affected_signs), "changed_houses": changed_houses,
            "date": moments[1].strftime("%d.%m.%Y") if same_day else None,
            "common_offset": columns[1]["utc_offset"] if same_zone else None}


def _pair_markers(chart: object, mode: object, *, ring: str, radius: int, label_radius: int) -> dict:
    """Раскладывает пять сохранённых долгот одной карты на общем круге."""
    if not isinstance(chart, dict) or chart.get("mode", mode) != EPHEMERIS_MODE:
        return {}
    points = chart.get("positions")
    if not isinstance(points, dict):
        return {}
    positions = {}
    for name in BODIES:
        body = points.get(name)
        if not isinstance(body, dict) or not _valid_degree(body.get("longitude"), 360):
            return {}
        positions[name] = body
    labels = _label_angles(positions, spacing=21)
    return {
        name: {"name": name, "ring": ring, "label": short, "point": _point(positions[name]["longitude"], radius, 0),
               "label_point": _point(labels[name], label_radius, 0)}
        for name, short in zip(BODIES, PAIR_LABELS, strict=True)
    }


def relationship_wheel(snapshot: dict | None) -> dict | None:
    """Показывает сопоставление двух карт по сохранённым долготам и аспектам."""
    if not isinstance(snapshot, dict):
        return None
    comparison = snapshot.get("comparison")
    if not isinstance(comparison, dict) or comparison.get("partial") is not False:
        return None
    mode = snapshot.get("mode")
    first = _pair_markers(snapshot.get("natal"), mode, ring="first", radius=93, label_radius=114)
    second = _pair_markers(snapshot.get("partner"), mode, ring="second", radius=138, label_radius=157)
    if not first or not second:
        return None
    aspects = []
    items = comparison.get("aspects")
    for row in items[:6] if isinstance(items, list) else ():
        if not isinstance(row, dict):
            continue
        left, right, kind, orb = (row.get(field) for field in ("first", "second", "type", "orb"))
        if (not all(isinstance(value, str) for value in (left, right, kind))
                or left not in first or right not in second or kind not in ASPECT_STYLES
                or not _valid_degree(orb, 180)):
            continue
        aspects.append({"from": first[left]["point"], "to": second[right]["point"], "style": ASPECT_STYLES[kind],
                        "name": f"{left} и {right} · {kind} · {orb:.2f}°"})
    sectors = [
        {"from": _point(i * 30, 177, 0), "to": _point(i * 30, 201, 0),
         "label_point": _point(i * 30 + 15, 189, 0), "label": label}
        for i, label in enumerate(SIGN_LABELS)
    ]
    return {"rings": PAIR_RINGS, "sectors": sectors, "aspects": aspects, "points": [*first.values(), *second.values()]}


def _saved_aspects(chart: dict, positions: dict):
    """Пропускает повреждённые аспекты или ссылки на точки вне сохранённой карты."""
    stored = chart.get("aspects")
    if not isinstance(stored, list):
        return
    for item in stored:
        if not isinstance(item, dict):
            continue
        first, second = item.get("first"), item.get("second")
        kind, orb = item.get("type"), item.get("orb")
        if (isinstance(first, str) and isinstance(second, str) and first != second
                and first in positions and second in positions and isinstance(kind, str)
                and kind in ASPECT_STYLES and _valid_degree(orb, 180)):
            yield first, second, kind, orb


def _aspect_key(chart: str, first: str, second: str, kind: str) -> str:
    """Сохраняет адрес аспекта при смене порядка точек или оформления отчёта."""
    reference = "\0".join((chart, *sorted((first, second)), kind))
    return blake2s(reference.encode(), digest_size=8).hexdigest()


def report_aspect_observations(product_code: str, snapshot: dict | None) -> list[dict]:
    """Выбирает до трёх разных пар точек для темы отчёта из сохранённой карты."""
    selection = REPORT_ASPECT_POINTS.get(product_code)
    if not selection or not snapshot:
        return []
    chart_key, points = selection
    chart = snapshot.get(chart_key)
    if not isinstance(chart, dict) or chart.get("mode", snapshot.get("mode")) != EPHEMERIS_MODE:
        return []
    positions = chart.get("positions")
    if not isinstance(positions, dict):
        return []
    positions = {
        name: position for name, position in positions.items()
        if name in points and isinstance(position, dict) and position.get("sign") in SIGNS
        and _valid_degree(position.get("longitude"), 360)
    }
    candidates = sorted(_saved_aspects(chart, positions), key=lambda row: (row[3], *sorted(row[:2]), row[2]))
    used_pairs = set()
    observations = []
    for first, second, kind, orb in candidates:
        pair = frozenset((first, second))
        if pair in used_pairs:
            continue
        used_pairs.add(pair)
        angle = abs((positions[first]["longitude"] - positions[second]["longitude"] + 180) % 360 - 180)
        observations.append({
            "chart_key": chart_key, "key": _aspect_key(chart_key, first, second, kind),
            "first": first, "second": second, "type": kind, "orb": f"{orb:.2f}°", "angle": f"{angle:.2f}°",
            "practice": aspect_observation(first, second, kind),
        })
        if len(observations) == 3:
            break
    return observations


def has_natal_chart(snapshot: dict | None) -> bool:
    """Проверяет наличие сохранённой карты для кнопки мини-разбора."""
    if not isinstance(snapshot, dict) or not snapshot.get("source"):
        return False
    natal = snapshot.get("natal")
    return isinstance(natal, dict) and bool(natal.get("positions"))


def chart_review(
    snapshot: dict | None, *, include_wheel: bool = True, include_aspects: bool = False,
    include_time_comparison: bool = False,
) -> list[dict]:
    """Выбирает пригодные точки и аспекты из сохранённого отчёта без нового расчёта."""
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("source"), str):
        return []
    reviews = []
    for key, title in CHART_TITLES:
        chart = snapshot.get(key)
        if not isinstance(chart, dict) or not isinstance(chart.get("positions"), dict):
            continue
        mode = chart.get("mode", snapshot.get("mode"))
        if mode not in (DATE_ONLY_MODE, EPHEMERIS_MODE):
            continue
        date_only = mode == DATE_ONLY_MODE
        uncertain = chart.get("signs_uncertain")
        excluded = ["Асцендент", *(uncertain if isinstance(uncertain, list) else [])] if date_only else []
        positions = {
            name: item for name, item in chart["positions"].items()
            if isinstance(name, str) and name and name not in excluded and isinstance(item, dict)
            and item.get("sign") in SIGNS and (date_only or _valid_degree(item.get("longitude"), 360))
        }
        if not positions:
            continue
        if key == "solar" and isinstance(chart.get("year"), int):
            title += f" · {chart['year']}"
        rows = _chart_rows(positions, date_only=date_only)
        houses = [] if date_only else _house_guide(positions, rows)
        for row in rows:
            if type(row["house"]) is not int or not 1 <= row["house"] <= 12:
                row["house"] = None
            row["question"] = SIGN_QUESTIONS[row["sign"]]
        aspects = [
            {"key": _aspect_key(key, first, second, kind), "first": first, "second": second,
             "type": kind, "orb": f"{orb:.2f}°",
             "question": ASPECT_QUESTIONS[kind], "practice": aspect_observation(first, second, kind)}
            for first, second, kind, orb in _saved_aspects(chart, positions)
        ] if (include_wheel or include_aspects) and not date_only else []
        review = {
            "key": key, "title": title, "source": snapshot["source"], "rows": rows, "aspects": aspects,
            "houses": houses,
            "wheel": _wheel(positions, aspects) if include_wheel and not date_only else None,
        }
        if date_only and (transition := moon_transition_description(chart)):
            review["moon_transition"] = transition
        if include_time_comparison and not date_only and key != "solar":
            if comparison := _birth_time_comparison_view(chart):
                review["time_comparison"] = comparison
        reviews.append(review)
    return reviews
