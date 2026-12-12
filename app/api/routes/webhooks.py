"""Русский комментарий: модуль `app/api/routes/webhooks.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.services.payments.processing import PaymentProcessingError, PaymentProcessingService
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.cryptopay import CryptoPayProvider
from app.services.payments.telegram_stars_provider import unpack_invoice_identity
from app.services.payments.yoomoney import YooMoneyProvider
from app.services.telegram_delivery import TelegramDeliveryService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = logging.getLogger(__name__)


@router.post("/payments/{provider}")
async def payment_webhook_without_bot(provider: str, request: Request, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `payment_webhook_without_bot` в `app/api/routes/webhooks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payload = await _request_payload(request)
    bot_id = _infer_bot_id(provider, payload)
    if bot_id is None:
        raise HTTPException(status_code=400, detail="bot_id could not be inferred from webhook payload")
    return await _handle_payment_webhook(provider=provider, bot_id=bot_id, payload=payload, request=request, session=session)


@router.post("/payments/{provider}/{bot_id}")
async def payment_webhook(provider: str, bot_id: int, request: Request, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `payment_webhook` в `app/api/routes/webhooks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payload = await _request_payload(request)
    return await _handle_payment_webhook(provider=provider, bot_id=bot_id, payload=payload, request=request, session=session)


@router.post("/telegram-stars")
async def telegram_stars_webhook(request: Request, session: AsyncSession = Depends(get_session)):
    """Русский комментарий: функция `telegram_stars_webhook` в `app/api/routes/webhooks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payload = await _request_payload(request)
    bot_id = _infer_bot_id("telegram_stars", payload)
    if bot_id is None:
        raise HTTPException(status_code=400, detail="bot_id could not be inferred from Telegram Stars payload")
    return await _handle_payment_webhook(provider="telegram_stars", bot_id=bot_id, payload=payload, request=request, session=session)


async def _handle_payment_webhook(provider: str, bot_id: int, payload: dict[str, Any], request: Request, session: AsyncSession):
    """Русский комментарий: функция `_handle_payment_webhook` в `app/api/routes/webhooks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    manager = PaymentProviderManager(session)
    try:
        provider_obj, setting, provider_settings = await manager.get_provider_settings(bot_id=bot_id, provider=provider)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if provider_obj.provider_name == "telegram_stars" and (
        settings.app_env != "test"
        or settings.allow_live_payment_calls
        or settings.allow_live_telegram_calls
        or not provider_settings.get("test_mode")
    ):
        raise HTTPException(status_code=403, detail="Stars events require authenticated Telegram updates")
    headers = {key: value for key, value in request.headers.items()}
    try:
        if isinstance(provider_obj, YooMoneyProvider):
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/x-www-form-urlencoded":
                raise HTTPException(status_code=415, detail="YooMoney notification must be a form")
            form = await request.form()
            if len(form.multi_items()) != len(form):
                raise HTTPException(status_code=400, detail="Duplicate notification fields")
        if isinstance(provider_obj, CryptoPayProvider):
            if "application/json" not in request.headers.get("content-type", "").lower():
                raise HTTPException(status_code=415, detail="Crypto Pay notification must be JSON")
            event = await provider_obj.parse_webhook(payload, headers, provider_settings, raw_body=await request.body())
        else:
            event = await provider_obj.parse_webhook(payload, headers, provider_settings)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not event.signature_verified:
        raise HTTPException(status_code=403, detail="Invalid webhook signature")
    if event.bot_id is not None and event.bot_id != bot_id:
        raise HTTPException(status_code=400, detail="Webhook bot_id mismatch")
    try:
        result = await PaymentProcessingService(session).process_event(event, send_to_telegram=False, defer_delivery=True)
        if result.report and not result.order.web_payment_method:
            await TelegramDeliveryService(session).complete_paid_report(
                result.report, first_confirmation=not result.duplicate,
            )
        else:
            await session.commit()
    except PaymentProcessingError as exc:
        await session.rollback()
        detail = str(exc)
        if "not found" in detail.lower():
            raise HTTPException(status_code=404, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc
    except Exception as exc:  # noqa: BLE001 - safe public error, detailed server log
        await session.rollback()
        logger.exception("Payment webhook processing failed provider=%s bot_id=%s", provider, bot_id)
        raise HTTPException(status_code=500, detail="Payment webhook processing failed") from exc
    return {
        "status": "ok",
        "provider": provider,
        "bot_id": bot_id,
        "payment_id": result.payment.id,
        "payment_status": result.payment.status,
        "order_id": result.order.id,
        "order_status": result.order.status,
        "report_id": result.report.id if result.report else None,
        "duplicate": result.duplicate,
    }


async def _request_payload(request: Request) -> dict[str, Any]:
    """Русский комментарий: функция `_request_payload` в `app/api/routes/webhooks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        data = await request.json()
        return data if isinstance(data, dict) else {"payload": data}
    if "form" in content_type or "multipart" in content_type:
        form = await request.form()
        return {str(key): value for key, value in form.multi_items()}
    body = await request.body()
    if not body:
        return {}
    try:
        decoded = json.loads(body.decode("utf-8"))
        return decoded if isinstance(decoded, dict) else {"payload": decoded}
    except json.JSONDecodeError:
        return {"raw_body": body.decode("utf-8", errors="replace")}


def _infer_bot_id(provider: str, payload: dict[str, Any]) -> int | None:
    """Русский комментарий: функция `_infer_bot_id` в `app/api/routes/webhooks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if provider == "yookassa":
        obj = payload.get("object") if isinstance(payload.get("object"), dict) else payload
        metadata = obj.get("metadata") if isinstance(obj.get("metadata"), dict) else {}
        return _int_or_none(metadata.get("bot_id") or payload.get("bot_id"))
    if provider == "prodamus":
        return _int_or_none(payload.get("bot_id") or payload.get("metadata_bot_id"))
    if provider in {"telegram_stars", "telegram-stars"}:
        successful = payload.get("successful_payment")
        if not isinstance(successful, dict):
            message = payload.get("message") if isinstance(payload.get("message"), dict) else {}
            successful = message.get("successful_payment") if isinstance(message.get("successful_payment"), dict) else {}
        invoice_payload = str((successful or {}).get("invoice_payload") or "")
        try:
            parts = invoice_payload.split(":")
            if len(parts) != 3:
                return None
            return _int_or_none(unpack_invoice_identity(parts[1]).get("bot_id"))
        except Exception:
            return None
    return _int_or_none(payload.get("bot_id"))


def _int_or_none(value: object) -> int | None:
    """Русский комментарий: функция `_int_or_none` в `app/api/routes/webhooks.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
