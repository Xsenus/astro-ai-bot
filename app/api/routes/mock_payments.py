"""Русский комментарий: модуль `app/api/routes/mock_payments.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.repositories.payments import PaymentRepository
from app.services.payments.mock_flow import MockPaymentFlowService
from app.services.telegram_delivery import TelegramDeliveryService

router = APIRouter(prefix="/mock-payments", tags=["mock-payments"])


def ensure_mock_payment_routes_enabled() -> None:
    """Русский комментарий: функция `ensure_mock_payment_routes_enabled` в `app/api/routes/mock_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if settings.is_production:
        raise HTTPException(status_code=404, detail="Not found")
    if not (settings.is_dev_mode or settings.staging_smoke_enabled):
        raise HTTPException(status_code=404, detail="Not found")


@router.get("/{payment_id}", response_class=HTMLResponse)
async def mock_payment_page(payment_id: int, request: Request, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `mock_payment_page` в `app/api/routes/mock_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    ensure_mock_payment_routes_enabled()
    payment = await PaymentRepository(session).get(payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.provider != "mock":
        raise HTTPException(status_code=400, detail="This page supports only mock payments")
    status_badge = "Оплачен" if payment.status == "succeeded" else "Ожидает оплаты"
    button = "" if payment.status == "succeeded" else f"""
      <form method="post" action="/mock-payments/{payment.id}/pay">
        <button type="submit">Оплатить тестово</button>
      </form>
    """
    html = f"""
    <!doctype html>
    <html lang="ru"><head><meta charset="utf-8"><title>Mock payment #{payment.id}</title>
    <style>
      body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; background:#F8F5FF; color:#1D1433; padding:40px; }}
      .card {{ max-width:620px; margin:0 auto; background:white; border-radius:24px; padding:28px; box-shadow:0 18px 50px rgba(31,17,74,.12); }}
      .badge {{ display:inline-block; padding:6px 12px; border-radius:999px; background:#EDE9FE; color:#5B21B6; font-weight:800; }}
      button {{ padding:14px 20px; border:0; border-radius:14px; background:#7C3AED; color:white; font-weight:800; cursor:pointer; font-size:16px; }}
      a {{ color:#5B21B6; }}
    </style></head><body><main class="card">
      <h1>Тестовая оплата ASTRO AI</h1>
      <p><span class="badge">{status_badge}</span></p>
      <p>Payment ID: <b>{payment.id}</b></p>
      <p>Order ID: <b>{payment.order_id}</b></p>
      <p>Provider payment ID: <code>{payment.provider_payment_id}</code></p>
      {button}
      <p style="margin-top:24px"><a href="/admin/payments">Вернуться в админку</a></p>
    </main></body></html>
    """
    return HTMLResponse(html)


@router.post("/{payment_id}/pay", response_class=HTMLResponse)
async def mock_payment_pay(payment_id: int, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `mock_payment_pay` в `app/api/routes/mock_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    ensure_mock_payment_routes_enabled()
    payment = await PaymentRepository(session).get(payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    try:
        result = await MockPaymentFlowService(session).succeed(payment_id, send_to_telegram=False)
        await TelegramDeliveryService(session).complete_paid_report(
            result.report, first_confirmation=not result.already_succeeded,
        )
    except Exception as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    pdf_link = f"/admin/reports/{result.report.id}/download" if result.report.pdf_file_path else ""
    repeat = "Повторная оплата обработана идемпотентно — дубль отчёта не создан." if result.already_succeeded else "Отчёт создан."
    html = f"""
    <!doctype html>
    <html lang="ru"><head><meta charset="utf-8"><title>Оплата успешна</title>
    <style>
      body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; background:#F8F5FF; color:#1D1433; padding:40px; }}
      .card {{ max-width:680px; margin:0 auto; background:white; border-radius:24px; padding:28px; box-shadow:0 18px 50px rgba(31,17,74,.12); }}
      a.button {{ display:inline-block; padding:12px 16px; border-radius:14px; background:#7C3AED; color:white; font-weight:800; text-decoration:none; }}
    </style></head><body><main class="card">
      <h1>Оплата получена ✨</h1>
      <p>{repeat}</p>
      <p>Payment #{result.payment.id}, report #{result.report.id}</p>
      {'<p><a class="button" href="' + pdf_link + '">Скачать PDF</a></p>' if pdf_link else '<p>PDF пока не найден.</p>'}
      <p><a href="/admin/reports">Отчёты в админке</a></p>
    </main></body></html>
    """
    return HTMLResponse(html)


@router.get("/{payment_id}/pay")
async def mock_payment_pay_get(payment_id: int):
    """Русский комментарий: функция `mock_payment_pay_get` в `app/api/routes/mock_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    ensure_mock_payment_routes_enabled()
    # A GET shortcut is handy for browser/manual tests; the real state-changing
    # endpoint remains POST and is used by the HTML form.
    return RedirectResponse(f"/mock-payments/{payment_id}", status_code=303)
