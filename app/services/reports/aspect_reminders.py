"""Планирует добровольные напоминания о практике по аспекту."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.report import Report
from app.models.report_aspect_note import ReportAspectNote, ReportAspectReminder
from app.services.reports.aspect_notes import aspect_practice_keys
from app.services.reports.chart_figure import chart_review
from app.services.reports.report_review_reminders import ReportReviewReminders


def _valid_aspect(report: Report, key: str) -> bool:
    """Проверяет, что эта практика ещё есть в сохранённой карте."""
    return key in aspect_practice_keys(chart_review(report.chart_data, include_wheel=False, include_aspects=True))


aspect_reminders = ReportReviewReminders(
    model=ReportAspectReminder, note_model=ReportAspectNote, key_column=ReportAspectReminder.aspect_key,
    kind="aspect", valid_key=_valid_aspect, require_initial=False, button="К сверке аспекта",
    text="Сегодня сверка по аспекту, {day:%d.%m.%Y}. Открой запись, чтобы подвести итог.",
)


async def deliver_aspect_reminders(sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None) -> int:
    """Проверяет и отправляет добровольные напоминания о практике аспекта."""
    return await aspect_reminders.deliver(sessions, now=now)
