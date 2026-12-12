"""Русский комментарий: модуль `app/schemas/payments.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class PaymentRead(BaseModel):
    """Русский комментарий: класс `PaymentRead` в `app/schemas/payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    bot_id: int
    order_id: int
    provider: str
    provider_payment_id: str | None
    status: str
    payment_url: str | None
    raw_payload: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
