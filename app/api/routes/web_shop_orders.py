"""Открытие заказа, заметки, оплата и выдача материалов покупателю."""

from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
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
from app.config import settings
from app.database import get_session
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.repositories.payments import PaymentRepository
from app.repositories.reports import ReportRepository
from app.services.payments.checkout_terms import (
    PurchaseTermsError,
    purchase_terms_required,
    purchase_terms_url,
)
from app.services.payments.cryptopay import CryptoPayProvider
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.processing import PaymentProcessingError, PaymentProcessingService
from app.services.payments.yoomoney import YOOMONEY, wallet_form
from app.services.payments.web_checkout import (
    available_web_methods,
    confirm_simulated_web_payment,
    prepare_web_invoice,
)
from app.services.reports.aspect_notes import (
    ASPECT_NOTE_CONFLICT,
    ASPECT_NOTE_LIMIT,
    AspectNoteInput,
    aspect_practice_keys,
    read_aspect_notes,
    save_aspect_note,
)
from app.services.reports.calculation_facts import (
    report_birth_sky,
    report_calculation_facts,
    report_sky_comparison,
    report_solar_sky,
)
from app.services.reports.catalog import checkout_report_contents
from app.services.reports.chart_export import report_positions_attachment
from app.services.reports.chart_figure import chart_review, relationship_wheel
from app.services.reports.chart_note_export import NO_CHART_NOTES, chart_notes_attachment
from app.services.reports.first_step_feedback import (
    FirstStepAnswer,
    first_step_available,
    first_step_feedback,
    save_first_step_feedback,
)
from app.services.reports.interactive_practice import interactive_practice, practice_summary
from app.services.reports.month_journal import ADD_MONTH_PLAN_LABEL, can_add_report_month_plan
from app.services.reports.order_history import (
    REPORT_NEEDS_HELP,
    can_rebuild_unavailable_pdf,
    can_resume_generation,
    existing_report_pdf,
)
from app.services.reports.order_report_service import OrderReportService, ReportGenerationError
from app.services.reports.practice_links import ASPECT_KEY_PATTERN, report_practice_link
from app.services.reports.solar_review import (
    get_solar_months,
    get_solar_reviews,
    has_solar_reviews,
    solar_months_response,
    solar_reviews_response,
)

router = APIRouter()


@router.get("/{bot_id:int}/orders/{order_id:int}")
async def shop_order(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Показывает фактический статус платежа и доступность PDF."""
    token = _token(request)
    order = await _get_order(session, bot, token, order_id)
    return await _render_order(request, session, bot, token, order)


def _paid_report_action(order: Order, report: Report | None) -> str | None:
    """Подбирает действие для оплаченного заказа с незавершённым отчётом."""
    unavailable = report and (report.status != "ready" or existing_report_pdf(report.pdf_file_path) is None)
    if unavailable and report.user_id == order.user_id:
        has_text = bool(report.content_text and report.content_text.strip())
        if can_rebuild_unavailable_pdf(report.status, report.quality_status, has_text):
            return "restore_pdf"
    if can_resume_generation(order.status, report.status if report else None, order.paid_at or order.created_at):
        return "resume_report"
    if report and report.status in {"failed_quality_check", REPORT_NEEDS_HELP, "pdf_failed"}:
        return "needs_help"
    return None


async def _render_order(
    request: Request, session: AsyncSession, bot: Bot, token: str, order: Order,
    *, error: str = "", status: int = 200, aspect_draft: dict | None = None,
):
    """Повторно показывает доступные действия после обновления заказа."""
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    report = await ReportRepository(session).get_by_order(order.id, bot_id=bot.id)
    ready = _paid_report(order, payment, report)
    pdf_available = bool(ready and existing_report_pdf(ready.pdf_file_path))
    report_action = _paid_report_action(order, report) if not pdf_available and payment and payment.status == "succeeded" else None
    summary = None
    if ready is not None:
        progress = await session.get(ReportPracticeProgress, ready.id)
        plan = interactive_practice(ready, progress, paired=order.partner_profile_id is not None)
        if plan is not None:
            summary = practice_summary(plan, progress)
    simulated = bool(payment and (payment.raw_payload or {}).get("simulation"))
    pay_url = payment.payment_url if payment and payment.status == "pending" and not simulated else None
    if pay_url and urlsplit(pay_url).scheme != "https":
        pay_url = None
    current_terms = purchase_terms_url(bot.terms_url)
    direct_form = None
    if payment and payment.provider == YOOMONEY and payment.status == "pending":
        if current_terms and order.terms_accepted_at and order.terms_accepted_url == current_terms:
            _, _, config = await PaymentProviderManager(session).get_provider_settings(bot_id=bot.id, provider=YOOMONEY)
            direct_form = wallet_form(
                order, payment, config, f"{settings.base_url}{_order_path(order)}?from=yoomoney",
            )
            if direct_form and request.query_params.get("from") == YOOMONEY:
                direct_form = None
                error = "Ждём подтверждения ЮMoney. Если деньги списаны, не плати повторно. Обнови статус чуть позже."
    terms_changed = payment is None and order.status == "awaiting_payment" and (
        (current_terms and (order.terms_accepted_url != current_terms or not order.terms_accepted_at))
        or (not current_terms and purchase_terms_required(bot.terms_url, live_payment=order.web_payment_test is False))
    )
    profile = None
    checkout_contents = None
    if (settings.astro_ephemeris_enabled and order.status == "awaiting_payment" and order.birth_profile_id is not None
            and (payment is None or payment.status == "pending")):
        profile = order.birth_profile
        if profile is not None:
            checkout_contents = checkout_report_contents(order.product.code, profile, order.partner_profile)
    months = _paid_report_months(order, payment, report)
    charts = chart_review(ready.chart_data, include_time_comparison=order.amount > 0) if ready else []
    practice_keys = aspect_practice_keys(charts)
    aspect_notes = await read_aspect_notes(session, ready.id, practice_keys) if ready else {}
    aspect_key = aspect_draft["key"] if aspect_draft else request.query_params.get("aspect")
    aspect_target = next((chart["key"] for chart in charts
                          if any(aspect["key"] == aspect_key for aspect in chart["aspects"])), None) if aspect_key else None
    return _render(
        request, "order.html", bot, token, order=order, payment=payment, pay_url=pay_url,
        direct_form=direct_form,
        simulated=simulated, report=ready, report_action=report_action, error=error, status=status, terms_changed=terms_changed,
        practice_summary=summary, pdf_available=pdf_available,
        first_step_feedback=await first_step_feedback(session, ready, order) if ready else None,
        checkout_contents=checkout_contents, checkout_profile=profile,
        calculation_facts=report_calculation_facts(ready.chart_data) if ready else [],
        calculation_sky=report_sky_comparison(ready.chart_data) if ready else None,
        birth_sky=report_birth_sky(ready.chart_data) if ready else {},
        solar_return_sky=report_solar_sky(ready.chart_data) if ready else None,
        pair_wheel=relationship_wheel(ready.chart_data) if ready else None,
        charts=charts, aspect_key=aspect_key if aspect_target else None, aspect_chart=aspect_target,
        aspect_notes=aspect_notes, aspect_notes_available=bool(practice_keys), aspect_draft=aspect_draft,
        solar_reviews_available=bool(ready and has_solar_reviews(ready)),
        solar_months_available=bool(ready and get_solar_months(ready)),
        report_months_available=bool(months), additional_month_plan=bool(months and months[0].get("additional")),
        add_month_plan_label=ADD_MONTH_PLAN_LABEL if ready and can_add_report_month_plan(ready, order, has_months=bool(months)) else None,
    )


@router.post("/{bot_id:int}/orders/{order_id:int}/first-step")
async def shop_save_first_step_feedback(
    order_id: int, request: Request, choice: FirstStepAnswer | Literal["clear"] = Form(...),
    csrf: str = Form(""), bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Обновляет ответ с подтверждением сессии покупателя и блокировкой заказа."""
    token = _require_form(request, bot, csrf)
    order = await _get_order(session, bot, token, order_id, lock_owner=True)
    reports = ReportRepository(session)
    candidate = await reports.get_by_order(order.id, bot_id=bot.id)
    locked = await reports.get_owned_purchase(
        report_id=candidate.id, bot_id=bot.id, user_id=order.user_id, for_update=True,
    ) if candidate else None
    if locked is None:
        raise HTTPException(404, "Вопрос для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    report, order = locked
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    if not _paid_report(order, payment, report) or not first_step_available(report, order):
        raise HTTPException(404, "Вопрос для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
    await save_first_step_feedback(session, report.id, None if choice == "clear" else choice)
    await session.commit()
    return RedirectResponse(f"{_order_path(order)}#report-first-step", status_code=303, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/orders/{order_id:int}/chart-observations.txt")
async def shop_export_chart_observations(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Скачивает наблюдения из оплаченного заказа в браузере его владельца."""
    order = await _get_order(session, bot, _token(request), order_id)
    archive = await chart_notes_attachment(session, bot, order.user_id, web_order=order)
    if archive is not None:
        return archive
    raise HTTPException(404, NO_CHART_NOTES, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/aspect-notes/{aspect_key}")
async def shop_save_aspect_note(
    order_id: int, request: Request, aspect_key: str = PathParam(pattern=f"^{ASPECT_KEY_PATTERN}$"),
    initial: str = Form("", max_length=ASPECT_NOTE_LIMIT), follow_up: str = Form("", max_length=ASPECT_NOTE_LIMIT),
    review_on: str = Form("", max_length=10), revision: str = Form("", pattern=r"^(?:[0-9a-f]{32})?$"),
    csrf: str = Form(""), bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Сохраняет практику из авторизованной страницы заказа с JavaScript или без него."""
    token = _require_form(request, bot, csrf)
    order = await _get_order(session, bot, token, order_id, lock_owner=True)
    reports = ReportRepository(session)
    candidate = await reports.get_by_order(order.id, bot_id=bot.id)
    locked = await reports.get_readable_purchase(
        report_id=candidate.id, bot_id=bot.id, user_id=order.user_id, for_update=True,
    ) if candidate else None
    if locked is None:
        raise HTTPException(404, "Практика для этого заказа недоступна.", headers=PRIVATE_HEADERS)
    report, order = locked
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    if not _paid_report(order, payment, report) or aspect_key not in aspect_practice_keys(chart_review(report.chart_data)):
        raise HTTPException(404, "Практика для этого аспекта недоступна.", headers=PRIVATE_HEADERS)
    payload = AspectNoteInput(initial=initial, follow_up=follow_up, review_on=review_on or None, revision=revision or None)
    json_response = request.headers.get("accept") == "application/json"
    entry, error, status = None, "", 200
    try:
        applied, entry = await save_aspect_note(session, report.id, aspect_key, payload)
        if not applied:
            error, status = ASPECT_NOTE_CONFLICT, 409
    except ValueError as exc:
        error, status = str(exc), 422
    if error:
        if json_response:
            return JSONResponse({"message": error, **({"aspect_note": entry} if status == 409 else {})},
                                status_code=status, headers=PRIVATE_HEADERS)
        draft = {**payload.model_dump(), "key": aspect_key, "error": error, "conflict": status == 409}
        order = await _get_order(session, bot, token, order_id)
        return await _render_order(request, session, bot, token, order, status=status, aspect_draft=draft)
    await session.commit()
    if json_response:
        return JSONResponse({"aspect_note": entry}, headers=PRIVATE_HEADERS)
    return RedirectResponse(f"{_order_path(order)}?aspect={aspect_key}#aspect-{aspect_key}",
                            status_code=303, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/pay")
async def shop_pay(
    order_id: int, request: Request, csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Открывает счёт с сохранённой ценой и способом оплаты."""
    token = _require_form(request, bot, csrf)
    order = await _get_order(session, bot, token, order_id)
    method = (await available_web_methods(session, bot.id)).get(order.web_payment_method)
    if method is None:
        raise HTTPException(409, "Этот способ оплаты сейчас недоступен.")
    try:
        await prepare_web_invoice(
            session, order, method, product=order.product, return_url=f"{settings.base_url}{_order_path(order)}",
        )
        await session.commit()
    except PurchaseTermsError:
        await session.rollback()
        await session.refresh(bot)
        order = await _get_order(session, bot, token, order_id)
        return await _render_order(request, session, bot, token, order, status=409)
    except (ValueError, httpx.HTTPError):
        await session.rollback()
        await session.refresh(bot)
        order = await _get_order(session, bot, token, order_id)
        return await _render_order(
            request, session, bot, token, order, status=502,
            error="Не удалось открыть счёт. Заказ сохранён, попробуй ещё раз.",
        )
    return RedirectResponse(_order_path(order), status_code=303, headers=PRIVATE_HEADERS)


@router.post("/{bot_id:int}/orders/{order_id:int}/confirm")
async def shop_confirm(
    order_id: int, request: Request, csrf: str = Form(""),
    bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Сверяет реальный платёж с провайдером или подтверждает локальную имитацию."""
    token = _require_form(request, bot, csrf)
    order = await _get_order(session, bot, token, order_id)
    order_path = _order_path(order)
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    if payment is None:
        raise HTTPException(409, "Сначала открой счёт.")
    action = None
    if payment.status == "succeeded":
        report = await ReportRepository(session).get_by_order(order.id, bot_id=bot.id)
        action = _paid_report_action(order, report)
    try:
        if action in {"restore_pdf", "resume_report"}:
            order = await _get_order(session, bot, token, order_id, lock_owner=True)
            reports = OrderReportService(session)
            if action == "restore_pdf":
                await reports.restore_paid_pdf(order_id=order.id, bot_id=bot.id, user_id=order.user_id)
            else:
                await reports.finish_paid_report(order_id=order.id, bot_id=bot.id, user_id=order.user_id, buyer_retry=True)
        elif payment.provider == YOOMONEY:
            if payment.status == "pending":
                return RedirectResponse(f"{order_path}?from=yoomoney", status_code=303, headers=PRIVATE_HEADERS)
        elif (payment.raw_payload or {}).get("simulation"):
            await confirm_simulated_web_payment(session, order, payment)
        elif payment.status in {"pending", "succeeded"}:
            manager = PaymentProviderManager(session)
            provider, _, config = await manager.get_provider_settings(bot_id=bot.id, provider=payment.provider)
            if isinstance(provider, CryptoPayProvider):
                event = await provider.check_invoice(int(payment.provider_payment_id), config)
                if event.status == "pending":
                    raise ValueError("Crypto Pay ещё не подтвердил оплату.")
            else:
                signal = {"event": "payment.succeeded", "object": {"id": payment.provider_payment_id}}
                event = await provider.parse_webhook(signal, {}, config)
            await PaymentProcessingService(session).process_event(event, send_to_telegram=False)
        await session.commit()
    except ReportGenerationError:
        await session.rollback()
        return RedirectResponse(order_path, status_code=303, headers=PRIVATE_HEADERS)
    except (ValueError, PaymentProcessingError, httpx.HTTPError):
        await session.rollback()
        await session.refresh(bot)
        order = await _get_order(session, bot, token, order_id)
        return await _render_order(
            request, session, bot, token, order, status=409,
            error="Касса пока не подтвердила оплату. Проверь статус немного позже.",
        )
    return RedirectResponse(order_path, status_code=303, headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/orders/{order_id:int}/pdf")
async def shop_download(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Выдаёт PDF только покупателю после подтверждённой оплаты."""
    order = await _get_order(session, bot, _token(request), order_id)
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    report = _paid_report(order, payment, await ReportRepository(session).get_by_order(order.id, bot_id=bot.id))
    path = existing_report_pdf(report.pdf_file_path) if report else None
    if path is None:
        raise HTTPException(404, "PDF пока недоступен.")
    return FileResponse(path, media_type="application/pdf", filename=f"astro-report-{report.id}.pdf", headers=PRIVATE_HEADERS)


@router.get("/{bot_id:int}/orders/{order_id:int}/positions.csv")
async def shop_report_positions(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
):
    """Скачивает сохранённые положения по сессии покупателя на сайте."""
    order = await _get_order(session, bot, _token(request), order_id)
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    report = _paid_report(order, payment, await ReportRepository(session).get_by_order(order.id, bot_id=bot.id))
    if report is None or order.amount <= 0:
        raise HTTPException(404, "Отчёт недоступен.", headers=PRIVATE_HEADERS)
    return report_positions_attachment(report.chart_data, report.id, PRIVATE_HEADERS)


@router.get("/{bot_id:int}/orders/{order_id:int}/solar-calendar.ics")
async def shop_solar_calendar(
    order_id: int, request: Request, bot: Bot = Depends(shop_bot), session: AsyncSession = Depends(get_session),
    period: Literal["quarter", "month"] = "quarter",
):
    """Скачивает календарь по сессии покупателя оплаченного соляра."""
    order = await _get_order(session, bot, _token(request), order_id)
    payment = await PaymentRepository(session).get_for_order(order.id, bot_id=bot.id)
    report = _paid_report(order, payment, await ReportRepository(session).get_by_order(order.id, bot_id=bot.id))
    if report is not None:
        link = report_practice_link(bot, order, report.id)
        if period == "month":
            if planner := get_solar_months(report):
                return solar_months_response(report, planner, link)
        elif reviews := await get_solar_reviews(report):
            return solar_reviews_response(report, reviews, link)
    raise HTTPException(404, "Календарь для этого отчёта недоступен.", headers=PRIVATE_HEADERS)
