"""Планирует добровольные напоминания в личном чате Telegram."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models.report import Report
from app.models.report_practice import PracticeReminderDelivery, ReportPracticeProgress
from app.services.astro.personal_month_reminders import deliver_personal_month_reminders
from app.services.reports.aspect_reminders import deliver_aspect_reminders
from app.services.reports.finance_followup_reminders import deliver_finance_followup_reminders
from app.services.reports.pair_checkin_reminders import deliver_pair_checkin_reminders
from app.services.reports.practice_repeat_reminders import deliver_practice_repeat_reminders
from app.services.reports.house_reminders import deliver_house_reminders
from app.services.reports.interactive_practice import interactive_practice, pending_finance_repeat_week
from app.services.reports.mini_practice import (
    MINI_REVIEW_OFFSET,
    MINI_REVIEW_UNTIL_HOUR,
    mini_practice_callback,
    mini_practice_finished,
    mini_practice_plan,
)
from app.services.reports.month_reminders import deliver_month_reminders
from app.services.reports.year_followup_reminders import deliver_year_followup_reminders
from app.services.reports.practice_links import practice_exercise_callback, practice_report_callback
from app.services.reports.reminder_recipient import REVIEW_HOUR, report_reminder_recipient
from app.services.reports.solar_reminders import deliver_solar_reminders
from app.services.reports.trial_reminders import deliver_trial_reminders
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)
REVIEW_OFFSETS = (6, 13, 20, 27)


@dataclass(frozen=True, slots=True)
class DueReminder:
    """Идентифицирует владельца и одну сверку в её местный день."""

    report_id: int
    bot_id: int
    telegram_id: int
    week: int
    day: date
    mini: bool = False
    # Выбор формы не меняет отметку доставки для этой недели.
    exercise: str | None = field(default=None, compare=False)


def due_practice_week(
    start: date | None, zone: str | None, completed: int, now: datetime, *, mini: bool = False,
) -> tuple[int, date] | None:
    """Выбирает невыполненную неделю только в её день после девяти утра."""
    if not start or not zone:
        return None
    try:
        local = now.astimezone(ZoneInfo(zone))
    except (ValueError, ZoneInfoNotFoundError):
        return None
    elapsed = (local.date() - start).days
    if local.hour < REVIEW_HOUR or elapsed not in REVIEW_OFFSETS:
        return None
    if mini and (elapsed != MINI_REVIEW_OFFSET.days or local.hour >= MINI_REVIEW_UNTIL_HOUR):
        return None
    week = REVIEW_OFFSETS.index(elapsed) + 1
    if completed & (1 << (week - 1)):
        return None
    return week, local.date()


async def _current_target(session: AsyncSession, report_id: int, moment: datetime) -> DueReminder | None:
    """Перепроверяет заказ, согласие и план под блокировкой отчёта."""
    recipient = await report_reminder_recipient(session, report_id, include_mini=True)
    if recipient is None:
        return None
    progress = await session.get(ReportPracticeProgress, report_id)
    if progress is None:
        return None
    mini = recipient.report.product_code == "free_mini_report"
    due = due_practice_week(progress.starts_on, progress.reminder_timezone, progress.completed_mask, moment, mini=mini)
    if due is None:
        return None
    if mini:
        plan = mini_practice_plan(recipient.report, progress)
        if mini_practice_finished(plan, progress):
            return None
    else:
        plan = interactive_practice(recipient.report, progress, paired=recipient.partner_profile_id is not None)
    if plan is None or plan.key != progress.plan_key:
        return None
    repeat = not mini and due[0] == pending_finance_repeat_week(plan, progress)
    return DueReminder(report_id, recipient.report.bot_id, recipient.telegram_id, *due,
                       mini=mini, exercise=f"fin{due[0]}" if repeat else None)


async def _claim(
    sessions: async_sessionmaker[AsyncSession], report_id: int, moment: datetime,
) -> DueReminder | None:
    """Сохраняет отметку прежде, чем станет возможен вызов Telegram."""
    try:
        async with sessions.begin() as session:
            target = await _current_target(session, report_id, moment)
            if target is None:
                return None
            if await session.get(PracticeReminderDelivery, (target.report_id, target.week, target.day)) is not None:
                return None
            session.add(PracticeReminderDelivery(report_id=target.report_id, week=target.week, review_on=target.day))
    except IntegrityError:
        return None
    return target


def _plan_button(target: DueReminder) -> InlineKeyboardMarkup:
    """Открывает нужную неделю прямо из личного напоминания."""
    if target.mini:
        label = "Открыть итог пробы"
        action = mini_practice_callback(target.report_id, target.day - MINI_REVIEW_OFFSET)
    elif target.exercise:
        label = "Открыть повторный замер"
        action = practice_exercise_callback(target.report_id, target.exercise)
    else:
        label, action = f"Открыть неделю {target.week}", practice_report_callback(target.report_id, target.week)
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=label, callback_data=action),
    ]])


async def deliver_practice_reminders(
    sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None,
) -> int:
    """Обрабатывает сверки, которые пришлись на местный сегодняшний день."""
    if not settings.practice_reminders_enabled or not settings.telegram_delivery_enabled:
        return 0
    moment = now or datetime.now(UTC)
    utc_day = moment.astimezone(UTC).date()
    local_days = {utc_day + timedelta(days=delta) for delta in (-1, 0, 1)}
    possible_starts = {day - timedelta(days=offset) for day in local_days for offset in REVIEW_OFFSETS}
    async with sessions() as session:
        candidates = (await session.execute(select(
            ReportPracticeProgress.report_id, ReportPracticeProgress.starts_on,
            ReportPracticeProgress.reminder_timezone, ReportPracticeProgress.completed_mask,
            PracticeReminderDelivery.week, PracticeReminderDelivery.review_on, Report.product_code,
        ).join(Report, Report.id == ReportPracticeProgress.report_id).outerjoin(PracticeReminderDelivery, and_(
            PracticeReminderDelivery.report_id == ReportPracticeProgress.report_id,
            PracticeReminderDelivery.review_on.in_(local_days),
        )).where(
            ReportPracticeProgress.reminder_timezone.is_not(None),
            ReportPracticeProgress.starts_on.in_(possible_starts),
        ))).all()
    pending = set()
    already_claimed = set()
    for report_id, start, zone, completed, week, day, code in candidates:
        if due := due_practice_week(start, zone, completed, moment, mini=code == "free_mini_report"):
            pending.add((report_id, *due))
        if week is not None:
            already_claimed.add((report_id, week, day))
    sent = 0
    for report_id, _, _ in sorted(pending - already_claimed):
        try:
            target = await _claim(sessions, report_id, now or datetime.now(UTC))
            if target is None:
                continue
            async with sessions.begin() as session:
                current = await _current_target(session, report_id, now or datetime.now(UTC))
                if current is None or current != target:
                    continue
                if current.exercise:
                    message = "Сегодня повторный замер. Открой рабочий лист и проверь те же показатели, что в первый раз."
                elif current.mini:
                    message = "Сегодня итог пробной недели. Сравни два подхода и запиши, какой способ стоит повторить."
                else:
                    message = f"Сегодня сверка недели {current.week}. Запиши, что получилось за неделю."
                result = await asyncio.wait_for(TelegramDeliveryService(session).send_message(
                    bot_id=current.bot_id, telegram_id=current.telegram_id,
                    text=message, reply_markup=_plan_button(current),
                ), timeout=10)
                sent += int(result.ok)
        except Exception as exc:  # noqa: BLE001 - обработка остальных сверок продолжается
            logger.warning("Practice reminder failed for report %s (%s)", report_id, type(exc).__name__)
    return sent


async def run_practice_reminders(sessions: async_sessionmaker[AsyncSession], stop: asyncio.Event | None = None) -> None:
    """Проверяет наступившие даты раз в минуту до остановки приложения."""
    from app.rolling import pause

    while stop is None or not stop.is_set():
        for deliver in (deliver_practice_reminders, deliver_solar_reminders, deliver_month_reminders,
                        deliver_personal_month_reminders, deliver_house_reminders, deliver_trial_reminders,
                        deliver_aspect_reminders, deliver_finance_followup_reminders,
                        deliver_practice_repeat_reminders, deliver_pair_checkin_reminders,
                        deliver_year_followup_reminders):
            try:
                await deliver(sessions)
            except Exception as exc:  # noqa: BLE001 - следующий обход восстановит доступ
                logger.warning("Reminder scan %s failed (%s)", deliver.__name__, type(exc).__name__)
        await pause(60, stop)
