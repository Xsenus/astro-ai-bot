"""Показывает ближайшие семь дней для выбранной анкеты в личном чате."""

import asyncio
from datetime import UTC, date, datetime, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import birth_profile_label
from app.bot.handlers.mini_practice import mini_practice_button
from app.bot.handlers.personal_day import DayChoice, DayWeekChoice
from app.bot.handlers.practice_queue import practice_review_card
from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.daily_practice_note import DailyPracticeNote
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository
from app.services.astro.ephemeris import birth_profile_context, weekly_transits
from app.services.astro.numerology import personal_practice_zone, recent_day_practices
from app.services.astro.transit_practice import transit_practice_text
from app.services.reports.practice_links import (
    PersonalTransitLink, miniapp_sky_url, miniapp_transit_observation_url, miniapp_transit_url, personal_month_callback,
    practice_queue_callback,
)
from app.services.reports.practice_queue import telegram_practice_queue

WEEK_OVERVIEW = "pweek:home"
PROFILE_PAGE_SIZE = 6
PRIVATE_CHAT = "Обзор недели доступен в личном чате с ботом."


class WeekChoice(CallbackData, prefix="pweek"):
    """Выбирает сохранённую анкету или страницу списка."""

    profile_id: int = 0
    offset: int = 0


async def _show_overview(message: Message, session: AsyncSession, profile: BirthProfile) -> None:
    """Соединяет практику дня, сверки и аспект уже проверенной анкеты."""
    now = datetime.now(UTC)
    zone = personal_practice_zone(profile.timezone)
    today = now.astimezone(zone).date()
    last_day = today + timedelta(days=6)
    period = today.isoformat()[:7]
    lines = [f"🗓 Моя неделя · {today:%d.%m}–{last_day:%d.%m.%Y}\n{profile.name} · {profile.birth_city} · {zone}"]
    rows = []
    reviews = await telegram_practice_queue(
        session, bot_id=profile.bot_id, user_id=profile.user_id, profile_id=profile.id,
    )
    dated = [item for item in reviews if item["next_review_on"] and item["next_review_on"] <= last_day.isoformat()]
    for due_now, heading in ((True, "Сверка на этой неделе"), (False, "Сверка ждёт результата")):
        for item in dated:
            if (item["next_review_on"] >= today.isoformat()) != due_now:
                continue
            text, button = practice_review_card(item, profile.bot_id)
            if button is None:
                continue
            lines.append(f"{heading}\n{text}")
            due = date.fromisoformat(item["next_review_on"])
            rows.append([button.model_copy(update={"text": f"{due:%d.%m} · {button.text}"})])
            break
    if len(lines) == 1:
        lines.append("Назначенные сверки доступны в общем списке." if dated else
                     "На эти семь дней пока нет назначенных сверок.")
    if reviews:
        rows.append([InlineKeyboardButton(text="Все сверки", callback_data=practice_queue_callback())])

    plan = recent_day_practices(profile.birth_date, profile.timezone, now=now)
    if plan["days"]:
        entry = await session.get(DailyPracticeNote, (profile.id, today))
        day = entry.practice if entry else plan["days"][0]
        lines.append(
            f"Практика сегодня · личный день {day['number']}\n{day['action']}\n"
            f"Для записи вечером · {day['question']}"
            + ("\nНаблюдение за сегодня уже сохранено." if entry else "")
        )
        rows.append([
            InlineKeyboardButton(text="К дневной записи", callback_data=DayChoice(profile_id=profile.id, day=today.isoformat()).pack()),
            InlineKeyboardButton(text="Сверка наблюдений", callback_data=DayWeekChoice(profile_id=profile.id, on=today.isoformat()).pack()),
        ])

    if settings.astro_ephemeris_enabled and profile.birth_time is not None:
        try:
            snapshot = await asyncio.to_thread(
                weekly_transits, birth_profile_context(profile), now=now, start_on=today,
            )
        except ValueError:
            lines.append("Для календаря аспектов уточни время и город рождения в анкете.")
        else:
            if current := snapshot.get("current_sky"):
                checked = datetime.fromisoformat(current["local_time"])
                closest = current["aspect"]
                if closest:
                    gap = (f"{closest['deviation']:.2f}°".replace(".", ",") if closest["deviation"]
                           else "менее 0,01°")
                    description = (
                        f"{closest['transit']} · {closest['aspect']} {closest['degrees']}° "
                        f"к натальной точке «{closest['natal']}». Отклонение от точного угла · {gap}."
                    )
                else:
                    description = f"Сейчас нет аспектов с отклонением до {current['threshold_degrees']}°."
                lines.append(f"Небо и твоя карта сейчас · {checked:%d.%m, %H:%M}\n{description}")
                if url := miniapp_sky_url(profile.bot_id, moment=checked):
                    rows.append([InlineKeyboardButton(text="Небо на минуту расчёта", web_app=WebAppInfo(url=url))])
                if current["practice"]:
                    lines.append(f"Что попробовать сегодня\n{current['practice']['action']}")
                    if url := miniapp_transit_observation_url(
                        profile.bot_id, profile.id, utc_minute=current["utc_minute"],
                    ):
                        rows.append([InlineKeyboardButton(text="К наблюдению в дневнике", web_app=WebAppInfo(url=url))])
            minute = now.replace(second=0, microsecond=0)
            event = next((item for item in snapshot.get("events", ())
                          if datetime.fromisoformat(item["local_time"]) >= minute), None)
            if event:
                moment = datetime.fromisoformat(event["local_time"])
                detail = transit_practice_text(event["practice"])
                lines.append(
                    f"Ближайший аспект · {moment:%d.%m, %H:%M} · {snapshot['timezone']}\n"
                    f"{event['transit']} · {event['aspect']} · {event['natal']} в карте рождения\n"
                    f"{detail or event['question']}"
                )
                target = PersonalTransitLink(profile.id, today, 1, event["key"])
                if url := miniapp_transit_url(profile.bot_id, target):
                    rows.append([InlineKeyboardButton(text="К аспекту в календаре", web_app=WebAppInfo(url=url))])
            else:
                lines.append("В оставшиеся дни недели точных аспектов для обзора нет.")
    elif settings.astro_ephemeris_enabled:
        lines.append("Для точных дат аспектов можно сохранить анкету с временем рождения.")
    mini = await ReportRepository(session).latest_mini_report(
        bot_id=profile.bot_id, user_id=profile.user_id, profile_id=profile.id,
    )
    if mini:
        rows.append([mini_practice_button(mini.id)])
    rows.append([
        InlineKeyboardButton(text="Личный месяц", callback_data=personal_month_callback(profile.id, period)),
        InlineKeyboardButton(text="Выбрать анкету", callback_data=WeekChoice().pack()),
    ])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _open_week(
    message: Message, session: AsyncSession, bot_id: int, telegram_id: int, *, profile_id: int = 0,
    offset: int = 0, choose: bool = False,
) -> None:
    """Проверяет аккаунт и открывает выбранную анкету или их список."""
    user = await UserRepository(session).get_by_telegram_id(bot_id, telegram_id)
    if not user or user.is_anonymized:
        await message.answer("Сначала заполни анкету через /profile. Время рождения можно пропустить.")
        return
    profiles = BirthProfileRepository(session)
    if profile_id:
        profile = await profiles.get_for_user(bot_id=bot_id, user_id=user.id, profile_id=profile_id)
        if profile is None:
            await message.answer("Анкета недоступна. Открой /my_week и выбери свою анкету.")
        else:
            await _show_overview(message, session, profile)
        return
    page = await profiles.list_for_user(bot_id=bot_id, user_id=user.id, limit=PROFILE_PAGE_SIZE + 1, offset=offset)
    if not page and not offset:
        await message.answer("Сначала заполни анкету через /profile. Время рождения можно пропустить.")
        return
    if len(page) == 1 and not offset and not choose:
        await _show_overview(message, session, page[0])
        return
    rows = [[InlineKeyboardButton(text=birth_profile_label(profile, compact=True),
                                  callback_data=WeekChoice(profile_id=profile.id).pack())]
            for profile in page[:PROFILE_PAGE_SIZE]]
    navigation = []
    if offset:
        previous = max(0, offset - PROFILE_PAGE_SIZE)
        navigation.append(InlineKeyboardButton(text="‹ Анкеты", callback_data=WeekChoice(offset=previous).pack()))
    if len(page) > PROFILE_PAGE_SIZE:
        navigation.append(InlineKeyboardButton(text="Анкеты ›", callback_data=WeekChoice(offset=offset + PROFILE_PAGE_SIZE).pack()))
    if navigation:
        rows.append(navigation)
    title = "Выбери анкету для обзора недели." if page else "На этой странице больше нет анкет."
    await message.answer(title, protect_content=True, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def open_week(message: Message, bot_id: int, session: AsyncSession) -> None:
    """Открывает обзор или выбор анкеты, сохраняя текущий шаг ввода."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_CHAT)
        return
    await _open_week(message, session, bot_id, message.from_user.id)


async def open_week_choice(
    callback: CallbackQuery, bot_id: int, session: AsyncSession, callback_data: WeekChoice | None = None,
) -> None:
    """Проверяет владельца при каждом переходе из обзора."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    choice = callback_data or WeekChoice()
    if not (0 <= choice.profile_id <= 2_147_483_647 and 0 <= choice.offset <= 2_147_483_647):
        await callback.answer("Открой обзор заново через /my_week.", show_alert=True)
        return
    await callback.answer()
    await _open_week(message, session, bot_id, callback.from_user.id, profile_id=choice.profile_id,
                     offset=choice.offset, choose=callback_data is not None)


def build_router() -> Router:
    """Подключает команду и открытие анкеты из карточки Telegram."""
    router = Router(name="weekly_overview")
    router.message.register(open_week, Command("my_week"))
    router.callback_query.register(open_week_choice, F.data == WEEK_OVERVIEW)
    router.callback_query.register(open_week_choice, WeekChoice.filter())
    return router
