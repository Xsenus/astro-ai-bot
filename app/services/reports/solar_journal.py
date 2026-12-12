"""Связывает годовой планер с личными записями владельца отчёта."""

from collections import defaultdict
from collections.abc import Collection, Sequence
from datetime import UTC, date, datetime
from secrets import token_hex

from fastapi import Response
from sqlalchemy import String, cast, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.report import Report
from app.models.solar_journal import SolarJournalNote
from app.models.user import User
from app.services.astro.local_birth_time import load_birth_zone
from app.services.astro.solar_options import SOLAR_PRODUCTS
from app.services.reports.order_history import latest_payment_status
from app.services.reports.saved_trials import matching_trial_notes
from app.services.reports.solar_goal_measurements import (
    SOLAR_MEASUREMENT_LABELS, load_solar_measurements, solar_measurement_review,
)
from app.services.reports.solar_note_content import (
    SOLAR_PRIORITY_MARKER, SOLAR_PRIORITY_TEMPLATE, read_solar_priority, solar_next_cycle_goal, solar_note_observation,
)
from app.services.reports.solar_review import get_solar_months, solar_quarter_overview

SOLAR_NOTE_LIMIT = 600
SOLAR_NOTES_FILENAME = "astro-ai-solar-notes.txt"


class SolarNoteConflict(ValueError):
    """Отклоняет устаревшую запись, когда она отличается от сохранённой."""


async def load_solar_journal(
    session: AsyncSession, *, bot_id: int, user: User | None, report_id: int, for_update: bool = False,
) -> tuple[Report, dict] | None:
    """Открывает оплаченный планер владельцу и блокирует отчёт перед записью."""
    if for_update and user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    if user is None or user.is_anonymized or user.bot_id != bot_id:
        return None
    query = select(Report).join(Order, Report.order_id == Order.id).where(
        Report.id == report_id, Report.bot_id == bot_id, Report.user_id == user.id,
        Order.bot_id == bot_id, Order.user_id == user.id, Order.amount > 0, Order.status.in_(("paid", "completed")),
    )
    if for_update:
        query = query.with_for_update(of=Report, key_share=True).execution_options(populate_existing=True)
    report = await session.scalar(query)
    if report is not None and (planner := get_solar_months(report)):
        return report, planner
    return None


def _solar_cycle_chart(report: Report) -> tuple[int | None, dict | None]:
    """Читает год возврата и натальные положения только из снимка отчёта."""
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    solar = snapshot.get("solar")
    natal = snapshot.get("natal")
    year = solar.get("year") if isinstance(solar, dict) else None
    positions = natal.get("positions") if isinstance(natal, dict) else None
    if type(year) is int and isinstance(positions, dict) and positions.get("Солнце"):
        return year, positions
    return None, None


def _solar_cycle_priority_template(goal: str, indicator: str = "") -> dict:
    """Подставляет цель и признак результата в стандартный блок приоритета."""
    note = SOLAR_PRIORITY_TEMPLATE.replace("Приоритет —", f"Приоритет — {goal}", 1)
    if indicator:
        prefix = "\nПризнак результата —"
        note = note.replace(prefix, f"{prefix} {indicator}", 1)
    return {
        "note_marker": SOLAR_PRIORITY_MARKER,
        "note_template": note,
    }


def solar_cycle_priority_draft(text: str, source: dict) -> str | None:
    """Добавляет приоритет к свободной заметке, сохраняя её текст."""
    template = source.get("priority_template")
    if not template or SOLAR_PRIORITY_MARKER in {line.strip() for line in text.splitlines()}:
        return None
    draft = "\n\n".join(part for part in (text, template["note_template"]) if part)
    return draft if len(draft) <= SOLAR_NOTE_LIMIT else None


async def solar_trial_priority(session: AsyncSession, report: Report) -> dict | None:
    """Предлагает цель из пробы для той же анкеты, даты возврата и города соляра."""
    if report.product_code != "solar_year_report":
        return None
    steps = (report.chart_data or {}).get("practice_plan")
    if not steps:
        return None
    notes = await matching_trial_notes(session, report, steps, week=1)
    transfer = notes[0].get("exercise_transfer") if notes else None
    if not transfer or transfer["exercise"] != "solarquarter":
        return None
    goal, indicator, first_step, checkin = transfer["values"]
    if not goal:
        return None
    template = _solar_cycle_priority_template(goal, indicator)
    result = {"goal": goal, "indicator": indicator, "first_step": first_step, "checkin": checkin}
    if len(template["note_template"]) <= SOLAR_NOTE_LIMIT:
        result.update(revision=transfer["revision"], priority_template=template)
    return result


async def related_solar_cycles(session: AsyncSession, report: Report) -> dict:
    """Связывает соседние оплаченные циклы одной анкеты, не раскрывая другие заказы."""
    year, chart = _solar_cycle_chart(report)
    if year is None:
        return {}
    profile_join = (BirthProfile.id == Order.birth_profile_id) & (BirthProfile.user_id == Order.user_id) & (
        BirthProfile.bot_id == Order.bot_id
    )
    current = (await session.execute(
        select(Order.birth_profile_id, Order.web_payment_method, BirthProfile.name).join(BirthProfile, profile_join)
        .where(Order.id == report.order_id, Order.user_id == report.user_id, Order.bot_id == report.bot_id,
               Order.amount > 0, latest_payment_status() == "succeeded"),
    )).one_or_none()
    if current is None:
        return {}
    profile_id, web_method, profile_name = current
    web = web_method is not None
    same_profile = (Order.web_payment_method.is_not(None) if web else
                    Order.web_payment_method.is_(None) & (Order.birth_profile_id == profile_id))
    adjacent_years = (str(year - 1), str(year + 1))
    statement = (
        select(Report, BirthProfile.name).join(Order, Order.id == Report.order_id).join(BirthProfile, profile_join)
        .where(
            Report.bot_id == report.bot_id, Report.user_id == report.user_id, Report.product_code.in_(SOLAR_PRODUCTS),
            Report.status == "ready", Report.pdf_file_path.is_not(None),
            cast(Report.chart_data["solar"]["year"].as_string(), String).in_(adjacent_years),
            Order.bot_id == report.bot_id, Order.user_id == report.user_id, Order.amount > 0,
            Order.status.in_(("completed",) if web else ("paid", "completed")),
            same_profile, latest_payment_status() == "succeeded",
        ).order_by(Report.id.desc())
    )
    linked = {}
    previous = {}
    for related, name in await session.execute(statement):
        related_year, related_chart = _solar_cycle_chart(related)
        if related_chart != chart or (web and name.casefold().split() != profile_name.casefold().split()):
            continue
        if not get_solar_months(related):
            continue
        card = {"report_id": related.id, "order_id": related.order_id, "title": related.title, "year": related_year}
        if related_year == year + 1:
            linked.setdefault("next", card)
        else:
            previous[related.id] = card
    if previous:
        linked["previous"] = {**next(iter(previous.values())), "period": 12}
        notes = await session.scalars(select(SolarJournalNote).where(
            SolarJournalNote.report_id.in_(previous), SolarJournalNote.period.between(10, 12),
        ).order_by(SolarJournalNote.report_id.desc(), SolarJournalNote.period.desc()))
        for note in notes:
            if goal := solar_next_cycle_goal(note.text):
                template = _solar_cycle_priority_template(goal)
                previous_note = {**previous[note.report_id], "period": note.period, "goal": goal}
                if len(template["note_template"]) <= SOLAR_NOTE_LIMIT:
                    previous_note.update(revision=note.revision, priority_template=template)
                linked["previous"] = previous_note
                break
    return linked


async def compare_solar_cycle_period(
    session: AsyncSession, report: Report, planner: dict, number: int, previous: dict,
) -> dict | None:
    """Сопоставляет одинаковый номер периода с уже проверенным предыдущим циклом."""
    related = await session.get(Report, previous["report_id"])
    past = get_solar_months(related) if related is not None else None
    target = next((item for item in planner["periods"] if item["number"] == number), None)
    source = next((item for item in past["periods"] if item["number"] == number), None) if past else None
    if not target or not source:
        return None
    entries = await session.execute(select(SolarJournalNote.report_id, SolarJournalNote.text).where(
        SolarJournalNote.report_id.in_((report.id, related.id)), SolarJournalNote.period == number,
    ))
    observations = {rid: solar_note_observation(text) for rid, text in entries}

    def card(period: dict, source_report: Report, zone: str, year: int) -> dict:
        """Сохраняет исходные даты и упражнение из снимка выбранного цикла."""
        month = period["personal_month"]
        solar = source_report.chart_data["solar"]
        return {
            "report_id": source_report.id, "order_id": source_report.order_id, "title": source_report.title, "year": year,
            "place": solar.get("city") or zone,
            "start_date": period["start_date"], "end_date": period["end_date"],
            "theme": month["theme"], "action": month["action"], "observation": observations.get(source_report.id, ""),
        }

    return {
        "period": number, "previous": card(source, related, past["timezone"], previous["year"]),
        "current": card(target, report, planner["timezone"], previous["year"] + 1),
        "question": "Что изменилось за год в похожей ситуации? Какое действие стоит повторить?",
    }


def _next_unwritten_period(periods: Sequence[dict], today: str, recorded: Collection[int]) -> dict | None:
    """Выбирает первую незаполненную сверку текущего или будущего периода."""
    return next((period for period in periods if period["end_date"] >= today and period["number"] not in recorded), None)


def _journal_review(periods: list[dict], today: str) -> dict:
    """Находит записи для сравнения и ближайший период без личного ответа."""
    recorded = [period["number"] for period in periods if period["observation"]]
    upcoming = _next_unwritten_period(periods, today, recorded)
    question = "Какое наблюдение стоит перенести в следующий цикл?" if today > periods[-1]["end_date"] else (
        "Что изменилось между этими периодами? Какой шаг стоит повторить?" if len(recorded) > 1 else
        "Какой вывод из этой записи поможет выбрать следующий шаг?"
    )
    return {"recorded": recorded, "upcoming": upcoming["number"] if upcoming else None, "question": question}


def _quarter_recaps(quarters: dict[int, dict], periods: list[dict], today: str) -> list[dict]:
    """Собирает хронологию приоритета и готовые наблюдения по каждому кварталу."""
    by_number = {period["number"]: period for period in periods}
    recaps = []
    for number, quarter in quarters.items():
        group = [by_number[period] for period in quarter["periods"]]
        starting = group[0].get("active_priority")
        sources = list(dict.fromkeys(
            priority["period"] for item in group if (priority := item.get("active_priority"))
        ))
        recorded = [item["number"] for item in group if item["observation"]]
        following = quarters.get(number + 1)
        next_group = [by_number[period] for period in following["periods"]] if following else []
        upcoming = _next_unwritten_period(next_group, today, {item["number"] for item in next_group if item["observation"]})
        recaps.append({
            **quarter,
            "recap": {
                "start_priority_period": starting["period"] if starting else None,
                "priority_periods": sources,
                "recorded": recorded,
                "next_period": upcoming["number"] if upcoming else None,
                "question": ("Что удалось проверить по записям квартала? Какой шаг стоит повторить в следующем?"
                             if number < 4 else "Какой вывод из записей квартала стоит взять в следующий цикл?"),
            },
        })
    return recaps


async def next_solar_reviews(
    session: AsyncSession, planners: dict[int, dict], *, now: datetime | None = None,
) -> dict[int, dict]:
    """Читает только номера записанных периодов для уже доступных владельцу планеров."""
    if not planners:
        return {}
    rows = await session.execute(select(SolarJournalNote.report_id, SolarJournalNote.period).where(
        SolarJournalNote.report_id.in_(planners), SolarJournalNote.has_observation.is_(True),
    ))
    recorded = defaultdict(set)
    for report_id, period in rows:
        recorded[report_id].add(period)

    instant = now or datetime.now(UTC)
    reviews = {}
    for report_id, planner in planners.items():
        try:
            today = instant.astimezone(load_birth_zone(planner["timezone"])).date().isoformat()
            upcoming = _next_unwritten_period(planner["periods"], today, recorded[report_id])
            if upcoming:
                review_on = date.fromisoformat(upcoming["review_date"])
                reviews[report_id] = {"period": upcoming["number"], "next_review_on": review_on.isoformat(),
                                      "next_title": upcoming["personal_month"]["theme"]}
        except (KeyError, TypeError, ValueError):
            # Старый неполный планер не должен скрывать остальные отчёты владельца.
            continue
    return reviews


async def solar_journal_payload(
    session: AsyncSession, report_id: int, planner: dict, *, now: datetime | None = None, link_cycles: Report | None = None,
) -> dict:
    """Показывает зафиксированные упражнения, отметку текущего периода и личные записи."""
    notes = {
        note.period: {"text": note.text, "revision": note.revision}
        for note in await session.scalars(select(SolarJournalNote).where(SolarJournalNote.report_id == report_id))
    }
    zone = load_birth_zone(planner["timezone"])
    today = (now.astimezone(zone) if now else datetime.now(zone)).date().isoformat()
    periods = [
        {
            **period, "current": period["start_date"] <= today <= period["end_date"],
            "entry": notes.get(period["number"]),
        }
        for period in planner["periods"]
    ]
    active_priority = None
    for period in periods:
        observation = ""
        if entry := period["entry"]:
            _, priority = read_solar_priority(entry["text"].split("\n\n"))
            if priority.get("goal"):
                active_priority = {"period": period["number"], **priority}
            observation = solar_note_observation(entry["text"])
        period["observation"] = observation
        period["active_priority"] = active_priority
    fallback = periods[0] if today < periods[0]["start_date"] else periods[-1]
    selected = next((period for period in periods if period["current"]), fallback)
    review = _journal_review(periods, today)
    measurements = await load_solar_measurements(session, report_id)
    by_number = {item["number"]: item for item in periods}
    measurement_reviews = [
        pending for item in measurements
        if item["period"] in by_number and (pending := solar_measurement_review(
            by_number[item["period"]], sum(value != "" for value in item["values"]),
        ))
    ]
    return {
        "periods": periods, "selected": selected["number"], "count": len(review["recorded"]),
        "has_notes": bool(notes or measurements),
        "annual_focus": planner.get("annual_focus"),
        "goal_example": planner.get("goal_example"),
        "measurements": measurements,
        "measurement_reviews": measurement_reviews,
        "priority_template": {"note_marker": SOLAR_PRIORITY_MARKER, "note_template": SOLAR_PRIORITY_TEMPLATE},
        "entry_limit": SOLAR_NOTE_LIMIT, "review": review,
        "cycles": await related_solar_cycles(session, link_cycles) if link_cycles else {},
        "quarters": _quarter_recaps(solar_quarter_overview(planner.get("quarter_reviews"), periods), periods, today),
    }


def solar_notes_response(journal: dict) -> Response | None:
    """Готовит текстовый архив сохранённых ответов в порядке периодов."""
    measurements = {item["period"]: item for item in journal.get("measurements", [])}
    entries = [period for period in journal["periods"] if period["entry"] or period["number"] in measurements]
    if not entries:
        return None
    lines = ["Итоги соляра Astro AI", f"Записи за {len(entries)} из {len(journal['periods'])} периодов."]
    for period in entries:
        start = date.fromisoformat(period["start_date"]).strftime("%d.%m.%Y")
        end = date.fromisoformat(period["end_date"]).strftime("%d.%m.%Y")
        lines.extend((
            "", f"Период {period['number']} · {start} — {end} · {period['personal_month']['theme']}",
        ))
        if step := period.get("roadmap_step"):
            lines.append(f"Шаг · {step['title']}")
        if period["entry"]:
            lines.append(period["entry"]["text"])
        if sheet := measurements.get(period["number"]):
            lines.extend(("", f"Личная сверка · {sheet['metric']}"))
            lines.extend(f"{label} · {value or '—'}" for label, value in
                         zip(SOLAR_MEASUREMENT_LABELS, sheet["values"], strict=True))
            if sheet["difference"] != "":
                lines.append(f"Среднее до · {sheet['before']} / после · {sheet['after']} / разница · {sheet['difference']}")
    return Response("\n".join(lines) + "\n", media_type="text/plain", headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'attachment; filename="{SOLAR_NOTES_FILENAME}"',
    })


async def save_solar_note(
    session: AsyncSession, report_id: int, period: int, text: str, revision: str | None,
) -> None:
    """Редактирует заметку после блокировки родительского отчёта вызывающим кодом."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(cleaned) > SOLAR_NOTE_LIMIT or "\x00" in cleaned:
        raise ValueError(f"Запись может содержать до {SOLAR_NOTE_LIMIT} символов.")
    note = await session.get(SolarJournalNote, (report_id, period))
    if cleaned == (note.text if note else ""):
        return
    if revision != (note.revision if note else None):
        raise SolarNoteConflict("Запись изменилась в другом окне. Проверь сохранённый вариант.")
    if not cleaned:
        await session.delete(note)
        return
    if note is None:
        note = SolarJournalNote(report_id=report_id, period=period)
        session.add(note)
    note.text = cleaned
    note.revision = token_hex(16)
    note.has_observation = bool(solar_note_observation(cleaned))
