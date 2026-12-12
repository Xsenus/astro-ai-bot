"""Открывает месячные упражнения и принимает записи в личном чате Telegram."""

import re
from datetime import UTC, date, datetime

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Message, WebAppInfo
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.common import is_shared_chat
from app.models.report import Report
from app.models.bot import Bot
from app.models.report_month_note import ReportMonthNote
from app.models.user import User
from app.repositories.users import UserRepository
from app.services.reports.month_journal import (
    BIRTHDAY_STEP_SOURCE, NO_REPORT_MONTH_NOTES, NO_YEAR_FOLLOWUP_EVENT, PERSONAL_OBSERVATION_PATTERN, PERSONAL_OBSERVATION_TITLE,
    REPORT_DAILY_OBSERVATIONS, REPORT_DAILY_QUESTION, REPORT_MONTH_NOTE_LIMIT, REPORT_MONTH_NOTES_FILENAME,
    REPORT_MONTH_STEP_PATTERN,
    REPORT_MONTH_STEP_TEMPLATES, YEAR_FOLLOWUP_CALENDAR_FILENAME, YEAR_STEP_SOURCE, ReportMonthNoteConflict, add_report_month_plan,
    paid_report_for_month_journal, pair_month_invitation, parse_report_month_review_date, render_report_month_notes, report_month_calendar, report_month_end,
    report_daily_observations, report_month_journal, report_month_local_day, report_personal_year_step,
    report_month_snapshot, report_months, report_year_followup_calendar,
    reusable_career_month_checkin, reusable_daily_observation, reusable_personal_observation, reusable_report_month_step,
    save_report_month_note, save_report_review_note, save_report_year_followup,
)
from app.services.reports.month_reminders import month_reminder_payload, set_month_reminder
from app.services.reports.year_followup_reminders import set_year_followup_reminder, year_followup_reminder_view
from app.services.reports.practice_links import (
    REPORT_MONTH_ACTION, miniapp_practice_url, month_report_callback, practice_exercise_callback,
    practice_queue_callback, practice_report_callback, telegram_practice_link,
)
from app.utils.dates import parse_practice_date
from app.services.reports.quarter_examples import QUARTER_EXAMPLE_TITLE

COMPACT_MONTH = r"[1-9][0-9]{3}(?:0[1-9]|1[0-2])"
MONTH_COMPARE = rf"compare(?:_choose|_against_{COMPACT_MONTH}|_{COMPACT_MONTH}_{COMPACT_MONTH})?"
MONTH_CALLBACK = re.compile(
    rf"{REPORT_MONTH_ACTION}([1-9][0-9]{{0,9}})(?::(?:(on|off|archive|add)|"
    rf"({COMPACT_MONTH})(?::"
    r"(plan|note|read|invite|checkin|ics|previous|recent|personal|week[1-4]?|finance|pair|support|career|review|prior_review|quarter_example|quarter_summary|quarter_step|birthday|year|"
    r"year_review|year_history|year_block|year_summary|year_step|year_followup|year_date|year_result|year_ics|yd_[0-9a-f]{32}|"
    r"yron_[0-9a-f]{32}|yroff_[0-9a-f]{32}|"
    r"days|day(?:0[1-9]|[12][0-9]|3[01])|"
    rf"{MONTH_COMPARE}|copy_{REPORT_MONTH_STEP_PATTERN}|result_{PERSONAL_OBSERVATION_PATTERN}|"
    rf"daily_{PERSONAL_OBSERVATION_PATTERN}))?))?"
)
UNAVAILABLE_MONTH = "Этот месяц недоступен. Открой ссылку с аккаунта покупки."
NO_PREVIOUS_REVIEW = "Предыдущая сверка по этой теме пока недоступна."


class ReportMonthStates(StatesGroup):
    """Запоминает выбранный месяц до ввода шага или наблюдения."""

    note = State()
    quarter = State()


async def _owned_months(
    session: AsyncSession, *, bot_id: int, telegram_id: int, report_id: int, write: bool = False,
) -> tuple[Report, list[dict]] | None:
    """Проверяет плательщика и доступность расчёта перед открытием или изменением."""
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=telegram_id)
    if write and user:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    if user is None or user.is_anonymized:
        return None
    report = await paid_report_for_month_journal(session, bot_id, user.id, report_id, for_update=write)
    if report is not None and (months := report_months(report)):
        return report, months
    return None


def _selected_month(report: Report, months: list[dict], period: str | None) -> int | None:
    """Выбирает заданный период или ближайший месяц по сохранённому календарю."""
    if period:
        return next((index for index, month in enumerate(months) if month["period"] == period), None)
    numbers, _, _ = report_month_snapshot(report)
    current = report_month_local_day(numbers, datetime.now(UTC)).isoformat()[:7]
    return next((index for index, month in enumerate(months) if month["period"] >= current), len(months) - 1)


async def _show_month(
    message: Message, session: AsyncSession, report: Report, months: list[dict], index: int, *, whole_plan: bool = False,
) -> None:
    """Показывает упражнение, переходы и переключатель уведомлений в чате."""
    month = months[index]
    period = month["period"]
    key = month_report_callback(report.id, period)
    journal = await report_month_journal(session, report, months, period)
    selected = journal["periods"][index]
    entry = selected["entry"]
    rows = []
    if url := miniapp_practice_url(report.bot_id, report.id, section="report-months"):
        destination = url if whole_plan else f"{url}&month={period}"
        rows.append([InlineKeyboardButton(text="Открыть в Mini App", web_app=WebAppInfo(url=destination))])
    note_buttons = [
        InlineKeyboardButton(text="Изменить шаг" if entry and entry.get("intention") else "Наметить шаг",
                             callback_data=f"{key}:plan"),
        InlineKeyboardButton(text="Изменить итог" if entry and entry["text"] else "Записать итог",
                             callback_data=f"{key}:note"),
    ]
    rows.append(note_buttons)
    if selected.get("pair_invitation"):
        rows.append([InlineKeyboardButton(text="Приглашение на сверку", callback_data=f"{key}:invite")])
    if selected.get("personal_observation"):
        rows.append([InlineKeyboardButton(text=PERSONAL_OBSERVATION_TITLE, callback_data=f"{key}:personal")])
    if selected["can_view_daily_observations"]:
        rows.append([InlineKeyboardButton(text=REPORT_DAILY_OBSERVATIONS, callback_data=f"{key}:days")])
    if month.get("birthday"):
        rows.append([InlineKeyboardButton(text="Проба по числу дня рождения", callback_data=f"{key}:birthday")])
    if month.get("year_practice"):
        rows.append([InlineKeyboardButton(text="Шаг личного года", callback_data=f"{key}:{YEAR_STEP_SOURCE}")])
    if entry:
        rows.append([InlineKeyboardButton(text="Показать запись", callback_data=f"{key}:read")])
    if entry and entry.get("intention"):
        rows.append([
            InlineKeyboardButton(text="Выбрать дату сверки", callback_data=f"{key}:checkin"),
            InlineKeyboardButton(text="Сверка (.ics)", callback_data=f"{key}:ics"),
        ])
    if journal["review"]["blocks"]:
        rows.append([InlineKeyboardButton(text="Сверка за три месяца", callback_data=f"{key}:review")])
    year = journal["review"]["year"]
    if year:
        rows.append([InlineKeyboardButton(text="Итог года отчёта", callback_data=f"{key}:year_review")])
    if journal["review"]["previous_block"]:
        rows.append([InlineKeyboardButton(text="Из предыдущей трёхмесячной сверки", callback_data=f"{key}:prior_review")])
    if len(journal["review"]["recorded"]) >= 2:
        rows.append([InlineKeyboardButton(text="Сравнить два итога", callback_data=f"{key}:compare")])
    recent_period = selected.get("last_recorded_period")
    previous_period = selected.get("previous_period")
    for source_period, title, action in ((recent_period, "Предыдущая запись", "recent"),
                                         (previous_period, "Прошлая сверка", "previous")):
        if source_period and (action == "previous" or source_period != previous_period):
            source = next(item for item in months if item["period"] == source_period)
            rows.append([InlineKeyboardButton(text=f"{title} · {source['label']}", callback_data=f"{key}:{action}")])
    if selected.get("has_week_reference"):
        label = "Выбрать вывод недели" if len(journal["week_references"]) > 1 else journal["week_reference"]["label"]
        rows.append([InlineKeyboardButton(text=label, callback_data=f"{key}:week")])
    if journal["finance_reference"]:
        rows.append([InlineKeyboardButton(text="Замеры и следующий шаг", callback_data=f"{key}:finance")])
    if journal["pair_reference"]:
        rows.append([InlineKeyboardButton(text="Шаг из парной сверки", callback_data=f"{key}:pair")])
    if journal["child_reference"]:
        rows.append([InlineKeyboardButton(text="Из сверки поддержки", callback_data=f"{key}:support")])
    if journal["career_reference"]:
        rows.append([InlineKeyboardButton(text="Из карьерной сверки", callback_data=f"{key}:career")])
    unfinished = journal["review"]["unfinished"]
    if unfinished and unfinished[0]["period"] != period:
        previous_month = next(item for item in months if item["period"] == unfinished[0]["period"])
        rows.append([InlineKeyboardButton(
            text=f"Дописать итог · {previous_month['label']}", callback_data=month_report_callback(report.id, previous_month["period"]),
        )])
    navigation = []
    if index:
        navigation.append(InlineKeyboardButton(text="‹ Месяц", callback_data=month_report_callback(report.id, months[index - 1]["period"])))
    if index + 1 < len(months):
        navigation.append(InlineKeyboardButton(text="Месяц ›", callback_data=month_report_callback(report.id, months[index + 1]["period"])))
    if navigation:
        rows.append(navigation)
    if (year and year["entry"]) or any(item["entry"] for item in [*journal["periods"], *journal["review"]["blocks"]]):
        rows.append([InlineKeyboardButton(text="Скачать записи (.txt)", callback_data=f"{REPORT_MONTH_ACTION}{report.id}:archive")])
    preference = await month_reminder_payload(session, report, months)
    if preference["enabled"] or preference["available"]:
        enabled = preference["enabled"]
        label = "Отключить напоминания" if enabled else "Включить напоминания"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"{REPORT_MONTH_ACTION}{report.id}:{'off' if enabled else 'on'}")])
    content = [f"{month['label']} · {month['title']}"]
    if formulas := month.get("calculations"):
        content.append("\n".join(f"{row['label']} · {row['formula']}" for row in formulas))
    content.extend((month["action"], *month["questions"]))
    if journal["additional"]:
        content.insert(0, "Дополнительный план · 12 месяцев по анкете заказа")
    if label := journal.get("focus_label"):
        content.insert(1, f"Тема заданий · {label}")
    if entry and entry.get("intention") and not entry["text"]:
        content.append("Шаг намечен. Открой сохранённую запись, чтобы вспомнить, что хотел попробовать.")
        content.append(f"Дата сверки · {date.fromisoformat(selected['review_on']):%d.%m.%Y}.")
    if preference["enabled"] or preference["available"]:
        content.append(f"Напоминания о месяцах без итога приходят в день сверки с 09:00 до 21:00 · {preference['timezone']}.")
    rows.append([InlineKeyboardButton(text="К ближайшим сверкам", callback_data=practice_queue_callback())])
    await message.answer("\n\n".join(content), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None,
                         protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True))


async def send_chat_report_month(
    message: Message, *, session: AsyncSession, bot_id: int, telegram_id: int, report_id: int, period: str | None = None,
    birthday: bool = False, year_step: bool = False, quarter_review: bool = False, year_review: bool = False,
    year_followup: bool = False,
) -> None:
    """Открывает упражнение после проверки личного чата и оплаты отчёта."""
    if is_shared_chat(message):
        await message.answer("Открой месяц отчёта в личном чате с ботом.")
        return
    owned = await _owned_months(session, bot_id=bot_id, telegram_id=telegram_id, report_id=report_id)
    if owned is None or (index := _selected_month(*owned, period)) is None:
        await message.answer(UNAVAILABLE_MONTH)
        return
    report, months = owned
    if quarter_review or year_review or year_followup:
        journal = await report_month_journal(session, report, months, months[index]["period"], include_practice_context=False)
        if year_followup:
            year = journal["review"]["year"]
            if year and year["period"] == period:
                await _show_year_followup(message, session, report, year)
            else:
                await message.answer(UNAVAILABLE_MONTH)
        elif year_review:
            await _show_year_review(message, report, journal)
        else:
            await _show_three_month_review(message, report, journal)
        return
    source = YEAR_STEP_SOURCE if year_step else BIRTHDAY_STEP_SOURCE if birthday else None
    if source and months[index].get(REPORT_MONTH_STEP_TEMPLATES[source]):
        await _show_month_template(message, session, report, months[index], source)
        return
    await _show_month(message, session, *owned, index, whole_plan=period is None)


async def _show_month_template(message: Message, session: AsyncSession, report: Report, month: dict, source: str) -> None:
    """Показывает сохранённое упражнение и предлагает заполнить свободное поле шага."""
    trial = month[REPORT_MONTH_STEP_TEMPLATES[source]]
    if source == YEAR_STEP_SOURCE:
        sections = [f"Шаг личного года · {trial['year']} · {trial['theme']}", trial["formula"],
                    trial["action"], f"Что записать · {trial['evidence']}", trial["question"]]
        save_label, focus_query = "Сохранить шаг из главы", "year_step=1"
    else:
        sections = ["Проба по числу дня рождения", *trial["actions"], trial["instruction"], f"Через неделю · {trial['question']}"]
        save_label, focus_query = "Сохранить пробу как шаг", "birthday=1"
    period = month["period"]
    key = month_report_callback(report.id, period)
    entry = await session.get(ReportMonthNote, (report.id, period))
    rows = []
    if not entry or not entry.intention:
        rows.append([InlineKeyboardButton(text=save_label, callback_data=f"{key}:copy_{source}")])
    if source == YEAR_STEP_SOURCE and (personal := await report_personal_year_step(session, report, month)):
        sections.append(f"Сохранённый шаг из «Моего личного года»\n{personal['text']}")
        if not entry or not entry.intention:
            rows.insert(0, [InlineKeyboardButton(
                text="Сохранить мой шаг на месяц", callback_data=f"{key}:copy_{personal['reuse_token']}",
            )])
    rows.append([
        InlineKeyboardButton(text="Изменить итог" if entry and entry.text else "Записать итог", callback_data=f"{key}:note"),
        InlineKeyboardButton(text="К месяцу", callback_data=key),
    ])
    if url := miniapp_practice_url(report.bot_id, report.id, section="report-months"):
        rows.append([InlineKeyboardButton(
            text="Открыть в Mini App", web_app=WebAppInfo(url=f"{url}&month={period}&{focus_query}"),
        )])
    await message.answer("\n\n".join(sections), parse_mode=None, protect_content=True,
                         link_preview_options=LinkPreviewOptions(is_disabled=True),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _show_finance_reference(callback: CallbackQuery, report: Report, month: dict, finance: dict | None) -> None:
    """Показывает владельцу цифры недельной практики и выбранный следующий шаг."""
    if finance is None:
        await callback.answer("В этом отчёте пока нет двух сравнимых замеров или сохранённого шага.", show_alert=True)
        return
    key = month_report_callback(report.id, month["period"])
    lines = ["Финансовая практика из недельного плана"]
    lines.extend(f"{row['label']} · {row['first']} → {row['second']} · изменение {row['delta']}" for row in finance["rows"])
    if control := finance["control_rows"]:
        lines.append("Повторный и контрольный замеры")
        lines.extend(f"{row['label']} · {row['first']} → {row['second']} · изменение {row['delta']}" for row in control)
    for field, label in (("step", "Следующий шаг"), ("criterion", "Признак для сверки"), ("timing", "Когда проверить"),
                         ("outcome", "Результат проверки")):
        if finance[field]:
            lines.append(f"{label} · {finance[field]}")
    rows = [[InlineKeyboardButton(text="К финансовой сверке", callback_data=practice_exercise_callback(report.id, "fincheck")),
             InlineKeyboardButton(text="К месяцу", callback_data=key)]]
    if finance["revision"] and not (month["entry"] or {}).get("intention"):
        rows.insert(0, [InlineKeyboardButton(text="Сохранить как шаг месяца", callback_data=f"{key}:copy_{finance['revision']}")])
    await callback.answer()
    await callback.message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _show_pair_reference(callback: CallbackQuery, report: Report, journal: dict) -> None:
    """Показывает общий следующий шаг и даёт сохранить его в выбранном месяце."""
    source = journal["pair_reference"]
    if source is None:
        await callback.answer("Шаг из парной сверки сейчас недоступен.", show_alert=True)
        return
    key = month_report_callback(report.id, journal["selected"])
    rows = [[InlineKeyboardButton(text="К сверке", callback_data=practice_exercise_callback(report.id, "agreement")),
             InlineKeyboardButton(text="К месяцу", callback_data=key)]]
    if source["can_reuse"]:
        rows.insert(0, [InlineKeyboardButton(
            text="Сохранить как шаг месяца", callback_data=f"{key}:copy_{source['reuse_token']}",
        )])
    await callback.answer()
    await callback.message.answer(
        f"Шаг из парной сверки\n\n{source['step']}\n\nПо чему каждый из вас заметит результат?",
        parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _show_child_reference(callback: CallbackQuery, report: Report, journal: dict) -> None:
    """Показывает результат взрослому и предлагает сохранить выбранное продолжение."""
    source = journal["child_reference"]
    if not source:
        await callback.answer("Итог сверки поддержки сейчас недоступен.", show_alert=True)
        return
    key = month_report_callback(report.id, journal["selected"])
    rows = [[InlineKeyboardButton(text="К итогу сверки", callback_data=practice_exercise_callback(report.id, "supportresult")),
             InlineKeyboardButton(text="К месяцу", callback_data=key)]]
    if source["can_reuse"]:
        rows.insert(0, [InlineKeyboardButton(text="Сохранить как шаг месяца", callback_data=f"{key}:copy_{source['reuse_token']}")])
    lines = [f"Из сверки поддержки · {date.fromisoformat(source['day']):%d.%m.%Y}", f"Что заметили\n{source['observed']}"]
    if source["step"]:
        lines.extend((f"Что попробуете дальше\n{source['step']}", source["question"]))
    await callback.answer()
    await callback.message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _show_career_reference(callback: CallbackQuery, report: Report, journal: dict) -> None:
    """Предлагает сохранить шаг и исходную дату карьерной сверки."""
    source = journal["career_reference"]
    if not source:
        await callback.answer("Карьерная сверка изменилась. Открой четвёртую неделю заново.", show_alert=True)
        return
    key = month_report_callback(report.id, journal["selected"])
    rows = [[InlineKeyboardButton(text="К карьерной сверке", callback_data=practice_exercise_callback(report.id, "career4")),
             InlineKeyboardButton(text="К месяцу", callback_data=key)]]
    if source["can_reuse"]:
        rows.insert(0, [InlineKeyboardButton(text="Сохранить шаг и дату", callback_data=f"{key}:copy_{source['reuse_token']}")])
    lines = [f"Из карьерной сверки · {date.fromisoformat(source['day']):%d.%m.%Y}"]
    if source["observed"]:
        lines.append(f"Как сравнились пробы\n{source['observed']}")
    lines.append(source["intention"])
    await callback.answer()
    await callback.message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


def _review_preview(text: str) -> str:
    """Умещает заметку в сводку Telegram; полная запись доступна по кнопке месяца."""
    line = " ".join(text.split())
    return f"{line[:160].rstrip()}…" if len(line) > 160 else line


async def _show_three_month_review(
    message: Message, report: Report, journal: dict, *, previous: bool = False, from_year: bool = False,
) -> None:
    """Показывает защищённую сверку, учитывая месяц, из которого к ней пришли."""
    blocks = journal["review"]["blocks"]
    selected = journal["selected"]
    group = journal["review"]["previous_block"] if previous else next(
        (item for item in blocks if selected in item["periods"]), None,
    )
    if group is None:
        await message.answer("Сверка за три месяца недоступна для этого плана.")
        return
    index = blocks.index(group)
    periods = {month["period"]: month for month in journal["periods"]}
    lines = [f"Сверка за три месяца · {group['label']}\nИтоги · {group['recorded']} из 3"]
    rows = []
    for period in group["periods"]:
        month = periods[period]
        entry = month["entry"] or {}
        parts = [month["label"]]
        if step := entry.get("intention"):
            parts.append(f"Шаг · {_review_preview(step)}")
        if result := entry.get("text"):
            parts.append(f"Итог · {_review_preview(result)}")
        else:
            parts.append("Итог пока не записан.")
        lines.append("\n".join(parts))
        key = month_report_callback(report.id, period)
        rows.append([InlineKeyboardButton(text=f"{month['label']} · {'к записи' if entry else 'к заданию'}",
                                          callback_data=f"{key}:read" if entry else key)])
    lines.append(journal["review"]["reflection"])
    stored = group["entry"] or {}
    if summary := stored.get("summary"):
        lines.append(f"Вывод\n{summary}")
    if step := stored.get("next_step"):
        lines.append(f"Следующий шаг\n{step}")
    if previous and (token := group.get("reuse_step_token")) and reusable_report_month_step(journal, token):
        key = month_report_callback(report.id, selected)
        rows.append([InlineKeyboardButton(text="Сохранить как шаг месяца", callback_data=f"{key}:copy_{token}")])
    group_key = month_report_callback(report.id, group["periods"][0])
    if journal["review"].get("example"):
        rows.append([InlineKeyboardButton(text="Посмотреть заполненный пример", callback_data=f"{group_key}:quarter_example")])
    rows.extend((
        [InlineKeyboardButton(text="Изменить вывод" if stored.get("summary") else "Записать вывод",
                              callback_data=f"{group_key}:quarter_summary")],
        [InlineKeyboardButton(text="Изменить следующий шаг" if stored.get("next_step") else "Записать следующий шаг",
                              callback_data=f"{group_key}:quarter_step")],
    ))
    if (group["recorded"] or stored) and (next_period := group["next_period"]):
        destination = periods[next_period]
        has_step = bool((destination["entry"] or {}).get("intention"))
        key = month_report_callback(report.id, next_period)
        rows.append([InlineKeyboardButton(text=f"{'К шагу' if has_step else 'Наметить шаг'} · {destination['label']}",
                                          callback_data=key if has_step else f"{key}:plan")])
    navigation = []
    if not from_year and index:
        key = month_report_callback(report.id, blocks[index - 1]["periods"][0])
        navigation.append(InlineKeyboardButton(text="‹ Предыдущие три месяца", callback_data=f"{key}:review"))
    if not from_year and index + 1 < len(blocks):
        key = month_report_callback(report.id, blocks[index + 1]["periods"][0])
        navigation.append(InlineKeyboardButton(text="Следующие три месяца ›", callback_data=f"{key}:review"))
    if navigation:
        rows.append(navigation)
    if from_year:
        key = month_report_callback(report.id, journal["review"]["year"]["period"])
        rows.append([InlineKeyboardButton(text="К истории итогов", callback_data=f"{key}:year_history")])
    rows.append([InlineKeyboardButton(text="К месяцу", callback_data=month_report_callback(report.id, selected))])
    await message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _show_quarter_example(message: Message, report: Report, journal: dict) -> None:
    """Показывает вымышленный пример и возвращает к той же сверке."""
    example = journal["review"].get("example")
    if not example:
        await message.answer("Для этого плана заполненный пример недоступен.")
        return
    lines = [QUARTER_EXAMPLE_TITLE, f"Вымышленная ситуация · {example['title']}"]
    lines.extend(f"Месяц {index}\n{observation}" for index, observation in enumerate(example["observations"], 1))
    lines.extend((f"Вывод\n{example['summary']}", f"Следующий шаг\n{example['next_step']}"))
    key = month_report_callback(report.id, journal["selected"])
    await message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="К моей сверке", callback_data=f"{key}:review"),
        ]]),
    )


async def _show_year_review(message: Message, report: Report, journal: dict) -> None:
    """Показывает годовой итог и переходы к исходным заметкам того же отчёта."""
    year = journal["review"]["year"]
    if not year:
        await message.answer("Годовой итог доступен в отчёте с планом на 12 месяцев.")
        return
    recorded = len(journal["review"]["recorded"])
    lines = [f"Итог года отчёта · {year['label']}\nСохранено {recorded} из 12 месячных итогов."]
    rows = []
    for source in year["sources"]:
        lines.append(f"{source['label']}\n{_review_preview(source['text'])}")
        key = month_report_callback(report.id, source["period"])
        action = "review" if source["kind"] == "quarter" else "read"
        rows.append([InlineKeyboardButton(text=f"К записи · {source['label']}", callback_data=f"{key}:{action}")])
    if not year["sources"]:
        lines.append("Здесь появятся сохранённые наблюдения и выводы из этого отчёта.")
    lines.append(year["question"])
    stored = year["entry"] or {}
    if summary := stored.get("summary"):
        lines.append(f"Вывод за год\n{summary}")
    if step := stored.get("next_step"):
        lines.append(f"Следующий шаг\n{step}")
    key = month_report_callback(report.id, year["period"])
    if year["history"]:
        rows.append([InlineKeyboardButton(text="История итогов", callback_data=f"{key}:year_history")])
    rows.extend([
        [InlineKeyboardButton(text="Изменить вывод за год" if summary else "Записать вывод за год",
                              callback_data=f"{key}:year_summary")],
        [InlineKeyboardButton(text="Изменить следующий шаг" if step else "Записать следующий шаг",
                              callback_data=f"{key}:year_step")],
    ])
    if step or year["followup"]:
        rows.append([InlineKeyboardButton(text="Сверка следующего шага", callback_data=f"{key}:year_followup")])
    rows.append([InlineKeyboardButton(text="К месяцу", callback_data=month_report_callback(report.id, journal["selected"]))])
    await message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True,
        link_preview_options=LinkPreviewOptions(is_disabled=True), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _show_year_history(message: Message, report: Report, year: dict) -> None:
    """Даёт переходы к исходным периодам, в которых есть сохранённые итоги или выводы."""
    lines = [f"История итогов · {year['label']}"]
    rows = []
    for group in year["history"]:
        count = len(group["months"])
        review = " · Есть запись сверки" if group["has_review"] else ""
        lines.append(f"{group['label']} · {count} из 3 месячных итогов{review}")
        key = month_report_callback(report.id, group["period"])
        rows.append([InlineKeyboardButton(text=group["label"], callback_data=f"{key}:year_block")])
    if not rows:
        lines.append("Сохранённые итоги появятся здесь после записи.")
    finish = month_report_callback(report.id, year["period"])
    rows.append([InlineKeyboardButton(text="К итогу года", callback_data=f"{finish}:year_review")])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _show_year_followup(message: Message, session: AsyncSession, report: Report, year: dict) -> None:
    """Показывает дату и результат назначенной сверки в личном чате."""
    saved = year["followup"] or {}
    step = saved.get("step") or (year["entry"] or {}).get("next_step")
    lines = ["Сверка следующего шага", step or "Сначала сохрани следующий шаг в годовом итоге."]
    key = month_report_callback(report.id, year["period"])
    rows = []
    if step:
        rows.append([InlineKeyboardButton(text="Изменить дату" if saved else "Назначить дату", callback_data=f"{key}:year_date")])
    if saved:
        lines.append(f"Дата сверки · {date.fromisoformat(saved['review_on']):%d.%m.%Y}")
        lines.append(f"Что получилось\n{saved['result']}" if saved["result"] else "Что получилось и по чему это видно?")
        rows.append([InlineKeyboardButton(text="Изменить результат" if saved["result"] else "Записать результат",
                                          callback_data=f"{key}:year_result")])
        if not saved["result"]:
            rows.append([InlineKeyboardButton(text="Скачать событие (.ics)", callback_data=f"{key}:year_ics")])
            reminder = await year_followup_reminder_view(session, report, year)
            if reminder:
                if reminder["sent"]:
                    lines.append("Напоминание отправлено.")
                elif reminder["attempted"]:
                    lines.append("Доставка напоминания не подтверждена.")
                elif reminder["available"] or reminder["enabled"]:
                    enabled = reminder["enabled"]
                    if enabled:
                        hours = f"{reminder['from_hour']:02d}:00–{reminder['until_hour']:02d}:00"
                        lines.append(f"Напоминание включено · {hours} ({reminder['timezone']}).")
                    label = "Отключить напоминание" if enabled else "Напомнить в Telegram"
                    action = "yroff" if enabled else "yron"
                    rows.append([InlineKeyboardButton(text=label, callback_data=f"{key}:{action}_{saved['revision']}")])
        rows.append([InlineKeyboardButton(text="Удалить сверку", callback_data=f"{key}:yd_{saved['revision']}")])
    rows.append([InlineKeyboardButton(text="К итогу года", callback_data=f"{key}:year_review")])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _show_month_comparison(
    callback: CallbackQuery, report: Report, journal: dict, action: str,
) -> None:
    """Показывает два итога или предлагает выбрать месяцы из того же отчёта."""
    review = journal["review"]
    recorded = {month["period"].replace("-", ""): month for month in journal["periods"]
                if month["period"] in review["recorded"]}
    if len(recorded) < 2:
        await callback.answer("Для сравнения нужны итоги за два месяца.", show_alert=True)
        return
    key = month_report_callback(report.id, journal["selected"])
    rows = []
    if action == "compare_choose":
        lines = ["Выбери первый месяц для сравнения."]
        rows = [
            [InlineKeyboardButton(text=month["label"], callback_data=f"{key}:compare_against_{period}")]
            for period, month in recorded.items()
        ]
    elif action.startswith("compare_against_"):
        first = action.removeprefix("compare_against_")
        if first not in recorded:
            await callback.answer(
                "Итог за этот месяц изменился. Выбери месяцы заново.", show_alert=True,
            )
            return
        lines = [f"Первый месяц · {recorded[first]['label']}\nВыбери второй месяц."]
        rows = [
            [InlineKeyboardButton(text=month["label"], callback_data=f"{key}:compare_{first}_{period}")]
            for period, month in recorded.items() if period != first
        ]
        rows.append([InlineKeyboardButton(
            text="Выбрать первый месяц", callback_data=f"{key}:compare_choose",
        )])
    else:
        if action == "compare":
            first, second = (period.replace("-", "") for period in review["compared"])
            selected = journal["selected"].replace("-", "")
            if selected in recorded and selected != first:
                periods = list(recorded)
                first, second = periods[periods.index(selected) - 1], selected
        else:
            _, first, second = action.split("_")
        if first == second or first not in recorded or second not in recorded:
            await callback.answer(
                "Выбери два разных месяца с сохранёнными итогами.", show_alert=True,
            )
            return
        lines = ["Сравнение итогов по месяцам"]
        for month in (recorded[first], recorded[second]):
            entry = month["entry"]
            details = [f"{month['label']} · {month['title']}", *month["questions"]]
            if step := entry.get("intention"):
                details.append(f"Шаг · {_review_preview(step)}")
            details.append(f"Итог · {entry['text']}")
            lines.append("\n".join(details))
            target = month_report_callback(report.id, month["period"])
            rows.append([InlineKeyboardButton(
                text=f"К записи · {month['label']}", callback_data=f"{target}:read",
            )])
        question = ("Какой шаг хотите повторить вместе?" if recorded[first]["paired"]
                    else "Какой шаг стоит повторить?")
        lines.append(f"Что изменилось? {question}")
        rows.append([InlineKeyboardButton(
            text="Выбрать другие месяцы", callback_data=f"{key}:compare_choose",
        )])
        if upcoming := review["upcoming"]:
            target = month_report_callback(report.id, upcoming["period"])
            review_day = date.fromisoformat(upcoming["next_review_on"])
            rows.append([InlineKeyboardButton(
                text=f"К следующей сверке · {review_day:%d.%m.%Y}", callback_data=target,
            )])
    rows.append([InlineKeyboardButton(text="К месяцу", callback_data=key)])
    await callback.answer()
    await callback.message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _show_daily_observations(
    callback: CallbackQuery, session: AsyncSession, report: Report, month: dict, action: str,
) -> None:
    """Открывает даты или один исходный вопрос с разрешённым действием."""
    sources = await report_daily_observations(session, report, month)
    if not sources:
        await callback.answer("За этот месяц пока нет подходящих дневных наблюдений.", show_alert=True)
        return
    key = month_report_callback(report.id, month["period"])
    if action == "days":
        days = [InlineKeyboardButton(text=source["label"][:5], callback_data=f"{key}:day{source['day'][-2:]}")
                for source in sources]
        rows = [days[index:index + 5] for index in range(0, len(days), 5)]
        rows.append([InlineKeyboardButton(text="К месяцу", callback_data=key)])
        text = f"{REPORT_DAILY_OBSERVATIONS} · {month['label']}\nВыбери дату.\n\n{REPORT_DAILY_QUESTION}"
    else:
        source = next((item for item in sources if item["day"].endswith(action[3:])), None)
        if source is None:
            await callback.answer("Дневная запись за эту дату недоступна.", show_alert=True)
            return
        text = f"Дневная практика · {source['label']}\n\n{source['question']}\n{source['text']}\n\n{REPORT_DAILY_QUESTION}"
        entry = await session.get(ReportMonthNote, (report.id, month["period"]))
        rows = [[InlineKeyboardButton(text="К дневным наблюдениям", callback_data=f"{key}:days"),
                 InlineKeyboardButton(text="К месяцу", callback_data=key)]]
        if not entry or not entry.text:
            rows.insert(0, [InlineKeyboardButton(
                text="Сохранить как итог месяца", callback_data=f"{key}:daily_{source['revision']}",
            )])
    await callback.answer()
    await callback.message.answer(
        text, parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def report_month_action(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Обрабатывает навигацию, подписку и начало записи из личной кнопки."""
    match = MONTH_CALLBACK.fullmatch(callback.data or "")
    if not isinstance(callback.message, Message) or is_shared_chat(callback.message) or not match or int(match[1]) > 2_147_483_647:
        await callback.answer("Открой упражнение в личном чате с ботом.", show_alert=True)
        return
    report_id, action, compact, month_action = match.groups()
    if action == "add":
        user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=callback.from_user.id)
        plan = await add_report_month_plan(session, bot_id, user.id, int(report_id)) if user else None
        if plan is None:
            await callback.answer("Дополнительный план для этого отчёта недоступен.", show_alert=True)
            return
        await session.commit()
        await callback.answer()
        await _show_month(callback.message, session, *plan, _selected_month(*plan, None), whole_plan=True)
        return
    period = f"{compact[:4]}-{compact[4:]}" if compact else None
    toggle = action in {"on", "off"}
    copy_revision = month_action[5:] if month_action and month_action.startswith("copy_") else None
    result_revision = month_action[7:] if month_action and month_action.startswith("result_") else None
    daily_revision = month_action[6:] if month_action and month_action.startswith("daily_") else None
    followup_remove = month_action.removeprefix("yd_") if month_action and month_action.startswith("yd_") else None
    year_notification = month_action.split("_", 1) if month_action and month_action.startswith(("yron_", "yroff_")) else None
    owned = await _owned_months(
        session, bot_id=bot_id, telegram_id=callback.from_user.id, report_id=int(report_id),
        write=toggle or bool(copy_revision or result_revision or daily_revision or followup_remove or year_notification),
    )
    if owned is None or (index := _selected_month(*owned, period)) is None:
        await callback.answer(UNAVAILABLE_MONTH, show_alert=True)
        return
    report, months = owned
    month = months[index]
    followup_edits = {"year_date", "year_result"}
    edits = {"quarter_summary", "quarter_step", "year_summary", "year_step"}
    if month_action not in edits | followup_edits and await state.get_state() == ReportMonthStates.quarter.state:
        await state.clear()
    if daily_revision:
        sources = await report_daily_observations(session, report, month)
        entry = await session.get(ReportMonthNote, (report.id, month["period"]), populate_existing=True)
        if not (draft := reusable_daily_observation(sources, {"text": entry.text} if entry else None, daily_revision)):
            await callback.answer("Проверь актуальное дневное наблюдение и итог месяца.", show_alert=True)
            return
        await save_report_month_note(session, report.id, month["period"], draft, entry.revision if entry else None)
        await session.commit()
        await callback.answer("Дневное наблюдение сохранено как итог месяца.")
        await _show_month(callback.message, session, report, months, index)
        return
    if month_action and month_action.startswith("day"):
        await _show_daily_observations(callback, session, report, month, month_action)
        return
    if month_action == "invite":
        entry = await session.get(ReportMonthNote, (report.id, month["period"]), populate_existing=True)
        if not (text := pair_month_invitation(month, entry.review_on if entry else None)):
            await callback.answer("Приглашение доступно в месяце парного отчёта.", show_alert=True)
            return
        rows = [[InlineKeyboardButton(text="К месяцу", callback_data=month_report_callback(report.id, month["period"]))]]
        if len(text) <= 256:
            rows.insert(0, [InlineKeyboardButton(text="Скопировать приглашение", copy_text={"text": text})])
        await callback.answer()
        await callback.message.answer(
            text, parse_mode=None, protect_content=False, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return
    if month_action in REPORT_MONTH_STEP_TEMPLATES:
        if not month.get(REPORT_MONTH_STEP_TEMPLATES[month_action]):
            notice = ("Шаг личного года доступен в первом месяце отчёта." if month_action == YEAR_STEP_SOURCE
                      else "В этом месяце пробы по числу дня рождения нет.")
            await callback.answer(notice, show_alert=True)
            return
        await callback.answer()
        await _show_month_template(callback.message, session, report, month, month_action)
        return
    if month_action in {"year_history", "year_block"}:
        journal = await report_month_journal(session, report, months, month["period"], include_practice_context=False)
        year = journal["review"]["year"]
        if month_action == "year_history" and year and year["period"] == period:
            await callback.answer()
            await _show_year_history(callback.message, report, year)
        elif month_action == "year_block" and year and any(group["period"] == period for group in year["history"]):
            await callback.answer()
            await _show_three_month_review(callback.message, report, journal, from_year=True)
        else:
            await callback.answer("Открой историю из годового итога.", show_alert=True)
        return
    if year_notification:
        action, revision = year_notification
        enabled = action == "yron"
        try:
            await set_year_followup_reminder(session, report, month["period"], revision, enabled)
        except ValueError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        await session.commit()
        await callback.answer("Напоминание включено." if enabled else "Напоминание отключено.")
        journal = await report_month_journal(session, report, months, month["period"], include_practice_context=False)
        await _show_year_followup(callback.message, session, report, journal["review"]["year"])
        return
    if month_action == "year_followup" or month_action in followup_edits or followup_remove:
        journal = await report_month_journal(session, report, months, month["period"], include_practice_context=False)
        year = journal["review"]["year"]
        if not year or year["period"] != period:
            await callback.answer("Открой сверку из годового итога.", show_alert=True)
            return
        followup = year["followup"] or {}
        source = year["entry"] or {}
        if followup_remove:
            try:
                await save_report_year_followup(session, report.id, months, period, revision=followup_remove, remove=True)
            except ReportMonthNoteConflict as exc:
                await callback.answer(str(exc), show_alert=True)
                return
            await session.commit()
            year["followup"] = None
        if month_action in followup_edits:
            if not followup and (month_action == "year_result" or not source.get("next_step")):
                await callback.answer("Сначала сохрани шаг и назначь дату сверки." if month_action == "year_result"
                                      else "Сначала сохрани следующий шаг в годовом итоге.", show_alert=True)
                return
            date_mode = month_action == "year_date"
            await state.set_data({
                "report_id": report.id, "period": period, "kind": "year_followup", "revision": followup.get("revision"),
                "source_revision": source.get("revision"), "field": "review_on" if date_mode else "result",
            })
            await state.set_state(ReportMonthStates.quarter)
            await callback.answer()
            prompt = ("Когда сверим шаг? Напиши, например, «15.12.2026» или «завтра»." if date_mode else
                      "Что получилось и по чему это видно? Отправь «-», чтобы очистить результат.")
            await callback.message.answer(f"{prompt}\n\n/cancel отменяет ввод.", protect_content=True)
        else:
            await callback.answer("Сверка удалена." if followup_remove else None)
            await _show_year_followup(callback.message, session, report, year)
        return
    if month_action in {"review", "prior_review", "quarter_example", "year_review"}:
        journal = await report_month_journal(session, report, months, month["period"], include_practice_context=False)
        await callback.answer()
        if month_action == "quarter_example":
            await _show_quarter_example(callback.message, report, journal)
        elif month_action == "year_review":
            await _show_year_review(callback.message, report, journal)
        else:
            await _show_three_month_review(callback.message, report, journal, previous=month_action == "prior_review")
        return
    if month_action in edits:
        period = month["period"]
        journal = await report_month_journal(session, report, months, period, include_practice_context=False)
        year_mode = month_action.startswith("year_")
        if year_mode:
            year = journal["review"]["year"]
            block = year if year and year["period"] == period else None
        else:
            block = next((item for item in journal["review"]["blocks"] if item["periods"][0] == period), None)
        if block is None:
            unavailable = ("Годовой итог открывается из последнего месяца отчёта." if year_mode
                           else "Сверка за три месяца недоступна для этого плана.")
            await callback.answer(unavailable, show_alert=True)
            return
        field = "summary" if month_action.endswith("_summary") else "next_step"
        entry = block["entry"] or {}
        await state.set_data({"report_id": report.id, "period": period, "field": field, "revision": entry.get("revision"),
                              "kind": "year" if year_mode else "quarter"})
        await state.set_state(ReportMonthStates.quarter)
        await callback.answer()
        question = block["question"] if year_mode else journal["review"]["reflection"]
        prompt = question if field == "summary" else "Какой шаг попробуешь в следующем периоде?"
        if old := entry.get(field):
            prompt += f"\n\nСохранённая запись\n{old}\n\nОтправь «-», чтобы очистить это поле."
        await callback.message.answer(f"{prompt}\n\nДо {REPORT_MONTH_NOTE_LIMIT} символов. /cancel отменяет ввод.",
                                      protect_content=True, parse_mode=None)
        return
    if month_action and month_action.startswith("compare"):
        journal = await report_month_journal(
            session, report, months, month["period"], include_practice_context=False,
        )
        await _show_month_comparison(callback, report, journal, month_action)
        return
    if month_action == "finance":
        journal = await report_month_journal(session, report, months, month["period"])
        await _show_finance_reference(callback, report, journal["periods"][index], journal["finance_reference"])
        return
    if month_action == "pair":
        await _show_pair_reference(callback, report, await report_month_journal(session, report, months, month["period"]))
        return
    if month_action == "support":
        await _show_child_reference(callback, report, await report_month_journal(session, report, months, month["period"]))
        return
    if month_action == "career":
        await _show_career_reference(callback, report, await report_month_journal(session, report, months, month["period"]))
        return
    if month_action == "personal" or result_revision:
        journal = await report_month_journal(session, report, months, month["period"])
        target = journal["periods"][index]
        if result_revision:
            if not (draft := reusable_personal_observation(journal, result_revision)):
                await callback.answer("Проверь актуальную личную запись и итог отчёта.", show_alert=True)
                return
            await save_report_month_note(session, report.id, month["period"], draft, (target["entry"] or {}).get("revision"))
            await session.commit()
            await callback.answer("Наблюдение сохранено в отчёте.")
            await _show_month(callback.message, session, report, months, index)
            return
        if not (source := target.get("personal_observation")):
            await callback.answer("Личная запись за этот месяц недоступна.", show_alert=True)
            return
        key = month_report_callback(report.id, month["period"])
        rows = [[InlineKeyboardButton(text="К месяцу", callback_data=key)]]
        if reusable_personal_observation(journal, source["revision"]):
            rows.insert(0, [InlineKeyboardButton(
                text="Сохранить как наблюдение", callback_data=f"{key}:result_{source['revision']}",
            )])
        await callback.answer()
        await callback.message.answer(
            f"{PERSONAL_OBSERVATION_TITLE} · {month['label']}\n\n{source['text']}\n\n{source['question']}",
            parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return
    if copy_revision:
        journal = await report_month_journal(
            session, report, months, month["period"], include_practice_context=copy_revision not in REPORT_MONTH_STEP_TEMPLATES,
        )
        step = reusable_report_month_step(journal, copy_revision)
        if step is None:
            await callback.answer("Шаг уже записан или прежняя запись изменилась. Открой месяц заново.", show_alert=True)
            return
        entry = journal["periods"][index]["entry"] or {}
        career = reusable_career_month_checkin(journal, copy_revision)
        await save_report_month_note(
            session, report.id, month["period"], None, entry.get("revision"), intention=step,
            review_on=date.fromisoformat(career["day"]) if career else None,
        )
        await session.commit()
        await callback.answer("Шаг и дата сохранены." if career else "Шаг сохранён. Его можно изменить в карточке месяца.")
        await _show_month(callback.message, session, report, months, index)
        return
    if action == "archive":
        journal = await report_month_journal(session, report, months, include_practice_context=False)
        if (archive := render_report_month_notes(journal)) is None:
            await callback.answer(NO_REPORT_MONTH_NOTES, show_alert=True)
            return
        await callback.answer()
        await callback.message.answer_document(
            BufferedInputFile(archive.encode("utf-8"), filename=REPORT_MONTH_NOTES_FILENAME),
            protect_content=True,
        )
        return
    if month_action in {"ics", "year_ics"}:
        bot = await session.get(Bot, bot_id)
        link = telegram_practice_link(bot, report.id) if bot else None
        if month_action == "year_ics":
            attachment = await report_year_followup_calendar(session, report, months, link) if months[-1]["period"] == period else None
            if attachment is None:
                await callback.answer(NO_YEAR_FOLLOWUP_EVENT, show_alert=True)
                return
            filename = YEAR_FOLLOWUP_CALENDAR_FILENAME
        else:
            attachment = await report_month_calendar(session, report, [month], link)
            filename = f"astro-ai-month-{month['period']}.ics"
        await callback.answer()
        await callback.message.answer_document(
            BufferedInputFile(attachment.body, filename=filename), protect_content=month_action != "year_ics",
        )
        return
    if month_action and month_action.startswith("week"):
        journal = await report_month_journal(session, report, months, month["period"])
        target = journal["periods"][index]
        references = journal["week_references"] if target.get("has_week_reference") else []
        requested = int(month_action[-1]) if len(month_action) == 5 else None
        reference = (next((item for item in references if item["week"] == requested), None)
                     if requested else journal["week_reference"] if references else None)
        if reference is None:
            await callback.answer("Запись недели больше не показана для этого месяца. Открой месяц заново.", show_alert=True)
            return
        key = month_report_callback(report.id, month["period"])
        rows = []
        if len(references) > 1:
            rows.append([InlineKeyboardButton(text=f"Неделя {item['week']}", callback_data=f"{key}:week{item['week']}")
                         for item in references if item["week"] != reference["week"]])
        if not (target["entry"] or {}).get("intention"):
            if reference["reuse_token"]:
                rows.append([InlineKeyboardButton(
                    text="Сохранить как шаг месяца", callback_data=f"{key}:copy_{reference['reuse_token']}",
                )])
            else:
                rows.append([InlineKeyboardButton(text="Написать свой шаг", callback_data=f"{key}:plan")])
        rows.append([
            InlineKeyboardButton(text="К упражнению недели", callback_data=practice_report_callback(report.id, reference["week"])),
            InlineKeyboardButton(text="К месяцу", callback_data=key),
        ])
        await callback.answer()
        await callback.message.answer(
            "\n\n".join((f"{reference['label']} · {reference['title']}", reference["text"], reference["question"])),
            parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return
    if month_action in {"previous", "recent"}:
        same_numbers = month_action == "previous"
        journal = await report_month_journal(session, report, months, month["period"])
        field = "previous_period" if same_numbers else "last_recorded_period"
        previous_period = journal["periods"][index].get(field)
        if previous_period is None:
            alert = NO_PREVIOUS_REVIEW if same_numbers else "В предыдущих месяцах пока нет записей."
            await callback.answer(alert, show_alert=True)
            return
        previous = next(item for item in journal["periods"] if item["period"] == previous_period)
        if same_numbers:
            basis = "Тогда у обоих были те же числа месяца." if month["paired"] else "Тогда у тебя было то же число месяца."
            heading = f"Прошлая сверка · {previous['label']}\n{basis}"
            question = ("Что изменилось с той сверки? Что хотите повторить вместе?" if month["paired"]
                        else "Что изменилось с той сверки? Что стоит повторить?")
        else:
            heading = f"Предыдущая запись · {previous['label']}"
            question = ("Какой шаг из этой записи хотите повторить? Как заметите, что он помогает вам обоим?" if month["paired"]
                        else "Какой шаг из этой записи стоит повторить? По чему поймёшь, что он помогает?")
        entry = previous["entry"]
        sections = [heading]
        if step := entry.get("intention"):
            sections.append(f"{'Наш шаг' if month['paired'] else 'Мой шаг'}\n{step}")
        sections.extend((f"{'Общий итог' if month['paired'] else 'Моё наблюдение'}\n{entry['text']}", question))
        key = month_report_callback(report.id, month["period"])
        rows = [[InlineKeyboardButton(text="К месяцу", callback_data=key)]]
        current_entry = journal["periods"][index]["entry"] or {}
        if current_entry.get("text"):
            first, second = previous_period.replace("-", ""), month["period"].replace("-", "")
            rows.insert(0, [InlineKeyboardButton(
                text="Сравнить итоги по теме" if same_numbers else "Сравнить итоги",
                callback_data=f"{key}:compare_{first}_{second}",
            )])
        if step and not current_entry.get("intention"):
            rows.insert(0, [InlineKeyboardButton(text="Сохранить такой же шаг", callback_data=f"{key}:copy_{entry['revision']}")])
        await callback.answer()
        await callback.message.answer(
            "\n\n".join(sections),
            parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return
    if month_action == "read":
        entry = await session.get(ReportMonthNote, (report.id, month["period"]))
        if entry is None:
            await callback.answer("За этот месяц ещё нет записи.", show_alert=True)
            return
        await callback.answer()
        sections = [month["label"]]
        if formulas := month.get("calculations"):
            sections.append("\n".join(f"{row['label']} · {row['formula']}" for row in formulas))
        if entry.intention:
            heading = "Наш шаг на месяц" if month["paired"] else "Мой шаг на месяц"
            sections.append(f"{heading}\n{entry.intention}")
            sections.append(f"Дата сверки · {entry.review_on or report_month_end(month['period']):%d.%m.%Y}")
        if entry.text:
            heading = "Общий итог" if month["paired"] else "Моё наблюдение"
            sections.append(f"{heading}\n{entry.text}")
        await callback.message.answer(
            "\n\n".join(sections), parse_mode=None, protect_content=True,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return
    if month_action in {"note", "plan", "checkin"}:
        entry = await session.get(ReportMonthNote, (report.id, month["period"]))
        if month_action == "checkin" and not (entry and entry.intention):
            await callback.answer("Сначала сохрани шаг на месяц.", show_alert=True)
            return
        await state.set_data({
            "report_id": report.id, "period": month["period"], "revision": entry.revision if entry else None,
            "is_plan": month_action == "plan", "is_checkin": month_action == "checkin",
        })
        await state.set_state(ReportMonthStates.note)
        await callback.answer()
        if month_action == "checkin":
            example = date.fromisoformat(month["period"] + "-15")
            await callback.message.answer(
                f"Напиши дату внутри месяца «{month['label']}», например {example:%d.%m.%Y}. "
                "Можно указать только число дня. Для обычной даты отправь «конец месяца». /cancel отменяет изменение.",
                parse_mode=None,
            )
            return
        action_text = "что хочешь попробовать" if month_action == "plan" else "итог за месяц"
        await callback.message.answer(
            f"Напиши {action_text} · {month['label']}. Одно сообщение, до 600 символов. /cancel отменяет запись.",
            parse_mode=None,
        )
        return
    if await state.get_state() == ReportMonthStates.note.state:
        await state.clear()
    if toggle:
        try:
            await set_month_reminder(session, report, months, action == "on")
        except ValueError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        await session.commit()
        await callback.answer("Напоминания включены." if action == "on" else "Напоминания отключены.")
    else:
        await callback.answer()
    await _show_month(callback.message, session, report, months, index)


async def save_chat_report_month(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Записывает шаг или наблюдение с той же версией, что проверяют Mini App и веб."""
    if is_shared_chat(message) or not message.from_user:
        return
    data = await state.get_data()
    owned = await _owned_months(session, bot_id=bot_id, telegram_id=message.from_user.id,
                               report_id=data["report_id"], write=True)
    if owned is None or (index := _selected_month(*owned, data["period"])) is None:
        await state.clear()
        await message.answer(UNAVAILABLE_MONTH)
        return
    report, months = owned
    note = (message.text or "").strip()
    is_plan = data.get("is_plan", False)
    is_checkin = data.get("is_checkin", False)
    if not note:
        await message.answer("Напиши хотя бы один шаг." if is_plan else "Напиши хотя бы одно наблюдение.")
        return
    try:
        chosen_day = None
        if is_checkin:
            answer = note.casefold().rstrip(" .!")
            if re.fullmatch(r"[0-9]{1,2}", answer):
                chosen_day = parse_report_month_review_date(f"{data['period']}-{int(answer):02d}")
            elif answer != "конец месяца":
                numbers, _, _ = report_month_snapshot(report)
                chosen_day = parse_practice_date(note, report_month_local_day(numbers, datetime.now(UTC)))
        await save_report_month_note(
            session, report.id, data["period"], None if is_plan or is_checkin else note, data["revision"],
            intention=note if is_plan else None,
            review_on=chosen_day, keep_review_on=not is_checkin,
        )
    except ReportMonthNoteConflict:
        await state.clear()
        await message.answer("Запись изменилась в другом окне. Открой упражнение заново.")
        return
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await session.commit()
    await state.clear()
    if is_checkin:
        day = chosen_day or report_month_end(data["period"])
        await message.answer(f"Дата сверки сохранена · {day:%d.%m.%Y}.")
    else:
        await message.answer("Шаг сохранён." if is_plan else "Запись сохранена.")
    await _show_month(message, session, report, months, index)


async def save_chat_report_review(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Записывает одно поле сверки с проверкой покупки и версии."""
    if is_shared_chat(message) or not message.from_user:
        return
    data = await state.get_data()
    owned = await _owned_months(session, bot_id=bot_id, telegram_id=message.from_user.id,
                               report_id=data["report_id"], write=True)
    if owned is None:
        await state.clear()
        await message.answer(UNAVAILABLE_MONTH)
        return
    report, months = owned
    value = (message.text or "").strip()
    if value in {"-", "—"}:
        value = ""
    kind = data.get("kind", "quarter")
    try:
        if kind == "year_followup":
            numbers, _, _ = report_month_snapshot(report)
            date_mode = data["field"] == "review_on"
            review_on = parse_practice_date(value, report_month_local_day(numbers, datetime.now(UTC))) if date_mode else None
            await save_report_year_followup(
                session, report.id, months, data["period"], revision=data["revision"], source_revision=data["source_revision"],
                review_on=review_on, result=None if date_mode else value,
            )
        else:
            await save_report_review_note(
                session, report.id, months, data["period"], value if data["field"] == "summary" else None,
                value if data["field"] == "next_step" else None, data["revision"], kind=kind,
            )
    except ReportMonthNoteConflict as exc:
        await state.clear()
        action = {"year": "year_review", "year_followup": "year_followup"}.get(kind, "review")
        await message.answer(str(exc), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Открыть сверку", callback_data=f"{month_report_callback(report.id, data['period'])}:{action}"),
        ]]), protect_content=True)
        return
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await session.commit()
    await state.clear()
    journal = await report_month_journal(session, report, months, data["period"], include_practice_context=False)
    if kind == "year_followup":
        await _show_year_followup(message, session, report, journal["review"]["year"])
    elif kind == "year":
        await _show_year_review(message, report, journal)
    else:
        await _show_three_month_review(message, report, journal)


def build_router() -> Router:
    """Подключает кнопки уведомлений и сообщения с наблюдениями."""
    router = Router(name="report_months")
    router.callback_query.register(report_month_action, F.data.startswith(REPORT_MONTH_ACTION))
    router.message.register(save_chat_report_month, ReportMonthStates.note, F.text, ~F.text.startswith("/"))
    router.message.register(save_chat_report_review, ReportMonthStates.quarter, F.text, ~F.text.startswith("/"))
    return router
