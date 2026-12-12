"""Ведёт четырёхнедельный план купленного PDF в личном Telegram."""

import re
from datetime import date

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
    WebAppInfo,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import is_profile_reply
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.models.user import User
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository
from app.services.reports.finance_calendar import CURRENT_FINANCE_TITLE, finance_review_on
from app.services.reports.first_step_feedback import (
    FIRST_STEP_CALLBACK, FIRST_STEP_CHOICES, first_step_available, first_step_feedback, save_first_step_feedback,
)
from app.services.reports.interactive_practice import (
    WEEK_RESULT_LIMIT,
    InteractivePractice,
    PracticeResultChanged,
    PracticeVersionChanged,
    current_practice_entries,
    load_report_practice,
    mark_practice_week,
    practice_payload,
    progress_for_update,
    save_paid_practice_result,
)
from app.services.reports.practice_exercises import practice_exercises
from app.services.reports.practice_links import (
    REPORT_PLAN_ACTION,
    current_finance_callback,
    finance_review_callback,
    miniapp_practice_url,
    miniapp_saved_trials_url,
    practice_exercise_callback,
    practice_queue_callback,
    practice_report_callback,
    practice_review_callback,
    practice_schedule_callback,
)
from app.services.reports.saved_trials import TRANSFER_MEASUREMENT, TRANSFER_OBSERVATIONS, matching_trial_notes

PLAN_CALLBACK = re.compile(
    rf"{REPORT_PLAN_ACTION}([1-9][0-9]{{0,9}})"
    r"(?::([1-4])(?::(done|undo|write|read|previous|trial|cards):([0-9a-f]{24}))?)?"
)
PLAN_UNAVAILABLE = "Этот план недоступен. Открой его с аккаунта покупки."
PRIVATE_PLAN = "Открой план в личном чате с ботом."
FIRST_STEP_QUERY = re.compile(rf"{FIRST_STEP_CALLBACK}([1-9][0-9]{{0,9}})(?::(found|example|find|clear))?")


class ReportPracticeStates(StatesGroup):
    """Хранит черновик результата, даты начала или даты повтора."""

    writing = State()
    schedule_date = State()
    repeat_date = State()
    repeat_result = State()
    exercise = State()
    finance_date_note = State()
    pair_checkin_date = State()


async def clear_practice_input(state: FSMContext) -> None:
    """Закрывает редактор плана при переходе к другой карточке."""
    if await state.get_state() in {
        ReportPracticeStates.writing.state, ReportPracticeStates.schedule_date.state, ReportPracticeStates.repeat_date.state,
        ReportPracticeStates.exercise.state, ReportPracticeStates.finance_date_note.state,
        ReportPracticeStates.repeat_result.state, ReportPracticeStates.pair_checkin_date.state,
    }:
        await state.clear()


async def load_chat_practice(
    session: AsyncSession, *, bot_id: int, telegram_id: int, report_id: int, write: bool = False,
) -> tuple[Report, InteractivePractice, ReportPracticeProgress | None] | None:
    """Проверяет покупателя и при записи блокирует план от параллельного изменения."""
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=telegram_id)
    return await load_report_practice(session, bot_id=bot_id, user=user, report_id=report_id, for_update=write)


async def _show_week(
    message: Message, report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    week: int | None = None, *, session: AsyncSession,
) -> None:
    """Показывает упражнение, срок сверки и кнопки работы с неделей."""
    data = practice_payload(plan, progress)
    weeks, summary = data["weeks"], data["summary"]
    week = week or summary["next_week"] or len(weeks)
    step = weeks[week - 1]
    key = practice_report_callback(report.id, week)
    version = plan.key[:24]
    lines = [
        f"План на четыре недели · {report.title}",
        f"Выполнено {summary['completed']} из {len(weeks)}",
        f"Неделя {week} · {step['title']}",
    ]
    if plan.source == "additional":
        lines.append("Дополнительная практика для этого отчёта.")
    if step.get("basis"):
        lines.append(step["basis"])
    lines.extend((step["action"], f"Что записать\n{step['result']}"))
    if step["review_on"]:
        lines.append(f"Сверка · {date.fromisoformat(step['review_on']):%d.%m.%Y}")
    if summary["next_week"] is None:
        lines.append(data["comparison_question"])

    navigation = [InlineKeyboardButton(
        text=f"{'✓ ' if item['completed'] else ''}Неделя {item['number']}",
        callback_data=practice_report_callback(report.id, item["number"]),
    ) for item in weeks]
    rows = [navigation[:2], navigation[2:]]
    if previous_week := step["previous_result_week"]:
        rows.append([InlineKeyboardButton(
            text=f"Предыдущая запись · неделя {previous_week}",
            callback_data=f"{key}:previous:{version}",
        )])
    if plan.source == "report":
        trial_notes = await matching_trial_notes(session, report, plan.steps, week=week, include_source=True)
        if trial_notes:
            trial = trial_notes[0]
            if trial["text"] or trial.get("review_text"):
                rows.append([InlineKeyboardButton(text="Заметка из бесплатной пробы", callback_data=f"{key}:trial:{version}")])
            if (trial_id := trial.get("source_trial_id")) and (url := miniapp_saved_trials_url(report.bot_id, trial_id=trial_id)):
                rows.append([InlineKeyboardButton(text="Открыть исходную пробу", web_app=WebAppInfo(url=url))])
    action = "undo" if step["completed"] else "done"
    rows.append([InlineKeyboardButton(
        text="Вернуть неделю в работу" if step["completed"] else "Отметить выполнение",
        callback_data=f"{key}:{action}:{version}",
    )])
    notes = [InlineKeyboardButton(
        text="Изменить итог" if step["entry"] else "Записать итог", callback_data=f"{key}:write:{version}",
    )]
    if step["entry"]:
        notes.insert(0, InlineKeyboardButton(text="Показать мой итог", callback_data=f"{key}:read:{version}"))
    rows.append(notes)
    overview = [InlineKeyboardButton(text="Расписание", callback_data=practice_schedule_callback(report.id))]
    if data["has_results"]:
        overview.append(InlineKeyboardButton(text="Итоги практики", callback_data=practice_review_callback(report.id)))
    rows.append(overview)
    if data["finance_calendar"]:
        rows.append([InlineKeyboardButton(text="Финансовые даты", callback_data=finance_review_callback(report.id))])
    if plan.finance_current_available:
        rows.append([InlineKeyboardButton(text=CURRENT_FINANCE_TITLE, callback_data=current_finance_callback(report.id))])
    rows.extend([InlineKeyboardButton(text=sheet.title, callback_data=practice_exercise_callback(report.id, sheet.key))]
                for sheet in practice_exercises(plan, current_practice_entries(plan, progress)) if sheet.week == week)
    if week == 2 and plan.pair_cards:
        rows.append([InlineKeyboardButton(text="Карточки для двоих", callback_data=f"{key}:cards:{version}")])
    if week == 1:
        rows.append([InlineKeyboardButton(text="Как начать", callback_data=f"{FIRST_STEP_CALLBACK}{report.id}")])
    if url := miniapp_practice_url(report.bot_id, report.id, week=week):
        rows.append([InlineKeyboardButton(text=f"Неделя {week} в Mini App", web_app=WebAppInfo(url=url))])
    rows.append([
        InlineKeyboardButton(text="Сверки этого отчёта", callback_data=practice_queue_callback(report_id=report.id)),
        InlineKeyboardButton(text="К ближайшим сверкам", callback_data=practice_queue_callback()),
    ])
    await message.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None)


async def send_chat_practice(
    message: Message, *, session: AsyncSession, bot_id: int, report_id: int, week: int | None = None,
) -> None:
    """Открывает план из PDF или календаря с проверкой покупателя."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_PLAN)
        return
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=message.from_user.id, report_id=report_id)
    if owned is None:
        await message.answer(PLAN_UNAVAILABLE)
        return
    await _show_week(message, *owned, week, session=session)


async def practice_button(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Проверяет доступ, версию и действие выбранной кнопки."""
    message = callback.message
    match = PLAN_CALLBACK.fullmatch(callback.data or "")
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_PLAN, show_alert=True)
        return
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    week = int(match[2]) if match[2] else None
    action, version = match[3], match[4]
    marking = action in {"done", "undo"}
    owned = await load_chat_practice(session, bot_id=bot_id, telegram_id=callback.from_user.id,
                                 report_id=int(match[1]), write=marking)
    if owned is None:
        if marking:
            await session.rollback()
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    report, plan, progress = owned
    if action and (week is None or version != plan.key[:24]):
        if marking:
            await session.rollback()
        await callback.answer("План обновился. Открой неделю заново.", show_alert=True)
        return
    if action == "cards":
        if week != 2 or not plan.pair_cards:
            await callback.answer("Карточки не найдены. Открой вторую неделю парного отчёта.", show_alert=True)
            return
        rows = [
            [InlineKeyboardButton(text=f"Скопировать · {title}", copy_text={"text": text})]
            for title, text in plan.pair_cards.items() if 1 <= len(text) <= 256
        ]
        rows.append([InlineKeyboardButton(text="К неделе 2", callback_data=practice_report_callback(report.id, 2))])
        lines = [
            "Карточки для двоих",
            "Выбери одну и вставь скопированный текст в сообщение партнёру.",
            *plan.pair_cards.values(),
        ]
        await callback.answer()
        await message.answer(
            "\n\n".join(lines), parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return
    if week is not None and action == "trial":
        notes = await matching_trial_notes(
            session, report, plan.steps, week=week, child_observations=plan.child_observations,
            finance_worksheet=plan.finance_worksheet,
        ) if plan.source == "report" else []
        if not notes:
            await callback.answer("Заметка из пробы недоступна. Открой неделю заново.", show_alert=True)
            return
        key = practice_report_callback(report.id, week)
        editing = week in current_practice_entries(plan, progress)
        note = notes[0]
        parts = [f"Заметка из бесплатной пробы · неделя {week}"]
        if note["text"]:
            parts.append(note["text"])
        if review_on := note.get("review_on"):
            parts.append(f'Плановая дата сверки · {date.fromisoformat(review_on):%d.%m.%Y}')
        if review_text := note.get("review_text"):
            parts.append(f"Итог сверки\n{review_text}")
        parts.append("Что из пробы стоит повторить или изменить на этой неделе?")
        rows = [[
            InlineKeyboardButton(text=f"К неделе {week}", callback_data=key),
            InlineKeyboardButton(text="Изменить итог" if editing else "Записать итог", callback_data=f"{key}:write:{version}"),
        ]]
        if note.get("observation_answers"):
            exercise = practice_exercise_callback(report.id, "obs")
            rows.insert(0, [InlineKeyboardButton(text=TRANSFER_OBSERVATIONS, callback_data=f"{exercise}:transfer")])
        if note.get("measurement_answers"):
            exercise = practice_exercise_callback(report.id, f"fin{week}")
            rows.insert(0, [InlineKeyboardButton(text=TRANSFER_MEASUREMENT, callback_data=f"{exercise}:transfer")])
        if (transfer := note.get("exercise_transfer")) and transfer["exercise"] != "solarquarter":
            exercise = practice_exercise_callback(report.id, transfer["exercise"])
            rows.insert(0, [InlineKeyboardButton(text=TRANSFER_OBSERVATIONS, callback_data=f"{exercise}:transfer")])
        await callback.answer()
        await message.answer(
            "\n\n".join(parts),
            parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return
    if week is not None and action == "previous":
        data = practice_payload(plan, progress)
        step = data["weeks"][week - 1]
        previous_week = step["previous_result_week"]
        if previous_week is None:
            await callback.answer("Предыдущая запись больше недоступна. Открой неделю заново.", show_alert=True)
            return
        previous = data["weeks"][previous_week - 1]
        await callback.answer()
        await message.answer(
            f"Неделя {previous_week} · {previous['title']}\n\n{previous['entry']['text']}\n\n"
            f"{data['previous_result_question']}",
            parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text=f"К неделе {week}", callback_data=practice_report_callback(report.id, week)),
            ]]),
        )
        return
    if week is not None and action in {"read", "write"}:
        entry = current_practice_entries(plan, progress).get(week)
        if action == "read":
            if entry is None:
                await callback.answer("За эту неделю ещё нет записи.", show_alert=True)
                return
            await callback.answer()
            await message.answer(f"Неделя {week} · Мой итог\n\n{entry['text']}", parse_mode=None,
                                 protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True))
            return
        await state.set_data({"report_id": report.id, "plan_key": plan.key, "week": week,
                              "revision": entry["revision"] if entry else None})
        await state.set_state(ReportPracticeStates.writing)
        await callback.answer()
        await message.answer(f"Напиши итог одним сообщением, до {WEEK_RESULT_LIMIT} символов. /cancel отменяет запись.")
        return
    if marking and week is not None:
        progress = progress_for_update(session, report_id=report.id, plan=plan, submitted_key=plan.key, progress=progress)
        mark_practice_week(progress, week, action == "done")
        await session.commit()
    await clear_practice_input(state)
    await callback.answer()
    await _show_week(message, report, plan, progress, week, session=session)


async def save_chat_practice_result(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Записывает результат в тот же план, который открывает Mini App."""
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
    day = data.get("finance_day")
    text = message.text or ""
    try:
        if day:
            event = finance_review_on(plan.finance_calendar, day)
            if not event or event.get("week") != data["week"] or event.get("note_template") != data["finance_template"]:
                raise PracticeVersionChanged("Финансовая сверка изменилась. Открой её заново.")
            text = data["finance_prefix"] + text.strip()
        progress = await save_paid_practice_result(
            session, report_id=report.id, plan=plan, progress=progress, submitted_key=data["plan_key"],
            week=data["week"], text=text, revision=data["revision"],
        )
    except (PracticeVersionChanged, PracticeResultChanged) as exc:
        await session.rollback()
        await state.clear()
        button = (
            InlineKeyboardButton(text="Открыть финансовую сверку", callback_data=finance_review_callback(data["report_id"], day))
            if day else InlineKeyboardButton(text="Открыть неделю",
                                             callback_data=practice_report_callback(data["report_id"], data["week"]))
        )
        await message.answer(str(exc), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))
        return
    except ValueError as exc:
        await session.rollback()
        await message.answer(
            f"В наблюдении можно сохранить до {WEEK_RESULT_LIMIT - len(data['finance_prefix'])} символов."
            if day else str(exc)
        )
        return
    await session.commit()
    await state.clear()
    await message.answer(f"Наблюдение сохранено в итог недели {data['week']}." if day else "Итог сохранён.")
    await _show_week(message, report, plan, progress, data["week"], session=session)


async def report_first_step_button(callback: CallbackQuery, bot_id: int, session: AsyncSession) -> None:
    """Открывает подсказку и записывает выбор только в личном чате покупателя."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_PLAN, show_alert=True)
        return
    match = FIRST_STEP_QUERY.fullmatch(callback.data or "")
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    report_id, choice = int(match[1]), match[2]
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=callback.from_user.id)
    if user is not None and choice is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    purchase = await ReportRepository(session).get_owned_purchase(
        report_id=report_id, bot_id=bot_id, user_id=user.id, for_update=choice is not None,
    ) if user is not None and not user.is_anonymized else None
    if purchase is None or not first_step_available(*purchase):
        await callback.answer(PLAN_UNAVAILABLE, show_alert=True)
        return
    report, order = purchase
    if choice is not None:
        await save_first_step_feedback(session, report.id, None if choice == "clear" else choice)
        await session.flush()
    feedback = await first_step_feedback(session, report, order)
    if choice is not None:
        await session.commit()
    key = f"{FIRST_STEP_CALLBACK}{report.id}"
    rows = [[InlineKeyboardButton(
        text=f"{'✓ ' if answer == feedback['answer'] else ''}{label}", callback_data=f"{key}:{answer}",
    )] for answer, label in FIRST_STEP_CHOICES.items()]
    lines = [feedback["question"]]
    if feedback["answer"]:
        lines.append(("Пример. " if feedback["answer"] == "example" else "") + feedback["message"])
        rows.append([InlineKeyboardButton(text="Убрать ответ", callback_data=f"{key}:clear")])
    rows.append([InlineKeyboardButton(text=feedback["action"], callback_data=practice_report_callback(report.id, 1))])
    await callback.answer("Ответ убран." if choice == "clear" else "Ответ сохранён." if choice else None)
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


def build_router() -> Router:
    """Подключает недельные кнопки и личные записи в чате."""
    router = Router(name="report_practice")
    router.callback_query.register(practice_button, F.data.startswith(REPORT_PLAN_ACTION))
    router.callback_query.register(report_first_step_button, F.data.startswith(FIRST_STEP_CALLBACK))
    router.message.register(save_chat_practice_result, ReportPracticeStates.writing, is_profile_reply)
    return router
