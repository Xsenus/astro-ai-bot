"""Показывает итоги купленного плана и помогает назначить повтор упражнения."""

import re
from datetime import UTC, date, datetime
from itertools import combinations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import is_profile_reply
from app.bot.handlers.practice_schedule import practice_zone
from app.bot.handlers.report_practice import (
    PLAN_UNAVAILABLE, PRIVATE_PLAN, ReportPracticeStates, clear_practice_input, load_chat_practice,
)
from app.models.bot import Bot
from app.models.report import Report
from app.services.reports.interactive_practice import (
    PRACTICE_REPEAT_FILENAME, PRACTICE_RESULTS_FILENAME, PracticeResultChanged, PracticeVersionChanged,
    add_practice_month_continuation, find_practice_repeat, practice_payload, render_practice_repeat, render_practice_results,
    update_practice_repeat,
)
from app.services.reports.practice_links import (
    PRACTICE_REVIEW_ACTION, month_report_callback, practice_report_callback, practice_review_callback, telegram_practice_link,
)
from app.services.reports.practice_repeat_reminders import (
    REPEAT_REMINDER_ACTION, REPEAT_REMINDER_KEY, repeat_reminder_key, repeat_reminder_view, set_repeat_reminder,
)
from app.utils.dates import parse_practice_date


REVIEW_ACTION = re.compile(
    rf"{PRACTICE_REVIEW_ACTION}([1-9][0-9]{{0,9}})"
    r"(?::(?:(txt|pick)|([1-4])-([1-4])|repeat:([1-4]):([0-9a-f]{24})|(check|finish|cancel|past)(?::([0-9a-f]{32}))?"
    rf"|saved:({REPEAT_REMINDER_KEY})))?"
)
REPEAT_REMINDER_CALLBACK = re.compile(rf"{REPEAT_REMINDER_ACTION}([1-9][0-9]{{0,9}}):([0-9a-f]{{32}}):([01])")


def _excerpt(text: str, limit: int) -> str:
    """Оставляет место для полных записей в одном сообщении Telegram."""
    return text if len(text) <= limit else f"{text[:limit - 1].rstrip()}…"


async def _show_review(
    message: Message, report_id: int, title: str, data: dict, selected: tuple[int, ...],
) -> None:
    """Показывает записи рядом с упражнениями и вопросом для сравнения."""
    from aiogram.types import LinkPreviewOptions

    lines = [f"Итоги практики · {_excerpt(title, 100)}", f"Выполнено {data['summary']['completed']} из {len(data['weeks'])}"]
    recorded = [week["number"] for week in data["weeks"] if week["entry"]]
    if completed := [str(week["number"]) for week in data["weeks"] if week["completed"]]:
        lines.append(f"Выполненные недели · {', '.join(completed)}")
    if len(selected) == 2:
        lines.append(f"Сравнение недель {selected[0]} и {selected[1]}")
    for number in selected:
        step = data["weeks"][number - 1]
        lines.extend((
            f"Неделя {number} · {_excerpt(step['title'], 72)}",
            _excerpt(step["action"], 245),
            f"Ориентир · {_excerpt(step['result'], 180)}",
            f"Моя запись\n{step['entry']['text']}",
        ))
    if selected:
        lines.append(data["comparison_question"])
    if not recorded and data["archived_entries"]:
        lines.append("Итоги прежних версий доступны в текстовом файле.")
    key = practice_review_callback(report_id)
    rows = []
    if month := data.get("month_continuation"):
        if month["period"]:
            review = date.fromisoformat(month["next_review_on"])
            lines.append(f"Следующая сверка · {month['next_title']} · {review:%d.%m.%Y}")
            lines.append(_excerpt(month["action"], 280))
            lines.append("Возьми один вывод из недель и проверь его в следующем упражнении.")
            label = "Открыть месяц для двоих" if month["paired"] else "Открыть личный месяц"
        else:
            label = "Открыть дневник отчёта"
        rows.append([InlineKeyboardButton(text=label, callback_data=month_report_callback(report_id, month["period"]))])
        if month["period"] and recorded:
            rows.append([InlineKeyboardButton(
                text="Выбрать вывод недели", callback_data=f"{month_report_callback(report_id, month['period'])}:week",
            )])
    if len(recorded) > 2:
        pairs = [InlineKeyboardButton(text=f"{first} и {second}", callback_data=f"{key}:{first}-{second}")
                 for first, second in combinations(recorded, 2)]
        rows.extend(pairs[i:i + 3] for i in range(0, len(pairs), 3))
    if selected:
        rows.append([InlineKeyboardButton(text=f"К неделе {number}", callback_data=practice_report_callback(report_id, number))
                     for number in selected])
    if recorded or completed:
        rows.append([InlineKeyboardButton(text="Запланировать повтор", callback_data=f"{key}:pick")])
    if active := data["repeat_review"]:
        day = date.fromisoformat(active["day"])
        rows.append([InlineKeyboardButton(text=f"Сверка повтора · {day:%d.%m.%Y}", callback_data=f"{key}:check")])
    if data["repeat_history"]:
        last = data["repeat_history"][0]
        day = date.fromisoformat(last["day"])
        lines.append(f"Последний повтор · неделя {last['week']} · {day:%d.%m.%Y}\n{_excerpt(last['result'], 420)}")
        rows.append([InlineKeyboardButton(text="История повторов", callback_data=f"{key}:past")])
    rows.append([InlineKeyboardButton(text="Скачать итоги (.txt)", callback_data=f"{key}:txt")])
    rows.append([InlineKeyboardButton(text="К упражнениям", callback_data=practice_report_callback(report_id))])
    await message.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None,
                         protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True))


async def _show_repeat_review(message: Message, report: Report, data: dict, session: AsyncSession) -> None:
    """Показывает исходный итог рядом с упражнением, назначенным на повтор."""
    key = practice_review_callback(report.id)
    active = data["repeat_review"]
    day = date.fromisoformat(active["day"])
    number = active["week"]
    week = data["weeks"][number - 1]
    lines = [
        f"Повтор упражнения · {day:%d.%m.%Y}", active.get("exercise_title", week["title"]),
        active.get("exercise_action", week["action"]), f"Что записать · {active.get('exercise_criterion', week['result'])}",
    ]
    if original := active.get("first_result"):
        lines.append(f"Первый результат\n{original}")
    rows = [
        [InlineKeyboardButton(text="Записать результат повтора", callback_data=f"{key}:finish:{active['revision']}")],
        [InlineKeyboardButton(text="Перенести", callback_data=f"{key}:repeat:{number}:{data['plan_key'][:24]}"),
         InlineKeyboardButton(text="Убрать дату", callback_data=f"{key}:cancel:{active['revision']}")],
        [InlineKeyboardButton(text="К итогам", callback_data=key)],
    ]
    if reminder := await repeat_reminder_view(session, report, active):
        if reminder["sent"]:
            lines.append("Напоминание отправлено.")
        elif reminder["attempted"]:
            lines.append("Попытка отправки завершена.")
        elif reminder["available"]:
            enabled = reminder["enabled"]
            label = "Отключить напоминание" if enabled else "Напомнить в Telegram"
            lines.append(f"Напоминание с {reminder['from_hour']:02d}:00 до {reminder['until_hour']:02d}:00"
                         f" · {reminder['timezone']}")
            rows.insert(-1, [InlineKeyboardButton(
                text=label, callback_data=f"{REPEAT_REMINDER_ACTION}{report.id}:{active['revision']}:{int(not enabled)}",
            )])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _show_repeat_history(message: Message, report_id: int, recorded: list[dict], index: int) -> None:
    """Показывает две сохранённые попытки и даёт перейти к соседним повторам."""
    attempt = recorded[index]
    day = date.fromisoformat(attempt["day"])
    key = practice_review_callback(report_id)
    lines = [f"История повторов · {index + 1} из {len(recorded)}\nНеделя {attempt['week']} · {day:%d.%m.%Y}"]
    if title := attempt.get("exercise_title"):
        lines.extend((title, attempt["exercise_action"], f"Что записать · {attempt['exercise_criterion']}"))
    if original := attempt.get("first_result"):
        lines.append(f"Первый результат\n{original}")
    lines.append(f"Результат повтора\n{attempt['result']}")
    adjacent = [(index - 1, "‹ Новее"), (index + 1, "Раньше ›")]
    navigation = [InlineKeyboardButton(text=label, callback_data=f"{key}:past:{recorded[target]['revision']}")
                  for target, label in adjacent if 0 <= target < len(recorded)]
    rows = [navigation] if navigation else []
    rows.append([InlineKeyboardButton(text="К итогам", callback_data=key)])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def send_linked_practice_repeat(
    message: Message, state: FSMContext, session: AsyncSession, bot_id: int, report_id: int, key: str,
) -> None:
    """Открывает точный повтор из календаря после проверки личного заказа."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_PLAN)
        return
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id, report_id=report_id)
    if owned is None:
        await message.answer(PLAN_UNAVAILABLE)
        return
    report, plan, progress = owned
    data = practice_payload(plan, progress)
    entry = find_practice_repeat(data, key)
    await clear_practice_input(state)
    if entry is None:
        await message.answer("Сверка по этой ссылке недоступна. Актуальные даты видны в итогах практики.",
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                                 InlineKeyboardButton(text="К итогам", callback_data=practice_review_callback(report_id)),
                             ]]))
    elif entry["result"]:
        history = data["repeat_history"]
        await _show_repeat_history(message, report_id, history, history.index(entry))
    else:
        await _show_repeat_review(message, report, data, session)


async def review_button(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Открывает итоги, выгружает архив или начинает выбор даты повтора."""
    message = callback.message
    match = REVIEW_ACTION.fullmatch(callback.data or "")
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_PLAN, show_alert=True)
        return
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    report_id = int(match[1])
    tool, first, last, repeat, version, revisit, revision, saved_key = match.groups()[1:]
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id, report_id=report_id,
                                     write=revisit == "cancel")
    if owned is None:
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    report, plan, progress = owned
    if tool == "txt":
        from aiogram.types import BufferedInputFile

        archive = await render_practice_results(session, report, plan, progress)
        if archive is None:
            await callback.answer("Сначала запиши итог или отметь выполненную неделю.", show_alert=True)
            return
        await callback.answer()
        await message.answer_document(BufferedInputFile(archive.encode("utf-8"), filename=PRACTICE_RESULTS_FILENAME))
        return
    data = practice_payload(plan, progress)
    if not data["has_results"]:
        await callback.answer("Сначала запиши итог или отметь выполненную неделю.", show_alert=True)
        return
    key = practice_review_callback(report.id)
    weeks = {week["number"]: week for week in data["weeks"] if week["completed"] or week["entry"]}
    recorded = [number for number, week in weeks.items() if week["entry"]]
    active = data["repeat_review"]
    if active:
        weeks.setdefault(active["week"], data["weeks"][active["week"] - 1])
    if saved_key:
        history = data["repeat_history"]
        active_matches = bool(active and repeat_reminder_key(active) == saved_key)
        matches = [index for index, entry in enumerate(history) if repeat_reminder_key(entry) == saved_key]
        if int(active_matches) + len(matches) != 1:
            await callback.answer("Этот повтор недоступен. Открой итоги практики.", show_alert=True)
            return
        await callback.answer()
        await clear_practice_input(state)
        if active_matches:
            await _show_repeat_review(message, report, data, session)
        else:
            await _show_repeat_history(message, report.id, history, matches[0])
        return
    if revisit == "past":
        history = data["repeat_history"]
        index = next((i for i, entry in enumerate(history) if revision is None or entry["revision"] == revision), None)
        if index is None:
            await callback.answer("Открой историю повторов из итогов практики.", show_alert=True)
            return
        await callback.answer()
        await clear_practice_input(state)
        await _show_repeat_history(message, report.id, history, index)
        return
    if revisit:
        if not active or (revisit != "check" and revision != active["revision"]):
            await callback.answer("Повтор изменился. Открой итоги заново.", show_alert=True)
            return
        await callback.answer()
        await clear_practice_input(state)
        if revisit == "check":
            await _show_repeat_review(message, report, data, session)
        elif revisit == "finish":
            await state.set_data({"report_id": report.id, "plan_key": plan.key, "revision": revision})
            await state.set_state(ReportPracticeStates.repeat_result)
            await message.answer("Что получилось при повторе и что ты сделаешь дальше?", protect_content=True,
                                 reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                                     InlineKeyboardButton(text="К сверке", callback_data=f"{key}:check"),
                                 ]]))
        else:
            update_practice_repeat(plan, progress, submitted_key=plan.key, revision=revision, action="cancel")
            await session.commit()
            await message.answer("Дата повтора убрана.", protect_content=True)
        return
    if repeat:
        number = int(repeat)
        if version != plan.key[:24] or number not in weeks:
            await callback.answer("Неделя изменилась. Открой итоги заново.", show_alert=True)
            return
        await state.set_data({
            "report_id": report.id, "plan_key": plan.key, "week": number,
            "revision": active["revision"] if active else None,
        })
        await state.set_state(ReportPracticeStates.repeat_date)
        await callback.answer()
        await message.answer(
            f"Когда повторить упражнение недели {number}? Напиши дату, например «15.12.2026» или «завтра».",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="К итогам", callback_data=key)]]),
        )
        return
    await clear_practice_input(state)
    if tool == "pick":
        if not weeks:
            await callback.answer("Выполни неделю или сохрани итог в текущем плане.", show_alert=True)
            return
        rows = [[InlineKeyboardButton(
            text=f"Неделя {number} · {_excerpt(week['title'], 29)}",
            callback_data=f"{key}:repeat:{number}:{plan.key[:24]}",
        )] for number, week in weeks.items()]
        rows.append([InlineKeyboardButton(text="К итогам", callback_data=key)])
        await callback.answer()
        await message.answer("Выбери упражнение для повтора.", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return
    selected = tuple(int(number) for number in (first, last) if number is not None)
    if selected and (selected[0] >= selected[-1] or any(number not in recorded for number in selected)):
        await callback.answer("Записи изменились. Открой итоги заново.", show_alert=True)
        return
    if not selected:
        selected = (recorded[0], recorded[-1]) if len(recorded) > 1 else tuple(recorded)
    await callback.answer()
    await _show_review(message, report.id, report.title, await add_practice_month_continuation(session, report, data), selected)


async def save_repeat_date(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Сохраняет повтор и выдаёт отдельное календарное событие."""
    if message.chat.type != "private" or not message.from_user:
        return
    data = await state.get_data()
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id,
                                     report_id=data["report_id"], write=True)
    if owned is None:
        await state.clear()
        await message.answer(PLAN_UNAVAILABLE)
        return
    report, plan, progress = owned
    zone = await practice_zone(session, report, progress)
    try:
        day = parse_practice_date(message.text or "", datetime.now(UTC).astimezone(zone).date())
    except ValueError as exc:
        await message.answer(str(exc))
        return
    bot = await session.get(Bot, bot_id)
    link = telegram_practice_link(bot, report.id) if bot else None
    try:
        update_practice_repeat(plan, progress, submitted_key=data["plan_key"], revision=data.get("revision"),
                               action="schedule", week=data["week"], day=day)
        content = render_practice_repeat(report, plan, progress, submitted_key=data["plan_key"], week=data["week"], day=day, link=link)
        if content is None:
            raise ValueError("Выбери выполненную неделю или неделю с записью.")
    except ValueError as exc:
        await state.clear()
        button = InlineKeyboardButton(text="К итогам", callback_data=practice_review_callback(report.id))
        error = "Упражнение или запись изменились. Выбери неделю заново." if isinstance(exc, PracticeVersionChanged) else str(exc)
        await message.answer(error,
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))
        return
    await session.commit()
    await state.clear()
    from aiogram.types import BufferedInputFile

    await message.answer_document(
        BufferedInputFile(content.encode("utf-8"), filename=PRACTICE_REPEAT_FILENAME),
        caption=f"Повтор упражнения недели {data['week']} · {day:%d.%m.%Y}. Дата сохранена в «Ближайших сверках».",
        protect_content=True, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="К сверке повтора", callback_data=f"{practice_review_callback(report.id)}:check"),
        ]]),
    )


async def save_repeat_result(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Сохраняет результат повторной попытки отдельно от первой записи."""
    if message.chat.type != "private" or not message.from_user:
        return
    data = await state.get_data()
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id,
                                     report_id=data["report_id"], write=True)
    if owned is None:
        await state.clear()
        await message.answer(PLAN_UNAVAILABLE)
        return
    report, plan, progress = owned
    try:
        update_practice_repeat(plan, progress, submitted_key=data["plan_key"], revision=data["revision"],
                               action="finish", result=message.text or "")
    except (PracticeResultChanged, PracticeVersionChanged) as exc:
        await state.clear()
        await message.answer(str(exc))
        return
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await session.commit()
    await state.clear()
    await message.answer("Результат повтора сохранён в итогах практики.", protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                             InlineKeyboardButton(text="К итогам", callback_data=practice_review_callback(report.id)),
                         ]]))


async def repeat_reminder_button(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Включает или отзывает напоминание из личного чата по редакции повтора."""
    message = callback.message
    match = REPEAT_REMINDER_CALLBACK.fullmatch(callback.data or "")
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_PLAN, show_alert=True)
        return
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id,
                                     report_id=int(match[1]), write=True)
    if owned is None:
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    report, plan, progress = owned
    data = practice_payload(plan, progress)
    active = data["repeat_review"]
    if not active or active["revision"] != match[2]:
        await callback.answer("Повтор изменился. Открой сверку заново.", show_alert=True)
        return
    enabled = match[3] == "1"
    try:
        await set_repeat_reminder(session, report, active, match[2], enabled)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await session.commit()
    await callback.answer("Напоминание включено." if enabled else "Напоминание отключено.")
    await _show_repeat_review(message, report, data, session)


def build_router() -> Router:
    """Подключает итоги, сравнение и выбор даты повтора."""
    router = Router(name="practice_review")
    router.callback_query.register(review_button, F.data.startswith(PRACTICE_REVIEW_ACTION))
    router.callback_query.register(repeat_reminder_button, F.data.startswith(REPEAT_REMINDER_ACTION))
    router.message.register(save_repeat_date, ReportPracticeStates.repeat_date, is_profile_reply)
    router.message.register(save_repeat_result, ReportPracticeStates.repeat_result, is_profile_reply)
    return router
