"""Собирает локальные языковые редакции из проверенных числовых полей снимка."""

from __future__ import annotations

import base64
import csv
from functools import lru_cache
from pathlib import Path

from app.localization import LOCALES, locale
from app.services.reports.child_observations import CHILD_FOCUS_LABELS

PLANETS = "Солнце Луна Меркурий Венера Марс Юпитер Сатурн Уран Нептун Плутон Асцендент".split()
SIGNS = "Овен Телец Близнецы Рак Лев Дева Весы Скорпион Стрелец Козерог Водолей Рыбы".split()
ANGLES = (0, 60, 90, 120, 180)


@lru_cache(maxsize=6)
def vocabulary(code: str) -> dict[str, str]:
    """Загружает проверенные подписи и упражнения для одного языка."""
    with (LOCALES / "report.psv").open(encoding="utf-8") as stream:
        return {row["key"]: row[code] for row in csv.DictReader(stream, delimiter="|")}


@lru_cache(maxsize=3)
def report_font(code: str) -> str:
    """Встраивает локальное подмножество Noto для печати без доступа к сети."""
    suffix = {"zh": "SC", "ja": "JP"}.get(code)
    if not suffix:
        return ""
    folder = Path(__file__).resolve().parents[3] / "templates/reports/fonts"
    return base64.b64encode((folder / f"NotoSans{suffix}.ttf").read_bytes()).decode("ascii")


def edition(code: str, product: str, data: dict, *, worksheet: bool = False) -> dict:
    """Формирует главы по снимку заказа, сохраняя точность анкеты и фокус продукта."""
    code = locale(code)
    w = vocabulary(code)
    planets = dict(zip(PLANETS, w["planets"].split("/"), strict=True))
    signs = dict(zip(SIGNS, w["signs"].split("/"), strict=True))
    areas = dict(zip(PLANETS, w["areas"].split("/"), strict=True))
    angles = dict(zip(ANGLES, w["angle"].split("/"), strict=True))
    paired = bool(data.get("comparison"))
    title = w["pair" if paired else product]
    pages = []

    def add(heading: str, rows: list, *, size: int = 5, kind: str = "cards", lead: str = "") -> None:
        """Разбивает строки на страницы до печати с учётом места для заголовка."""
        for start in range(0, len(rows), size):
            pages.append(dict(heading=heading, rows=rows[start:start + size], lead=lead, kind=kind))

    def chart(key: str, focus: tuple[str, ...]) -> None:
        """Отделяет положение на карте от вопросов для самостоятельного разбора."""
        source = data.get(key) or {}
        positions = source.get("positions", {})
        context = source.get("local_time", "").replace("T", " ") if key == "solar" else ""
        rows, prompts = [], {}
        for name in dict.fromkeys([*focus, *PLANETS]):
            p = positions.get(name) or {}
            sign = p.get("sign")
            if name not in planets or sign not in signs:
                continue
            suffix = ""
            if isinstance(p.get("longitude"), (int, float)):
                suffix += f" · {p['longitude'] % 30:.2f}°"
            if p.get("house"):
                suffix += f" · {w['house']} {p['house']}"
            rows.append((planets[name], signs[sign] + suffix))
            if name in focus:
                label = f"{areas[name]} · {planets[name]} / {signs[sign]}"
                prompts.setdefault(sign, []).append(label)
        if not source.get("birth_utc") and key != "solar" and positions:
            context = w["partial"]
        add(w[key], rows, size=11, kind="table", lead=context)
        add(w["questions"] + " · " + w[key],
            [("  +  ".join(labels), w[f"s{SIGNS.index(sign)}"]) for sign, labels in prompts.items()])
        if product != "free_mini_report":
            aspects(key)

    def aspects(key: str) -> None:
        """Сопоставляет углы, орбисы и вопросы без интерпретации пропущенных полей."""
        rows = []
        for aspect in (data.get(key) or {}).get("aspects", []):
            a, b, angle = aspect.get("first"), aspect.get("second"), aspect.get("target_degrees")
            if a not in planets or b not in planets or angle not in angles:
                continue
            orb = aspect.get("orb")
            detail = f" · {w['orb']} {orb:.2f}°" if isinstance(orb, (float, int)) else ""
            rows.append((f"{planets[a]} / {planets[b]} · {angles[angle]} {angle}°{detail}", w[f"a{angle}"]))
        add(w["aspects"] + " · " + w[key], rows, size=6)

    def exercise(key: str) -> None:
        """Собирает вариант практики и лист для двух записей."""
        add(w[key], [(w["baseline"], w[key+"1"]), (w["experiment"], w[key+"2"]),
                     (w["review"], w["compare"])], kind="exercise")
        if product != "free_mini_report":
            add(w["journal"] + " · " + w[key], [(str(i), w["write"]) for i in (1, 2)], kind="journal")

    finance = product in {"finance_report", "vip_all_reports"}
    solar = product in {"solar_year_report", "vip_all_reports"}
    relations = product in {"relationship_report", "vip_all_reports"}
    focus = ["Солнце", "Луна", "Меркурий"]
    if finance:
        focus += ["Венера", "Сатурн"]
    elif product == "career_report":
        focus += ["Марс", "Юпитер"]
    elif product != "free_mini_report":
        focus += ["Венера", "Марс"]
    if not worksheet:
        chart("natal", tuple(focus))
        if paired:
            chart("partner", tuple(focus))
            aspects("comparison")
    if finance:
        task = (data.get("finance_focus") or {}).get("code")
        exercise(task if task in {"income", "work", "spending"} else "spending")
        calendar = data.get("finance_calendar") or {}
        events = []
        for event in calendar.get("events", []):
            a, b, degrees = event["transit"], event["natal"], event["degrees"]
            if a in planets and b in planets and degrees in angles:
                when = event["local_time"][:16].replace("T", " ")
                events.append((f"{when} · {planets[a]} / {planets[b]} · {angles[degrees]} {degrees}°", w[f"a{degrees}"]))
        if events and not worksheet:
            add(w["calendar"], events, size=4, lead=calendar["timezone"] + " · " + w["calendar_note"])
    if product == "career_report":
        exercise("career")
        if not worksheet:
            exercise("work")
    if relations:
        exercise("talk")
        if paired:
            exercise("pair")
    if product == "child_report":
        label = (data.get("child_observations") or {}).get("focus_label")
        task = next((k for k, v in CHILD_FOCUS_LABELS.items() if v == label), "transition")
        exercise(task)
        if not worksheet:
            for other in CHILD_FOCUS_LABELS:
                if task != other:
                    exercise(other)
    if solar and data.get("solar"):
        chart("solar", ("Солнце", "Луна", "Юпитер", "Сатурн"))
        exercise("solar")
        for period in (data.get("solar_months") or {}).get("periods", []):
            month = period.get("personal_month") or {}
            if f"n{month.get('number')}" not in w:
                continue
            heading = f"{w['month']} {period['quarter']}"
            if not pages or pages[-1]["heading"] != heading:
                add(heading, [(w["review"], w["solar2"])])
            pages[-1]["rows"].append((f"{period['start_date']} — {period['end_date']}",
                f"{w['review']} · {period['review_date']} · " + w[f"n{month['number']}"]))
    numbers = data.get("numerology") or {}
    if numbers.get("life_path") and not worksheet:
        details = f"{w['path']} · {numbers['formula']}"
        if product == "free_mini_report" and pages:
            pages[-1]["lead"] = details
        else:
            cycle = data.get("pair_numerology") or numbers
            months = []
            for item in cycle.get("months", []) + cycle.get("following_months", []):
                parts = [item["first"], item["second"]] if "first" in item else [item]
                lines = [str(v["number"]) + " · " + w[f"n{v['number']}"] for v in parts if f"n{v['number']}" in w]
                if lines:
                    months.append((item["period"], " / ".join(lines)))
            add(w["cycle"], months, size=4 if paired else 6, lead=details)
    if not pages:
        raise ValueError("Нет данных для выбранной редакции отчёта")
    return {"code": code, "title": title, "pages": pages, "worksheet": worksheet}


def edition_text(book: dict) -> str:
    """Сохраняет тот же разбор в формате читалки и краткой выдачи бота."""
    parts = []
    for page in book["pages"]:
        parts.append("# " + page["heading"])
        if page["lead"]:
            parts.append("• " + page["lead"])
        parts.extend(f"• {a} — {b}" for a, b in page["rows"])
    parts.append("• " + vocabulary(book["code"])["note"])
    return "\n".join(parts)
