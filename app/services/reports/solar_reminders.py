"""Доставляет добровольные напоминания к незаполненным сверкам соляра."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models.order import Order
from app.models.report import Report
from app.models.solar_journal import SolarJournalNote, SolarReminder
from app.services.reports.practice_links import solar_journal_callback
from app.services.reports.reminder_recipient import REVIEW_HOUR, report_reminder_recipient
from app.services.reports.solar_review import get_solar_months
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)
REVIEW_END_HOUR = 21


@dataclass(frozen=True, slots=True)
class DueSolarReminder:
    """Описывает конкретную дату, период и владельца напоминания."""

    bot_id: int
    report_id: int
    telegram_id: int
    period: int
    timezone: str
    day: date


def solar_reminders_available() -> bool:
    """Проверяет, включены ли напоминания и доставка в Telegram."""
    return settings.practice_reminders_enabled and settings.telegram_delivery_enabled


async def paid_solar_reminder_order(session: AsyncSession, bot_id: int, report_id: int) -> bool:
    """Разрешает подписку для завершённой покупки через Telegram."""
    order_id = await session.scalar(select(Order.id).join(Report, Report.order_id == Order.id).where(
        Report.id == report_id, Report.bot_id == bot_id, Order.bot_id == bot_id, Order.status == "completed",
        Order.user_id == Report.user_id, Order.amount > 0, Order.web_payment_method.is_(None),
    ))
    return order_id is not None


async def set_solar_reminder(
    session: AsyncSession, report_id: int, planner: dict, zone: str | None,
) -> None:
    """Меняет согласие, сохраняя прежние попытки отправки."""
    preference = await session.get(SolarReminder, report_id)
    if zone is None:
        if preference:
            preference.timezone = None
        return
    try:
        local = datetime.now(ZoneInfo(zone))
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValueError("Не удалось определить часовой пояс устройства.") from exc
    days = [date.fromisoformat(period["review_date"]) for period in planner["periods"]]
    first, last = min(days), max(days)
    if local.date() > last or (local.date() == last and local.hour >= REVIEW_END_HOUR):
        raise ValueError("Даты сверок для этого отчёта уже прошли.")
    if preference is None:
        preference = SolarReminder(report_id=report_id, attempted_mask=0)
        session.add(preference)
    preference.timezone = zone
    preference.starts_on = first
    preference.ends_on = last


def _due_period(periods: list[dict] | None, zone: str, moment: datetime) -> tuple[int, date] | None:
    """Ищет сверку на местную календарную дату после девяти утра."""
    try:
        local = moment.astimezone(ZoneInfo(zone))
    except (ValueError, ZoneInfoNotFoundError):
        return None
    if not REVIEW_HOUR <= local.hour < REVIEW_END_HOUR:
        return None
    day = local.date()
    for item in periods or ():
        if item["review_date"] == day.isoformat():
            return item["number"], day
    return None


async def _target(
    session: AsyncSession, report_id: int, moment: datetime, *, claimed: bool = False,
) -> DueSolarReminder | None:
    """Перепроверяет согласие, период и наличие записи под блокировками."""
    recipient = await report_reminder_recipient(session, report_id)
    if not recipient or recipient.web_order or not (planner := get_solar_months(recipient.report)):
        return None
    preference = await session.get(SolarReminder, report_id)
    if preference is None or not preference.timezone:
        return None
    due = _due_period(planner["periods"], preference.timezone, moment)
    if due is None:
        return None
    period, day = due
    if bool(preference.attempted_mask & (1 << (period - 1))) != claimed:
        return None
    if await session.scalar(select(SolarJournalNote.has_observation).where(
        SolarJournalNote.report_id == report_id, SolarJournalNote.period == period,
    )):
        return None
    return DueSolarReminder(recipient.report.bot_id, report_id, recipient.telegram_id, period, preference.timezone, day)


async def _claim(
    sessions: async_sessionmaker[AsyncSession], report_id: int, moment: datetime,
) -> DueSolarReminder | None:
    """Отмечает попытку в БД перед вызовом Telegram."""
    async with sessions.begin() as session:
        target = await _target(session, report_id, moment)
        if target is None:
            return None
        bit = 1 << (target.period - 1)
        result = await session.execute(update(SolarReminder).where(
            SolarReminder.report_id == report_id, SolarReminder.timezone == target.timezone,
            SolarReminder.attempted_mask.bitwise_and(bit) == 0,
        ).values(attempted_mask=SolarReminder.attempted_mask.bitwise_or(bit)))
        return target if result.rowcount == 1 else None


async def deliver_solar_reminders(
    sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None,
) -> int:
    """Отправляет уведомления для актуальных дат по часовому поясу владельца."""
    if not solar_reminders_available():
        return 0
    moment = now or datetime.now(UTC)
    day = moment.astimezone(UTC).date()
    async with sessions() as session:
        candidates = (await session.execute(select(
            SolarReminder.report_id, SolarReminder.timezone, SolarReminder.attempted_mask,
            Report.chart_data["solar_months"]["periods"],
        ).join(Report, Report.id == SolarReminder.report_id).where(
            SolarReminder.timezone.is_not(None),
            SolarReminder.starts_on <= day + timedelta(days=1),
            SolarReminder.ends_on >= day - timedelta(days=1),
            Report.status == "ready", Report.pdf_file_path != "",
        ).order_by(SolarReminder.report_id))).all()
    sent = 0
    for report_id, zone, mask, periods in candidates:
        due = _due_period(periods, zone, moment)
        if due is None or mask & (1 << (due[0] - 1)):
            continue
        try:
            target = await _claim(sessions, report_id, now or datetime.now(UTC))
            if target is None:
                continue
            async with sessions.begin() as session:
                if await _target(session, report_id, now or datetime.now(UTC), claimed=True) != target:
                    continue
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Открыть сверку", callback_data=solar_journal_callback(target.report_id, target.period)),
                ]])
                result = await asyncio.wait_for(TelegramDeliveryService(session).send_message(
                    bot_id=target.bot_id, telegram_id=target.telegram_id,
                    text=f"Сегодня в годовом дневнике сверка за период {target.period}. Открой вопрос и запиши наблюдение.",
                    reply_markup=keyboard,
                ), timeout=10)
                sent += int(result.ok)
        except Exception as exc:  # noqa: BLE001 - ошибка доставки не останавливает остальные напоминания
            logger.warning("Solar reminder failed for report %s (%s)", report_id, type(exc).__name__)
    return sent
