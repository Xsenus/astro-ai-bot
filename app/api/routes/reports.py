"""Русский комментарий: модуль `app/api/routes/reports.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.services.admin.auth import require_admin
from app.models.birth_profile import BirthProfile
from app.models.report import Report
from app.repositories.bots import BotRepository
from app.repositories.orders import OrderRepository
from app.repositories.reports import ReportRepository
from app.schemas.reports import ReportRead
from app.services.reports.generation import ReportGenerationService
from app.services.reports.practice_links import report_practice_link
from app.services.reports.renderer import ReportRenderer
from app.services.telegram_delivery import TelegramDeliveryService

router = APIRouter(prefix="/reports", tags=["reports"], dependencies=[Depends(require_admin)])


@router.get("", response_model=list[ReportRead])
async def list_reports(bot_id: int | None = None, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `list_reports` в `app/api/routes/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await ReportRepository(session).list(bot_id=bot_id)


@router.get("/{report_id}", response_model=ReportRead)
async def get_report(report_id: int, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `get_report` в `app/api/routes/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    report = await ReportRepository(session).get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@router.post("/{report_id}/render-pdf")
async def render_report_pdf(report_id: int, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `render_report_pdf` в `app/api/routes/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    report: Report | None = await ReportRepository(session).get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    bot = await BotRepository(session).get(report.bot_id)
    order = await OrderRepository(session).get(report.order_id)
    if not bot or not order:
        raise HTTPException(status_code=404, detail="Bot or order not found")
    if order.status == "refunded":
        raise HTTPException(status_code=409, detail="Платёж возвращён.")
    birth_profile = await session.get(BirthProfile, order.birth_profile_id) if order.birth_profile_id else None
    partner = await session.get(BirthProfile, order.partner_profile_id) if order.partner_profile_id else None
    profile = {
        "name": birth_profile.name if birth_profile else "Клиент",
        "birth_date": birth_profile.birth_date if birth_profile else None,
        "birth_time": birth_profile.birth_time if birth_profile else None,
        "birth_city": birth_profile.birth_city if birth_profile else None,
        "timezone": birth_profile.timezone if birth_profile else None,
        "birth_utc_offset_seconds": birth_profile.birth_utc_offset_seconds if birth_profile else None,
        "partner_name": partner.name if partner else None,
    }
    report_settings = await BotRepository(session).get_report_setting(bot.id)
    path = await ReportRenderer().render_pdf(
        bot=bot,
        product_code=report.product_code,
        title=report.title,
        content_text=report.content_text or "",
        profile=profile,
        chart_data=report.chart_data,
        report_id=report.id,
        report_settings=report_settings,
        visual_theme=order.cover_theme,
        practice_link=report_practice_link(bot, order, report.id),
        generated_at=order.completed_at or report.created_at,
    )
    report.pdf_file_path = str(path)
    report.status = "ready"
    await session.commit()
    return {"pdf_file_path": report.pdf_file_path}


@router.post("/for-order/{order_id}/generate")
async def generate_report_for_order(order_id: int, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `generate_report_for_order` в `app/api/routes/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    report = await ReportGenerationService(session).generate_for_order(order_id, create_pdf=True)
    await session.commit()
    return {"report_id": report.id, "status": report.status, "pdf_file_path": report.pdf_file_path}


@router.post("/{report_id}/resend")
async def resend_report(report_id: int, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `resend_report` в `app/api/routes/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    report = await ReportRepository(session).get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    sent = await TelegramDeliveryService(session).send_report_pdf_from_db_token(report)
    await session.commit()
    return {"report_id": report.id, "sent": sent, "pdf_file_path": report.pdf_file_path}
