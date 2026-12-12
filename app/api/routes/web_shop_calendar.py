"""Календарь отчёта, итоги месяца и дневник соляра в веб-витрине."""

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.web_shop_base import (
    PRIVATE_HEADERS,
    _get_order,
    _order_path,
    _paid_report,
    _paid_report_months,
    _render,
    _require_form,
    _token,
    shop_bot,
)
from app.database import get_session
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import Report
from app.repositories.payments import PaymentRepository
from app.repositories.reports import ReportRepository
from app.services.reports.month_journal import (
    NO_REPORT_MONTH_NOTES,
    NO_YEAR_FOLLOWUP_EVENT,
    REPORT_MONTH_NOTE_LIMIT,
    REPORT_MONTH_PATTERN,
    REPORT_MONTH_STEP_PATTERN,
    ReportMonthNoteConflict,
    add_report_month_plan,
    has_report_year,
    parse_report_month_review_date,
    report_month_calendar,
    report_month_journal,
    report_month_notes_response,
    report_year_followup_calendar,
    reusable_career_month_checkin,
    reusable_daily_observation,
    reusable_personal_observation,
    reusable_report_month_step,
    save_report_month_note,
    save_report_review_note,
    save_report_year_followup,
)
from app.services.reports.practice_links import report_practice_link
from app.services.reports.solar_goal_measurements import (
    SOLAR_METRIC_LIMIT,
    SolarMeasurementConflict,
    save_solar_measurement,
)
from app.services.reports.solar_journal import (
    SOLAR_NOTE_LIMIT,
    SolarNoteConflict,
    compare_solar_cycle_period,
    save_solar_note,
    solar_cycle_priority_draft,
    solar_journal_payload,
    solar_notes_response,
)
from app.services.reports.solar_review import get_solar_months

router = APIRouter()


async def _web_report_months(
    session: AsyncSession, bot: Bot, token: str | None, order_id: int, period: str | None,
    *, for_update: bool = False,
) -> tuple[Order, Report, list[dict]]:
    """Проверяет сессию покупки и принадлежность месяца сохранённому отчёту."""
    order = await _get_order(session, bot, token, order_id, lock_owner=for_update)
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    report = await ReportRepository(session).get_by_order(
        order.id, bot_id=bot.id, for_update=for_update,
    )
    if report is not None and (months := _paid_report_months(order, payment, report)):
        if period is None or any(month["period"] == period for month in months):
            return order, report, months
    raise HTTPException(404, "Этот месяц отчёта недоступен.", headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/months")
async def shop_add_report_month_plan(
    order_id: int, request: Request, csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Создаёт план только в сессии покупателя с подтверждённой оплатой."""
    token = _require_form(request, bot, csrf)
    order = await _get_order(session, bot, token, order_id)
    report = await ReportRepository(session).get_by_order(order.id, bot_id=bot.id)
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    if (report is None or payment is None or payment.status != "succeeded"
            or await add_report_month_plan(session, bot.id, order.user_id, report.id) is None):
        raise HTTPException(404, "Дополнительный план для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    await session.commit()
    return RedirectResponse(f"{_order_path(order)}/months", status_code=303, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/orders/{order_id:int}/months")
async def shop_report_months(
    order_id: int, request: Request, period: str | None = Query(None, pattern=REPORT_MONTH_PATTERN),
    compare_first: str | None = Query(None, pattern=REPORT_MONTH_PATTERN),
    compare_second: str | None = Query(None, pattern=REPORT_MONTH_PATTERN),
    from_practice: bool = False,
    quarter_review: bool = False,
    year_review: bool = False,
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Открывает вопросы и записи по месяцам в браузере покупки."""
    token = _token(request)
    order, report, months = await _web_report_months(session, bot, token, order_id, period)
    return _render(
        request, "report-months.html", bot, token, order=order, report=report,
        journal=await report_month_journal(
            session, report, months, period, compare=(compare_first, compare_second), include_daily_observations=True,
        ),
        review_open=bool(compare_first or compare_second), practice_reference_open=from_practice,
        quarter_open=quarter_review, year_open=year_review,
    )


@router.post("/{bot_id:int}/orders/{order_id:int}/months/{period}/followup")
async def shop_save_report_year_followup(
    order_id: int, request: Request, period: str = PathParam(pattern=REPORT_MONTH_PATTERN),
    csrf: str = Form(""), revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"),
    source_revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"),
    review_on: str = Form(""), result: str = Form(""), remove: bool = Form(False),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Записывает дату или результат сверки в личном веб-заказе."""
    token = _require_form(request, bot, csrf)
    order, report, months = await _web_report_months(session, bot, token, order_id, period, for_update=True)
    target = f"{_order_path(order)}/months?period={period}&year_review=1#report-year-followup"
    try:
        await save_report_year_followup(
            session, report.id, months, period, revision=revision or None, source_revision=source_revision or None,
            review_on=parse_report_month_review_date(review_on), result=result.replace("\r\n", "\n"), remove=remove,
        )
    except ValueError as exc:
        conflict = isinstance(exc, ReportMonthNoteConflict)
        return _render(
            request, "report-months.html", bot, token, order=order, report=report,
            journal=await report_month_journal(session, report, months, period), year_open=True,
            status=409 if conflict else 422, year_followup_error=str(exc), year_followup_conflict=conflict,
            year_followup_draft={"review_on": review_on[:10], "result": result[:REPORT_MONTH_NOTE_LIMIT]},
        )
    await session.commit()
    return RedirectResponse(target, status_code=303, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/orders/{order_id:int}/months.ics")
async def shop_report_month_calendar(
    order_id: int, request: Request, year_followup: bool = False,
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Отдаёт календарь общих сверок в браузере покупки."""
    order, report, months = await _web_report_months(session, bot, _token(request), order_id, None)
    if not has_report_year(months):
        raise HTTPException(404, "Календарь для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    link = report_practice_link(bot, order, report.id)
    if year_followup:
        if attachment := await report_year_followup_calendar(session, report, months, link):
            return attachment
        raise HTTPException(404, NO_YEAR_FOLLOWUP_EVENT, headers=PRIVATE_HEADERS)
    return await report_month_calendar(session, report, months, link)


@router.get("/{bot_id:int}/orders/{order_id:int}/months.txt")
async def shop_report_month_notes(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Скачивает записи по сессии браузера, где сделан заказ."""
    _, report, months = await _web_report_months(session, bot, _token(request), order_id, None)
    journal = await report_month_journal(session, report, months, include_practice_context=False)
    if archive := report_month_notes_response(journal):
        return archive
    raise HTTPException(404, NO_REPORT_MONTH_NOTES, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/months/{period}")
async def shop_save_report_month(
    order_id: int, request: Request, period: str = PathParam(pattern=REPORT_MONTH_PATTERN),
    revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"), text: str = Form(""),
    csrf: str = Form(""), delete: bool = Form(False), intention: str | None = Form(None),
    review_on: str | None = Form(None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    reuse_step: str | None = Form(None, pattern=f"^{REPORT_MONTH_STEP_PATTERN}$"),
    reuse_personal: str | None = Form(None, pattern=r"^[0-9a-f]{32}$"),
    reuse_daily: str | None = Form(None, pattern=r"^[0-9a-f]{32}$"),
    quarter: bool = Form(False), annual: bool = Form(False), summary: str = Form(""), next_step: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Сохраняет запись или подставляет прежний шаг либо наблюдение в редактор."""
    token = _require_form(request, bot, csrf)
    if quarter and annual:
        raise HTTPException(422, "Выбери одну сверку для записи.", headers=PRIVATE_HEADERS)
    text = text.replace("\r\n", "\n")
    if intention is not None:
        intention = intention.replace("\r\n", "\n")
    reuse_observation = reuse_daily is not None or reuse_personal is not None
    reuse = reuse_step is not None or reuse_observation
    order, report, months = await _web_report_months(
        session, bot, token, order_id, period, for_update=quarter or annual or not reuse,
    )
    fields = await request.form()
    keep_review_on = "review_on" not in fields
    date_draft = None if keep_review_on else review_on or ""
    if quarter or annual:
        mode = "year" if annual else "quarter"
        try:
            await save_report_review_note(
                session, report.id, months, period, "" if delete else summary.replace("\r\n", "\n"),
                "" if delete else next_step.replace("\r\n", "\n"), revision or None, kind=mode,
            )
        except ValueError as exc:
            conflict = isinstance(exc, ReportMonthNoteConflict)
            return _render(
                request, "report-months.html", bot, token, order=order, report=report,
                journal=await report_month_journal(session, report, months, period, include_daily_observations=True),
                status=409 if conflict else 422, **{
                    f"{mode}_open": True, f"{mode}_error": str(exc), f"{mode}_conflict": conflict,
                    f"{mode}_draft": {"period": period, "summary": summary[:REPORT_MONTH_NOTE_LIMIT],
                                      "next_step": next_step[:REPORT_MONTH_NOTE_LIMIT], "revision": revision},
                },
            )
        await session.commit()
        anchor = "report-year-review" if annual else "report-month-blocks"
        return RedirectResponse(f"{_order_path(order)}/months?period={period}&{mode}_review=1#{anchor}",
                                status_code=303, headers=PRIVATE_HEADERS)
    if reuse:
        journal = await report_month_journal(session, report, months, period, include_daily_observations=True)
        target = next(month for month in journal["periods"] if month["period"] == period)
        conflict = (revision or None) != (target["entry"] or {}).get("revision")
        step, observation, date_conflict = None, None, False
        if not conflict:
            if reuse_observation and not text.strip():
                if reuse_daily is not None:
                    observation = reusable_daily_observation(journal["daily_observations"], target["entry"], reuse_daily)
                else:
                    observation = reusable_personal_observation(journal, reuse_personal)
            elif reuse_step is not None and not (intention or "").strip():
                step = reusable_report_month_step(journal, reuse_step)
                if step and (career := reusable_career_month_checkin(journal, reuse_step)):
                    if date_draft and date_draft != career["day"]:
                        step, date_conflict = None, True
                    else:
                        date_draft = career["day"]
        error = ("Наблюдение не подставлено. Проверь черновик и личную запись." if reuse_observation
                 else "Шаг не подставлен. Проверь черновик и сохранённую запись.")
        if date_conflict:
            error = "В черновике уже выбрана другая дата. Очисти поле даты, чтобы подставить дату из сверки."
        return _render(
            request, "report-months.html", bot, token, order=order, report=report, journal=journal,
            error=None if step or observation else error,
            reused=bool(step), reused_observation=bool(observation), conflict=conflict, daily_open=reuse_daily is not None,
            draft=observation or text[:REPORT_MONTH_NOTE_LIMIT],
            intention_draft=step or (intention[:REPORT_MONTH_NOTE_LIMIT] if intention is not None else None),
            review_on_draft=date_draft,
            status=200 if step or observation else (409 if conflict else 422),
        )
    if intention is None and "intention" in fields:
        intention = ""
    try:
        chosen_day = parse_report_month_review_date(review_on) if not delete else None
        await save_report_month_note(
            session, report.id, period, "" if delete else text, revision or None,
            intention="" if delete else intention, review_on=chosen_day, keep_review_on=keep_review_on,
        )
    except ValueError as exc:
        conflict = isinstance(exc, ReportMonthNoteConflict)
        return _render(
            request, "report-months.html", bot, token, order=order, report=report,
            journal=await report_month_journal(session, report, months, period, include_daily_observations=True),
            error=str(exc), conflict=conflict, draft=text[:REPORT_MONTH_NOTE_LIMIT],
            intention_draft=intention[:REPORT_MONTH_NOTE_LIMIT] if intention is not None else None,
            review_on_draft=date_draft,
            status=409 if conflict else 422,
        )
    await session.commit()
    return RedirectResponse(f"/shop/{bot.id}/orders/{order.id}/months?period={period}", status_code=303, headers=PRIVATE_HEADERS)


async def _web_solar_planner(
    session: AsyncSession, bot: Bot, token: str | None, order_id: int, *, for_update: bool = False,
) -> tuple[Order, Report, dict]:
    """Проверяет сессию покупателя и наличие оплаченного годового планера."""
    order = await _get_order(session, bot, token, order_id, lock_owner=for_update)
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    report = _paid_report(order, payment, await ReportRepository(session).get_by_order(
        order.id, bot_id=bot.id, for_update=for_update,
    ))
    if report is not None and (planner := get_solar_months(report)):
        return order, report, planner
    raise HTTPException(404, "Годовой дневник недоступен.", headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/orders/{order_id:int}/solar-journal")
async def shop_solar_journal(
    order_id: int, request: Request, period: int | None = Query(None, ge=1, le=12),
    quarter: int | None = Query(None, ge=1, le=4),
    measurement: bool = False,
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Открывает годовой дневник в браузере покупки."""
    token = _token(request)
    order, report, planner = await _web_solar_planner(session, bot, token, order_id)
    journal = await solar_journal_payload(session, report.id, planner, link_cycles=report)
    recap = next((item for item in journal["quarters"] if item["number"] == quarter), None)
    if quarter is not None and recap is None:
        raise HTTPException(404, "Итоги этого квартала недоступны.", headers=PRIVATE_HEADERS)
    return _render(
        request, "solar-journal.html", bot, token, order=order, report=report,
        journal=journal, selected=recap["review_period"] if recap else period or journal["selected"],
        quarter_open=quarter, refresh_session=True, measurement_open=measurement,
    )


@router.get("/{bot_id:int}/orders/{order_id:int}/solar-journal.txt")
async def shop_solar_notes(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Скачивает записи по сессии браузера покупки."""
    _, report, planner = await _web_solar_planner(session, bot, _token(request), order_id)
    if archive := solar_notes_response(await solar_journal_payload(session, report.id, planner)):
        return archive
    raise HTTPException(404, "Сохрани хотя бы одну запись, чтобы скачать итоги.", headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/solar-journal/{period:int}")
async def shop_save_solar_note(
    order_id: int, request: Request, period: int = PathParam(ge=1, le=12),
    revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"), text: str = Form(""),
    csrf: str = Form(""), delete: bool = Form(False),
    reuse_previous: str | None = Form(None, pattern=r"^[0-9a-f]{32}$"),
    compare_previous: bool = Form(False),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Сохраняет запись, подставляет прошлый вывод или сравнивает периоды."""
    token = _require_form(request, bot, csrf)
    order, report, planner = await _web_solar_planner(
        session, bot, token, order_id, for_update=reuse_previous is None and not compare_previous,
    )
    if compare_previous:
        journal = await solar_journal_payload(session, report.id, planner, link_cycles=report)
        entry = journal["periods"][period - 1]["entry"] or {}
        previous = journal["cycles"].get("previous")
        comparison = await compare_solar_cycle_period(session, report, planner, period, previous) if previous else None
        conflict = (revision or None) != entry.get("revision")
        error = "Запись уже изменилась в другом окне." if conflict else None
        if not comparison and not error:
            error = "Сравнение с предыдущим циклом недоступно."
        status = 409 if conflict else (200 if comparison else 404)
        return _render(
            request, "solar-journal.html", bot, token, order=order, report=report, journal=journal,
            selected=period, draft=text.replace("\r\n", "\n")[:SOLAR_NOTE_LIMIT], conflict=conflict, error=error,
            cycle_comparison=comparison, status=status,
        )
    if reuse_previous is not None:
        journal = await solar_journal_payload(session, report.id, planner, link_cycles=report)
        entry = journal["periods"][period - 1]["entry"] or {}
        previous = journal["cycles"].get("previous", {})
        conflict = (revision or None) != entry.get("revision")
        draft = None
        if period == 1 and not conflict and previous.get("revision") == reuse_previous:
            saved = entry.get("text") or ""
            if solar_cycle_priority_draft(saved, previous) is not None:
                draft = solar_cycle_priority_draft(text, previous)
        return _render(
            request, "solar-journal.html", bot, token, order=order, report=report, journal=journal,
            selected=period, reused=bool(draft), draft=draft if draft else text[:SOLAR_NOTE_LIMIT], conflict=conflict,
            error=None if draft else "Не удалось подставить вывод. Проверь исходную сверку и черновик приоритета.",
            status=200 if draft else (409 if conflict else 422),
        )
    try:
        await save_solar_note(session, report.id, period, "" if delete else text, revision or None)
    except ValueError as exc:
        conflict = isinstance(exc, SolarNoteConflict)
        journal = await solar_journal_payload(session, report.id, planner, link_cycles=report)
        return _render(
            request, "solar-journal.html", bot, token, status=409 if conflict else 422, order=order,
            report=report, journal=journal, selected=period, error=str(exc), conflict=conflict,
            draft=text[:SOLAR_NOTE_LIMIT],
        )
    await session.commit()
    return RedirectResponse(
        f"{_order_path(order)}/solar-journal?period={period}#solar-period-{period}",
        status_code=303, headers=PRIVATE_HEADERS,
    )


@router.post("/{bot_id:int}/orders/{order_id:int}/solar-journal/{period:int}/measurement")
async def shop_save_solar_measurement(
    order_id: int, request: Request, period: int = PathParam(ge=1, le=12),
    metric: str = Form(""), values: list[str] = Form(), delete: bool = Form(False),
    revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"), csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Сохраняет лист в браузере покупки и оставляет черновик при ошибке."""
    token = _require_form(request, bot, csrf)
    order, report, planner = await _web_solar_planner(session, bot, token, order_id, for_update=True)
    try:
        if delete:
            await save_solar_measurement(session, report.id, period, "", [""] * 4, revision or None)
        else:
            await save_solar_measurement(session, report.id, period, metric, values, revision or None)
    except ValueError as exc:
        conflict = isinstance(exc, SolarMeasurementConflict)
        journal = await solar_journal_payload(session, report.id, planner, link_cycles=report)
        return _render(
            request, "solar-journal.html", bot, token, order=order, report=report, journal=journal, selected=period,
            measurement_open=True, measurement_error=str(exc), measurement_conflict=conflict,
            measurement_draft={"metric": metric[:SOLAR_METRIC_LIMIT], "values": values[:4]},
            status=409 if conflict else 422,
        )
    await session.commit()
    return RedirectResponse(
        f"{_order_path(order)}/solar-journal?period={period}&measurement=1#solar-measurement-{period}",
        status_code=303, headers=PRIVATE_HEADERS,
    )
