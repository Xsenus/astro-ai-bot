"""Настраивает расписание и добровольные напоминания в личном Telegram."""

import re
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import is_profile_reply
from app.bot.handlers.report_practice import (
    PLAN_UNAVAILABLE, PRIVATE_PLAN, ReportPracticeStates, clear_practice_input, load_chat_practice,
)
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.services.reports.interactive_practice import (
    MAX_PRACTICE_START, PRACTICE_CALENDAR_FILENAME, InteractivePractice, practice_payload,
    progress_for_update, render_practice_calendar, schedule_practice, set_practice_reminder,
)
from app.services.reports.practice_links import (
    PRACTICE_SCHEDULE_ACTION, practice_report_callback, practice_schedule_callback, telegram_practice_link,
)
from app.services.reports.reminder_recipient import REVIEW_HOUR
from app.utils.dates import parse_practice_date


SCHEDULE_ACTION = re.compile(
    rf"{PRACTICE_SCHEDULE_ACTION}([1-9][0-9]{{0,9}})(?::(today|date|on|off|ics):([0-9a-f]{{24}}))?"
)
SCHEDULE_CHANGED = "Расписание уже изменилось. Открой его заново, чтобы выбрать дату."


def _saved_start(plan: InteractivePractice, progress: ReportPracticeProgress | None) -> date | None:
    """Читает дату только для текущей версии упражнений."""
    return progress.starts_on if progress and progress.plan_key == plan.key else None


async def practice_zone(
    session: AsyncSession, report: Report, progress: ReportPracticeProgress | None,
) -> ZoneInfo:
    """Использует выбранный ранее пояс либо пояс анкеты заказа."""
    if progress and (chosen := progress.reminder_timezone):
        try:
            return ZoneInfo(chosen)
        except (ValueError, ZoneInfoNotFoundError):
            pass
    zone = await session.scalar(
        select(BirthProfile.timezone).join(Order, Order.birth_profile_id == BirthProfile.id).where(
            Order.id == report.order_id, BirthProfile.bot_id == report.bot_id, BirthProfile.user_id == report.user_id,
        )
    )
    try:
        return ZoneInfo(zone or "UTC")
    except (ValueError, ZoneInfoNotFoundError):
        return ZoneInfo("UTC")


async def _show_schedule(
    message: Message, session: AsyncSession, report: Report, plan: InteractivePractice,
    progress: ReportPracticeProgress | None,
) -> None:
    """Показывает даты сверок и настройки только этого плана."""
    data = practice_payload(plan, progress)
    start = _saved_start(plan, progress)
    key = practice_schedule_callback(report.id)
    version = plan.key[:24]
    date_button = InlineKeyboardButton(text="Изменить дату" if start else "Выбрать дату",
                                       callback_data=f"{key}:date:{version}")
    lines = [f"Расписание · {report.title}"]
    if start:
        lines.extend((f"Начало · {start:%d.%m.%Y}", "Даты сверок"))
        lines.extend(
            f"Неделя {week['number']} · {date.fromisoformat(week['review_on']):%d.%m.%Y}"
            for week in data["weeks"]
        )
        rows = [[date_button], [InlineKeyboardButton(text="Скачать календарь (.ics)", callback_data=f"{key}:ics:{version}")]]
    else:
        lines.append("Выбери дату начала, чтобы получить четыре даты сверки.")
        rows = [[InlineKeyboardButton(text="Начать сегодня", callback_data=f"{key}:today:{version}"), date_button]]
    zone = await practice_zone(session, report, progress)
    lines.extend(("", f"Часовой пояс · {zone.key}"))
    if data["reminder_timezone"] or data["reminders_available"]:
        if data["reminder_timezone"]:
            if not data["reminders_available"]:
                lines.append("Отправка напоминаний приостановлена. Разрешение сохранено.")
            elif not start:
                lines.append("Напоминания включены. Даты сверок появятся после выбора начала.")
            else:
                lines.append(f"Напоминания включены · после {REVIEW_HOUR:02d}:00 в день незавершённой сверки.")
            rows.append([InlineKeyboardButton(text="Выключить напоминания", callback_data=f"{key}:off:{version}")])
        elif start and data["summary"]["next_week"] is not None:
            lines.append(f"Напоминания выключены. Бот может напомнить после {REVIEW_HOUR:02d}:00 в день сверки.")
            rows.append([InlineKeyboardButton(text="Включить напоминания", callback_data=f"{key}:on:{version}")])
    rows.append([InlineKeyboardButton(text="К упражнениям", callback_data=practice_report_callback(report.id))])
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None)


async def schedule_button(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Открывает расписание или применяет явное действие владельца."""
    message = callback.message
    match = SCHEDULE_ACTION.fullmatch(callback.data or "")
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_PLAN, show_alert=True)
        return
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    action, version = match[2], match[3]
    writing = action in {"today", "on", "off"}
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id,
                                    report_id=int(match[1]), write=writing)
    if owned is None:
        if writing:
            await session.rollback()
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    report, plan, progress = owned
    if action and action != "off" and version != plan.key[:24]:
        if writing:
            await session.rollback()
        await callback.answer("План обновился. Открой расписание заново.", show_alert=True)
        return
    if action == "date":
        start = _saved_start(plan, progress)
        await state.set_data({"report_id": report.id, "plan_key": plan.key, "starts_on": start.isoformat() if start else None})
        await state.set_state(ReportPracticeStates.schedule_date)
        await callback.answer()
        await message.answer("Напиши дату начала, например «15.12.2026», «15 декабря 2026» или «завтра». /cancel отменяет ввод.")
        return
    if action == "ics":
        from aiogram.types import BufferedInputFile

        bot = await session.get(Bot, bot_id)
        link = telegram_practice_link(bot, report.id) if bot else None
        content = render_practice_calendar(report, plan, progress, week=None, link=link)
        if content is None:
            await callback.answer("Сначала сохрани дату начала плана.", show_alert=True)
            return
        await callback.answer()
        await message.answer_document(BufferedInputFile(content.encode("utf-8"), filename=PRACTICE_CALENDAR_FILENAME))
        return
    notice = None
    try:
        if action == "today":
            zone = await practice_zone(session, report, progress)
            day = datetime.now(UTC).astimezone(zone).date()
            if (current := _saved_start(plan, progress)) and current != day:
                raise ValueError(SCHEDULE_CHANGED)
            progress = progress_for_update(session, report_id=report.id, plan=plan, submitted_key=plan.key, progress=progress)
            schedule_practice(progress, day)
            notice = "Дата начала сохранена."
        elif action in {"on", "off"}:
            timezone = (await practice_zone(session, report, progress)).key if action == "on" else None
            await set_practice_reminder(session, report=report, plan=plan, progress=progress,
                                        submitted_key=plan.key, timezone=timezone)
            notice = "Напоминания включены." if timezone else "Напоминания выключены."
    except ValueError as exc:
        await session.rollback()
        await callback.answer(str(exc), show_alert=True)
        return
    if writing:
        await session.commit()
    await clear_practice_input(state)
    await callback.answer(notice)
    await _show_schedule(message, session, report, plan, progress)


async def save_chat_practice_date(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Сохраняет введённую дату с проверкой версии и прежнего расписания."""
    if message.chat.type != "private" or not message.from_user:
        return
    data = await state.get_data()
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id,
                                    report_id=data["report_id"], write=True)
    if owned is None:
        await session.rollback()
        await state.clear()
        await message.answer(PLAN_UNAVAILABLE)
        return
    report, plan, progress = owned
    start = _saved_start(plan, progress)
    start_value = start.isoformat() if start else None
    if plan.key != data["plan_key"] or start_value != data["starts_on"]:
        await session.rollback()
        await state.clear()
        button = InlineKeyboardButton(text="Открыть расписание", callback_data=practice_schedule_callback(data["report_id"]))
        await message.answer(SCHEDULE_CHANGED, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))
        return
    zone = await practice_zone(session, report, progress)
    try:
        day = parse_practice_date(message.text or "", datetime.now(UTC).astimezone(zone).date())
        if day > MAX_PRACTICE_START:
            raise ValueError("Выбери дату начала пораньше.")
    except ValueError as exc:
        await session.rollback()
        await message.answer(str(exc))
        return
    progress = progress_for_update(session, report_id=report.id, plan=plan, submitted_key=plan.key, progress=progress)
    schedule_practice(progress, day)
    await session.commit()
    await state.clear()
    await message.answer("Дата начала сохранена.")
    await _show_schedule(message, session, report, plan, progress)


def build_router() -> Router:
    """Подключает расписание, экспорт и ввод даты в Telegram."""
    router = Router(name="practice_schedule")
    router.callback_query.register(schedule_button, F.data.startswith(PRACTICE_SCHEDULE_ACTION))
    router.message.register(save_chat_practice_date, ReportPracticeStates.schedule_date, is_profile_reply)
    return router
