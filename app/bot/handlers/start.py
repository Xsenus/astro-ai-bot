"""Русский комментарий: модуль `app/bot/handlers/start.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import re
from pathlib import Path
from urllib.parse import urlsplit

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import ensure_telegram_user, get_bot, is_shared_chat
from app.bot.handlers.mini_practice import linked_mini_week
from app.bot.handlers.my_reports import send_linked_chart_practice, send_linked_report_plan, send_my_reports
from app.bot.handlers.payments import send_linked_order_payment
from app.bot.handlers.personal_month import PERSONAL_MONTH_HOME, PersonalMonthStates, send_personal_month
from app.bot.handlers.practice_queue import practice_review_card
from app.bot.handlers.profile import NAME_PROMPT, start_profile_collection
from app.bot.handlers.report_months import ReportMonthStates, send_chat_report_month
from app.bot.handlers.report_trials import (
    eligible_trial_profiles, get_trial_product, show_trial_profiles, start_trial_profile_collection,
)
from app.bot.handlers.reports import send_products_menu
from app.bot.handlers.sky import SKY_NOW_ACTION, show_linked_sky, show_linked_transit
from app.bot.handlers.weekly_overview import WEEK_OVERVIEW
from app.bot.keyboards.main import BTN_SKY, main_menu_keyboard
from app.bot.states.birth_profile import BirthProfileStates
from app.config import settings
from app.models.saved_report_trial import SavedReportTrial
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.users import UserRepository
from app.services.payments.checkout_terms import purchase_terms_url
from app.services.reports.trial_focus import trial_focus_label
from app.services.reports.mini_practice import MINI_WEEK_START_PREFIX
from app.services.reports.practice_links import (
    MONTH_PLAN_START_PREFIX, ORDER_START_PREFIX, PLAN_START_PREFIX, REPORT_ASPECT_START_PREFIX, REPORT_HOUSE_START_PREFIX,
    REPORT_MONTH_START_PREFIX, SKY_START_PREFIX, SOLAR_START_PREFIX,
    TRANSIT_START_PREFIX, TRIAL_REVIEW_START_PREFIX, TRIAL_START_PREFIX, miniapp_saved_trials_url,
    practice_queue_callback,
)
from app.services.reports.practice_queue import telegram_practice_queue

DEFAULT_WELCOME = "Привет! Я помогу подготовить персональный астрологический мини-разбор по твоим данным рождения. Это займёт пару минут."
WELCOME_IMAGE = Path(__file__).resolve().parents[3] / "templates/assets/telegram/welcome.jpg"


async def send_linked_month_plan(message: Message, *, session: AsyncSession, bot_id: int, locator: str) -> None:
    """Открывает месячную практику после проверки владельца анкеты."""
    if is_shared_chat(message):
        await message.answer("Открой календарь в личном чате с ботом.")
        return
    match = re.fullmatch(fr"{MONTH_PLAN_START_PREFIX}([1-9][0-9]{{0,9}})_([1-9][0-9]{{3}})(0[1-9]|1[0-2])", locator)
    if not match or int(match[1]) > 2_147_483_647 or not message.from_user:
        await message.answer("Не получилось открыть эту дату.")
        return
    await send_personal_month(
        message, session=session, bot_id=bot_id, profile_id=int(match[1]), period=f"{match[2]}-{match[3]}",
    )


async def send_linked_report_month(message: Message, *, session: AsyncSession, bot_id: int, locator: str) -> None:
    """Проверяет право на отчёт и открывает весь план или выбранный месяц."""
    if is_shared_chat(message):
        await message.answer("Открой месяц отчёта в личном чате с ботом.")
        return
    match = re.fullmatch(
        fr"{REPORT_MONTH_START_PREFIX}([1-9][0-9]{{0,9}})(?:_([1-9][0-9]{{3}})(0[1-9]|1[0-2])"
        r"(_bday|_year|_review|_finish|_followup)?)?", locator,
    )
    if not match or int(match[1]) > 2_147_483_647 or not message.from_user:
        await message.answer("Не получилось открыть месяц отчёта.")
        return
    period = f"{match[2]}-{match[3]}" if match[2] else None
    await send_chat_report_month(message, session=session, bot_id=bot_id, telegram_id=message.from_user.id,
                                 report_id=int(match[1]), period=period, birthday=match[4] == "_bday",
                                 year_step=match[4] == "_year", quarter_review=match[4] == "_review",
                                 year_review=match[4] == "_finish", year_followup=match[4] == "_followup")


async def send_linked_trial(
    message: Message, state: FSMContext, session: AsyncSession, bot_id: int, locator: str,
) -> None:
    """Сохраняет выбор программы на пути из браузера в личный чат."""
    if is_shared_chat(message) or not message.from_user:
        await message.answer("Открой пробу в личном чате с ботом.")
        return
    match = re.fullmatch(fr"{TRIAL_START_PREFIX}([1-9][0-9]{{0,9}})(?:_([a-z]{{1,10}}))?", locator)
    product_id = int(match[1]) if match else 0
    focus = match[2] if match else None
    product = await get_trial_product(session, bot_id, product_id) if 0 < product_id <= 2_147_483_647 else None
    if product is None or (focus and not trial_focus_label(product.code, focus)):
        await message.answer("Эта проба недоступна. Выбери отчёт через /try.")
        return
    await state.clear()
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=message.from_user.id)
    if user and not user.is_anonymized:
        profiles = await eligible_trial_profiles(session, product, bot_id, user.id)
        if profiles:
            await show_trial_profiles(message, product, profiles, page=0, focus=focus)
            return
    await start_trial_profile_collection(message, state, product, focus=focus)


async def send_linked_trial_review(message: Message, session: AsyncSession, bot_id: int, locator: str) -> None:
    """Проверяет владельца пробы и открывает её сверку в Mini App."""
    if is_shared_chat(message) or not message.from_user:
        await message.answer("Открой ссылку в личном чате с ботом.")
        return
    match = re.fullmatch(fr"{TRIAL_REVIEW_START_PREFIX}([1-9][0-9]{{0,9}})", locator)
    trial_id = int(match[1]) if match else 0
    url = miniapp_saved_trials_url(bot_id, trial_id=trial_id) if 0 < trial_id <= 2_147_483_647 else None
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=message.from_user.id) if url else None
    if user and not user.is_anonymized:
        record = await session.scalar(select(SavedReportTrial.id).where(
            SavedReportTrial.id == trial_id, SavedReportTrial.user_id == user.id,
        ))
        if record is not None:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Открыть сверку", web_app=WebAppInfo(url=url)),
            ]])
            await message.answer("Сравни результат с первым наблюдением в своей пробе.",
                                 reply_markup=keyboard, protect_content=True)
            return
    await message.answer("Проба недоступна. Открой «Мои пробы» командой /my_trials.")


async def start(message: Message, state: FSMContext, bot_id: int, session: AsyncSession):
    """Русский комментарий: функция `start` в `app/bot/handlers/start.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    parts = (getattr(message, "text", None) or "").split(maxsplit=1)
    if len(parts) == 2 and parts[1].startswith(ORDER_START_PREFIX):
        await send_linked_order_payment(message, session, bot_id, parts[1])
        return
    if len(parts) == 2 and parts[1].startswith(TRIAL_START_PREFIX):
        await send_linked_trial(message, state, session, bot_id, parts[1])
        return
    if len(parts) == 2 and parts[1].startswith(TRIAL_REVIEW_START_PREFIX):
        await send_linked_trial_review(message, session, bot_id, parts[1])
        return
    if len(parts) == 2 and parts[1].startswith(SKY_START_PREFIX):
        await show_linked_sky(message, bot_id, parts[1])
        return
    if len(parts) == 2 and parts[1].startswith(TRANSIT_START_PREFIX):
        await show_linked_transit(message, session, bot_id, parts[1])
        return
    if len(parts) == 2 and parts[1].startswith(MINI_WEEK_START_PREFIX):
        await linked_mini_week(message, state, session, bot_id, parts[1])
        return
    if len(parts) == 2 and parts[1].startswith(MONTH_PLAN_START_PREFIX):
        if await state.get_state() in (PersonalMonthStates.writing.state, PersonalMonthStates.writing_year.state):
            await state.clear()
        await send_linked_month_plan(message, session=session, bot_id=bot_id, locator=parts[1])
        return
    if len(parts) == 2 and parts[1].startswith(REPORT_MONTH_START_PREFIX):
        if await state.get_state() == ReportMonthStates.note.state:
            await state.clear()
        await send_linked_report_month(message, session=session, bot_id=bot_id, locator=parts[1])
        return
    if len(parts) == 2 and parts[1].startswith((REPORT_ASPECT_START_PREFIX, REPORT_HOUSE_START_PREFIX)):
        await send_linked_chart_practice(message, session=session, bot_id=bot_id, locator=parts[1])
        return
    if len(parts) == 2 and parts[1].startswith((PLAN_START_PREFIX, SOLAR_START_PREFIX)):
        await send_linked_report_plan(message, state=state, session=session, bot_id=bot_id, locator=parts[1])
        return
    await state.clear()
    if is_shared_chat(message) or not message.from_user:
        await message.answer("Открой личный чат с ботом, чтобы заполнить анкету.")
        return
    bot = await get_bot(session, bot_id)
    user = await ensure_telegram_user(session, bot_id, message.from_user)
    rows = [[
        InlineKeyboardButton(text="🪐 Темы отчётов", callback_data="welcome:products"),
        InlineKeyboardButton(text="📄 Мои PDF", callback_data="welcome:reports"),
    ]]
    rows.append([
        InlineKeyboardButton(text="📖 Примеры PDF", callback_data="report_samples"),
        InlineKeyboardButton(text=BTN_SKY, callback_data=SKY_NOW_ACTION),
    ])
    if privacy := purchase_terms_url(getattr(bot, "privacy_url", None)):
        rows.append([InlineKeyboardButton(text="Как используются данные", url=privacy)])
    url = settings.miniapp_public_url.rstrip("/")
    endpoint = urlsplit(url)
    allowed_schemes = {"https", "http"} if settings.telegram_api_test_environment else {"https"}
    if endpoint.scheme in allowed_schemes and endpoint.hostname and getattr(message.chat, "type", "") == "private":
        rows.insert(0, [InlineKeyboardButton(text="✨ Моя карта", web_app=WebAppInfo(url=f"{url}/miniapp/{bot_id}"))])
    if not user.is_anonymized and await BirthProfileRepository(session).get_latest_for_user(bot_id=bot_id, user_id=user.id):
        await send_returning_welcome(message, session, bot_id, user.id, rows)
        return
    await state.set_state(BirthProfileStates.name)
    welcome = bot.welcome_text or DEFAULT_WELCOME
    shortcuts = InlineKeyboardMarkup(inline_keyboard=rows)
    photo = getattr(message, "answer_photo", None)
    if photo and WELCOME_IMAGE.is_file() and len(welcome) <= 1024:
        try:
            await photo(FSInputFile(WELCOME_IMAGE), caption=welcome, reply_markup=shortcuts)
        except (TelegramAPIError, OSError):
            await message.answer(welcome, reply_markup=shortcuts)
    else:
        await message.answer(welcome, reply_markup=shortcuts)
    await message.answer(NAME_PROMPT, reply_markup=main_menu_keyboard())


async def send_returning_welcome(
    message: Message, session: AsyncSession, bot_id: int, user_id: int, menu_rows: list[list[InlineKeyboardButton]],
) -> None:
    """Открывает ближайшее действие по сохранённым отчётам и пробам владельца."""
    items = await telegram_practice_queue(session, bot_id=bot_id, user_id=user_id)
    lines = ["С возвращением! Анкета сохранена."]
    rows = []
    for item in items:
        text, button = practice_review_card(item, bot_id)
        if button:
            heading = "Ближайшая сверка" if item["next_review_on"] else "Следующий шаг"
            lines.append(f"{heading}\n{text}")
            rows.append([button])
            break
    shortcuts = [InlineKeyboardButton(text="🧭 Личный месяц", callback_data=PERSONAL_MONTH_HOME)]
    if items:
        shortcuts.append(InlineKeyboardButton(text="🗓 Все сверки", callback_data=practice_queue_callback()))
    rows.append(shortcuts)
    rows.append([InlineKeyboardButton(text="🗓 Моя неделя", callback_data=WEEK_OVERVIEW)])
    rows.extend(menu_rows)
    rows.append([InlineKeyboardButton(text="Добавить анкету", callback_data="welcome:profile")])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def welcome_shortcut(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession):
    """Открывает каталог или личные PDF с карточки приветствия, покидая анкету."""
    if callback.message is None or is_shared_chat(callback.message):
        await callback.answer("Открой личный чат с ботом.", show_alert=True)
        return
    await callback.answer()
    await state.clear()
    if callback.data == "welcome:products":
        await send_products_menu(callback.message, session=session, bot_id=bot_id)
    elif callback.data == "welcome:reports":
        await send_my_reports(callback.message, session=session, bot_id=bot_id, telegram_id=callback.from_user.id)
    elif callback.data == "welcome:profile":
        await start_profile_collection(callback.message, state, adding_profile=True)


def build_router() -> Router:
    """Русский комментарий: функция `build_router` в `app/bot/handlers/start.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = Router(name="start")
    router.message.register(start, CommandStart())
    router.callback_query.register(welcome_shortcut, F.data == "welcome:products")
    router.callback_query.register(welcome_shortcut, F.data == "welcome:reports")
    router.callback_query.register(welcome_shortcut, F.data == "welcome:profile")
    return router


router = build_router()
