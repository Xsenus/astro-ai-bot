"""Русский комментарий: модуль `app/models/bot.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.admin_log import AdminLog
    from app.models.birth_profile import BirthProfile
    from app.models.order import Order
    from app.models.payment import Payment
    from app.models.product import Product
    from app.models.promocode import Promocode
    from app.models.prompt import Prompt
    from app.models.report import AIGeneration, Report
    from app.models.user import User


class Bot(Base):
    """Русский комментарий: класс `Bot` в `app/models/bot.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "bots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    telegram_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    telegram_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="inactive", index=True)
    default_language: Mapped[str] = mapped_column(String(16), nullable=False, default="ru")
    brand_name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand_primary_color: Mapped[str] = mapped_column(String(32), nullable=False, default="#7C3AED")
    brand_secondary_color: Mapped[str] = mapped_column(String(32), nullable=False, default="#F5D0FE")
    logo_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    support_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    welcome_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    privacy_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    terms_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    settings: Mapped[list["BotSetting"]] = relationship(back_populates="bot", cascade="all, delete-orphan")
    payment_settings: Mapped[list["BotPaymentSetting"]] = relationship(back_populates="bot", cascade="all, delete-orphan")
    report_settings: Mapped["BotReportSetting | None"] = relationship(back_populates="bot", cascade="all, delete-orphan")
    users: Mapped[list["User"]] = relationship(back_populates="bot")
    birth_profiles: Mapped[list["BirthProfile"]] = relationship(back_populates="bot")
    products: Mapped[list["Product"]] = relationship(back_populates="bot")
    orders: Mapped[list["Order"]] = relationship(back_populates="bot")
    payments: Mapped[list["Payment"]] = relationship(back_populates="bot")
    reports: Mapped[list["Report"]] = relationship(back_populates="bot")
    ai_generations: Mapped[list["AIGeneration"]] = relationship(back_populates="bot")
    prompts: Mapped[list["Prompt"]] = relationship(back_populates="bot")
    admin_logs: Mapped[list["AdminLog"]] = relationship(back_populates="bot")
    promocodes: Mapped[list["Promocode"]] = relationship(back_populates="bot")


class BotSetting(Base):
    """Русский комментарий: класс `BotSetting` в `app/models/bot.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "bot_settings"
    __table_args__ = (UniqueConstraint("bot_id", "key", name="uq_bot_settings_bot_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(120), nullable=False)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    bot: Mapped["Bot"] = relationship(back_populates="settings")


class BotPaymentSetting(Base):
    """Русский комментарий: класс `BotPaymentSetting` в `app/models/bot.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "bot_payment_settings"
    __table_args__ = (UniqueConstraint("bot_id", "provider", name="uq_bot_payment_settings_bot_provider"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    settings_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    bot: Mapped["Bot"] = relationship(back_populates="payment_settings")


class BotReportSetting(Base):
    """Русский комментарий: класс `BotReportSetting` в `app/models/bot.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "bot_report_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    pdf_theme: Mapped[str] = mapped_column(String(64), nullable=False, default="cosmic_luxury")
    primary_color: Mapped[str] = mapped_column(String(32), nullable=False, default="#7C3AED")
    secondary_color: Mapped[str] = mapped_column(String(32), nullable=False, default="#F5D0FE")
    logo_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    footer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    disclaimer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cover_subtitle: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    support_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    bot: Mapped["Bot"] = relationship(back_populates="report_settings")
