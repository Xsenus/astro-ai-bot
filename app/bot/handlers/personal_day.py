"""Показывает числа и наблюдения личного дня прямо в Telegram."""

from datetime import date

from aiogram import Router
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Message, WebAppInfo
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import active_telegram_user, birth_profile_label, is_profile_reply
from app.models.birth_profile import BirthProfile
from app.models.daily_practice_note import DailyPracticeNote
from app.repositories.birth_profiles import BirthProfileRepository
from app.services.astro.daily_practice_journal import (
    DAILY_PRACTICE_NOTE_LIMIT, WEEK_REVIEW_QUESTION, DailyPracticeNoteConflict, DailyPracticeWeek,
    daily_practice_week, save_daily_practice_note,
)
from app.services.astro.numerology import recent_day_practices
from app.services.astro.sky import parse_sky_day
from app.services.reports.practice_links import miniapp_day_practice_url, personal_month_callback, personal_month_day_draft_callback

PROFILE_PAGE_SIZE = 6
PRIVATE_CHAT = "Практика дня доступна в личном чате с ботом."
UNAVAILABLE_PROFILE = "Анкета недоступна. Открой /day и выбери свою анкету."


class DayChoice(CallbackData, prefix="pday"):
    """Открывает анкету, календарный день или редактор этой записи."""

    profile_id: int = 0
    day: str = ""
    write: bool = False
    offset: int = 0


class DayWeekChoice(CallbackData, prefix="pdweek"):
    """Открывает понедельник и воскресенье вокруг выбранной местной даты."""

    profile_id: int
    on: str = ""


class PersonalDayStates(StatesGroup):
    """Запоминает дату и версию записи перед вводом наблюдения."""

    writing = State()


async def _show_day(
    message: Message, session: AsyncSession, profile: BirthProfile, *, day: date | None = None, intro: str = "",
) -> None:
    """Показывает исходный вопрос и сохранённое наблюдение владельца."""
    plan = recent_day_practices(profile.birth_date, profile.timezone)
    recent = {item["day"]: item for item in plan["days"]}
    if day is None:
        day = date.fromisoformat(next(iter(recent))) if recent else None
    if day is None:
        await message.answer("Уточни дату рождения в анкете через /profile.")
        return
    day_key = day.isoformat()
    note = await session.get(DailyPracticeNote, (profile.id, day), populate_existing=True)
    practice = note.practice if note else recent.get(day_key)
    if not practice:
        await message.answer("За эту дату нет записи. Новую можно сделать за последние семь дней. Открой /day.")
        return
    lines = [
        f"Практика дня · {day:%d.%m.%Y} · {profile.name}",
        f"Число {practice['number']} · {practice['theme']}",
        f"Расчёт дня · {practice['formula']}",
        f"Что попробовать\n{practice['action']}",
        f"Вопрос для записи\n{practice['question']}",
    ]
    if note:
        lines.append(f"Твоё наблюдение\n{note.text}")
    dates = [
        InlineKeyboardButton(
            text=f"{'• ' if key == day_key else ''}{key[8:10]}.{key[5:7]}",
            callback_data=DayChoice(profile_id=profile.id, day=key).pack(),
        ) for key in recent
    ]
    rows = [dates[index:index + 4] for index in range(0, len(dates), 4)]
    rows.insert(0, [InlineKeyboardButton(
        text="Изменить наблюдение" if note else "Записать наблюдение",
        callback_data=DayChoice(profile_id=profile.id, day=day_key, write=True).pack(),
    )])
    rows.append([InlineKeyboardButton(
        text="Сверка недели", callback_data=DayWeekChoice(profile_id=profile.id, on=day_key).pack(),
    )])
    if note:
        rows.append([InlineKeyboardButton(
            text="Добавить к итогу месяца", callback_data=personal_month_day_draft_callback(profile.id, day),
        )])
    rows.append([
        InlineKeyboardButton(text="К личному месяцу", callback_data=personal_month_callback(profile.id, day_key[:7])),
        InlineKeyboardButton(text="Выбрать анкету", callback_data=DayChoice().pack()),
    ])
    if url := miniapp_day_practice_url(profile.bot_id, profile.id, day):
        rows.append([InlineKeyboardButton(text="Открыть в Mini App", web_app=WebAppInfo(url=url))])
    await message.answer(intro + "\n\n".join(lines), parse_mode=None, protect_content=True,
                         link_preview_options=LinkPreviewOptions(is_disabled=True),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


def _week_preview(text: str, limit: int = 115) -> str:
    """Оставляет короткий фрагмент для сообщения со всеми днями недели."""
    line = " ".join(text.split())
    return line if len(line) <= limit else line[:limit - 1].rstrip() + "…"


async def _show_day_week(message: Message, profile: BirthProfile, week: DailyPracticeWeek) -> None:
    """Показывает сохранённые вопросы с переходами к отдельным дням."""
    profile_id = profile.id
    lines = [f"Сверка недели · {week.start:%d.%m.%Y} — {week.end:%d.%m.%Y}", profile.name[:90]]
    rows = []
    if review_month := week.review_month:
        lines.append(f"Дней с записями · {len(week.notes)} из {week.available_days}")
        for note in week.notes:
            question = _week_preview(note.practice.get("question") or "")
            preview = _week_preview(note.text)
            lines.append("\n".join(line for line in (f"{note.day:%d.%m}", question, preview) if line))
        choices = [InlineKeyboardButton(
            text=f"{note.day:%d.%m}", callback_data=DayChoice(profile_id=profile_id, day=note.day.isoformat()).pack(),
        ) for note in week.notes]
        rows.extend(choices[index:index + 4] for index in range(0, len(choices), 4))
        lines.append(WEEK_REVIEW_QUESTION)
        rows.append([InlineKeyboardButton(
            text="К итогу месяца", callback_data=personal_month_callback(profile_id, review_month),
        )])
    else:
        lines.append("За эту неделю пока нет наблюдений.")
    for navigation in (
        (("‹ Неделя", week.previous), ("Неделя ›", week.following)),
        (("‹ Неделя с записями", week.previous_with_notes), ("Неделя с записями ›", week.following_with_notes)),
    ):
        row = [InlineKeyboardButton(text=label, callback_data=DayWeekChoice(profile_id=profile_id, on=day.isoformat()).pack())
               for label, day in navigation if day]
        if row:
            rows.append(row)
    current = [InlineKeyboardButton(
        text="К практике дня", callback_data=DayChoice(profile_id=profile_id, day=week.today.isoformat()).pack(),
    )]
    if week.today > week.end:
        current.append(InlineKeyboardButton(text="Текущая неделя", callback_data=DayWeekChoice(profile_id=profile_id).pack()))
    rows.append(current)
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         link_preview_options=LinkPreviewOptions(is_disabled=True),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def personal_day_week_action(
    callback: CallbackQuery, callback_data: DayWeekChoice, state: FSMContext, bot_id: int, session: AsyncSession,
) -> None:
    """Проверяет владельца и открывает указанную календарную неделю."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    user = await active_telegram_user(session, bot_id, callback.from_user.id)
    profile = await BirthProfileRepository(session).get_for_user(
        bot_id=bot_id, user_id=user.id, profile_id=callback_data.profile_id,
    ) if user and 0 < callback_data.profile_id <= 2_147_483_647 else None
    if profile is None:
        await callback.answer(UNAVAILABLE_PROFILE, show_alert=True)
        return
    try:
        on = parse_sky_day(callback_data.on) if callback_data.on else None
        week = await daily_practice_week(session, profile, on)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await state.clear()
    await callback.answer()
    await _show_day_week(message, profile, week)


async def _show_profiles(
    message: Message, session: AsyncSession, bot_id: int, user_id: int, *, choose: bool = False, offset: int = 0,
) -> None:
    """Открывает единственную анкету или показывает страницу списка."""
    profiles = await BirthProfileRepository(session).list_for_user(
        bot_id=bot_id, user_id=user_id, limit=PROFILE_PAGE_SIZE + 1, offset=offset,
    )
    if not profiles and not offset:
        await message.answer("Чтобы открыть практику дня, заполни анкету через /profile. Время рождения можно пропустить.")
        return
    if len(profiles) == 1 and not choose:
        await _show_day(message, session, profiles[0])
        return
    rows = [[InlineKeyboardButton(text=birth_profile_label(profile, compact=True),
                                  callback_data=DayChoice(profile_id=profile.id).pack())]
            for profile in profiles[:PROFILE_PAGE_SIZE]]
    pages = []
    if offset:
        pages.append(InlineKeyboardButton(text="‹ Анкеты", callback_data=DayChoice(offset=max(0, offset - PROFILE_PAGE_SIZE)).pack()))
    if len(profiles) > PROFILE_PAGE_SIZE:
        pages.append(InlineKeyboardButton(text="Анкеты ›", callback_data=DayChoice(offset=offset + PROFILE_PAGE_SIZE).pack()))
    if pages:
        rows.append(pages)
    await message.answer("Выбери анкету для практики дня." if profiles else "На этой странице больше нет анкет.",
                         protect_content=True, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def open_personal_day(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Открывает практику для личного аккаунта."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_CHAT)
        return
    user = await active_telegram_user(session, bot_id, message.from_user.id)
    if user is None:
        await message.answer("Чтобы открыть практику дня, заполни анкету через /profile.")
        return
    await state.clear()
    await _show_profiles(message, session, bot_id, user.id)


async def personal_day_action(
    callback: CallbackQuery, callback_data: DayChoice, state: FSMContext, bot_id: int, session: AsyncSession,
) -> None:
    """Проверяет право открыть дату и запоминает версию при редактировании."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    user = await active_telegram_user(session, bot_id, callback.from_user.id)
    if user is None or not 0 <= callback_data.profile_id <= 2_147_483_647 or not 0 <= callback_data.offset <= 2_147_483_647:
        await callback.answer(UNAVAILABLE_PROFILE, show_alert=True)
        return
    if callback_data.profile_id == 0:
        await state.clear()
        await callback.answer()
        await _show_profiles(message, session, bot_id, user.id, choose=True, offset=callback_data.offset)
        return
    profile = await BirthProfileRepository(session).get_for_user(
        bot_id=bot_id, user_id=user.id, profile_id=callback_data.profile_id,
    )
    if profile is None:
        await callback.answer(UNAVAILABLE_PROFILE, show_alert=True)
        return
    try:
        day = parse_sky_day(callback_data.day) if callback_data.day else None
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if not callback_data.write:
        await state.clear()
        await callback.answer()
        await _show_day(message, session, profile, day=day)
        return
    note = await session.get(DailyPracticeNote, (profile.id, day)) if day else None
    if day is None or (note is None and not any(
        item["day"] == day.isoformat() for item in recent_day_practices(profile.birth_date, profile.timezone)["days"]
    )):
        await callback.answer("Новая запись доступна за последние семь дней.", show_alert=True)
        return
    await state.set_data({"profile_id": profile.id, "day": day.isoformat(), "revision": note.revision if note else None})
    await state.set_state(PersonalDayStates.writing)
    await callback.answer()
    await message.answer(f"Напиши наблюдение за {day:%d.%m} одним сообщением, до {DAILY_PRACTICE_NOTE_LIMIT} символов. "
                         "/cancel отменяет запись.")


async def save_chat_personal_day(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Сохраняет наблюдение или показывает конфликт с другой версией."""
    if message.chat.type != "private" or not message.from_user:
        return
    data = await state.get_data()
    user = await active_telegram_user(session, bot_id, message.from_user.id, for_update=True)
    profile = await BirthProfileRepository(session).get_for_user(
        bot_id=bot_id, user_id=user.id, profile_id=data["profile_id"], for_update=True,
    ) if user else None
    if profile is None:
        await state.clear()
        await message.answer(UNAVAILABLE_PROFILE)
        return
    day = parse_sky_day(data["day"])
    try:
        await save_daily_practice_note(session, profile, day, message.text or "", data["revision"])
    except DailyPracticeNoteConflict:
        await state.clear()
        await _show_day(message, session, profile, day=day, intro="Запись успели изменить. Ниже актуальная версия.\n\n")
    except ValueError as exc:
        await message.answer(str(exc))
    else:
        await session.commit()
        await state.clear()
        await _show_day(message, session, profile, day=day, intro="Запись сохранена.\n\n")


def build_router() -> Router:
    """Регистрирует практику и дневную запись."""
    router = Router(name="personal_day")
    router.message.register(open_personal_day, Command("day"))
    router.callback_query.register(personal_day_action, DayChoice.filter())
    router.callback_query.register(personal_day_week_action, DayWeekChoice.filter())
    router.message.register(save_chat_personal_day, PersonalDayStates.writing, is_profile_reply)
    return router
