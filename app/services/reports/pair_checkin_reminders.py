"""Напоминает покупателю о сохранённой сверке договорённости."""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.order import Order
from app.models.report import Report
from app.models.report_practice import ReportCheckinReminder, ReportPracticeProgress
from app.services.reports.catalog import PAIR_PRODUCT
from app.services.reports.interactive_practice import InteractivePractice, current_practice_entries, interactive_practice
from app.services.reports.practice_exercises import PAIR_AGREEMENT, pair_checkin_view, pending_pair_checkin
from app.services.reports.report_review_reminders import ReportReviewReminders

PAIR_REMINDER_ACTION = "pairnotify:"


def _source(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> tuple[date, str] | None:
    """Читает срок и редакцию именно той договорённости, которая ещё открыта."""
    entries = current_practice_entries(plan, progress)
    checkin = pair_checkin_view(plan.pair_conversation, entries)
    if (pending := pending_pair_checkin(plan, entries, checkin)) and pending["revision"]:
        return date.fromisoformat(pending["day"]), pending["revision"]
    return None


def _valid_exercise(report: Report, key: str) -> bool:
    """Ограничивает очередь сверками оплаченного отчёта об отношениях."""
    return key == PAIR_AGREEMENT and report.product_code == PAIR_PRODUCT


async def _current_revision(session: AsyncSession, report: Report, key: str, day: date) -> str | None:
    """Перечитывает срок и итог под той же блокировкой, что редактор недели."""
    if not _valid_exercise(report, key):
        return None
    locked = await session.scalar(select(Report).where(Report.id == report.id).with_for_update(key_share=True)
                                  .execution_options(populate_existing=True))
    if locked is None:
        return None
    order = await session.get(Order, locked.order_id, populate_existing=True)
    if not order or order.partner_profile_id is None or order.status not in {"paid", "completed"}:
        return None
    progress = await session.get(ReportPracticeProgress, report.id, populate_existing=True)
    plan = interactive_practice(locked, progress, paired=True)
    if plan and (source := _source(plan, progress)) and source[0] == day:
        return source[1]
    return None


pair_reminders = ReportReviewReminders(
    model=ReportCheckinReminder, note_model=None, key_column=ReportCheckinReminder.exercise_key,
    kind="checkin", valid_key=_valid_exercise, require_initial=False, button="К сверке договорённости",
    text="Сегодня сверка в личном плане, {day:%d.%m.%Y}. Открой упражнение и запиши, что получилось.",
    checkin_revision=_current_revision, queue_key_prefix=PAIR_AGREEMENT, requires_saved_text=False,
)


async def pair_checkin_reminder_view(
    session: AsyncSession, report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
) -> dict | None:
    """Показывает согласие только покупателю, у которого бот может напомнить."""
    if (source := _source(plan, progress)) is None:
        return None
    order = await session.get(Order, report.order_id)
    if not order or order.web_payment_method is not None or not order.partner_profile_id:
        return None
    day, revision = source
    return {**await pair_reminders.view_one(session, report, order, PAIR_AGREEMENT, day, revision), "revision": revision}


async def set_pair_checkin_reminder(
    session: AsyncSession, report: Report, day: date, revision: str, enabled: bool,
) -> dict:
    """Включает напоминание о текущем общем шаге или отзывает согласие."""
    order = await session.get(Order, report.order_id)
    if not order or order.web_payment_method is not None:
        raise ValueError("Напоминание доступно для заказа через Telegram.")
    return await pair_reminders.set(session, report, order, PAIR_AGREEMENT, day, enabled, expected_revision=revision)


async def deliver_pair_checkin_reminders(
    sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None,
) -> int:
    """Доставляет одно напоминание владельцу без ответов и данных второй анкеты."""
    return await pair_reminders.deliver(sessions, now=now)
