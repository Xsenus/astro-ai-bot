"""Русский комментарий: модуль `app/services/payments/prodamus_provider.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import logging
from decimal import Decimal
from urllib.parse import urlencode

from app.config import settings as app_settings
from app.services.payments.base import PaymentCreateRequest, PaymentProvider, PaymentProviderResult, PaymentWebhookEvent
from app.services.payments.security import hmac_sha256_hex, lowercase_headers, secure_compare

logger = logging.getLogger(__name__)


class ProdamusProvider(PaymentProvider):
    """Русский комментарий: класс `ProdamusProvider` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider_name = "prodamus"

    async def create_payment(self, request: PaymentCreateRequest, settings: dict) -> PaymentProviderResult:
        """Русский комментарий: функция `create_payment` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        test_mode = bool(settings.get("test_mode", app_settings.prodamus_test_mode))
        page_url = str(settings.get("payment_page_url") or "https://demo.payform.ru/").rstrip("/") + "/"
        provider_payment_id = f"prodamus_order_{request.order_id}"
        params: dict[str, object] = {
            "order_id": str(request.order_id),
            "customer_extra": request.description,
            "do": "pay",
            "urlReturn": request.return_url or settings.get("return_url") or app_settings.base_url,
            "urlSuccess": request.return_url or settings.get("return_url") or app_settings.base_url,
            "products[0][name]": request.description,
            "products[0][price]": _money(request.amount),
            "products[0][quantity]": "1",
            "metadata_bot_id": str(request.bot_id),
            "metadata_order_id": str(request.order_id),
            "metadata_user_id": str(request.user_id or ""),
            "metadata_product_code": str(request.product_code or ""),
        }
        secret_key = str(settings.get("secret_key") or "")
        if secret_key:
            params["signature"] = self.create_signature(params, secret_key)
        payment_url = f"{page_url}?{urlencode(params)}"
        if test_mode and not app_settings.allow_live_payment_calls:
            logger.info("Prodamus sandbox simulation used for order_id=%s bot_id=%s", request.order_id, request.bot_id)
        return PaymentProviderResult(
            provider=self.provider_name,
            provider_payment_id=provider_payment_id,
            status="pending",
            payment_url=payment_url,
            amount=Decimal(request.amount),
            currency=request.currency,
            raw_payload={
                "simulation": bool(test_mode and not app_settings.allow_live_payment_calls),
                "test_mode": test_mode,
                "payment_page_url": page_url,
                "payment_url_params": _safe_payload(params),
            },
        )

    def create_signature(self, payload: dict, secret_key: str) -> str:
        """Русский комментарий: функция `create_signature` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        payload_for_sign = {key: value for key, value in payload.items() if str(key).lower() not in {"signature", "sign"}}
        return hmac_sha256_hex(payload_for_sign, secret_key, escape_slashes=True)

    async def verify_webhook_signature(self, payload: dict, headers: dict[str, str], settings: dict) -> bool:
        """Русский комментарий: функция `verify_webhook_signature` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        secret = str(settings.get("webhook_secret") or settings.get("secret_key") or "")
        if not secret:
            return bool(settings.get("test_mode", True))
        normalized_headers = lowercase_headers(headers)
        received = normalized_headers.get("sign") or normalized_headers.get("x-prodamus-signature") or str(payload.get("signature") or "")
        expected = self.create_signature(payload, secret)
        return secure_compare(received, expected)

    async def parse_webhook(self, payload: dict, headers: dict[str, str], settings: dict) -> PaymentWebhookEvent:
        """Русский комментарий: функция `parse_webhook` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        verified = await self.verify_webhook_signature(payload, headers, settings)
        order_id = _int_or_none(payload.get("order_id") or payload.get("metadata_order_id"))
        provider_payment_id = str(
            payload.get("provider_payment_id")
            or payload.get("payment_id")
            or payload.get("transaction_id")
            or (f"prodamus_order_{order_id}" if order_id else "")
        )
        status = self.normalize_status(str(payload.get("status") or payload.get("payment_status") or payload.get("do") or "succeeded"))
        return PaymentWebhookEvent(
            provider=self.provider_name,
            provider_payment_id=provider_payment_id,
            status=status,
            raw_payload=payload,
            bot_id=_int_or_none(payload.get("bot_id") or payload.get("metadata_bot_id")),
            order_id=order_id,
            user_id=_int_or_none(payload.get("user_id") or payload.get("metadata_user_id")),
            product_code=payload.get("product_code") or payload.get("metadata_product_code"),
            amount=_decimal_or_none(payload.get("amount") or payload.get("sum") or payload.get("payment_amount")),
            currency=payload.get("currency") or payload.get("payment_currency") or "RUB",
            event_id=str(payload.get("notification_id") or payload.get("payment_id") or provider_payment_id),
            signature_verified=verified,
        )

    def normalize_status(self, provider_status: str | None) -> str:
        """Русский комментарий: функция `normalize_status` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        status = (provider_status or "pending").lower().strip()
        if status in {"pay", "paid", "success", "succeeded", "completed"}:
            return "succeeded"
        if status in {"cancel", "cancelled", "canceled"}:
            return "cancelled"
        if status in {"fail", "failed", "error", "expired"}:
            return "failed"
        return super().normalize_status(status)


def _money(value: Decimal) -> str:
    """Русский комментарий: функция `_money` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return f"{Decimal(value):.2f}"


def _safe_payload(payload: dict[str, object]) -> dict[str, object]:
    """Русский комментарий: функция `_safe_payload` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    safe = {}
    for key, value in payload.items():
        if "secret" in str(key).lower():
            safe[key] = "***"
        else:
            safe[key] = value
    return safe


def _int_or_none(value: object) -> int | None:
    """Русский комментарий: функция `_int_or_none` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _decimal_or_none(value: object) -> Decimal | None:
    """Русский комментарий: функция `_decimal_or_none` в `app/services/payments/prodamus_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except Exception:
        return None
