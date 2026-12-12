"""Русский комментарий: модуль `app/bot/handlers/my_reports.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import re
from datetime import date

from app.bot.report_text import mini_report_parts

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import is_shared_chat
from app.bot.handlers.finance_reviews import send_chat_current_finance, send_chat_finance_reviews
from app.bot.handlers.practice_exercises import send_chat_exercise
from app.bot.handlers.practice_review import send_linked_practice_repeat
from app.bot.handlers.report_practice import send_chat_practice
from app.bot.handlers.solar_journal import send_chat_solar_journal
from app.bot.keyboards.main import BTN_MY_REPORTS
from app.bot.keyboards.products import open_order_keyboard, report_resend_keyboard
from app.models.order import Order
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository
from app.services.astro.local_birth_time import format_utc_offset
from app.services.bot_flow import BotFlowService
from app.services.reports.chart_figure import chart_review
from app.services.reports.house_notes import house_reading_key
from app.services.reports.interactive_practice import interactive_practice
from app.services.reports.month_journal import (
    ADD_MONTH_PLAN_LABEL, can_add_report_month_plan, month_journal_purchase, report_months,
)
from app.services.reports.order_history import existing_report_pdf
from app.services.reports.practice_links import (
    ASPECT_KEY_PATTERN,
    HOUSE_KEY_PATTERN,
    REPORT_MONTH_ACTION,
    REPORT_ASPECT_START_PREFIX,
    REPORT_HOUSE_START_PREFIX,
    FINANCE_CURRENT_SUFFIX,
    FINANCE_DATES_SUFFIX,
    PLAN_START_PREFIX,
    PLAN_REPEAT_SUFFIX,
    PLAN_WEEK_SUFFIX,
    PRACTICE_EXERCISE_SECTIONS,
    PRACTICE_REPEAT_KEY_PATTERN,
    SOLAR_START_PREFIX,
    VIP_START_SUFFIX,
    miniapp_orders_url,
    miniapp_practice_url,
    practice_queue_callback,
)
from app.services.telegram.report_actions import report_reading_button
from app.services.telegram_delivery import TelegramDeliveryService


async def send_linked_chart_practice(target: Message, *, session: AsyncSession, bot_id: int, locator: str) -> None:
    """Открывает аспект или наблюдение после проверки владельца и сохранённой карты."""
    is_aspect = locator.startswith(REPORT_ASPECT_START_PREFIX)
    if is_shared_chat(target):
        await target.answer("Открой аспект в личном чате с ботом." if is_aspect else "Открой наблюдение в личном чате с ботом.")
        return
    message = "Этот аспект недоступен." if is_aspect else "Это наблюдение недоступно."
    unavailable = f"{message} Проверь ссылку и аккаунт покупки."
    prefix, pattern = (REPORT_ASPECT_START_PREFIX, ASPECT_KEY_PATTERN) if is_aspect else (REPORT_HOUSE_START_PREFIX, HOUSE_KEY_PATTERN)
    match = re.fullmatch(fr"{prefix}([1-9][0-9]{{0,9}})_({pattern})", locator)
    if not match or int(match[1]) > 2_147_483_647 or not target.from_user:
        await target.answer(unavailable)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=target.from_user.id)
    if not user or user.is_anonymized:
        await target.answer(unavailable)
        return
    purchase = await ReportRepository(session).get_readable_purchase(
        report_id=int(match[1]), bot_id=bot_id, user_id=user.id,
    )
    if purchase:
        report, order = purchase
        charts = chart_review(report.chart_data, include_wheel=is_aspect)
        key = match[2]
        if is_aspect:
            exists = any(aspect["key"] == key for chart in charts for aspect in chart["aspects"])
        else:
            exists = any(house_reading_key(chart["key"], house["number"]) == key for chart in charts for house in chart["houses"])
        if exists and (button := report_reading_button(report, order.status, aspect=key if is_aspect else None,
                                                       house=key if not is_aspect else None)):
            await target.answer("Открой упражнение из своего отчёта." if is_aspect else "Вернись к своему наблюдению.",
                                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))
            return
    await target.answer(unavailable)


async def send_linked_report_plan(target: Message, *, state: FSMContext, session: AsyncSession, bot_id: int, locator: str) -> None:
    """Проверяет владельца отчёта перед переходом к плану или дневнику."""
    journal = locator.startswith(SOLAR_START_PREFIX)
    if is_shared_chat(target):
        await target.answer("Годовой дневник открывается в личном чате с ботом." if journal else
                            "Планы открываются в личном чате с ботом.")
        return
    if journal:
        match = re.fullmatch(fr"{SOLAR_START_PREFIX}([1-9][0-9]{{0,9}})(?:_(?:(1[0-2]|[1-9])|q([1-4])))?", locator)
        if not match or int(match[1]) > 2_147_483_647:
            await target.answer("Годовой дневник недоступен. Проверь ссылку из отчёта.")
            return
        await send_chat_solar_journal(target, state=state, session=session, bot_id=bot_id, report_id=int(match[1]),
                                      period=int(match[2]) if match[2] else None, quarter=int(match[3]) if match[3] else None)
        return
    native = re.fullmatch(fr"{PLAN_START_PREFIX}([1-9][0-9]{{0,9}})(?:{PLAN_WEEK_SUFFIX}([1-4]))?", locator)
    if native and int(native[1]) <= 2_147_483_647:
        await send_chat_practice(target, session=session, bot_id=bot_id, report_id=int(native[1]),
                                 week=int(native[2]) if native[2] else None)
        return
    repeat = re.fullmatch(fr"{PLAN_START_PREFIX}([1-9][0-9]{{0,9}}){PLAN_REPEAT_SUFFIX}({PRACTICE_REPEAT_KEY_PATTERN})", locator)
    if repeat and int(repeat[1]) <= 2_147_483_647:
        await send_linked_practice_repeat(target, state, session, bot_id, int(repeat[1]), repeat[2])
        return
    current = re.fullmatch(
        fr"{PLAN_START_PREFIX}([1-9][0-9]{{0,9}}){FINANCE_CURRENT_SUFFIX}_([0-9]{{8}})_([0-9]{{8}})", locator,
    )
    if current and int(current[1]) <= 2_147_483_647:
        try:
            start_on, day = date.fromisoformat(current[2]), date.fromisoformat(current[3])
        except ValueError:
            await target.answer("Не получилось открыть эту дату.")
            return
        await send_chat_current_finance(
            target, state=state, session=session, bot_id=bot_id, report_id=int(current[1]), start_on=start_on, day=day,
        )
        return
    finance_suffix = fr"{FINANCE_DATES_SUFFIX}(?:_(?P<finance_day>[0-9]{{8}}))?"
    practice_sections = "|".join((*(f"_{key}" for key in PRACTICE_EXERCISE_SECTIONS), VIP_START_SUFFIX, finance_suffix))
    match = re.fullmatch(fr"{PLAN_START_PREFIX}(?P<report_id>[1-9][0-9]{{0,9}})(?P<section>{practice_sections})", locator)
    parts = match.groupdict() if match else {}
    report_id = int(parts.get("report_id") or 0)
    compact_day = parts.get("finance_day")
    section = FINANCE_DATES_SUFFIX if compact_day else parts.get("section")
    if section == FINANCE_DATES_SUFFIX and 0 < report_id <= 2_147_483_647:
        day = f"{compact_day[:4]}-{compact_day[4:6]}-{compact_day[6:]}" if compact_day else None
        await send_chat_finance_reviews(target, state=state, session=session, bot_id=bot_id, report_id=report_id, day=day)
        return
    if section and section[1:] in PRACTICE_EXERCISE_SECTIONS and 0 < report_id <= 2_147_483_647:
        await send_chat_exercise(target, state=state, session=session, bot_id=bot_id, report_id=report_id, exercise=section[1:])
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=target.from_user.id) if target.from_user else None
    report = None
    if 0 < report_id <= 2_147_483_647 and user and not user.is_anonymized:
        report = await ReportRepository(session).get_for_user(report_id=report_id, bot_id=bot_id, user_id=user.id)
    available = report and interactive_practice(report, None, paired=False)
    if section == VIP_START_SUFFIX and (not available or not available.vip_start):
        await target.answer("Этот план VIP недоступен. Проверь, что ты открыл ссылку с аккаунта покупки.")
        return
    if not available:
        await target.answer("Этот план недоступен. Проверь, что ты открыл ссылку с аккаунта покупки.")
        return
    url = miniapp_practice_url(bot_id, report_id, section="vip-start")
    if not url:
        await target.answer("План VIP можно открыть в разделе «Мои PDF», когда Mini App снова доступен.")
        return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Запланировать первый шаг", web_app=WebAppInfo(url=url)),
    ]])
    await target.answer("Выбери одну тему и запиши, когда сделаешь первый шаг.", reply_markup=keyboard)


async def send_my_reports(target: Message, *, session: AsyncSession, bot_id: int, telegram_id: int) -> None:
    """Русский комментарий: функция `send_my_reports` в `app/bot/handlers/my_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if is_shared_chat(target):
        await target.answer("Личные отчёты открываются в личном чате с ботом.")
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=telegram_id)
    if not user:
        await target.answer("Пока не вижу твоего профиля. Начни с /start.")
        return
    orders_url = miniapp_orders_url(bot_id)
    orders_button = InlineKeyboardButton(text="Мои заказы", web_app=WebAppInfo(url=orders_url)) if orders_url else None
    reports = await BotFlowService(session).list_user_reports(bot_id=bot_id, user=user)
    failed_pdfs = [report.order_id for report in reports if report.status == "pdf_failed" and report_months(report)]
    available_journals = set(await session.scalars(select(Order.id).where(
        Order.id.in_(failed_pdfs), Order.bot_id == bot_id, Order.user_id == user.id, month_journal_purchase(),
    ))) if failed_pdfs else set()
    reports = [report for report in reports
               if report.status in {"ready", "completed"} or report.order_id in available_journals]
    if not reports:
        if orders_button is not None:
            await target.answer("Готовые PDF появятся здесь. Статус покупки можно посмотреть в «Моих заказах».",
                                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[orders_button]]))
        else:
            await target.answer("У тебя пока нет готовых отчётов. Получи мини-разбор или выбери полный отчёт в меню.")
        return
    page_size = 10
    heading = "Твои отчёты" if available_journals else "Твои готовые отчёты"
    for offset in range(0, len(reports), page_size):
        page = reports[offset:offset + page_size]
        lines = [heading] if offset == 0 else []
        for report in page:
            if report.status == "ready" and existing_report_pdf(report.pdf_file_path):
                kind = "PDF готов"
            elif report.product_code == "free_mini_report":
                kind = "мини-отчёт"
            else:
                kind = "PDF недоступен"
            profile = report.order.birth_profile if report.order else None
            subject = f" · {profile.name[:40]} · {profile.birth_date:%d.%m.%Y}" if profile else ""
            if profile and profile.birth_utc_offset_seconds is not None:
                subject += f" · {format_utc_offset(profile.birth_utc_offset_seconds)}"
            lines.append(f"• #{report.id} · {report.title}{subject} · {kind}")
        keyboard = report_resend_keyboard(page)
        for report in page:
            order = report.order
            if order is None:
                continue
            if reading := report_reading_button(report, order.status, numbered=True):
                keyboard.inline_keyboard.append([reading])
            if can_add_report_month_plan(report, order, has_months=bool(report_months(report))):
                keyboard.inline_keyboard.append([InlineKeyboardButton(
                    text=f"{ADD_MONTH_PLAN_LABEL} · #{report.id}", callback_data=f"{REPORT_MONTH_ACTION}{report.id}:add",
                )])
        if offset == 0:
            actions = [InlineKeyboardButton(text="Ближайшие сверки", callback_data=practice_queue_callback())]
            if orders_button is not None:
                actions.append(orders_button)
            keyboard.inline_keyboard.append(actions)
        await target.answer("\n".join(lines), reply_markup=keyboard, parse_mode=None)


async def my_reports(message: Message, session: AsyncSession, bot_id: int):
    """Русский комментарий: функция `my_reports` в `app/bot/handlers/my_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await send_my_reports(message, session=session, bot_id=bot_id, telegram_id=message.from_user.id)


async def my_reports_callback(callback: CallbackQuery, session: AsyncSession, bot_id: int):
    """Русский комментарий: функция `my_reports_callback` в `app/bot/handlers/my_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await callback.answer()
    await send_my_reports(callback.message, session=session, bot_id=bot_id, telegram_id=callback.from_user.id)


async def resend_report(callback: CallbackQuery, session: AsyncSession, bot_id: int):
    """Русский комментарий: функция `resend_report` в `app/bot/handlers/my_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await callback.answer()
    if is_shared_chat(callback.message):
        await callback.message.answer("Личные отчёты открываются в личном чате с ботом.")
        return
    try:
        report_id = int((callback.data or "").split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.message.answer("Не получилось определить отчёт.")
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=callback.from_user.id)
    reports = ReportRepository(session)
    report = await reports.get_for_user(report_id=report_id, bot_id=bot_id, user_id=user.id) if user else None
    if not report or report.status == "refunded":
        await callback.message.answer("Отчёт не найден.")
        return
    order_button = open_order_keyboard(bot_id, report.order_id)
    if order_button and report.status == "ready" and not existing_report_pdf(report.pdf_file_path):
        await callback.message.answer("PDF сейчас недоступен. Открой заказ, чтобы проверить доступные действия.",
                                      reply_markup=order_button)
        return
    delivery_result = await TelegramDeliveryService(session, bot_client=getattr(callback, "bot", None)).resend_report(report.id)
    if delivery_result.ok:
        await callback.message.answer("Отчёт отправлен повторно." if not delivery_result.simulated else "Повторная отправка отчёта симулирована.")
        return
    if delivery_result.waiting_for_delivery:
        await callback.message.answer("Telegram ещё не подтвердил доставку. PDF можно скачать в «Моих PDF».",
                                      reply_markup=order_button)
        return
    if await reports.get_for_user(report_id=report_id, bot_id=bot_id, user_id=user.id) is None:
        await callback.message.answer("Отчёт не найден.")
        return
    if not report.content_text:
        await callback.message.answer("PDF пока недоступен. Напиши в /support и укажи номер заказа.")
        return
    for index, part in enumerate(mini_report_parts(report.content_text)):
        await callback.message.answer(part, parse_mode="HTML", protect_content=True, disable_notification=index > 0)


def build_router() -> Router:
    """Русский комментарий: функция `build_router` в `app/bot/handlers/my_reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    router = Router(name="my_reports")
    router.message.register(my_reports, Command("my_reports"))
    router.message.register(my_reports, F.text == BTN_MY_REPORTS)
    router.callback_query.register(my_reports_callback, F.data == "my_reports")
    router.callback_query.register(resend_report, F.data.startswith("resend_report:"))
    return router


router = build_router()
