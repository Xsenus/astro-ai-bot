"""Практические задания и сохранение наблюдений на веб-витрине."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.web_shop_base import (
    PRIVATE_HEADERS,
    _get_order,
    _order_path,
    _paid_report,
    _render,
    _require_form,
    _shop_practice_queue,
    _token,
    shop_bot,
)
from app.database import get_session
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.repositories.payments import PaymentRepository
from app.repositories.reports import ReportRepository
from app.services.reports.finance_calendar import (
    CURRENT_FINANCE_EMPTY,
    current_finance_calendar_response,
    finance_calendar_response,
)
from app.services.reports.finance_measurements import normalize_measurements
from app.services.reports.finance_notes import (
    FINANCE_COMPARE_UNAVAILABLE,
    FINANCE_NOTE_CONFLICT,
    FINANCE_NOTE_LIMIT,
    FINANCE_NOTE_UNAVAILABLE,
    compare_finance_notes,
    editable_finance_event,
    finance_calendar_with_notes,
    finance_note_comparison_topics,
    finance_note_history,
    save_finance_note,
)
from app.services.reports.interactive_practice import (
    CHILD_SUPPORT_OUTCOME_LIMIT,
    MAX_PRACTICE_START,
    MISSING_CHECKIN,
    WEEK_RESULT_LIMIT,
    InteractivePractice,
    PracticeResultChanged,
    PracticeVersionChanged,
    find_practice_repeat,
    issued_practice,
    mark_practice_week,
    practice_calendar_response,
    practice_checkin_calendar,
    practice_repeat_key,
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
    update_practice_repeat,
)
from app.services.reports.practice_exercises import replace_exercise_answers, split_exercise_note
from app.services.reports.practice_links import PRACTICE_REPEAT_KEY_PATTERN, report_practice_link
from app.services.reports.saved_trials import matching_trial_notes

router = APIRouter()


async def _get_web_practice(
    session: AsyncSession, bot: Bot, token: str | None, order_id: int, *, for_update: bool = False,
) -> tuple[Order, Report, InteractivePractice, ReportPracticeProgress | None]:
    """Загружает план оплаченного заказа и при записи блокирует владельца и отчёт."""
    order = await _get_order(session, bot, token, order_id, lock_owner=for_update)
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    report = _paid_report(order, payment, await ReportRepository(session).get_by_order(
        order.id, bot_id=bot.id, for_update=for_update,
    ))
    if report is None:
        raise HTTPException(404, "План пока недоступен.", headers=PRIVATE_HEADERS)
    progress = await session.get(ReportPracticeProgress, report.id)
    plan = await issued_practice(session, report, order, progress)
    if plan is None:
        raise HTTPException(404, "План пока недоступен.", headers=PRIVATE_HEADERS)
    return order, report, plan, progress


async def _web_practice_with_trials(
    session: AsyncSession, report: Report, plan: InteractivePractice, progress: ReportPracticeProgress | None,
    *, open_finance_followup: bool = False,
) -> dict:
    """Добавляет к плану записи из совместимых проб покупателя."""
    practice = await practice_view(session, report, plan, progress, open_finance_followup=open_finance_followup)
    if plan.source == "report":
        records = await matching_trial_notes(
            session, report, plan.steps, child_observations=plan.child_observations,
            finance_worksheet=plan.finance_worksheet, web_transfer=True, include_source=True,
        )
        practice["trial_sources"] = {note["week"]: note["source_trial_id"] for note in records if "source_trial_id" in note}
        notes = [note for note in records if note["text"] or note.get("review_text")]
        for note in notes:
            sheet = note.get("transfer_sheet")
            note["observation_text"] = split_exercise_note(sheet, note["text"])[0] if sheet else note["text"]
            note["field_answers"] = note.get("observation_answers") or note.get("exercise_transfer", {}).get("values")
        practice["trial_notes"] = {note["week"]: note for note in notes}
        practice["trial_finance_week"] = next((note["week"] for note in notes if note.get("measurement_answers")), None)
    return practice


@router.get("/{bot_id:int}/orders/{order_id:int}/practice")
async def shop_practice(
    order_id: int, request: Request, write_week: int | None = Query(None, ge=1, le=4),
    finance_from: date | None = None,
    finance_compare: str | None = Query(None, min_length=1, max_length=64),
    finance_first: date | None = None,
    finance_second: date | None = None,
    repeat_id: str | None = Query(None, pattern=f"^{PRACTICE_REPEAT_KEY_PATTERN}$"),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Открывает план и сохранённые отметки покупателя."""
    token = _token(request)
    order, report, plan, progress = await _get_web_practice(session, bot, token, order_id)
    measurement_open = request.query_params.get("measurements") == "1"
    current_requested = request.query_params.get("finance_current") == "1"
    calendar = await finance_calendar_with_notes(session, report, start_on=finance_from) if current_requested else None
    comparison = None
    comparison_error = None
    if calendar:
        calendar["note_history"] = await finance_note_history(session, report.id)
        if finance_compare:
            try:
                comparison = await compare_finance_notes(
                    session, report.id, finance_compare, first=finance_first, second=finance_second,
                )
            except ValueError as exc:
                comparison_error = str(exc)
            if comparison is None and comparison_error is None:
                comparison_error = FINANCE_COMPARE_UNAVAILABLE
    finance_day = request.query_params.get("finance_day")
    practice = await _web_practice_with_trials(session, report, plan, progress, open_finance_followup=measurement_open)
    return _render(
        request, "practice.html", bot, token, order=order, report=report,
        practice=practice,
        max_start=MAX_PRACTICE_START.isoformat(),
        write_week=write_week,
        finance_day=finance_day if not current_requested else None,
        current_finance=calendar,
        current_finance_day=finance_day if current_requested and finance_from else None,
        current_finance_linked=current_requested and finance_from is not None,
        current_finance_empty=CURRENT_FINANCE_EMPTY,
        finance_note_limit=FINANCE_NOTE_LIMIT,
        finance_compare=finance_compare,
        finance_compare_topics=finance_note_comparison_topics(calendar["note_history"]) if calendar else {},
        finance_compare_result=comparison,
        finance_compare_error=comparison_error,
        measurement_open=measurement_open,
        support_open=request.query_params.get("support") == "1",
        support_outcome_limit=CHILD_SUPPORT_OUTCOME_LIMIT,
        repeat_open=bool(repeat_id) or request.query_params.get("repeat") == "1",
        repeat_linked=bool(repeat_id),
        repeat_link_id=repeat_id,
        repeat_target=find_practice_repeat(practice, repeat_id) if repeat_id else None,
    )


@router.get("/{bot_id:int}/orders/{order_id:int}/reviews")
async def shop_order_reviews(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Открывает сверки одной покупки в браузере её владельца."""
    token = _token(request)
    order = await _get_order(session, bot, token, order_id)
    reviews = await _shop_practice_queue(session, [order], bot_id=bot.id, user_id=order.user_id, order_id=order.id)
    return _render(request, "order_reviews.html", bot, token, order=order, reviews=reviews)


@router.post("/{bot_id:int}/orders/{order_id:int}/practice/finance-current/{day}")
async def shop_save_finance_date_note(
    order_id: int, day: date, request: Request, start_on: date = Form(),
    text: str = Form("", max_length=FINANCE_NOTE_LIMIT),
    revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"), csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Сохраняет итог даты и оставляет черновик покупателя при конфликте."""
    token = _require_form(request, bot, csrf)
    order, report, plan, progress = await _get_web_practice(session, bot, token, order_id, for_update=True)
    if (target := await editable_finance_event(session, report, start_on=start_on, day=day)) is None:
        raise HTTPException(404, FINANCE_NOTE_UNAVAILABLE, headers=PRIVATE_HEADERS)
    calendar, event = target
    try:
        saved, note = await save_finance_note(
            session, report.id, event, start_on=start_on, text=text, revision=revision or None,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc), headers=PRIVATE_HEADERS) from exc
    if not saved:
        event["note"] = note
        calendar["note_history"] = await finance_note_history(session, report.id)
        return _render(
            request, "practice.html", bot, token, order=order, report=report, status=409,
            practice=await practice_view(session, report, plan, progress),
            current_finance=calendar, current_finance_day=day.isoformat(), current_finance_linked=True,
            current_finance_empty=CURRENT_FINANCE_EMPTY, max_start=MAX_PRACTICE_START.isoformat(),
            finance_note_limit=FINANCE_NOTE_LIMIT, finance_note_draft={"day": day.isoformat(), "text": text},
            finance_note_conflict=FINANCE_NOTE_CONFLICT,
            finance_compare_topics=finance_note_comparison_topics(calendar["note_history"]),
        )
    await session.commit()
    query = f"finance_current=1&finance_from={start_on.isoformat()}&finance_day={day.isoformat()}"
    return RedirectResponse(f"{_order_path(order)}/practice?{query}#finance-current-{day}", status_code=303,
                            headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/orders/{order_id:int}/practice-calendar.ics")
async def shop_practice_calendar(
    order_id: int, request: Request, week: int | None = Query(None, ge=1, le=4),
    period: Literal["review", "finance", "finance-current", "repeat", "pair", "support", "finance-followup"] = "review",
    day: date | None = None, plan_key: str | None = Query(None, pattern=r"^[0-9a-f]{64}$"),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Выгружает даты и повторы в календарь покупателя."""
    order, report, plan, progress = await _get_web_practice(session, bot, _token(request), order_id)
    link = report_practice_link(bot, order, report.id)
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


@router.get("/{bot_id:int}/orders/{order_id:int}/practice-results.txt")
async def shop_practice_results(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Скачивает текстовые итоги по сессии покупателя оплаченного отчёта."""
    _, report, plan, progress = await _get_web_practice(session, bot, _token(request), order_id)
    if (results := await practice_results_response(session, report, plan, progress)) is not None:
        return results
    raise HTTPException(404, "Сохрани запись или отметь неделю, чтобы скачать итоги.", headers=PRIVATE_HEADERS)


async def _save_web_practice(
    request: Request, session: AsyncSession, bot: Bot, token: str, order_id: int, plan_key: str,
    *, day: date | None = None, week: int | None = None, completed: bool = False,
):
    """Сохраняет выбранную дату или одну отметку с проверкой версии плана."""
    order, report, plan, existing = await _get_web_practice(session, bot, token, order_id, for_update=True)
    error, status = "", 200
    if day is not None and day > MAX_PRACTICE_START:
        error, status = "Выбери дату начала пораньше.", 422
    else:
        try:
            progress = progress_for_update(
                session, report_id=report.id, plan=plan, submitted_key=plan_key, progress=existing,
            )
        except PracticeVersionChanged as exc:
            error, status = str(exc), 409
        else:
            if day is not None:
                schedule_practice(progress, day)
            elif week is not None:
                mark_practice_week(progress, week, completed)
            await session.commit()
            finished = week is not None and completed and progress.completed_mask.bit_count() == len(plan.steps)
            anchor = "#practice-results" if finished else f"#week-{week}" if week is not None else "#schedule"
            return RedirectResponse(f"{_order_path(order)}/practice{anchor}", status_code=303, headers=PRIVATE_HEADERS)
    return _render(
        request, "practice.html", bot, token, order=order, report=report, status=status, error=error,
        practice=await practice_view(session, report, plan, existing), max_start=MAX_PRACTICE_START.isoformat(),
    )


@router.post("/{bot_id:int}/orders/{order_id:int}/practice")
async def shop_schedule_practice(
    order_id: int, request: Request, day: date = Form(...), plan_key: str = Form(""), csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Записывает дату начала четырёх недель с веб-страницы."""
    token = _require_form(request, bot, csrf)
    return await _save_web_practice(request, session, bot, token, order_id, plan_key, day=day)


@router.post("/{bot_id:int}/orders/{order_id:int}/practice/{week:int}")
async def shop_mark_practice_week(
    order_id: int, request: Request, week: int = PathParam(ge=1, le=4), completed: bool = Form(...),
    plan_key: str = Form(""), csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Отмечает неделю из формы браузера покупателя."""
    token = _require_form(request, bot, csrf)
    return await _save_web_practice(
        request, session, bot, token, order_id, plan_key, week=week, completed=completed,
    )


@router.post("/{bot_id:int}/orders/{order_id:int}/practice/repeat")
async def shop_update_practice_repeat(
    order_id: int, request: Request, action: Literal["schedule", "finish", "cancel"] = Form(...),
    plan_key: str = Form(pattern=r"^[0-9a-f]{64}$"), revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"),
    week: int | None = Form(None, ge=1, le=4), day: date | None = Form(None), result: str = Form(""),
    repeat_link_id: str = Form("", pattern=f"^(?:{PRACTICE_REPEAT_KEY_PATTERN})?$"),
    csrf: str = Form(""), bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Записывает повтор из формы покупателя и сохраняет черновик при конфликте."""
    token = _require_form(request, bot, csrf)
    order, report, plan, progress = await _get_web_practice(session, bot, token, order_id, for_update=True)
    try:
        saved = update_practice_repeat(plan, progress, submitted_key=plan_key, revision=revision or None,
                                       action=action, week=week, day=day, result=result)
    except ValueError as exc:
        practice = await practice_view(session, report, plan, progress)
        return _render(
            request, "practice.html", bot, token, order=order, report=report,
            status=409 if isinstance(exc, (PracticeVersionChanged, PracticeResultChanged)) else 422,
            practice=practice, max_start=MAX_PRACTICE_START.isoformat(),
            repeat_open=True, repeat_error=str(exc), repeat_result_draft=result[:WEEK_RESULT_LIMIT],
            repeat_date_draft=day.isoformat() if day else None, repeat_week_draft=week,
            repeat_linked=bool(repeat_link_id), repeat_link_id=repeat_link_id,
            repeat_target=find_practice_repeat(practice, repeat_link_id) if repeat_link_id else None,
        )
    await session.commit()
    destination = f"repeat_id={practice_repeat_key(saved)}" if repeat_link_id and saved else "repeat=1"
    return RedirectResponse(f"{_order_path(order)}/practice?{destination}#practice-repeat",
                            status_code=303, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/practice/{week:int}/result")
async def shop_save_practice_result(
    order_id: int, request: Request, week: int = PathParam(ge=1, le=4),
    plan_key: str = Form(pattern=r"^[0-9a-f]{64}$"), revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"),
    text: str = Form(""), csrf: str = Form(""), delete: bool = Form(False),
    agreement_answers: list[str] | None = Form(None),
    trial_text_revision: str | None = Form(None, pattern=r"^[0-9a-f]{32}$"),
    trial_fields_revision: str | None = Form(None, pattern=r"^[0-9a-f]{32}$"),
    trial_review_revision: str | None = Form(None, pattern=r"^[0-9a-f]{32}$"),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Принимает результат из формы и сохраняет черновик при конфликте."""
    token = _require_form(request, bot, csrf)
    order, report, plan, progress = await _get_web_practice(session, bot, token, order_id, for_update=True)
    if trial_revision := trial_fields_revision or trial_text_revision or trial_review_revision:
        practice = await _web_practice_with_trials(session, report, plan, progress)
        note = practice.get("trial_notes", {}).get(week, {})
        entry = next((item["entry"] for item in practice["weeks"] if item["number"] == week), None)
        answers = note.get("field_answers") if trial_fields_revision else None
        copied = ""
        if not trial_fields_revision:
            copied = note.get("observation_text" if trial_text_revision else "review_text", "")
        status, error = 200, ""
        notice = "Проверь черновик и сохрани запись."
        if plan.key != plan_key or trial_revision != note.get("source_revision") or not (copied or answers):
            status, error = 409, "Проба или упражнение уже изменились. Открой актуальную запись."
        elif revision != ((entry or {}).get("revision") or ""):
            status, error = 409, "Запись уже изменилась в другом окне. Сверь обе версии."
        else:
            current = text.replace("\r\n", "\n").replace("\r", "\n").strip()
            try:
                if answers:
                    sheet = note["transfer_sheet"]
                    _, existing = split_exercise_note(sheet, current)
                    filled = [existing_value or source_value for existing_value, source_value in zip(existing, answers, strict=True)]
                    merged = replace_exercise_answers(sheet, current, filled)
                elif f"\n\n{copied}\n\n" in f"\n\n{current}\n\n":
                    merged = current
                else:
                    marker = note.get("worksheet_marker") if trial_text_revision and not note.get("transfer_sheet") else None
                    if marker and marker in current.splitlines():
                        raise ValueError("В черновике уже есть этот лист. Можно перенести отдельные фразы вручную.")
                    merged = "\n\n".join(part for part in (current, copied) if part)
                if len(merged) > WEEK_RESULT_LIMIT:
                    raise ValueError("Для переноса мало места. Сократи черновик или скопируй нужный фрагмент.")
                if merged != current:
                    notice = "Добавлено в черновик. Проверь запись и сохрани её."
                elif answers:
                    notice = "Подходящие поля уже заполнены."
                text = merged
            except ValueError as exc:
                status, error = 422, str(exc)
        return _render(
            request, "practice.html", bot, token, order=order, report=report, status=status, practice=practice,
            max_start=MAX_PRACTICE_START.isoformat(),
            entry_draft={
                "week": week, "text": text[:WEEK_RESULT_LIMIT], "error": error, "compare": status == 409 and bool(entry),
                "notice": notice, "previous": plan_key != plan.key,
            },
        )
    try:
        await save_paid_practice_result(
            session, report_id=report.id, plan=plan, progress=progress, submitted_key=plan_key,
            week=week, text="" if delete else text, revision=revision or None, agreement_answers=agreement_answers,
        )
    except ValueError as exc:
        status = 409 if isinstance(exc, (PracticeVersionChanged, PracticeResultChanged)) else 422
        if agreement_answers is not None:
            return _render(
                request, "practice.html", bot, token, order=order, report=report, status=status,
                practice=await _web_practice_with_trials(session, report, plan, progress),
                max_start=MAX_PRACTICE_START.isoformat(),
                agreement_draft={"values": [value[:WEEK_RESULT_LIMIT] for value in agreement_answers[:5]], "error": str(exc)},
            )
        draft = {
            "week": week, "text": text[:WEEK_RESULT_LIMIT], "error": str(exc),
            "previous": plan_key != plan.key, "compare": isinstance(exc, PracticeResultChanged),
        }
        return _render(
            request, "practice.html", bot, token, order=order, report=report, status=status, entry_draft=draft,
            practice=await _web_practice_with_trials(session, report, plan, progress),
            max_start=MAX_PRACTICE_START.isoformat(),
        )
    await session.commit()
    if agreement_answers is not None:
        return RedirectResponse(
            f"{_order_path(order)}/practice?pair=1&saved=agreement#pair-agreement-form",
            status_code=303, headers=PRIVATE_HEADERS,
        )
    anchor = f"result-{week}" if plan_key == plan.key else "archived-results"
    return RedirectResponse(f"{_order_path(order)}/practice#{anchor}", status_code=303, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/practice/{week:int}/measurements")
async def shop_save_finance_measurement(
    order_id: int, request: Request, week: int = PathParam(ge=1, le=4),
    plan_key: str = Form(pattern=r"^[0-9a-f]{64}$"), revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"),
    values: list[str] = Form(...), control: bool = Form(False), csrf: str = Form(""),
    trial_revision: str | None = Form(None, pattern=r"^[0-9a-f]{32}$"),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Обновляет замер с проверкой сессии покупки, CSRF и редакции."""
    token = _require_form(request, bot, csrf)
    order, report, plan, progress = await _get_web_practice(session, bot, token, order_id, for_update=True)
    if trial_revision:
        practice = await _web_practice_with_trials(session, report, plan, progress)
        source = practice.get("trial_notes", {}).get(week, {})
        phase = next((item for item in (practice["finance_measurements"] or {}).get("phases", ())
                      if item["week"] == week), None)
        transferred = source.get("measurement_answers")
        status, error, notice = 200, "", ""
        if (control or not phase or not transferred or plan_key != plan.key
                or trial_revision != source.get("source_revision")):
            status, error = 409, "Проба или рабочий лист уже изменились. Открой актуальный замер."
        elif revision != (phase["revision"] or ""):
            status, error = 409, "Замер уже изменился в другом окне. Сверь свои значения с сохранёнными."
        else:
            sheet = source["transfer_sheet"]
            entry = next((item["entry"] for item in practice["weeks"] if item["number"] == week), None)
            try:
                split_exercise_note(sheet, (entry or {}).get("text", ""))
                if len(values) != len(transferred):
                    raise ValueError("Количество показателей изменилось. Открой рабочий лист заново.")
                current = [value.strip() for value in values]
                merged = [value or old for value, old in zip(current, transferred, strict=True)]
                normalize_measurements(sheet.measurement_focus, merged)
                notice = "Показатели перенесены в черновик. Проверь и сохрани замер." if merged != current else (
                    "Подходящие поля уже заполнены."
                )
                values = merged
            except ValueError as exc:
                status, error = 422, str(exc)
        return _render(
            request, "practice.html", bot, token, order=order, report=report, status=status, practice=practice,
            max_start=MAX_PRACTICE_START.isoformat(),
            measurement_draft={"week": week, "control": control, "values": [value[:25] for value in values[:2]],
                               "error": error, "notice": notice, "compare": status == 409 and bool(phase)},
        )
    try:
        save_finance_measurement(
            session, report_id=report.id, plan=plan, progress=progress, submitted_key=plan_key,
            week=week, values=values, revision=revision or None, control=control,
        )
    except ValueError as exc:
        status = 409 if isinstance(exc, (PracticeVersionChanged, PracticeResultChanged)) else 422
        return _render(request, "practice.html", bot, token, order=order, report=report, status=status,
                       practice=await practice_view(session, report, plan, progress), max_start=MAX_PRACTICE_START.isoformat(),
                       measurement_open=control,
                       measurement_draft={"week": week, "control": control,
                                          "values": [value[:25] for value in values[:2]], "error": str(exc)})
    await session.commit()
    anchor = "finance-control" if control else "finance-worksheet"
    return RedirectResponse(f"{_order_path(order)}/practice?measurements=1#{anchor}", status_code=303,
                            headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/practice/pair-checkin-date")
async def shop_save_pair_checkin_day(
    order_id: int, request: Request, day: date = Form(), csrf: str = Form(""),
    plan_key: str = Form(pattern=r"^[0-9a-f]{64}$"), revision: str = Form(pattern=r"^[0-9a-f]{32}$"),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Меняет дату из формы сверки веб-заказа."""
    token = _require_form(request, bot, csrf)
    order, report, plan, progress = await _get_web_practice(session, bot, token, order_id, for_update=True)
    try:
        await save_pair_checkin_day(
            session, report_id=report.id, plan=plan, progress=progress, submitted_key=plan_key,
            day=day, revision=revision,
        )
    except ValueError as exc:
        status = 409 if isinstance(exc, (PracticeVersionChanged, PracticeResultChanged)) else 422
        return _render(
            request, "practice.html", bot, token, order=order, report=report, status=status,
            practice=await _web_practice_with_trials(session, report, plan, progress),
            max_start=MAX_PRACTICE_START.isoformat(), pair_date_draft={"day": day.isoformat(), "error": str(exc)},
        )
    await session.commit()
    return RedirectResponse(f"{_order_path(order)}/practice?pair=1&saved=pair-date#pair-checkin",
                            status_code=303, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/practice/support-outcome")
async def shop_save_child_support_outcome(
    order_id: int, request: Request, checkin_key: str = Form(pattern=r"^[0-9a-f]{64}$"),
    revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"),
    observed: str = Form("", max_length=CHILD_SUPPORT_OUTCOME_LIMIT),
    decision: str = Form("", max_length=CHILD_SUPPORT_OUTCOME_LIMIT), csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Сохраняет итог и показывает обе записи владельцу при конфликте."""
    token = _require_form(request, bot, csrf)
    order, report, plan, progress = await _get_web_practice(session, bot, token, order_id, for_update=True)
    try:
        save_child_support_outcome(plan, progress, checkin_key=checkin_key, observed=observed,
                                   decision=decision, revision=revision or None)
    except ValueError as exc:
        status = 409 if isinstance(exc, (PracticeVersionChanged, PracticeResultChanged)) else 422
        return _render(
            request, "practice.html", bot, token, order=order, report=report, status=status,
            practice=await practice_view(session, report, plan, progress),
            max_start=MAX_PRACTICE_START.isoformat(), support_open=True, support_outcome_limit=CHILD_SUPPORT_OUTCOME_LIMIT,
            support_draft={"key": checkin_key, "observed": observed, "decision": decision, "error": str(exc)},
        )
    await session.commit()
    return RedirectResponse(f"{_order_path(order)}/practice?support=1#child-support-outcome", status_code=303,
                            headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/practice/{week:int}/finance-followup")
async def shop_save_finance_followup(
    order_id: int, request: Request, week: int = PathParam(ge=1, le=4),
    plan_key: str = Form(pattern=r"^[0-9a-f]{64}$"), revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"),
    values: list[str] = Form(...), csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Сохраняет сверку и оставляет поля в форме при конфликте или ошибке."""
    token = _require_form(request, bot, csrf)
    order, report, plan, progress = await _get_web_practice(session, bot, token, order_id, for_update=True)
    try:
        save_finance_followup(
            session, report_id=report.id, plan=plan, progress=progress, submitted_key=plan_key,
            week=week, values=values, revision=revision or None,
        )
    except ValueError as exc:
        status = 409 if isinstance(exc, (PracticeVersionChanged, PracticeResultChanged)) else 422
        return _render(
            request, "practice.html", bot, token, order=order, report=report, status=status,
            practice=await practice_view(session, report, plan, progress, open_finance_followup=True),
            max_start=MAX_PRACTICE_START.isoformat(), measurement_open=True,
            followup_draft={"values": values[:4], "error": str(exc)},
        )
    await session.commit()
    return RedirectResponse(f"{_order_path(order)}/practice?measurements=1#finance-followup", status_code=303,
                            headers=PRIVATE_HEADERS)
