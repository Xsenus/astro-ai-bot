"""Управляет добровольными уведомлениями о сверке годового шага."""

import re
from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.order import Order
from app.models.report import Report
from app.models.report_year_followup import ReportYearFollowup
from app.models.report_year_followup_reminder import ReportYearFollowupReminder
from app.services.reports.month_journal import REPORT_MONTH_PATTERN, has_report_year, report_months
from app.services.reports.practice_links import month_report_callback
from app.services.reports.report_review_reminders import ReportReviewReminders


def _valid_period(_report: Report, period: str) -> bool:
    """Проверяет формат месяца перед обращением к сохранённому плану."""
    return re.fullmatch(REPORT_MONTH_PATTERN, period) is not None


def _open_followup(report: Report, period: str) -> str:
    """Открывает сверку в личном чате без зависимости от адреса Mini App."""
    return f"{month_report_callback(report.id, period)}:year_followup"


async def _current_revision(session: AsyncSession, report: Report, period: str, day: date) -> str | None:
    """Перечитывает открытый шаг под блокировкой отчёта, которую держит вызывающая сторона."""
    months = report_months(report, include_details=False)
    if not has_report_year(months) or months[-1]["period"] != period:
        return None
    saved = await session.get(ReportYearFollowup, report.id, populate_existing=True)
    if saved and saved.review_on == day and not saved.result:
        return saved.revision
    return None


year_followup_reminders = ReportReviewReminders(
    model=ReportYearFollowupReminder, note_model=None, key_column=ReportYearFollowupReminder.period,
    kind="checkin", valid_key=_valid_period, require_initial=False, for_month_journal=True,
    button="К сверке шага", text="Сегодня сверка годового шага, {day:%d.%m.%Y}. Открой дневник и запиши, что получилось.",
    checkin_revision=_current_revision, checkin_callback=_open_followup,
)


async def _telegram_order(session: AsyncSession, report: Report) -> Order | None:
    """Ограничивает настройку заказом Telegram с доступным дневником."""
    order = await session.get(Order, report.order_id)
    if (order and order.web_payment_method is None
            and report.status in {"ready", "pdf_failed"}):
        return order
    return None


async def year_followup_reminder_view(session: AsyncSession, report: Report, year: dict | None) -> dict | None:
    """Показывает срок и согласие рядом с открытой сверкой."""
    saved = year.get("followup") if year else None
    if not saved or saved["result"] or (order := await _telegram_order(session, report)) is None:
        return None
    return await year_followup_reminders.view_one(
        session, report, order, year["period"], date.fromisoformat(saved["review_on"]), saved["revision"],
    )


async def set_year_followup_reminder(
    session: AsyncSession, report: Report, period: str, revision: str, enabled: bool,
    *, now: datetime | None = None,
) -> dict:
    """Принимает согласие только для версии сверки, показанной владельцу."""
    order = await _telegram_order(session, report)
    if order is None:
        raise ValueError("Напоминание доступно в заказе через Telegram.")
    saved = await session.get(ReportYearFollowup, report.id, populate_existing=True)
    if saved is None or saved.result or saved.revision != revision:
        raise ValueError("Сверка изменилась. Открой её заново.")
    return await year_followup_reminders.set(
        session, report, order, period, saved.review_on, enabled, expected_revision=revision, now=now,
    )


async def deliver_year_followup_reminders(
    sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None,
) -> int:
    """Доставляет добровольные напоминания в назначенный местный день."""
    return await year_followup_reminders.deliver(sessions, now=now)
