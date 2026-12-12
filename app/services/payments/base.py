"""Русский комментарий: модуль `app/services/payments/base.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

NORMALIZED_PAYMENT_STATUSES = {"pending", "succeeded", "failed", "cancelled", "refunded"}


@dataclass(frozen=True)
class PaymentCreateRequest:
    """Русский комментарий: класс `PaymentCreateRequest` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot_id: int
    order_id: int
    amount: Decimal
    currency: str
    description: str
    return_url: str | None = None
    metadata: dict[str, Any] | None = None
    user_id: int | None = None
    product_code: str | None = None
    idempotence_key: str | None = None


@dataclass(frozen=True)
class PaymentProviderResult:
    """Русский комментарий: класс `PaymentProviderResult` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider: str
    provider_payment_id: str
    status: str
    payment_url: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None


# Backward-compatible alias used by Stage 2/3 code and tests.
PaymentCreateResult = PaymentProviderResult


@dataclass(frozen=True)
class PaymentWebhookEvent:
    """Русский комментарий: класс `PaymentWebhookEvent` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider: str
    provider_payment_id: str
    status: str
    raw_payload: dict[str, Any]
    bot_id: int | None = None
    order_id: int | None = None
    user_id: int | None = None
    product_code: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    event_id: str | None = None
    signature_verified: bool = False
    payment_method: str | None = None
    test_mode: bool | None = None


# Backward-compatible alias with the old smaller shape.
WebhookResult = PaymentWebhookEvent


@dataclass(frozen=True)
class PaymentRefundResult:
    """Русский комментарий: класс `PaymentRefundResult` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider: str
    provider_payment_id: str
    status: str
    amount: Decimal | None = None
    currency: str | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None


class PaymentProvider(ABC):
    """Русский комментарий: класс `PaymentProvider` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider_name: str

    @abstractmethod
    async def create_payment(self, request: PaymentCreateRequest, settings: dict[str, Any]) -> PaymentProviderResult:
        """Русский комментарий: функция `create_payment` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise NotImplementedError

    async def check_payment(self, provider_payment_id: str, settings: dict[str, Any]) -> PaymentProviderResult:
        """Русский комментарий: функция `check_payment` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return PaymentProviderResult(
            provider=self.provider_name,
            provider_payment_id=provider_payment_id,
            status="pending",
            raw_payload={"provider_payment_id": provider_payment_id, "sandbox_check": True},
        )

    @abstractmethod
    async def parse_webhook(
        self,
        payload: dict[str, Any],
        headers: dict[str, str],
        settings: dict[str, Any],
    ) -> PaymentWebhookEvent:
        """Русский комментарий: функция `parse_webhook` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        raise NotImplementedError

    async def verify_webhook_signature(
        self,
        payload: dict[str, Any],
        headers: dict[str, str],
        settings: dict[str, Any],
    ) -> bool:
        """Русский комментарий: функция `verify_webhook_signature` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return True

    async def refund_payment(
        self,
        provider_payment_id: str,
        amount: Decimal,
        settings: dict[str, Any],
    ) -> PaymentRefundResult:
        """Русский комментарий: функция `refund_payment` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return PaymentRefundResult(
            provider=self.provider_name,
            provider_payment_id=provider_payment_id,
            status="refunded",
            amount=amount,
            raw_payload={"sandbox_refund": True, "provider_payment_id": provider_payment_id},
        )

    def normalize_status(self, provider_status: str | None) -> str:
        """Русский комментарий: функция `normalize_status` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        normalized = (provider_status or "pending").lower().strip()
        if normalized in NORMALIZED_PAYMENT_STATUSES:
            return normalized
        if normalized in {"paid", "success", "successful", "done", "completed", "payment.succeeded"}:
            return "succeeded"
        if normalized in {"cancelled", "canceled", "payment.canceled"}:
            return "cancelled"
        if normalized in {"fail", "error", "declined", "expired"}:
            return "failed"
        if normalized in {"refund", "refund.succeeded"}:
            return "refunded"
        return "pending"

    def get_public_payment_url(self, payment: Any) -> str | None:
        """Русский комментарий: функция `get_public_payment_url` в `app/services/payments/base.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return getattr(payment, "payment_url", None)
