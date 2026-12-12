"""Предпросмотр, отправка и повторная сборка отчётов, журналы."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.admin_panel.routes_base import (
    _admin_report_file,
    _safe_report_file_response,
    admin_template,
    bot_map,
    demo_profile,
    demo_report_content,
    get_bot_or_404,
)
from app.config import settings
from app.database import get_session
from app.models.admin_log import AdminLog
from app.models.report import AIGeneration, Report
from app.repositories.orders import OrderRepository
from app.services.admin.auth import add_flash, require_admin, require_csrf
from app.services.admin.delivery_queue import TELEGRAM_DELIVERY_LABELS
from app.services.admin.logger import log_admin_action
from app.services.ai.mock_provider import PRODUCT_TITLES
from app.services.prompts.service import PRODUCT_CODES as PROMPT_CODES
from app.services.reports.generation import ReportGenerationService
from app.services.reports.renderer import ReportRenderer
from app.services.settings.report_settings import ReportSettingsService
from app.services.telegram_delivery import TelegramDeliveryService

router = APIRouter()


@router.get("/reports", response_class=HTMLResponse)
async def reports_page(request: Request, bot_id: int = 0, status: str = "", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `reports_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(Report).options(selectinload(Report.user), selectinload(Report.order)).order_by(Report.created_at.desc(), Report.id.desc())
    if bot_id:
        stmt = stmt.where(Report.bot_id == bot_id)
    if status:
        stmt = stmt.where(Report.status == status)
    reports = list((await session.execute(stmt)).scalars())
    bots, bots_by_id = await bot_map(session)
    return admin_template(request, "reports.html", {"admin_username": admin_username, "reports": reports, "bots": bots, "bot_map": bots_by_id, "bot_id": bot_id, "status": status})


@router.get("/reports/preview-html", response_class=HTMLResponse)
async def preview_report_html(request: Request, bot_id: int = 0, product_code: str = "finance_report", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `preview_report_html` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bots, _ = await bot_map(session)
    selected_bot = await get_bot_or_404(session, bot_id or (bots[0].id if bots else 0))
    if product_code not in PROMPT_CODES:
        product_code = "finance_report"
    setting = await ReportSettingsService(session).get_or_create(selected_bot.id)
    title = "Пример · " + PRODUCT_TITLES.get(product_code, product_code)
    profile = demo_profile(product_code)
    content, chart_data = await demo_report_content(product_code, profile)
    html = ReportRenderer().render_html(
        bot=selected_bot,
        product_code=product_code,
        title=title,
        content_text=content,
        profile=profile,
        chart_data=chart_data,
        report_settings=setting,
    )
    return HTMLResponse(html)


@router.get("/reports/preview-pdf")
async def preview_report_pdf(request: Request, bot_id: int = 0, product_code: str = "finance_report", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `preview_report_pdf` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bots, _ = await bot_map(session)
    selected_bot = await get_bot_or_404(session, bot_id or (bots[0].id if bots else 0))
    if product_code not in PROMPT_CODES:
        product_code = "finance_report"
    setting = await ReportSettingsService(session).get_or_create(selected_bot.id)
    title = "Пример · " + PRODUCT_TITLES.get(product_code, product_code)
    profile = demo_profile(product_code)
    content, chart_data = await demo_report_content(product_code, profile)
    path = await ReportRenderer().render_pdf(
        bot=selected_bot,
        product_code=product_code,
        title=title,
        content_text=content,
        profile=profile,
        chart_data=chart_data,
        report_id=f"preview_{selected_bot.id}_{product_code}",
        report_settings=setting,
    )
    return FileResponse(path, media_type="application/pdf", filename=f"preview_bot_{selected_bot.id}_{product_code}.pdf")


@router.get("/reports/{report_id}", response_class=HTMLResponse)
async def report_detail(report_id: int, request: Request, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `report_detail` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    report = (await session.execute(select(Report).options(selectinload(Report.user), selectinload(Report.order)).where(Report.id == report_id))).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    ai_generation = (await session.execute(select(AIGeneration).where(AIGeneration.report_id == report.id).order_by(AIGeneration.created_at.desc(), AIGeneration.id.desc()).limit(1))).scalars().first()
    return admin_template(request, "report_detail.html", {
        "admin_username": admin_username, "report": report, "ai_generation": ai_generation,
        "telegram_statuses": TELEGRAM_DELIVERY_LABELS,
        "pdf_available": _admin_report_file(report) is not None,
        "html_available": _admin_report_file(report, html=True) is not None,
    })




@router.get("/reports/{report_id}/download")
async def report_download(report_id: int, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `report_download` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    report = await session.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return _safe_report_file_response(report, html=False)


@router.get("/reports/{report_id}/html")
async def report_html_download(report_id: int, session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `report_html_download` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    report = await session.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return _safe_report_file_response(report, html=True)


@router.post("/reports/{report_id}/resend")
async def resend_report(report_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `resend_report` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    report = await session.get(Report, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    result = await TelegramDeliveryService(session).resend_report(report.id)
    await log_admin_action(session, admin_username=admin_username, action="resend_report", entity_type="report", entity_id=report.id, bot_id=report.bot_id, request=request)
    await session.commit()
    if result.ok:
        add_flash(request, "Тестовая отправка выполнена." if result.simulated else "Отчёт отправлен.", "success")
    elif result.waiting_for_delivery:
        add_flash(request, "Отправкой занимается очередь Telegram.", "info")
    else:
        add_flash(request, "Отчёт сейчас недоступен для отправки.", "danger")
    return RedirectResponse("/admin/reports", status_code=303)


@router.post("/reports/{report_id}/regenerate")
async def regenerate_report(report_id: int, request: Request, csrf_token: str = Form(""), session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `regenerate_report` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    require_csrf(request, csrf_token)
    if not settings.is_dev_mode:
        raise HTTPException(status_code=403, detail="Manual regeneration is available only in dev/admin mode")
    report = await session.get(Report, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    order = await OrderRepository(session).get_with_details(report.order_id, for_update=True)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user and order.user.is_anonymized:
        raise HTTPException(409, "Данные для отчёта удалены.")
    if order.status == "refunded":
        raise HTTPException(status_code=409, detail="Платёж возвращён.")
    report.status = "regenerating"
    report.pdf_file_path = None
    generated = await ReportGenerationService(session).generate_for_order(order=order, create_pdf=True)
    await log_admin_action(session, admin_username=admin_username, action="regenerate_report", entity_type="report", entity_id=report.id, bot_id=report.bot_id, payload={"generated_report_id": generated.id}, request=request)
    await session.commit()
    add_flash(request, "Отчёт регенерирован.", "success")
    return RedirectResponse(f"/admin/reports/{report_id}", status_code=303)




@router.get("/logs", response_class=HTMLResponse)
async def logs_page(request: Request, bot_id: int = 0, action: str = "", session: AsyncSession = Depends(get_session), admin_username: str = Depends(require_admin)):
    """Русский комментарий: функция `logs_page` в `app/admin_panel/routes.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    stmt = select(AdminLog).order_by(AdminLog.created_at.desc(), AdminLog.id.desc()).limit(300)
    if bot_id:
        stmt = stmt.where(AdminLog.bot_id == bot_id)
    if action:
        stmt = stmt.where(AdminLog.action == action)
    logs = list((await session.execute(stmt)).scalars())
    bots, bots_by_id = await bot_map(session)
    actions = list((await session.execute(select(AdminLog.action).distinct().order_by(AdminLog.action))).scalars())
    return admin_template(request, "logs.html", {"admin_username": admin_username, "logs": logs, "bots": bots, "bot_map": bots_by_id, "bot_id": bot_id, "action": action, "actions": actions})
