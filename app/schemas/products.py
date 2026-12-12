"""Русский комментарий: модуль `app/schemas/products.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class ProductCreate(BaseModel):
    """Русский комментарий: класс `ProductCreate` в `app/schemas/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot_id: int | None = None
    code: str
    title: str
    description: str | None = None
    price: Decimal
    currency: str = "RUB"
    is_active: bool = True
    sort_order: int = 100


class ProductRead(ProductCreate):
    """Русский комментарий: класс `ProductRead` в `app/schemas/products.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
