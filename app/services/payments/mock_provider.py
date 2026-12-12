"""Русский комментарий: модуль `app/services/payments/mock_provider.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from app.config import settings as app_settings
from app.services.payments.base import PaymentCreateRequest, PaymentProvider, PaymentProviderResult, PaymentWebhookEvent


class MockPaymentProvider(PaymentProvider):
    """Русский комментарий: класс `MockPaymentProvider` в `app/services/payments/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider_name = "mock"

    async def create_payment(self, request: PaymentCreateRequest, settings: dict) -> PaymentProviderResult:
        """Русский комментарий: функция `create_payment` в `app/services/payments/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        provider_payment_id = f"mock_{uuid4().hex}"
        # PaymentProviderManager replaces the temporary URL with /mock-payments/{payment_id}
        # after the DB row is created, because the payment_id is assigned by the database.
        payment_url = f"{app_settings.base_url}/mock-payments/pending"
        return PaymentProviderResult(
            provider=self.provider_name,
            provider_payment_id=provider_payment_id,
            status="pending",
            payment_url=payment_url,
            amount=Decimal(request.amount),
            currency=request.currency,
            raw_payload={
                "provider": self.provider_name,
                "provider_payment_id": provider_payment_id,
                "bot_id": request.bot_id,
                "order_id": request.order_id,
                "user_id": request.user_id,
                "product_code": request.product_code,
                "amount": str(request.amount),
                "currency": request.currency,
                "mock": True,
            },
        )

    async def parse_webhook(self, payload: dict, headers: dict[str, str], settings: dict) -> PaymentWebhookEvent:
        """Русский комментарий: функция `parse_webhook` в `app/services/payments/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return PaymentWebhookEvent(
            provider=self.provider_name,
            provider_payment_id=str(payload["provider_payment_id"]),
            status=self.normalize_status(str(payload.get("status", "succeeded"))),
            raw_payload=payload,
            bot_id=_int_or_none(payload.get("bot_id")),
            order_id=_int_or_none(payload.get("order_id")),
            user_id=_int_or_none(payload.get("user_id")),
            product_code=payload.get("product_code"),
            amount=_decimal_or_none(payload.get("amount")),
            currency=payload.get("currency"),
            event_id=str(payload.get("event_id") or payload.get("provider_payment_id") or ""),
            signature_verified=True,
        )


def _int_or_none(value: object) -> int | None:
    """Русский комментарий: функция `_int_or_none` в `app/services/payments/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _decimal_or_none(value: object) -> Decimal | None:
    """Русский комментарий: функция `_decimal_or_none` в `app/services/payments/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except Exception:
        return None
