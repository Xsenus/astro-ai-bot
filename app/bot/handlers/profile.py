"""Русский комментарий: модуль `app/bot/handlers/profile.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import re
from datetime import date, time
from html import escape
from secrets import token_urlsafe

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, User, WebAppInfo
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.customer_help import customer_help
from app.bot.handlers.common import is_profile_reply, is_shared_chat
from app.bot.handlers.mini_practice import mini_practice_button
from app.bot.handlers.report_trials import send_trial_on_new_profile
from app.bot.handlers.reports import send_products_menu
from app.bot.keyboards.main import BTN_MINI_REPORT, main_menu_keyboard
from app.bot.states.birth_profile import BirthProfileStates
from app.config import settings
from app.services.astro.local_birth_time import BirthTimeSelectionError, format_utc_offset
from app.services.astro.locations import PlaceSelectionError
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.reports.chart_figure import has_natal_chart
from app.services.reports.practice_links import miniapp_mini_chart_url, miniapp_report_picker_url
from app.utils.dates import (
    DATE_INPUT_HINT, TIME_INPUT_HINT, BirthInputError, ValidationError,
    parse_birth_date, parse_birth_time, parse_birth_time_with_offset, split_birth_details, validate_city, validate_name,
)


NAME_PROMPT = (
    "Шаг 1 из 4 · Имя\nКак тебя зовут? Напиши имя для отчёта, например Анна.\n\n"
    "Чтобы вернуться в меню, отправь /cancel."
)
_BIRTH_INPUT_QUESTION = re.compile(
    r"\b(?:в\s+каком\s+формате|как\s+(?:(?:мне|правильно)\s+)*(?:ввести|вводить|указать|вписать|записать)|"
    r"не\s+(?:получа\w*|принима\w*|сохраня\w*|распозна\w*|понима\w*))\b",
    re.IGNORECASE,
)
_BIRTH_INPUT_FIELD = re.compile(r"\b(дат[ауые]|время|времени)\s+рождения\b", re.IGNORECASE)


async def answer_birth_input_help(message: Message, *, filling_profile: bool = False) -> bool:
    """Показывает подсказку к формату, оставляя текущий шаг анкеты открытым."""
    text = (message.text or "")[:1000]
    field = _BIRTH_INPUT_FIELD.search(text)
    if field is None or not _BIRTH_INPUT_QUESTION.search(text):
        return False
    if field[1].lower().startswith("дат"):
        answer = f"Введи день, месяц и год рождения. {DATE_INPUT_HINT}"
    else:
        answer = f"Введи местное время по часам города рождения. {TIME_INPUT_HINT}"
        if settings.astro_ephemeris_enabled:
            answer += " Если в записи есть смещение, можно вставить «08:45 UTC+03:00». Если время неизвестно, отправь «не знаю»."
    if not filling_profile:
        answer += "\n\nЧтобы открыть анкету, отправь /profile."
    await message.answer(answer, parse_mode=None)
    return True


async def start_profile_collection(
    message: Message, state: FSMContext, *, adding_profile: bool = False, trial_product_id: int | None = None,
    trial_focus: str | None = None,
):
    """Русский комментарий: функция `start_profile_collection` в `app/bot/handlers/profile.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await state.clear()
    if is_shared_chat(message):
        await message.answer("Заполни анкету в личном чате с ботом.")
        return
    await state.set_state(BirthProfileStates.name)
    if trial_product_id is not None:
        await state.update_data(trial_product_id=trial_product_id, trial_focus=trial_focus)
    await message.answer(
        "Шаг 1 из 4 · Имя\nЧьё имя указать в новой анкете?" if adding_profile else NAME_PROMPT,
        reply_markup=main_menu_keyboard(),
    )


async def birth_name(message: Message, state: FSMContext):
    """Русский комментарий: функция `birth_name` в `app/bot/handlers/profile.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    text = (message.text or "").strip()
    if reply := customer_help(text):
        await message.answer(f"{reply}\n\nЧтобы продолжить анкету, напиши имя или псевдоним.", parse_mode=None)
        return
    if "?" in text or re.match(r"^\d{1,4}[./-]\d", text):
        await message.answer("Сначала укажи имя или псевдоним. Дату я спрошу на следующем шаге. Помощь — /support.")
        return
    try:
        name = validate_name(message.text or "")
    except ValidationError as exc:
        await message.answer(str(exc))
        return
    await state.update_data(name=name)
    await state.set_state(BirthProfileStates.birth_date)
    await message.answer(
        f"Шаг 2 из 4 · Дата рождения\n{DATE_INPUT_HINT}\n\n"
        "Можно отправить данные одной строкой «10.07.1992 · 08:45 · Новосибирск» "
        "или отдельными строками с подписями «Дата рождения», «Время рождения» и «Место рождения». "
        "Если времени под рукой нет, достаточно даты и города."
    )


async def birth_date(message: Message, state: FSMContext, session: AsyncSession | None = None, bot_id: int | None = None):
    """Русский комментарий: функция `birth_date` в `app/bot/handlers/profile.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if await answer_birth_input_help(message, filling_profile=True):
        return
    clock = city = None
    try:
        day, clock, city = split_birth_details(message.text or "")
        parsed = parse_birth_date(day)
    except BirthInputError as exc:
        await state.update_data(
            combined_birth_time=clock if exc.suggestions else None,
            combined_birth_city=city if exc.suggestions else None,
            show_birth_details=bool(city and exc.suggestions),
        )
        await _ask_birth_input_choice(message, state, exc)
        return
    await state.update_data(combined_birth_city=city, show_birth_details=bool(city))
    await _accept_birth_date(message, state, parsed, clock=clock, session=session, bot_id=bot_id, tg_user=message.from_user)


async def _accept_birth_date(
    message: Message, state: FSMContext, parsed: date, *, clock: str | None = None,
    session: AsyncSession | None = None, bot_id: int | None = None, tg_user: User | None = None,
):
    """Сохраняет дату и продолжает анкету с учётом вставленного времени."""
    await state.update_data(birth_date=parsed.strftime("%d.%m.%Y"), birth_input_choice=None,
                            combined_birth_time=None, birth_offset_token=None)
    await state.set_state(BirthProfileStates.birth_time)
    summary = f"Дата рождения · {parsed:%d.%m.%Y}"
    if city := (await state.get_data()).get("combined_birth_city"):
        summary += f"\nМесто рождения · {city}"
    if clock is not None:
        try:
            local_time, offset = parse_birth_time_with_offset(clock)
        except BirthInputError as exc:
            await _ask_birth_input_choice(message, state, exc, details=summary)
        else:
            await _accept_birth_time(message, state, local_time, session, bot_id, tg_user, accepted_date=parsed,
                                     qualified_clock=clock if offset is not None else None)
        return
    keyboard = await _birth_input_keyboard(state, ("не знаю",)) if settings.astro_ephemeris_enabled else None
    await message.answer(
        "Шаг 3 из 4 · Время рождения\n" + TIME_INPUT_HINT + f"\n\n{summary}",
        reply_markup=keyboard, parse_mode=None,
    )


async def birth_time(message: Message, state: FSMContext, session: AsyncSession | None = None, bot_id: int | None = None):
    """Русский комментарий: функция `birth_time` в `app/bot/handlers/profile.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if await answer_birth_input_help(message, filling_profile=True):
        return
    try:
        parsed, offset = parse_birth_time_with_offset(message.text or "")
    except BirthInputError as exc:
        await state.update_data(birth_offset_token=None)
        await _ask_birth_input_choice(message, state, exc)
        return
    await _accept_birth_time(message, state, parsed, session, bot_id, message.from_user,
                             qualified_clock=message.text if offset is not None else None)


async def _accept_birth_time(
    message: Message, state: FSMContext, parsed: time | None,
    session: AsyncSession | None, bot_id: int | None, tg_user: User | None,
    *, accepted_date: date | None = None, qualified_clock: str | None = None,
):
    """Показывает следующий шаг и при необходимости повторяет проверку места."""
    await state.update_data(birth_input_choice=None)
    if parsed is None and not settings.astro_ephemeris_enabled:
        await message.answer("Для разбора нужно время рождения. Посмотри его в документах или уточни у близких. К анкете можно вернуться позже через /profile.")
        return
    if qualified_clock and not settings.astro_ephemeris_enabled:
        await message.answer("Укажи местное время в часах и минутах. В этом режиме проверить смещение UTC нельзя.")
        return
    await state.update_data(
        birth_time=(qualified_clock or parsed.strftime("%H:%M")) if parsed else None, birth_offset_token=None,
    )
    data = await state.get_data()
    pasted_city = data.get("combined_birth_city")
    city = pasted_city or data.get("birth_retry_city")
    if city and session is not None and bot_id is not None:
        await state.update_data(combined_birth_city=None, birth_place_options=[])
        await state.set_state(BirthProfileStates.birth_city)
        await _complete_birth_profile(
            message, state, session, bot_id, tg_user, data, city,
            geonames_id=None if pasted_city else data.get("birth_retry_city_id"),
        )
        return
    await state.set_state(BirthProfileStates.birth_city)
    accepted_time = f"Местное время · {parsed:%H:%M}" if parsed is not None else "Время рождения неизвестно"
    if accepted_date is not None:
        accepted_time = f"Дата рождения · {accepted_date:%d.%m.%Y}\n{accepted_time}"
    await message.answer(
        "Шаг 4 из 4 · Место рождения\nНапиши город, посёлок или село. "
        "Регион можно добавить через запятую, например «Палех, Ивановская область».\n\n"
        + accepted_time
    )


async def _ask_birth_input_choice(message: Message, state: FSMContext, error: BirthInputError, *, details: str = ""):
    """Предлагает только варианты, проверенные парсером для текущего шага."""
    values = error.suggestions
    prompt = str(error)
    if not values and error.field == "birth_time" and settings.astro_ephemeris_enabled:
        values = ("не знаю",)
        prompt += " Если точное время неизвестно, нажми «Не знаю время»."
    if details:
        prompt += f"\n\n{details}"
    if not values:
        await state.update_data(birth_input_choice=None)
        await message.answer(prompt, parse_mode=None)
        return
    await message.answer(prompt, reply_markup=await _birth_input_keyboard(state, values), parse_mode=None)


async def _birth_input_keyboard(state: FSMContext, values: tuple[str, ...]) -> InlineKeyboardMarkup:
    """Создаёт кнопки, привязанные к текущему шагу анкеты."""
    token = token_urlsafe(6)
    await state.update_data(birth_input_choice={
        "token": token, "step": await state.get_state(), "values": list(values),
    })
    buttons = [
        InlineKeyboardButton(text="Не знаю время" if value == "не знаю" else value, callback_data=f"birth_input:{token}:{index}")
        for index, value in enumerate(values)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[start:start + 2] for start in range(0, len(buttons), 2)])


async def birth_input_selected(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int):
    """Применяет актуальное уточнение к той же анкете в личном чате."""
    draft = await state.get_data()
    choice = draft.get("birth_input_choice") or {}
    _, _, payload = (callback.data or "").partition(":")
    token, _, option = payload.partition(":")
    values = choice.get("values", [])
    step = await state.get_state()
    message = callback.message
    if (
        not isinstance(message, Message) or is_shared_chat(message) or token != choice.get("token")
        or step != choice.get("step") or option not in {str(index) for index in range(len(values))}
    ):
        await callback.answer("Выбор устарел. Введи дату или время заново.", show_alert=True)
        return
    value = values[int(option)]
    await callback.answer()
    if step == BirthProfileStates.birth_date.state:
        await _accept_birth_date(message, state, parse_birth_date(value), clock=draft.get("combined_birth_time"),
                                 session=session, bot_id=bot_id, tg_user=callback.from_user)
    else:
        await _accept_birth_time(message, state, parse_birth_time(value), session, bot_id, callback.from_user)


async def birth_city(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    bot_id: int,
):
    """Русский комментарий: функция `birth_city` в `app/bot/handlers/profile.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        city = validate_city(message.text or "")
    except ValidationError as exc:
        await message.answer(str(exc))
        return

    data = await state.get_data()
    await _complete_birth_profile(
        message, state, session, bot_id, message.from_user, data, city,
    )


async def birth_city_selected(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int):
    """Продолжает анкету с городом, выбранным среди предложенных для неё вариантов."""
    data = await state.get_data()
    _, _, raw_id = (callback.data or "").partition(":")
    if not raw_id.isascii() or not raw_id.isdecimal() or int(raw_id) not in data.get("birth_place_options", []):
        await callback.answer("Выбор устарел. Введи город заново.", show_alert=True)
        return
    await state.update_data(birth_place_options=[])
    await callback.answer()
    await _complete_birth_profile(
        callback.message, state, session, bot_id, callback.from_user, data,
        data["birth_place_query"], geonames_id=int(raw_id),
    )


async def birth_offset_selected(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot_id: int):
    """Продолжает анкету после выбора смещения или перехода к исправлению времени."""
    parts = (callback.data or "").split(":")
    data = await state.get_data()
    if len(parts) != 3 or parts[1] != data.get("birth_offset_token"):
        await expired_birth_offset(callback)
        return
    choice = parts[2]
    if choice not in {"edit", "unknown"} and choice not in data.get("birth_offset_choices", []):
        await expired_birth_offset(callback)
        return
    await state.update_data(birth_offset_token=None)
    await callback.answer()
    if choice == "edit":
        await state.set_state(BirthProfileStates.birth_time)
        await callback.message.answer("Напиши часы и минуты рождения, например 03:30.")
        return
    offset = None if choice == "unknown" else int(choice)
    if offset is None:
        await state.update_data(birth_time=None)
        data = await state.get_data()
    await _complete_birth_profile(
        callback.message, state, session, bot_id, callback.from_user, data,
        data["birth_retry_city"], geonames_id=data.get("birth_retry_city_id"), offset_seconds=offset,
    )


async def expired_birth_offset(callback: CallbackQuery):
    """Закрывает устаревшую кнопку уточнения времени."""
    await callback.answer("Этот выбор уже закрыт. Анкету можно открыть через /profile.", show_alert=True)


async def _complete_birth_profile(
    message: Message, state: FSMContext, session: AsyncSession, bot_id: int, tg_user: User | None,
    data: dict, city: str, *, geonames_id: int | None = None, offset_seconds: int | None = None,
):
    """Сохраняет проверенную анкету и показывает бесплатный отчёт или выбор города."""
    if not tg_user:
        await message.answer("Не получилось определить Telegram-пользователя. Попробуй ещё раз командой /start.")
        await state.clear()
        return

    flow = BotFlowService(session)
    user = await flow.upsert_user(
        bot_id=bot_id,
        telegram_user=TelegramUserData(
            telegram_id=tg_user.id,
            username=tg_user.username,
            first_name=tg_user.first_name,
            last_name=tg_user.last_name,
        ),
    )
    trial_product_id = data.get("trial_product_id")
    payload = BirthProfileInput(
        name=data["name"], birth_date=data["birth_date"], birth_time=data["birth_time"],
        birth_city=city, geonames_id=geonames_id, birth_utc_offset_seconds=offset_seconds,
    )
    try:
        if trial_product_id is not None:
            profile = await flow.create_birth_profile(bot_id, user.id, payload)
        else:
            result = await flow.create_birth_profile_and_mini_report(bot_id, user, payload)
            profile = result.profile
    except PlaceSelectionError as exc:
        await state.update_data(
            birth_place_query=city, birth_place_options=[p.geonames_id for p in exc.choices],
            birth_retry_city=None, birth_retry_city_id=None,
        )
        await state.set_state(BirthProfileStates.birth_city)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=place.telegram_label, callback_data=f"place:{place.geonames_id}")]
            for place in exc.choices
        ]) if exc.choices else None
        await message.answer(str(exc), reply_markup=keyboard)
        return
    except BirthTimeSelectionError as exc:
        await state.update_data(birth_retry_city=city, birth_retry_city_id=geonames_id)
        if not exc.choices:
            step = BirthProfileStates.birth_date if exc.field == "birth_date" else BirthProfileStates.birth_time
            await state.set_state(step)
            await message.answer(str(exc))
            return

        local_clock, _ = parse_birth_time_with_offset(data["birth_time"])
        token = token_urlsafe(6)
        await state.update_data(
            birth_offset_token=token, birth_offset_choices=[str(choice.seconds) for choice in exc.choices],
            birth_time=local_clock.strftime("%H:%M"),
        )
        await state.set_state(BirthProfileStates.birth_offset)
        rows = [[InlineKeyboardButton(
            text=choice.label, callback_data=f"birth_offset:{token}:{choice.seconds}",
        )] for choice in exc.choices]
        rows.append([InlineKeyboardButton(text="Ввести другое время", callback_data=f"birth_offset:{token}:edit")])
        rows.append([InlineKeyboardButton(text="Не знаю смещение", callback_data=f"birth_offset:{token}:unknown")])
        await message.answer(str(exc), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return
    except Exception:
        await message.answer("Не получилось завершить действие. Попробуй ещё раз или напиши в поддержку.")
        await state.clear()
        raise

    await state.clear()
    details = ""
    if data.get("show_birth_details"):
        clock = profile.birth_time.strftime("%H:%M") if profile.birth_time else "время неизвестно"
        if profile.birth_utc_offset_seconds is not None:
            clock += f" ({format_utc_offset(profile.birth_utc_offset_seconds)})"
        details = f"\n\n{profile.birth_date:%d.%m.%Y} · {clock} · {profile.birth_city}"
    if trial_product_id is not None:
        await message.answer("Анкета сохранена." + details, parse_mode=None)
        await send_trial_on_new_profile(
            message, session, trial_product_id, profile, focus=data.get("trial_focus") or data.get("trial_finance_focus"),
            state=state, user=user,
        )
        return
    await message.answer("Спасибо! Данные сохранены. Вот твой бесплатный мини-разбор." + details, parse_mode=None)
    mini_text = result.report.content_text or "Мини-разбор готов ✨"
    rows = []
    if result.report.content_text:
        rows.append([mini_practice_button(result.report.id)])
        if has_natal_chart(result.report.chart_data) and (url := miniapp_mini_chart_url(bot_id, result.report.id)):
            rows.append([InlineKeyboardButton(text="Разобрать карту", web_app=WebAppInfo(url=url))])
        if settings.astro_ephemeris_enabled and (url := miniapp_report_picker_url(bot_id, profile_id=result.profile.id)):
            rows.append([InlineKeyboardButton(text="Сравнить полные отчёты", web_app=WebAppInfo(url=url))])
    markup = InlineKeyboardMarkup(inline_keyboard=rows) if rows else None
    await message.answer(format_mini_report(mini_text), parse_mode="HTML", reply_markup=markup)
    await send_products_menu(message, session=session, bot_id=bot_id)


def format_mini_report(content: str) -> str:
    """Показывает заголовки мини-разбора средствами Telegram и экранирует пользовательский ввод."""
    lines = []
    for raw_line in content[:3000].splitlines():
        line = raw_line.strip()
        if re.match(r"^#{1,6}\s+", line):
            title = line.lstrip("#").strip()
            if title == "Мягкий CTA купить полный отчёт":
                title = "Если хочется продолжить"
            lines.append(f"<b>{escape(title)}</b>")
        else:
            line = re.sub(r"^Мягкий дисклеймер:\s*", "Об отчёте. ", line, flags=re.IGNORECASE)
            lines.append(escape(line))
    return "\n".join(lines) + ("…" if len(content) > 3000 else "")


async def cancel_profile(message: Message, state: FSMContext):
    """Возвращает в меню и прекращает сбор незавершённой анкеты."""
    await state.clear()
    await message.answer("Ты в главном меню. Чтобы заполнить анкету заново, выбери мини-отчёт.", reply_markup=main_menu_keyboard())


def build_router() -> Router:
    """Русский комментарий: функция `build_router` в `app/bot/handlers/profile.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = Router(name="profile")
    router.message.register(start_profile_collection, Command("profile"))
    router.message.register(cancel_profile, Command("cancel"))
    router.message.register(start_profile_collection, F.text == BTN_MINI_REPORT)
    router.message.register(birth_name, BirthProfileStates.name, is_profile_reply)
    router.message.register(birth_date, BirthProfileStates.birth_date, is_profile_reply)
    router.message.register(birth_time, BirthProfileStates.birth_time, is_profile_reply)
    router.message.register(birth_time, BirthProfileStates.birth_offset, is_profile_reply)
    router.message.register(birth_city, BirthProfileStates.birth_city, is_profile_reply)
    router.callback_query.register(birth_city_selected, BirthProfileStates.birth_city, F.data.startswith("place:"))
    router.callback_query.register(birth_input_selected, F.data.startswith("birth_input:"))
    router.callback_query.register(
        birth_offset_selected, BirthProfileStates.birth_offset, F.data.startswith("birth_offset:"),
    )
    router.callback_query.register(expired_birth_offset, F.data.startswith("birth_offset:"))
    return router


router = build_router()
