"""Бесплатные отчёты, сохранённые пробы и напоминания."""

import asyncio
from datetime import UTC, date, datetime
from secrets import token_hex

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.miniapp_base import (
    PRIVATE_HEADERS,
    current_user,
    get_miniapp_bot,
    owned_miniapp_profile,
)
from app.api.routes.miniapp_forms import (
    MiniWeekNoteForm,
    MiniWeekReminderForm,
    MiniWeekStartForm,
    ReportTrialForm,
    SaveTrialForm,
    SolarPreviewForm,
    TrialNoteForm,
    TrialReminderForm,
    TrialReviewForm,
    TrialSnapshotForm,
)
from app.api.trial_worksheet import trial_pdf_response
from app.config import settings
from app.database import get_session
from app.models.bot import Bot
from app.models.saved_report_trial import SavedReportTrial
from app.models.user import User
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.services.astro.locations import PlaceSelectionError
from app.services.astro.solar_options import SolarSelection, compare_solar_locations
from app.services.reports.calendar_export import (
    NO_TRIAL_REVIEWS,
    TRIAL_REVIEW_FILENAME,
    TRIAL_REVIEWS_FILENAME,
    private_calendar_attachment,
    render_calendar,
    trial_review_calendar_event,
    trial_reviews_ical,
)
from app.services.reports.catalog import PAIR_PRODUCT
from app.services.reports.chart_figure import chart_review, has_natal_chart
from app.services.reports.finance_trial import saved_finance_exercise
from app.services.reports.interactive_practice import PracticeResultChanged, PracticeVersionChanged
from app.services.reports.mini_practice import (
    MiniPractice,
    load_mini_practice,
    mini_attempt_history,
    mini_practice_calendar,
    repeat_mini_practice,
    save_mini_practice,
    set_mini_practice_reminder,
    start_mini_practice,
)
from app.services.reports.saved_trials import (
    INVALID_TRIAL,
    SAVED_TRIAL_PAGE_SIZE,
    issue_trial_save_token,
    normalized_trial_note,
    pending_trial_reviews,
    persist_trial_snapshot,
    saved_trial_payload,
    update_saved_trial_review,
    verify_trial_save_token,
)
from app.services.reports.trial import TRIAL_STEPS, build_report_trial
from app.services.reports.trial_reminders import (
    cancel_trial_reminder,
    set_trial_reminder,
    trial_reminder_view,
)

router = APIRouter()


@router.post("/{bot_id:int}/solar-preview")
async def miniapp_solar_preview(
    form: SolarPreviewForm, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сравнивает два варианта соляра для принадлежащей пользователю анкеты до оплаты."""
    if not settings.astro_ephemeris_enabled:
        raise HTTPException(404, "Предпросмотр соляра недоступен.", headers=PRIVATE_HEADERS)
    profile = await owned_miniapp_profile(session, profile_id=form.birth_profile_id, bot=bot, user=user)
    try:
        preview = await asyncio.to_thread(compare_solar_locations, profile, SolarSelection(form.year, form.city, form.geonames_id))
    except PlaceSelectionError as exc:
        return JSONResponse({"message": str(exc), "places": [
            {"id": place.geonames_id, "label": place.label} for place in exc.choices
        ]}, status_code=409 if exc.choices else 422, headers=PRIVATE_HEADERS)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    return JSONResponse(preview, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/report-trial/{product_id:int}")
async def miniapp_report_trial(
    form: ReportTrialForm, product_id: int = PathParam(gt=0, le=2_147_483_647),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Считает одно упражнение для выбранных анкет до выставления счёта."""
    product = await ProductRepository(session).get(product_id) if settings.astro_ephemeris_enabled else None
    if not product or not product.is_active or product.bot_id not in (None, bot.id) or product.code not in TRIAL_STEPS:
        raise HTTPException(404, "Персональная проба недоступна.", headers=PRIVATE_HEADERS)
    profile = await owned_miniapp_profile(session, profile_id=form.birth_profile_id, bot=bot, user=user)
    partner = None
    if form.partner_profile_id is not None:
        if product.code != PAIR_PRODUCT or form.partner_profile_id == profile.id:
            raise HTTPException(422, "Для совместной пробы в отчёте «Отношения» выбери две разные анкеты.", headers=PRIVATE_HEADERS)
        partner = await owned_miniapp_profile(session, profile_id=form.partner_profile_id, bot=bot, user=user)
    try:
        trial = await asyncio.to_thread(
            build_report_trial, product.code, profile, partner=partner, finance_focus=form.finance_focus,
            child_focus=form.child_focus, solar_selection=form.solar_selection(),
        )
    except PlaceSelectionError as exc:
        return JSONResponse({"message": str(exc), "places": [
            {"id": place.geonames_id, "label": place.label} for place in exc.choices
        ]}, status_code=409 if exc.choices else 422, headers=PRIVATE_HEADERS)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    data = jsonable_encoder(trial)
    selection = form.model_dump(exclude_none=True)
    if trial.solar_year:
        selection["year"] = trial.solar_year
    data["save_token"] = issue_trial_save_token(user, product_id=product.id, title=product.title, selection=selection, trial=data)
    return JSONResponse(data, headers=PRIVATE_HEADERS)


async def saved_trial_owner(session: AsyncSession, user: User | None, *, write: bool = False) -> User:
    """Проверяет владельца и сериализует запись относительно анонимизации."""
    if write and user is not None:
        user = await session.get(User, user.id, with_for_update=True, populate_existing=True)
    if not user or user.is_anonymized:
        raise HTTPException(404, INVALID_TRIAL, headers=PRIVATE_HEADERS)
    return user


def saved_trial_query(user: User):
    """Ограничивает любые операции с журналом текущим владельцем."""
    return select(SavedReportTrial).where(SavedReportTrial.user_id == user.id)


async def owned_saved_trial(
    session: AsyncSession, user: User | None, trial_id: int, *, write: bool = False,
) -> SavedReportTrial:
    """Находит только запись владельца из текущего подписанного запроса."""
    owner = await saved_trial_owner(session, user, write=write)
    record = await session.scalar(saved_trial_query(owner).where(SavedReportTrial.id == trial_id))
    if record is None:
        raise HTTPException(404, INVALID_TRIAL, headers=PRIVATE_HEADERS)
    return record


async def private_trial_detail(
    session: AsyncSession, record: SavedReportTrial, owner: User | None, *, status_code: int = 200,
) -> JSONResponse:
    """Добавляет состояние напоминания только в приватный ответ об открытой пробе."""
    body = saved_trial_payload(record, detail=True)
    if settings.astro_ephemeris_enabled and (exercise := saved_finance_exercise(record)):
        body["finance_continuation_title"] = exercise["step"]["title"]
    body["review_reminder"] = await trial_reminder_view(session, record, owner)
    return JSONResponse(body, headers=PRIVATE_HEADERS, status_code=status_code)


@router.post("/{bot_id:int}/report-trial/worksheet.pdf")
async def miniapp_trial_worksheet(
    form: TrialSnapshotForm, request: Request, user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Скачивает лист из подписанной пробы без сохранения заметки или создания заказа."""
    owner = await saved_trial_owner(session, user)
    try:
        snapshot = verify_trial_save_token(form.token, owner)["snapshot"]
    except ValueError as exc:
        raise HTTPException(404, INVALID_TRIAL, headers=PRIVATE_HEADERS) from exc
    return await trial_pdf_response(request, session, snapshot, private_headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/saved-trials")
async def miniapp_saved_trials(
    before: int | None = Query(default=None, gt=0, le=2_147_483_647),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Возвращает страницу приватного журнала бесплатных проб."""
    owner = await saved_trial_owner(session, user)
    query = saved_trial_query(owner)
    reviews = []
    if before is None:
        pending = await session.scalars(query.where(
            SavedReportTrial.review_on.is_not(None), SavedReportTrial.review_text.is_(None),
        ).order_by(SavedReportTrial.review_on, SavedReportTrial.id.desc()).limit(6))
        reviews = [saved_trial_payload(record) for record in pending]
    if before is not None:
        query = query.where(SavedReportTrial.id < before)
    rows = (await session.scalars(query.order_by(SavedReportTrial.id.desc()).limit(SAVED_TRIAL_PAGE_SIZE + 1))).all()
    records = rows[:SAVED_TRIAL_PAGE_SIZE]
    return JSONResponse({
        "items": [saved_trial_payload(record) for record in records],
        "reviews": reviews,
        "next_before": records[-1].id if len(rows) > SAVED_TRIAL_PAGE_SIZE else None,
    }, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/saved-trials")
async def miniapp_save_trial(
    form: SaveTrialForm, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет именно показанное упражнение, не затрагивая оплату."""
    owner = await saved_trial_owner(session, user, write=True)
    try:
        data = verify_trial_save_token(form.token, owner)
    except ValueError as exc:
        raise HTTPException(404, str(exc), headers=PRIVATE_HEADERS) from exc
    selection = data["snapshot"]["selection"]
    profile_id, partner_id = selection["birth_profile_id"], selection.get("partner_profile_id")
    await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=owner)
    if partner_id is not None:
        await owned_miniapp_profile(session, profile_id=partner_id, bot=bot, user=owner)
    try:
        note = normalized_trial_note(data["snapshot"]["trial"], form.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    product = await ProductRepository(session).get(data["product_id"])
    record, created = await persist_trial_snapshot(
        session, user=owner, data=data, note=note,
        product_id=product.id if product and product.bot_id in (None, bot.id) else None,
    )
    if not created:
        if record.text != note:
            return JSONResponse({"message": "Эта проба уже сохранена.", "saved_trial_id": record.id},
                                status_code=409, headers=PRIVATE_HEADERS)
        return await private_trial_detail(session, record, owner)
    response = await private_trial_detail(session, record, owner, status_code=201)
    await session.commit()
    return response


@router.get("/{bot_id:int}/saved-trials/{trial_id:int}")
async def miniapp_saved_trial(
    trial_id: int = PathParam(gt=0, le=2_147_483_647),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Открывает сохранённое упражнение и заметку владельца."""
    record = await owned_saved_trial(session, user, trial_id)
    return await private_trial_detail(session, record, user)


@router.get("/{bot_id:int}/saved-trials/{trial_id:int}/worksheet.pdf")
async def miniapp_saved_trial_worksheet(
    request: Request, trial_id: int = PathParam(gt=0, le=2_147_483_647),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
) -> Response:
    """Печатает показанное ранее упражнение из журнала владельца."""
    record = await owned_saved_trial(session, user, trial_id)
    return await trial_pdf_response(request, session, record.snapshot, private_headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/saved-trials/{trial_id:int}")
async def miniapp_update_saved_trial(
    form: TrialNoteForm, trial_id: int = PathParam(gt=0, le=2_147_483_647),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Меняет заметку с проверкой параллельного редактирования."""
    record = await owned_saved_trial(session, user, trial_id, write=True)
    try:
        note = normalized_trial_note(record.snapshot["trial"], form.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    if note != record.text:
        if form.revision != record.revision:
            raise HTTPException(409, "Заметка уже изменилась в другом окне.", headers=PRIVATE_HEADERS)
        record.text, record.revision = note, token_hex(16)
        await session.commit()
    return await private_trial_detail(session, record, user)


@router.put("/{bot_id:int}/saved-trials/{trial_id:int}/review")
async def miniapp_update_trial_review(
    form: TrialReviewForm, trial_id: int = PathParam(gt=0, le=2_147_483_647),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Обновляет сверку владельца отдельно от его ответов на рабочем листе."""
    record = await owned_saved_trial(session, user, trial_id, write=True)
    try:
        review_on = date.fromisoformat(form.review_on) if form.review_on is not None else None
    except ValueError as exc:
        raise HTTPException(422, "Укажи действительную дату сверки.", headers=PRIVATE_HEADERS) from exc
    review_text = form.text.strip() or None
    if review_text and "\0" in review_text:
        raise HTTPException(422, "В записи есть непечатаемый символ. Введи текст заново.", headers=PRIVATE_HEADERS)
    if form.revision != record.revision:
        raise HTTPException(409, "Запись уже изменилась в другом окне.", headers=PRIVATE_HEADERS)
    if (review_on, review_text) != (record.review_on, record.review_text):
        if review_on != record.review_on or review_text:
            await cancel_trial_reminder(session, record)
        update_saved_trial_review(record, review_on, review_text)
        record.revision = token_hex(16)
        await session.commit()
    return await private_trial_detail(session, record, user)


@router.put("/{bot_id:int}/saved-trials/{trial_id:int}/reminder")
async def miniapp_trial_reminder(
    form: TrialReminderForm, trial_id: int = PathParam(gt=0, le=2_147_483_647),
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Меняет согласие на Telegram-напоминание для открытой версии сверки."""
    record = await owned_saved_trial(session, user, trial_id, write=True)
    try:
        day = date.fromisoformat(form.review_on)
    except ValueError as exc:
        raise HTTPException(422, "Укажи действительную дату сверки.", headers=PRIVATE_HEADERS) from exc
    if form.revision != record.revision:
        raise HTTPException(409, "Запись уже изменилась в другом окне.", headers=PRIVATE_HEADERS)
    try:
        reminder = await set_trial_reminder(session, record, user, day, form.enabled)
    except ValueError as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse({"review_reminder": reminder}, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/saved-trials/{trial_id:int}/review.ics")
async def miniapp_trial_review_calendar(
    trial_id: int = PathParam(gt=0, le=2_147_483_647),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Выдаёт событие незавершённой сверки со ссылкой в личный Telegram."""
    record = await owned_saved_trial(session, user, trial_id)
    if record.review_on is None or record.review_text:
        raise HTTPException(404, "Нет назначенной даты незавершённой сверки.", headers=PRIVATE_HEADERS)
    event = trial_review_calendar_event(
        bot, record.id, record.review_on, sequence=record.review_calendar_sequence,
        updated_at=record.review_calendar_updated_at or record.created_at,
    )
    calendar = render_calendar([event], label="Trial Review", created_at=datetime.now(UTC))
    return private_calendar_attachment(calendar, filename=TRIAL_REVIEW_FILENAME)


@router.get("/{bot_id:int}/calendar/trial-reviews.ics")
async def miniapp_trial_reviews_calendar(
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Выдаёт один приватный календарь открытых сверок проб."""
    owner = await saved_trial_owner(session, user)
    reviews = await pending_trial_reviews(session, bot_id=bot.id, user_id=owner.id, calendar_details=True)
    content = trial_reviews_ical(bot, reviews, created_at=datetime.now(UTC))
    if content is None:
        raise HTTPException(404, NO_TRIAL_REVIEWS, headers=PRIVATE_HEADERS)
    return private_calendar_attachment(content, filename=TRIAL_REVIEWS_FILENAME)


@router.delete("/{bot_id:int}/saved-trials/{trial_id:int}")
async def miniapp_delete_saved_trial(
    trial_id: int = PathParam(gt=0, le=2_147_483_647), revision: str = Query(pattern=r"^[0-9a-f]{32}$"),
    user: User | None = Depends(current_user), session: AsyncSession = Depends(get_session),
):
    """Удаляет только открытую версию пробы и личную запись вместе с ней."""
    record = await owned_saved_trial(session, user, trial_id, write=True)
    if revision != record.revision:
        raise HTTPException(409, "Заметка уже изменилась в другом окне.", headers=PRIVATE_HEADERS)
    await session.delete(record)
    await session.commit()
    return Response(status_code=204, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/mini-report/{profile_id:int}")
async def miniapp_saved_mini_report(
    profile_id: int, bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Возвращает готовый мини-разбор без повторной генерации и создания заказа."""
    profile = await owned_miniapp_profile(session, profile_id=profile_id, bot=bot, user=user)
    report = await ReportRepository(session).latest_mini_report(
        bot_id=bot.id, user_id=profile.user_id, profile_id=profile.id,
    )
    if not report or not report.content_text:
        raise HTTPException(404, "У этой анкеты пока нет сохранённого мини-разбора.", headers=PRIVATE_HEADERS)
    return JSONResponse(
        {"mini_report": report.content_text, "mini_report_id": report.id, "has_mini_chart": has_natal_chart(report.chart_data)},
        headers=PRIVATE_HEADERS,
    )


@router.get("/{bot_id:int}/mini-chart/{report_id:int}")
async def miniapp_mini_chart(
    report_id: int = PathParam(gt=0, le=2_147_483_647),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Отдаёт отфильтрованную карту из готового мини-разбора его владельцу."""
    row = await ReportRepository(session).mini_report_chart(
        bot_id=bot.id, user_id=user.id, report_id=report_id,
    ) if user and not user.is_anonymized else None
    if row:
        snapshot, name = row
        if has_natal_chart(snapshot):
            charts = chart_review({key: snapshot[key] for key in ("source", "mode", "natal") if key in snapshot})
            if charts:
                return JSONResponse({"profile_name": name, "charts": charts}, headers=PRIVATE_HEADERS)
    raise HTTPException(404, "Для этого мини-разбора карта недоступна.", headers=PRIVATE_HEADERS)


async def owned_mini_practice(
    session: AsyncSession, *, report_id: int, bot: Bot, user: User | None, for_update: bool = False,
) -> MiniPractice:
    """Проверяет владельца перед чтением, скачиванием и записью недельной пробы."""
    practice = await load_mini_practice(session, bot_id=bot.id, user=user, report_id=report_id, for_update=for_update)
    if practice is None:
        raise HTTPException(404, "Недельная проба недоступна.", headers=PRIVATE_HEADERS)
    return practice


@router.get("/{bot_id:int}/mini-practice/{report_id:int}")
async def miniapp_mini_practice(
    report_id: int = PathParam(gt=0, le=2_147_483_647),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Открывает упражнение и сохранённые ответы только их владельцу."""
    practice = await owned_mini_practice(session, report_id=report_id, bot=bot, user=user)
    return JSONResponse(practice.payload(), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/mini-practice/{report_id:int}/start")
async def miniapp_start_mini_practice(
    form: MiniWeekStartForm, report_id: int = PathParam(gt=0, le=2_147_483_647),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Начинает неделю один раз по местной дате анкеты."""
    practice = await owned_mini_practice(session, report_id=report_id, bot=bot, user=user, for_update=True)
    try:
        start_mini_practice(session, practice, form.plan_key)
    except PracticeVersionChanged as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(practice.payload(), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/mini-practice/{report_id:int}/note")
async def miniapp_save_mini_practice(
    form: MiniWeekNoteForm, report_id: int = PathParam(gt=0, le=2_147_483_647),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет черновик или итог с проверкой версии записи."""
    practice = await owned_mini_practice(session, report_id=report_id, bot=bot, user=user, for_update=True)
    try:
        save_mini_practice(session, practice, form.plan_key, form.answers, form.revision, start_minutes=form.start_minutes)
    except (PracticeVersionChanged, PracticeResultChanged) as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(practice.payload(), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/mini-practice/{report_id:int}/repeat")
async def miniapp_repeat_mini_practice(
    form: MiniWeekStartForm, report_id: int = PathParam(gt=0, le=2_147_483_647),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Сохраняет ответы прежней попытки перед началом новой."""
    practice = await owned_mini_practice(session, report_id=report_id, bot=bot, user=user, for_update=True)
    try:
        repeat_mini_practice(session, practice, form.plan_key)
    except PracticeVersionChanged as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(practice.payload(), headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/mini-practice/{report_id:int}/history")
async def miniapp_mini_practice_history(
    report_id: int = PathParam(gt=0, le=2_147_483_647), page: int = Query(default=0, ge=0, le=999_999),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Показывает владельцу даты и ответы из завершённых попыток."""
    practice = await owned_mini_practice(session, report_id=report_id, bot=bot, user=user)
    return JSONResponse(mini_attempt_history(practice, page), headers=PRIVATE_HEADERS)


@router.put("/{bot_id:int}/mini-practice/{report_id:int}/reminders")
async def miniapp_mini_practice_reminder(
    form: MiniWeekReminderForm, report_id: int = PathParam(gt=0, le=2_147_483_647),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Меняет только согласие владельца на одно напоминание."""
    practice = await owned_mini_practice(session, report_id=report_id, bot=bot, user=user, for_update=True)
    try:
        set_mini_practice_reminder(practice, enabled=form.enabled, key=form.plan_key)
    except PracticeVersionChanged as exc:
        raise HTTPException(409, str(exc), headers=PRIVATE_HEADERS) from exc
    await session.commit()
    return JSONResponse(practice.reminder(), headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/mini-practice/{report_id:int}/calendar.ics")
async def miniapp_mini_practice_calendar(
    report_id: int = PathParam(gt=0, le=2_147_483_647), starts_on: date | None = Query(default=None),
    bot: Bot = Depends(get_miniapp_bot), user: User | None = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Отдаёт владельцу одну дату сверки в формате календаря."""
    practice = await owned_mini_practice(session, report_id=report_id, bot=bot, user=user)
    if starts_on and (not practice.progress or practice.progress.starts_on != starts_on):
        raise HTTPException(409, "Открой текущую пробу, чтобы скачать её дату сверки.", headers=PRIVATE_HEADERS)
    if response := mini_practice_calendar(practice, bot.telegram_username):
        return response
    raise HTTPException(404, "Сначала начни пробную неделю.", headers=PRIVATE_HEADERS)
