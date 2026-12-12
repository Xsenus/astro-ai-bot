"""Доставляет добровольные напоминания о бесплатной сверке в личный чат."""

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.saved_report_trial import SavedReportTrial, SavedTrialReminder
from app.models.user import User
from app.services.astro.numerology import personal_practice_zone
from app.services.reports.practice_links import miniapp_saved_trials_url
from app.services.reports.reminder_recipient import MONTH_REVIEW_END_HOUR, REVIEW_HOUR
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)


def _delivery_enabled() -> bool:
    """Использует те же переключатели, что и рабочий цикл напоминаний."""
    return settings.practice_reminders_enabled and settings.telegram_delivery_enabled


async def _profile_zone(session: AsyncSession, trial: SavedReportTrial, owner: User) -> str | None:
    """Проверяет принадлежность анкеты и возвращает её часовой пояс."""
    profile = (await session.execute(select(BirthProfile.timezone).where(
        BirthProfile.id == trial.profile_id, BirthProfile.user_id == owner.id, BirthProfile.bot_id == owner.bot_id,
    ))).one_or_none()
    return str(personal_practice_zone(profile.timezone)) if profile is not None else None


def _view(day: date, row: SavedTrialReminder | None, zone: str, allowed: bool, now: datetime) -> dict:
    """Описывает согласие, срок и результат доставки для экрана сверки."""
    zone = (row.timezone if row else None) or zone
    local = now.astimezone(personal_practice_zone(zone))
    pending = day > local.date() or (day == local.date() and local.hour < MONTH_REVIEW_END_HOUR)
    pending = pending and not (row and row.attempted_at)
    return {
        "available": pending and allowed, "enabled": bool(pending and row and row.timezone),
        "sent": bool(row and row.sent_at), "attempted": bool(row and row.attempted_at),
        "timezone": zone, "from_hour": REVIEW_HOUR, "until_hour": MONTH_REVIEW_END_HOUR,
    }


def _can_enable(owner: User, trial: SavedReportTrial) -> bool:
    """Проверяет наличие личного чата и прямой ссылки на сверку."""
    return bool(owner.telegram_id and owner.telegram_id > 0 and not owner.is_anonymized and _delivery_enabled()
                and miniapp_saved_trials_url(owner.bot_id, trial_id=trial.id))


async def trial_reminder_view(session: AsyncSession, trial: SavedReportTrial, owner: User | None) -> dict | None:
    """Читает напоминание для одной открытой сверки владельца."""
    if not owner or not trial.review_on or trial.review_text:
        return None
    zone = await _profile_zone(session, trial, owner)
    if zone is None:
        return None
    row = await session.get(SavedTrialReminder, (trial.id, trial.review_on))
    return _view(trial.review_on, row, zone, _can_enable(owner, trial), datetime.now(UTC))


async def set_trial_reminder(
    session: AsyncSession, trial: SavedReportTrial, owner: User, day: date, enabled: bool, *, now: datetime | None = None,
) -> dict:
    """Меняет согласие на дату текущей незавершённой сверки под блокировкой владельца."""
    if trial.review_on != day or trial.review_text:
        raise ValueError("Сверка изменилась. Открой сохранённую пробу заново.")
    zone = await _profile_zone(session, trial, owner)
    if zone is None:
        raise ValueError("Анкета для этой пробы недоступна.")
    row = await session.get(SavedTrialReminder, (trial.id, day))
    moment, allowed = now or datetime.now(UTC), _can_enable(owner, trial)
    if enabled:
        view = _view(day, row, zone, allowed, moment)
        if not view["available"]:
            raise ValueError("Напоминание для этой даты сейчас недоступно. Открой пробу заново.")
        if row is None:
            row = SavedTrialReminder(trial_id=trial.id, review_on=day)
            session.add(row)
        row.timezone = view["timezone"]
    elif row:
        row.timezone = None
    return _view(day, row, zone, allowed, moment)


async def cancel_trial_reminder(session: AsyncSession, trial: SavedReportTrial) -> None:
    """Отзывает согласие для прежней даты, сохраняя отметку о возможной отправке."""
    if trial.review_on is not None:
        row = await session.get(SavedTrialReminder, (trial.id, trial.review_on))
        if row:
            row.timezone = None


def _in_window(zone: str, day: date, moment: datetime) -> bool:
    """Проверяет календарный день и часы доставки в сохранённой зоне."""
    local = moment.astimezone(personal_practice_zone(zone))
    return local.date() == day and REVIEW_HOUR <= local.hour < MONTH_REVIEW_END_HOUR


async def _target(
    session: AsyncSession, trial_id: int, day: date, moment: datetime, *, claimed: bool,
) -> tuple[User, SavedTrialReminder, str] | None:
    """Перечитывает сверку после блокировки владельца, как это делают её редакторы."""
    owner_id = await session.scalar(select(SavedReportTrial.user_id).where(SavedReportTrial.id == trial_id))
    if owner_id is None:
        return None
    owner = await session.get(User, owner_id, with_for_update=True, populate_existing=True)
    if not owner or owner.is_anonymized or not owner.telegram_id or owner.telegram_id <= 0:
        return None
    trial = await session.get(SavedReportTrial, trial_id, with_for_update=True)
    if not trial or trial.user_id != owner.id or trial.review_on != day or trial.review_text:
        return None
    row = await session.get(SavedTrialReminder, (trial_id, day))
    if (not row or not row.timezone or row.sent_at or (row.attempted_at is not None) != claimed
            or not _in_window(row.timezone, day, moment)):
        return None
    url = miniapp_saved_trials_url(owner.bot_id, trial_id=trial_id)
    active = await session.scalar(select(Bot.id).where(Bot.id == owner.bot_id, Bot.status == "active"))
    return (owner, row, url) if url and active is not None else None


async def _claim(sessions: async_sessionmaker[AsyncSession], trial_id: int, day: date, moment: datetime) -> bool:
    """Фиксирует попытку до сети, чтобы неопределённый ответ Telegram не привёл к дублю."""
    async with sessions.begin() as session:
        if await _target(session, trial_id, day, moment, claimed=False) is None:
            return False
        result = await session.execute(update(SavedTrialReminder).where(
            SavedTrialReminder.trial_id == trial_id, SavedTrialReminder.review_on == day,
            SavedTrialReminder.timezone.is_not(None), SavedTrialReminder.attempted_at.is_(None),
        ).values(attempted_at=moment))
        return result.rowcount == 1


async def deliver_trial_reminders(sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None) -> int:
    """Отправляет одно сообщение владельцу в день открытой сверки с согласием."""
    if not _delivery_enabled():
        return 0
    moment = now or datetime.now(UTC)
    utc_day = moment.astimezone(UTC).date()
    async with sessions() as session:
        queue = (await session.execute(select(SavedTrialReminder.trial_id, SavedTrialReminder.review_on,
            SavedTrialReminder.timezone).where(
            SavedTrialReminder.review_on.between(utc_day - timedelta(days=1), utc_day + timedelta(days=1)),
            SavedTrialReminder.timezone.is_not(None), SavedTrialReminder.attempted_at.is_(None),
        ).order_by(SavedTrialReminder.review_on, SavedTrialReminder.trial_id))).all()
    sent = 0
    for trial_id, day, zone in queue:
        check_at = now or datetime.now(UTC)
        if not _in_window(zone, day, check_at):
            continue
        try:
            if not await _claim(sessions, trial_id, day, check_at):
                continue
            async with sessions.begin() as session:
                target = await _target(session, trial_id, day, now or datetime.now(UTC), claimed=True)
                if target is None:
                    continue
                owner, row, url = target
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Открыть сверку", web_app=WebAppInfo(url=url)),
                ]])
                delivery = await asyncio.wait_for(TelegramDeliveryService(session).send_message(
                    bot_id=owner.bot_id, telegram_id=owner.telegram_id,
                    text="Сегодня сверка сохранённой пробы. Открой упражнение, чтобы сравнить результат.",
                    reply_markup=keyboard,
                ), timeout=10)
                if delivery.ok:
                    row.sent_at = now or datetime.now(UTC)
            sent += int(delivery.ok)
        except Exception as exc:
            logger.warning("Trial reminder failed for trial %s (%s)", trial_id, type(exc).__name__)
    return sent
