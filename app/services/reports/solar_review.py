"""Сохраняет сверки соляра и экспортирует их в личный календарь."""

import asyncio
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from fastapi import Response

from app.models.report import Report
from app.services.astro.ephemeris import solar_cycle_calendar
from app.services.astro.local_birth_time import load_birth_zone
from app.services.astro.numerology import numerology_snapshot
from app.services.astro.positions import SOURCE
from app.services.astro.solar_options import SOLAR_PRODUCTS
from app.services.reports.calendar_export import CalendarEvent, private_calendar_attachment, render_calendar
from app.services.reports.practice_links import PracticeLink
from app.services.reports.solar_note_content import QUARTER_NOTE_FIELDS
from app.services.reports.solar_roadmap import with_solar_roadmap
from app.services.reports.solar_goal_example import build_solar_goal_example
from app.services.reports.transit_details import transit_details

SOLAR_CALENDAR_FILENAME = "astro-ai-solar-reviews.ics"
SOLAR_MONTHS_FILENAME = "astro-ai-solar-months.ics"

TRANSIT_TOPICS = {
    "Юпитер": "новые возможности",
    "Сатурн": "предел нагрузки",
    "Уран": "перемены в привычном распорядке",
    "Нептун": "ожидания и факты",
    "Плутон": "устойчивые привычки",
}

REVIEW_TASKS = (
    (
        "Сверить приоритет",
        "Пересмотри исходный приоритет. Назови один видимый результат "
        "и следующий шаг с понятным сроком.",
        "Какой критерий поможет оценить изменения по теме «{topic}»?",
    ),
    (
        "Проверить одну идею",
        "Сделай небольшую пробу. Запиши, что получилось, сколько времени ушло "
        "и какой отклик удалось получить.",
        "Какое наблюдение по теме «{topic}» повлияло на следующий шаг?",
    ),
    (
        "Выбрать, что повторить",
        "Сравни две попытки. Оставь один рабочий способ "
        "и выбери одну нагрузку, которую можно сократить.",
        "Какой способ по теме «{topic}» получится повторить в обычном ритме?",
    ),
    (
        "Подвести итоги цикла",
        "Сравни итог с начальным приоритетом. Запиши один вывод "
        "и выбери, что перенести в следующий цикл.",
        "Чем последняя запись по теме «{topic}» отличается от первой?",
    ),
)

def solar_quarter_overview(reviews: dict | None, periods: Sequence[dict]) -> dict[int, dict]:
    """Связывает сохранённые кварталы с тремя периодами и датой их общей сверки."""
    overview = {}
    if not isinstance(reviews, dict):
        return overview
    quarters = reviews.get("quarters")
    if not isinstance(quarters, list):
        return overview
    for quarter in quarters:
        if not isinstance(quarter, dict):
            continue
        number = quarter.get("number")
        if not isinstance(number, int) or not 1 <= number <= len(QUARTER_NOTE_FIELDS):
            continue
        if not isinstance(quarter.get("title"), str) or not isinstance(quarter.get("action"), str):
            continue
        group = [period for period in periods if period.get("quarter") == number]
        if len(group) != 3:
            continue
        anchor = next((period for period in group if period.get("quarterly")
                       and period.get("review_date") == quarter.get("review_date")), None)
        if not anchor:
            continue
        fields = list(QUARTER_NOTE_FIELDS[number - 1])
        marker = f"Соляр · квартал {number}"
        overview[number] = {
            "number": number, "title": quarter["title"], "action": quarter["action"], "question": quarter.get("question"),
            "start_date": group[0]["start_date"], "end_date": group[-1]["end_date"], "review_date": anchor["review_date"],
            "review_period": anchor["number"], "periods": [period["number"] for period in group],
            "fields": fields, "note_marker": marker,
            "note_template": "\n\n".join([marker, *(f"{field} —" for field in fields)]),
        }
        if details := transit_details(quarter.get("review_event")):
            overview[number]["transit_details"] = details
    return overview


def solar_review_schedule(calendar: dict | None) -> dict | None:
    """Выбирает дату около середины квартала и привязывает её к действию."""
    if not calendar or len(calendar.get("quarters", [])) != 4:
        return None
    quarters = []
    for quarter, (title, action, question) in zip(calendar["quarters"], REVIEW_TASKS, strict=True):
        start = date.fromisoformat(quarter["start_date"])
        end = date.fromisoformat(quarter["end_date"])
        midpoint = start + (end - start) // 2
        event = min(quarter["events"], key=lambda item: (
            abs(date.fromisoformat(item["local_date"]) - midpoint), item["local_date"],
        ), default=None)
        topic = TRANSIT_TOPICS.get(event["transit"]) if event else None
        quarters.append({
            **quarter,
            "review_date": event["local_date"] if event else midpoint.isoformat(),
            "review_event": event,
            "question": question.format(topic=topic) if topic else None,
            "title": title,
            "action": action,
        })
    return {"timezone": calendar["timezone"], "quarters": quarters}


def solar_month_planner(reviews: dict, birth_date: date | str | None, *, solar: dict | None = None) -> dict | None:
    """Разбивает местные даты каждого квартала на три периода с личной сверкой."""
    zone = reviews["timezone"]
    timezone = load_birth_zone(zone)
    periods = []
    previous_month = None
    for quarter in reviews["quarters"]:
        first = date.fromisoformat(quarter["start_date"])
        last = date.fromisoformat(quarter["end_date"])
        days = (last - first).days
        if days < 3:
            return None
        anchor = date.fromisoformat(quarter["review_date"])
        for index in range(3):
            start = first + timedelta(days=days * index // 3)
            end = first + timedelta(days=days * (index + 1) // 3)
            quarterly = start <= anchor < end
            review = anchor if quarterly else start + timedelta(days=(end - start).days // 2)
            month = (review.year, review.month)
            numbers = numerology_snapshot(
                birth_date, zone, now=datetime.combine(review, time(12), timezone),
                practice_offset=int(month == previous_month),
            )
            if numbers is None:
                return None
            previous_month = month
            periods.append({
                "number": len(periods) + 1, "quarter": quarter["number"],
                "start_date": start.isoformat(), "end_date": (end - date.resolution).isoformat(),
                "review_date": review.isoformat(), "quarterly": quarterly,
                "personal_month": numbers["months"][0],
            })
    planner = with_solar_roadmap({"timezone": zone, "periods": periods}, solar)
    if example := build_solar_goal_example(planner, solar):
        planner["goal_example"] = example
    return planner


def _legacy_solar_parameters(snapshot: dict) -> tuple[dict, str, str] | None:
    """Читает исходные значения прежнего отчёта той же версии эфемерид."""
    if snapshot.get("source") != SOURCE:
        return None
    solar = snapshot.get("solar") or {}
    natal = snapshot.get("natal") or {}
    positions = natal.get("positions") or {}
    value, zone = solar.get("local_time"), solar.get("timezone")
    if not positions.get("Солнце") or not isinstance(value, str) or not isinstance(zone, str):
        return None
    try:
        if datetime.fromisoformat(value).utcoffset() is None:
            return None
        load_birth_zone(zone)
    except ValueError:
        return None
    chart = {"positions": positions, "ascendant_position": positions.get("Асцендент")}
    return chart, value, zone


def has_solar_reviews(report: Report) -> bool:
    """Определяет доступность выгрузки по готовому PDF без пересчёта на витрине."""
    if (
        report.status != "ready"
        or not report.pdf_file_path
        or report.product_code not in SOLAR_PRODUCTS
    ):
        return False
    snapshot = report.chart_data or {}
    return bool(snapshot.get("solar_reviews") or _legacy_solar_parameters(snapshot))


async def get_solar_reviews(report: Report) -> dict | None:
    """Читает зафиксированные даты либо восстанавливает их из сохранённой карты."""
    if not has_solar_reviews(report):
        return None
    snapshot = report.chart_data or {}
    if reviews := snapshot.get("solar_reviews"):
        return reviews
    if parameters := _legacy_solar_parameters(snapshot):
        chart, starts_at, zone = parameters
        calendar = await asyncio.to_thread(
            solar_cycle_calendar, chart, starts_at=starts_at, zone=zone,
        )
        return solar_review_schedule(calendar)
    return None


def get_solar_months(report: Report) -> dict | None:
    """Возвращает планер, зафиксированный для готового отчёта о соляре."""
    if report.status == "ready" and report.pdf_file_path and report.product_code in SOLAR_PRODUCTS:
        snapshot = report.chart_data
        if not isinstance(snapshot, dict):
            return None
        planner = snapshot.get("solar_months")
        periods = planner.get("periods") if isinstance(planner, dict) else None
        if snapshot.get("solar_reviews") and isinstance(periods, (list, tuple)) and len(periods) == 12:
            return {**with_solar_roadmap(planner, snapshot.get("solar")), "quarter_reviews": snapshot["solar_reviews"]}
    return None


async def rebuild_solar_planner_snapshot(report: Report, birth_date: date | str) -> dict | None:
    """Восстанавливает недостающий планер по сохранённому расчёту раннего PDF."""
    snapshot = report.chart_data
    if not isinstance(snapshot, dict) or snapshot.get("solar_months") is not None:
        return None
    reviews = await get_solar_reviews(report)
    if reviews and (planner := solar_month_planner(reviews, birth_date, solar=snapshot.get("solar"))):
        return {**snapshot, "solar_reviews": reviews, "solar_months": planner}
    return None


def _quarter_review_event(
    quarter: dict, *, bot_id: int, report_id: int, url: str | None = None,
) -> CalendarEvent:
    """Сохраняет идентичность квартальной сверки в обеих выгрузках."""
    return CalendarEvent(
        f"solar-review:{bot_id}:{report_id}:{quarter['number']}",
        date.fromisoformat(quarter["review_date"]),
        f"Astro AI · квартал {quarter['number']} · {quarter['title']}",
        quarter["action"],
        url,
    )


def solar_reviews_ical(
    reviews: dict, *, bot_id: int, report_id: int, created_at: datetime,
    quarter_urls: dict[int, str | None] | None = None,
) -> str:
    """Пишет четыре события на весь день со стабильными непрозрачными UID."""
    urls = quarter_urls or {}
    events = (
        _quarter_review_event(quarter, bot_id=bot_id, report_id=report_id, url=urls.get(quarter["number"]))
        for quarter in reviews["quarters"]
    )
    return render_calendar(events, label="Solar Reviews", created_at=created_at)


def solar_reviews_response(report: Report, reviews: dict, link: PracticeLink | None = None) -> Response:
    """Отдаёт календарь как вложение с приватными заголовками."""
    quarter_urls = {}
    if link and (planner := get_solar_months(report)):
        quarter_urls = {
            period["quarter"]: link.journal_period_url(period["number"])
            for period in planner["periods"] if period["quarterly"]
        }
    content = solar_reviews_ical(
        reviews, bot_id=report.bot_id, report_id=report.id, created_at=report.created_at,
        quarter_urls=quarter_urls,
    )
    return private_calendar_attachment(content, filename=SOLAR_CALENDAR_FILENAME)


def solar_months_response(report: Report, planner: dict, link: PracticeLink | None = None) -> Response:
    """Выгружает двенадцать сверок с общими UID для совпавших квартальных дат."""
    quarters = {quarter["number"]: quarter for quarter in report.chart_data["solar_reviews"]["quarters"]}
    events = []
    for period in planner["periods"]:
        url = link.journal_period_url(period["number"]) if link else None
        if period["quarterly"]:
            events.append(_quarter_review_event(
                quarters[period["quarter"]], bot_id=report.bot_id, report_id=report.id, url=url,
            ))
            continue
        description = period["personal_month"]["action"]
        if step := period.get("roadmap_step"):
            description = f"{step['title']}. {step['action']}\nЧто записать · {step['record']}\n{description}"
        events.append(CalendarEvent(
            f"solar-month:{report.bot_id}:{report.id}:{period['number']}",
            date.fromisoformat(period["review_date"]),
            f"Astro AI · месяц соляра {period['number']} · {period['personal_month']['theme']}",
            description,
            url,
        ))
    content = render_calendar(events, label="Solar Months", created_at=report.created_at)
    return private_calendar_attachment(content, filename=SOLAR_MONTHS_FILENAME)
