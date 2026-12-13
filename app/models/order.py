"""Русский комментарий: модуль `app/models/order.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.birth_profile import BirthProfile
    from app.models.bot import Bot
    from app.models.payment import Payment
    from app.models.product import Product
    from app.models.report import Report
    from app.models.user import User


class Order(Base):
    """Русский комментарий: класс `Order` в `app/models/order.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, index=True)
    report_language: Mapped[str | None] = mapped_column(String(2), nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    birth_profile_id: Mapped[int | None] = mapped_column(ForeignKey("birth_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    partner_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("birth_profiles.id", name="fk_orders_partner_profile", ondelete="SET NULL"), nullable=True, index=True,
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="awaiting_payment", index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="RUB")
    web_request_key: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    web_payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    web_payment_test: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    cover_theme: Mapped[str | None] = mapped_column(String(24), nullable=True)
    finance_focus: Mapped[str | None] = mapped_column(String(24), nullable=True)
    finance_trial: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"), nullable=True,
    )
    # Сохраняем исходный номер после удаления пробы, чтобы отчёт не подставил другую запись.
    source_trial_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    child_focus: Mapped[str | None] = mapped_column(String(24), nullable=True)
    terms_accepted_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    solar_options: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    bot: Mapped["Bot"] = relationship(back_populates="orders")
    user: Mapped["User"] = relationship(back_populates="orders")
    birth_profile: Mapped["BirthProfile | None"] = relationship(back_populates="orders", foreign_keys=[birth_profile_id])
    partner_profile: Mapped["BirthProfile | None"] = relationship(foreign_keys=[partner_profile_id])
    product: Mapped["Product"] = relationship(back_populates="orders")
    payments: Mapped[list["Payment"]] = relationship(back_populates="order")
    reports: Mapped[list["Report"]] = relationship(back_populates="order")
