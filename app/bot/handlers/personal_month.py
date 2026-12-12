"""Открывает личную нумерологическую практику и дневник в Telegram."""

import asyncio
import re
from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Message, WebAppInfo
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import active_telegram_user, is_profile_reply
from app.bot.handlers.personal_day import DayChoice, PersonalDayStates
from app.bot.keyboards.main import BTN_PERSONAL_MONTH, main_menu_keyboard
from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.month_note import MonthNote
from app.models.personal_year_reflection import PersonalYearReflection
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.services.astro.ephemeris import birth_profile_context, monthly_transit_highlights
from app.services.astro.numerology import month_review_day, personal_month_plan
from app.services.astro.personal_month_journal import (
    DAILY_MONTH_REVIEW_QUESTION, PERSONAL_MONTH_NOTE_LIMIT, PersonalMonthNoteConflict,
    month_note_practice_text, personal_month_comparison_source, personal_month_daily_draft, personal_month_daily_notes,
    personal_month_references,
    personal_year_month_comparison, personal_year_review, save_personal_month_note,
)
from app.services.astro.personal_month_reminders import personal_month_reminder_view, set_personal_month_reminder
from app.services.astro.personal_year_reflections import (
    YEAR_REFLECTION_LIMIT, PersonalYearReflectionConflict, save_personal_year_reflection,
)
from app.services.reports.practice_links import miniapp_month_plan_url, personal_month_callback, personal_month_day_draft_callback


CALLBACK_PREFIX = "pmonth:"
PERSONAL_MONTH_HOME = f"{CALLBACK_PREFIX}home"
_MONTH_DAY = r"(?:0[1-9]|[12][0-9]|3[01])"
_MONTH_NUMBER = r"(?:0[1-9]|1[0-2])"
MONTH_ACTION = re.compile(
    r"pmonth:([1-9][0-9]{0,9})(?::([1-9][0-9]{3})(0[1-9]|1[0-2])"
    rf"(?::(read|write|remind|off|previous|matching|year|ycompare|yselect(?:{_MONTH_NUMBER})?|"
    rf"ypair{_MONTH_NUMBER}{_MONTH_NUMBER}|ysummary|ystep|days|day{_MONTH_DAY}|"
    rf"draft{_MONTH_DAY}|add{_MONTH_DAY}_[0-9a-f]{{16}}|compare[1-9][0-9]{{3}}(?:0[1-9]|1[0-2])))?)?",
)
CHOOSE_PAGE = re.compile(r"pmonth:pick:([0-9]{1,9})")
MONTH_QUESTION = re.compile(
    r"\s*(?:(?:как\s+(?:мне\s+)?(?:понять|узнать|рассчитать|посчитать|считается|рассчитывается)|"
    r"что\s+такое|какое(?:\s+у\s+меня)?|покажи(?:\s+мне)?|открой)\s+)?(?:мой\s+|мо[её]\s+)?"
    r"(?:личный\s+месяц|число\s+(?:моего\s+)?личного\s+месяца)"
    r"(?:\s+на\s+(?:этот|текущий)\s+месяц)?[\s?!.]*",
    re.IGNORECASE,
)
PROFILE_PAGE_SIZE = 6
PRIVATE_CHAT = "Открой личный месяц в личном чате с ботом."
UNAVAILABLE_PROFILE = "Анкета недоступна. Открой «Личный месяц» с аккаунта, где она сохранена."
MONTH_EXPLANATION = (
    "День и месяц рождения складываем с числом календарного года и сводим сумму к одной цифре. "
    "К числу личного года прибавляем номер месяца и снова складываем цифры до одной. "
    "Это число задаёт тему упражнения."
)


class PersonalMonthStates(StatesGroup):
    """Сохраняет месяц, анкету и версию до получения текста заметки."""

    writing = State()
    writing_year = State()


def is_personal_month_question(message: Message, raw_state: str | None = None) -> bool:
    """Открывает практику по вопросу из чата, когда пользователь завершил ввод."""
    return raw_state is None and bool(MONTH_QUESTION.fullmatch(message.text or ""))


async def _close_journal_editor(state: FSMContext) -> None:
    """Завершает прежний ввод при переходе к другому месяцу или анкете."""
    if await state.get_state() in (PersonalMonthStates.writing.state, PersonalMonthStates.writing_year.state,
                                  PersonalDayStates.writing.state):
        await state.clear()


def _neighbor_period(period: str, step: int) -> str:
    """Сдвигает календарный месяц, в том числе через границу года."""
    year, month = map(int, period.split("-"))
    year, index = divmod(year * 12 + month - 1 + step, 12)
    return f"{year:04d}-{index + 1:02d}"


def _month_reference_body(note: dict) -> str:
    """Подписывает прошлый итог исходным заданием, когда оно сохранено."""
    parts = [f"Запись за {note['label']}\n{note['text']}"]
    if original := note["practice"]:
        parts.insert(0, f"Исходное задание\n{original['action']}\n{original['question']}")
    return "\n\n".join(parts)


def _transit_summary(transits: dict) -> str:
    """Подписывает даты аспектов в часовом поясе анкеты."""
    if transits["status"] == "date_only":
        return "Для дат личных транзитов укажи точное время рождения."
    if transits["status"] == "unavailable":
        return "Уточни город и местное время рождения, чтобы рассчитать транзиты."
    if transits["status"] == "disabled":
        return ""
    if not transits["events"]:
        return "На выбранные дни точные аспекты для обзора не найдены."
    lines = [f"Точные аспекты · {transits['timezone']}"]
    for event in transits["events"]:
        moment = datetime.fromisoformat(event["local_time"])
        lines.append(f"{moment:%d.%m, %H:%M} · {event['transit']} · {event['aspect']} · точка карты «{event['natal']}»")
    return "\n".join(lines)


async def _show_month(
    message: Message, session: AsyncSession, profile: BirthProfile, period: str | None = None, *, intro: str = "",
) -> None:
    """Показывает формулу, вопрос и действия календарного месяца."""
    now = datetime.now(UTC)
    try:
        current, months = personal_month_plan(profile.birth_date, profile.timezone, period, now=now)
    except ValueError as exc:
        await message.answer(str(exc))
        return
    month = next(item for item in months if item["period"] == (period or current))
    period = month["period"]
    review_day = month_review_day(period)
    transits = await asyncio.to_thread(
        monthly_transit_highlights, birth_profile_context(profile), review_day=review_day, now=now,
        enabled=settings.astro_ephemeris_enabled,
    )
    key = personal_month_callback(profile.id, period)
    entry = await session.get(MonthNote, (profile.id, period))
    reminder = await personal_month_reminder_view(session, profile, review_day, now=now)
    previous, matching = await personal_month_references(session, profile, period, month["number"], now=now)
    rows = []
    period_buttons = []
    if profile.birth_date.isoformat()[:7] < period:
        period_buttons.append(InlineKeyboardButton(text="‹ Месяц", callback_data=personal_month_callback(profile.id, _neighbor_period(period, -1))))
    if period < months[-1]["period"]:
        period_buttons.append(InlineKeyboardButton(text="Месяц ›", callback_data=personal_month_callback(profile.id, _neighbor_period(period, 1))))
    if period_buttons:
        rows.append(period_buttons)
    if period <= current:
        note_buttons = []
        if entry is not None:
            note_buttons.append(InlineKeyboardButton(text="Показать запись", callback_data=f"{key}:read"))
        note_buttons.append(InlineKeyboardButton(
            text="Изменить запись" if entry is not None else "Записать итог", callback_data=f"{key}:write",
        ))
        rows.append(note_buttons)
        if await personal_month_daily_notes(session, profile, period, now=now, limit=1):
            rows.append([InlineKeyboardButton(text="Дневные записи месяца", callback_data=f"{key}:days")])
    if previous:
        label = "Предыдущая запись · то же число" if previous["same_number"] else "Предыдущая запись"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"{key}:previous")])
    if matching:
        rows.append([InlineKeyboardButton(text=f"Запись с числом {month['number']}", callback_data=f"{key}:matching")])
    if period == current:
        rows.append([InlineKeyboardButton(text="Практика дня", callback_data=DayChoice(profile_id=profile.id).pack())])
    rows.append([InlineKeyboardButton(text="Мой личный год", callback_data=f"{key}:year")])
    if reminder["enabled"]:
        rows.append([InlineKeyboardButton(text="Отключить напоминание", callback_data=f"{key}:off")])
    elif reminder["available"]:
        rows.append([InlineKeyboardButton(text="Напомнить о сверке", callback_data=f"{key}:remind")])
    shortcuts = [InlineKeyboardButton(text="Выбрать анкету", callback_data=f"{CALLBACK_PREFIX}pick:0")]
    if period != current:
        shortcuts.insert(0, InlineKeyboardButton(text="Текущий месяц", callback_data=f"{CALLBACK_PREFIX}{profile.id}"))
    rows.append(shortcuts)
    if url := miniapp_month_plan_url(profile.bot_id, profile.id, period):
        rows.append([InlineKeyboardButton(text="Открыть в Mini App", web_app=WebAppInfo(url=url))])
    await message.answer(
        intro + f"Личный месяц · {month['label']}\n{profile.name} · число {month['number']}\n"
        f"Личный год · {month['year_formula']}\nРасчёт месяца · {month['formula']}\n\n"
        f"{month['theme']}\n{month['action']}\n\n"
        f"Вопрос для наблюдения\n{month['question']}"
        f"\n\nСверка месяца · {review_day:%d.%m.%Y}"
        + (f"\nНапоминание с {reminder['from_hour']:02d}:00 по времени анкеты" if reminder["enabled"] and not reminder["recorded"] else "")
        + (f"\n\n{summary}" if (summary := _transit_summary(transits)) else "")
        + ("\n\nЗаписать результат можно, когда начнётся этот месяц." if period > current else ""),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None,
    )


async def _show_personal_year(
    message: Message, session: AsyncSession, profile: BirthProfile, period: str, *, now: datetime,
) -> None:
    """Показывает тему года и ведёт в личный дневник исходной анкеты."""
    plan = await personal_year_review(session, profile, period, now=now)
    current = next(year for year in plan["years"] if year["year"] == plan["reference_year"])
    current_period = plan["current_period"]
    lines = [
        f"Личный год · {current['year']} · число {current['number']}",
        f"{current['theme']} · {current['formula']}",
        "Шаг на ближайший месяц" if current_period[:4] == period[:4] else "Практика личного года",
        current["action"], current["evidence"], current["question"],
        f"Девятилетний цикл · {plan['start_year']}–{plan['end_year']}",
        *[f"{'→ ' if year is current else ''}{year['year']} · {year['number']} · {year['theme']}"
          for year in plan["years"]],
    ]
    if current["journal"]:
        lines.insert(2, f"Месяцев с записями · {current['journal']['count']} из 12")
    if upcoming := plan["next_cycle"]:
        lines.append(f"Следующий цикл · {upcoming['year']} · {upcoming['theme']}. {upcoming['action']}")
    rows = []
    if reflection := current["reflection"]:
        lines.append("\nИтог года")
        if reflection["practice"]["formula"] != current["formula"]:
            lines.append(f"Исходная формула · {reflection['practice']['formula']}")
        if reflection["summary"]:
            lines.append(f"Что сработало\n{reflection['summary']}")
        if reflection["next_step"]:
            lines.append(f"Что беру дальше\n{reflection['next_step']}")
    if prior := current["previous_reflection"]:
        lines.append(f"\nШаг из {prior['year']} года\n{prior['next_step']}")
        prior_key = personal_month_callback(profile.id, f"{prior['year']:04d}-12")
        rows.append([InlineKeyboardButton(text=f"Открыть итог {prior['year']}", callback_data=f"{prior_key}:year")])
    if current["year"] <= int(current_period[:4]):
        year_key = personal_month_callback(profile.id, period)
        rows.append([
            InlineKeyboardButton(text="Изменить итог" if reflection else "Записать итог года", callback_data=f"{year_key}:ysummary"),
            InlineKeyboardButton(text="Изменить шаг" if reflection else "Что беру дальше", callback_data=f"{year_key}:ystep"),
        ])
    recorded = (current["journal"] or {}).get("periods", [])
    if len(recorded) >= 2:
        rows.append([InlineKeyboardButton(
            text="Сравнить записи года", callback_data=f"{personal_month_callback(profile.id, period)}:ycompare",
        )])
    months = [InlineKeyboardButton(text=entry["label"].split()[0],
               callback_data=f"{personal_month_callback(profile.id, entry['period'])}:read") for entry in recorded]
    rows.extend(months[index:index + 2] for index in range(0, len(months), 2))
    if entry := plan["previous_journal"]:
        key = personal_month_callback(profile.id, entry["period"])
        rows.append([InlineKeyboardButton(text=f"Запись · {entry['label']}", callback_data=f"{key}:read")])
    navigation = [
        InlineKeyboardButton(text=f"‹ {neighbor[:4]}" if direction == "older" else f"{neighbor[:4]} ›",
                             callback_data=f"{personal_month_callback(profile.id, neighbor)}:year")
        for direction, neighbor in current["journal_navigation"].items() if neighbor
    ]
    if navigation:
        rows.append(navigation)
    if period[:4] != current_period[:4] and (current["journal_navigation"]["newer"] or "")[:4] != current_period[:4]:
        rows.append([InlineKeyboardButton(text="К текущему году",
                                         callback_data=f"{personal_month_callback(profile.id, current_period)}:year")])
    rows.append([InlineKeyboardButton(text="К выбранному месяцу",
                                     callback_data=personal_month_callback(profile.id, period))])
    await message.answer("\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _show_year_month_comparison(
    callback: CallbackQuery, message: Message, session: AsyncSession,
    profile: BirthProfile, period: str, action: str, *, now: datetime,
) -> None:
    """Выбирает месяцы или показывает два наблюдения перед годовым итогом."""
    year = int(period[:4])
    encoded = action.removeprefix("ypair")
    pair = (f"{year}-{encoded[:2]}", f"{year}-{encoded[2:]}") if action.startswith("ypair") else None
    comparison = await personal_year_month_comparison(session, profile, year, now=now, periods=pair)
    if comparison is None:
        await callback.answer("Для сравнения нужны записи за два месяца одного года.", show_alert=True)
        return
    key = personal_month_callback(profile.id, period)
    months = comparison["months"]
    if action.startswith("yselect"):
        first = action.removeprefix("yselect")
        if first and not any(month["period"].endswith(f"-{first}") for month in months):
            await callback.answer("Эта запись больше недоступна. Выбери месяцы заново.", show_alert=True)
            return
        choices = []
        for month in months:
            number = month["period"][-2:]
            if number != first:
                target = f"ypair{first}{number}" if first else f"yselect{number}"
                choices.append(InlineKeyboardButton(text=month["label"], callback_data=f"{key}:{target}"))
        rows = [choices[index:index + 2] for index in range(0, len(choices), 2)]
        rows.append([InlineKeyboardButton(text="К сравнению", callback_data=f"{key}:ycompare")])
        prompt = "Выбери первый месяц"
        if first:
            selected = next(month["label"] for month in months if month["period"].endswith(f"-{first}"))
            prompt = f"Выбран месяц · {selected}\nВыбери второй месяц"
        await callback.answer()
        await message.answer(prompt, protect_content=True, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return
    lines = [f"Сравнение записей · {year}"]
    rows = []
    titles = ("Более ранняя запись", "Более поздняя запись") if pair else ("Первая запись", "Последняя запись")
    for title, entry in zip(titles, comparison["entries"], strict=True):
        theme = f"\nТема · {entry['theme']}" if entry["theme"] else ""
        lines.append(f"{title} · {entry['label']}{theme}\n{entry['excerpt']}")
        rows.append([InlineKeyboardButton(
            text=f"Открыть · {entry['label']}", callback_data=f"{personal_month_callback(profile.id, entry['period'])}:read",
        )])
    lines.append(comparison["question"])
    if len(months) > 2:
        rows.append([InlineKeyboardButton(text="Выбрать другие месяцы", callback_data=f"{key}:yselect")])
    rows.append([InlineKeyboardButton(text="Записать вывод", callback_data=f"{key}:ysummary"),
                 InlineKeyboardButton(text="К личному году", callback_data=f"{key}:year")])
    await callback.answer()
    await message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True,
        link_preview_options=LinkPreviewOptions(is_disabled=True), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _show_profiles(
    message: Message, session: AsyncSession, user: User | None, *, offset: int = 0, choose: bool = False, intro: str = "",
) -> None:
    """Подбирает личную анкету или показывает страницу сохранённых анкет."""
    profiles = await BirthProfileRepository(session).list_for_user(
        bot_id=user.bot_id, user_id=user.id, limit=PROFILE_PAGE_SIZE + 1, offset=offset,
    ) if user else []
    if not profiles and not offset:
        await message.answer(intro + "Чтобы открыть личный месяц, заполни анкету через /profile. Время рождения можно пропустить.",
                             reply_markup=main_menu_keyboard())
        return
    if len(profiles) == 1 and not choose:
        await _show_month(message, session, profiles[0], intro=intro)
        return
    rows = [[InlineKeyboardButton(
        text=f"{profile.name[:26]} · {profile.birth_date:%d.%m.%Y}", callback_data=f"{CALLBACK_PREFIX}{profile.id}",
    )] for profile in profiles[:PROFILE_PAGE_SIZE]]
    pages = []
    if offset:
        pages.append(InlineKeyboardButton(text="‹ Анкеты", callback_data=f"{CALLBACK_PREFIX}pick:{max(0, offset - PROFILE_PAGE_SIZE)}"))
    if len(profiles) > PROFILE_PAGE_SIZE:
        pages.append(InlineKeyboardButton(text="Анкеты ›", callback_data=f"{CALLBACK_PREFIX}pick:{offset + PROFILE_PAGE_SIZE}"))
    if pages:
        rows.append(pages)
    await message.answer(intro + ("Выбери анкету для личного месяца." if profiles else "На этой странице больше нет анкет."),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def open_personal_month(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Открывает личный месяц из меню, команды /month или обычного вопроса."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_CHAT)
        return
    await _close_journal_editor(state)
    user = await active_telegram_user(session, bot_id, message.from_user.id)
    intro = f"{MONTH_EXPLANATION}\n\n" if MONTH_QUESTION.fullmatch(message.text or "") else ""
    await _show_profiles(message, session, user, intro=intro)


async def send_personal_month(
    message: Message, *, session: AsyncSession, bot_id: int, profile_id: int, period: str,
) -> None:
    """Открывает месяц из календаря после проверки личного чата и анкеты."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_CHAT)
        return
    user = await active_telegram_user(session, bot_id, message.from_user.id)
    profile = await BirthProfileRepository(session).get_for_user(
        bot_id=bot_id, user_id=user.id, profile_id=profile_id,
    ) if user else None
    if profile is None:
        await message.answer(UNAVAILABLE_PROFILE)
        return
    await _show_month(message, session, profile, period)


async def _show_month_days(
    callback: CallbackQuery, message: Message, session: AsyncSession,
    profile: BirthProfile, period: str, action: str, now: datetime,
) -> None:
    """Показывает даты или одну исходную запись, не меняя месячный итог."""
    notes = await personal_month_daily_notes(session, profile, period, now=now)
    key = personal_month_callback(profile.id, period)
    if action == "days":
        if not notes:
            await callback.answer("За этот месяц пока нет дневных записей.", show_alert=True)
            return
        dates = [InlineKeyboardButton(text=f"{note.day:%d.%m}", callback_data=f"{key}:day{note.day:%d}")
                 for note in notes]
        rows = [dates[index:index + 5] for index in range(0, len(dates), 5)]
        rows.append([InlineKeyboardButton(text="К личному месяцу", callback_data=key),
                     InlineKeyboardButton(text="Записать итог", callback_data=f"{key}:write")])
        text = f"Дневные записи · {period}\nВыбери дату, чтобы перечитать наблюдение.\n\n{DAILY_MONTH_REVIEW_QUESTION}"
    else:
        note = next((item for item in notes if item.day.day == int(action[3:])), None)
        if note is None:
            await callback.answer("Этой дневной записи уже нет.", show_alert=True)
            return
        text = f"Наблюдение · {note.day:%d.%m.%Y}\n\n{note.practice['question']}\n{note.text}"
        rows = [[InlineKeyboardButton(
            text="Открыть практику за этот день", callback_data=DayChoice(profile_id=profile.id, day=note.day.isoformat()).pack(),
        )], [InlineKeyboardButton(text="Добавить к итогу", callback_data=personal_month_day_draft_callback(profile.id, note.day))],
            [InlineKeyboardButton(text="К дневным записям", callback_data=f"{key}:days"),
             InlineKeyboardButton(text="Записать итог", callback_data=f"{key}:write")]]
    await callback.answer()
    await message.answer(text, parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _use_month_day(
    callback: CallbackQuery, message: Message, session: AsyncSession,
    profile: BirthProfile, period: str, action: str, now: datetime,
) -> None:
    """Показывает черновик или добавляет выбранное наблюдение после проверки редакций."""
    command, _, expected_revision = action.partition("_")
    day = command.removeprefix("add" if expected_revision else "draft")
    notes = await personal_month_daily_notes(session, profile, period, now=now)
    source = next((note for note in notes if note.day.day == int(day)), None)
    if source is None:
        raise ValueError("Этой дневной записи уже нет.")
    target = await session.get(MonthNote, (profile.id, period), populate_existing=bool(expected_revision))
    draft = personal_month_daily_draft(source, target)
    if draft is None:
        await callback.answer("Это наблюдение уже есть в итоге.", show_alert=True)
        return
    text, revision = draft
    if expected_revision:
        if expected_revision != revision:
            raise ValueError("Дневная запись или итог изменились. Открой новый предпросмотр.")
        await save_personal_month_note(session, profile, period, text, target.revision if target else None)
        await session.commit()
        await callback.answer("Наблюдение добавлено.")
        await _show_month(message, session, profile, period, intro="Наблюдение добавлено к итогу.\n\n")
        return
    key = personal_month_callback(profile.id, period)
    rows = [[InlineKeyboardButton(text="Сохранить в итог", callback_data=f"{key}:add{day}_{revision}")],
            [InlineKeyboardButton(text="К дневной записи", callback_data=f"{key}:day{day}")]]
    await callback.answer()
    await message.answer(
        f"Черновик итога · {period}\n\n{text}\n\n{DAILY_MONTH_REVIEW_QUESTION}",
        parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def personal_month_action(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Проверяет владельца при переходе, просмотре и начале записи."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    choice = CHOOSE_PAGE.fullmatch(callback.data or "")
    match = MONTH_ACTION.fullmatch(callback.data or "")
    action = match[4] if match else None
    changes_reminder = action in {"remind", "off"}
    for_update = changes_reminder or bool(action and action.startswith("add"))
    user = await active_telegram_user(session, bot_id, callback.from_user.id, for_update=for_update)
    if choice or callback.data == PERSONAL_MONTH_HOME:
        await _close_journal_editor(state)
        await callback.answer()
        await _show_profiles(message, session, user, offset=int(choice[1]) if choice else 0, choose=bool(choice))
        return
    profile = None
    if user is not None and match and int(match[1]) <= 2_147_483_647:
        profile = await BirthProfileRepository(session).get_for_user(
            bot_id=bot_id, user_id=user.id, profile_id=int(match[1]), for_update=for_update,
        )
    if profile is None or match is None:
        await callback.answer(UNAVAILABLE_PROFILE, show_alert=True)
        return
    period = f"{match[2]}-{match[3]}" if match[2] else None
    if action is None:
        await _close_journal_editor(state)
        await callback.answer()
        await _show_month(message, session, profile, period)
        return
    if action == "read" and period is not None:
        entry = await session.get(MonthNote, (profile.id, period))
        if entry is None:
            await callback.answer("За этот месяц ещё нет записи.", show_alert=True)
            return
        await _close_journal_editor(state)
        await callback.answer()
        text = "\n\n".join(part for part in (
            f"Моё наблюдение · {period}\n\n{entry.text}", month_note_practice_text(entry),
        ) if part)
        await message.answer(text, parse_mode=None, protect_content=True,
                             link_preview_options=LinkPreviewOptions(is_disabled=True),
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                                 InlineKeyboardButton(text="К записям года", callback_data=f"{personal_month_callback(profile.id, period)}:year"),
                             ]]))
        return
    comparison = None
    try:
        now = datetime.now(UTC)
        current, months = personal_month_plan(profile.birth_date, profile.timezone, period, now=now)
        if period is not None and action == "year":
            await _close_journal_editor(state)
            await callback.answer()
            await _show_personal_year(message, session, profile, period, now=now)
            return
        if period is not None and action.startswith(("ycompare", "yselect", "ypair")):
            await _close_journal_editor(state)
            await _show_year_month_comparison(callback, message, session, profile, period, action, now=now)
            return
        if period is not None and action in {"ysummary", "ystep"}:
            if period[:4] > current[:4]:
                raise ValueError("Итог доступен за текущий или прошедший год анкеты.")
            await _close_journal_editor(state)
            entry = await session.get(PersonalYearReflection, (profile.id, int(period[:4])))
            field = "summary" if action == "ysummary" else "next_step"
            label = "Что сработало" if field == "summary" else "Что беру дальше"
            await state.set_data({"profile_id": profile.id, "period": period, "year_field": field,
                                  "revision": entry.revision if entry else None, "summary": entry.summary if entry else "",
                                  "next_step": entry.next_step if entry else ""})
            await state.set_state(PersonalMonthStates.writing_year)
            await callback.answer()
            await message.answer(
                f"{label} · {period[:4]}\nНапиши ответ одним сообщением, до {YEAR_REFLECTION_LIMIT} символов. "
                "Отправь «-», чтобы очистить поле. /cancel отменяет ввод.",
                protect_content=True, parse_mode=None,
            )
            return
        if changes_reminder and period is not None:
            enabled = action == "remind"
            await set_personal_month_reminder(session, profile, month_review_day(period), enabled, now=now)
            await session.commit()
            await callback.answer("Напоминание включено." if enabled else "Напоминание отключено.")
            await _show_month(message, session, profile, period)
            return
        if period is not None and action in {"previous", "matching"}:
            month = next(item for item in months if item["period"] == period)
            previous, matching = await personal_month_references(session, profile, period, month["number"], now=now)
            note = previous if action == "previous" else matching
            if note is None:
                await callback.answer("Запись за более ранний месяц недоступна.", show_alert=True)
                return
            await callback.answer()
            label = f"Запись с числом {month['number']}" if note["same_number"] else "Предыдущая запись"
            buttons = [[
                InlineKeyboardButton(text="К выбранному месяцу", callback_data=personal_month_callback(profile.id, period)),
                InlineKeyboardButton(text="Открыть месяц записи", callback_data=personal_month_callback(profile.id, note["period"])),
            ]]
            if note["same_number"] and period <= current:
                source = note["period"].replace("-", "")
                buttons.append([InlineKeyboardButton(
                    text="Сравнить и записать итог",
                    callback_data=f"{personal_month_callback(profile.id, period)}:compare{source}",
                )])
            await message.answer(
                f"{label}\n\n{_month_reference_body(note)}\n\n{note['question']}",
                parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            )
            return
        if period is None or period > current:
            raise ValueError("Запись доступна за текущий или прошедший месяц.")
        if action.startswith("compare"):
            source = action.removeprefix("compare")
            month = next(item for item in months if item["period"] == period)
            comparison = await personal_month_comparison_source(session, profile, f"{source[:4]}-{source[4:]}", month)
            if comparison is None:
                raise ValueError("Эта запись для сравнения недоступна.")
        if action.startswith(("draft", "add")):
            await _close_journal_editor(state)
            await _use_month_day(callback, message, session, profile, period, action, now)
            return
        if action.startswith("day"):
            await _show_month_days(callback, message, session, profile, period, action, now)
            return
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    entry = await session.get(MonthNote, (profile.id, period))
    await state.set_data({"profile_id": profile.id, "period": period, "revision": entry.revision if entry else None})
    await state.set_state(PersonalMonthStates.writing)
    await callback.answer()
    if comparison:
        current_text = f"Текущая запись\n{entry.text}\n\n" if entry else ""
        current_practice = ""
        if (comparison["practice"] or {}).get("action") != month["action"]:
            current_practice = f"Задание этого месяца\n{month['action']}\n\n"
        await message.answer(
            f"Сравнение за {month['label']}\n\n{_month_reference_body(comparison)}\n\n"
            f"{current_text}{current_practice}{comparison['question']}\n\n"
            f"Напиши свой итог одним сообщением, до {PERSONAL_MONTH_NOTE_LIMIT} символов. /cancel отменяет запись.",
            parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return
    await message.answer(f"Напиши итог одним сообщением, до {PERSONAL_MONTH_NOTE_LIMIT} символов. /cancel отменяет запись.")


async def save_chat_personal_month(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Сохраняет итог в том же дневнике, который открывает Mini App."""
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
    if field := data.get("year_field"):
        note = (message.text or "").strip()
        values = {"summary": data["summary"], "next_step": data["next_step"]}
        values[field] = "" if note == "-" else note
        try:
            await save_personal_year_reflection(session, profile, int(data["period"][:4]), **values,
                                                revision=data["revision"])
        except PersonalYearReflectionConflict as exc:
            await state.clear()
            await message.answer(str(exc), protect_content=True)
        except ValueError as exc:
            await message.answer(str(exc))
            return
        else:
            await session.commit()
            await state.clear()
            await message.answer("Итог года сохранён.")
        await _show_personal_year(message, session, profile, data["period"], now=datetime.now(UTC))
        return
    try:
        await save_personal_month_note(session, profile, data["period"], message.text or "", data["revision"])
    except PersonalMonthNoteConflict as exc:
        await state.clear()
        await message.answer(str(exc))
        await _show_month(message, session, profile, data["period"])
        return
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await session.commit()
    await state.clear()
    await message.answer("Запись сохранена.")
    await _show_month(message, session, profile, data["period"])


def build_router() -> Router:
    """Регистрирует доступ к личному месяцу и запись наблюдения."""
    router = Router(name="personal_month")
    router.message.register(open_personal_month, Command("month"))
    router.message.register(open_personal_month, F.text == BTN_PERSONAL_MONTH)
    router.message.register(open_personal_month, is_personal_month_question)
    router.callback_query.register(personal_month_action, F.data.startswith(CALLBACK_PREFIX))
    router.message.register(save_chat_personal_month, PersonalMonthStates.writing, is_profile_reply)
    router.message.register(save_chat_personal_month, PersonalMonthStates.writing_year, is_profile_reply)
    return router
