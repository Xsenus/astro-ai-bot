"""Русский комментарий: модуль `app/models/prompt.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.bot import Bot


class Prompt(Base):
    """Русский комментарий: класс `Prompt` в `app/models/prompt.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "prompts"
    __table_args__ = (UniqueConstraint("bot_id", "code", "version", name="uq_prompts_bot_code_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int | None] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=True, index=True)
    code: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    user_prompt_template: Mapped[str] = mapped_column(Text, nullable=False)
    safety_rules: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_structure: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    bot: Mapped["Bot | None"] = relationship(back_populates="prompts")
