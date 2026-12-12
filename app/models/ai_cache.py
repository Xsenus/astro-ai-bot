"""Русский комментарий: модуль `app/models/ai_cache.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.bot import Bot


class AIReportCache(Base):
    """Русский комментарий: класс `AIReportCache` в `app/models/ai_cache.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Quality-approved report text cache keyed by a privacy-safe HMAC fingerprint."""

    __tablename__ = "ai_report_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, index=True)
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    product_code: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="ru")
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="local_template")
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    strategy_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    quality_status: Mapped[str] = mapped_column(String(64), nullable=False, default="passed")
    quality_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_estimate: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    bot: Mapped["Bot"] = relationship()
