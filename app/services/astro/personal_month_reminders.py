"""Планирует одну добровольную сверку личного месяца для владельца анкеты."""

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.month_note import MonthNote
from app.models.personal_month_reminder import PersonalMonthReminder
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.services.astro.numerology import personal_practice_zone
from app.services.reports.practice_links import personal_month_callback
from app.services.reports.reminder_recipient import MONTH_REVIEW_END_HOUR, REVIEW_HOUR
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)


def _delivery_enabled() -> bool:
    """Проверяет, включены ли напоминания и отправка в Telegram."""
    return settings.practice_reminders_enabled and settings.telegram_delivery_enabled


async def personal_month_reminder_view(
    session: AsyncSession, profile: BirthProfile, review_on: date, *, now: datetime,
) -> dict:
    """Показывает состояние одной даты сверки по часовому поясу анкеты."""
    row = await session.get(PersonalMonthReminder, (profile.id, review_on))
    zone = personal_practice_zone(profile.timezone)
    local = now.astimezone(zone)
    upcoming = review_on > local.date() or (review_on == local.date() and local.hour < MONTH_REVIEW_END_HOUR)
    pending = upcoming and (row is None or row.attempted_at is None)
    recorded = await session.get(MonthNote, (profile.id, review_on.isoformat()[:7])) is not None
    return {
        "enabled": bool(row and row.enabled and pending),
        "available": _delivery_enabled() and pending and not recorded,
        "sent": bool(row and row.sent_at),
        "recorded": recorded,
        "timezone": str(zone),
        "from_hour": REVIEW_HOUR,
    }


async def set_personal_month_reminder(
    session: AsyncSession, profile: BirthProfile, review_on: date, enabled: bool, *, now: datetime,
) -> None:
    """Меняет согласие под блокировкой анкеты, сохраняя отметку попытки."""
    row = await session.get(PersonalMonthReminder, (profile.id, review_on))
    if not enabled:
        if row is not None:
            row.enabled = False
        return
    view = await personal_month_reminder_view(session, profile, review_on, now=now)
    if view["enabled"]:
        return
    if not _delivery_enabled():
        raise ValueError("Напоминания временно недоступны.")
    if not view["available"]:
        raise ValueError("Сверка уже записана или срок напоминания прошёл.")
    if row is None:
        session.add(PersonalMonthReminder(birth_profile_id=profile.id, review_on=review_on, enabled=True))
    else:
        row.enabled = True


async def _target(
    session: AsyncSession, profile_id: int, day: date, moment: datetime, *, claimed: bool,
) -> tuple[User, PersonalMonthReminder] | None:
    """Проверяет согласие, владельца и дневник под теми же блокировками, что запись итога."""
    owner_id = await session.scalar(select(BirthProfile.user_id).where(BirthProfile.id == profile_id))
    if owner_id is None:
        return None
    owner = await session.get(User, owner_id, with_for_update={"key_share": True}, populate_existing=True)
    if owner is None or owner.is_anonymized or not owner.telegram_id or owner.telegram_id <= 0:
        return None
    profile = await BirthProfileRepository(session).get_for_user(
        bot_id=owner.bot_id, user_id=owner.id, profile_id=profile_id, for_update=True,
    )
    if profile is None:
        return None
    local = moment.astimezone(personal_practice_zone(profile.timezone))
    if local.date() != day or not REVIEW_HOUR <= local.hour < MONTH_REVIEW_END_HOUR:
        return None
    row = await session.get(PersonalMonthReminder, (profile_id, day))
    if row is None or not row.enabled or row.sent_at is not None or (row.attempted_at is not None) != claimed:
        return None
    if await session.get(MonthNote, (profile_id, day.isoformat()[:7])) is not None:
        return None
    active = await session.scalar(select(Bot.id).where(Bot.id == owner.bot_id, Bot.status == "active"))
    return (owner, row) if active is not None else None


async def _claim(sessions: async_sessionmaker[AsyncSession], profile_id: int, day: date, moment: datetime) -> bool:
    """Фиксирует попытку до обращения к Telegram, в том числе при двух обходах очереди."""
    async with sessions.begin() as session:
        if await _target(session, profile_id, day, moment, claimed=False) is None:
            return False
        result = await session.execute(update(PersonalMonthReminder).where(
            PersonalMonthReminder.birth_profile_id == profile_id, PersonalMonthReminder.review_on == day,
            PersonalMonthReminder.enabled.is_(True), PersonalMonthReminder.attempted_at.is_(None),
        ).values(attempted_at=moment))
        return result.rowcount == 1


async def deliver_personal_month_reminders(sessions: async_sessionmaker[AsyncSession], *, now: datetime | None = None) -> int:
    """Отправляет одну сверку за месяц только после согласия владельца анкеты."""
    if not _delivery_enabled():
        return 0
    moment = now or datetime.now(UTC)
    utc_day = moment.astimezone(UTC).date()
    local_days = [utc_day + timedelta(days=offset) for offset in (-1, 0, 1)]
    month_ends = [day for day in local_days if (day + timedelta(days=1)).day == 1]
    if not month_ends:
        return 0
    async with sessions() as session:
        queue = (await session.execute(select(
            PersonalMonthReminder.birth_profile_id, PersonalMonthReminder.review_on, BirthProfile.timezone,
        ).join(BirthProfile, BirthProfile.id == PersonalMonthReminder.birth_profile_id).where(
            PersonalMonthReminder.review_on.in_(month_ends), PersonalMonthReminder.enabled.is_(True),
            PersonalMonthReminder.attempted_at.is_(None),
        ).order_by(PersonalMonthReminder.review_on, PersonalMonthReminder.birth_profile_id))).all()
    sent = 0
    for profile_id, day, zone in queue:
        local = moment.astimezone(personal_practice_zone(zone))
        if local.date() != day or not REVIEW_HOUR <= local.hour < MONTH_REVIEW_END_HOUR:
            continue
        try:
            if not await _claim(sessions, profile_id, day, now or datetime.now(UTC)):
                continue
            async with sessions.begin() as session:
                target = await _target(session, profile_id, day, now or datetime.now(UTC), claimed=True)
                if target is None:
                    continue
                owner, row = target
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Открыть личный месяц", callback_data=personal_month_callback(profile_id, day.isoformat()[:7])),
                ]])
                result = await asyncio.wait_for(TelegramDeliveryService(session).send_message(
                    bot_id=owner.bot_id, telegram_id=owner.telegram_id,
                    text=f"Сегодня сверка личного месяца, {day:%d.%m.%Y}. Открой упражнение и запиши, что получилось.",
                    reply_markup=keyboard,
                ), timeout=10)
                if result.ok:
                    row.sent_at = now or datetime.now(UTC)
                    sent += 1
        except Exception as exc:  # noqa: BLE001 - отметка попытки исключает повтор после потери ответа
            logger.warning("Personal month reminder failed for profile %s (%s)", profile_id, type(exc).__name__)
    return sent
