"""Напоминает владельцу о сохранённой финансовой сверке."""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.order import Order
from app.models.report import Report
from app.models.report_practice import ReportCheckinReminder, ReportPracticeProgress
from app.services.reports.interactive_practice import InteractivePractice, current_practice_entries, interactive_practice
from app.services.reports.practice_exercises import finance_followup_checkin
from app.services.reports.report_review_reminders import ReportReviewReminders

FINANCE_CHECKIN = "fincheck"
FINANCE_REMINDER_ACTION = "finnotify:"


def _source(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> tuple[date, str] | None:
    """Читает дату и редакцию недели только для открытого собственного шага."""
    entries = current_practice_entries(plan, progress)
    checkin = finance_followup_checkin(plan.finance_worksheet, entries)
    if checkin and (revision := entries[checkin["week"]].get("revision")):
        return date.fromisoformat(checkin["day"]), revision
    return None


def _valid_exercise(report: Report, key: str) -> bool:
    """Разрешает напоминания только о финансовом упражнении."""
    return key == FINANCE_CHECKIN and report.product_code in {"finance_report", "vip_all_reports"}


async def _current_revision(session: AsyncSession, report: Report, key: str, day: date) -> str | None:
    """Блокирует отчёт как редактор недели и заново читает сохранённую сверку."""
    if not _valid_exercise(report, key):
        return None
    locked = await session.scalar(select(Report).where(Report.id == report.id).with_for_update(key_share=True)
                                  .execution_options(populate_existing=True))
    if locked is None:
        return None
    progress = await session.get(ReportPracticeProgress, report.id, populate_existing=True)
    plan = interactive_practice(locked, progress, paired=False)
    if plan and (source := _source(plan, progress)) and source[0] == day:
        return source[1]
    return None


finance_reminders = ReportReviewReminders(
    model=ReportCheckinReminder, note_model=None, key_column=ReportCheckinReminder.exercise_key,
    kind="checkin", valid_key=_valid_exercise, require_initial=False, button="К финансовой сверке",
    text="Сегодня финансовая сверка, {day:%d.%m.%Y}. Открой свой шаг и запиши, что получилось.",
    checkin_revision=_current_revision, queue_key_prefix=FINANCE_CHECKIN,
)


async def finance_followup_reminder_view(
    session: AsyncSession, report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
) -> dict | None:
    """Показывает согласие рядом с актуальной сохранённой сверкой."""
    if (source := _source(plan, progress)) is None:
        return None
    order = await session.get(Order, report.order_id)
    if order is None or order.web_payment_method is not None:
        return None
    day, revision = source
    return {**await finance_reminders.view_one(session, report, order, FINANCE_CHECKIN, day, revision),
            "revision": revision}


async def set_finance_followup_reminder(
    session: AsyncSession, report: Report, day: date, revision: str, enabled: bool,
) -> dict:
    """Меняет согласие только для актуальной версии открытой сверки."""
    order = await session.get(Order, report.order_id)
    if order is None or order.web_payment_method is not None:
        raise ValueError("Напоминание доступно для заказа через Telegram.")
    return await finance_reminders.set(
        session, report, order, FINANCE_CHECKIN, day, enabled, expected_revision=revision,
    )


async def deliver_finance_followup_reminders(
    sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None,
) -> int:
    """Доставляет добровольные напоминания о дате собственного финансового шага."""
    return await finance_reminders.deliver(sessions, now=now)
