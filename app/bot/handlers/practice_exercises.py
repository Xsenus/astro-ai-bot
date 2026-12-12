"""Задаёт вопросы листа по одному и сохраняет ответы в итог недели."""

import re
from datetime import date
from secrets import token_hex

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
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
from app.models.report_practice import ReportPracticeProgress
from app.services.reports.finance_followup_reminders import (
    FINANCE_CHECKIN, FINANCE_REMINDER_ACTION, finance_followup_reminder_view, set_finance_followup_reminder,
)
from app.services.reports.interactive_practice import (
    CHILD_SUPPORT_FILENAME,
    CHILD_SUPPORT_OUTCOME_LIMIT,
    FINANCE_FOLLOWUP_FILENAME,
    MISSING_CHECKIN,
    PAIR_CHECKIN_FILENAME,
    WEEK_RESULT_LIMIT,
    InteractivePractice,
    PracticeResultChanged,
    PracticeVersionChanged,
    child_support_outcome,
    current_practice_entries,
    pending_finance_repeat_week,
    practice_checkin_calendar,
    practice_review_day,
    render_practice_calendar,
    save_child_support_outcome,
    save_finance_followup,
    save_finance_measurement,
    save_paid_practice_result,
    save_pair_checkin_day,
)
from app.services.reports.month_journal import month_for_career_checkin, month_for_child_support, month_for_pair_agreement
from app.services.reports.pair_checkin_reminders import (
    PAIR_REMINDER_ACTION, pair_checkin_reminder_view, set_pair_checkin_reminder,
)
from app.services.reports.practice_exercises import (
    FINANCE_CONTROL,
    PAIR_AGREEMENT,
    PAIR_AGREEMENT_FIELD_LIMIT,
    PracticeExercise,
    career_checkin,
    child_support_checkin,
    child_support_view,
    exercise_answers,
    finance_measurement_view,
    pair_agreement_view,
    pair_checkin_edit_revision,
    pair_checkin_view,
    parse_pair_checkin_day,
    request_review_view,
    practice_exercises,
    render_exercise_note,
)
from app.services.reports.practice_links import (
    PRACTICE_EXERCISE_ACTION,
    PRACTICE_EXERCISE_SECTIONS,
    month_report_callback,
    practice_exercise_callback,
    practice_report_callback,
    practice_schedule_callback,
    telegram_practice_link,
)
from app.services.reports.saved_trials import TRANSFER_MEASUREMENT, TRANSFER_OBSERVATIONS, matching_trial_notes

EXERCISE_CALLBACK = re.compile(
    rf"{PRACTICE_EXERCISE_ACTION}([1-9][0-9]{{0,9}}):({'|'.join(PRACTICE_EXERCISE_SECTIONS)})"
    r"(?::(start|transfer|skip|review|save|calendar|reschedule|field[0-4])(?::([0-9a-f]{10}))?)?"
)
UNAVAILABLE = "Упражнение недоступно. Открой оплаченный отчёт с аккаунта покупки."
PRIVATE_CHAT = "Открой упражнение в личном чате с ботом."
FIELD_LIMIT = 160
CHECKIN_REMINDER_CALLBACK = re.compile(
    rf"({FINANCE_REMINDER_ACTION}|{PAIR_REMINDER_ACTION})([1-9][0-9]{{0,9}})"
    r":(\d{4}-\d{2}-\d{2}):([0-9a-f]{10}):([01])"
)


def _append_checkin_reminder(lines: list[str], rows: list, report_id: int, prefix: str, reminder: dict | None) -> None:
    """Показывает согласие и часы отправки рядом с сохранённой датой."""
    if not reminder:
        return
    if reminder["available"]:
        enabled = reminder["enabled"]
        label = "Отключить напоминание" if enabled else "Напомнить о сверке"
        callback = f"{prefix}{report_id}:{reminder['review_on']}:{reminder['revision'][:10]}:{int(not enabled)}"
        rows.append([InlineKeyboardButton(text=label, callback_data=callback)])
        if enabled:
            lines.append(
                f"Напоминание включено на день сверки · {reminder['timezone']}, "
                f"с {reminder['from_hour']:02d}:00 до {reminder['until_hour']:02d}:00."
            )
    elif reminder["sent"]:
        lines.append("Напоминание о сверке уже отправлено.")


def _active_exercise(
    plan: InteractivePractice, progress: ReportPracticeProgress | None, key: str,
) -> PracticeExercise | None:
    """Находит лист для текущих сохранённых условий."""
    return next((sheet for sheet in practice_exercises(plan, current_practice_entries(plan, progress))
                 if sheet.key == key), None)


async def _trial_exercise_answers(
    session: AsyncSession, report: Report, plan: InteractivePractice, sheet: PracticeExercise,
) -> list[str]:
    """Читает поля подходящей пробы для того же листа оплаченного отчёта."""
    if sheet.key not in {"obs", "fin1", "request", "talk", "vipgoal", "career1"} or plan.source != "report":
        return []
    notes = await matching_trial_notes(
        session, report, plan.steps, week=sheet.week,
        child_observations=plan.child_observations, finance_worksheet=plan.finance_worksheet,
    )
    if not notes:
        return []
    note = notes[0]
    if sheet.key == "obs":
        return note.get("observation_answers", [])
    if sheet.measurement_focus:
        return note.get("measurement_answers", [])
    transfer = note.get("exercise_transfer") or {}
    return transfer["values"] if transfer.get("exercise") == sheet.key else []


async def _show_exercise(
    message: Message, session: AsyncSession, report: Report, sheet: PracticeExercise,
    plan: InteractivePractice, progress: ReportPracticeProgress | None,
) -> None:
    """Показывает инструкцию из PDF и состояние сохранённых ответов."""
    entries = current_practice_entries(plan, progress)
    entry = entries.get(sheet.week)
    index, answers = exercise_answers(sheet, entry["text"] if entry else "")
    report_id = report.id
    key = practice_exercise_callback(report_id, sheet.key)
    rows = [[InlineKeyboardButton(text="Продолжить ответы" if index is not None else "Ответить по шагам",
                                  callback_data=f"{key}:start")]]
    trial = await _trial_exercise_answers(session, report, plan, sheet)
    if any(value and not answers[field] for field, value in enumerate(trial)):
        label = TRANSFER_MEASUREMENT if sheet.measurement_focus else TRANSFER_OBSERVATIONS
        rows.append([InlineKeyboardButton(text=label, callback_data=f"{key}:transfer")])
    rows.append([InlineKeyboardButton(text=f"К итогу недели {sheet.week}", callback_data=practice_report_callback(report_id, sheet.week))])
    rows.extend([InlineKeyboardButton(text=item.title, callback_data=practice_exercise_callback(report_id, item.key))]
                for item in practice_exercises(plan, entries) if item.key != sheet.key)
    lines = [sheet.title, *sheet.intro]
    if sheet.key == "career4" and (checkin := career_checkin(plan, entries)):
        if destination := month_for_career_checkin(report, checkin):
            rows.append([InlineKeyboardButton(
                text="Открыть месяц сверки",
                callback_data=f"{month_report_callback(report.id, destination['period'])}:career",
            )])
        elif checkin["day"]:
            lines.append("Дата выходит за период этого отчёта.")
        else:
            lines.append("Чтобы открыть месяц сверки, запиши полную дату в поле «Дата и признак».")
    if sheet.key == "supportresult":
        outcome = child_support_outcome(plan, progress)
        current = outcome["current"]
        comparison = outcome.get("comparison")
        if comparison:
            previous = comparison["previous"]
            day = date.fromisoformat(previous["day"])
            lines.append(f"Прошлая сверка того же шага · {day:%d.%m.%Y}\n{previous['observed']}")
            if previous["decision"]:
                lines.append(f"Что решили дальше · {previous['decision']}")
            if current["observed"]:
                lines.append(f"Текущая сверка · {date.fromisoformat(current['day']):%d.%m.%Y}")
        lines.extend(f"{label} · {current[field]}" for label, field in (
            ("Что заметили при повторе", "observed"), ("Что попробуете дальше", "decision"),
        ) if current[field])
        if comparison:
            lines.append(comparison["question"])
        if destination := await month_for_child_support(session, report, current):
            rows.append([InlineKeyboardButton(
                text="Продолжить в плане месяца",
                callback_data=f"{month_report_callback(report.id, destination['period'])}:support",
            )])
    if index is not None:
        lines.append(f"Заполнено полей · {sum(bool(answer) for answer in answers)} из {len(answers)}.")
    financial = bool(sheet.measurement_focus) or sheet.key == "fincheck"
    if financial and (view := finance_measurement_view(plan.finance_worksheet, entries)):
        if sheet.key != FINANCE_CONTROL:
            lines.extend(f"{row['label']} · {row['first']} → {row['second']}. Изменение · {row['delta']}."
                         for row in view["comparison"] if row["first"] != "—" or row["second"] != "—")
        if sheet.measurement_focus and sheet.key != FINANCE_CONTROL and (
            repeat_week := pending_finance_repeat_week(plan, progress, measurements=view)
        ):
            rows.append([InlineKeyboardButton(text="Расписание замера", callback_data=practice_schedule_callback(report_id))])
            if progress and progress.starts_on:
                day = practice_review_day(progress.starts_on, repeat_week)
                lines.append(f"Повторный замер · {day:%d.%m.%Y} · неделя {repeat_week}")
                rows.append([InlineKeyboardButton(text="Скачать дату замера (.ics)", callback_data=f"{key}:calendar")])
            else:
                lines.append(f"Повторный замер · неделя {repeat_week}. Выбери дату начала в расписании.")
        if sheet.key == "fincheck" and (review := view["review"]):
            lines.extend(f"{field['label']} · {field['value']}" for field in review["fields"] if field["value"])
            if review["checkin"]:
                rows.append([InlineKeyboardButton(text="Скачать дату сверки (.ics)", callback_data=f"{key}:calendar")])
                _append_checkin_reminder(
                    lines, rows, report_id, FINANCE_REMINDER_ACTION,
                    await finance_followup_reminder_view(session, report, plan, progress),
                )
        if sheet.key in {"fincheck", FINANCE_CONTROL} and (control := (view["review"] or {}).get("control")):
            lines.append("Повторный и контрольный замеры")
            lines.extend(f"{row['label']} · {row['first']} → {row['second']} · изменение {row['delta']}"
                         for row in control["comparison"] if row["first"] != "—" or row["second"] != "—")
    pair = sheet.key in {"talk", "agreement"}
    if pair and (checkin := pair_checkin_view(plan.pair_conversation, entries)):
        if checkin["step"]:
            lines.append(f"Договорились попробовать · {checkin['step']}")
        if checkin["criterion"]:
            lines.append(f"Признак результата · {checkin['criterion']}")
        if pair_checkin_edit_revision(plan, entries, checkin):
            label = "Перенести дату сверки" if checkin["day"] else "Выбрать дату сверки"
            rows.append([InlineKeyboardButton(text=label, callback_data=f"{key}:reschedule")])
        if checkin["day"]:
            day = date.fromisoformat(checkin["day"])
            lines.append(f"Сверка · {day:%d.%m.%Y}")
            rows.append([InlineKeyboardButton(text="Скачать дату сверки (.ics)", callback_data=f"{key}:calendar")])
            _append_checkin_reminder(
                lines, rows, report_id, PAIR_REMINDER_ACTION,
                await pair_checkin_reminder_view(session, report, plan, progress),
            )
    if sheet.key == PAIR_AGREEMENT:
        agreement = pair_agreement_view(plan.pair_conversation, plan.relationship_practice, entries)
        for field in agreement["fields"]:
            if field["before"]:
                lines.append(f"{field['label']}\nВ первом разговоре · {field['before']}")
        if agreement["legacy"]:
            lines.append(f"Ранее записали вместе · {agreement['legacy']}")
        if destination := await month_for_pair_agreement(session, report, agreement):
            rows.append([InlineKeyboardButton(
                text="Перенести пробу в план месяца",
                callback_data=f"{month_report_callback(report.id, destination['period'])}:pair",
            )])
    if sheet.key == "support" and (previous := child_support_view(plan.child_observations, entries)):
        lines.append("Наблюдения первой недели")
        for group in previous["groups"]:
            episodes = [f"{item['number']}. {item['text']}" for item in group["episodes"]]
            lines.append("\n".join((group["title"], *(episodes or ["Пока нет записей."]))))
        if previous["decision"]:
            lines.append(f"Что решили попробовать · {previous['decision']}")
    if sheet.key == "support" and (followup := child_support_checkin(plan.child_observations, entries)):
        if followup["step"]:
            lines.append(f"Что стоит повторить · {followup['step']}")
        if followup["day"]:
            day = date.fromisoformat(followup["day"])
            lines.append(f"Повторная сверка · {day:%d.%m.%Y}")
            rows.append([InlineKeyboardButton(text="Скачать дату сверки (.ics)", callback_data=f"{key}:calendar")])
    if sheet.key == "requestreview" and (review := request_review_view(plan.relationship_practice, entries)):
        if review["previous"]:
            lines.append("Из второй недели")
            lines.extend(f"{field['label']} · {field['value']}" for field in review["previous"])
        else:
            lines.append("Можешь записать просьбу и отклик во второй неделе или подвести итог по памяти.")
    await message.answer("\n\n".join(lines), parse_mode=None,
                         protect_content=financial or pair or sheet.key in {
                             "obs", "support", "supportresult", "request", "requestreview", "vipgoal",
                             "career1", "career2", "career3", "career4",
                         },
                         link_preview_options=LinkPreviewOptions(is_disabled=True),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def send_chat_exercise(
    message: Message, *, state: FSMContext, session: AsyncSession, bot_id: int, report_id: int, exercise: str,
) -> None:
    """Открывает лист из ссылки PDF после проверки покупателя."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_CHAT)
        return
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id, report_id=report_id)
    if owned is None or (sheet := _active_exercise(owned[1], owned[2], exercise)) is None:
        await message.answer(UNAVAILABLE)
        return
    await clear_practice_input(state)
    await _show_exercise(message, session, owned[0], sheet, owned[1], owned[2])


async def checkin_reminder_button(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Меняет согласие только у владельца текущей редакции сверки."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private" or message.chat.id != callback.from_user.id:
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    match = CHECKIN_REMINDER_CALLBACK.fullmatch(callback.data or "")
    if not match or int(match[2]) > 2_147_483_647:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id,
                                     report_id=int(match[2]), write=True)
    paired = match[1] == PAIR_REMINDER_ACTION
    exercise = PAIR_AGREEMENT if paired else FINANCE_CHECKIN
    if owned is None or (sheet := _active_exercise(owned[1], owned[2], exercise)) is None:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    report, plan, progress = owned
    enabled = match[5] == "1"
    set_reminder = set_pair_checkin_reminder if paired else set_finance_followup_reminder
    try:
        await set_reminder(session, report, date.fromisoformat(match[3]), match[4], enabled)
    except ValueError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await session.commit()
    await callback.answer("Напоминание включено." if enabled else "Напоминание отключено.")
    await _show_exercise(message, session, report, sheet, plan, progress)


def _answer_limit(sheet: PracticeExercise, data: dict, index: int) -> int:
    """Учитывает место, занятое прежним итогом, подписями и другими ответами."""
    if sheet.key == "supportresult":
        return CHILD_SUPPORT_OUTCOME_LIMIT
    answers = list(data["answers"])
    answers[index] = ""
    used = len(render_exercise_note(sheet, data["previous"], answers)) + 1
    field_limit = PAIR_AGREEMENT_FIELD_LIMIT if sheet.key == PAIR_AGREEMENT else FIELD_LIMIT
    return max(0, min(field_limit, WEEK_RESULT_LIMIT - used))


async def _show_draft(message: Message, state: FSMContext, sheet: PracticeExercise, data: dict) -> None:
    """Показывает один вопрос или защищённый предварительный просмотр перед сохранением."""
    nonce = token_hex(5)
    await state.update_data(nonce=nonce)
    key = practice_exercise_callback(data["report_id"], sheet.key)
    answers, index = data["answers"], data["index"]
    if index is None:
        lines = ["Проверь ответы перед сохранением."]
        edits = []
        for number, ((label, _), answer) in enumerate(zip(sheet.fields, answers), 1):
            lines.append(f"{label} · {answer or 'пока без ответа'}")
            edits.append(InlineKeyboardButton(text=f"Поле {number}", callback_data=f"{key}:field{number - 1}:{nonce}"))
        rows = [edits[start:start + 3] for start in range(0, len(edits), 3)]
        if any(answers) or sheet.measurement_focus or sheet.key in {"fincheck", "supportresult"}:
            rows.append([InlineKeyboardButton(text="Сохранить ответы", callback_data=f"{key}:save:{nonce}")])
        if any(not answers[field] for field in data.get("trial_fields", ())):
            label = TRANSFER_MEASUREMENT if sheet.measurement_focus else TRANSFER_OBSERVATIONS
            rows.append([InlineKeyboardButton(text=label, callback_data=f"{key}:transfer:{nonce}")])
    else:
        label, hint = sheet.fields[index]
        limit = _answer_limit(sheet, data, index)
        lines = [f"Вопрос {index + 1} из {len(sheet.fields)} · {label}", hint]
        lines.append(f"Напиши до {limit} символов." if limit else "В итоге недели закончилось место. Сократи другой ответ или пропусти поле.")
        rows = [[InlineKeyboardButton(text="Оставить пустым" if answers[index] else "Пропустить",
                                      callback_data=f"{key}:skip:{nonce}"),
                 InlineKeyboardButton(text="К черновику", callback_data=f"{key}:review:{nonce}")]]
    rows.append([InlineKeyboardButton(text="Отменить черновик", callback_data=key)])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         link_preview_options=LinkPreviewOptions(is_disabled=True), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _advance_answer(message: Message, state: FSMContext, sheet: PracticeExercise, data: dict, answer: str) -> None:
    """Меняет ответ и переходит к следующему полю или предпросмотру."""
    index = data["index"]
    limit = _answer_limit(sheet, data, index)
    if len(answer) > limit:
        await message.answer(f"Сократи ответ до {limit} символов." if limit else "Пропусти поле или сократи другой ответ в черновике.")
        return
    answers = list(data["answers"])
    answers[index] = answer
    next_index = None if data.get("review_after_answer") or index + 1 == len(answers) else index + 1
    data = await state.update_data(answers=answers, index=next_index, review_after_answer=False)
    await _show_draft(message, state, sheet, data)


async def practice_exercise_button(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Проверяет оплату и версию черновика перед каждым действием."""
    message = callback.message
    match = EXERCISE_CALLBACK.fullmatch(callback.data or "")
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    report_id, exercise, action, nonce = match.groups()
    rid = int(report_id)
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id, report_id=rid, write=action == "save")
    if owned is None or (sheet := _active_exercise(owned[1], owned[2], exercise)) is None:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    report, plan, progress = owned
    if action == "reschedule":
        entries = current_practice_entries(plan, progress)
        checkin = pair_checkin_view(plan.pair_conversation, entries)
        revision = pair_checkin_edit_revision(plan, entries, checkin)
        if sheet.key not in {"talk", PAIR_AGREEMENT} or not revision:
            await callback.answer("Дата этой сверки больше недоступна для изменения.", show_alert=True)
            return
        await state.set_state(ReportPracticeStates.pair_checkin_date)
        await state.set_data({"report_id": rid, "exercise": sheet.key, "plan_key": plan.key, "revision": revision})
        await callback.answer()
        rows = [[InlineKeyboardButton(text="Вернуться к сверке", callback_data=practice_exercise_callback(rid, sheet.key))]]
        await message.answer("На какой день назначить сверку? Отправь полную дату, например «15 декабря 2026».",
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), protect_content=True)
        return
    if action == "calendar":
        if sheet.measurement_focus and sheet.key != FINANCE_CONTROL:
            week = pending_finance_repeat_week(plan, progress)
            bot = await session.get(Bot, bot_id)
            link = telegram_practice_link(bot, rid) if bot else None
            body = render_practice_calendar(report, plan, progress, week=week, link=link) if week else None
            if body is None:
                await callback.answer("Для календаря нужен открытый повторный замер с датой.", show_alert=True)
                return
            await callback.answer()
            await message.answer_document(
                BufferedInputFile(body.encode("utf-8"), filename=f"astro-ai-practice-week-{week}.ics"),
                protect_content=True,
            )
            return
        calendars = {
            "talk": ("pair", PAIR_CHECKIN_FILENAME), "agreement": ("pair", PAIR_CHECKIN_FILENAME),
            "support": ("support", CHILD_SUPPORT_FILENAME), "fincheck": ("finance-followup", FINANCE_FOLLOWUP_FILENAME),
        }
        if sheet.key not in calendars:
            await callback.answer(UNAVAILABLE, show_alert=True)
            return
        kind, filename = calendars[sheet.key]
        bot = await session.get(Bot, bot_id)
        link = telegram_practice_link(bot, rid) if bot else None
        calendar = practice_checkin_calendar(report, plan, progress, kind=kind, link=link)
        if calendar is None:
            await callback.answer(MISSING_CHECKIN[kind], show_alert=True)
            return
        await callback.answer()
        await message.answer_document(BufferedInputFile(calendar.body, filename=filename),
                                      protect_content=True)
        return
    if action is None:
        await clear_practice_input(state)
        await callback.answer()
        await _show_exercise(message, session, report, sheet, plan, progress)
        return
    if action in {"start", "transfer"}:
        trial = await _trial_exercise_answers(session, report, plan, sheet)
        entry = current_practice_entries(plan, progress).get(sheet.week)
        checkin = None
        if sheet.key == "supportresult":
            checkin = child_support_outcome(plan, progress)["current"]
            previous = ""
            answers = [checkin["observed"], checkin["decision"]]
            block = 0 if checkin["observed"] else None
            revision = checkin["revision"]
        else:
            previous = entry["text"] if entry else ""
            block, answers = exercise_answers(sheet, previous)
            revision = entry["revision"] if entry else None
            if action == "start" and block is None and len(render_exercise_note(sheet, previous, answers)) + 2 > WEEK_RESULT_LIMIT:
                await callback.answer("В итоге недели мало места. Сократи свободный текст в плане и открой лист снова.", show_alert=True)
                return
        data = {"report_id": rid, "exercise": exercise, "plan_key": plan.key, "version": sheet.version,
                "revision": revision, "previous": previous, "checkin_key": checkin["key"] if checkin else None,
                "answers": answers, "index": 0 if block is None else None,
                "trial_fields": [field for field, value in enumerate(trial) if value]}
        if action == "transfer":
            active = await state.get_data() if await state.get_state() == ReportPracticeStates.exercise.state else {}
            same = (rid, exercise, sheet.version, plan.key) == (
                active.get("report_id"), active.get("exercise"), active.get("version"), active.get("plan_key"),
            )
            if nonce and (not same or nonce != active.get("nonce")):
                await callback.answer("Эта кнопка относится к прежнему черновику. Открой лист заново.", show_alert=True)
                return
            if same and revision != active.get("revision"):
                await callback.answer("Запись изменилась в другом окне. Открой актуальный лист перед переносом.", show_alert=True)
                return
            if not trial:
                await callback.answer("Подходящие ответы из пробы недоступны.", show_alert=True)
                return
            if previous.splitlines().count(sheet.marker) != int(block is not None):
                await callback.answer("Проверь разметку листа в итоге недели перед переносом.", show_alert=True)
                return
            current = active["answers"] if same else answers
            merged = [answer or candidate for answer, candidate in zip(current, trial, strict=True)]
            if merged == current:
                await callback.answer("Подходящие поля уже заполнены.", show_alert=True)
                return
            if len(render_exercise_note(sheet, previous, merged)) > WEEK_RESULT_LIMIT:
                await callback.answer("Для переноса мало места. Сократи текст в итоге недели или черновике.", show_alert=True)
                return
            data.update(answers=merged, index=None)
        await state.set_data(data)
        await state.set_state(ReportPracticeStates.exercise)
        await callback.answer()
        await _show_draft(message, state, sheet, data)
        return

    data = await state.get_data()
    if not nonce or (rid, exercise, nonce) != (data.get("report_id"), data.get("exercise"), data.get("nonce")):
        await callback.answer("Эта кнопка относится к прежнему черновику. Открой лист заново.", show_alert=True)
        return
    if (plan.key, sheet.version) != (data["plan_key"], data["version"]):
        await state.clear()
        await callback.answer("Упражнение обновилось. Открой лист заново.", show_alert=True)
        return
    if action == "save":
        can_clear = bool(sheet.measurement_focus) or sheet.key in {"fincheck", "supportresult"}
        if data["index"] is not None or (not any(data["answers"]) and not can_clear):
            await callback.answer("Проверь хотя бы один ответ перед сохранением.", show_alert=True)
            return
        try:
            options = {"report_id": rid, "plan": plan, "progress": progress, "submitted_key": data["plan_key"],
                       "week": sheet.week, "revision": data["revision"]}
            if sheet.measurement_focus:
                progress = save_finance_measurement(session, values=data["answers"], control=sheet.key == FINANCE_CONTROL, **options)
            elif sheet.key == "fincheck":
                progress = save_finance_followup(session, values=data["answers"], **options)
            elif sheet.key == "supportresult":
                observed, decision = data["answers"]
                save_child_support_outcome(plan, progress, checkin_key=data["checkin_key"],
                                           observed=observed, decision=decision, revision=data["revision"])
            elif sheet.key == PAIR_AGREEMENT:
                progress = await save_paid_practice_result(session, text="", agreement_answers=data["answers"], **options)
            else:
                text = render_exercise_note(sheet, data["previous"], data["answers"])
                progress = await save_paid_practice_result(session, text=text, **options)
        except (PracticeResultChanged, PracticeVersionChanged) as exc:
            await session.rollback()
            await state.clear()
            await callback.answer(str(exc), show_alert=True)
            return
        except ValueError as exc:
            await session.rollback()
            await callback.answer(str(exc), show_alert=True)
            return
        await session.commit()
        await state.clear()
        await callback.answer("Итог сверки сохранён." if sheet.key == "supportresult"
                              else f"Ответы сохранены в итог недели {sheet.week}.")
        await _show_exercise(message, session, report, sheet, plan, progress)
        return
    if action == "skip" and data["index"] is not None:
        await callback.answer()
        await _advance_answer(message, state, sheet, data, "")
        return
    index = int(action[-1]) if action.startswith("field") else None
    if index is not None and index >= len(sheet.fields):
        await callback.answer("Этого поля нет в упражнении.", show_alert=True)
        return
    data = await state.update_data(index=index, review_after_answer=index is not None)
    await callback.answer()
    await _show_draft(message, state, sheet, data)


async def answer_practice_exercise(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Принимает ответ для текущего вопроса в приватном черновике."""
    if message.chat.type != "private" or not message.from_user:
        return
    data = await state.get_data()
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id, report_id=data["report_id"])
    if owned is None or (sheet := _active_exercise(owned[1], owned[2], data["exercise"])) is None:
        await state.clear()
        await message.answer(UNAVAILABLE)
        return
    if (owned[1].key, sheet.version) != (data["plan_key"], data["version"]):
        await state.clear()
        await message.answer("Упражнение обновилось. Открой лист заново.")
        return
    if data["index"] is None:
        await message.answer("Выбери поле для изменения или нажми «Сохранить ответы».")
        return
    await _advance_answer(message, state, sheet, data, " ".join((message.text or "").split()))


async def answer_pair_checkin_day(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Принимает полную дату и сохраняет её под блокировкой оплаченного отчёта."""
    if message.chat.type != "private" or not message.from_user:
        return
    try:
        day = parse_pair_checkin_day(message.text or "")
    except ValueError as exc:
        await message.answer(str(exc), protect_content=True)
        return
    data = await state.get_data()
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id,
                                    report_id=data["report_id"], write=True)
    if owned is None or (sheet := _active_exercise(owned[1], owned[2], data["exercise"])) is None:
        await session.rollback()
        await state.clear()
        await message.answer(UNAVAILABLE, protect_content=True)
        return
    report, plan, progress = owned
    try:
        saved = await save_pair_checkin_day(session, report_id=report.id, plan=plan, progress=progress,
                                            submitted_key=data["plan_key"], day=day, revision=data["revision"])
    except ValueError as exc:
        await session.rollback()
        await state.clear()
        key = practice_exercise_callback(data["report_id"], data["exercise"])
        rows = [[InlineKeyboardButton(text="Открыть сверку", callback_data=key)]]
        await message.answer(str(exc), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), protect_content=True)
        return
    await session.commit()
    await state.clear()
    await message.answer(f"Дата сверки сохранена · {day:%d.%m.%Y}.", protect_content=True)
    await _show_exercise(message, session, report, sheet, plan, saved)


def build_router() -> Router:
    """Подключает вопросы, предпросмотр и сохранение ответов в четырёхнедельном плане."""
    router = Router(name="practice_exercises")
    router.callback_query.register(practice_exercise_button, F.data.startswith(PRACTICE_EXERCISE_ACTION))
    router.callback_query.register(checkin_reminder_button, F.data.startswith((FINANCE_REMINDER_ACTION, PAIR_REMINDER_ACTION)))
    router.message.register(answer_pair_checkin_day, ReportPracticeStates.pair_checkin_date, is_profile_reply)
    router.message.register(answer_practice_exercise, ReportPracticeStates.exercise, is_profile_reply)
    return router
