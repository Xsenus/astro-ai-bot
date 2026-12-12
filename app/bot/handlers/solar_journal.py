"""Открывает годовые сверки, личные записи и календарь соляра в Telegram."""

import re
from datetime import date

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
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
from app.models.bot import Bot
from app.models.report import Report
from app.models.solar_journal import SolarGoalMeasurement, SolarJournalNote, SolarReminder
from app.repositories.users import UserRepository
from app.services.reports.practice_links import (
    SOLAR_JOURNAL_ACTION,
    miniapp_solar_journal_url,
    practice_queue_callback,
    solar_journal_callback,
    telegram_practice_link,
)
from app.services.reports.reminder_recipient import REVIEW_HOUR
from app.services.reports.solar_journal import (
    SOLAR_NOTE_LIMIT,
    SOLAR_NOTES_FILENAME,
    SolarNoteConflict,
    compare_solar_cycle_period,
    load_solar_journal,
    related_solar_cycles,
    save_solar_note,
    solar_cycle_priority_draft,
    solar_journal_payload,
    solar_notes_response,
    solar_trial_priority,
)
from app.services.reports.solar_note_content import merge_chat_solar_priority
from app.services.reports.solar_goal_measurements import (
    SOLAR_MEASUREMENT_LABELS, SolarMeasurementConflict, save_solar_measurement, solar_measurement_view,
)
from app.services.reports.solar_reminders import (
    REVIEW_END_HOUR,
    paid_solar_reminder_order,
    set_solar_reminder,
    solar_reminders_available,
)
from app.services.reports.solar_review import (
    SOLAR_CALENDAR_FILENAME,
    SOLAR_MONTHS_FILENAME,
    solar_months_response,
    solar_reviews_response,
)

SOLAR_CALLBACK = re.compile(
    rf"{SOLAR_JOURNAL_ACTION}([1-9][0-9]{{0,9}})"
    r"(?::(?:([1-9]|1[0-2])(?::(edit|read|confirm|delete|priority|carry|trycarry|compare|measure|measureedit|measureclear|measuredel)(?::([0-9a-f]{32}))?)?"
    r"|(months|quarters|txt|on|off|previous|trial|goalexample|recap[1-4])))?"
)
UNAVAILABLE = "Годовой дневник недоступен. Открой отчёт с аккаунта покупки."
PRIVATE_CHAT = "Годовой дневник открывается в личном чате с ботом."


class SolarJournalStates(StatesGroup):
    """Хранит выбранную сверку и версию записи до ввода ответа."""

    writing = State()


def _day(value: str, *, year: bool = True) -> str:
    """Показывает местную дату из сохранённого планера."""
    return date.fromisoformat(value).strftime("%d.%m.%Y" if year else "%d.%m")


def _button(label: str, report_id: int, period: int | None = None, action: str | None = None) -> InlineKeyboardButton:
    """Строит кнопку дневника с номером периода и действием."""
    key = solar_journal_callback(report_id, period)
    return InlineKeyboardButton(text=label, callback_data=f"{key}:{action}" if action else key)


async def _owned(
    session: AsyncSession, bot_id: int, telegram_id: int, report_id: int, *, write: bool = False,
) -> tuple[Report, dict] | None:
    """Находит оплаченный планер для владельца личного чата."""
    user = await UserRepository(session).get_by_telegram_id(bot_id=bot_id, telegram_id=telegram_id)
    return await load_solar_journal(session, bot_id=bot_id, user=user, report_id=report_id, for_update=write)


async def _show_journal(
    message: Message, session: AsyncSession, report: Report, planner: dict, number: int | None,
) -> None:
    """Показывает список периода или упражнение с общим для всех экранов статусом."""
    journal = await solar_journal_payload(session, report.id, planner, link_cycles=report)
    periods = journal["periods"]
    rid, zone = report.id, planner["timezone"]
    priority = None
    if number:
        item = periods[number - 1]
        month = item["personal_month"]
        lines = [
            f"Период {number} из 12 · {month['theme']}",
            f"{_day(item['start_date'])} — {_day(item['end_date'])}\nСверка · {_day(item['review_date'])} · {zone}",
        ]
        if step := item.get("roadmap_step"):
            lines.append(f"{step['title']}\n{step['action']}\nЧто записать · {step['record']}")
        priority = item["active_priority"]
        if priority:
            context = [f"Мой приоритет · {priority['goal']}"]
            if priority["indicator"]:
                context.append(f"Признак результата · {priority['indicator']}")
            if priority["baseline"]:
                context.append(f"Исходная точка · {priority['baseline']}")
            context.append(f"Записано в периоде {priority['period']}")
            lines.append("\n".join(context))
        lines.extend((f"Личный месяц {month['number']}\n{month['action']}", month["question"]))
        if quarter := next((item for item in journal["quarters"] if item["review_period"] == number), None):
            lines.extend((f"Сверка квартала {quarter['number']} · {quarter['title']}", quarter["action"]))
            if quarter.get("question"):
                lines.append(quarter["question"])
            if moment := quarter.get("transit_details"):
                lines.append(f"Время аспекта · {moment['clock']} ({moment['offset']}) · {moment['label']}")
                if note := moment.get("longitude_note"):
                    lines.append(note)
            lines.append("Что можно записать\n" + "\n".join(f"• {field}" for field in quarter["fields"]))
        entry = item["entry"]
        rows = [[_button("Изменить запись" if entry else "Записать наблюдение", rid, number, "edit")]]
        rows.append([_button("Личные замеры", rid, number, "measure")])
        previous = next((item for item in reversed(journal["measurements"]) if item["period"] < number), None)
        if previous:
            rows.append([_button(f"К замерам периода {previous['period']}", rid, previous["period"], "measure")])
        rows.append([_button("Изменить приоритет" if priority and priority["period"] == number
                             else "Записать приоритет здесь", rid, number, "priority")])
        if priority and priority["period"] != number:
            rows.append([_button("К исходной записи приоритета", rid, priority["period"])])
        if entry:
            rows.insert(0, [_button("Показать запись", rid, number, "read"), _button("Удалить запись", rid, number, "confirm")])
        navigation = []
        if number > 1:
            navigation.append(_button("‹ Предыдущая", rid, number - 1))
        if number < len(periods):
            navigation.append(_button("Следующая ›", rid, number + 1))
        if navigation:
            rows.append(navigation)
        if quarter := next((item for item in journal["quarters"] if number in item["periods"]), None):
            rows.append([_button("Итоги квартала", rid, action=f"recap{quarter['number']}")])
        rows.append([_button("Все сверки года", rid)])
    else:
        lines = [
            f"Годовой дневник · {report.title}", f"{_day(periods[0]['start_date'])} — {_day(periods[-1]['end_date'])} · {zone}",
            f"Наблюдения за {journal['count']} из {len(periods)} периодов.",
        ]
        if journal["annual_focus"]:
            lines.append(f"Тема соляра · {journal['annual_focus']}")
        rows = []
        if upcoming := journal["review"]["upcoming"]:
            item = periods[upcoming - 1]
            lines.append(f"Ближайшая сверка · {_day(item['review_date'])} · {item['personal_month']['theme']}")
            rows.append([_button("Открыть ближайшую сверку", rid, upcoming)])
        if journal["measurement_reviews"]:
            lines.append("Незавершённые замеры · " + str(len(journal["measurement_reviews"])))
            for sheet in journal["measurement_reviews"]:
                rows.append([_button(f"Замеры · период {sheet['period']} · {sheet['progress']}",
                                     rid, sheet["period"], "measure")])
        for start in range(0, len(periods), 3):
            rows.append([_button(f"{'✓ ' if p['observation'] else ''}{p['number']} · {_day(p['review_date'], year=False)}",
                                 rid, p["number"]) for p in periods[start:start + 3]])
        if journal["quarters"]:
            rows.append([_button(f"Квартал {item['number']}", rid, action=f"recap{item['number']}")
                         for item in journal["quarters"]])
        rows.append([_button("12 сверок (.ics)", rid, action="months"), _button("4 квартала (.ics)", rid, action="quarters")])
        if journal["count"]:
            lines.append(journal["review"]["question"])
        if journal["has_notes"]:
            rows.append([_button("Скачать записи (.txt)", rid, action="txt")])
        preference = await session.get(SolarReminder, rid)
        if preference and preference.timezone:
            lines.append(f"Напоминания включены · {REVIEW_HOUR:02}:00–{REVIEW_END_HOUR:02}:00 · {preference.timezone}.")
            rows.append([_button("Отключить напоминания", rid, action="off")])
        elif solar_reminders_available() and await paid_solar_reminder_order(session, report.bot_id, rid):
            lines.append(f"После включения бот напомнит о незаполненной сверке с {REVIEW_HOUR:02}:00 до "
                         f"{REVIEW_END_HOUR:02}:00 по времени соляра · {zone}.")
            rows.append([_button("Включить напоминания", rid, action="on")])
    if journal["cycles"].get("previous"):
        if number:
            rows.append([_button("Сравнить с прошлым циклом", rid, number, "compare")])
        if number in (None, 1):
            rows.append([_button("Из предыдущего цикла", rid, action="previous")])
    if number in (None, 1) and await solar_trial_priority(session, report):
        rows.append([_button("Приоритет из бесплатной пробы", rid, action="trial")])
    if number in (None, 1) and planner.get("goal_example"):
        rows.append([_button("Как проверить годовую цель", rid, action="goalexample")])
    if number in (None, 1) and (following := journal["cycles"].get("next")):
        rows.append([_button(f"К циклу {following['year']}", following["report_id"], 1)])
    if url := miniapp_solar_journal_url(report.bot_id, rid, number):
        rows.append([InlineKeyboardButton(text="Открыть в Mini App", web_app=WebAppInfo(url=url))])
    rows.append([InlineKeyboardButton(text="К ближайшим сверкам", callback_data=practice_queue_callback())])
    await message.answer("\n\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None,
                         protect_content=bool(priority), link_preview_options=LinkPreviewOptions(is_disabled=True))


def _recap_excerpt(text: str) -> str:
    """Оставляет место для всех периодов в одном сообщении Telegram."""
    return text if len(text) <= 140 else text[:139].rstrip() + "…"


async def _show_quarter_recap(
    message: Message, session: AsyncSession, report: Report, planner: dict, number: int,
) -> None:
    """Показывает приоритеты квартала и даёт перейти к полным записям."""
    journal = await solar_journal_payload(session, report.id, planner, link_cycles=report if number == 4 else None)
    quarter = next((item for item in journal["quarters"] if item["number"] == number), None)
    if quarter is None:
        await message.answer("Итоги этого квартала недоступны.")
        return
    recap, periods = quarter["recap"], journal["periods"]
    observed = recap["recorded"]
    lines = [
        f"Итоги квартала {number} · {quarter['title']}",
        f"{_day(quarter['start_date'])} — {_day(quarter['end_date'])}",
        f"Наблюдения за {len(observed)} из {len(quarter['periods'])} периодов.",
    ]
    for source in recap["priority_periods"]:
        priority = periods[source - 1]["active_priority"]
        label = (f"Приоритет на первый период · запись периода {source}" if source == recap["start_priority_period"]
                 else f"Приоритет с периода {source}")
        values = [label, _recap_excerpt(priority["goal"])]
        for field, title in (("indicator", "Признак результата"), ("baseline", "Исходная точка")):
            if priority[field]:
                values.append(f"{title} · {_recap_excerpt(priority[field])}")
        lines.append("\n".join(values))
    for period in observed:
        lines.append(f"Период {period}\n{_recap_excerpt(periods[period - 1]['observation'])}")
    if observed:
        lines.append(recap["question"])
    rid = report.id
    rows = [[_button(f"Запись · период {period}", rid, period, "read") for period in observed]] if observed else []
    for source in recap["priority_periods"]:
        if source not in observed:
            rows.append([_button(f"Приоритет · период {source}", rid, source, "read")])
    rows.append([_button("К сверке квартала", rid, quarter["review_period"])])
    if following := recap["next_period"]:
        rows.append([_button("К сверке следующего квартала", rid, following)])
    if following := journal["cycles"].get("next"):
        rows.append([_button(f"К циклу {following['year']}", following["report_id"], 1)])
    rows.append([_button("Годовой дневник", rid)])
    await message.answer(
        "\n\n".join(lines), parse_mode=None, protect_content=True, link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def _show_previous_cycle(message: Message, session: AsyncSession, report: Report, previous: dict) -> None:
    """Показывает выбранный итог и переход к его исходной сверке в личном чате."""
    rid = report.id
    copy = None
    goal = previous.get("goal")
    lines = [f"Из предыдущего цикла · {previous['year']}"]
    if goal:
        lines.extend(("Что беру в следующий цикл", goal))
        current = await session.get(SolarJournalNote, (rid, 1))
        if solar_cycle_priority_draft(current.text if current else "", previous) is not None:
            copy = _button("Сохранить как приоритет периода 1", rid, 1, f"carry:{previous['revision']}")
    rows = [[copy]] if copy else []
    rows.extend([
        [_button("К записи прошлого цикла", previous["report_id"], previous["period"], "read" if goal else None)],
        [_button("К первому периоду", rid, 1)],
    ])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         link_preview_options=LinkPreviewOptions(is_disabled=True),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _show_trial_priority(message: Message, session: AsyncSession, report: Report, source: dict) -> None:
    """Предлагает перенос после защищённого просмотра исходной цели."""
    rid = report.id
    fields = (
        ("Приоритет", "goal"), ("Признак результата", "indicator"),
        ("Первый шаг", "first_step"), ("Дата сверки из пробы", "checkin"),
    )
    lines = ["Приоритет из бесплатной пробы", *(f"{label} · {source[key]}" for label, key in fields if source[key])]
    note = await session.get(SolarJournalNote, (rid, 1))
    rows = []
    if solar_cycle_priority_draft(note.text if note else "", source) is not None:
        rows.append([_button("Сохранить как приоритет периода 1", rid, 1, f"trycarry:{source['revision']}")])
    rows.append([_button("К первому периоду", rid, 1)])
    await message.answer("\n\n".join(lines), parse_mode=None, protect_content=True,
                         link_preview_options=LinkPreviewOptions(is_disabled=True),
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def send_chat_solar_journal(
    message: Message, *, state: FSMContext, session: AsyncSession, bot_id: int, report_id: int, period: int | None = None,
    quarter: int | None = None,
) -> None:
    """Открывает ссылку из PDF или календаря после проверки доступа."""
    if message.chat.type != "private" or not message.from_user:
        await message.answer(PRIVATE_CHAT)
        return
    owned = await _owned(session, bot_id, message.from_user.id, report_id)
    if owned is None:
        await message.answer(UNAVAILABLE)
        return
    if await state.get_state() == SolarJournalStates.writing.state:
        await state.clear()
    if quarter is not None:
        await _show_quarter_recap(message, session, *owned, quarter)
        return
    await _show_journal(message, session, *owned, period)


async def _download(callback: CallbackQuery, message: Message, session: AsyncSession, report: Report, planner: dict, action: str) -> None:
    """Выгружает тот же личный календарь или архив, что доступен в Mini App."""
    if action == "txt":
        payload = solar_notes_response(await solar_journal_payload(session, report.id, planner))
        if payload is None:
            await callback.answer("Сохрани хотя бы одну запись, чтобы скачать итоги.", show_alert=True)
            return
        filename = SOLAR_NOTES_FILENAME
    else:
        bot = await session.get(Bot, report.bot_id)
        link = telegram_practice_link(bot, report.id) if bot else None
        if action == "months":
            payload, filename = solar_months_response(report, planner, link), SOLAR_MONTHS_FILENAME
        else:
            payload = solar_reviews_response(report, planner["quarter_reviews"], link)
            filename = SOLAR_CALENDAR_FILENAME
    await callback.answer()
    await message.answer_document(BufferedInputFile(payload.body, filename=filename))


async def _show_measurement(message: Message, report_id: int, period: int, note: SolarGoalMeasurement | None) -> None:
    """Показывает сохранённые числа и действие для редактирования."""
    lines = [f"Личная сверка · период {period}"]
    rows = [[_button("Изменить замеры" if note else "Записать замеры", report_id, period, "measureedit")]]
    if note:
        sheet = solar_measurement_view(note)
        lines.extend((sheet["metric"], *(f"{label} · {value or '—'}" for label, value in
                                         zip(SOLAR_MEASUREMENT_LABELS, sheet["values"], strict=True))))
        if sheet["before"] != "":
            lines.append(f"Среднее до · {sheet['before']}")
        if sheet["after"] != "":
            lines.append(f"Среднее после · {sheet['after']}")
        if sheet["difference"] != "":
            lines.append(f"Разница · {sheet['difference']}")
        rows.append([_button("Удалить замеры", report_id, period, "measureclear")])
    else:
        lines.append("Выбери один показатель с единицей. Запиши два значения до пробы и два после.")
    rows.append([_button("К периоду", report_id, period)])
    await message.answer("\n".join(lines), parse_mode=None, protect_content=True,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def _measurement_button(
    callback: CallbackQuery, message: Message, state: FSMContext, session: AsyncSession,
    report_id: int, planner: dict, period: int, action: str, revision: str | None,
) -> None:
    """Открывает числовой лист, редактор или подтверждение удаления."""
    note = await session.get(SolarGoalMeasurement, (report_id, period), populate_existing=True)
    back = _button("К замерам", report_id, period, "measure")
    if action == "measureedit":
        await state.set_data({"report_id": report_id, "period": period, "current_period": planner["periods"][period - 1],
                              "revision": note.revision if note else None, "measurement": True})
        await state.set_state(SolarJournalStates.writing)
        await callback.answer()
        prompt = ("Отправь пять строк. Сначала показатель с единицей, затем два замера до пробы и два после. "
                  "Для пустого замера поставь «-». /cancel отменяет ввод.")
        if note:
            sheet = solar_measurement_view(note)
            prompt += "\n\nСохранённые значения\n" + "\n".join([sheet["metric"], *(v or "-" for v in sheet["values"])])
        await message.answer(prompt, parse_mode=None, protect_content=True,
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[[back]]))
        return
    if action == "measureclear" and note:
        await callback.answer()
        confirm = _button("Да, удалить замеры", report_id, period, f"measuredel:{note.revision}")
        await message.answer("Удалить четыре замера и название показателя за этот период?",
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[[confirm, back]]))
        return
    if action == "measuredel":
        if not note or note.revision != revision:
            await callback.answer("Замеры изменились. Открой их заново.", show_alert=True)
            return
        await save_solar_measurement(session, report_id, period, "", [""] * 4, revision)
        await session.commit()
        note = None
    if await state.get_state() == SolarJournalStates.writing.state:
        await state.clear()
    await callback.answer("Замеры удалены." if action == "measuredel" else None)
    await _show_measurement(message, report_id, period, note)


async def solar_journal_button(callback: CallbackQuery, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Проверяет доступ и выполняет действие с выбранным годовым планером."""
    message = callback.message
    if not isinstance(message, Message) or message.chat.type != "private":
        await callback.answer(PRIVATE_CHAT, show_alert=True)
        return
    match = SOLAR_CALLBACK.fullmatch(callback.data or "")
    if not match or int(match[1]) > 2_147_483_647:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    raw_id, raw_period, edit, revision, action = match.groups()
    rid = int(raw_id)
    period = int(raw_period) if raw_period else None
    write = action in {"on", "off"} or edit in {"delete", "carry", "trycarry", "measuredel"}
    owned = await _owned(session, bot_id, callback.from_user.id, rid, write=write)
    if owned is None:
        await callback.answer(UNAVAILABLE, show_alert=True)
        return
    report, planner = owned
    if period is not None and edit and edit.startswith("measure"):
        await _measurement_button(callback, message, state, session, rid, planner, period, edit, revision)
        return
    if action == "goalexample":
        example = planner.get("goal_example")
        if not example:
            await callback.answer("Пример для этого отчёта недоступен.", show_alert=True)
            return
        lines = [example["heading"], example["intro"], f"{example['title']}\nТема соляра · {example['focus']}"]
        buttons = []
        for stage in example["stages"]:
            number = stage["period"]
            lines.append(f"{stage['label']} · период {number} · {_day(stage['date'])}\n{stage['text']}")
            buttons.append(_button(f"Период {number}", rid, number))
        await callback.answer()
        await message.answer(
            "\n\n".join(lines), parse_mode=None, protect_content=True,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                buttons[:2], buttons[2:], [_button("Начать свой замер", rid, 2, "measure")],
            ]),
        )
        return
    if edit == "compare":
        previous = (await related_solar_cycles(session, report)).get("previous")
        comparison = await compare_solar_cycle_period(session, report, planner, period, previous) if previous else None
        if comparison is None:
            await callback.answer("Сравнение с предыдущим циклом недоступно.", show_alert=True)
            return
        await callback.answer()
        sections = [f"Период {period} в двух циклах"]
        for side in ("previous", "current"):
            card = comparison[side]
            sections.append(
                f"Цикл {card['year']} · {card['theme']}\n"
                f"{_day(card['start_date'])} — {_day(card['end_date'])} · {card['place']}\n"
                f"Задача · {card['action']}\n"
                f"Моё наблюдение\n{card['observation'] or 'Пока без наблюдения.'}",
            )
        sections.append(comparison["question"])
        await message.answer(
            "\n\n".join(sections), parse_mode=None, protect_content=True,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [_button("К записи прошлого цикла", comparison["previous"]["report_id"], period)],
                [_button("К текущей записи", rid, period)],
            ]),
        )
        return
    if action in {"previous", "trial"} or edit in {"carry", "trycarry"}:
        from_trial = action == "trial" or edit == "trycarry"
        source = (await solar_trial_priority(session, report) if from_trial
                  else (await related_solar_cycles(session, report)).get("previous"))
        if source is None:
            await callback.answer("Исходная запись недоступна.", show_alert=True)
            return
        if action:
            await callback.answer()
            show = _show_trial_priority if from_trial else _show_previous_cycle
            await show(message, session, report, source)
            return
        note = await session.get(SolarJournalNote, (rid, 1))
        draft = None
        if period == 1 and revision and source.get("revision") == revision:
            draft = solar_cycle_priority_draft(note.text if note else "", source)
        if draft is None:
            await callback.answer("Проверь исходную сверку и запись приоритета первого периода.", show_alert=True)
            return
        await save_solar_note(session, rid, 1, draft, note.revision if note else None)
        await session.commit()
        if await state.get_state() == SolarJournalStates.writing.state:
            await state.clear()
        await callback.answer("Приоритет первого периода сохранён.")
        await _show_journal(message, session, report, planner, 1)
        return
    if action and action.startswith("recap"):
        await callback.answer()
        await _show_quarter_recap(message, session, report, planner, int(action.removeprefix("recap")))
        return
    if action in {"months", "quarters", "txt"}:
        await _download(callback, message, session, report, planner, action)
        return
    if action in {"on", "off"}:
        if action == "on" and not (solar_reminders_available() and await paid_solar_reminder_order(session, bot_id, rid)):
            await callback.answer("Напоминания для этого отчёта недоступны.", show_alert=True)
            return
        try:
            await set_solar_reminder(session, rid, planner, planner["timezone"] if action == "on" else None)
        except ValueError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        await session.commit()
    if period is not None and edit:
        note = await session.get(SolarJournalNote, (rid, period))
        back = _button("К сверке", rid, period)
        if edit in {"edit", "priority"}:
            item = planner["periods"][period - 1]
            await state.set_data({"report_id": rid, "period": period, "current_period": item,
                                  "revision": note.revision if note else None, "priority": edit == "priority"})
            await state.set_state(SolarJournalStates.writing)
            await callback.answer()
            if edit == "priority":
                await message.answer(
                    "Отправь одним сообщением приоритет, признак результата и исходную точку. "
                    "Каждое поле с новой строки. Третью строку можно пропустить.\n\n"
                    "Пример\nВозвращаться к рисунку раз в неделю\nОдна готовая зарисовка\n"
                    "В прошлом месяце рисовал дважды\n\n"
                    "Приоритет будет виден с этого периода. /cancel отменяет ввод.",
                    parse_mode=None, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[back]]),
                )
                return
            hint = "Отправь новый текст целиком." if note else "Запиши наблюдение одним сообщением."
            detail = f"Что записать · {item['roadmap_step']['record']}\n\n" if item.get("roadmap_step") else ""
            await message.answer(f"{detail}{item['personal_month']['question']}\n\n{hint} До {SOLAR_NOTE_LIMIT} символов. "
                                 "/cancel отменяет запись.", parse_mode=None,
                                 reply_markup=InlineKeyboardMarkup(inline_keyboard=[[back]]))
            return
        if note is None:
            await callback.answer("За этот период нет записи.", show_alert=True)
            return
        if edit == "read":
            await callback.answer()
            await message.answer(f"Период {period} · Моя запись\n\n{note.text}", parse_mode=None, protect_content=True,
                                 link_preview_options=LinkPreviewOptions(is_disabled=True))
            return
        if edit == "confirm":
            await callback.answer()
            delete = _button("Да, удалить", rid, period, f"delete:{note.revision}")
            await message.answer(f"Удалить запись за период {period}?", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[delete, back]]))
            return
        if revision != note.revision:
            await callback.answer("Запись изменилась. Открой её заново.", show_alert=True)
            return
        await save_solar_note(session, rid, period, "", revision)
        await session.commit()
    if await state.get_state() == SolarJournalStates.writing.state:
        await state.clear()
    await callback.answer()
    await _show_journal(message, session, report, planner, period)


async def save_chat_solar_note(message: Message, state: FSMContext, bot_id: int, session: AsyncSession) -> None:
    """Сохраняет наблюдение с проверкой периода, оплаты и версии текста."""
    if message.chat.type != "private" or not message.from_user:
        return
    data = await state.get_data()
    rid, period = data["report_id"], data["period"]
    owned = await _owned(session, bot_id, message.from_user.id, rid, write=True)
    if owned is None:
        await session.rollback()
        await state.clear()
        await message.answer(UNAVAILABLE)
        return
    report, planner = owned
    try:
        if planner["periods"][period - 1] != data["current_period"]:
            raise SolarNoteConflict("Сверка обновилась. Перечитай вопрос и попробуй снова.")
        text = message.text or ""
        if data.get("measurement"):
            lines = text.strip().splitlines()
            if len(lines) != 5:
                raise ValueError("Отправь показатель и четыре замера. Для пропуска используй «-».")
            metric, *raw_values = lines
            values = ["" if value.strip() == "-" else value for value in raw_values]
            await save_solar_measurement(session, rid, period, metric, values, data["revision"])
        else:
            if data.get("priority"):
                note = await session.get(SolarJournalNote, (rid, period))
                text = merge_chat_solar_priority(note.text if note else "", text)
            await save_solar_note(session, rid, period, text, data["revision"])
    except (SolarNoteConflict, SolarMeasurementConflict) as exc:
        await session.rollback()
        await state.clear()
        button = _button("К замерам", rid, period, "measure") if data.get("measurement") else _button("Открыть сверку", rid, period)
        await message.answer(str(exc), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))
        return
    except ValueError as exc:
        await session.rollback()
        await message.answer(str(exc))
        return
    await session.commit()
    await state.clear()
    if data.get("measurement"):
        await message.answer("Замеры сохранены.")
        note = await session.get(SolarGoalMeasurement, (rid, period))
        await _show_measurement(message, rid, period, note)
        return
    await message.answer("Запись сохранена.")
    await _show_journal(message, session, report, planner, period)


def build_router() -> Router:
    """Подключает кнопки годового календаря и ввод заметок."""
    router = Router(name="solar_journal")
    router.callback_query.register(solar_journal_button, F.data.startswith(SOLAR_JOURNAL_ACTION))
    router.message.register(save_chat_solar_note, SolarJournalStates.writing, is_profile_reply)
    return router
