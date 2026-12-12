"""Русский комментарий: модуль `app/schemas/users.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserRead(BaseModel):
    """Русский комментарий: класс `UserRead` в `app/schemas/users.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    bot_id: int
    telegram_id: int | None
    username: str | None
    first_name: str | None
    last_name: str | None
    created_at: datetime
    updated_at: datetime
