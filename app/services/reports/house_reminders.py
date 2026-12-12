"""Планирует одно добровольное напоминание о повторном наблюдении."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.report import Report
from app.models.report_house_note import ReportHouseNote, ReportHouseReminder
from app.services.reports.chart_figure import chart_review
from app.services.reports.house_notes import house_reading_key
from app.services.reports.report_review_reminders import ReportReviewReminders


def _valid_house(report: Report, key: str) -> bool:
    """Сверяет адрес наблюдения с домами в сохранённом расчёте."""
    return any(
        house_reading_key(chart["key"], house["number"]) == key
        for chart in chart_review(report.chart_data, include_wheel=False) for house in chart["houses"]
    )


_reminders = ReportReviewReminders(
    model=ReportHouseReminder, note_model=ReportHouseNote, key_column=ReportHouseReminder.house_key,
    kind="house", valid_key=_valid_house, require_initial=True, button="Открыть наблюдение",
    text="Сегодня повторная сверка, {day:%d.%m.%Y}. Сравни первое наблюдение с похожей ситуацией.",
)
house_reminder_views = _reminders.views
set_house_reminder = _reminders.set
_claim = _reminders.claim


async def deliver_house_reminders(sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None) -> int:
    """Проверяет и отправляет добровольные напоминания о сверках по домам."""
    return await _reminders.deliver(sessions, now=now, claim=_claim)
