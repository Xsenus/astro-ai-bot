"""Русский комментарий: модуль `app/schemas/reports.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ReportRead(BaseModel):
    """Русский комментарий: класс `ReportRead` в `app/schemas/reports.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    bot_id: int
    order_id: int
    user_id: int
    product_code: str
    status: str
    title: str
    content_text: str | None
    pdf_file_path: str | None
    ai_model: str | None
    prompt_version: str | None
    quality_status: str | None = None
    quality_score: int | None = None
    quality_warnings: list[str] | None = None
    quality_errors: list[str] | None = None
    created_at: datetime
    updated_at: datetime
