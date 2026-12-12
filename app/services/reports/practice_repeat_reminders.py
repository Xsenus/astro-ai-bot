"""Напоминает о конкретном повторе недели при сохранённом согласии."""

from datetime import date, datetime
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.order import Order
from app.models.report import Report
from app.models.report_practice import ReportCheckinReminder, ReportPracticeProgress
from app.services.reports.interactive_practice import issued_practice, pending_practice_repeat, practice_repeat_key
from app.services.reports.practice_links import practice_review_callback
from app.services.reports.report_review_reminders import ReportReviewReminders

REPEAT_REMINDER_ACTION = "rnotify:"
REPEAT_REMINDER_KEY = r"r[0-9a-f]{15}"


def repeat_reminder_key(entry: dict) -> str:
    """Возвращает постоянный ключ повтора, помещающийся в строку согласия."""
    return "r" + practice_repeat_key(entry)[:15]


def _valid_key(report: Report, key: str) -> bool:
    """Выделяет согласия на повтор платного плана в общей таблице."""
    return report.product_code != "free_mini_report" and re.fullmatch(REPEAT_REMINDER_KEY, key) is not None


def _open_repeat_callback(report: Report, key: str) -> str:
    """Направляет кнопку сообщения к конкретному повтору."""
    return f"{practice_review_callback(report.id)}:saved:{key}"


async def _current_revision(session: AsyncSession, report: Report, key: str, day: date) -> str | None:
    """Читает дату и редакцию под той же блокировкой, что редактирование плана."""
    locked = await session.scalar(select(Report).where(Report.id == report.id).with_for_update(key_share=True)
                                  .execution_options(populate_existing=True))
    if locked is None:
        return None
    order = await session.get(Order, locked.order_id)
    progress = await session.get(ReportPracticeProgress, locked.id, populate_existing=True)
    if order and progress and (plan := await issued_practice(session, locked, order, progress)):
        active = pending_practice_repeat(plan, progress)
        if active and repeat_reminder_key(active) == key and active["day"] == day.isoformat():
            return active["revision"]
    return None


repeat_reminders = ReportReviewReminders(
    model=ReportCheckinReminder, note_model=None, key_column=ReportCheckinReminder.exercise_key,
    kind="checkin", valid_key=_valid_key, require_initial=False, button="К сверке повтора",
    text="На сегодня запланирован повтор упражнения, {day:%d.%m.%Y}. Открой сверку и запиши результат.",
    checkin_revision=_current_revision, checkin_callback=_open_repeat_callback,
    queue_key_prefix="r", requires_saved_text=False,
)


async def repeat_reminder_view(session: AsyncSession, report: Report, active: dict) -> dict | None:
    """Показывает согласие рядом с текущей датой повтора в купленном плане."""
    order = await session.get(Order, report.order_id)
    if order is None or order.web_payment_method is not None:
        return None
    return await repeat_reminders.view_one(
        session, report, order, repeat_reminder_key(active), date.fromisoformat(active["day"]), active["revision"],
    )


async def set_repeat_reminder(
    session: AsyncSession, report: Report, active: dict, revision: str, enabled: bool,
) -> dict:
    """Включает напоминание только для актуального повтора Telegram-покупки."""
    order = await session.get(Order, report.order_id)
    if order is None or order.web_payment_method is not None:
        raise ValueError("Напоминание доступно для заказа через Telegram.")
    return await repeat_reminders.set(
        session, report, order, repeat_reminder_key(active), date.fromisoformat(active["day"]), enabled,
        expected_revision=revision,
    )


async def deliver_practice_repeat_reminders(
    sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None,
) -> int:
    """Доставляет одно добровольное напоминание на сохранённую дату повтора."""
    return await repeat_reminders.deliver(sessions, now=now)
