"""Русский комментарий: модуль `app/schemas/orders.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class OrderCreate(BaseModel):
    """Русский комментарий: класс `OrderCreate` в `app/schemas/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot_id: int
    user_id: int
    birth_profile_id: int | None = None
    product_id: int
    amount: Decimal | None = None
    currency: str = "RUB"


class OrderRead(BaseModel):
    """Русский комментарий: класс `OrderRead` в `app/schemas/orders.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    bot_id: int
    user_id: int
    birth_profile_id: int | None
    product_id: int
    status: str
    amount: Decimal
    currency: str
    created_at: datetime
    paid_at: datetime | None
    completed_at: datetime | None
    solar_options: dict | None = None
    cover_theme: str | None = None
    partner_profile_id: int | None = None
