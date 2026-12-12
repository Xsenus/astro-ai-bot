"""Финансовые даты отчёта и расчёт на текущие 30 дней."""

from asyncio import to_thread
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from fastapi import Response

from app.config import settings
from app.models.report import Report
from app.services.astro.ephemeris import EPHEMERIS_MODE
from app.services.astro.local_birth_time import load_birth_zone
from app.services.astro.sky_year import SKY_YEAR_MAX, SKY_YEAR_MIN
from app.services.astro.transit_calendar import FINANCE_FOCUSES, build_finance_calendar
from app.services.reports.calculation_facts import report_birth_at
from app.services.reports.calendar_export import (
    CalendarEvent,
    private_calendar_attachment,
    render_calendar,
)
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.practice_links import PracticeLink
from app.services.reports.transit_details import transit_details
from app.utils.dates import utc_now

FINANCE_CALENDAR_FILENAME = "astro-ai-finance-dates.ics"
CURRENT_FINANCE_FILENAME = "astro-ai-finance-next-30-days.ics"
FINANCE_PRODUCTS = {FINANCE_PRODUCT, "vip_all_reports"}
CURRENT_FINANCE_TITLE = "Ближайшие 30 дней"
CURRENT_FINANCE_EMPTY = "На эти 30 дней подходящих аспектов нет. Можно вернуться к своим замерам."


def finance_calendar_payload(report: Report) -> dict | None:
    """Читает сохранённые даты и вопросы, включая отчёты без новых критериев."""
    if report.product_code not in FINANCE_PRODUCTS or not isinstance(report.chart_data, dict):
        return None
    return _finance_calendar_view(
        report.chart_data.get("finance_calendar"), from_report=True, birth_at=report_birth_at(report.chart_data, "natal"),
    )


def _finance_calendar_view(calendar: object, *, from_report: bool = False, birth_at: datetime | None = None) -> dict | None:
    """Готовит карточки дат и связывает недели только с исходным планом."""
    if not isinstance(calendar, dict):
        return None
    events = calendar.get("events")
    if not isinstance(events, list) or (from_report and not events) or not all(
        isinstance(item, dict) and all(isinstance(item.get(key), str) for key in ("local_date", "topic", "question"))
        for item in events
    ):
        return None
    try:
        start = date.fromisoformat(calendar["start_date"])
        end = date.fromisoformat(calendar["end_date"])
        visible = []
        previous_by_topic: dict[str, str] = {}
        for item in events:
            day = date.fromisoformat(item["local_date"])
            measure = item["measure"] if isinstance(item.get("measure"), str) else None
            event = {"day": day.isoformat(), "topic": item["topic"], "question": item["question"], "measure": measure}
            if ((previous := item.get("repeat_of")) == previous_by_topic.get(item["topic"])
                    and isinstance(previous, str) and previous < event["day"]):
                event["repeat_of"] = previous
            previous_by_topic[item["topic"]] = event["day"]
            if details := transit_details(item, birth_at=birth_at):
                event["transit_details"] = details
            offset = (day - start).days
            if from_report and 0 <= offset < 30 and day <= end:
                marker = f"Финансовая сверка {day:%d.%m.%Y} · {item['topic']}"
                context = [f"Вопрос. {item['question']}"]
                if "repeat_of" in event:
                    context.insert(0, f"Предыдущая сверка · {date.fromisoformat(event['repeat_of']):%d.%m.%Y}")
                if measure:
                    context.append(measure)
                event.update(week=min(offset // 7 + 1, 4), note_marker=marker,
                             note_template="\n".join([marker, "", *context, "Что проверю дальше."]))
            visible.append(event)
        return {
            "start_date": start.isoformat(), "end_date": end.isoformat(), "events": visible,
            "timezone": calendar.get("timezone") or "UTC",
        }
    except (KeyError, TypeError, ValueError):
        return None


def _current_finance_basis(report: Report) -> tuple[dict, ZoneInfo] | None:
    """Извлекает только четыре долготы и исходную зону оплаченного отчёта."""
    snapshot = report.chart_data
    if not settings.astro_ephemeris_enabled or report.product_code not in FINANCE_PRODUCTS:
        return None
    if not isinstance(snapshot, dict) or snapshot.get("mode") != EPHEMERIS_MODE:
        return None
    try:
        natal = snapshot["natal"]
        for point in FINANCE_FOCUSES:
            longitude = natal["positions"][point]["longitude"]
            if type(longitude) not in {int, float} or not 0 <= longitude < 360:
                return None
        stored_calendar = snapshot.get("finance_calendar") or {}
        reference = snapshot.get("calculation_reference") or {}
        zone_name = stored_calendar.get("timezone") or reference.get("timezone")
        if not isinstance(zone_name, str):
            return None
        zone = load_birth_zone(zone_name)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    return natal, zone


def current_finance_available(report: Report) -> bool:
    """Подсказывает, можно ли предложить пересчёт без новой анкеты."""
    return _current_finance_basis(report) is not None


async def current_finance_calendar(
    report: Report, *, now: datetime | None = None, start_on: date | None = None,
) -> dict | None:
    """Рассчитывает вопросы на местные 30 дней по неизменной карте из PDF."""
    if (basis := _current_finance_basis(report)) is None:
        return None
    chart, zone = basis
    day = start_on or (now or utc_now()).astimezone(zone).date()
    if not SKY_YEAR_MIN <= day.year <= SKY_YEAR_MAX:
        return None
    raw = await to_thread(build_finance_calendar, chart, day=day, zone=str(zone))
    if (calendar := _finance_calendar_view(raw, birth_at=report_birth_at(report.chart_data, "natal"))) is None:
        return None
    published = finance_calendar_payload(report)
    published_by_date = {(event["day"], event["topic"]): event for event in published["events"]} if published else {}
    for event in calendar["events"]:
        original = published_by_date.get((event["day"], event["topic"]))
        event["published"] = original is not None
        if original:
            for field in ("question", "measure", "transit_details", "repeat_of"):
                event.pop(field, None)
                if field in original:
                    event[field] = original[field]
    return calendar


def finance_review_overview(
    calendar: dict | None, entries: dict[int, dict], *, now: datetime | None = None,
) -> dict | None:
    """Показывает сохранённые наблюдения и ближайшую ещё не записанную дату."""
    if calendar is None:
        return None
    try:
        zone = load_birth_zone(calendar["timezone"])
    except (TypeError, ValueError):
        zone = UTC
    today = (now or datetime.now(UTC)).astimezone(zone).date().isoformat()
    events = []
    for item in calendar["events"]:
        entry = entries.get(item.get("week"))
        recorded = bool(entry and item.get("note_marker") in {line.strip() for line in entry["text"].splitlines()})
        events.append({**item, "recorded": recorded})
    upcoming = min(
        (item for item in events if item.get("week") and not item["recorded"] and item["day"] >= today),
        key=lambda item: item["day"], default=None,
    )
    next_review = {"next_review_on": upcoming["day"], "next_title": upcoming["topic"]} if upcoming else None
    return {**calendar, "events": events, "next_review": next_review}


def finance_review_on(calendar: dict | None, day: str) -> dict | None:
    """Находит дату только среди сохранённых карточек этого отчёта."""
    return next((item for item in calendar["events"] if item["day"] == day), None) if calendar else None


def finance_calendar_response(report: Report, calendar: dict | None, *, link: PracticeLink | None) -> Response | None:
    """Выгружает напоминания на даты из отчёта, привязывая их к личному плану."""
    if calendar is None:
        return None
    events = (_finance_event(report, item, link, published=True) for item in calendar["events"])
    body = render_calendar(events, label="Finance Review Dates", created_at=report.created_at)
    return private_calendar_attachment(body, filename=FINANCE_CALENDAR_FILENAME)


def _finance_event(
    report: Report, item: dict, link: PracticeLink | None, *, published: bool, start_on: date | None = None,
) -> CalendarEvent:
    """Уточняет назначение события и сохраняет UID ранее опубликованной сверки."""
    day = item["day"]
    event_day = date.fromisoformat(day)
    topic = item["topic"]
    key = f"{report.bot_id}:{report.id}:{day}"
    url = None
    if link:
        if published:
            url = link.finance_event_url(day)
        elif start_on:
            url = link.current_finance_event_url(start_on, event_day)
    description = []
    if previous := item.get("repeat_of"):
        description.append(f"Предыдущая сверка · {date.fromisoformat(previous):%d.%m.%Y}")
    description.append(item["question"])
    if item["measure"]:
        description.append(item["measure"])
    if url and not published:
        description.append(f"Открыть упражнение · {url}")
    return CalendarEvent(
        f"finance-review:{key}" if published else f"finance-current:{key}:{topic}",
        event_day,
        f"Astro AI · {topic}",
        "\n".join(description),
        url,
    )


async def current_finance_calendar_response(
    report: Report, *, start_on: date | None, link: PracticeLink | None,
) -> Response | None:
    """Экспортирует показанный период без записей и иных полей владельца."""
    calendar = await current_finance_calendar(report, start_on=start_on)
    if not calendar or not calendar["events"]:
        return None
    period_start = date.fromisoformat(calendar["start_date"])
    events = (
        _finance_event(report, item, link, start_on=period_start, published=item["published"])
        for item in calendar["events"]
    )
    body = render_calendar(events, label="Current Finance Dates", created_at=report.created_at)
    return private_calendar_attachment(body, filename=CURRENT_FINANCE_FILENAME)
