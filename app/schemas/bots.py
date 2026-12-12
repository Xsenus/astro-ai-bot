"""Русский комментарий: модуль `app/schemas/bots.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BotBase(BaseModel):
    """Русский комментарий: класс `BotBase` в `app/schemas/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    name: str
    slug: str
    telegram_username: str | None = None
    status: str = "inactive"
    default_language: str = "ru"
    brand_name: str
    brand_primary_color: str = "#7C3AED"
    brand_secondary_color: str = "#F5D0FE"
    logo_file_path: str | None = None
    support_url: str | None = None
    welcome_text: str | None = None
    privacy_url: str | None = None
    terms_url: str | None = None


class BotCreate(BotBase):
    """Русский комментарий: класс `BotCreate` в `app/schemas/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    telegram_token: str | None = None


class BotUpdate(BaseModel):
    """Русский комментарий: класс `BotUpdate` в `app/schemas/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    name: str | None = None
    telegram_token: str | None = None
    telegram_username: str | None = None
    status: str | None = None
    default_language: str | None = None
    brand_name: str | None = None
    brand_primary_color: str | None = None
    brand_secondary_color: str | None = None
    logo_file_path: str | None = None
    support_url: str | None = None
    welcome_text: str | None = None
    privacy_url: str | None = None
    terms_url: str | None = None


class BotRead(BotBase):
    """Русский комментарий: класс `BotRead` в `app/schemas/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class BotPaymentSettingRead(BaseModel):
    """Русский комментарий: класс `BotPaymentSettingRead` в `app/schemas/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    bot_id: int
    provider: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class BotReportSettingRead(BaseModel):
    """Русский комментарий: класс `BotReportSettingRead` в `app/schemas/bots.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    bot_id: int
    pdf_theme: str
    primary_color: str
    secondary_color: str
    logo_file_path: str | None
    footer_text: str | None
    disclaimer_text: str | None
    created_at: datetime
    updated_at: datetime
