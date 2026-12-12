"""Доставляет добровольные напоминания о незаполненных месяцах отчёта."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models.order import Order
from app.models.report import Report
from app.models.report_month_note import ReportMonthNote
from app.models.report_month_reminder import ReportMonthReminder
from app.services.reports.month_journal import (
    custom_month_review_dates, month_journal_purchase, report_month_end, report_month_snapshot, report_month_zone, report_months,
)
from app.services.reports.practice_links import REPORT_MONTH_ACTION, month_report_callback
from app.services.reports.reminder_recipient import MONTH_REVIEW_END_HOUR, REVIEW_HOUR, report_reminder_recipient
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DueMonthReminder:
    """Связывает дату сверки с упражнением и подтверждённым получателем."""

    bot_id: int
    telegram_id: int
    period: str
    label: str
    day: date
    timezone: str


def _delivery_enabled() -> bool:
    """Использует общий переключатель уведомлений и настройки доставщика Telegram."""
    return settings.practice_reminders_enabled and settings.telegram_delivery_enabled


def _report_zone(report: Report) -> tzinfo:
    """Возвращает часовой пояс, в котором опубликованы месяцы отчёта."""
    numbers, _, _ = report_month_snapshot(report)
    return report_month_zone(numbers)


async def month_reminder_payload(
    session: AsyncSession, report: Report, months: list[dict], *, now: datetime | None = None,
) -> dict:
    """Показывает согласие и возможность включения для оплаченного заказа из Telegram."""
    preference = await session.get(ReportMonthReminder, report.id)
    zone = _report_zone(report)
    local = (now or datetime.now(UTC)).astimezone(zone)
    latest = preference.last_attempted_on if preference else None
    today = local.date()
    chosen = await custom_month_review_dates(session, report.id)
    days = (chosen.get(month["period"]) or report_month_end(month["period"]) for month in months)
    upcoming = any(
        (day > today or (day == today and local.hour < MONTH_REVIEW_END_HOUR))
        and (latest is None or latest < day.replace(day=1))
        for day in days
    )
    allowed = _delivery_enabled() and upcoming and await session.scalar(select(Order.id).where(
        Order.id == report.order_id, Order.bot_id == report.bot_id, Order.user_id == report.user_id,
        month_journal_purchase(), Order.web_payment_method.is_(None),
    )) is not None
    return {"enabled": bool(preference and preference.timezone), "available": allowed, "timezone": str(zone),
            "from_hour": REVIEW_HOUR, "until_hour": MONTH_REVIEW_END_HOUR}


async def set_month_reminder(
    session: AsyncSession, report: Report, months: list[dict], enabled: bool, *, now: datetime | None = None,
) -> None:
    """Сохраняет согласие под блокировкой отчёта, оставляя отметку уже отправленного дня."""
    preference = await session.get(ReportMonthReminder, report.id)
    if not enabled:
        if preference:
            preference.timezone = None
        return
    view = await month_reminder_payload(session, report, months, now=now)
    if not view["available"]:
        raise ValueError("Напоминания для этого отчёта сейчас недоступны.")
    days = [report_month_end(month["period"]) for month in months]
    if preference is None:
        preference = ReportMonthReminder(report_id=report.id)
        session.add(preference)
    preference.timezone = view["timezone"]
    preference.starts_on = min(days)
    preference.ends_on = max(days)


def _due_day(zone: str, moment: datetime) -> date | None:
    """Возвращает местный день в дневном окне отправки."""
    try:
        local = moment.astimezone(ZoneInfo(zone))
    except (ValueError, ZoneInfoNotFoundError):
        return None
    return local.date() if REVIEW_HOUR <= local.hour < MONTH_REVIEW_END_HOUR else None


async def _target(
    session: AsyncSession, report_id: int, moment: datetime, *, claimed: bool = False,
) -> DueMonthReminder | None:
    """До отправки проверяет владельца, оплату, согласие и отсутствие записи."""
    recipient = await report_reminder_recipient(session, report_id, for_month_journal=True)
    if recipient is None or recipient.web_order:
        return None
    preference = await session.get(ReportMonthReminder, report_id)
    if preference is None or not preference.timezone:
        return None
    day = _due_day(preference.timezone, moment)
    if day is None:
        return None
    attempted = preference.last_attempted_on
    if (claimed and attempted != day) or (not claimed and attempted is not None and attempted >= day.replace(day=1)):
        return None
    period = day.isoformat()[:7]
    month = next((item for item in report_months(recipient.report) if item["period"] == period), None)
    if month is None:
        return None
    note = await session.get(ReportMonthNote, (report_id, period))
    if note and note.text:
        return None
    planned_day = (note.review_on if note else None) or report_month_end(period)
    if planned_day != day:
        return None
    return DueMonthReminder(recipient.report.bot_id, recipient.telegram_id, period, month["label"], day, preference.timezone)


async def _claim(sessions: async_sessionmaker[AsyncSession], report_id: int, moment: datetime) -> DueMonthReminder | None:
    """Фиксирует одну попытку транзакционно перед обращением к Telegram."""
    async with sessions.begin() as session:
        target = await _target(session, report_id, moment)
        if target is None:
            return None
        result = await session.execute(update(ReportMonthReminder).where(
            ReportMonthReminder.report_id == report_id, ReportMonthReminder.timezone == target.timezone,
            or_(ReportMonthReminder.last_attempted_on.is_(None),
                ReportMonthReminder.last_attempted_on < target.day.replace(day=1)),
        ).values(last_attempted_on=target.day))
        return target if result.rowcount == 1 else None


async def deliver_month_reminders(sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None) -> int:
    """Посылает до одного напоминания на отчёт и местный месяц."""
    if not _delivery_enabled():
        return 0
    moment = now or datetime.now(UTC)
    utc_day = moment.astimezone(UTC).date()
    near = [utc_day + timedelta(days=delta) for delta in (-1, 0, 1)]
    month_ends = [day for day in near if (day + timedelta(days=1)).day == 1]
    custom_due = select(ReportMonthNote.report_id).where(
        ReportMonthNote.report_id == ReportMonthReminder.report_id, ReportMonthNote.review_on.in_(near),
        ReportMonthNote.text == "",
    ).exists()
    day_filters = [custom_due]
    if month_ends:
        day_filters.append(and_(
            ReportMonthReminder.starts_on <= max(month_ends), ReportMonthReminder.ends_on >= min(month_ends),
        ))
    async with sessions() as session:
        candidates = (await session.execute(select(
            ReportMonthReminder.report_id, ReportMonthReminder.timezone, ReportMonthReminder.last_attempted_on,
        ).join(Report, Report.id == ReportMonthReminder.report_id).where(
            ReportMonthReminder.timezone.is_not(None), or_(*day_filters), Report.status.in_(("ready", "pdf_failed")),
        ).order_by(ReportMonthReminder.report_id))).all()
    sent = 0
    for report_id, zone, attempted in candidates:
        due = _due_day(zone, moment)
        if due is None or (attempted is not None and attempted >= due.replace(day=1)):
            continue
        try:
            target = await _claim(sessions, report_id, now or datetime.now(UTC))
            if target is None:
                continue
            async with sessions.begin() as session:
                if await _target(session, report_id, now or datetime.now(UTC), claimed=True) != target:
                    continue
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Открыть упражнение", callback_data=month_report_callback(report_id, target.period)),
                ], [InlineKeyboardButton(text="Отключить напоминания", callback_data=f"{REPORT_MONTH_ACTION}{report_id}:off")]])
                result = await asyncio.wait_for(TelegramDeliveryService(session).send_message(
                    bot_id=target.bot_id, telegram_id=target.telegram_id,
                    text=f"Сегодня сверка за месяц «{target.label}». Открой упражнение и вспомни, что получилось.",
                    reply_markup=keyboard,
                ), timeout=10)
                sent += int(result.ok)
        except Exception as exc:  # noqa: BLE001 - сбой отправки оставляет метку попытки
            logger.warning("Month reminder failed for report %s (%s)", report_id, type(exc).__name__)
    return sent
