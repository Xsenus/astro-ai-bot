"""Дневник по личным месяцам из сохранённой версии отчёта."""

import re
from calendar import monthrange
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, tzinfo
from secrets import token_hex
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Response
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.birth_profile import BirthProfile
from app.models.month_note import MonthNote
from app.models.order import Order
from app.models.personal_year_reflection import PersonalYearReflection
from app.models.report import Report
from app.models.report_month_note import ReportMonthNote
from app.models.report_quarter_note import ReportQuarterNote
from app.models.report_year_followup import ReportYearFollowup
from app.models.report_year_note import ReportYearNote
from app.models.report_practice import ReportPracticeProgress
from app.models.user import User
from app.services.astro.numerology import (
    REPORT_YEAR_MONTH_COUNT, YEAR_CYCLE_PRODUCTS, pair_following_months, pair_numerology_snapshot, personal_month_practice,
)
from app.services.astro.personal_month_journal import month_note_practice, personal_month_daily_notes
from app.services.reports.calendar_export import CalendarEvent, private_calendar_attachment, render_calendar
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.child_observations import CHILD_PRODUCT
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.month_practice import REPORT_MONTH_EXERCISES, individual_following_months, report_numerology
from app.services.reports.order_history import can_restore_pdf, has_successful_payment
from app.services.reports.practice_exercises import career_checkin, finance_measurement_view, pair_agreement_view
from app.services.reports.practice_links import PracticeLink
from app.services.reports.quarter_examples import quarter_review_example
from app.services.reports.vip_start import VIP_PRODUCT

REPORT_MONTH_PATTERN = r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$"
REPORT_MONTH_NOTE_LIMIT = 600
PERSONAL_OBSERVATION_TITLE = "Запись из «Личного месяца»"
PERSONAL_OBSERVATION_QUESTION = "Что из этой записи поможет проверить задание отчёта в похожей ситуации?"
PERSONAL_OBSERVATION_PATTERN = r"[0-9a-f]{32}"
REPORT_DAILY_OBSERVATIONS = "Дневные наблюдения"
REPORT_DAILY_QUESTION = "Какое наблюдение помогает проверить задание этого месяца? Что стоит попробовать ещё раз?"
BIRTHDAY_STEP_SOURCE = "birthday"
YEAR_STEP_SOURCE = "year"
REPORT_MONTH_STEP_TEMPLATES = {BIRTHDAY_STEP_SOURCE: "birthday", YEAR_STEP_SOURCE: "year_practice"}
PERSONAL_YEAR_STEP_PREFIX = "y"
QUARTER_STEP_PREFIX = "q"
PAIR_STEP_PREFIX = "p"
CHILD_STEP_PREFIX = "s"
CAREER_STEP_PREFIX = "k"
REPORT_MONTH_STEP_PATTERN = rf"(?:birthday|year|[w{PERSONAL_YEAR_STEP_PREFIX}{QUARTER_STEP_PREFIX}{PAIR_STEP_PREFIX}{CHILD_STEP_PREFIX}{CAREER_STEP_PREFIX}]?[0-9a-f]{{32}})"
CHILD_MONTH_QUESTION = "В какой похожей ситуации попробуете этот шаг и какой отклик запишете?"
PAIR_MONTH_CALENDAR_FILENAME = "astro-ai-pair-months.ics"
REPORT_MONTH_CALENDAR_FILENAME = "astro-ai-report-months.ics"
YEAR_FOLLOWUP_CALENDAR_FILENAME = "astro-ai-year-followup.ics"
NO_YEAR_FOLLOWUP_EVENT = "Назначь дату незавершённой сверки, чтобы скачать событие."
REPORT_MONTH_NOTES_FILENAME = "astro-ai-report-month-notes.txt"
ADDITIONAL_MONTH_PLAN = "additional_month_plan"
ADD_MONTH_PLAN_LABEL = "Добавить план на 12 месяцев"
NO_REPORT_MONTH_NOTES = "Сохрани хотя бы одну запись, чтобы скачать итоги."
MONTH_REVIEW_SPAN = 3
MONTH_REVIEW_QUESTIONS = {
    CAREER_PRODUCT: "Какой отзыв повторился в похожих заданиях? Какое рабочее условие стоит проверить дальше?",
    "finance_report": "Какой вывод подтверждают твои цифры или наблюдения? Что проверить в похожих условиях ещё раз?",
    "relationship_report": "Какой разговор или договорённость дали заметный отклик? Какое действие стоит повторить?",
    "child_report": "В каких похожих ситуациях повторился результат? Какое одно условие поддержки стоит проверить ещё раз?",
    "solar_year_report": "Что помогло приблизиться к приоритету? Какой следующий шаг можно проверить по наблюдаемому результату?",
    "vip_all_reports": "Какое действие помогло одной из целей и оставило силы на остальные? Что стоит повторить?",
}
FOCUSED_MONTH_REVIEW_QUESTIONS = {
    "spending": "Какие траты удалось сравнить в одинаковых условиях? Какое правило стоит проверить ещё раз?",
    "income": "Какой признак интереса повторился в нескольких пробах? Как проверить его на похожей группе?",
    "work": "Какая договорённость сократила время или число уточнений? Проверь её в следующей похожей задаче.",
}
REPORT_YEAR_QUESTIONS = {
    CAREER_PRODUCT: "В какой работе повторялся результат, который ты хочешь развивать? Как покажешь его на следующей задаче?",
    "finance_report": "Какое решение подтвердилось при повторной проверке? Какую цифру стоит сверить снова?",
    "relationship_report": "Какая просьба или договорённость помогала в разных ситуациях? Как её повторить?",
    "child_report": "Какое условие поддержки помогало в похожих ситуациях? Что изменилось за год?",
    "solar_year_report": "Какой результат показал движение к выбранной цели? Что поможет продолжить работу над ней?",
    "vip_all_reports": "Какой шаг помог одной цели и оставил время на другие? Как повторить его при той же нагрузке?",
}


class ReportMonthNoteConflict(ValueError):
    """Сохранённая запись изменилась после открытия черновика."""


@dataclass(frozen=True, slots=True)
class ReportMonthReviews:
    """Содержит даты и темы для перехода к очередной сверке и прошлым шагам."""

    upcoming: dict | None
    unfinished: tuple[dict, ...]
    paired: bool
    additional: bool
    year_due: dict | None = None
    year_followup: dict | None = None


def report_month_snapshot(report: Report) -> tuple[dict, bool, bool]:
    """Читает расчёты дневника и различает исходный PDF и дополнительный план."""
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    pair = snapshot.get("pair_numerology")
    numbers = pair or snapshot.get("numerology")
    additional = snapshot.get(ADDITIONAL_MONTH_PLAN)
    if isinstance(additional, dict) and isinstance(additional.get("numbers"), dict):
        return additional["numbers"], additional.get("paired") is True, True
    return numbers if isinstance(numbers, dict) else {}, bool(pair), False


def report_months(report: Report, *, include_details: bool = True) -> list[dict]:
    """Оставляет сохранённые месяцы отчёта и вопросы в порядке публикации."""
    if report.product_code == "free_mini_report":
        return []
    if report.status == "ready":
        available = report.quality_status in (None, "passed")
    else:
        available = can_restore_pdf(report.status, report.quality_status, bool((report.content_text or "").strip()))
    if not available:
        return []
    numbers, paired, additional = report_month_snapshot(report)
    months = published_report_months(report.product_code, numbers, paired=paired, include_details=include_details)
    if additional:
        return [{**month, "from_pdf": False, "additional": True} for month in months]
    return months


def _birthday_trial(numbers: dict, product_code: str, *, paired: bool) -> dict | None:
    """Готовит недельную пробу по упражнениям из сохранённого расчёта."""
    people = (numbers.get("first"), numbers.get("second")) if paired else (numbers,)
    birthdays = [person.get("birthday") if isinstance(person, dict) else None for person in people]
    if any(not isinstance(item, dict) or type(item.get("number")) is not int
           or not 1 <= item["number"] <= 31
           or any(not isinstance(item.get(field), str) or not item[field].strip() for field in ("theme", "practice"))
           for item in birthdays):
        return None

    if paired:
        actions = [f"{label} · {item['number']} · {item['theme']}. {item['practice']}"
                   for label, item in zip(("Первая анкета", "Вторая анкета"), birthdays, strict=True)]
        instruction = ("На этой неделе выберем одно общее дело и дважды попробуем его в похожих условиях, "
                       "по одному приёму за раз. Заранее согласуем, по чему поймём, что справились.")
        question = "Что заметил каждый? Какой приём помог достичь общей цели и что вы хотите повторить?"
    else:
        item = birthdays[0]
        actions = [f"{item['number']} · {item['theme']}. {item['practice']}"]
        if product_code == "child_report":
            instruction = ("На этой неделе замечу, как ребёнок начинает знакомое занятие. Если ему интересно, "
                           "предложу приём из карточки в следующий раз. Сравню, сколько подсказок понадобилось.")
            question = "Что ребёнок выбрал сам? Сколько подсказок понадобилось в каждой попытке?"
        else:
            instruction = ("На этой неделе выберу две похожие задачи. Первую начну привычным способом, "
                           "во второй попробую приём из карточки. Отмечу время до первого действия и результат.")
            question = "Что изменилось во второй попытке? Какой шаг стоит повторить?"
    step = "\n".join((instruction, *actions))
    if len(step) > REPORT_MONTH_NOTE_LIMIT:
        return None
    return {"actions": actions, "instruction": instruction, "step": step, "question": question}


def _year_practice(numbers: dict, period: str) -> dict | None:
    """Берёт упражнение года выпуска из сохранённого расчёта."""
    cycle = numbers.get("year_cycle")
    year = int(period[:4])
    if not isinstance(cycle, dict) or cycle.get("reference_year") != year or not isinstance(cycle.get("years"), list):
        return None
    selected = next((item for item in cycle["years"] if isinstance(item, dict) and item.get("year") == year), None)
    fields = ("theme", "formula", "action", "evidence", "question")
    if not selected or any(not isinstance(selected.get(key), str) or not selected[key].strip() for key in fields):
        return None
    step = "\n".join((selected["action"], selected["evidence"]))
    if len(step) > REPORT_MONTH_NOTE_LIMIT:
        return None
    return {"year": year, **{key: selected[key] for key in fields}, "step": step}


def _report_month_calculations(month: dict) -> list[dict]:
    """Выводит сохранённые формулы года и месяца в порядке участников."""
    people = month["people"] if month["paired"] else (month,)
    rows = []
    for index, person in enumerate(people, 1):
        prefix = f"Участник {index} · " if month["paired"] else ""
        year = "Личный год по сохранённому числу" if person.get("year_from_snapshot") else "Личный год"
        for key, label in (("year_formula", year), ("formula", "Личный месяц")):
            value = person.get(key)
            if isinstance(value, str) and value.strip():
                rows.append({"label": prefix + label, "formula": value})
    return rows


def published_report_months(
    product_code: str, numbers: object, *, paired: bool, include_following: bool = True, include_details: bool = True,
) -> list[dict]:
    """Восстанавливает доступные месяцы из сохранённых чисел отчёта."""
    if not isinstance(numbers, dict) or not isinstance(numbers.get("months"), list):
        return []
    published = numbers["months"]
    continuation = []
    if include_following:
        continuation = numbers.get("following_months")
        if not isinstance(continuation, list):
            continuation = pair_following_months(numbers) if paired else individual_following_months(numbers, product_code)
    months = [*published, *continuation]
    periods = []
    seen = set()
    for index, month in enumerate(months):
        if not isinstance(month, dict) or not isinstance(month.get("period"), str):
            continue
        if not re.fullmatch(REPORT_MONTH_PATTERN, month["period"]) or not isinstance(month.get("label"), str):
            continue
        if month["period"] in seen:
            continue
        details = {"from_pdf": index < len(published)}
        if paired:
            first, second = month.get("first"), month.get("second")
            if not all(isinstance(item, dict) and isinstance(item.get("question"), str) for item in (first, second)):
                continue
            title = "Вопросы для двоих"
            action = "Ответьте на свои вопросы по очереди, затем выберите один общий шаг."
            questions = [first["question"], second["question"]]
            if include_details:
                details["people"] = [{key: person[key] for key in (
                    "number", "theme", "formula", "year_formula", "year_from_snapshot",
                ) if key in person} for person in (first, second)]
        else:
            if not all(isinstance(month.get(key), str) for key in ("action", "question", "theme")):
                continue
            title, action, questions = month["theme"], month["action"], [month["question"]]
            if include_details:
                details.update({key: month[key] for key in (
                    "number", "formula", "year_formula", "year_from_snapshot",
                ) if key in month})
        period = {
            "period": month["period"], "label": month["label"], "title": title,
            "action": action, "questions": questions, "paired": paired, **details,
        }
        if include_details:
            period["calculations"] = _report_month_calculations(period)
        periods.append(period)
        seen.add(month["period"])
    if periods and include_details:
        if trial := _birthday_trial(numbers, product_code, paired=paired):
            periods[0]["birthday"] = trial
        if not paired and (practice := _year_practice(numbers, periods[0]["period"])):
            periods[0]["year_practice"] = practice
    return periods


def has_report_year(months: list[dict]) -> bool:
    """Распознаёт план из двенадцати последовательных месяцев."""
    if len(months) != REPORT_YEAR_MONTH_COUNT:
        return False
    dates = [date.fromisoformat(month["period"] + "-01") for month in months]
    first = dates[0].year * 12 + dates[0].month
    return all(day.year * 12 + day.month == first + index for index, day in enumerate(dates))


def previous_months_by_number(months: list[dict]) -> dict[str, str]:
    """Связывает повтор упражнения с ближайшим предыдущим месяцем по тому же числу."""
    latest = {}
    previous = {}
    for month in months:
        number = month.get("number")
        if type(number) is int and 1 <= number <= 9:
            period = month["period"]
            if number in latest:
                previous[period] = latest[number]
            latest[number] = period
    return previous


def report_month_end(period: str) -> date:
    """Назначает сверку на последний календарный день месяца."""
    year, month = map(int, period.split("-"))
    return date(year, month, monthrange(year, month)[1])


def pair_month_invitation(month: dict, review_on: date | None = None) -> str | None:
    """Собирает приглашение с датой и вопросами из отчёта для отправки партнёру."""
    questions = month.get("questions")
    if not month.get("paired") or not isinstance(questions, list) or len(questions) != 2:
        return None
    day = review_on or report_month_end(month["period"])
    first, second = questions
    return f"Давай сверимся {day:%d.%m.%Y} и выберем один общий шаг.\n\n1. {first}\n2. {second}"


def report_month_zone(numbers: dict) -> tzinfo:
    """Выбирает сохранённую зону расчёта и сохраняет поддержку прежних отчётов в UTC."""
    zone_name = numbers.get("timezone")
    if isinstance(zone_name, str):
        try:
            return ZoneInfo(zone_name)
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return UTC


def report_month_local_day(numbers: dict, instant: datetime) -> date:
    """Переводит момент в местные сутки расчёта."""
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    return instant.astimezone(report_month_zone(numbers)).date()


def parse_report_month_review_date(value: str | None) -> date | None:
    """Проверяет календарный день из формы дневника."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Выбери существующую календарную дату.") from exc


def _current_month(report: Report, now: datetime) -> str:
    """Определяет текущий календарный месяц отчёта."""
    numbers, _, _ = report_month_snapshot(report)
    return report_month_local_day(numbers, now).isoformat()[:7]


def _review_summary(month: dict) -> dict:
    """Описывает переход к месяцу без содержимого заметки."""
    title = month["label"] if month["paired"] else f"{month['label']} · {month['title']}"
    return {"period": month["period"], "next_title": title,
            "next_review_on": month.get("review_on") or report_month_end(month["period"]).isoformat()}


def _year_review_due(period: str, local_day: date) -> dict | None:
    """Назначает итог на последний день плана по часовому поясу отчёта."""
    deadline = report_month_end(period)
    if local_day < deadline:
        return None
    return {"period": period, "next_title": "Итог года отчёта", "next_review_on": deadline.isoformat()}


def _next_month(months: list[dict], current: str, recorded: Collection[str]) -> dict | None:
    """Берёт первую незаписанную сверку за текущий или будущий месяц."""
    upcoming = next((month for month in months if month["period"] >= current and month["period"] not in recorded), None)
    return _review_summary(upcoming) if upcoming else None


async def month_for_pair_agreement(session: AsyncSession, report: Report, agreement: dict | None) -> dict | None:
    """Находит ближайший доступный месяц без шага и итога для продолжения парной сверки."""
    if not agreement or not agreement["revision"] or not agreement["next_step"]:
        return None
    months = report_months(report, include_details=False)
    if not months or not months[0]["paired"]:
        return None
    return await _available_report_month(session, report, months, _current_month(report, datetime.now(UTC)))


async def month_for_child_support(session: AsyncSession, report: Report, current: dict | None) -> dict | None:
    """Находит месяц для сохранённого решения из текущей сверки поддержки."""
    if report.product_code != CHILD_PRODUCT or not current or not current["revision"] or not current["decision"]:
        return None
    months = report_months(report, include_details=False)
    earliest = max(_current_month(report, datetime.now(UTC)), current["day"][:7])
    return await _available_report_month(session, report, months, earliest) if months else None


def month_for_career_checkin(report: Report, checkin: dict | None) -> dict | None:
    """Находит именно тот месяц отчёта, к которому относится указанная дата."""
    if report.product_code != CAREER_PRODUCT or not checkin or not checkin["day"]:
        return None
    period = checkin["day"][:7]
    month = next((item for item in report_months(report, include_details=False) if item["period"] == period), None)
    return {**_review_summary(month), "next_review_on": checkin["day"]} if month else None


async def _available_report_month(
    session: AsyncSession, report: Report, months: list[dict], earliest: str,
) -> dict | None:
    """Выбирает текущий или будущий месяц без сохранённого шага и итога."""
    if await paid_report_for_month_journal(session, report.bot_id, report.user_id, report.id) is None:
        return None
    occupied = set(await session.scalars(select(ReportMonthNote.period).where(
        ReportMonthNote.report_id == report.id, or_(ReportMonthNote.text != "", ReportMonthNote.intention != ""),
    )))
    return _next_month(months, earliest, occupied)


def _unfinished_months(months: list[dict], current: str, planned: Collection[str]) -> tuple[dict, ...]:
    """Находит прошлые шаги без итога, начиная с последнего месяца."""
    matching = (month for month in months if month["period"] < current and month["period"] in planned)
    return tuple(_review_summary(month) for month in sorted(matching, key=lambda item: item["period"], reverse=True))


async def report_month_reviews(
    session: AsyncSession, reports: Iterable[Report], *, now: datetime | None = None,
) -> dict[int, ReportMonthReviews]:
    """Читает только номера и признаки записей по доступным владельцу отчётам."""
    plans = {}
    for report in reports:
        if months := report_months(report, include_details=False):
            plans[report.id] = (report, months)
    if not plans:
        return {}
    has_result = ReportMonthNote.text != ""
    result = await session.execute(select(
        ReportMonthNote.report_id, ReportMonthNote.period, has_result, ReportMonthNote.review_on,
    ).where(
        ReportMonthNote.report_id.in_(plans), or_(has_result, ReportMonthNote.intention != ""),
    ))
    recorded = defaultdict(set)
    planned = defaultdict(set)
    chosen = defaultdict(dict)
    for report_id, period, finished, review_on in result:
        (recorded if finished else planned)[report_id].add(period)
        if review_on:
            chosen[report_id][period] = review_on.isoformat()
    instant = now or datetime.now(UTC)
    reviews = {}
    due = {}
    year_periods = {}
    for report_id, (report, months) in plans.items():
        numbers, _, _ = report_month_snapshot(report)
        local_day = report_month_local_day(numbers, instant)
        current = local_day.isoformat()[:7]
        if dates := chosen.get(report_id):
            months = [{**month, "review_on": dates.get(month["period"])} for month in months]
        year_plan = has_report_year(months)
        if year_plan:
            end = year_periods[report_id] = months[-1]["period"]
            if target := _year_review_due(end, local_day):
                due[report_id] = target
        upcoming = _next_month(months, current, recorded[report_id]) if year_plan else None
        reviews[report_id] = ReportMonthReviews(
            upcoming=upcoming, unfinished=_unfinished_months(months, current, planned[report_id]),
            paired=months[0]["paired"], additional=bool(months[0].get("additional")),
        )
    eligible = {
        report_id for report_id in due
        if recorded[report_id].intersection(month["period"] for month in plans[report_id][1])
    }
    quarter_starts = {
        report_id: {month["period"] for month in plans[report_id][1][::MONTH_REVIEW_SPAN]}
        for report_id in due.keys() - eligible
    }
    if quarter_starts:
        rows = await session.execute(select(ReportQuarterNote.report_id, ReportQuarterNote.start_period).where(
            ReportQuarterNote.report_id.in_(quarter_starts), ReportQuarterNote.summary != "",
        ))
        eligible.update(report_id for report_id, start in rows if start in quarter_starts[report_id])
    if eligible:
        saved = await session.scalars(select(ReportYearNote.report_id).where(ReportYearNote.report_id.in_(eligible)))
        for report_id in eligible.difference(saved):
            reviews[report_id] = replace(reviews[report_id], year_due=due[report_id])
    if year_periods:
        rows = await session.execute(select(ReportYearFollowup.report_id, ReportYearFollowup.review_on).where(
            ReportYearFollowup.report_id.in_(year_periods), ReportYearFollowup.result == "",
        ))
        for report_id, day in rows:
            reviews[report_id] = replace(reviews[report_id], year_followup=year_followup_review(year_periods[report_id], day))
    return reviews


def year_followup_review(period: str, day: date) -> dict:
    """Описывает переход к назначенной сверке без раскрытия текста шага."""
    return {"period": period, "next_title": "Сверка шага после итогов года", "next_review_on": day.isoformat()}


async def custom_month_review_dates(session: AsyncSession, report_id: int) -> dict[str, date]:
    """Читает выбранные даты отчёта без загрузки заметок."""
    rows = await session.execute(select(ReportMonthNote.period, ReportMonthNote.review_on).where(
        ReportMonthNote.report_id == report_id, ReportMonthNote.review_on.is_not(None),
    ))
    return dict(rows.tuples().all())


async def report_month_calendar(
    session: AsyncSession, report: Report, months: list[dict], link: PracticeLink | None,
) -> Response:
    """Выгружает даты сверок и защищённые ссылки без содержимого анкет и дневника."""
    paired = months[0]["paired"]
    key = "pair-month" if paired else "report-month"
    title = "Astro AI · Сверка вдвоём" if paired else "Astro AI · Сверка личного месяца"
    description = ("Сверьте наблюдения за месяц и выберите один общий шаг." if paired
                   else "Откройте упражнение месяца и запишите, что получилось.")
    events = []
    dates = await custom_month_review_dates(session, report.id)
    for month in months:
        period = month["period"]
        events.append(CalendarEvent(
            f"{key}:{report.bot_id}:{report.id}:{period}", dates.get(period) or report_month_end(period), title, description,
            link.report_month_url(period) if link else None,
        ))
    if event := await _year_followup_calendar_event(session, report, months, link):
        events.append(event)
    label = "Pair Month Reviews" if paired else "Report Month Reviews"
    body = render_calendar(events, label=label, created_at=report.created_at or datetime.now(UTC))
    filename = PAIR_MONTH_CALENDAR_FILENAME if paired else REPORT_MONTH_CALENDAR_FILENAME
    return private_calendar_attachment(body, filename=filename)


async def _year_followup_calendar_event(
    session: AsyncSession, report: Report, months: list[dict], link: PracticeLink | None,
) -> CalendarEvent | None:
    """Готовит событие без имени, текста шага и результата."""
    if not has_report_year(months):
        return None
    row = (await session.execute(select(
        ReportYearFollowup.review_on, ReportYearFollowup.calendar_key,
        ReportYearFollowup.calendar_sequence, ReportYearFollowup.calendar_updated_at,
    ).where(ReportYearFollowup.report_id == report.id, ReportYearFollowup.result == ""))).one_or_none()
    if row is None:
        return None
    url = link.report_year_followup_url(months[-1]["period"]) if link else None
    note = "Открой сверку годового шага и запиши, что получилось."
    if url:
        note += "\n" + url
    return CalendarEvent(
        f"report-year-followup:{report.bot_id}:{report.id}:{row.calendar_key}", row.review_on,
        "Astro AI · Сверка годового шага", note, url, sequence=row.calendar_sequence,
        updated_at=row.calendar_updated_at,
    )


async def report_year_followup_calendar(
    session: AsyncSession, report: Report, months: list[dict], link: PracticeLink | None,
) -> Response | None:
    """Отдаёт владельцу отдельный календарный файл назначенной сверки."""
    if event := await _year_followup_calendar_event(session, report, months, link):
        body = render_calendar((event,), label="Report Year Followup", created_at=report.created_at or datetime.now(UTC))
        return private_calendar_attachment(body, filename=YEAR_FOLLOWUP_CALENDAR_FILENAME)
    return None


def month_journal_purchase():
    """Разрешает дневник после выдачи или подтверждённой оплаты при сбое PDF."""
    return (Order.amount > 0) & (
        (Order.status == "completed") | ((Order.status == "pdf_failed") & has_successful_payment())
    )


async def paid_report_for_month_journal(
    session: AsyncSession, bot_id: int, user_id: int, report_id: int, *, for_update: bool = False,
) -> Report | None:
    """Находит оплаченный отчёт в границах владельца."""
    query = select(Report).join(Order, Order.id == Report.order_id).where(
        Report.id == report_id, Report.bot_id == bot_id, Report.user_id == user_id,
        Order.bot_id == bot_id, Order.user_id == user_id, month_journal_purchase(),
    )
    if for_update:
        query = query.with_for_update(of=Report).execution_options(populate_existing=True)
    return await session.scalar(query)


def _month_plan_profile(report: Report, profile: BirthProfile | None, profile_id: int | None) -> bool:
    """Проверяет принадлежность анкеты и сохранённую календарную зону."""
    if profile is None or profile.id != profile_id or profile.bot_id != report.bot_id or profile.user_id != report.user_id:
        return False
    try:
        return bool(profile.timezone and ZoneInfo(profile.timezone))
    except (ZoneInfoNotFoundError, ValueError):
        return False


def can_add_report_month_plan(report: Report, order: Order, *, has_months: bool) -> bool:
    """Показывает предложение только для старого готового отчёта с исходными анкетами."""
    if (has_months or report.product_code not in REPORT_MONTH_EXERCISES or report.status != "ready"
            or report.quality_status not in (None, "passed") or order.amount <= 0 or order.status != "completed"
            or (order.id, order.bot_id, order.user_id) != (report.order_id, report.bot_id, report.user_id)
            or not order.birth_profile_id or not _month_plan_profile(report, order.birth_profile, order.birth_profile_id)):
        return False
    if order.partner_profile_id or (report.chart_data or {}).get("comparison"):
        return (order.partner_profile_id != order.birth_profile_id
                and _month_plan_profile(report, order.partner_profile, order.partner_profile_id))
    return True


async def add_report_month_plan(
    session: AsyncSession, bot_id: int, user_id: int, report_id: int, *, now: datetime | None = None,
) -> tuple[Report, list[dict]] | None:
    """По явному запросу владельца один раз фиксирует план с текущего местного месяца."""
    user = await session.get(User, user_id, with_for_update={"key_share": True}, populate_existing=True)
    if user is None or user.bot_id != bot_id or user.is_anonymized:
        return None
    report = await paid_report_for_month_journal(session, bot_id, user_id, report_id, for_update=True)
    if report is None:
        return None
    order = await session.scalar(select(Order).where(Order.id == report.order_id, has_successful_payment()).options(
        joinedload(Order.birth_profile), joinedload(Order.partner_profile),
    ))
    if order is None:
        return None
    if months := report_months(report):
        return report, months
    if not can_add_report_month_plan(report, order, has_months=False):
        return None
    profile = order.birth_profile
    paired = order.partner_profile_id is not None
    if paired:
        numbers = pair_numerology_snapshot(profile.birth_date, order.partner_profile.birth_date, profile.timezone, now=now)
    else:
        focus = (order.finance_trial or {}).get("focus", order.finance_focus) if (
            report.product_code == FINANCE_PRODUCT
        ) else order.child_focus
        numbers = report_numerology(profile.birth_date, profile.timezone, report.product_code, now=now, focus=focus)
    if not has_report_year(published_report_months(report.product_code, numbers, paired=paired)):
        return None
    report.chart_data = {**(report.chart_data or {}), ADDITIONAL_MONTH_PLAN: {"numbers": numbers, "paired": paired}}
    return report, report_months(report)


def _link_previous_notes(periods: list[dict]) -> None:
    """Связывает месяц с последней записью и с предыдущей сверкой по тем же числам."""
    last_recorded = None
    last_by_numbers: dict[tuple[int, ...], str] = {}
    for month in sorted(periods, key=lambda item: item["period"]):
        if last_recorded:
            month["last_recorded_period"] = last_recorded
        has_result = bool(month["entry"] and month["entry"]["text"])
        if has_result:
            last_recorded = month["period"]
        numbers = tuple(person.get("number") for person in month["people"]) if month["paired"] else (month.get("number"),)
        if not numbers or any(type(number) is not int or not 1 <= number <= 9 for number in numbers):
            continue
        if previous := last_by_numbers.get(numbers):
            month["previous_period"] = previous
        if has_result:
            last_by_numbers[numbers] = month["period"]


def _finance_reference(worksheet: dict | None, entries: dict[int, dict]) -> dict | None:
    """Берёт сравнимые показатели и выбранный шаг из сохранённой финансовой сверки."""
    view = finance_measurement_view(worksheet, entries)
    if not view or not (review := view["review"]):
        return None
    rows = [row for row in view["comparison"] if row["delta"] != "—"]
    control = (review.get("control") or {}).get("comparison", ())
    step, criterion, timing, outcome = [field["value"] for field in review["fields"]]
    week = review["week"]
    return {
        "rows": rows, "control_rows": [row for row in control if row["second"] != "—"],
        "step": step, "criterion": criterion, "timing": timing, "outcome": outcome, "week": week,
        "revision": entries.get(week, {}).get("revision") if step else None,
    }


async def _practice_references(
    session: AsyncSession, report: Report, *, include_week: bool,
) -> tuple[list[dict], dict | None, dict | None, dict | None, dict | None]:
    """Читает текущую версию недельного плана для сверки в месячном дневнике."""
    from app.services.reports.interactive_practice import child_support_outcome, current_practice_entries, issued_practice

    if not include_week and report.product_code not in {CAREER_PRODUCT, CHILD_PRODUCT, FINANCE_PRODUCT, VIP_PRODUCT, "relationship_report"}:
        return [], None, None, None, None
    progress = await session.get(ReportPracticeProgress, report.id)
    if progress is None or not progress.week_results:
        return [], None, None, None, None
    order = await session.get(Order, report.order_id)
    if order is None:
        return [], None, None, None, None
    plan = await issued_practice(session, report, order, progress)
    if plan is None:
        return [], None, None, None, None
    entries = current_practice_entries(plan, progress)
    finance = _finance_reference(plan.finance_worksheet, entries)
    agreement = pair_agreement_view(plan.pair_conversation, plan.relationship_practice, entries)
    pair = None
    if agreement and agreement["next_step"] and agreement["revision"]:
        pair = {"step": agreement["next_step"], "reuse_token": f"{PAIR_STEP_PREFIX}{agreement['revision']}"}
    result = (child_support_outcome(plan, progress) or {}).get("current")
    child = None
    if result and result["observed"] and result["revision"]:
        child = {
            "day": result["day"], "observed": result["observed"], "step": result["decision"],
            "question": CHILD_MONTH_QUESTION, "reuse_token": f"{CHILD_STEP_PREFIX}{result['revision']}",
        }
    career = career_checkin(plan, entries)
    if career and career["day"]:
        career["reuse_token"] = f"{CAREER_STEP_PREFIX}{career['revision']}"
    if not include_week:
        return [], finance, pair, child, career
    pair_week = (
        agreement["week"] if agreement and (agreement["legacy"] or any(field["value"] for field in agreement["fields"]))
        else None
    )
    protected_weeks = {pair_week}
    if career and career["day"]:
        protected_weeks.add(4)
    question = ("Какой шаг из этой недели хотите продолжить вместе в этом месяце? "
                "По чему каждый из вас заметит результат?" if order.partner_profile_id is not None else
                "Какой шаг из этой недели стоит продолжить в этом месяце? По чему заметишь результат?")
    return [
        {
            "week": week, "label": f"Из недельного плана · неделя {week}",
            "title": plan.steps[week - 1]["title"], "text": entry["text"], "question": question,
            "reuse_token": f"w{entry['revision']}" if len(entry["text"]) <= REPORT_MONTH_NOTE_LIMIT and week not in protected_weeks else None,
        }
        for week, entry in sorted(entries.items())
        if 1 <= week <= len(plan.steps) and entry["text"].strip()
    ], finance, pair, child, career


def _three_month_reviews(periods: list[dict], current: str) -> list[dict]:
    """Разбивает год отчёта на тройки и находит следующую актуальную запись."""
    groups = []
    for start in range(0, len(periods), MONTH_REVIEW_SPAN):
        end = start + MONTH_REVIEW_SPAN
        group = periods[start:end]
        following = next((month["period"] for month in periods[end:] if month["period"] >= current
                          and not (month["entry"] or {}).get("text")), None)
        groups.append({
            "label": f"{group[0]['label']} – {group[-1]['label']}",
            "periods": [month["period"] for month in group],
            "recorded": sum(bool((month["entry"] or {}).get("text")) for month in group),
            "next_period": following,
        })
    return groups


def _three_month_question(product_code: str, *, paired: bool, focus: object) -> str:
    """Даёт вопрос для сверки по теме отчёта, учитывая вариант финансовой практики."""
    if paired:
        return "Какое действие помогло обоим? Что каждый из вас заметил и что вы готовы попробовать снова?"
    if product_code == "finance_report" and isinstance(focus, dict) and isinstance(code := focus.get("code"), str):
        if question := FOCUSED_MONTH_REVIEW_QUESTIONS.get(code):
            return question
    return MONTH_REVIEW_QUESTIONS.get(product_code, "Что из записанного стоит проверить ещё раз в похожей ситуации?")


def _year_review(
    periods: list[dict], blocks: list[dict], product: str, note: ReportYearNote | None,
    followup: ReportYearFollowup | None,
) -> dict:
    """Собирает годовой итог из заметок того же отчёта и ссылки на их источники."""
    completed = {month["period"]: month for month in periods if (month["entry"] or {}).get("text")}
    history = [
        {
            "period": block["periods"][0], "label": block["label"],
            "months": [period for period in block["periods"] if period in completed],
            "has_review": bool(block.get("entry")),
        }
        for block in blocks if block["recorded"] or block.get("entry")
    ]
    sources = [
        {"period": block["periods"][0], "label": block["label"], "text": block["entry"]["summary"], "kind": "quarter"}
        for block in blocks if (block.get("entry") or {}).get("summary")
    ]
    if not sources:
        entered = list(completed.values())
        edges = entered if len(entered) <= 2 else [entered[0], entered[-1]]
        sources = [
            {"period": month["period"], "label": month["label"], "text": month["entry"]["text"], "kind": "month"}
            for month in edges
        ]
    question = (
        "Какой общий шаг помогал вам обоим? По чему каждый из вас заметил результат?"
        if periods[0]["paired"] else
        REPORT_YEAR_QUESTIONS.get(product, "Какое наблюдение хочется взять в следующий период?")
    )
    return {
        "period": periods[-1]["period"], "label": f"{periods[0]['label']} — {periods[-1]['label']}",
        "question": question, "sources": sources, "history": history,
        "entry": {"summary": note.summary, "next_step": note.next_step, "revision": note.revision} if note else None,
        "followup": {
            "step": followup.step, "review_on": followup.review_on.isoformat(),
            "result": followup.result, "revision": followup.revision,
        } if followup else None,
        "followup_review": (
            year_followup_review(periods[-1]["period"], followup.review_on) if followup and not followup.result else None
        ),
    }


async def _personal_month_references(session: AsyncSession, report: Report, periods: list[dict]) -> dict[str, dict]:
    """Сопоставляет личные записи по владельцу, анкете, месяцу и сохранённым формулам."""
    if report.product_code not in YEAR_CYCLE_PRODUCTS or any(month["paired"] for month in periods):
        return {}
    targets = {month["period"]: month for month in periods if month.get("year_formula") and month.get("formula")}
    if not targets:
        return {}
    rows = await session.execute(
        select(MonthNote, BirthProfile.birth_date).select_from(Order)
        .join(BirthProfile, BirthProfile.id == Order.birth_profile_id)
        .join(MonthNote, MonthNote.birth_profile_id == BirthProfile.id)
        .where(
            Order.id == report.order_id, Order.bot_id == report.bot_id, Order.user_id == report.user_id,
            Order.partner_profile_id.is_(None), month_journal_purchase(),
            BirthProfile.bot_id == report.bot_id, BirthProfile.user_id == report.user_id,
            MonthNote.period.in_(tuple(targets)), MonthNote.text != "",
        )
    )
    references = {}
    for note, birthday in rows:
        year, month = map(int, note.period.split("-"))
        if (year, month) < (birthday.year, birthday.month):
            continue
        original = month_note_practice(note) or personal_month_practice(birthday, year, month)
        published = targets[note.period]
        if any(published[key] != original[key] for key in ("year_formula", "formula")):
            continue
        text = note.text.strip()
        if not text:
            continue
        draft = f"Из «Личного месяца»\n{text}"
        references[note.period] = {
            "text": text, "revision": note.revision, "question": PERSONAL_OBSERVATION_QUESTION,
            "draft": draft if len(draft) <= REPORT_MONTH_NOTE_LIMIT and "\x00" not in draft else None,
        }
    return references


async def report_personal_year_step(session: AsyncSession, report: Report, month: dict) -> dict | None:
    """Читает следующий шаг владельца, если его исходная формула совпадает с отчётом."""
    practice = month.get("year_practice")
    if not practice or month["paired"] or report.product_code not in YEAR_CYCLE_PRODUCTS:
        return None
    step = await session.scalar(
        select(PersonalYearReflection).select_from(Order)
        .join(BirthProfile, BirthProfile.id == Order.birth_profile_id)
        .join(PersonalYearReflection, PersonalYearReflection.birth_profile_id == BirthProfile.id)
        .where(
            Order.id == report.order_id, Order.bot_id == report.bot_id, Order.user_id == report.user_id,
            Order.partner_profile_id.is_(None), month_journal_purchase(),
            BirthProfile.bot_id == report.bot_id, BirthProfile.user_id == report.user_id,
            PersonalYearReflection.year == practice["year"], PersonalYearReflection.next_step != "",
        ).execution_options(populate_existing=True)
    )
    if step is None or not isinstance(step.practice, dict) or step.practice.get("formula") != practice["formula"]:
        return None
    text = step.next_step.strip()
    if not text or len(text) > REPORT_MONTH_NOTE_LIMIT or "\x00" in text:
        return None
    return {"text": text, "reuse_token": f"{PERSONAL_YEAR_STEP_PREFIX}{step.revision}"}


def reusable_personal_observation(journal: dict, source_revision: str) -> str | None:
    """Даёт сверенный черновик итога, пока у выбранного месяца нет своего наблюдения."""
    target = next(month for month in journal["periods"] if month["period"] == journal["selected"])
    reference = target.get("personal_observation")
    if reference and reference["revision"] == source_revision and not (target["entry"] or {}).get("text"):
        return reference["draft"]
    return None


def report_daily_observations_available(report: Report, month: dict) -> bool:
    """Определяет, есть ли личный исходный месяц для сверки дневных записей."""
    return bool(report.product_code in YEAR_CYCLE_PRODUCTS and not month["paired"]
                and month.get("year_formula") and month.get("formula"))


async def report_daily_observations(
    session: AsyncSession, report: Report, month: dict, *, now: datetime | None = None,
) -> list[dict]:
    """Сверяет одну личную покупку и один месяц с дневником той же анкеты."""
    if not report_daily_observations_available(report, month):
        return []
    profile = await session.scalar(
        select(BirthProfile).select_from(Order).join(BirthProfile, BirthProfile.id == Order.birth_profile_id).where(
            Order.id == report.order_id, Order.bot_id == report.bot_id, Order.user_id == report.user_id,
            Order.partner_profile_id.is_(None), month_journal_purchase(),
            BirthProfile.bot_id == report.bot_id, BirthProfile.user_id == report.user_id,
        )
    )
    if profile is None:
        return []
    year, number = map(int, month["period"].split("-"))
    current = personal_month_practice(profile.birth_date, year, number)
    if any(current[key] != month[key] for key in ("year_formula", "formula")):
        return []
    try:
        notes = await personal_month_daily_notes(session, profile, month["period"], now=now)
    except ValueError:
        return []
    entries = []
    for note in notes:
        if (note.practice.get("year_formula") != month["year_formula"]
                or note.practice.get("month_formula") != month["formula"]):
            continue
        question = note.practice.get("question")
        text = note.text.strip()
        if not isinstance(question, str) or not text or "\x00" in text:
            continue
        label = note.day.strftime("%d.%m.%Y")
        dated_copy = f"Из дневной практики · {label}\n{text}"
        entries.append({
            "day": note.day.isoformat(), "label": label, "question": question, "text": text, "revision": note.revision,
            "draft": dated_copy if len(dated_copy) <= REPORT_MONTH_NOTE_LIMIT else text,
        })
    return entries


def reusable_daily_observation(entries: list[dict], entry: dict | None, revision: str) -> str | None:
    """Копирует выбранную версию наблюдения в свободный итог."""
    if entry and entry.get("text"):
        return None
    return next((source["draft"] for source in entries if source["revision"] == revision), None)


async def report_month_journal(
    session: AsyncSession, report: Report, months: list[dict], requested: str | None = None,
    *, compare: tuple[str | None, str | None] = (None, None),
    now: datetime | None = None, include_practice_context: bool = True, include_daily_observations: bool = False,
) -> dict:
    """Добавляет ответы и выбирает запрошенный, текущий либо первый незаполненный месяц."""
    notes = {
        row.period: {
            "text": row.text, "revision": row.revision, **({"intention": row.intention} if row.intention else {}),
            **({"review_on": row.review_on.isoformat()} if row.review_on else {}),
        }
        for row in await session.scalars(select(ReportMonthNote).where(ReportMonthNote.report_id == report.id))
    }
    periods = []
    for month in months:
        entry = notes.get(month["period"])
        default_day = report_month_end(month["period"]).isoformat()
        review_on = (entry or {}).get("review_on") or default_day
        invitation = pair_month_invitation(month, date.fromisoformat(review_on))
        periods.append({
            **month, "entry": entry, "default_review_on": default_day,
            "review_on": review_on,
            **({"pair_invitation": invitation} if invitation else {}),
            "can_view_daily_observations": report_daily_observations_available(report, month),
        })
    _link_previous_notes(periods)
    year_plan = has_report_year(months)
    current = None
    upcoming = None
    next_period = None
    numbers, paired, additional = report_month_snapshot(report)
    local_day = report_month_local_day(numbers, now or datetime.now(UTC))
    this_month = local_day.isoformat()[:7]
    recorded = [period["period"] for period in periods if period["entry"] and period["entry"]["text"]]
    planned = {month["period"] for month in periods
               if month["entry"] and month["entry"].get("intention") and not month["entry"]["text"]}
    unfinished = _unfinished_months(months, this_month, planned)
    if year_plan:
        current = next((month["period"] for month in months if month["period"] == this_month), None)
        upcoming = _next_month(periods, this_month, set(recorded))
        next_period = upcoming["period"] if upcoming else None
        for month in periods:
            if month["period"] in recorded:
                month["overview_status"] = "Есть запись"
            elif month["period"] in planned:
                month["overview_status"] = "Шаг намечен"
            elif month["period"] == next_period:
                month["overview_status"] = "Ближайшая сверка"
            elif month["period"] < this_month:
                month["overview_status"] = "Без записи"
            else:
                month["overview_status"] = "Запланировано"
    compared = []
    if recorded:
        first, second = compare
        first = first if first in recorded else recorded[0]
        compared.append(first)
        if len(recorded) > 1:
            second = second if second in recorded and second != first else next(
                period for period in reversed(recorded) if period != first
            )
            compared.append(second)
    pending = next((month["period"] for month in periods if month["period"] not in recorded), periods[-1]["period"])
    candidates = [
        month for month in periods if month["period"] >= this_month
        and (not month.get("last_recorded_period") or month["period"] == next_period)
    ]
    references, finance, pair, child, career = (
        await _practice_references(session, report, include_week=bool(candidates))
        if include_practice_context else ([], None, None, None, None)
    )
    if references:
        for month in candidates:
            month["has_week_reference"] = True
    if include_practice_context:
        personal = await _personal_month_references(session, report, periods)
        for month in periods:
            if observation := personal.get(month["period"]):
                month["personal_observation"] = observation
            if month.get("year_practice") and (step := await report_personal_year_step(session, report, month)):
                month["personal_year_step"] = step
    focus = numbers.get("focus") if not paired else None
    label = focus.get("label") if isinstance(focus, dict) else None
    blocks = _three_month_reviews(periods, this_month) if year_plan else []
    if blocks:
        entries = {entry.start_period: {
            "summary": entry.summary, "next_step": entry.next_step, "revision": entry.revision,
        } for entry in await session.scalars(select(ReportQuarterNote).where(ReportQuarterNote.report_id == report.id))}
        for block in blocks:
            entry = entries.get(block["periods"][0])
            block["entry"] = entry
            if entry and entry["next_step"]:
                block["reuse_step_token"] = f"{QUARTER_STEP_PREFIX}{entry['revision']}"
    reflection = _three_month_question(report.product_code, paired=periods[0]["paired"], focus=focus) if blocks else None
    year_review = (
        _year_review(periods, blocks, report.product_code, await session.get(ReportYearNote, report.id),
                     await session.get(ReportYearFollowup, report.id))
        if year_plan else None
    )
    year_due = (
        _year_review_due(year_review["period"], local_day)
        if year_review and year_review["sources"] and not year_review["entry"] else None
    )
    selected = requested or current or pending
    target_entry = notes.get(selected) or {}
    if pair and selected >= this_month:
        pair["can_reuse"] = not (target_entry.get("intention") or target_entry.get("text"))
    else:
        pair = None
    if child and selected >= max(this_month, child["day"][:7]):
        child["can_reuse"] = bool(child["step"]) and not (target_entry.get("intention") or target_entry.get("text"))
    else:
        child = None
    if career and career["day"] and career["day"][:7] == selected:
        career["intention"] = (
            f"{career['step']}\n\nПризнак результата · {career['criterion']}" if career["criterion"] else career["step"]
        )
        career["can_reuse"] = len(career["intention"]) <= REPORT_MONTH_NOTE_LIMIT and not any(
            target_entry.get(field) for field in ("intention", "text", "review_on")
        )
    else:
        career = None
    prior = next((block for block in reversed(blocks) if block.get("entry") and block["periods"][-1] < selected), None)
    journal = {"periods": periods, "selected": selected, "entry_limit": REPORT_MONTH_NOTE_LIMIT,
            "year_plan": year_plan, "review": {"recorded": recorded, "compared": compared, "upcoming": upcoming,
                                             "unfinished": unfinished, "blocks": blocks, "reflection": reflection,
                                             "example": quarter_review_example(report.product_code, numbers, paired=paired)
                                             if blocks else None,
                                             "year": year_review, "year_due": year_due,
                                             "previous_block": prior},
            "week_reference": references[-1] if references else None, "week_references": references,
            "finance_reference": finance, "pair_reference": pair, "child_reference": child, "career_reference": career,
            "focus_label": label if isinstance(label, str) else None, "additional": additional}
    if include_daily_observations:
        target = next(month for month in periods if month["period"] == selected)
        journal["daily_observations"] = await report_daily_observations(session, report, target, now=now)
        journal["daily_observation_question"] = REPORT_DAILY_QUESTION
    return journal


def reusable_career_month_checkin(journal: dict, source_revision: str) -> dict | None:
    """Проверяет сохранённую редакцию решения и пустой план месяца."""
    source = journal.get("career_reference")
    return source if source and source["can_reuse"] and source["reuse_token"] == source_revision else None


def reusable_report_month_step(journal: dict, source_revision: str) -> str | None:
    """Находит шаг из шаблона или исходной записи, пока поле нового шага свободно."""
    periods = journal["periods"]
    target = next(month for month in periods if month["period"] == journal["selected"])
    if (target["entry"] or {}).get("intention"):
        return None
    if template := REPORT_MONTH_STEP_TEMPLATES.get(source_revision):
        return (target.get(template) or {}).get("step")
    if source_revision.startswith(PERSONAL_YEAR_STEP_PREFIX):
        source = target.get("personal_year_step")
        return source["text"] if source and source["reuse_token"] == source_revision else None
    if source_revision.startswith(QUARTER_STEP_PREFIX):
        source = journal["review"]["previous_block"]
        return source["entry"]["next_step"] if source and source.get("reuse_step_token") == source_revision else None
    if source_revision.startswith((PAIR_STEP_PREFIX, CHILD_STEP_PREFIX)):
        source = journal.get("pair_reference" if source_revision.startswith(PAIR_STEP_PREFIX) else "child_reference")
        return source["step"] if source and source["can_reuse"] and source["reuse_token"] == source_revision else None
    if source_revision.startswith(CAREER_STEP_PREFIX):
        source = reusable_career_month_checkin(journal, source_revision)
        return source["intention"] if source else None
    if source_revision.startswith("w"):
        if not target.get("has_week_reference"):
            return None
        return next((reference["text"] for reference in journal["week_references"]
                     if reference["reuse_token"] == source_revision), None)
    if (finance := journal.get("finance_reference")) and finance["revision"] == source_revision:
        return finance["step"] or None
    sources = {target.get("last_recorded_period"), target.get("previous_period")}
    for month in periods:
        entry = month["entry"] or {}
        if month["period"] in sources and entry.get("revision") == source_revision:
            return entry.get("intention") or None
    return None


def render_report_month_notes(journal: dict) -> str | None:
    """Собирает только сохранённые записи рядом с их упражнениями и вопросами."""
    recorded = sorted(
        (month for month in journal["periods"] if month["entry"]
         and (month["entry"]["text"] or month["entry"].get("intention"))),
        key=lambda month: month["period"],
    )
    blocks = [block for block in journal.get("review", {}).get("blocks", []) if block.get("entry")]
    year = journal.get("review", {}).get("year") or {}
    if not recorded and not blocks and not year.get("entry") and not year.get("followup"):
        return None
    paired = journal["periods"][0]["paired"]
    title = "Месяцы для двоих" if paired else "Личные месяцы"
    lines = [f"Astro AI · {title}", f"Записи за {len(recorded)} из {len(journal['periods'])} месяцев."]
    if journal.get("additional"):
        lines.append("Дополнительный план")
    if focus := journal.get("focus_label"):
        lines.append(f"Тема заданий · {focus}")
    for month in recorded:
        lines.extend(("", f"{month['label']} · {month['title']}"))
        lines.extend(f"{row['label']} · {row['formula']}" for row in month.get("calculations", ()))
        lines.append(month["action"])
        lines.extend(f"{number}. {question}" for number, question in enumerate(month["questions"], 1))
        if intention := month["entry"].get("intention"):
            lines.extend(("Наш шаг" if paired else "Мой шаг", intention))
        if date_str := month["entry"].get("review_on"):
            lines.append(f"Дата сверки · {date.fromisoformat(date_str):%d.%m.%Y}")
        if result := month["entry"]["text"]:
            lines.extend(("Общий итог" if paired else "Моё наблюдение", result))
    if sum(bool(month["entry"]["text"]) for month in recorded) > 1:
        lines.extend(("", "Что изменилось между записями? Какой шаг вы готовы повторить вместе?"
                      if paired else "Что изменилось между записями? Какой шаг стоит повторить?"))
    for block in blocks:
        entry = block["entry"]
        lines.extend(("", f"Сверка за три месяца · {block['label']}"))
        if entry["summary"]:
            lines.extend(("Вывод", entry["summary"]))
        if entry["next_step"]:
            lines.extend(("Следующий шаг", entry["next_step"]))
    if entry := year.get("entry"):
        lines.extend(("", f"Итог года отчёта · {year['label']}"))
        if entry["summary"]:
            lines.extend(("Вывод", entry["summary"]))
        if entry["next_step"]:
            lines.extend(("Следующий шаг", entry["next_step"]))
    if followup := year.get("followup"):
        day = date.fromisoformat(followup["review_on"])
        lines.extend(("", f"Сверка шага после итогов года · {day:%d.%m.%Y}"))
        if followup["step"] != (year.get("entry") or {}).get("next_step"):
            lines.append(followup["step"])
        if followup["result"]:
            lines.extend(("Что получилось", followup["result"]))
    return "\n".join(lines) + "\n"


def report_month_notes_response(journal: dict) -> Response | None:
    """Отдаёт архив заметок как приватное вложение UTF-8."""
    if (archive := render_report_month_notes(journal)) is None:
        return None
    return Response(archive, media_type="text/plain", headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'attachment; filename="{REPORT_MONTH_NOTES_FILENAME}"',
    })


async def save_report_month_note(
    session: AsyncSession, report_id: int, period: str, text: str | None, revision: str | None,
    *, intention: str | None = None, review_on: date | None = None, keep_review_on: bool = True,
    now: datetime | None = None,
) -> None:
    """Сохраняет шаг и итог одной версией после блокировки отчёта."""
    note = await session.get(ReportMonthNote, (report_id, period))
    existing = (note.text, note.intention) if note else ("", "")
    result = text.strip() if text is not None else existing[0]
    planned = intention.strip() if intention is not None else existing[1]
    previous_day = note.review_on if note else None
    chosen_day = previous_day if keep_review_on and review_on is None else review_on
    if review_on and review_on.isoformat()[:7] != period:
        raise ValueError("Выбери дату внутри этого месяца.")
    if review_on and not planned and review_on != previous_day:
        raise ValueError("Сначала наметь шаг, к которому нужно вернуться.")
    if not planned:
        chosen_day = None
    if len(result) > REPORT_MONTH_NOTE_LIMIT or len(planned) > REPORT_MONTH_NOTE_LIMIT:
        raise ValueError(f"В каждом поле можно сохранить до {REPORT_MONTH_NOTE_LIMIT} символов.")
    if (result, planned) == existing and chosen_day == previous_day:
        return
    if revision != (note.revision if note else None):
        raise ReportMonthNoteConflict("Запись уже изменилась в другом окне.")
    if not result and not planned:
        await session.delete(note)
        return
    if note is None:
        note = ReportMonthNote(report_id=report_id, period=period)
        session.add(note)
    instant = now or datetime.now(UTC)
    if not planned:
        note.intention_recorded_at = None
    elif not existing[1]:
        note.intention_recorded_at = instant
    if not result:
        note.result_recorded_at = None
    elif not existing[0]:
        note.result_recorded_at = instant
    note.text = result
    note.intention = planned
    note.review_on = chosen_day
    note.revision = token_hex(16)


async def save_report_review_note(
    session: AsyncSession, report_id: int, months: list[dict], period: str,
    summary: str | None, next_step: str | None, revision: str | None,
    *, kind: Literal["quarter", "year"] = "quarter",
) -> None:
    """Сохраняет вывод по кварталу или году под блокировкой оплаченного отчёта."""
    year = kind == "year"
    valid_periods = months[-1:] if year else months[::MONTH_REVIEW_SPAN]
    if not has_report_year(months) or period not in {month["period"] for month in valid_periods}:
        raise ValueError("Годовой итог открывается из последнего месяца отчёта." if year
                         else "Выбери начало трёхмесячного периода этого отчёта.")
    if year:
        note = await session.get(ReportYearNote, report_id, populate_existing=True)
    else:
        note = await session.get(ReportQuarterNote, (report_id, period), populate_existing=True)
    before = (note.summary, note.next_step) if note else ("", "")
    values = (
        summary.strip() if summary is not None else before[0],
        next_step.strip() if next_step is not None else before[1],
    )
    if any(len(value) > REPORT_MONTH_NOTE_LIMIT or "\x00" in value for value in values):
        raise ValueError(f"В каждом поле можно сохранить до {REPORT_MONTH_NOTE_LIMIT} символов.")
    if before == values:
        return
    if revision != (note.revision if note else None):
        raise ReportMonthNoteConflict("Итог сверки уже изменился в другом окне.")
    if not any(values):
        await session.delete(note)
        return
    if note is None:
        note = ReportYearNote(report_id=report_id) if year else ReportQuarterNote(report_id=report_id, start_period=period)
        session.add(note)
    note.summary, note.next_step = values
    note.revision = token_hex(16)


async def save_report_year_followup(
    session: AsyncSession, report_id: int, months: list[dict], period: str, *,
    revision: str | None, source_revision: str | None = None, review_on: date | None = None,
    result: str | None = None, remove: bool = False,
) -> None:
    """Сохраняет одну сверку года под блокировкой купленного отчёта."""
    if not has_report_year(months) or period != months[-1]["period"]:
        raise ValueError("Сверка шага открывается из последнего месяца отчёта.")
    saved = await session.get(ReportYearFollowup, report_id, populate_existing=True)
    if revision != (saved.revision if saved else None):
        raise ReportMonthNoteConflict("Сверка шага уже изменилась в другом окне.")
    if remove:
        if saved:
            await session.delete(saved)
        return
    answer = result.strip() if result is not None else saved.result if saved else ""
    if len(answer) > REPORT_MONTH_NOTE_LIMIT or "\x00" in answer:
        raise ValueError(f"В результате можно сохранить до {REPORT_MONTH_NOTE_LIMIT} символов.")
    if saved:
        day = review_on or saved.review_on
        if (day, answer) == (saved.review_on, saved.result):
            return
        if day != saved.review_on:
            saved.calendar_sequence += 1
            saved.calendar_updated_at = datetime.now(UTC)
    else:
        source = await session.get(ReportYearNote, report_id, populate_existing=True)
        if not source or not source.next_step:
            raise ValueError("Сначала сохрани следующий шаг в годовом итоге.")
        if source_revision != source.revision:
            raise ReportMonthNoteConflict("Следующий шаг изменился. Открой годовой итог заново.")
        if review_on is None:
            raise ValueError("Выбери дату сверки.")
        day = review_on
        saved = ReportYearFollowup(report_id=report_id, step=source.next_step, calendar_key=token_hex(16))
        session.add(saved)
    saved.review_on, saved.result, saved.revision = day, answer, token_hex(16)
