"""Русский комментарий: модуль `app/services/payments/telegram_stars_provider.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import base64
import json
import re
from decimal import Decimal

from app.config import settings as app_settings
from app.services.payments.base import PaymentCreateRequest, PaymentProvider, PaymentProviderResult, PaymentWebhookEvent
from app.services.payments.security import hmac_sha256_hex, secure_compare


class TelegramStarsProvider(PaymentProvider):
    """Русский комментарий: класс `TelegramStarsProvider` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider_name = "telegram_stars"
    payload_prefix = "astro-stars"

    async def create_payment(self, request: PaymentCreateRequest, settings: dict) -> PaymentProviderResult:
        """Русский комментарий: функция `create_payment` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        currency = "XTR"
        payload_secret = str(settings.get("payload_secret") or settings.get("webhook_secret") or app_settings.secret_key)
        invoice_payload = self.create_invoice_payload(
            bot_id=request.bot_id,
            order_id=request.order_id,
            user_id=request.user_id,
            product_code=request.product_code,
            amount=request.amount,
            currency=currency,
            secret=payload_secret,
        )
        stars_amount = _stars_amount(request.amount)
        invoice = {
            "title": request.description[:32] or f"ASTRO order #{request.order_id}",
            "description": request.description[:255],
            "payload": invoice_payload,
            "currency": currency,
            "prices": [{"label": request.description[:64] or "ASTRO report", "amount": stars_amount}],
            "provider_token": "",
        }
        return PaymentProviderResult(
            provider=self.provider_name,
            provider_payment_id=invoice_payload,
            status="pending",
            payment_url=None,
            amount=Decimal(stars_amount),
            currency=currency,
            raw_payload={"invoice": invoice, "test_mode": bool(settings.get("test_mode", app_settings.telegram_stars_test_mode))},
        )

    def create_invoice_payload(
        self,
        *,
        bot_id: int,
        order_id: int,
        user_id: int | None,
        product_code: str | None,
        amount: Decimal,
        currency: str,
        secret: str,
    ) -> str:
        """Русский комментарий: функция `create_invoice_payload` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        # Код продукта и сумму храним в заказе. В счёте Telegram лимит в 128 байт.
        packed = f"v2.{bot_id:x}.{order_id:x}.{(user_id or 0):x}"
        return f"{self.payload_prefix}:{packed}:{hmac_sha256_hex(packed, secret)}"

    def parse_invoice_payload(self, invoice_payload: str, secret: str) -> dict:
        """Русский комментарий: функция `parse_invoice_payload` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        parts = str(invoice_payload or "").split(":")
        if len(parts) != 3 or parts[0] != self.payload_prefix:
            raise ValueError("Invalid Telegram Stars payload format")
        packed, signature = parts[1], parts[2]
        expected = hmac_sha256_hex(packed, secret)
        if not secure_compare(signature, expected):
            raise ValueError("Invalid Telegram Stars payload signature")
        return unpack_invoice_identity(packed)

    async def verify_webhook_signature(self, payload: dict, headers: dict[str, str], settings: dict) -> bool:
        """Русский комментарий: функция `verify_webhook_signature` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        try:
            successful = _successful_payment(payload)
            invoice_payload = str(successful.get("invoice_payload") or "")
            secret = str(settings.get("payload_secret") or settings.get("webhook_secret") or app_settings.secret_key)
            self.parse_invoice_payload(invoice_payload, secret)
            return True
        except Exception:
            return False

    async def parse_webhook(self, payload: dict, headers: dict[str, str], settings: dict) -> PaymentWebhookEvent:
        """Русский комментарий: функция `parse_webhook` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        successful = _successful_payment(payload)
        invoice_payload = str(successful.get("invoice_payload") or "")
        secret = str(settings.get("payload_secret") or settings.get("webhook_secret") or app_settings.secret_key)
        data = self.parse_invoice_payload(invoice_payload, secret)
        amount = _decimal_or_none(successful.get("total_amount"))
        currency = str(successful.get("currency") or data.get("currency") or "XTR")
        return PaymentWebhookEvent(
            provider=self.provider_name,
            provider_payment_id=invoice_payload,
            status="succeeded",
            raw_payload=payload,
            bot_id=_int_or_none(data.get("bot_id")),
            order_id=_int_or_none(data.get("order_id")),
            user_id=_int_or_none(data.get("user_id")),
            product_code=data.get("product_code"),
            amount=amount,
            currency=currency,
            event_id=str(successful.get("telegram_payment_charge_id") or successful.get("provider_payment_charge_id") or invoice_payload),
            signature_verified=True,
        )

    def normalize_status(self, provider_status: str | None) -> str:
        """Русский комментарий: функция `normalize_status` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return "succeeded" if provider_status == "successful_payment" else super().normalize_status(provider_status)


def unpack_invoice_identity(packed: str) -> dict:
    """Читает идентификаторы счёта. Проверка подписи выполняется вызывающим кодом."""
    if packed.startswith("v2."):
        if not re.fullmatch(r"v2\.[0-9a-f]+\.[0-9a-f]+\.[0-9a-f]+", packed):
            raise ValueError("Invalid Telegram Stars payload data")
        _, bot_id, order_id, user_id = packed.split(".")
        return {
            "bot_id": int(bot_id, 16), "order_id": int(order_id, 16),
            "user_id": int(user_id, 16) or None, "currency": "XTR",
        }
    padding = "=" * (-len(packed) % 4)
    data = json.loads(base64.urlsafe_b64decode((packed + padding).encode("ascii")))
    if not isinstance(data, dict):
        raise ValueError("Invalid Telegram Stars payload data")
    return data


def _stars_amount(value: Decimal) -> int:
    # Telegram Stars are represented as integer XTR units. Keep at least 1 for
    # positive paid products in sandbox/test mode.
    """Русский комментарий: функция `_stars_amount` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    decimal_value = Decimal(value)
    return max(1, int(decimal_value)) if decimal_value > 0 else 0


def _successful_payment(payload: dict) -> dict:
    """Русский комментарий: функция `_successful_payment` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if isinstance(payload.get("successful_payment"), dict):
        return payload["successful_payment"]
    message = payload.get("message") if isinstance(payload.get("message"), dict) else {}
    if isinstance(message.get("successful_payment"), dict):
        return message["successful_payment"]
    raise ValueError("successful_payment is required")


def _int_or_none(value: object) -> int | None:
    """Русский комментарий: функция `_int_or_none` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _decimal_or_none(value: object) -> Decimal | None:
    """Русский комментарий: функция `_decimal_or_none` в `app/services/payments/telegram_stars_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except Exception:
        return None
