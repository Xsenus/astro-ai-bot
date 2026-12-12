"""Чтение отчёта, закладки и записи о наблюдениях."""

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictBool, field_validator, model_validator
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.api.routes.miniapp_base import PRIVATE_HEADERS, current_user, get_miniapp_bot
from app.config import settings
from app.database import get_session
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import (
    Report,
    ReportReadingActivity,
    ReportReadingBookmark,
    ReportReadingPosition,
)
from app.models.report_house_note import ReportHouseNote
from app.models.user import User
from app.repositories.reports import ReportRepository
from app.services.astro.ephemeris import EPHEMERIS_MODE
from app.services.reports.aspect_notes import (
    ASPECT_NOTE_CONFLICT,
    AspectNoteInput,
    aspect_practice_keys,
    aspect_review_summary,
    read_aspect_notes,
    save_aspect_note,
)
from app.services.reports.aspect_reminders import aspect_reminders
from app.services.reports.calculation_facts import (
    report_birth_sky,
    report_calculation_facts,
    report_sky_comparison,
    report_solar_sky,
)
from app.services.reports.calendar_export import (
    CalendarEvent,
    private_calendar_attachment,
    render_calendar,
)
from app.services.reports.chart_export import report_positions_attachment
from app.services.reports.chart_figure import chart_review, relationship_wheel
from app.services.reports.chart_note_export import NO_CHART_NOTES, chart_notes_attachment
from app.services.reports.chart_note_search import search_chart_notes
from app.services.reports.finance_calendar import finance_calendar_payload
from app.services.reports.first_step_feedback import (
    FirstStepAnswer,
    first_step_available,
    first_step_feedback,
    save_first_step_feedback,
)
from app.services.reports.house_notes import (
    HOUSE_NOTE_LIMIT,
    house_reading_key,
    read_house_notes,
    save_house_note,
)
from app.services.reports.house_reminders import house_reminder_views, set_house_reminder
from app.services.reports.interactive_practice import PRACTICE_RETURN_WINDOW, has_report_practice
from app.services.reports.month_journal import (
    custom_month_review_dates,
    paid_report_for_month_journal,
    report_month_end,
    report_month_snapshot,
    report_months,
)
from app.services.reports.order_history import can_read_saved_report, existing_report_pdf
from app.services.reports.practice_links import ASPECT_KEY_PATTERN, telegram_house_review_url
from app.services.reports.renderer import ReportRenderer
from app.services.reports.solar_review import get_solar_months

router = APIRouter()


async def _owned_report_reading(
    session: AsyncSession, bot: Bot, user: User | None, report_id: int, *, for_update: bool = False,
) -> tuple[Report, Order]:
    """Открывает сохранённый текст владельцу при действующей покупке."""
    row = None
    if for_update and user is not None:
        user = await session.get(User, user.id, with_for_update={"key_share": True}, populate_existing=True)
    if user is not None and not user.is_anonymized:
        row = await ReportRepository(session).get_readable_purchase(
            report_id=report_id, bot_id=bot.id, user_id=user.id, for_update=for_update,
        )
    if row is None:
        raise HTTPException(404, "Текст этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    return row


def _report_reading_chapters(report: Report, snapshot: dict) -> tuple[list[dict], str]:
    """Привязывает закладки к заголовкам, учитывая их повторы."""
    numbers, paired, additional = report_month_snapshot(report)
    if additional:
        field = "pair_numerology" if paired else "numerology"
        snapshot = {**snapshot, field: numbers}
    chapters = ReportRenderer().reading_chapters(
        report.content_text or "", snapshot, finance_calendar_payload(report), product_code=report.product_code,
    )
    version = hashlib.sha256(json.dumps(chapters, ensure_ascii=False).encode()).hexdigest()[:16]
    occurrences: dict[str, int] = {}
    for chapter in chapters:
        heading = chapter["heading"]
        number = occurrences.get(heading, 0) + 1
        occurrences[heading] = number
        chapter["key"] = hashlib.sha256(f"{heading}\0{number}".encode()).hexdigest()[:24]
    return chapters, version


def _report_reading_charts(snapshot: dict, *, include_time_comparison: bool = False) -> list[dict]:
    """Привязывает закладки к типу сохранённой карты и номеру дома."""
    charts = chart_review(snapshot, include_time_comparison=include_time_comparison)
    for chart in charts:
        for house in chart["houses"]:
            house["bookmark_key"] = house_reading_key(chart["key"], house["number"])
    return charts


def _reading_house_keys(charts: list[dict]) -> list[str]:
    """Собирает доступные места для закладок и наблюдений."""
    return [house["bookmark_key"] for chart in charts for house in chart["houses"]]


async def _reading_bookmarks(session: AsyncSession, report_id: int, available: list[str]) -> list[str]:
    """Выбирает закладки, которые можно открыть в сохранённом отчёте."""
    keys = set(await session.scalars(
        select(ReportReadingBookmark.chapter_key).where(ReportReadingBookmark.report_id == report_id),
    ))
    return [key for key in available if key in keys]


@router.get("/{bot_id:int}/reading-queue")
async def miniapp_reading_queue(
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Показывает до трёх доступных отчётов для продолжения чтения."""
    items = []
    if user is None or user.is_anonymized:
        return JSONResponse({"items": items}, headers=PRIVATE_HEADERS)
    query = (
        select(Report, Order.id, Order.status, BirthProfile.name, ReportReadingPosition.chapter_key)
        .join(ReportReadingPosition, ReportReadingPosition.report_id == Report.id)
        .join(Order, Report.order_id == Order.id)
        .outerjoin(BirthProfile, and_(BirthProfile.id == Order.birth_profile_id,
                                     BirthProfile.bot_id == bot.id, BirthProfile.user_id == user.id))
        .where(Report.bot_id == bot.id, Report.user_id == user.id, Report.product_code != "free_mini_report",
               Order.bot_id == bot.id, Order.user_id == user.id, Order.amount > 0,
               Order.status.in_(("paid", "completed", "pdf_failed")))
        .options(load_only(Report.id, Report.title, Report.status, Report.quality_status, Report.content_text,
                           Report.chart_data, Report.product_code))
        .order_by(ReportReadingPosition.opened_at.desc().nulls_last(), Report.id.desc())
        .execution_options(yield_per=8)
    )
    rows = await session.stream(query)
    try:
        async for report, order_id, order_status, name, key in rows:
            if not can_read_saved_report(order_status, report.status, report.quality_status,
                                         bool((report.content_text or "").strip())):
                continue
            snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
            chapters, _ = _report_reading_chapters(report, snapshot)
            for number, chapter in enumerate(chapters[1:], start=2):
                if chapter["key"] == key:
                    items.append({"report_id": report.id, "title": report.title, "order_id": order_id,
                                  "profile_name": name, "chapter": chapter["heading"], "number": number,
                                  "total": len(chapters)})
                    break
            if len(items) == 3:
                break
    finally:
        await rows.close()
    return JSONResponse({"items": items}, headers=PRIVATE_HEADERS)


class HouseObservationCursor(BaseModel):
    """Хранит адрес последней записи выданной страницы."""

    report_id: int = Field(gt=0, le=2_147_483_647)
    house_key: str = Field(pattern=r"^[a-f0-9]{24}$")


class ObservationSearchFields(BaseModel):
    """Принимает текст поиска по личным наблюдениям в теле запроса."""

    query: str = Field(default="", max_length=120)
    state: Literal["all", "open", "completed"] = "all"


class HouseObservationSearch(ObservationSearchFields):
    """Поддерживает курсор ранее выпущенного поиска по домам."""

    after: HouseObservationCursor | None = None


@router.post("/{bot_id:int}/house-observations")
async def miniapp_house_observations(
    form: HouseObservationSearch, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Открывает поиск по записям в личной библиотеке покупателя."""
    if user is None or user.is_anonymized:
        return JSONResponse({"items": [], "next": None}, headers=PRIVATE_HEADERS)
    after = (form.after.report_id, "house", form.after.house_key) if form.after else None
    page = await search_chart_notes(
        session, bot_id=bot.id, user_id=user.id, query=form.query, state=form.state, kind="house", after=after,
    )
    for item in page["items"]:
        item["house_key"] = item.pop("key")
        for field in ("kind", "title", "review_on"):
            del item[field]
    if (cursor := page["next"]) is not None:
        page["next"] = {"report_id": cursor["report_id"], "house_key": cursor["key"]}
    return JSONResponse(page, headers=PRIVATE_HEADERS)


class ChartObservationCursor(BaseModel):
    """Отмечает последнюю строку общей выдачи с её настоящим видом записи."""

    report_id: int = Field(gt=0, le=2_147_483_647)
    kind: Literal["house", "aspect"]
    key: str = Field(pattern=r"^(?:[a-f0-9]{16}|[a-f0-9]{24})$")

    @model_validator(mode="after")
    def validate_key(self):
        """Проверяет длину ключа для выбранного вида записи."""
        if len(self.key) != (24 if self.kind == "house" else 16):
            raise ValueError("Ключ записи не соответствует виду карты.")
        return self


class ChartObservationFilter(ObservationSearchFields):
    """Принимает фильтр по домам, аспектам и состоянию заметки."""

    kind: Literal["all", "house", "aspect"] = "all"


class ChartObservationSearch(ChartObservationFilter):
    """Добавляет позицию для продолжения списка совпадений."""

    after: ChartObservationCursor | None = None


@router.post("/{bot_id:int}/chart-observations")
async def miniapp_chart_observations(
    form: ChartObservationSearch, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Ищет записи по доступным отчётам проверенного пользователя."""
    if user is None or user.is_anonymized:
        return JSONResponse({"items": [], "next": None}, headers=PRIVATE_HEADERS)
    after = (form.after.report_id, form.after.kind, form.after.key) if form.after else None
    page = await search_chart_notes(
        session, bot_id=bot.id, user_id=user.id, query=form.query, state=form.state, kind=form.kind, after=after,
    )
    return JSONResponse(page, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/chart-observations/export.txt")
async def miniapp_export_chart_observations(
    form: ChartObservationFilter, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Скачивает все подходящие наблюдения, включая записи за пределами видимой страницы."""
    if user is not None and not user.is_anonymized:
        archive = await chart_notes_attachment(session, bot, user.id, query=form.query, state=form.state, kind=form.kind)
        if archive is not None:
            return archive
    raise HTTPException(404, NO_CHART_NOTES, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/reports/{report_id:int}/reading")
async def miniapp_report_reading(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Отдаёт покупателю главы уже сохранённого отчёта без повторной генерации."""
    report, order = await _owned_report_reading(session, bot, user, report_id)
    profile_id = order.birth_profile_id
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    months = report_months(report, include_details=False) if order.amount > 0 and order.status in {"completed", "pdf_failed"} else []
    if (months and order.status == "pdf_failed"
            and await paid_report_for_month_journal(session, bot.id, report.user_id, report.id) is None):
        months = []
    month_journal = None
    if months:
        periods = [month["period"] for month in months]
        custom_dates = await custom_month_review_dates(session, report.id)
        month_journal = {
            "paired": months[0]["paired"], "periods": periods,
            "review_dates": {period: (custom_dates.get(period) or report_month_end(period)).isoformat()
                             for period in periods},
        }
    chapters, version = _report_reading_chapters(report, snapshot)
    chapter_keys = [chapter["key"] for chapter in chapters]
    position = await session.get(ReportReadingPosition, report.id)
    charts = _report_reading_charts(snapshot, include_time_comparison=order.amount > 0)
    house_keys = _reading_house_keys(charts)
    house_notes = await read_house_notes(session, report.id, house_keys)
    aspect_notes = await read_aspect_notes(session, report.id, aspect_practice_keys(charts))
    calculation = report_calculation_facts(snapshot)
    has_saved_chart = bool(snapshot.get("source") and snapshot.get("natal"))
    if not has_saved_chart:
        calculation.insert(0, ("Источник положений", "В сохранённом отчёте нет данных об астрономическом расчёте."))
    return JSONResponse({
        "report": {"id": report.id, "title": report.title, "profile_id": profile_id},
        "version": version, "chapters": chapters,
        "resume_chapter": position.chapter_key if position and position.chapter_key in chapter_keys else None,
        "bookmarks": await _reading_bookmarks(session, report.id, chapter_keys + house_keys),
        "house_notes": house_notes,
        "house_reminders": await house_reminder_views(session, report, order, house_notes),
        "aspect_notes": aspect_notes,
        "aspect_reminders": await aspect_reminders.views(session, report, order, aspect_notes),
        "calculation": calculation,
        "calculation_sky": report_sky_comparison(snapshot),
        "birth_sky": report_birth_sky(snapshot),
        "solar_return_sky": report_solar_sky(snapshot),
        "charts": charts,
        "relationship_wheel": relationship_wheel(snapshot),
        "has_positions_csv": bool(charts and order.amount > 0),
        "has_live_transits": bool(
            settings.astro_ephemeris_enabled and profile_id and has_saved_chart and snapshot.get("mode") == EPHEMERIS_MODE
        ),
        "month_journal": month_journal,
        "has_month_plan": bool(profile_id and snapshot.get("numerology")
                               and not (order.partner_profile_id or snapshot.get("pair_numerology"))),
        "has_pdf": report.status == "ready" and existing_report_pdf(report.pdf_file_path) is not None,
        "has_practice": has_report_practice(report),
        "first_step_feedback": await first_step_feedback(session, report, order),
        "has_solar_months": bool(get_solar_months(report)) and report.status == "ready",
    }, headers=PRIVATE_HEADERS)


class FirstStepFeedbackForm(BaseModel):
    """Передаёт выбранный ответ или пустое значение для его удаления."""

    answer: FirstStepAnswer | None


@router.put("/{bot_id:int}/reports/{report_id:int}/reading-first-step")
async def miniapp_save_first_step_feedback(
    report_id: int, form: FirstStepFeedbackForm,
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Принимает ответ только от владельца действующего готового отчёта."""
    report, order = await _owned_report_reading(session, bot, user, report_id, for_update=True)
    if not first_step_available(report, order):
        raise HTTPException(404, "Вопрос для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    await save_first_step_feedback(session, report.id, form.answer)
    await session.flush()
    feedback = await first_step_feedback(session, report, order)
    await session.commit()
    return JSONResponse(feedback, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/reports/{report_id:int}/positions.csv")
async def miniapp_report_positions(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Скачивает сохранённые положения из действующей покупки в Mini App."""
    report, order = await _owned_report_reading(session, bot, user, report_id)
    if order.amount <= 0:
        raise HTTPException(404, "Отчёт недоступен.", headers=PRIVATE_HEADERS)
    return report_positions_attachment(report.chart_data, report.id, PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/reading-aspect-notes/{aspect_key}")
async def miniapp_reading_aspect_note(
    report_id: int, payload: AspectNoteInput, aspect_key: str = PathParam(pattern=f"^{ASPECT_KEY_PATTERN}$"),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет результат выбранного аспекта для владельца действующей покупки."""
    report, order = await _owned_report_reading(session, bot, user, report_id, for_update=True)
    target = next((
        (chart, aspect) for chart in chart_review(report.chart_data, include_wheel=False, include_aspects=True)
        for aspect in chart["aspects"] if aspect["key"] == aspect_key and aspect["practice"]
    ), None)
    if target is None:
        raise HTTPException(404, "Практика для этого аспекта недоступна.", headers=PRIVATE_HEADERS)
    try:
        applied, entry = await save_aspect_note(session, report.id, aspect_key, payload)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    reminders = await aspect_reminders.views(session, report, order, {aspect_key: entry} if entry else {})
    reminder = reminders.get(aspect_key)
    if not applied:
        return JSONResponse({"message": ASPECT_NOTE_CONFLICT, "aspect_note": entry, "aspect_reminder": reminder},
                            status_code=409, headers=PRIVATE_HEADERS)
    review = None
    if entry and entry["review_on"] and not entry["follow_up"] and order.amount > 0 and order.web_payment_method is None:
        review = aspect_review_summary(report, order, *target, entry["review_on"])
    await session.commit()
    return JSONResponse({"aspect_note": entry, "aspect_review": review, "aspect_reminder": reminder}, headers=PRIVATE_HEADERS)


class ReviewReminderInput(BaseModel):
    """Выражает согласие только на указанную дату сверки."""

    review_on: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    enabled: StrictBool


@router.put("/{bot_id:int}/reports/{report_id:int}/reading-aspect-notes/{aspect_key}/reminder")
async def miniapp_aspect_review_reminder(
    report_id: int, payload: ReviewReminderInput, aspect_key: str = PathParam(pattern=f"^{ASPECT_KEY_PATTERN}$"),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Включает или отменяет одно напоминание о конкретной практике владельца."""
    report, order = await _owned_report_reading(session, bot, user, report_id, for_update=True)
    if not aspect_reminders.valid_key(report, aspect_key):
        raise HTTPException(404, "Практика для этого аспекта недоступна.", headers=PRIVATE_HEADERS)
    try:
        day = date.fromisoformat(payload.review_on)
    except ValueError as exc:
        raise HTTPException(422, "Укажи дату повторной проверки.", headers=PRIVATE_HEADERS) from exc
    try:
        reminder = await aspect_reminders.set(session, report, order, aspect_key, day, payload.enabled)
    except ValueError as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse({"aspect_reminder": reminder}, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/reading-open")
async def miniapp_record_reading_open(
    report_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Отмечает открытие только в читалке владельца оплаченного отчёта."""
    report, order = await _owned_report_reading(session, bot, user, report_id, for_update=True)
    if order.amount <= 0:
        raise HTTPException(404, "Текст этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    activity = await session.get(ReportReadingActivity, report.id)
    now = datetime.now(UTC)
    if activity is None:
        session.add(ReportReadingActivity(report_id=report.id, first_opened_at=now))
    elif activity.week_return_at is None:
        first = activity.first_opened_at
        elapsed = now - (first if first.tzinfo else first.replace(tzinfo=UTC))
        if timedelta(days=1) <= elapsed <= PRACTICE_RETURN_WINDOW:
            activity.week_return_at = now
    await session.commit()
    return Response(status_code=204, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/reading-position/{chapter_key}")
async def miniapp_save_reading_position(
    report_id: int, chapter_key: str = PathParam(pattern=r"^[a-f0-9]{24}$"),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Запоминает главу, которую владелец открыл в читалке."""
    report, _ = await _owned_report_reading(session, bot, user, report_id, for_update=True)
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    chapters, _ = _report_reading_chapters(report, snapshot)
    if not any(chapter["key"] == chapter_key for chapter in chapters):
        raise HTTPException(409, "Эта глава изменилась. Открой отчёт заново.", headers=PRIVATE_HEADERS)
    saved = await session.get(ReportReadingPosition, report.id)
    if saved is None:
        session.add(ReportReadingPosition(report_id=report.id, chapter_key=chapter_key, opened_at=datetime.now(UTC)))
    elif saved.chapter_key != chapter_key:
        saved.chapter_key = chapter_key
        saved.opened_at = datetime.now(UTC)
    await session.commit()
    return Response(status_code=204, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/reading-bookmarks/{chapter_key}")
async def miniapp_reading_bookmark(
    report_id: int, bookmark: Annotated[StrictBool, Body(embed=True)],
    chapter_key: str = PathParam(pattern=r"^[a-f0-9]{24}$"),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет или удаляет выбранную закладку владельца."""
    report, _ = await _owned_report_reading(session, bot, user, report_id, for_update=True)
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    chapters, _ = _report_reading_chapters(report, snapshot)
    available = [chapter["key"] for chapter in chapters] + _reading_house_keys(_report_reading_charts(snapshot))
    if chapter_key not in available:
        raise HTTPException(409, "Это место в отчёте изменилось. Открой отчёт заново.", headers=PRIVATE_HEADERS)
    saved = await session.get(ReportReadingBookmark, (report.id, chapter_key))
    if bookmark and saved is None:
        session.add(ReportReadingBookmark(report_id=report.id, chapter_key=chapter_key))
    elif not bookmark and saved is not None:
        await session.delete(saved)
    await session.flush()
    bookmarks = await _reading_bookmarks(session, report.id, available)
    await session.commit()
    return JSONResponse({"bookmarks": bookmarks}, headers=PRIVATE_HEADERS)


class HouseNoteInput(BaseModel):
    """Запись наблюдения по дому карты и версия сохранённого текста."""

    initial: str = Field(max_length=HOUSE_NOTE_LIMIT)
    follow_up: str = Field(max_length=HOUSE_NOTE_LIMIT)
    revision: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    review_on: date | None = None

    @field_validator("review_on", mode="before")
    @classmethod
    def validate_review_date(cls, value: object) -> date | None:
        """Принимает календарную дату без времени, смещения и округления."""
        if value is None:
            return None
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError("Укажи дату повторной проверки.")
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError("Укажи дату повторной проверки.")
        return parsed


@router.put("/{bot_id:int}/reports/{report_id:int}/reading-house-notes/{house_key}")
async def miniapp_reading_house_note(
    report_id: int, payload: HouseNoteInput, house_key: str = PathParam(pattern=r"^[a-f0-9]{24}$"),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет наблюдение владельца по конкретному дому и карте."""
    report, order = await _owned_report_reading(session, bot, user, report_id, for_update=True)
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    if house_key not in _reading_house_keys(_report_reading_charts(snapshot)):
        raise HTTPException(404, "Этот дом недоступен в сохранённой карте.", headers=PRIVATE_HEADERS)
    initial, follow_up = payload.initial.strip(), payload.follow_up.strip()
    if "\0" in initial or "\0" in follow_up:
        raise HTTPException(422, "В записи есть непечатаемый символ. Введи текст заново.", headers=PRIVATE_HEADERS)
    applied, entry = await save_house_note(
        session, report.id, house_key, initial, follow_up, payload.revision,
        review_on=payload.review_on, keep_review_on="review_on" not in payload.model_fields_set,
    )
    if not applied:
        return JSONResponse(
            {"message": "Запись уже изменилась в другом окне.", "house_note": entry},
            status_code=409, headers=PRIVATE_HEADERS,
        )
    reminders = await house_reminder_views(session, report, order, {house_key: entry} if entry else {})
    await session.commit()
    return JSONResponse({"house_note": entry, "house_reminder": reminders.get(house_key)}, headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/reports/{report_id:int}/reading-house-notes/{house_key}/reminder")
async def miniapp_house_review_reminder(
    report_id: int, payload: ReviewReminderInput, house_key: str = PathParam(pattern=r"^[a-f0-9]{24}$"),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Включает или отменяет согласие владельца на повторную сверку."""
    report, order = await _owned_report_reading(session, bot, user, report_id, for_update=True)
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    if house_key not in _reading_house_keys(_report_reading_charts(snapshot)):
        raise HTTPException(404, "Этот дом недоступен в сохранённой карте.", headers=PRIVATE_HEADERS)
    try:
        day = date.fromisoformat(payload.review_on)
    except ValueError as exc:
        raise HTTPException(422, "Укажи дату повторной проверки.", headers=PRIVATE_HEADERS) from exc
    try:
        reminder = await set_house_reminder(session, report, order, house_key, day, payload.enabled)
    except ValueError as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse({"house_reminder": reminder}, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/reports/{report_id:int}/reading-house-notes/{house_key}/review.ics")
async def miniapp_house_review_calendar(
    report_id: int, house_key: str = PathParam(pattern=r"^[a-f0-9]{24}$"),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Отдаёт владельцу срок незавершённой сверки и переход к записи."""
    report, _ = await _owned_report_reading(session, bot, user, report_id)
    snapshot = report.chart_data if isinstance(report.chart_data, dict) else {}
    if house_key not in _reading_house_keys(_report_reading_charts(snapshot)):
        raise HTTPException(404, "Этот дом недоступен в сохранённой карте.", headers=PRIVATE_HEADERS)
    note = await session.get(ReportHouseNote, (report.id, house_key))
    if not note or not note.initial or note.follow_up or note.review_on is None:
        raise HTTPException(404, "Нет назначенной даты повторной проверки.", headers=PRIVATE_HEADERS)
    link = telegram_house_review_url(bot, report.id, house_key)
    description = "Сравни первое наблюдение с похожей ситуацией и запиши результат."
    if link:
        description += "\n" + link
    event = CalendarEvent(
        f"house-review:{bot.id}:{report.id}:{house_key}", note.review_on,
        "Astro AI · Повторная сверка", description, link,
    )
    calendar = render_calendar([event], label="House Review", created_at=datetime.now(UTC))
    return private_calendar_attachment(calendar, filename="astro-ai-house-review.ics")
