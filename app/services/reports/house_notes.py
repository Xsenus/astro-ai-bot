"""Читает и сохраняет личные наблюдения по домам."""

import hashlib
from collections import defaultdict
from datetime import date
from secrets import token_hex

from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.models.order import Order
from app.models.report import Report
from app.models.report_house_note import ReportHouseNote, ReportHouseReminder
from app.services.reports.chart_figure import chart_review
from app.services.reports.order_history import can_read_saved_report

HOUSE_NOTE_LIMIT = 600


def house_reading_key(chart_key: str, number: int) -> str:
    """Даёт один адрес для закладки, записи и возврата из библиотеки."""
    locator = f"house\0{chart_key}\0{number}"
    return hashlib.sha256(locator.encode()).hexdigest()[:24]


async def pending_house_reviews(
    session: AsyncSession, *, bot_id: int, user_id: int, profile_names: dict[int, str],
) -> list[dict]:
    """Возвращает адреса незавершённых наблюдений без их текста."""
    unfinished = (
        ReportHouseNote.initial != "",
        ReportHouseNote.follow_up == "",
    )
    has_pending = select(ReportHouseNote.report_id).where(ReportHouseNote.report_id == Report.id, *unfinished).exists()
    rows = (await session.execute(
        select(Report, Order.status, Order.id.label("order_id"), Order.birth_profile_id, Order.partner_profile_id)
        .join(Order, and_(Order.id == Report.order_id, Order.bot_id == Report.bot_id, Order.user_id == Report.user_id))
        .where(
            Report.bot_id == bot_id, Report.user_id == user_id, Report.product_code != "free_mini_report",
            Order.status.in_(("paid", "completed", "pdf_failed")), Report.status.in_(("ready", "pdf_failed")), has_pending,
        )
        .options(load_only(Report.title, Report.chart_data, Report.status, Report.quality_status, Report.content_text))
        .order_by(Report.id.desc())
    )).all()
    readable = [row for row in rows if can_read_saved_report(
        row.status, row.Report.status, row.Report.quality_status, bool((row.Report.content_text or "").strip()),
    )]
    if not readable:
        return []
    dates_by_report = defaultdict(dict)
    for report_id, key, review_on in await session.execute(
        select(ReportHouseNote.report_id, ReportHouseNote.house_key, ReportHouseNote.review_on).where(
            ReportHouseNote.report_id.in_(row.Report.id for row in readable), *unfinished,
        )
    ):
        dates_by_report[report_id][key] = review_on
    reviews = []
    for report, _, order_id, primary_id, partner_id in readable:
        for chart in chart_review(report.chart_data, include_wheel=False):
            profile_id = partner_id if chart["key"] == "partner" else primary_id
            for house in chart["houses"]:
                key = house_reading_key(chart["key"], house["number"])
                if key in dates_by_report[report.id]:
                    review_on = dates_by_report[report.id][key]
                    review = {
                        "report_id": report.id, "order_id": order_id, "report_title": report.title,
                        "chart_title": chart["title"],
                        "profile_name": profile_names.get(profile_id), "house_key": key,
                        "house_number": house["number"], "theme": house["theme"],
                    }
                    if review_on:
                        review["review_on"] = review_on.isoformat()
                    reviews.append(review)
    return sorted(reviews, key=lambda item: ("review_on" not in item, item.get("review_on", ""), -item["report_id"]))


def house_note_entry(note: ReportHouseNote | None) -> dict[str, str] | None:
    """Возвращает текст и версию записи для личной читалки."""
    if note is None:
        return None
    entry = {"initial": note.initial, "follow_up": note.follow_up, "revision": note.revision}
    if note.review_on is not None:
        entry["review_on"] = note.review_on.isoformat()
    return entry


async def read_house_notes(session: AsyncSession, report_id: int, keys: list[str]) -> dict:
    """Отдаёт наблюдения только для домов доступных карт."""
    if not keys:
        return {}
    rows = await session.scalars(
        select(ReportHouseNote).where(ReportHouseNote.report_id == report_id, ReportHouseNote.house_key.in_(keys))
    )
    return {row.house_key: house_note_entry(row) for row in rows}


async def save_house_note(
    session: AsyncSession, report_id: int, key: str, initial: str, follow_up: str, revision: str | None,
    *, review_on: date | None, keep_review_on: bool,
) -> tuple[bool, dict[str, str] | None]:
    """Сохраняет под блокировкой заказа и возвращает актуальную запись при конфликте."""
    current = await session.get(ReportHouseNote, (report_id, key))
    current_fields = (current.initial, current.follow_up, current.review_on) if current else ("", "", None)
    if keep_review_on:
        review_on = current_fields[2]
    if not initial:
        review_on = None
    if (initial, follow_up, review_on) == current_fields:
        return True, house_note_entry(current)
    if revision != (current.revision if current else None):
        return False, house_note_entry(current)
    if current and (current.review_on != review_on or follow_up):
        await session.execute(update(ReportHouseReminder).where(
            ReportHouseReminder.report_id == report_id, ReportHouseReminder.house_key == key,
            ReportHouseReminder.timezone.is_not(None),
        ).values(timezone=None))
    if not initial and not follow_up:
        await session.delete(current)
        return True, None
    if current is None:
        current = ReportHouseNote(report_id=report_id, house_key=key)
        session.add(current)
    current.initial, current.follow_up = initial, follow_up
    current.review_on = review_on
    current.revision = token_hex(16)
    return True, house_note_entry(current)
