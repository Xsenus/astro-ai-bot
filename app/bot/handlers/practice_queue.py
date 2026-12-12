"""Показывает ближайшие сверки отчётов и проб в личном Telegram."""

import re
from datetime import UTC, date, datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.main import BTN_REVIEWS
from app.models.bot import Bot
from app.repositories.users import UserRepository
from app.services.reports.aspect_notes import pending_aspect_reviews
from app.services.reports.calendar_export import (
    ASPECT_REVIEWS_FILENAME, NO_ASPECT_REVIEWS, NO_TRIAL_REVIEWS, TRIAL_REVIEWS_FILENAME,
    aspect_reviews_ical, trial_reviews_ical,
)
from app.services.reports.practice_links import (
    PRACTICE_QUEUE_ACTION,
    finance_review_callback,
    miniapp_saved_trials_url,
    month_report_callback,
    practice_exercise_callback,
    practice_queue_callback,
    practice_report_callback,
    practice_review_callback,
    solar_journal_callback,
)
from app.services.reports.practice_queue import telegram_practice_queue
from app.services.reports.saved_trials import pending_trial_reviews
from app.services.telegram.report_actions import report_reading_button

PAGE_SIZE = 5
ASPECT_CALENDAR_ACTION = "aspectcal"
TRIAL_CALENDAR_ACTION = "trialcal"
PAGE_CALLBACK = re.compile(rf"{PRACTICE_QUEUE_ACTION}([1-9][0-9]{{0,8}})(?::([1-9][0-9]{{0,9}}))?")
PRIVATE_CHAT = "Ближайшие сверки открываются в личном чате с ботом."


def _review_destination(item: dict) -> tuple[str, str]:
    """Связывает карточку с нужной неделей, датой или периодом отчёта."""
    rid = item["report"].id
    kind = item["kind"]
    if kind == "solar":
        return "К годовой сверке", solar_journal_callback(rid, item["period"])
    if kind == "solar-measurement":
        return "Дополнить замеры", f"{solar_journal_callback(rid, item['period'])}:measure"
    if kind == "report-month":
        label = "К сверке вдвоём" if item["paired"] else "К личному месяцу"
        return label, month_report_callback(rid, item["period"])
    if kind == "unfinished-month":
        return "Дописать итог", month_report_callback(rid, item["period"])
    if kind == "report-year":
        return "К итогу года", f"{month_report_callback(rid, item['period'])}:year_review"
    if kind == "report-year-followup":
        return "К сверке шага", f"{month_report_callback(rid, item['period'])}:year_followup"
    if kind == "finance":
        return "К финансовой сверке", finance_review_callback(rid, item["next_review_on"])
    if kind == "finance-followup":
        return "К сверке своего шага", practice_exercise_callback(rid, "fincheck")
    if kind == "finance-repeat":
        return "К повторному замеру", practice_exercise_callback(rid, f"fin{item['next_week']}")
    if kind == "child-support":
        return "К сверке поддержки", practice_exercise_callback(rid, "supportresult")
    if kind == "pair-checkin":
        return "Записать итог сверки", practice_exercise_callback(rid, "agreement")
    if kind == "practice-revisit":
        return "К сверке повтора", f"{practice_review_callback(rid)}:check"
    label = "К упражнению" if item["started"] else "Начать план"
    return label, practice_report_callback(rid, item["next_week"])


def practice_review_card(item: dict, bot_id: int) -> tuple[str, InlineKeyboardButton | None]:
    """Описывает ближайшее действие и открывает ту же форму во всех меню Telegram."""
    review_on = item["next_review_on"]
    timing = date.fromisoformat(review_on).strftime("%d.%m.%Y") if review_on else "Дата не выбрана"
    kind = item["kind"]
    if kind == "trial":
        trial = item["trial"]
        text = f"{timing} · Проба «{trial['title'][:80]}»\n{trial['step_title'][:150]}"
        url = miniapp_saved_trials_url(bot_id, trial_id=trial["id"])
        return text, InlineKeyboardButton(text="К сверке пробы", web_app=WebAppInfo(url=url)) if url else None
    if kind == "unfinished-month":
        timing = "Шаг без итога"
    report = item["report"]
    text = f"{timing} · {report.title[:80]} #{report.id}\n{item['next_title'][:150]}"
    if kind == "solar-measurement":
        text += f" · период {item['period']} · заполнено {item['progress']}"
    if kind == "aspect":
        review = item["aspect_review"]
        action = report_reading_button(report, item["order"].status, aspect=review["aspect_key"])
        return f"{text}\n{review['chart_title']}", action.model_copy(update={"text": "К сверке аспекта"}) if action else None
    label, destination = _review_destination(item)
    return text, InlineKeyboardButton(text=label, callback_data=destination)


async def _send_queue(
    message: Message, session: AsyncSession, bot_id: int, telegram_id: int, page: int, *, report_id: int | None = None,
) -> None:
    """Заново собирает страницу по текущим заказам и записям владельца."""
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=telegram_id)
    items = await telegram_practice_queue(
        session, bot_id=bot_id, user_id=user.id, report_id=report_id,
    ) if user and not user.is_anonymized else []
    reports = InlineKeyboardButton(text="Мои отчёты", callback_data="my_reports")
    all_reviews = InlineKeyboardButton(text="Все сверки", callback_data=practice_queue_callback())
    back = [all_reviews, reports] if report_id is not None else [reports]
    if not items:
        text = ("Сейчас открытых сверок по этому отчёту нет." if report_id is not None
                else "Сейчас открытых сверок нет. Готовые отчёты и их планы доступны в «Моих отчётах».")
        await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[back]))
        return
    pages = (len(items) + PAGE_SIZE - 1) // PAGE_SIZE
    page = min(page, pages)
    offset = (page - 1) * PAGE_SIZE
    visible = items[offset:offset + PAGE_SIZE]
    heading = "С чего начать" if len(items) == 1 and items[0].get("started") is False else "Ближайшие сверки"
    if report_id is not None:
        heading = "Сверки этого отчёта"
    lines = [heading]
    rows = []
    for number, item in enumerate(visible, offset + 1):
        text, action = practice_review_card(item, bot_id)
        lines.append(f"{number}. {text}")
        if action:
            rows.append([action.model_copy(update={"text": f"{number} · {action.text}"})])
    navigation = []
    if page > 1:
        navigation.append(InlineKeyboardButton(
            text="‹ Назад", callback_data=practice_queue_callback(page - 1, report_id=report_id),
        ))
    if page < pages:
        navigation.append(InlineKeyboardButton(
            text="Дальше ›", callback_data=practice_queue_callback(page + 1, report_id=report_id),
        ))
    if navigation:
        shown = f"{offset + 1}–{offset + len(visible)}" if len(visible) > 1 else str(offset + 1)
        lines.append(f"Сверки {shown} из {len(items)}.")
        rows.append(navigation)
    if report_id is None and any(item["kind"] == "aspect" for item in items):
        rows.append([InlineKeyboardButton(text="Календарь аспектов (.ics)", callback_data=ASPECT_CALENDAR_ACTION)])
    if any(item["kind"] == "trial" for item in items):
        rows.append([InlineKeyboardButton(text="Календарь сверок проб (.ics)", callback_data=TRIAL_CALENDAR_ACTION)])
    rows.append([InlineKeyboardButton(text="Обновить", callback_data=practice_queue_callback(report_id=report_id)), *back])
    await message.answer("\n\n".join(lines), parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def show_practice_queue(message: Message, bot_id: int, session: AsyncSession) -> None:
    """Показывает первую страницу по команде или кнопке меню."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_CHAT)
        return
    await _send_queue(message, session, bot_id, message.from_user.id, 1)


async def aspect_calendar_button(callback: CallbackQuery, bot_id: int, session: AsyncSession, current_bot: Bot) -> None:
    """Выдаёт текущие даты по запросу владельца в личном чате."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private" or message.chat.id != callback.from_user.id:
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=callback.from_user.id)
    reviews = await pending_aspect_reviews(session, bot_id=bot_id, user_id=user.id) if user and not user.is_anonymized else []
    content = aspect_reviews_ical(current_bot, reviews, created_at=datetime.now(UTC))
    if content is None:
        await callback.answer(NO_ASPECT_REVIEWS, show_alert=True)
        return
    await callback.answer()
    await message.answer_document(BufferedInputFile(content.encode("utf-8"), filename=ASPECT_REVIEWS_FILENAME))


async def practice_queue_button(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Обновляет очередь или переключает страницу в личном чате."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private" or message.chat.id != callback.from_user.id:
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    match = PAGE_CALLBACK.fullmatch(callback.data or "")
    if not match:
        await callback.answer("Открой сверки командой /reviews.", show_alert=True)
        return
    report_id = int(match[2]) if match[2] else None
    if report_id is not None and report_id > 2_147_483_647:
        await callback.answer("Отчёт недоступен.", show_alert=True)
        return
    await callback.answer()
    await _send_queue(message, session, bot_id, callback.from_user.id, int(match[1]), report_id=report_id)


async def trial_calendar_button(callback: CallbackQuery, bot_id: int, session: AsyncSession, current_bot: Bot) -> None:
    """Выгружает актуальные даты проб в личном чате владельца."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private" or message.chat.id != callback.from_user.id:
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=callback.from_user.id)
    reviews = await pending_trial_reviews(
        session, bot_id=bot_id, user_id=user.id, calendar_details=True,
    ) if user and not user.is_anonymized else []
    content = trial_reviews_ical(current_bot, reviews, created_at=datetime.now(UTC))
    if content is None:
        await callback.answer(NO_TRIAL_REVIEWS, show_alert=True)
        return
    await callback.answer()
    await message.answer_document(BufferedInputFile(content.encode("utf-8"), filename=TRIAL_REVIEWS_FILENAME),
                                  protect_content=True)


def build_router() -> Router:
    """Подключает очередь сверок к меню и карточкам отчётов."""
    router = Router(name="practice_queue")
    router.message.register(show_practice_queue, Command("reviews"))
    router.message.register(show_practice_queue, F.text == BTN_REVIEWS)
    router.callback_query.register(aspect_calendar_button, F.data == ASPECT_CALENDAR_ACTION)
    router.callback_query.register(trial_calendar_button, F.data == TRIAL_CALENDAR_ACTION)
    router.callback_query.register(practice_queue_button, F.data.startswith(PRACTICE_QUEUE_ACTION))
    return router
