"""Сохраняет результаты практик по точным аспектам без замены других наблюдений."""

from datetime import date
from secrets import token_hex

from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.models.order import Order
from app.models.report import Report
from app.models.report_aspect_note import ReportAspectNote, ReportAspectReminder
from app.services.reports.chart_figure import chart_review
from app.services.reports.order_history import can_read_saved_report, latest_payment_status

ASPECT_NOTE_LIMIT = 600
ASPECT_NOTE_CONFLICT = "Запись уже изменилась в другом окне."


class AspectNoteInput(BaseModel):
    """Принимает действие, дату сверки, итог и открытую пользователем версию."""

    initial: str = Field(max_length=ASPECT_NOTE_LIMIT)
    follow_up: str = Field(max_length=ASPECT_NOTE_LIMIT)
    review_on: str | None = Field(default=None, max_length=10)
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


def aspect_practice_keys(charts: list[dict]) -> set[str]:
    """Разрешает запись только для рассчитанных аспектов с упражнением."""
    return {aspect["key"] for chart in charts for aspect in chart["aspects"] if aspect["practice"]}


def aspect_review_summary(report: Report, order: Order, chart: dict, aspect: dict, day: str) -> dict:
    """Показывает назначенную сверку без текста личного упражнения."""
    return {
        "report_id": report.id, "report_title": report.title,
        "profile_id": order.partner_profile_id if chart["key"] == "partner" else order.birth_profile_id,
        "aspect_key": aspect["key"], "chart_title": chart["title"],
        "next_title": f"{aspect['first']} и {aspect['second']} · {aspect['type']}",
        "next_review_on": day,
    }


async def pending_aspect_reviews(
    session: AsyncSession, *, bot_id: int, user_id: int, web: bool = False,
    report_id: int | None = None, order_id: int | None = None, aspect_key: str | None = None,
) -> list[dict]:
    """Подбирает назначенные сверки для покупок, доступных в исходном канале."""
    note = ReportAspectNote
    pending = (note.review_on.is_not(None), note.follow_up == "")
    if aspect_key is not None:
        pending += (note.aspect_key == aspect_key,)
    queued_note = select(note.report_id).where(note.report_id == Report.id, *pending).correlate(Report).exists()
    query = (
        select(Report, Order).join(Order, Report.order_id == Order.id)
        .where(Report.bot_id == bot_id, Report.user_id == user_id, Report.product_code != "free_mini_report",
               Order.bot_id == bot_id, Order.user_id == user_id, Order.amount > 0, queued_note)
        .options(load_only(Report.bot_id, Report.title, Report.chart_data, Report.product_code,
                           Report.status, Report.quality_status, Report.content_text),
                 load_only(Order.status, Order.amount, Order.web_payment_method,
                           Order.birth_profile_id, Order.partner_profile_id))
    )
    if report_id is not None:
        query = query.where(Report.id == report_id)
    if order_id is not None:
        query = query.where(Order.id == order_id)
    if web:
        query = query.where(Order.web_payment_method.is_not(None), Order.status == "completed",
                            Report.status == "ready", Report.pdf_file_path != "", latest_payment_status() == "succeeded")
    else:
        query = query.where(Order.web_payment_method.is_(None), Order.status.in_(("paid", "completed", "pdf_failed")),
                            Report.status.in_(("ready", "pdf_failed")))
    purchases = {
        report.id: (report, order) for report, order in (await session.execute(query)).all()
        if web or can_read_saved_report(order.status, report.status, report.quality_status, bool((report.content_text or "").strip()))
    }
    if not purchases:
        return []
    aspects = {
        report_id: {
            aspect["key"]: (chart, aspect)
            for chart in chart_review(report.chart_data, include_wheel=False, include_aspects=True)
            for aspect in chart["aspects"] if aspect["practice"]
        }
        for report_id, (report, _) in purchases.items()
    }
    scheduled = await session.execute(select(note.report_id, note.aspect_key, note.review_on).where(
        note.report_id.in_(purchases), *pending,
    ).order_by(note.review_on, note.report_id.desc(), note.aspect_key))
    items = []
    for report_id, key, day in scheduled:
        if match := aspects[report_id].get(key):
            report, order = purchases[report_id]
            summary = aspect_review_summary(report, order, *match, day.isoformat())
            items.append({"kind": "aspect", "report": report, "order": order, "aspect_review": summary,
                          "next_title": summary["next_title"], "next_review_on": summary["next_review_on"]})
    return items


def _entry(note: ReportAspectNote | None) -> dict | None:
    """Возвращает только поля личного упражнения, включая версию."""
    if note is None:
        return None
    return {
        "initial": note.initial, "follow_up": note.follow_up,
        "review_on": note.review_on.isoformat() if note.review_on else None,
        "revision": note.revision,
    }


async def read_aspect_notes(session: AsyncSession, report_id: int, allowed: set[str]) -> dict:
    """Выбирает записи владельца, которые ещё соответствуют его сохранённой карте."""
    if not allowed:
        return {}
    notes = await session.scalars(select(ReportAspectNote).where(
        ReportAspectNote.report_id == report_id, ReportAspectNote.aspect_key.in_(allowed),
    ))
    return {note.aspect_key: _entry(note) for note in notes}


async def save_aspect_note(
    session: AsyncSession, report_id: int, key: str, payload: AspectNoteInput,
) -> tuple[bool, dict | None]:
    """Меняет только выбранную запись под блокировкой её заказа."""
    initial, follow_up = payload.initial.strip(), payload.follow_up.strip()
    if "\0" in initial or "\0" in follow_up:
        raise ValueError("В записи есть непечатаемый символ. Введи текст заново.")
    day = None
    if payload.review_on:
        try:
            day = date.fromisoformat(payload.review_on)
        except ValueError as exc:
            raise ValueError("Укажи действительную дату сверки.") from exc
        if day.isoformat() != payload.review_on:
            raise ValueError("Укажи действительную дату сверки.")
    current = await session.get(ReportAspectNote, (report_id, key))
    fields = (initial, follow_up, day)
    if fields == ((current.initial, current.follow_up, current.review_on) if current else ("", "", None)):
        return True, _entry(current)
    if payload.revision != (current.revision if current else None):
        return False, _entry(current)
    if current and current.review_on is not None and (day != current.review_on or follow_up):
        await session.execute(update(ReportAspectReminder).where(
            ReportAspectReminder.report_id == report_id, ReportAspectReminder.aspect_key == key,
            ReportAspectReminder.review_on == current.review_on, ReportAspectReminder.timezone.is_not(None),
        ).values(timezone=None))
    if not any(fields):
        await session.delete(current)
        return True, None
    if current is None:
        current = ReportAspectNote(report_id=report_id, aspect_key=key)
        session.add(current)
    current.initial, current.follow_up, current.review_on = fields
    current.revision = token_hex(16)
    return True, _entry(current)
