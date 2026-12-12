"""Ищет записи владельца по домам и аспектам в сохранённых картах."""

from collections import defaultdict
from collections.abc import AsyncIterator
from typing import Literal
from unicodedata import normalize

from sqlalchemy import and_, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order
from app.models.report import Report
from app.models.report_aspect_note import ReportAspectNote
from app.models.report_house_note import ReportHouseNote
from app.services.reports.chart_figure import chart_review
from app.services.reports.house_notes import house_reading_key
from app.services.reports.order_history import can_read_saved_report, latest_payment_status

PAGE_SIZE = 12
SCAN_SIZE = 36
ChartNoteKind = Literal["house", "aspect"]
ChartNotePosition = tuple[int, ChartNoteKind, str]


def _normalized(text: str) -> str:
    """Учитывает Unicode, регистр и русские варианты е и ё."""
    return normalize("NFC", text).casefold().replace("ё", "е")


def _owned_orders(statement, bot_id: int, user_id: int, web_order_id: int | None):
    """Ограничивает отчёты обоих типов одной покупкой и владельцем."""
    query = statement.select_from(Report).join(Order, and_(
        Order.id == Report.order_id, Order.bot_id == Report.bot_id, Order.user_id == Report.user_id,
    )).where(
        Report.bot_id == bot_id, Report.user_id == user_id, Report.product_code != "free_mini_report",
        Order.status.in_(("paid", "completed", "pdf_failed")), Report.status.in_(("ready", "pdf_failed")),
    )
    if web_order_id is not None:
        query = query.where(
            Order.id == web_order_id, Order.web_payment_method.is_not(None), Order.status == "completed",
            Report.status == "ready", Report.pdf_file_path != "", latest_payment_status() == "succeeded",
        )
    return query


def _candidates(kind: ChartNoteKind, bot_id: int, user_id: int, state: str, web_order_id: int | None):
    """Выбирает поля заметки без повторной передачи сохранённых карт."""
    if kind == "house":
        note, key = ReportHouseNote, ReportHouseNote.house_key
        visible = or_(note.initial != "", note.follow_up != "")
    else:
        note, key = ReportAspectNote, ReportAspectNote.aspect_key
        visible = or_(note.initial != "", note.follow_up != "", note.review_on.is_not(None))
    statement = _owned_orders(select(
        Report.id.label("report_id"), literal(kind).label("kind"), key.label("key"),
        note.initial, note.follow_up, note.review_on,
    ), bot_id, user_id, web_order_id).join(note, note.report_id == Report.id).where(visible)
    if state == "open":
        return statement.where(note.follow_up == "")
    if state == "completed":
        return statement.where(note.follow_up != "")
    return statement


def _after_notes(notes, cursor: ChartNotePosition):
    """Продолжает страницу после позиции в порядке отчёта, вида и ключа."""
    report_id, kind, key = cursor
    return or_(
        notes.c.report_id < report_id,
        and_(notes.c.report_id == report_id, or_(
            notes.c.kind > kind, and_(notes.c.kind == kind, notes.c.key > key),
        )),
    )


def _chart_topics(snapshot: dict | None, kinds: set[ChartNoteKind]) -> dict:
    """Разбирает одну карту и получает только адресуемые записи и их подписи."""
    topics = {}
    for chart in chart_review(snapshot, include_wheel=False, include_aspects="aspect" in kinds):
        if "house" in kinds:
            for house in chart["houses"]:
                number = house["number"]
                key = house_reading_key(chart["key"], number)
                topics["house", key] = {
                    "chart_title": chart["title"], "title": f"Дом {number} · {house['theme']}",
                    "house_number": number, "theme": house["theme"],
                }
        for aspect in chart["aspects"]:
            if aspect["practice"]:
                topics["aspect", aspect["key"]] = {
                    "chart_title": chart["title"],
                    "title": f"{aspect['first']} и {aspect['second']} · {aspect['type']}",
                }
    return topics


def _excerpt(value: str) -> str:
    """Ограничивает текст в списке, полный вариант открывается в читалке."""
    return value[:160] + "…" if len(value) > 160 else value


async def iter_chart_notes(
    session: AsyncSession, *, bot_id: int, user_id: int, query: str = "", state: str = "all",
    kind: Literal["all", "house", "aspect"] = "all", after: ChartNotePosition | None = None,
    web_order_id: int | None = None,
) -> AsyncIterator[dict]:
    """Перебирает подходящие записи небольшими порциями и сохраняет полный текст."""
    terms = _normalized(query).split()
    kinds = ("house", "aspect") if kind == "all" else (kind,)
    notes = union_all(*(_candidates(section, bot_id, user_id, state, web_order_id) for section in kinds)).subquery()
    scan = select(notes).order_by(notes.c.report_id.desc(), notes.c.kind, notes.c.key).limit(SCAN_SIZE)
    reports = _owned_orders(select(
        Report.id, Report.title, Report.chart_data, Report.status, Report.quality_status,
        Report.content_text, Order.id.label("order_id"), Order.status.label("order_status"),
    ), bot_id, user_id, web_order_id)
    cursor = after
    while True:
        rows = (await session.execute(scan.where(_after_notes(notes, cursor)) if cursor else scan)).all()
        if not rows:
            break
        kinds_by_report = defaultdict(set)
        for row in rows:
            kinds_by_report[row.report_id].add(row.kind)
        cards = {
            row.id: (row.title, row.order_id, _chart_topics(row.chart_data, kinds_by_report[row.id]))
            for row in (await session.execute(reports.where(Report.id.in_(kinds_by_report)))).all()
            if web_order_id is not None or can_read_saved_report(
                row.order_status, row.status, row.quality_status, bool((row.content_text or "").strip()),
            )
        }
        for row in rows:
            if row.report_id not in cards:
                continue
            title, order_id, topics = cards[row.report_id]
            topic = topics.get((row.kind, row.key))
            if topic is None:
                continue
            if terms:
                subject = "Аспект" if row.kind == "aspect" else "Дом"
                text = _normalized(" ".join((title, topic["chart_title"], subject, topic["title"], row.initial, row.follow_up)))
                if not all(term in text for term in terms):
                    continue
            yield {
                "report_id": row.report_id, "order_id": order_id, "report_title": title, "kind": row.kind, "key": row.key,
                **topic, "initial": row.initial, "follow_up": row.follow_up,
                "review_on": row.review_on.isoformat() if row.review_on else None,
            }
        last = rows[-1]
        cursor = (last.report_id, last.kind, last.key)
        if len(rows) < SCAN_SIZE:
            break


async def search_chart_notes(
    session: AsyncSession, *, bot_id: int, user_id: int, query: str, state: str,
    kind: Literal["all", "house", "aspect"], after: ChartNotePosition | None,
) -> dict:
    """Ищет в обоих видах заметок и отдаёт до 12 фрагментов за запрос."""
    items = []
    async for note in iter_chart_notes(session, bot_id=bot_id, user_id=user_id, query=query,
                                       state=state, kind=kind, after=after):
        if len(items) == PAGE_SIZE:
            return {"items": items, "next": {part: items[-1][part] for part in ("report_id", "kind", "key")}}
        items.append({**note, "initial": _excerpt(note["initial"]), "follow_up": _excerpt(note["follow_up"])})
    return {"items": items, "next": None}
