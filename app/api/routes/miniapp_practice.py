"""Практика по отчётам, календарь и сверка результатов."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.miniapp_base import PRIVATE_HEADERS, current_user, get_miniapp_bot
from app.api.routes.miniapp_forms import (
    CheckinReminderForm,
    ChildSupportOutcomeForm,
    FinanceDateNoteForm,
    FinanceFollowupForm,
    FinanceMeasurementForm,
    MonthNoteForm,
    MonthReminderForm,
    PairCheckinDayForm,
    PairCheckinReminderForm,
    PracticeReminderForm,
    PracticeRepeatForm,
    PracticeResultForm,
    PracticeStartForm,
    PracticeWeekForm,
    ReportMonthNoteForm,
    ReportPeriodReviewForm,
    ReportYearFollowupForm,
    ReportYearFollowupReminderForm,
    SolarReminderForm,
)
from app.database import get_session
from app.models.bot import Bot
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.models.solar_journal import SolarReminder
from app.models.user import User
from app.repositories.reports import ReportRepository
from app.services.reports.finance_calendar import (
    FINANCE_PRODUCTS,
    current_finance_calendar_response,
    finance_calendar_response,
)
from app.services.reports.finance_followup_reminders import set_finance_followup_reminder
from app.services.reports.finance_notes import (
    FINANCE_COMPARE_UNAVAILABLE,
    FINANCE_NOTE_CONFLICT,
    FINANCE_NOTE_UNAVAILABLE,
    attach_finance_notes,
    compare_finance_notes,
    editable_finance_event,
    finance_calendar_with_notes,
    finance_note_history,
    save_finance_note,
)
from app.services.reports.interactive_practice import (
    MAX_PRACTICE_START,
    MISSING_CHECKIN,
    InteractivePractice,
    PracticeReminderOrderUnavailable,
    PracticeReminderUnavailable,
    PracticeResultChanged,
    PracticeVersionChanged,
    load_report_practice,
    mark_practice_week,
    pending_practice_repeat,
    practice_calendar_response,
    practice_checkin_calendar,
    practice_repeat_response,
    practice_results_response,
    practice_view,
    progress_for_update,
    save_child_support_outcome,
    save_finance_followup,
    save_finance_measurement,
    save_paid_practice_result,
    save_pair_checkin_day,
    schedule_practice,
    set_practice_reminder,
    update_practice_repeat,
)
from app.services.reports.month_journal import (
    NO_REPORT_MONTH_NOTES,
    NO_YEAR_FOLLOWUP_EVENT,
    REPORT_DAILY_QUESTION,
    REPORT_MONTH_PATTERN,
    ReportMonthNoteConflict,
    add_report_month_plan,
    has_report_year,
    paid_report_for_month_journal,
    parse_report_month_review_date,
    report_daily_observations,
    report_month_calendar,
    report_month_journal,
    report_month_notes_response,
    report_months,
    report_year_followup_calendar,
    save_report_month_note,
    save_report_review_note,
    save_report_year_followup,
)
from app.services.reports.month_reminders import month_reminder_payload, set_month_reminder
from app.services.reports.pair_checkin_reminders import set_pair_checkin_reminder
from app.services.reports.practice_links import telegram_practice_link
from app.services.reports.practice_repeat_reminders import set_repeat_reminder
from app.services.reports.reminder_recipient import REVIEW_HOUR
from app.services.reports.saved_trials import matching_trial_notes
from app.services.reports.solar_goal_measurements import (
    SolarMeasurementConflict,
    save_solar_measurement,
)
from app.services.reports.solar_journal import (
    SolarNoteConflict,
    compare_solar_cycle_period,
    load_solar_journal,
    related_solar_cycles,
    save_solar_note,
    solar_journal_payload,
    solar_notes_response,
    solar_trial_priority,
)
from app.services.reports.solar_reminders import (
    REVIEW_END_HOUR,
    paid_solar_reminder_order,
    set_solar_reminder,
    solar_reminders_available,
)
from app.services.reports.solar_review import (
    get_solar_months,
    get_solar_reviews,
    solar_months_response,
    solar_reviews_response,
)
from app.services.reports.year_followup_reminders import (
    set_year_followup_reminder,
    year_followup_reminder_view,
)

router = APIRouter()


async def owned_report_practice(
    session: AsyncSession, *, bot: Bot, user: User | None, report_id: int, for_update: bool = False,
) -> tuple[Report, InteractivePractice, ReportPracticeProgress | None]:
    """Загружает доступный владельцу план и при записи защищает его от параллельных изменений."""
    owned = await load_report_practice(session, bot_id=bot.id, user=user, report_id=report_id, for_update=for_update)
    if owned is None:
        raise HTTPException(404, "План для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    return owned


@router.get("/{bot_id:int}/reports/{report_id:int}/solar-calendar.ics")
async def miniapp_solar_calendar(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session), period: Literal["quarter", "month"] = "quarter",
):
    """Отдаёт календарь готового соляра только владельцу отчёта."""
    report = await ReportRepository(session).get_for_user(
        report_id=report_id, bot_id=bot.id, user_id=user.id,
    ) if user and not user.is_anonymized else None
    if report is not None:
        link = telegram_practice_link(bot, report.id)
        if period == "month":
            if planner := get_solar_months(report):
                return solar_months_response(report, planner, link)
        elif reviews := await get_solar_reviews(report):
            return solar_reviews_response(report, reviews, link)
    raise HTTPException(404, "Календарь для этого отчёта недоступен.", headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/reports/{report_id:int}/practice")
async def miniapp_report_practice(
    report_id: int, finance_followup: bool = False,
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Открывает упражнения и сохранённые отметки из выбранного PDF."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id)
    payload = await practice_view(session, report, plan, progress, open_finance_followup=finance_followup)
    if link := telegram_practice_link(bot, report.id):
        payload["telegram_week_links"] = {week["number"]: link.week_url(week["number"]) for week in payload["weeks"]}
    if plan.source == "report":
        records = await matching_trial_notes(
            session, report, plan.steps, child_observations=plan.child_observations,
            finance_worksheet=plan.finance_worksheet, include_source=True,
        )
        sources = {note["week"]: note["source_trial_id"] for note in records if "source_trial_id" in note}
        if sources:
            payload["trial_sources"] = sources
        if notes := [note for note in records if note["text"] or note.get("review_text")]:
            payload["trial_note"] = notes[0]
            payload["trial_notes"] = notes
    return JSONResponse(payload, headers=PRIVATE_HEADERS)


async def _owned_solar_planner(
    session: AsyncSession, bot: Bot, user: User | None, report_id: int, *, for_update: bool = False,
) -> tuple[Report, dict]:
    """Открывает готовый годовой планер владельцу, блокируя запись при сохранении."""
    owned = await load_solar_journal(session, bot_id=bot.id, user=user, report_id=report_id, for_update=for_update)
    if owned is not None:
        return owned
    raise HTTPException(404, "Годовой дневник недоступен.", headers=PRIVATE_HEADERS)


async def _owned_report_months(
    session: AsyncSession, bot: Bot, user: User | None, report_id: int, period: str | None,
    *, for_update: bool = False,
) -> tuple[Report, list[dict]]:
    """Проверяет покупателя и выбранный месяц перед загрузкой или записью."""
    if for_update and user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    if user and not user.is_anonymized:
        report = await paid_report_for_month_journal(session, bot.id, user.id, report_id, for_update=for_update)
        if report is not None and (months := report_months(report)):
            if period is None or any(month["period"] == period for month in months):
                return report, months
    raise HTTPException(404, "Этот месяц отчёта недоступен.", headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/reports/{report_id:int}/months")
async def miniapp_report_months(
    report_id: int, period: str | None = Query(None, pattern=REPORT_MONTH_PATTERN),
    view: Literal["journal", "daily-observations"] = "journal",
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Показывает дневник отчёта или наблюдения выбранного месяца владельцу."""
    report, months = await _owned_report_months(session, bot, user, report_id, period)
    if view == "daily-observations":
        if period is None:
            raise HTTPException(422, "Выбери месяц отчёта.", headers=PRIVATE_HEADERS)
        month = next(item for item in months if item["period"] == period)
        return JSONResponse({
            "question": REPORT_DAILY_QUESTION,
            "observations": await report_daily_observations(session, report, month),
        }, headers=PRIVATE_HEADERS)
    return await _miniapp_month_journal_response(session, report, months, period)


@router.post("/{bot_id:int}/reports/{report_id:int}/months")
async def miniapp_add_report_month_plan(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Создаёт дополнительный дневник по запросу покупателя в Mini App."""
    plan = await add_report_month_plan(session, bot.id, user.id, report_id) if user else None
    if plan is None:
        raise HTTPException(404, "Дополнительный план для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    await session.commit()
    return await _miniapp_month_journal_response(session, *plan, None)


async def _miniapp_month_journal_response(session: AsyncSession, report: Report, months: list[dict], period: str | None):
    """Возвращает дневник и состояние уведомлений в приватном ответе."""
    journal = await report_month_journal(session, report, months, period)
    journal["reminders"] = await month_reminder_payload(session, report, months)
    if year := journal["review"]["year"]:
        year["reminder"] = await year_followup_reminder_view(session, report, year)
    return JSONResponse(journal, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/reports/{report_id:int}/months.ics")
async def miniapp_report_month_calendar(
    report_id: int, year_followup: bool = False, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Отдаёт владельцу календарь месячных сверок по отчёту."""
    report, months = await _owned_report_months(session, bot, user, report_id, None)
    if not has_report_year(months):
        raise HTTPException(404, "Календарь для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    link = telegram_practice_link(bot, report.id)
    if year_followup:
        if attachment := await report_year_followup_calendar(session, report, months, link):
            return attachment
        raise HTTPException(404, NO_YEAR_FOLLOWUP_EVENT, headers=PRIVATE_HEADERS)
    return await report_month_calendar(session, report, months, link)


@router.get("/{bot_id:int}/reports/{report_id:int}/months.txt")
async def miniapp_report_month_notes(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Скачивает записи по месяцам в границах покупателя Telegram."""
    report, months = await _owned_report_months(session, bot, user, report_id, None)
    journal = await report_month_journal(session, report, months, include_practice_context=False)
    if archive := report_month_notes_response(journal):
        return archive
    raise HTTPException(404, NO_REPORT_MONTH_NOTES, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/months/reminders")
async def miniapp_month_reminder(
    report_id: int, form: MonthReminderForm, bot: Bot = Depends(get_miniapp_bot),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
) -> Response:
    """Управляет напоминаниями только для владельца оплаченного отчёта."""
    report, months = await _owned_report_months(session, bot, user, report_id, None, for_update=True)
    try:
        await set_month_reminder(session, report, months, form.enabled)
    except ValueError as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(await month_reminder_payload(session, report, months), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/months/{period}")
async def miniapp_save_report_month(
    report_id: int, form: ReportMonthNoteForm | ReportPeriodReviewForm | ReportYearFollowupForm | ReportYearFollowupReminderForm,
    period: str = PathParam(pattern=REPORT_MONTH_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет запись месяца или вывод за период."""
    report, months = await _owned_report_months(session, bot, user, report_id, period, for_update=True)
    try:
        if isinstance(form, ReportYearFollowupReminderForm):
            await set_year_followup_reminder(session, report, period, form.revision, form.enabled)
        elif isinstance(form, ReportYearFollowupForm):
            await save_report_year_followup(
                session, report_id, months, period, revision=form.revision, source_revision=form.source_revision,
                review_on=form.review_on, result=form.result, remove=form.remove,
            )
        elif isinstance(form, ReportPeriodReviewForm):
            await save_report_review_note(
                session, report_id, months, period, form.summary, form.next_step, form.revision, kind=form.kind,
            )
        else:
            chosen_day = parse_report_month_review_date(form.review_on)
            await save_report_month_note(
                session, report_id, period, form.text, form.revision, intention=form.intention,
                review_on=chosen_day, keep_review_on="review_on" not in form.model_fields_set,
            )
    except ReportMonthNoteConflict as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return await _miniapp_month_journal_response(session, report, months, period)


@router.get("/{bot_id:int}/reports/{report_id:int}/solar-journal")
async def miniapp_solar_journal(
    report_id: int, compare_period: int | None = Query(None, ge=1, le=12),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Показывает периоды из PDF и сохранённые владельцем ответы."""
    report, planner = await _owned_solar_planner(session, bot, user, report_id)
    if compare_period is not None:
        previous = (await related_solar_cycles(session, report)).get("previous")
        if previous and (comparison := await compare_solar_cycle_period(session, report, planner, compare_period, previous)):
            return JSONResponse(comparison, headers=PRIVATE_HEADERS)
        raise HTTPException(404, "Сравнение с предыдущим циклом недоступно.", headers=PRIVATE_HEADERS)
    return await _miniapp_solar_journal_response(session, report, planner)


async def _miniapp_solar_journal_response(session: AsyncSession, report: Report, planner: dict):
    """Добавляет к дневнику настройки уведомлений для подписанного владельца."""
    journal = await solar_journal_payload(session, report.id, planner, link_cycles=report)
    journal["trial_priority"] = await solar_trial_priority(session, report)
    preference = await session.get(SolarReminder, report.id)
    journal["reminders"] = {
        "available": solar_reminders_available() and await paid_solar_reminder_order(
            session, report.bot_id, report.id,
        ),
        "timezone": preference.timezone if preference else None,
        "from_hour": REVIEW_HOUR, "until_hour": REVIEW_END_HOUR,
    }
    return JSONResponse(journal, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/solar-journal/reminders")
async def miniapp_solar_reminders(
    report_id: int, form: SolarReminderForm, bot: Bot = Depends(get_miniapp_bot),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Принимает согласие на уведомления только от владельца оплаченного дневника."""
    report, planner = await _owned_solar_planner(session, bot, user, report_id, for_update=True)
    if form.timezone is not None:
        if not solar_reminders_available():
            raise HTTPException(409, "Напоминания сейчас недоступны.", headers=PRIVATE_HEADERS)
        if not await paid_solar_reminder_order(session, bot.id, report_id):
            raise HTTPException(404, "Напоминания для этого отчёта недоступны.", headers=PRIVATE_HEADERS)
    try:
        await set_solar_reminder(session, report_id, planner, form.timezone)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return await _miniapp_solar_journal_response(session, report, planner)


@router.get("/{bot_id:int}/reports/{report_id:int}/solar-journal.txt")
async def miniapp_solar_notes(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Скачивает сохранённые заметки из годового дневника владельца."""
    _, planner = await _owned_solar_planner(session, bot, user, report_id)
    if archive := solar_notes_response(await solar_journal_payload(session, report_id, planner)):
        return archive
    raise HTTPException(404, "Сохрани хотя бы одну запись, чтобы скачать итоги.", headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/solar-journal/{period:int}")
async def miniapp_save_solar_note(
    report_id: int, form: MonthNoteForm, period: int = PathParam(ge=1, le=12),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет ответ к периоду или удаляет его при очистке записи."""
    report, planner = await _owned_solar_planner(session, bot, user, report_id, for_update=True)
    try:
        await save_solar_note(session, report_id, period, form.text, form.revision)
    except SolarNoteConflict as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return await _miniapp_solar_journal_response(session, report, planner)


class SolarMeasurementForm(BaseModel):
    """Принимает показатель, четыре замера и версию листа."""

    metric: str = Field(max_length=120)
    values: list[str] = Field(min_length=4, max_length=4)
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


@router.put("/{bot_id:int}/reports/{report_id:int}/solar-journal/{period:int}/measurement")
async def miniapp_save_solar_measurement(
    report_id: int, form: SolarMeasurementForm, period: int = PathParam(ge=1, le=12),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет числовую сверку владельца с блокировкой готового отчёта."""
    report, planner = await _owned_solar_planner(session, bot, user, report_id, for_update=True)
    try:
        await save_solar_measurement(session, report.id, period, form.metric, form.values, form.revision)
    except SolarMeasurementConflict as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return await _miniapp_solar_journal_response(session, report, planner)


@router.get("/{bot_id:int}/reports/{report_id:int}/practice/finance-current")
async def miniapp_current_finance(
    report_id: int, start_on: date | None = None,
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Пересчитывает финансовые даты для владельца готового PDF."""
    report, _, _ = await owned_report_practice(session, bot=bot, user=user, report_id=report_id)
    if (calendar := await finance_calendar_with_notes(session, report, start_on=start_on)) is None:
        raise HTTPException(404, "Текущий календарь для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    calendar["note_history"] = await finance_note_history(session, report.id)
    return JSONResponse(calendar, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/finance-current/{day}")
async def miniapp_save_finance_date_note(
    report_id: int, day: date, form: FinanceDateNoteForm,
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Записывает итог даты с проверкой аккаунта покупки и редакции."""
    report, _, _ = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    if (target := await editable_finance_event(session, report, start_on=form.start_on, day=day)) is None:
        raise HTTPException(404, FINANCE_NOTE_UNAVAILABLE, headers=PRIVATE_HEADERS)
    try:
        saved, note = await save_finance_note(
            session, report.id, target[1], start_on=form.start_on, text=form.text, revision=form.revision,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    if not saved:
        return JSONResponse({"message": FINANCE_NOTE_CONFLICT, "finance_note": note}, status_code=409, headers=PRIVATE_HEADERS)
    await session.commit()
    calendar, event = target
    await attach_finance_notes(session, report.id, calendar)
    return JSONResponse({
        "note": event["note"], "note_history": await finance_note_history(session, report.id),
        "previous_notes": {item["day"]: item["previous_note"] for item in calendar["events"] if not item["published"]},
    }, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/reports/{report_id:int}/practice/finance-compare")
async def miniapp_compare_finance_notes(
    report_id: int, topic: str = Query(min_length=1, max_length=64),
    first: date | None = None, second: date | None = None,
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сравнивает сохранённые записи одной темы для владельца отчёта."""
    report, _, _ = await owned_report_practice(session, bot=bot, user=user, report_id=report_id)
    if report.product_code not in FINANCE_PRODUCTS:
        raise HTTPException(404, FINANCE_COMPARE_UNAVAILABLE, headers=PRIVATE_HEADERS)
    try:
        comparison = await compare_finance_notes(session, report.id, topic, first=first, second=second)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    if comparison is None:
        raise HTTPException(404, FINANCE_COMPARE_UNAVAILABLE, headers=PRIVATE_HEADERS)
    return JSONResponse(comparison, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/reports/{report_id:int}/practice-calendar.ics")
async def miniapp_report_practice_calendar(
    report_id: int, week: int | None = Query(None, ge=1, le=4),
    period: Literal["review", "finance", "finance-current", "repeat", "pair", "support", "finance-followup"] = "review",
    day: date | None = None, plan_key: str | None = Query(None, pattern=r"^[0-9a-f]{64}$"),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Выгружает даты и повторы в календарь владельца плана."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id)
    link = telegram_practice_link(bot, report.id)
    if period == "finance-current":
        calendar = await current_finance_calendar_response(report, start_on=day, link=link)
        if calendar is None:
            raise HTTPException(404, "Для этого периода нет финансовых дат.", headers=PRIVATE_HEADERS)
        return calendar
    if period in {"pair", "support", "finance-followup"}:
        calendar = practice_checkin_calendar(report, plan, progress, kind=period, link=link)
        if calendar is None:
            raise HTTPException(404, MISSING_CHECKIN[period], headers=PRIVATE_HEADERS)
        return calendar
    if period == "repeat":
        try:
            return practice_repeat_response(report, plan, progress, submitted_key=plan_key, week=week, day=day, link=link)
        except PracticeVersionChanged as exc:
            raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    if period == "finance":
        calendar = finance_calendar_response(report, plan.finance_calendar, link=link)
        if calendar is None:
            raise HTTPException(404, "В этом отчёте нет финансовых дат.", headers=PRIVATE_HEADERS)
        return calendar
    calendar = practice_calendar_response(report, plan, progress, week=week, link=link)
    if calendar is None:
        raise HTTPException(404, "Сначала сохрани дату начала плана.", headers=PRIVATE_HEADERS)
    return calendar


@router.get("/{bot_id:int}/reports/{report_id:int}/practice-results.txt")
async def miniapp_report_practice_results(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Скачивает текстовые итоги только для владельца плана в Telegram."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id)
    if (results := await practice_results_response(session, report, plan, progress)) is not None:
        return results
    raise HTTPException(404, "Сохрани запись или отметь неделю, чтобы скачать итоги.", headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice")
async def miniapp_schedule_practice(
    report_id: int, form: PracticeStartForm, bot: Bot = Depends(get_miniapp_bot),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Сохраняет выбранную дату начала и распределяет четыре недели по календарю."""
    report, plan, existing = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    if form.day > MAX_PRACTICE_START:
        raise HTTPException(422, "Выбери дату начала пораньше.", headers=PRIVATE_HEADERS)
    try:
        progress = progress_for_update(session, report_id=report_id, plan=plan, submitted_key=form.plan_key, progress=existing)
    except PracticeVersionChanged as exc:
        raise HTTPException(409, "План обновился. Открой его снова.", headers=PRIVATE_HEADERS) from exc
    schedule_practice(progress, form.day)
    await session.commit()
    return JSONResponse(await practice_view(session, report, plan, progress), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/{week:int}")
async def miniapp_mark_practice_week(
    report_id: int, form: PracticeWeekForm, week: int = PathParam(ge=1, le=4),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Отмечает или возвращает в работу одну неделю личного плана."""
    report, plan, existing = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    try:
        progress = progress_for_update(session, report_id=report_id, plan=plan, submitted_key=form.plan_key, progress=existing)
    except PracticeVersionChanged as exc:
        raise HTTPException(409, "План обновился. Открой его снова.", headers=PRIVATE_HEADERS) from exc
    mark_practice_week(progress, week, form.completed)
    await session.commit()
    return JSONResponse(await practice_view(session, report, plan, progress), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/reminders")
async def miniapp_practice_reminders(
    report_id: int, form: PracticeReminderForm | PairCheckinReminderForm, bot: Bot = Depends(get_miniapp_bot),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Меняет согласие только из личной библиотеки владельца отчёта."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    if isinstance(form, PairCheckinReminderForm):
        try:
            reminder = await set_pair_checkin_reminder(session, report, form.day, form.revision, form.enabled)
        except ValueError as exc:
            raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
        await session.commit()
        return JSONResponse({**reminder, "revision": form.revision}, headers=PRIVATE_HEADERS)
    try:
        await set_practice_reminder(session, report=report, plan=plan, progress=progress,
                                    submitted_key=form.plan_key, timezone=form.timezone)
    except PracticeReminderUnavailable as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except PracticeReminderOrderUnavailable as exc:
        raise HTTPException(404, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(await practice_view(session, report, plan, progress), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/repeat")
async def miniapp_update_practice_repeat(
    report_id: int, form: PracticeRepeatForm, bot: Bot = Depends(get_miniapp_bot),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Сохраняет повтор и возвращает обновлённый личный план."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    try:
        if form.action == "reminder":
            if form.enabled is None or form.day is None or form.revision is None:
                raise HTTPException(422, "Укажи дату, редакцию повтора и согласие.", headers=PRIVATE_HEADERS)
            active = pending_practice_repeat(plan, progress)
            if (form.plan_key != plan.key or not active or form.day.isoformat() != active["day"]
                    or form.revision != active["revision"]):
                raise PracticeResultChanged("Повтор изменился. Открой сверку заново.")
            await set_repeat_reminder(session, report, active, form.revision, form.enabled)
        else:
            update_practice_repeat(plan, progress, submitted_key=form.plan_key, revision=form.revision,
                                   action=form.action, week=form.week, day=form.day, result=form.result)
    except (PracticeVersionChanged, PracticeResultChanged) as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(409 if form.action == "reminder" else 422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(await practice_view(session, report, plan, progress), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/{week:int}/result")
async def miniapp_save_practice_result(
    report_id: int, form: PracticeResultForm, week: int = PathParam(ge=1, le=4),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет личный результат или удаляет выбранную запись владельца."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    try:
        progress = await save_paid_practice_result(
            session, report_id=report_id, plan=plan, progress=progress, submitted_key=form.plan_key,
            week=week, text=form.text, revision=form.revision, agreement_answers=form.agreement_answers,
        )
    except (PracticeVersionChanged, PracticeResultChanged) as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(await practice_view(session, report, plan, progress), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/pair-checkin-date")
async def miniapp_save_pair_checkin_day(
    report_id: int, form: PairCheckinDayForm, bot: Bot = Depends(get_miniapp_bot),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Меняет дату открытой сверки владельца парного отчёта."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    try:
        progress = await save_pair_checkin_day(
            session, report_id=report.id, plan=plan, progress=progress, submitted_key=form.plan_key,
            day=form.day, revision=form.revision,
        )
    except (PracticeVersionChanged, PracticeResultChanged) as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(await practice_view(session, report, plan, progress), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/{week:int}/measurements")
async def miniapp_save_finance_measurement(
    report_id: int, form: FinanceMeasurementForm, week: int = PathParam(ge=1, le=4),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Проверяет покупку и сохраняет один финансовый замер."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    try:
        progress = save_finance_measurement(
            session, report_id=report_id, plan=plan, progress=progress, submitted_key=form.plan_key,
            week=week, values=form.values, revision=form.revision, control=form.control,
        )
    except (PracticeVersionChanged, PracticeResultChanged) as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(await practice_view(session, report, plan, progress), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/finance-followup/reminder")
async def miniapp_finance_followup_reminder(
    report_id: int, form: CheckinReminderForm,
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Включает или отзывает напоминание только для актуальной сверки владельца."""
    report, _, _ = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    try:
        reminder = await set_finance_followup_reminder(session, report, form.day, form.revision, form.enabled)
    except ValueError as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse({**reminder, "revision": form.revision}, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/support-outcome")
async def miniapp_save_child_support_outcome(
    report_id: int, form: ChildSupportOutcomeForm, bot: Bot = Depends(get_miniapp_bot),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Сохраняет итог повтора после проверки покупки, даты и редакции."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    try:
        save_child_support_outcome(plan, progress, **form.model_dump())
    except (PracticeResultChanged, PracticeVersionChanged) as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(await practice_view(session, report, plan, progress), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/practice/{week:int}/finance-followup")
async def miniapp_save_finance_followup(
    report_id: int, form: FinanceFollowupForm, week: int = PathParam(ge=1, le=4),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет поля финансовой сверки только у владельца оплаченного плана."""
    report, plan, progress = await owned_report_practice(session, bot=bot, user=user, report_id=report_id, for_update=True)
    try:
        progress = save_finance_followup(
            session, report_id=report_id, plan=plan, progress=progress, submitted_key=form.plan_key,
            week=week, values=form.values, revision=form.revision,
        )
    except (PracticeVersionChanged, PracticeResultChanged) as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    payload = await practice_view(session, report, plan, progress, open_finance_followup=True)
    return JSONResponse(payload, headers=PRIVATE_HEADERS)
