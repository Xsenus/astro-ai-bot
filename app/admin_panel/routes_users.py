"""Данные клиентов, обезличивание, заказы и управление оплатой."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.admin_panel.routes_base import PAYMENT_PROVIDERS, admin_template, bot_map
from app.config import settings
from app.database import get_session
from app.models.admin_log import AdminLog
from app.models.ai_cache import AIReportCache
from app.models.birth_profile import BirthProfile
from app.models.daily_practice_note import DailyPracticeNote
from app.models.month_note import MonthNote
from app.models.order import Order
from app.models.payment import Payment
from app.models.personal_month_reminder import PersonalMonthReminder
from app.models.personal_year_reflection import PersonalYearReflection
from app.models.product import Product
from app.models.report import (
    AIGeneration,
    Report,
    ReportFirstStepFeedback,
    ReportReadingActivity,
    ReportReadingBookmark,
    ReportReadingPosition,
)
from app.models.report_aspect_note import ReportAspectNote, ReportAspectReminder
from app.models.report_finance_note import ReportFinanceNote
from app.models.report_house_note import ReportHouseNote, ReportHouseReminder
from app.models.report_month_note import ReportMonthNote
from app.models.report_month_reminder import ReportMonthReminder
from app.models.report_practice import PracticeReminderDelivery, ReportPracticeProgress
from app.models.report_quarter_note import ReportQuarterNote
from app.models.saved_report_trial import SavedReportTrial
from app.models.solar_journal import SolarGoalMeasurement, SolarJournalNote, SolarReminder
from app.models.user import User
from app.repositories.orders import OrderRepository
from app.services.admin.auth import add_flash, require_admin, require_csrf
from app.services.admin.logger import log_admin_action
from app.services.payments.processing import PaymentProcessingError, PaymentProcessingService
from app.services.payments.stars_refunds import request_stars_refund, stars_refund_available
from app.services.reports.generation import ReportGenerationService
from app.services.reports.renderer import ReportRenderer
from app.services.reports.themes import COVER_THEMES
from app.services.telegram_delivery import TelegramDeliveryService

router = APIRouter()


@router.get("/users", response_class=HTMLResponse)
async def users_page(request: Request, bot_id: int = 0, q: str = "", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `users_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(User).order_by(User.created_at.desc(), User.id.desc())
    if bot_id:
        stmt = stmt.where(User.bot_id == bot_id)
    if q:
        term = f"%{q}%"
        conditions = [User.username.ilike(term), User.first_name.ilike(term), User.last_name.ilike(term)]
        if q.isdigit():
            conditions.extend([User.telegram_id == int(q), User.id == int(q)])
        stmt = stmt.where(or_(*conditions))
    users = list((await session.execute(stmt)).scalars())
    bots, bots_by_id = await bot_map(session)
    return admin_template(request, "users.html", {"admin_username": admin_username, "users": users, "bots": bots, "bot_map": bots_by_id, "bot_id": bot_id, "q": q})


@router.get("/users/{user_id}", response_class=HTMLResponse)
async def user_detail(user_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `user_detail` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    profiles = list((await session.execute(select(BirthProfile).where(BirthProfile.user_id == user.id).order_by(BirthProfile.created_at.desc()))).scalars())
    orders = list((await session.execute(select(Order).where(Order.user_id == user.id).options(selectinload(Order.product)).order_by(Order.created_at.desc()))).scalars())
    reports = list((await session.execute(select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc()))).scalars())
    return admin_template(request, "user_detail.html", {"admin_username": admin_username, "user": user, "profiles": profiles, "orders": orders, "reports": reports})


@router.post("/users/{user_id}/anonymize")
async def anonymize_user(user_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `anonymize_user` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    user = await session.get(User, user_id, with_for_update={"key_share": True}, populate_existing=True)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    # Сверка платежа и генерация отчёта блокируют исходные строки в том же порядке.
    order_scope = select(Order.id).where(Order.user_id == user.id)
    payments = (await session.scalars(
        select(Payment).where(Payment.order_id.in_(order_scope)).order_by(Payment.id).with_for_update()
    )).all()
    orders = (await session.scalars(
        select(Order).where(Order.user_id == user.id).order_by(Order.id).with_for_update(key_share=True)
    )).all()
    order_ids = [order.id for order in orders]
    reports = list((await session.execute(select(Report).where(Report.user_id == user.id))).scalars())
    report_ids = [report.id for report in reports]
    if report_ids:
        await session.execute(delete(ReportReadingBookmark).where(ReportReadingBookmark.report_id.in_(report_ids)))
        await session.execute(delete(ReportReadingPosition).where(ReportReadingPosition.report_id.in_(report_ids)))
        await session.execute(delete(ReportReadingActivity).where(ReportReadingActivity.report_id.in_(report_ids)))
        await session.execute(delete(ReportFirstStepFeedback).where(ReportFirstStepFeedback.report_id.in_(report_ids)))
        await session.execute(delete(ReportHouseNote).where(ReportHouseNote.report_id.in_(report_ids)))
        await session.execute(delete(ReportAspectNote).where(ReportAspectNote.report_id.in_(report_ids)))
        await session.execute(delete(ReportAspectReminder).where(ReportAspectReminder.report_id.in_(report_ids)))
        await session.execute(delete(ReportHouseReminder).where(ReportHouseReminder.report_id.in_(report_ids)))
        await session.execute(delete(PracticeReminderDelivery).where(PracticeReminderDelivery.report_id.in_(report_ids)))
        await session.execute(delete(ReportPracticeProgress).where(ReportPracticeProgress.report_id.in_(report_ids)))
        await session.execute(delete(SolarJournalNote).where(SolarJournalNote.report_id.in_(report_ids)))
        await session.execute(delete(SolarGoalMeasurement).where(SolarGoalMeasurement.report_id.in_(report_ids)))
        await session.execute(delete(ReportMonthNote).where(ReportMonthNote.report_id.in_(report_ids)))
        await session.execute(delete(ReportQuarterNote).where(ReportQuarterNote.report_id.in_(report_ids)))
        await session.execute(delete(ReportFinanceNote).where(ReportFinanceNote.report_id.in_(report_ids)))
        await session.execute(delete(ReportMonthReminder).where(ReportMonthReminder.report_id.in_(report_ids)))
        await session.execute(delete(SolarReminder).where(SolarReminder.report_id.in_(report_ids)))

    profiles = list((await session.execute(select(BirthProfile).where(BirthProfile.user_id == user.id))).scalars())
    profile_scope = select(BirthProfile.id).where(BirthProfile.user_id == user.id)
    await session.execute(delete(MonthNote).where(MonthNote.birth_profile_id.in_(profile_scope)))
    await session.execute(delete(PersonalYearReflection).where(PersonalYearReflection.birth_profile_id.in_(profile_scope)))
    await session.execute(delete(PersonalMonthReminder).where(PersonalMonthReminder.birth_profile_id.in_(profile_scope)))
    await session.execute(delete(DailyPracticeNote).where(DailyPracticeNote.birth_profile_id.in_(profile_scope)))
    await session.execute(delete(SavedReportTrial).where(SavedReportTrial.user_id == user.id))
    for profile in profiles:
        profile.name = "Удалён"
        profile.birth_date = date(1970, 1, 1)
        profile.birth_time = None
        profile.birth_utc_offset_seconds = None
        profile.birth_city = None
        profile.timezone = None
        profile.latitude = None
        profile.longitude = None

    root = settings.reports_storage_path.resolve()
    for report in reports:
        exported = ReportRenderer.report_file_path(report.id, report.product_code)
        paths = {exported, exported.with_suffix(".html")}
        if report.pdf_file_path:
            saved = Path(report.pdf_file_path)
            paths.update((saved, saved.with_suffix(".html")))
        for path in paths:
            resolved = path.resolve()
            if resolved != root and resolved.is_relative_to(root):
                try:
                    resolved.unlink(missing_ok=True)
                except OSError as exc:
                    await session.rollback()
                    raise HTTPException(503, "Не удалось удалить файл отчёта. Повтори операцию.") from exc
        report.status = "anonymized"
        report.title = "Анонимизированный отчёт"
        report.content_text = None
        report.chart_data = None
        report.pdf_file_path = None
        report.telegram_pdf_delivery = None
        report.telegram_pdf_attempt_count = 0
        report.telegram_pdf_retry_at = None
        report.quality_warnings = None
        report.quality_errors = None

    ai_stmt = select(AIGeneration)
    if report_ids and order_ids:
        ai_stmt = ai_stmt.where(or_(AIGeneration.report_id.in_(report_ids), AIGeneration.order_id.in_(order_ids)))
    elif report_ids:
        ai_stmt = ai_stmt.where(AIGeneration.report_id.in_(report_ids))
    elif order_ids:
        ai_stmt = ai_stmt.where(AIGeneration.order_id.in_(order_ids))
    else:
        ai_stmt = ai_stmt.where(AIGeneration.id == -1)
    ai_generations = list((await session.execute(ai_stmt)).scalars())
    cache_fingerprints = {item.cache_fingerprint for item in ai_generations if item.cache_fingerprint}
    for generation in ai_generations:
        generation.prompt_input = None
        generation.prompt_output = None
        generation.output_text = None
        generation.input_payload = {"anonymized": True}
        generation.raw_payload = {"anonymized": True}
        generation.quality_warnings = None
        generation.quality_errors = None

    if cache_fingerprints:
        cache_rows = list((await session.execute(select(AIReportCache).where(AIReportCache.fingerprint.in_(cache_fingerprints)))).scalars())
        for cache_row in cache_rows:
            await session.delete(cache_row)

    for order in orders:
        order.solar_options = None
        order.web_request_key = None
    for payment in payments:
        payment.raw_payload = {"anonymized": True}

    log_scope = (AdminLog.entity_type == "user") & (AdminLog.entity_id == str(user.id))
    if user.telegram_id and user.telegram_id > 0:
        log_scope |= (
            (AdminLog.bot_id == user.bot_id) & (AdminLog.entity_type == "telegram")
            & (AdminLog.entity_id == str(user.telegram_id))
        )
    logs = (await session.scalars(select(AdminLog).where(log_scope))).all()
    for log in logs:
        log.payload = {"anonymized": True}
        log.ip_address = None
        log.user_agent = None
        if log.entity_type == "telegram":
            log.entity_type = "user"
            log.entity_id = str(user.id)

    user.telegram_id = -abs(user.id)
    user.web_session_digest = None
    user.username = None
    user.first_name = "Удалён"
    user.interface_language = None
    user.last_name = None
    await log_admin_action(session, admin_username=admin_username, action="anonymize_user", entity_type="user", entity_id=user.id, bot_id=user.bot_id, request=request)
    await session.commit()
    add_flash(request, "Пользователь и связанные персональные данные анонимизированы.", "success")
    return RedirectResponse("/admin/users", status_code=303)


@router.get("/orders", response_class=HTMLResponse)
async def orders_page(request: Request, bot_id: int = 0, status: str = "", product: str = "", q: str = "", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `orders_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(Order).options(selectinload(Order.user), selectinload(Order.product), selectinload(Order.payments), selectinload(Order.reports)).order_by(Order.created_at.desc(), Order.id.desc())
    if bot_id:
        stmt = stmt.where(Order.bot_id == bot_id)
    if status:
        stmt = stmt.where(Order.status == status)
    if product:
        stmt = stmt.where(Order.product.has(Product.code == product))
    if q:
        term = f"%{q}%"
        conditions = [Order.user.has(User.username.ilike(term)), Order.user.has(User.first_name.ilike(term))]
        if q.isdigit():
            conditions.extend([Order.id == int(q), Order.user_id == int(q), Order.user.has(User.telegram_id == int(q))])
        stmt = stmt.where(or_(*conditions))
    orders = list((await session.execute(stmt)).scalars())
    bots, bots_by_id = await bot_map(session)
    products = list((await session.execute(select(Product).order_by(Product.sort_order, Product.id))).scalars())
    return admin_template(request, "orders.html", {"admin_username": admin_username, "orders": orders, "bots": bots, "bot_map": bots_by_id, "products": products, "bot_id": bot_id, "status": status, "product": product, "q": q})


@router.get("/orders/{order_id}", response_class=HTMLResponse)
async def order_detail(order_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `order_detail` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    order = await OrderRepository(session).get_with_details(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return admin_template(request, "order_detail.html", {
        "admin_username": admin_username, "order": order, "cover_name": COVER_THEMES.get(order.cover_theme),
    })


@router.post("/orders/{order_id}/resend")
async def order_resend_report(order_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `order_resend_report` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    report = (await session.execute(select(Report).where(Report.order_id == order_id).order_by(Report.created_at.desc()).limit(1))).scalars().first()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    sent = await TelegramDeliveryService(session).send_report_pdf_from_db_token(report)
    await log_admin_action(session, admin_username=admin_username, action="resend_report", entity_type="order", entity_id=order_id, bot_id=report.bot_id, request=request)
    await session.commit()
    add_flash(request, "Отчёт отправлен." if sent else "Отчёт сейчас недоступен для отправки.", "success" if sent else "danger")
    return RedirectResponse(f"/admin/orders/{order_id}", status_code=303)


@router.post("/orders/{order_id}/regenerate")
async def order_regenerate_report(order_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `order_regenerate_report` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    if not settings.is_dev_mode:
        raise HTTPException(status_code=403, detail="Manual regeneration is available only in dev/admin mode")
    order = await OrderRepository(session).get_with_details(order_id, for_update=True)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user and order.user.is_anonymized:
        raise HTTPException(409, "Данные для отчёта удалены.")
    if order.status == "refunded":
        raise HTTPException(status_code=409, detail="Платёж возвращён.")
    for report in order.reports:
        report.status = "regenerating"
        report.pdf_file_path = None
    generated = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=True)
    await log_admin_action(session, admin_username=admin_username, action="regenerate_report", entity_type="order", entity_id=order.id, bot_id=order.bot_id, payload={"report_id": generated.id}, request=request)
    await session.commit()
    add_flash(request, "Отчёт регенерирован.", "success")
    return RedirectResponse(f"/admin/orders/{order_id}", status_code=303)


@router.get("/payments", response_class=HTMLResponse)
async def payments_page(request: Request, bot_id: int = 0, provider: str = "", status: str = "", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `payments_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(Payment).options(selectinload(Payment.order)).order_by(Payment.created_at.desc(), Payment.id.desc())
    if bot_id:
        stmt = stmt.where(Payment.bot_id == bot_id)
    if provider:
        stmt = stmt.where(Payment.provider == provider)
    if status:
        stmt = stmt.where(Payment.status == status)
    payments = list((await session.execute(stmt)).scalars())
    bots, bots_by_id = await bot_map(session)
    return admin_template(request, "payments.html", {"admin_username": admin_username, "payments": payments, "bots": bots, "bot_map": bots_by_id, "bot_id": bot_id, "provider": provider, "status": status, "providers": PAYMENT_PROVIDERS})


@router.get("/payments/{payment_id}", response_class=HTMLResponse)
async def payment_detail(payment_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `payment_detail` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payment = (await session.execute(select(Payment).options(selectinload(Payment.order)).where(Payment.id == payment_id))).scalar_one_or_none()
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return admin_template(request, "payment_detail.html", {
        "admin_username": admin_username, "payment": payment,
        "can_refund_stars": payment.order is not None and payment.order.currency == "XTR" and stars_refund_available(payment),
    })


@router.post("/payments/{payment_id}/refund-stars")
async def admin_refund_stars(
    payment_id: int, request: Request, confirmed: bool = Form(False), csrf_token: str = Form(""),
    session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin),
):
    """Выполняет подтверждённый оператором возврат для исходного покупателя."""
    require_csrf(request, csrf_token)
    if not confirmed:
        raise HTTPException(status_code=400, detail="Подтверди полный возврат Stars.")
    try:
        payment, changed = await request_stars_refund(session, payment_id)
        if changed:
            await log_admin_action(
                session, admin_username=admin_username, action="stars_refund_from_admin",
                entity_type="payment", entity_id=payment.id, bot_id=payment.bot_id, request=request,
                payload={"order_id": payment.order_id},
            )
        await session.commit()
    except (ValueError, PaymentProcessingError) as exc:
        await session.rollback()
        add_flash(request, str(exc), "danger")
    else:
        add_flash(request, "Telegram подтвердил возврат Stars." if changed else "Платёж уже возвращён.", "success")
    return RedirectResponse(f"/admin/payments/{payment_id}", status_code=303)


@router.post("/payments/{payment_id}/mock-paid")
async def admin_mock_paid(payment_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `admin_mock_paid` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    try:
        result = await PaymentProcessingService(session).succeed_mock_payment(payment_id=payment_id, send_to_telegram=False)
        await log_admin_action(session, admin_username=admin_username, action="mock_pay_from_admin", entity_type="payment", entity_id=payment_id, bot_id=result.payment.bot_id, payload={"report_id": result.report.id}, request=request)
        await session.commit()
    except PaymentProcessingError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    add_flash(request, "Mock payment отмечен как paid. Идемпотентность сохранена.", "success")
    return RedirectResponse("/admin/payments", status_code=303)
