"""Открывает даты из финансового PDF и сохраняет наблюдения в недельном плане."""

import re
from hashlib import sha256
from datetime import date
from urllib.parse import urlencode

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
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

from app.bot.handlers.common import is_profile_reply
from app.bot.handlers.report_practice import (
    ReportPracticeStates,
    clear_practice_input,
    load_chat_practice,
)
from app.models.bot import Bot
from app.models.report import Report
from app.services.reports.finance_calendar import (
    CURRENT_FINANCE_EMPTY,
    CURRENT_FINANCE_FILENAME,
    CURRENT_FINANCE_TITLE,
    FINANCE_CALENDAR_FILENAME,
    current_finance_available,
    current_finance_calendar_response,
    finance_calendar_response,
    finance_review_on,
    finance_review_overview,
)
from app.services.reports.finance_notes import (
    FINANCE_COMPARE_UNAVAILABLE,
    FINANCE_NOTE_CONFLICT,
    FINANCE_NOTE_LIMIT,
    FINANCE_NOTE_UNAVAILABLE,
    compare_finance_notes,
    editable_finance_event,
    finance_calendar_with_notes,
    finance_note_history,
    finance_note_comparison_topics,
    save_finance_note,
)
from app.services.reports.interactive_practice import WEEK_RESULT_LIMIT, current_practice_entries
from app.services.reports.practice_links import (
    FINANCE_CURRENT_SECTION,
    FINANCE_DATES_SECTION,
    FINANCE_REVIEW_ACTION,
    current_finance_callback,
    finance_review_callback,
    miniapp_practice_url,
    practice_queue_callback,
    practice_report_callback,
    practice_review_callback,
    report_sky_query_url,
    telegram_practice_link,
)

FINANCE_CALLBACK = re.compile(
    rf"{FINANCE_REVIEW_ACTION}([1-9][0-9]{{0,9}})"
    r"(?::(ics|current(?:-ics:([0-9]{8}))?|([0-9]{8})(?::(note))?))?"
)
UNAVAILABLE = "Финансовые даты недоступны. Открой отчёт с аккаунта покупки."
UNKNOWN_DATE = "Этой даты нет в финансовом календаре отчёта."
PRIVATE_FINANCE = "Финансовые даты открываются в личном чате с ботом."
FINANCE_NOTE_ACTION = "rfin-note:"
FINANCE_NOTE_CALLBACK = re.compile(rf"{FINANCE_NOTE_ACTION}([1-9][0-9]{{0,9}}):([0-9]{{8}}):([0-9]{{8}})(?::(view|previous))?")
FINANCE_COMPARE_ACTION = "rfin-compare:"
FINANCE_COMPARE_CALLBACK = re.compile(rf"{FINANCE_COMPARE_ACTION}([1-9][0-9]{{0,9}}):([0-9a-f]{{12}})")


def _finance_topic_key(topic: str) -> str:
    """Даёт короткий стабильный адрес темы без её текста в кнопке."""
    return sha256(topic.encode()).hexdigest()[:12]


def _finance_note_view_callback(report_id: int, note: dict) -> str:
    """Открывает итог в исходном периоде его записи."""
    day = date.fromisoformat(note["day"])
    period = date.fromisoformat(note["start_on"])
    return f"{FINANCE_NOTE_ACTION}{report_id}:{period:%Y%m%d}:{day:%Y%m%d}:view"


def _finance_aspect_button(bot_id: int, event: dict) -> InlineKeyboardButton | None:
    """Открывает только сверку координат для выбранной финансовой даты."""
    details = event.get("transit_details") or {}
    if (query := details.get("comparison_query")) and (url := report_sky_query_url(bot_id, query)):
        return InlineKeyboardButton(text="Сверить угол", web_app=WebAppInfo(url=url))
    return None


async def _show_finance(message: Message, report: Report, calendar: dict, plan_key: str, event: dict | None) -> None:
    """Показывает даты отчёта либо вопрос, измерение и действия выбранного дня."""
    key = finance_review_callback(report.id)
    plan = practice_report_callback(report.id)
    if event:
        day = date.fromisoformat(event["day"])
        lines = [f"{day:%d.%m.%Y} · {event['topic']}", event["question"]]
        if event["measure"]:
            lines.append(event["measure"])
        if moment := event.get("transit_details"):
            lines.append(f"Время аспекта · {moment['clock']} ({moment['offset']}) · {moment['label']}")
            if note := moment.get("longitude_note"):
                lines.append(note)
        rows = []
        if previous_day := event.get("repeat_of"):
            previous_label = date.fromisoformat(previous_day).strftime("%d.%m.%Y")
            rows.append([InlineKeyboardButton(
                text=f"Предыдущая сверка · {previous_label}", callback_data=finance_review_callback(report.id, previous_day),
            )])
        if button := _finance_aspect_button(report.bot_id, event):
            rows.append([button])
        if week := event.get("week"):
            step = practice_report_callback(report.id, week)
            if event["recorded"]:
                lines.append(f"Наблюдение уже в итогах недели {week}.")
                rows.append([InlineKeyboardButton(text="Показать мой итог", callback_data=f"{step}:read:{plan_key[:24]}")])
            else:
                lines.append(f"Наблюдение сохранится в итогах недели {week}.")
                rows.append([InlineKeyboardButton(text="Записать наблюдение",
                                                  callback_data=f"{finance_review_callback(report.id, event['day'])}:note")])
            rows.append([InlineKeyboardButton(text=f"Упражнение недели {week}", callback_data=step)])
        rows.append([InlineKeyboardButton(text="Все финансовые даты", callback_data=key)])
    else:
        first = date.fromisoformat(calendar["start_date"])
        last = date.fromisoformat(calendar["end_date"])
        lines = [f"Финансовые даты · {report.title}", f"{first:%d.%m.%Y} — {last:%d.%m.%Y} · {calendar['timezone']}"]
        if upcoming := calendar["next_review"]:
            day = date.fromisoformat(upcoming["next_review_on"])
            lines.append(f"Ближайшая сверка · {day:%d.%m} · {upcoming['next_title']}")
        lines.append("Выбери дату, чтобы открыть вопрос из PDF и записать наблюдение.")
        rows = [[InlineKeyboardButton(
            text=f"{'✓ ' if item['recorded'] else ''}{date.fromisoformat(item['day']):%d.%m} · {item['topic'][:42]}",
            callback_data=finance_review_callback(report.id, item["day"]),
        )] for item in calendar["events"]]
        rows.append([InlineKeyboardButton(text="Скачать даты (.ics)", callback_data=f"{key}:ics"),
                     InlineKeyboardButton(text="План на четыре недели", callback_data=plan)])
        if current_finance_available(report):
            rows.append([InlineKeyboardButton(
                text=CURRENT_FINANCE_TITLE, callback_data=current_finance_callback(report.id),
            )])
    if url := miniapp_practice_url(report.bot_id, report.id, section=FINANCE_DATES_SECTION):
        if event:
            url += f"&finance_day={event['day']}"
        rows.append([InlineKeyboardButton(text="Открыть в Mini App", web_app=WebAppInfo(url=url))])
    rows.append([InlineKeyboardButton(text="К ближайшим сверкам", callback_data=practice_queue_callback())])
    await message.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None)


async def _show_current_finance(
    message: Message, report: Report, calendar: dict, *, selected: dict | None = None, show_previous: bool = False,
) -> None:
    """Показывает новые даты, вопросы и возврат к исходному плану."""
    first, last = (date.fromisoformat(calendar[key]) for key in ("start_date", "end_date"))
    title = "Финансовое упражнение" if selected else CURRENT_FINANCE_TITLE
    lines = [
        f"{title} · {report.title}",
        f"{first:%d.%m.%Y} — {last:%d.%m.%Y} · {calendar['timezone']}",
        "Даты рассчитаны по карте из отчёта. Даты PDF и твои замеры сохранены в плане.",
    ]
    if not calendar["events"]:
        lines.append(CURRENT_FINANCE_EMPTY)
    events = (selected,) if selected else calendar["events"]
    note_buttons = []
    for event in events:
        day = date.fromisoformat(event["day"])
        details = event.get("transit_details")
        parts = [f"{day:%d.%m.%Y} · {event['topic']}"]
        if previous_day := event.get("repeat_of"):
            parts.append(f"Предыдущая сверка · {date.fromisoformat(previous_day):%d.%m.%Y}")
        if details:
            parts.append(f"{details['clock']} ({details['offset']}) · {details['label']}")
        parts.extend(part for part in (event["question"], event["measure"]) if part)
        if not event["published"]:
            note = event.get("note")
            label = "Изменить итог" if note else "Записать итог"
            if selected and note:
                parts.append(f"Мой итог\n{note['text']}")
            if not selected:
                label = f"{label} · {day:%d.%m}"
            key = f"{FINANCE_NOTE_ACTION}{report.id}:{first:%Y%m%d}:{day:%Y%m%d}"
            note_buttons.append([InlineKeyboardButton(text=label, callback_data=key)])
            if previous := event.get("previous_note"):
                if show_previous:
                    previous_day = date.fromisoformat(previous["day"])
                    parts.append(f"Прошлый итог · {previous_day:%d.%m.%Y}\n{previous['text']}\n\n{previous['question']}")
                else:
                    previous_label = "Сравнить с прошлым итогом" if selected else f"К прошлому итогу · {day:%d.%m}"
                    note_buttons.append([InlineKeyboardButton(text=previous_label, callback_data=f"{key}:previous")])
        lines.append("\n".join(parts))
    rows = [[InlineKeyboardButton(
        text="Открыть исходный план и замеры", callback_data=practice_report_callback(report.id),
    )]]
    rows = note_buttons + rows
    if selected and (button := _finance_aspect_button(report.bot_id, selected)):
        rows.insert(0, [button])
    if calendar["events"]:
        rows.insert(0, [InlineKeyboardButton(
            text="Скачать период (.ics)",
            callback_data=f"{current_finance_callback(report.id)}-ics:{first:%Y%m%d}",
        )])
    if calendar.get("note_history") or (selected and not selected["published"] and selected.get("note")):
        rows.append([InlineKeyboardButton(
            text="Скачать итоги (.txt)", callback_data=f"{practice_review_callback(report.id)}:txt",
        )])
    for note in calendar.get("note_history", ()):
        day = date.fromisoformat(note["day"])
        rows.append([InlineKeyboardButton(
            text=f"Мой итог · {day:%d.%m} · {note['topic']}",
            callback_data=_finance_note_view_callback(report.id, note),
        )])
    for topic in calendar.get("compare_topics", ()):
        rows.append([InlineKeyboardButton(
            text=f"Сравнить · {topic}", callback_data=f"{FINANCE_COMPARE_ACTION}{report.id}:{_finance_topic_key(topic)}",
        )])
    if url := miniapp_practice_url(report.bot_id, report.id, section=FINANCE_CURRENT_SECTION):
        if selected:
            query = urlencode({"finance_from": first, "finance_day": selected["day"]})
            url = f"{url}&{query}"
        rows.append([InlineKeyboardButton(text="Открыть в Mini App", web_app=WebAppInfo(url=url))])
    await message.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None,
                         protect_content=bool(selected and (selected.get("note") or show_previous)),
                         link_preview_options=LinkPreviewOptions(is_disabled=True))


async def send_chat_current_finance(
    message: Message, *, state: FSMContext, session: AsyncSession, bot_id: int, report_id: int, start_on: date, day: date,
) -> None:
    """Открывает упражнение из закрытого календарного файла покупателя."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_FINANCE)
        return
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id, report_id=report_id)
    if owned is None or not owned[1].finance_current_available:
        await message.answer(UNAVAILABLE)
        return
    report = owned[0]
    if 0 <= (day - start_on).days < 30:
        calendar = await finance_calendar_with_notes(session, report, start_on=start_on)
        if event := finance_review_on(calendar, day.isoformat()):
            await clear_practice_input(state)
            await _show_current_finance(message, report, calendar, selected=event)
            return
    await message.answer("Упражнение с этой датой недоступно. Открой календарь из плана отчёта.")


async def send_chat_finance_reviews(
    message: Message, *, state: FSMContext, session: AsyncSession, bot_id: int, report_id: int, day: str | None = None,
) -> None:
    """Проверяет покупателя при переходе из PDF или календаря."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_FINANCE)
        return
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id, report_id=report_id)
    if owned is None or not owned[1].finance_calendar:
        await message.answer(UNAVAILABLE)
        return
    report, plan, progress = owned
    calendar = finance_review_overview(plan.finance_calendar, current_practice_entries(plan, progress))
    event = finance_review_on(calendar, day) if day else None
    if day and event is None:
        await message.answer(UNKNOWN_DATE)
        return
    await clear_practice_input(state)
    await _show_finance(message, report, calendar, plan.key, event)


async def _start_finance_result(
    callback: CallbackQuery, message: Message, state: FSMContext, report_id: int, plan_key: str, event: dict, entries: dict,
) -> None:
    """Готовит дополнение к недельному итогу с проверкой оставшегося места."""
    week = event.get("week")
    if not week or event["recorded"]:
        await callback.answer("Открой дату заново, чтобы посмотреть текущий итог.", show_alert=True)
        return
    template = event["note_template"]
    entry = entries.get(week)
    prefix = (f"{entry['text']}\n\n" if entry else "") + template + "\n"
    limit = WEEK_RESULT_LIMIT - len(prefix)
    if limit <= 0:
        await callback.answer("В итоге недели нет места. Открой упражнение и сократи запись.", show_alert=True)
        return
    await state.set_data({"report_id": report_id, "plan_key": plan_key, "week": week,
                          "revision": entry["revision"] if entry else None, "finance_day": event["day"],
                          "finance_template": template, "finance_prefix": prefix})
    await state.set_state(ReportPracticeStates.writing)
    back = InlineKeyboardButton(text="К финансовой сверке", callback_data=finance_review_callback(report_id, event["day"]))
    await callback.answer()
    await message.answer(f"{event['question']}\n\nНапиши наблюдение одним сообщением, до {limit} символов. "
                         "Добавлю его к итогу недели. /cancel отменяет запись.",
                         parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[back]]))


async def finance_review_button(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Повторно проверяет доступ перед просмотром, скачиванием или началом записи."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_FINANCE, show_alert=True)
        return
    match = FINANCE_CALLBACK.fullmatch(callback.data or "")
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    report_id, action, export_start, compact, note = match.groups()
    current = action == "current" or export_start is not None
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id, report_id=int(report_id))
    if owned is None or not (owned[1].finance_current_available if current else owned[1].finance_calendar):
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    report, plan, progress = owned
    if action == "current":
        await clear_practice_input(state)
        await callback.answer()
        if (calendar := await finance_calendar_with_notes(session, report)) is not None:
            history = await finance_note_history(session, report.id)
            calendar["note_history"] = history[:6]
            calendar["compare_topics"] = finance_note_comparison_topics(history)
            await _show_current_finance(message, report, calendar)
        else:
            await message.answer(UNAVAILABLE)
        return
    if action == "ics" or export_start:
        bot = await session.get(Bot, bot_id)
        link = telegram_practice_link(bot, report.id) if bot else None
        if export_start:
            try:
                start_day = date.fromisoformat(export_start)
            except ValueError:
                await callback.answer(UNKNOWN_DATE, show_alert=True)
                return
            calendar_file = await current_finance_calendar_response(report, start_on=start_day, link=link)
            filename = CURRENT_FINANCE_FILENAME
        else:
            calendar_file = finance_calendar_response(report, plan.finance_calendar, link=link)
            filename = FINANCE_CALENDAR_FILENAME
        if calendar_file is None:
            await callback.answer(UNAVAILABLE, show_alert=True)
            return
        await callback.answer()
        await message.answer_document(BufferedInputFile(calendar_file.body, filename=filename))
        return
    entries = current_practice_entries(plan, progress)
    calendar = finance_review_overview(plan.finance_calendar, entries)
    event = finance_review_on(calendar, f"{compact[:4]}-{compact[4:6]}-{compact[6:]}") if compact else None
    if compact and event is None:
        await callback.answer(UNKNOWN_DATE, show_alert=True)
        return
    if note and event:
        await _start_finance_result(callback, message, state, report.id, plan.key, event, entries)
        return
    await clear_practice_input(state)
    await callback.answer()
    await _show_finance(message, report, calendar, plan.key, event)


async def finance_date_note_button(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Открывает ввод результата к рассчитанному упражнению покупателя."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private" or message.chat.id != callback.from_user.id:
        await callback.answer(PRIVATE_FINANCE, show_alert=True)
        return
    match = FINANCE_NOTE_CALLBACK.fullmatch(callback.data or "")
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(FINANCE_NOTE_UNAVAILABLE, show_alert=True)
        return
    try:
        start_on, day = date.fromisoformat(match[2]), date.fromisoformat(match[3])
    except ValueError:
        await callback.answer(FINANCE_NOTE_UNAVAILABLE, show_alert=True)
        return
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id, report_id=int(match[1]))
    if owned is None or (target := await editable_finance_event(session, owned[0], start_on=start_on, day=day)) is None:
        await callback.answer(FINANCE_NOTE_UNAVAILABLE, show_alert=True)
        return
    calendar, event = target
    if match[4]:
        show_previous = match[4] == "previous"
        if show_previous and not event["previous_note"]:
            await callback.answer("Прошлый итог уже недоступен.", show_alert=True)
            return
        await clear_practice_input(state)
        await callback.answer()
        await _show_current_finance(message, owned[0], calendar, selected=event, show_previous=show_previous)
        return
    note = event["note"]
    await state.set_data({
        "report_id": owned[0].id, "start_on": start_on.isoformat(), "day": day.isoformat(),
        "revision": note["revision"] if note else None,
    })
    await state.set_state(ReportPracticeStates.finance_date_note)
    await callback.answer()
    prompt = f"{day:%d.%m.%Y} · {event['topic']}\n\n{event['question']}"
    if note:
        prompt += f"\n\nМой итог\n{note['text']}"
    await message.answer(f"{prompt}\n\nНапиши итог одним сообщением до {FINANCE_NOTE_LIMIT} символов. /cancel отменяет запись.",
                         parse_mode=None, protect_content=True)


async def save_chat_finance_date_note(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Сохраняет итог после повторной проверки покупки и исходной редакции."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_FINANCE)
        return
    text = (message.text or "").strip()
    if len(text) > FINANCE_NOTE_LIMIT or "\0" in text:
        await message.answer(f"Напиши итог одним сообщением до {FINANCE_NOTE_LIMIT} символов.")
        return
    draft = await state.get_data()
    owned = await load_chat_practice(
        session, bot_id=bot_id, telegram_id=message.from_user.id, report_id=draft["report_id"], write=True,
    )
    target = await editable_finance_event(
        session, owned[0], start_on=date.fromisoformat(draft["start_on"]), day=date.fromisoformat(draft["day"]),
    ) if owned else None
    if not target:
        await state.clear()
        await message.answer(FINANCE_NOTE_UNAVAILABLE)
        return
    calendar, event = target
    saved, note = await save_finance_note(
        session, owned[0].id, event, start_on=date.fromisoformat(draft["start_on"]), text=text, revision=draft["revision"],
    )
    event["note"] = note
    if saved:
        await session.commit()
        await message.answer("Итог сохранён.")
    else:
        await message.answer(FINANCE_NOTE_CONFLICT)
    await state.clear()
    await _show_current_finance(message, owned[0], calendar, selected=event)


async def finance_note_compare_button(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Показывает последние два итога темы владельцу оплаченного отчёта."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_FINANCE, show_alert=True)
        return
    match = FINANCE_COMPARE_CALLBACK.fullmatch(callback.data or "")
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(FINANCE_COMPARE_UNAVAILABLE, show_alert=True)
        return
    report_id = int(match[1])
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id, report_id=report_id)
    if owned is None:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    topics = finance_note_comparison_topics(await finance_note_history(session, report_id))
    topic = next((name for name in topics if _finance_topic_key(name) == match[2]), None)
    comparison = await compare_finance_notes(session, report_id, topic) if topic else None
    if not comparison:
        await callback.answer(FINANCE_COMPARE_UNAVAILABLE, show_alert=True)
        return
    lines = [f"Последние два итога · {comparison['topic']}"]
    rows = []
    for note in comparison["entries"]:
        day = date.fromisoformat(note["day"])
        lines.append(f"{day:%d.%m.%Y}\n{note['text']}")
        rows.append([InlineKeyboardButton(text=f"Открыть итог за {day:%d.%m.%Y}",
                                          callback_data=_finance_note_view_callback(report_id, note))])
    lines.append(comparison["question"])
    await clear_practice_input(state)
    await callback.answer()
    await message.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                         parse_mode=None, protect_content=True)


def build_router() -> Router:
    """Подключает кнопки финансовых дат из личного плана."""
    router = Router(name="finance_reviews")
    router.callback_query.register(finance_review_button, F.data.startswith(FINANCE_REVIEW_ACTION))
    router.callback_query.register(finance_date_note_button, F.data.startswith(FINANCE_NOTE_ACTION))
    router.callback_query.register(finance_note_compare_button, F.data.startswith(FINANCE_COMPARE_ACTION))
    router.message.register(save_chat_finance_date_note, ReportPracticeStates.finance_date_note, is_profile_reply)
    return router
