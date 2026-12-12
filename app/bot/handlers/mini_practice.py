"""Открывает упражнение из мини-разбора и сверку на седьмой день в личном чате."""

import re
from datetime import date

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
    WebAppInfo,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import birth_profile_label, get_bot, is_profile_reply, is_shared_chat
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository
from app.services.reports.mini_practice import (
    MINI_FIELD_LIMIT,
    MINI_START_MINUTES_LIMIT,
    MINI_WEEK_FILENAME,
    MINI_WEEK_START_PREFIX,
    MiniPractice,
    load_mini_practice,
    mini_attempt_at,
    mini_attempt_history,
    mini_practice_calendar,
    mini_practice_callback,
    repeat_mini_practice,
    save_mini_practice,
    set_mini_practice_reminder,
    start_mini_practice,
)
from app.services.reports.practice_links import miniapp_report_picker_url

ATTEMPT_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
ACTION = re.compile(
    rf"mweek:([1-9][0-9]{{0,9}})(?::({ATTEMPT_DATE}))?"
    r"(?::(?:(start|repeat|calendar|remind|mute|[012]|time[01])|history:([0-9]{1,6})))?"
)
PAGE = re.compile(r"mweek:pick:([0-9]{1,9})")
MINUTES = re.compile(r"([0-9]{1,4})(?:\s*мин(?:ут[аы]?)?\.?)?", re.IGNORECASE)
UNAVAILABLE = "Проба недоступна. Открой /week в личном чате с ботом."
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)
PROFILES_PER_PAGE = 6


class MiniPracticeStates(StatesGroup):
    """Запоминает поле и версию, которую пользователь собирается изменить."""

    writing = State()


def mini_practice_button(report_id: int) -> InlineKeyboardButton:
    """Открывает недельное упражнение из готового мини-разбора."""
    return InlineKeyboardButton(text="Проба на 7 дней", callback_data=mini_practice_callback(report_id))


def _saved_timings(data: dict) -> list[str]:
    """Показывает внесённые минуты, в том числе ноль, и готовую разницу."""
    lines = [f"{item['label']} · {item['value']} мин" for item in data["timings"] if item["value"] is not None]
    if data["comparison"]:
        lines.append(data["comparison"])
    return lines


async def _owned(session: AsyncSession, *, bot_id: int, actor: int, report_id: int, write: bool = False) -> MiniPractice | None:
    """Проверяет владельца по Telegram и загружает его упражнение."""
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=actor)
    return await load_mini_practice(session, bot_id=bot_id, user=user, report_id=report_id, for_update=write)


async def _show(message: Message, practice: MiniPractice) -> None:
    """Показывает даты и ответы, которые видны только владельцу в личном чате."""
    data = practice.payload()
    report_key = mini_practice_callback(practice.report.id)
    key = mini_practice_callback(practice.report.id, data["starts_on"])
    rows = []
    lines = [f"{data['title']} · {practice.profile.name}", data["action"]]
    if data["starts_on"]:
        start = date.fromisoformat(data["starts_on"]).strftime("%d.%m.%Y")
        review = date.fromisoformat(data["review_on"]).strftime("%d.%m.%Y")
        lines.append(f"Начало · {start}\nИтоговая сверка · {review}")
        for index, item in enumerate(data["fields"]):
            lines.append(f"{item['label']}\n{item['value'] or 'Пока без записи.'}")
            label = "Изменить" if item["value"] else "Записать"
            rows.append([InlineKeyboardButton(text=f"{label} · {item['label']}", callback_data=f"{key}:{index}")])
        lines.extend(_saved_timings(data))
        rows.append([
            InlineKeyboardButton(text=label, callback_data=f"{key}:time{index}")
            for index, label in enumerate(("Минуты · обычный", "Минуты · новый"))
        ])
        if data["can_compare_reports"] and (url := miniapp_report_picker_url(practice.report.bot_id, profile_id=practice.profile.id)):
            rows.append([InlineKeyboardButton(text="Сравнить полные отчёты", web_app=WebAppInfo(url=url))])
        rows.append([InlineKeyboardButton(text="Дата сверки в календарь (.ics)", callback_data=f"{key}:calendar")])
        reminder = data["reminder"]
        if reminder["enabled"] or reminder["available"]:
            if reminder["enabled"]:
                label, action = "Отключить напоминание", "mute"
                lines.append(f"Напоминание включено · {review}, после {reminder['from_hour']:02}:00 ({reminder['timezone']}).")
            else:
                label, action = "Напомнить в Telegram", "remind"
                lines.append(f"Можно включить одно напоминание на день сверки после {reminder['from_hour']:02}:00 по времени анкеты.")
            rows.append([InlineKeyboardButton(text=label, callback_data=f"{key}:{action}")])
        if data["can_repeat"]:
            rows.append([InlineKeyboardButton(text="Начать новую неделю", callback_data=f"{key}:repeat")])
        if data["history_count"]:
            rows.append([InlineKeyboardButton(text="История проб", callback_data=f"{report_key}:history:0")])
    else:
        rows.append([InlineKeyboardButton(text="Начать пробу", callback_data=f"{key}:start")])
    rows.append([InlineKeyboardButton(text="Выбрать анкету", callback_data="mweek:pick:0")])
    await message.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                         parse_mode=None, protect_content=True, link_preview_options=NO_PREVIEW)


async def _show_archived(message: Message, practice: MiniPractice, attempt: dict, *, page: int | None = None,
                         has_older: bool = False) -> None:
    """Показывает одну прошлую попытку с переходом к соседним датам."""
    key = mini_practice_callback(practice.report.id)
    first = date.fromisoformat(attempt["starts_on"]).strftime("%d.%m.%Y")
    review = date.fromisoformat(attempt["review_on"]).strftime("%d.%m.%Y")
    lines = [f"Прошлая проба · {practice.profile.name}", f"Начало · {first}\nСверка · {review}"]
    lines.extend(f"{item['label']}\n{item['value'] or 'Без записи.'}" for item in attempt["fields"])
    lines.extend(_saved_timings(attempt))
    rows = []
    navigation = []
    if page:
        navigation.append(InlineKeyboardButton(text="← Новее", callback_data=f"{key}:history:{page - 1}"))
    if has_older and page is not None:
        navigation.append(InlineKeyboardButton(text="Раньше →", callback_data=f"{key}:history:{page + 1}"))
    if navigation:
        rows.append(navigation)
    if page is None:
        rows.append([InlineKeyboardButton(text="История проб", callback_data=f"{key}:history:0")])
    rows.append([InlineKeyboardButton(text="К текущей пробе", callback_data=key)])
    await message.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                         parse_mode=None, protect_content=True, link_preview_options=NO_PREVIEW)


async def _choices(message: Message, session: AsyncSession, bot_id: int, actor: int, page: int = 0) -> None:
    """Показывает только анкеты владельца с готовым мини-разбором."""
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=actor)
    if not user or user.is_anonymized:
        await message.answer("Сначала заполни анкету и открой мини-разбор через /profile.")
        return
    records = await ReportRepository(session).mini_report_choices(
        bot_id=bot_id, user_id=user.id, limit=PROFILES_PER_PAGE + 1, offset=page * PROFILES_PER_PAGE,
    )
    if not records:
        await message.answer("Подходящих мини-разборов нет. Анкету можно добавить через /profile.")
        return
    rows = [[InlineKeyboardButton(text=birth_profile_label(profile, compact=True), callback_data=f"mweek:{report_id}")]
            for report_id, profile in records[:PROFILES_PER_PAGE]]
    navigation = []
    if page:
        navigation.append(InlineKeyboardButton(text="← Назад", callback_data=f"mweek:pick:{page - 1}"))
    if len(records) > PROFILES_PER_PAGE:
        navigation.append(InlineKeyboardButton(text="Ещё →", callback_data=f"mweek:pick:{page + 1}"))
    if navigation:
        rows.append(navigation)
    await message.answer("Выбери анкету для пробной недели.", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                         protect_content=True)


async def mini_week(message: Message, state: FSMContext, session: AsyncSession, bot_id: int) -> None:
    """Открывает сохранённые мини-разборы по команде /week."""
    if is_shared_chat(message) or not message.from_user:
        await message.answer(UNAVAILABLE)
        return
    if await state.get_state() == MiniPracticeStates.writing.state:
        await state.clear()
    await _choices(message, session, bot_id, message.from_user.id)


async def linked_mini_week(message: Message, state: FSMContext, session: AsyncSession, bot_id: int, locator: str) -> None:
    """Открывает неделю из календарного события после проверки владельца."""
    match = re.fullmatch(rf"{MINI_WEEK_START_PREFIX}([1-9][0-9]{{0,9}})(?:_({ATTEMPT_DATE}))?", locator)
    if is_shared_chat(message) or not message.from_user or not match or int(match[1]) > 2_147_483_647:
        await message.answer(UNAVAILABLE)
        return
    if await state.get_state() == MiniPracticeStates.writing.state:
        await state.clear()
    practice = await _owned(session, bot_id=bot_id, actor=message.from_user.id, report_id=int(match[1]))
    if not practice:
        await message.answer(UNAVAILABLE)
        return
    if match[2] and (archived := mini_attempt_at(practice, match[2])):
        await _show_archived(message, practice, archived)
    elif not match[2] or (practice.progress and practice.progress.starts_on
                          and practice.progress.starts_on.isoformat() == match[2]):
        await _show(message, practice)
    else:
        await message.answer(UNAVAILABLE)


async def mini_week_action(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int) -> None:
    """Открывает упражнение, начинает неделю или готовит одно поле для ответа."""
    message, data = callback.message, callback.data or ""
    if not isinstance(message, Message) or is_shared_chat(message):
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    actor = callback.from_user.id
    if await state.get_state() == MiniPracticeStates.writing.state:
        await state.clear()
    if page := PAGE.fullmatch(data):
        await callback.answer()
        await _choices(message, session, bot_id, actor, int(page[1]))
        return
    match = ACTION.fullmatch(data)
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    report_id, token, action, history_page = int(match[1]), match[2], match[3], match[4]
    practice = await _owned(session, bot_id=bot_id, actor=actor, report_id=report_id,
                            write=action in {"start", "repeat", "remind", "mute"})
    if not practice:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    if history_page is not None:
        history = mini_attempt_history(practice, int(history_page), page_size=1)
        if not history["attempts"]:
            await callback.answer("История проб пока пуста.", show_alert=True)
            return
        await callback.answer()
        await _show_archived(message, practice, history["attempts"][0], page=history["page"],
                             has_older=history["has_older"])
        return
    starts = practice.progress.starts_on if practice.progress else None
    if token and (not starts or starts.isoformat() != token):
        if action is None and (archived := mini_attempt_at(practice, token)):
            await callback.answer()
            await _show_archived(message, practice, archived)
        else:
            await callback.answer("Эта кнопка относится к прежней неделе. Открой текущую пробу через /week.", show_alert=True)
        return
    if action and ((action in {"0", "1", "2", "time0", "time1", "calendar", "repeat"} and not starts)
                   or (not token and practice.plan.steps[0].get("repeat_on"))):
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    if action == "repeat":
        try:
            repeat_mini_practice(session, practice, practice.plan.key)
        except ValueError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        await session.commit()
        await callback.answer("Новая неделя началась. Предыдущая в истории проб.")
        await _show(message, practice)
        return
    if action in {"remind", "mute"}:
        try:
            set_mini_practice_reminder(practice, enabled=action == "remind", key=practice.plan.key)
        except ValueError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        await session.commit()
        await callback.answer("Напоминание включено." if action == "remind" else "Напоминание отключено.")
        await _show(message, practice)
        return
    await callback.answer()
    if action == "calendar":
        bot = await get_bot(session, bot_id)
        calendar = mini_practice_calendar(practice, bot.telegram_username)
        await message.answer_document(BufferedInputFile(calendar.body, filename=MINI_WEEK_FILENAME), protect_content=True)
        return
    if action == "start":
        start_mini_practice(session, practice, practice.plan.key)
        await session.commit()
    elif action is not None:
        timing = action.startswith("time")
        index = int(action[-1])
        data = practice.payload()
        await state.set_data({"report_id": report_id, "plan_key": practice.plan.key, "index": index,
                              "revision": data["revision"], "timing": timing})
        await state.set_state(MiniPracticeStates.writing)
        field = data["timings" if timing else "fields"][index]
        limit = (f"От 0 до {MINI_START_MINUTES_LIMIT} минут. Укажи 0, если начал сразу."
                 if timing else f"До {MINI_FIELD_LIMIT} символов.")
        await message.answer(f"{field['label']}\n{field['prompt']}\n\n{limit} «-» очищает поле. /cancel отменяет ввод.",
                             parse_mode=None, protect_content=True, link_preview_options=NO_PREVIEW)
        return
    await _show(message, practice)


async def write_mini_week(message: Message, state: FSMContext, session: AsyncSession, bot_id: int) -> None:
    """Сохраняет одно поле и защищает от перезаписи ответа из другого окна."""
    if is_shared_chat(message) or not message.from_user:
        return
    data = await state.get_data()
    reply = (message.text or "").strip()
    minutes = None
    if data.get("timing") and reply != "-":
        match = MINUTES.fullmatch(reply)
        if not match or int(match[1]) > MINI_START_MINUTES_LIMIT:
            await message.answer(f"Укажи целое число минут от 0 до {MINI_START_MINUTES_LIMIT} или «-».", protect_content=True)
            return
        minutes = int(match[1])
    practice = await _owned(session, bot_id=bot_id, actor=message.from_user.id, report_id=data["report_id"], write=True)
    await state.clear()
    if not practice:
        await message.answer(UNAVAILABLE)
        return
    payload = practice.payload()
    answers = [item["value"] for item in payload["fields"]]
    start_minutes = None
    if data.get("timing"):
        start_minutes = [item["value"] for item in payload["timings"]]
        start_minutes[data["index"]] = minutes
    else:
        answers[data["index"]] = "" if reply == "-" else reply
    try:
        save_mini_practice(session, practice, data["plan_key"], answers, data["revision"], start_minutes=start_minutes)
    except ValueError as exc:
        await message.answer(str(exc), parse_mode=None)
        await _show(message, practice)
        return
    await session.commit()
    await _show(message, practice)


def build_router() -> Router:
    """Регистрирует пробную неделю, варианты анкеты и ввод личной записи."""
    router = Router(name="mini_practice")
    router.message.register(mini_week, Command("week"))
    router.callback_query.register(mini_week_action, F.data.startswith("mweek:"))
    router.message.register(write_mini_week, MiniPracticeStates.writing, is_profile_reply)
    return router
