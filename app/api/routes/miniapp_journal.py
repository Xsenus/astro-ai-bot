"""Личные планы, дневные записи и наблюдения за транзитами."""

import asyncio
from datetime import UTC, date, datetime, time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.miniapp_base import (
    JOURNAL_PAGE_SIZE,
    MONTH_PATTERN,
    OBSERVATION_MINUTE_PATTERN,
    PRIVATE_HEADERS,
    SKY_DATE_PATTERN,
    current_user,
    get_miniapp_bot,
    owned_miniapp_profile,
)
from app.api.routes.miniapp_forms import (
    DailyPracticeNoteForm,
    MonthReminderForm,
    PersonalMonthNoteForm,
    PersonalYearReflectionForm,
)
from app.config import settings
from app.database import get_session
from app.models.bot import Bot
from app.models.daily_practice_note import DailyPracticeNote
from app.models.month_note import MonthNote
from app.models.user import User
from app.services.astro.daily_practice_journal import (
    WEEK_REVIEW_QUESTION,
    DailyPracticeNoteConflict,
    daily_practice_week,
    save_daily_practice_note,
)
from app.services.astro.ephemeris import (
    birth_profile_context,
    compare_birth_times,
    monthly_transit_highlights,
    personal_transit_observation,
    weekly_transits,
)
from app.services.astro.local_birth_time import BirthTimeSelectionError
from app.services.astro.numerology import (
    month_review_day,
    numerology_snapshot,
    personal_month_plan,
    recent_day_practices,
)
from app.services.astro.personal_month_journal import (
    DAILY_MONTH_REVIEW_QUESTION,
    PersonalMonthNoteConflict,
    month_note_practice,
    month_note_practice_text,
    personal_month_daily_excerpt,
    personal_month_daily_notes,
    personal_month_references,
    personal_year_month_comparison,
    personal_year_review,
    recent_daily_note_months,
    save_personal_month_note,
)
from app.services.astro.personal_month_reminders import (
    personal_month_reminder_view,
    set_personal_month_reminder,
)
from app.services.astro.personal_year_reflections import (
    PersonalYearReflectionConflict,
    personal_year_reflections,
    save_personal_year_reflection,
    year_reflection_export_text,
    year_reflection_view,
)
from app.services.astro.sky import parse_sky_day
from app.services.reports.calendar_export import (
    CalendarEvent,
    personal_transits_ical,
    private_calendar_attachment,
    render_calendar,
)
from app.services.reports.practice_links import telegram_month_plan_url

router = APIRouter()


@router.get("/{bot_id:int}/numerology/{profile_id:int}")
async def miniapp_numerology_plan(
    profile_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session), view: Literal["months", "days", "overview", "year", "year-compare"] = "months",
    period: str | None = Query(default=None, pattern=MONTH_PATTERN),
    compare_first: str | None = Query(default=None, pattern=MONTH_PATTERN),
    compare_second: str | None = Query(default=None, pattern=MONTH_PATTERN),
):
    """Показывает владельцу личные годы, месяцы и практики последних семи дней."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    if view == "days":
        plan = recent_day_practices(profile.birth_date, profile.timezone)
        if not plan["days"]:
            raise HTTPException(422, "Проверь дату рождения в анкете.", headers=PRIVATE_HEADERS)
        days = [date.fromisoformat(practice["day"]) for practice in plan["days"]]
        notes = await session.scalars(select(DailyPracticeNote).where(
            DailyPracticeNote.birth_profile_id == profile.id, DailyPracticeNote.day.in_(days),
        ))
        saved = {note.day.isoformat(): daily_note_for_app(note) for note in notes}
        plan["days"] = [saved.get(practice["day"], practice) for practice in plan["days"]]
        return JSONResponse(plan, headers=PRIVATE_HEADERS)
    now = datetime.now(UTC)
    try:
        current, months = personal_month_plan(profile.birth_date, profile.timezone, period, now=now)
        if view == "year-compare":
            if (compare_first is None) != (compare_second is None):
                raise ValueError("Выбери оба месяца для сравнения.")
            pair = (compare_first, compare_second) if compare_first is not None and compare_second is not None else None
            comparison = await personal_year_month_comparison(
                session, profile, int((period or current)[:4]), now=now, periods=pair,
            )
            return JSONResponse({"comparison": comparison}, headers=PRIVATE_HEADERS)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    if view == "months":
        return JSONResponse({"months": months}, headers=PRIVATE_HEADERS)
    if view == "year":
        plan = await personal_year_review(session, profile, period or current, now=now)
        return JSONResponse(plan, headers=PRIVATE_HEADERS)
    month = next(item for item in months if item["period"] == (period or current))
    review_on = month_review_day(month["period"])
    transits = await asyncio.to_thread(
        monthly_transit_highlights, birth_profile_context(profile), review_day=review_on, now=now,
        enabled=settings.astro_ephemeris_enabled,
    )
    reminder = await personal_month_reminder_view(session, profile, review_on, now=now)
    previous, matching = await personal_month_references(session, profile, month["period"], month["number"], now=now)
    return JSONResponse({"month": month, "review_on": review_on.isoformat(), "transits": transits,
                         "reminder": reminder, "previous_entry": previous, "same_number_entry": matching},
                        headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/numerology/{profile_id:int}/reminders")
async def miniapp_set_personal_month_reminder(
    profile_id: int, form: MonthReminderForm, period: str = Query(pattern=MONTH_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Включает или отключает отдельную сверку в личном Telegram владельца."""
    if user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user, for_update=True)
    now = datetime.now(UTC)
    try:
        personal_month_plan(profile.birth_date, profile.timezone, period, now=now)
        review_on = month_review_day(period)
        await set_personal_month_reminder(session, profile, review_on, form.enabled, now=now)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.flush()
    payload = await personal_month_reminder_view(session, profile, review_on, now=now)
    await session.commit()
    return JSONResponse(payload, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/numerology/{profile_id:int}/calendar.ics")
async def miniapp_month_plan_calendar(
    profile_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session), period: str | None = Query(default=None, pattern=MONTH_PATTERN),
) -> Response:
    """Выгружает выбранную сверку или годовой план без содержимого дневника."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    now = datetime.now(UTC)
    if period is None:
        snapshot = numerology_snapshot(profile.birth_date, profile.timezone, now=now, month_count=12)
        if snapshot is None:
            raise HTTPException(422, "Проверь дату рождения в анкете.", headers=PRIVATE_HEADERS)
        months = snapshot["months"]
    else:
        try:
            _, plan = personal_month_plan(profile.birth_date, profile.timezone, period, now=now)
        except ValueError as exc:
            raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
        months = [month for month in plan if month["period"] == period]
    events = []
    for month in months:
        month_period = month["period"]
        events.append(CalendarEvent(
            f"month-practice:{bot.id}:{profile.id}:{month_period}",
            month_review_day(month_period),
            f"Astro AI · Сверка месяца · {month['theme']}",
            f"{month['action']}\n\n{month['question']}",
            telegram_month_plan_url(bot, profile.id, month_period),
        ))
    body = render_calendar(events, label="Personal Month Reviews", created_at=now)
    filename = f"astro-ai-month-review-{period}.ics" if period else "astro-ai-personal-months.ics"
    return private_calendar_attachment(body, filename=filename)


def daily_note_for_app(note: DailyPracticeNote) -> dict:
    """Возвращает сохранённый вопрос вместе с результатом одной дневной практики."""
    return {**note.practice, "day": note.day.isoformat(), "entry": {"text": note.text, "revision": note.revision}}


@router.get("/{bot_id:int}/daily-notes/{profile_id:int}")
async def miniapp_daily_notes(
    profile_id: int, before: str | None = Query(default=None, pattern=SKY_DATE_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Читает приватный архив дневных результатов, по одной странице за запрос."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    query = select(DailyPracticeNote).where(DailyPracticeNote.birth_profile_id == profile.id)
    if before is not None:
        try:
            cutoff = parse_sky_day(before)
        except ValueError as exc:
            raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
        query = query.where(DailyPracticeNote.day < cutoff)
    rows = (await session.scalars(query.order_by(DailyPracticeNote.day.desc()).limit(JOURNAL_PAGE_SIZE + 1))).all()
    visible = rows[:JOURNAL_PAGE_SIZE]
    return JSONResponse({
        "days": [daily_note_for_app(note) for note in visible],
        "next_before": visible[-1].day.isoformat() if len(rows) > JOURNAL_PAGE_SIZE else None,
    }, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/daily-notes/{profile_id:int}/week")
async def miniapp_daily_notes_week(
    profile_id: int, on: str | None = Query(default=None, pattern=SKY_DATE_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Читает сохранённые наблюдения за неделю по местным датам анкеты."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    try:
        week = await daily_practice_week(session, profile, parse_sky_day(on) if on is not None else None)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    return JSONResponse({
        "on": week.on.isoformat(), "start": week.start.isoformat(), "end": week.end.isoformat(),
        "earliest": week.earliest.isoformat(), "today": week.today.isoformat(),
        "previous": week.previous.isoformat() if week.previous else None,
        "next": week.following.isoformat() if week.following else None,
        "previous_with_notes": week.previous_with_notes.isoformat() if week.previous_with_notes else None,
        "next_with_notes": week.following_with_notes.isoformat() if week.following_with_notes else None,
        "available_days": week.available_days, "review_month": week.review_month, "question": WEEK_REVIEW_QUESTION,
        "days": [daily_note_for_app(note) for note in week.notes],
    }, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/daily-notes/{profile_id:int}/month")
async def miniapp_daily_notes_month(
    profile_id: int, period: str = Query(pattern=MONTH_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Возвращает дневные наблюдения для сверки в личном месячном дневнике."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    try:
        notes = await personal_month_daily_notes(session, profile, period)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    return JSONResponse({
        "period": period, "question": DAILY_MONTH_REVIEW_QUESTION,
        "days": [{**daily_note_for_app(note), "month_excerpt": personal_month_daily_excerpt(note)} for note in notes],
    }, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/daily-notes/{profile_id:int}/export.txt")
async def miniapp_daily_notes_export(
    profile_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Выгружает владельцу результаты и сохранённые вопросы по датам."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    notes = (await session.scalars(
        select(DailyPracticeNote).where(DailyPracticeNote.birth_profile_id == profile.id).order_by(DailyPracticeNote.day)
    )).all()
    if not notes:
        raise HTTPException(404, "Сохрани хотя бы один дневной результат.", headers=PRIVATE_HEADERS)
    entries = "\n\n".join(f"{note.day:%d.%m.%Y}\n{note.practice['question']}\n{note.text}" for note in notes)
    return Response(f"Дневные практики Astro AI\n\n{entries}\n", media_type="text/plain", headers={
        **PRIVATE_HEADERS, "X-Content-Type-Options": "nosniff",
        "Content-Disposition": 'attachment; filename="astro-ai-day-journal.txt"',
    })


@router.get("/{bot_id:int}/daily-notes/{profile_id:int}/{day}")
async def miniapp_daily_note(
    profile_id: int, day: str = PathParam(pattern=SKY_DATE_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Возвращает сохранённую версию дневной записи для сверки перед редактированием."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    try:
        day_date = parse_sky_day(day)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    note = await session.get(DailyPracticeNote, (profile.id, day_date))
    return JSONResponse({"day": daily_note_for_app(note) if note else None}, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/daily-notes/{profile_id:int}/{day}")
async def miniapp_save_daily_note(
    profile_id: int, form: DailyPracticeNoteForm, day: str = PathParam(pattern=SKY_DATE_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет дневной результат с версией или удаляет его по явному запросу."""
    if user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user, for_update=True)
    try:
        note = await save_daily_practice_note(session, profile, parse_sky_day(day), form.text, form.revision)
    except DailyPracticeNoteConflict as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse({"day": daily_note_for_app(note) if note else None}, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/birth-time-comparison/{profile_id:int}")
async def miniapp_birth_time_comparison(
    profile_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    minutes: Literal["15", "30", "60"] = "15",
    around: str | None = Query(default=None, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$"),
    utc_offset_seconds: int | None = Query(default=None, gt=-86400, lt=86400),
) -> JSONResponse:
    """Сравнивает вводимое время только в принадлежащей владельцу анкете."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    if not settings.astro_ephemeris_enabled:
        raise HTTPException(409, "Персональный расчёт пока отключён.", headers=PRIVATE_HEADERS)
    reference = birth_profile_context(profile)
    if around is not None:
        reference["birth_time"] = time.fromisoformat(around)
        if reference["birth_time"] != profile.birth_time:
            reference.pop("birth_utc_offset_seconds", None)
    if utc_offset_seconds is not None:
        reference["birth_utc_offset_seconds"] = utc_offset_seconds
    if reference["birth_time"] is None:
        raise HTTPException(422, "Введи примерное время для сравнения.", headers=PRIVATE_HEADERS)
    try:
        data = await asyncio.to_thread(compare_birth_times, reference, minutes=int(minutes))
    except BirthTimeSelectionError as exc:
        return JSONResponse({
            "message": str(exc),
            "birth_time_options": [{"seconds": choice.seconds, "label": choice.label} for choice in exc.choices],
        }, status_code=422, headers=PRIVATE_HEADERS)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    return JSONResponse(data, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/transits/{profile_id:int}")
async def miniapp_transits(
    profile_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    period: Literal["current", "next", "week3", "week4", "four_weeks", "twelve_weeks"] = "current",
    on: str | None = Query(default=None, pattern=SKY_DATE_PATTERN),
):
    """Возвращает аспекты за выбранный период только для анкеты владельца."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    if not settings.astro_ephemeris_enabled:
        raise HTTPException(409, "Персональный расчёт пока отключён.", headers=PRIVATE_HEADERS)
    try:
        start_on = parse_sky_day(on) if on is not None else None
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    week_offset = {"next": 1, "week3": 2, "week4": 3}.get(period, 0)
    weeks = 4 if period == "four_weeks" else 12 if period == "twelve_weeks" else 1
    now = datetime.now(UTC)
    try:
        snapshot = await asyncio.to_thread(
            weekly_transits, birth_profile_context(profile), now=now, start_on=start_on, week_offset=week_offset, weeks=weeks,
        )
    except ValueError as exc:
        raise HTTPException(
            422, "Проверь город и местное время рождения в анкете.", headers=PRIVATE_HEADERS,
        ) from exc
    snapshot["calendar_ics"] = personal_transits_ical(
        snapshot, bot_id=bot.id, profile_id=profile.id, created_at=now, telegram_username=bot.telegram_username, weeks=weeks,
    )
    return JSONResponse(snapshot, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/transits/{profile_id:int}/observation")
async def miniapp_transit_observation(
    profile_id: int, at: str = Query(pattern=OBSERVATION_MINUTE_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Открывает упражнение из личного Telegram на исходную минуту расчёта."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    if not settings.astro_ephemeris_enabled:
        raise HTTPException(409, "Персональный расчёт пока отключён.", headers=PRIVATE_HEADERS)
    try:
        moment = datetime.fromisoformat(at)
    except ValueError as exc:
        raise HTTPException(422, "Проверь дату и время наблюдения.", headers=PRIVATE_HEADERS) from exc
    if not 1900 <= moment.year <= 2100 or moment > datetime.now(UTC):
        raise HTTPException(422, "Выбери прошедший момент начиная с 1900 года.", headers=PRIVATE_HEADERS)
    try:
        observation = await asyncio.to_thread(
            personal_transit_observation, birth_profile_context(profile), moment=moment,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    return JSONResponse(observation, headers=PRIVATE_HEADERS)


def journal_entry(note: MonthNote) -> dict:
    """Возвращает наблюдение и сохранённую исходную практику для личного редактора."""
    practice = month_note_practice(note)
    return {"period": note.period, "text": note.text, "revision": note.revision,
            **({"practice": practice} if practice else {})}


@router.get("/{bot_id:int}/journal/{profile_id:int}")
async def miniapp_journal(
    profile_id: int, before: str | None = Query(default=None, pattern=MONTH_PATTERN),
    period: str | None = Query(default=None, pattern=MONTH_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Показывает страницу записей и отдельно загружает выбранный месяц."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    query = select(MonthNote).where(MonthNote.birth_profile_id == profile.id)
    if before is not None:
        query = query.where(MonthNote.period < before)
    notes = (await session.scalars(query.order_by(MonthNote.period.desc()).limit(JOURNAL_PAGE_SIZE + 1))).all()
    visible = notes[:JOURNAL_PAGE_SIZE]
    payload = {
        "entries": [journal_entry(note) for note in visible],
        "next_before": visible[-1].period if len(notes) > JOURNAL_PAGE_SIZE else None,
    }
    if before is None:
        payload["daily_periods"] = await recent_daily_note_months(session, profile, limit=JOURNAL_PAGE_SIZE)
    if period is not None:
        selected = await session.get(MonthNote, (profile.id, period))
        payload["selected_entry"] = journal_entry(selected) if selected else None
    return JSONResponse(payload, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/journal/{profile_id:int}/export.txt")
async def miniapp_journal_export(
    profile_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session), include_practice: bool = False,
) -> Response:
    """Выгружает месяцы и отдельные итоги лет в порядке дат одной анкеты."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    notes = (await session.scalars(
        select(MonthNote)
        .where(MonthNote.birth_profile_id == profile.id)
        .order_by(MonthNote.period)
    )).all()
    reflections = await personal_year_reflections(session, profile)
    if not notes and not reflections:
        raise HTTPException(404, "Сохрани хотя бы одну запись, чтобы скачать дневник.", headers=PRIVATE_HEADERS)
    entries = [
        "\n".join(part for part in (f"{note.period}\n{note.text}",
                                    month_note_practice_text(note) if include_practice else None) if part)
        for note in notes
    ]
    entries.extend(year_reflection_export_text(note, include_practice=include_practice) for note in reflections)
    return Response("\n\n".join(["Личный дневник Astro AI", *entries]) + "\n", media_type="text/plain", headers={
        **PRIVATE_HEADERS, "X-Content-Type-Options": "nosniff",
        "Content-Disposition": 'attachment; filename="astro-ai-month-journal.txt"',
    })


@router.put("/{bot_id:int}/journal/{profile_id:int}/{period}")
async def miniapp_save_note(
    profile_id: int, form: PersonalMonthNoteForm | PersonalYearReflectionForm, period: str = PathParam(pattern=MONTH_PATTERN),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет или удаляет заметку, проверяя версию и состояние записи владельца."""
    if user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    # Блокировка анкеты сериализует запись, даже пока заметка за месяц ещё не создана.
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user, for_update=True)
    if isinstance(form, PersonalYearReflectionForm):
        if not period.endswith("-01"):
            raise HTTPException(422, "Для итога года выбери календарный год.", headers=PRIVATE_HEADERS)
        try:
            reflection = await save_personal_year_reflection(
                session, profile, int(period[:4]), form.summary, form.next_step, form.revision,
            )
        except PersonalYearReflectionConflict as exc:
            raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
        await session.commit()
        return JSONResponse({"reflection": year_reflection_view(reflection) if reflection else None}, headers=PRIVATE_HEADERS)
    try:
        note = await save_personal_month_note(session, profile, period, form.text, form.revision)
    except PersonalMonthNoteConflict as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse({"entry": journal_entry(note) if note else None}, headers=PRIVATE_HEADERS)
