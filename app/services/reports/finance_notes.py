"""Сохраняет личный итог к новому упражнению из календаря."""

from collections import defaultdict
from datetime import date
from secrets import token_hex

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.report import Report
from app.models.report_finance_note import ReportFinanceNote
from app.services.reports.finance_calendar import current_finance_calendar, finance_review_on

FINANCE_NOTE_LIMIT = 600
FINANCE_NOTE_CONFLICT = "Запись уже изменилась в другом окне."
FINANCE_NOTE_UNAVAILABLE = "Для этой даты запись недоступна."
FINANCE_COMPARE_UNAVAILABLE = "Для сравнения нужны два сохранённых итога по одной теме."
FINANCE_COMPARE_DATES = "Выбери две разные даты."
FINANCE_COMPARE_QUESTION = "Что изменилось между двумя попытками? Какой шаг стоит повторить?"
FINANCE_PREVIOUS_QUESTION = "Что повторишь из прошлой попытки? Что изменишь и по какому признаку сравнишь результаты?"


def _entry(note: ReportFinanceNote | None) -> dict | None:
    """Показывает автору текущий текст и редакцию."""
    return {"text": note.text, "revision": note.revision} if note else None


async def finance_calendar_with_notes(
    session: AsyncSession, report: Report, *, start_on: date | None = None,
) -> dict | None:
    """Дополняет текущий диапазон сохранёнными итогами его упражнений."""
    calendar = await current_finance_calendar(report, start_on=start_on)
    if calendar is not None:
        await attach_finance_notes(session, report.id, calendar)
    return calendar


async def attach_finance_notes(session: AsyncSession, report_id: int, calendar: dict) -> None:
    """Читает записи диапазона и по одной более ранней записи каждой темы."""
    events = [(item, date.fromisoformat(item["day"])) for item in calendar["events"] if not item["published"]]
    if not events:
        return
    first = min(day for _, day in events)
    last = max(day for _, day in events)
    note = ReportFinanceNote
    relevant = (note.report_id == report_id, note.topic.in_({item["topic"] for item, _ in events}), note.text != "")
    before_range = select(note.topic, func.max(note.day)).where(*relevant, note.day < first).group_by(note.topic)
    rows = await session.scalars(select(note).where(
        *relevant, or_(note.day.between(first, last), tuple_(note.topic, note.day).in_(before_range)),
    ).order_by(note.day.desc()))
    by_date = {}
    by_topic = defaultdict(list)
    for row in rows:
        by_date[row.day, row.topic] = row
        by_topic[row.topic].append(row)
    for event, day in events:
        topic = event["topic"]
        event["note"] = _entry(by_date.get((day, topic)))
        previous = next((row for row in by_topic[topic] if row.day < day), None)
        event["previous_note"] = (
            {"day": previous.day.isoformat(), "text": previous.text, "question": FINANCE_PREVIOUS_QUESTION}
            if previous else None
        )


async def finance_note_history(session: AsyncSession, report_id: int) -> list[dict]:
    """Показывает даты сохранённых итогов без загрузки их текстов."""
    result = await session.execute(select(
        ReportFinanceNote.day, ReportFinanceNote.topic, ReportFinanceNote.start_on,
    ).where(ReportFinanceNote.report_id == report_id).order_by(ReportFinanceNote.day.desc(), ReportFinanceNote.topic))
    return [{"day": day.isoformat(), "topic": topic, "start_on": start.isoformat()} for day, topic, start in result]


def finance_note_comparison_topics(history: list[dict]) -> dict[str, list[dict]]:
    """Находит темы, по которым покупатель сохранил минимум два итога."""
    topics: dict[str, list[dict]] = {}
    for item in history:
        topics.setdefault(item["topic"], []).append(item)
    return {topic: entries for topic, entries in topics.items() if len(entries) >= 2}


async def compare_finance_notes(
    session: AsyncSession, report_id: int, topic: str, *, first: date | None = None, second: date | None = None,
) -> dict | None:
    """Читает два итога одной темы конкретного отчёта и сортирует их по дате."""
    if (first is None) != (second is None) or (first is not None and first == second):
        raise ValueError(FINANCE_COMPARE_DATES)
    query = select(ReportFinanceNote).where(ReportFinanceNote.report_id == report_id, ReportFinanceNote.topic == topic)
    if first is not None:
        query = query.where(ReportFinanceNote.day.in_((first, second)))
    notes = (await session.scalars(query.order_by(ReportFinanceNote.day.desc()).limit(2))).all()
    if len(notes) < 2:
        return None
    return {
        "topic": topic, "question": FINANCE_COMPARE_QUESTION,
        "entries": [
            {"day": note.day.isoformat(), "start_on": note.start_on.isoformat(), "text": note.text}
            for note in reversed(notes)
        ],
    }


async def editable_finance_event(
    session: AsyncSession, report: Report, *, start_on: date, day: date,
) -> tuple[dict, dict] | None:
    """Разрешает запись только к новому упражнению из рассчитанного диапазона."""
    if not 0 <= (day - start_on).days < 30:
        return None
    calendar = await finance_calendar_with_notes(session, report, start_on=start_on)
    event = finance_review_on(calendar, day.isoformat())
    return (calendar, event) if event and not event["published"] else None


async def save_finance_note(
    session: AsyncSession, report_id: int, event: dict, *, start_on: date, text: str, revision: str | None,
) -> tuple[bool, dict | None]:
    """Меняет итог под блокировкой отчёта и сверяет показанную редакцию."""
    text = text.strip()
    if len(text) > FINANCE_NOTE_LIMIT or "\0" in text:
        raise ValueError(f"Итог должен занимать не более {FINANCE_NOTE_LIMIT} символов.")
    day, topic = date.fromisoformat(event["day"]), event["topic"]
    current = await session.get(ReportFinanceNote, (report_id, day, topic))
    if text == (current.text if current else ""):
        return True, _entry(current)
    if revision != (current.revision if current else None):
        return False, _entry(current)
    if not text:
        if current:
            await session.delete(current)
        return True, None
    if current is None:
        current = ReportFinanceNote(report_id=report_id, day=day, topic=topic, start_on=start_on)
        session.add(current)
    current.text = text
    current.revision = token_hex(16)
    return True, _entry(current)
