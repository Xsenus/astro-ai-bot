"""Русский комментарий: модуль `app/models/report.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.bot import Bot
    from app.models.order import Order
    from app.models.user import User


class Report(Base):
    """Русский комментарий: класс `Report` в `app/models/report.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("order_id", name="uq_reports_order_id"),
        Index(
            "ix_reports_telegram_pdf_retry", "telegram_pdf_retry_at", "id",
            postgresql_where=text("telegram_pdf_delivery = 'pending' AND status = 'ready'"),
            sqlite_where=text("telegram_pdf_delivery = 'pending' AND status = 'ready'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_code: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    pdf_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    telegram_pdf_delivery: Mapped[str | None] = mapped_column(String(24), nullable=True)
    telegram_pdf_attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    telegram_pdf_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    chart_data: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    ai_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quality_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quality_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quality_warnings: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    quality_errors: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    bot: Mapped["Bot"] = relationship(back_populates="reports")
    order: Mapped["Order"] = relationship(back_populates="reports")
    user: Mapped["User"] = relationship(back_populates="reports")
    ai_generations: Mapped[list["AIGeneration"]] = relationship(back_populates="report")


class ReportReadingBookmark(Base):
    """Закладка владельца на главу или дом карты сохранённого отчёта."""

    __tablename__ = "report_reading_bookmarks"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    chapter_key: Mapped[str] = mapped_column(String(24), primary_key=True)


class ReportReadingPosition(Base):
    """Хранит последнюю открытую владельцем главу отчёта."""

    __tablename__ = "report_reading_positions"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    chapter_key: Mapped[str] = mapped_column(String(24), nullable=False)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReportReadingActivity(Base):
    """Хранит первое открытие читалки и первый возврат в пределах недели."""

    __tablename__ = "report_reading_activity"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    first_opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    week_return_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReportFirstStepFeedback(Base):
    """Хранит текущий ответ владельца о начале работы с отчётом."""

    __tablename__ = "report_first_step_feedback"
    __table_args__ = (CheckConstraint("answer IN ('found', 'example', 'find')", name="report_first_step_answer"),)

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    answer: Mapped[str] = mapped_column(String(12), nullable=False)


class AIGeneration(Base):
    """Русский комментарий: класс `AIGeneration` в `app/models/report.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "ai_generations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, index=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="mock")
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created")
    generation_source: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    cache_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    cached_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_id: Mapped[int | None] = mapped_column(ForeignKey("prompts.id", ondelete="SET NULL"), nullable=True, index=True)
    prompt_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_estimate: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    prompt_input: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quality_warnings: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    quality_errors: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    input_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    bot: Mapped["Bot"] = relationship(back_populates="ai_generations")
    report: Mapped["Report | None"] = relationship(back_populates="ai_generations")
