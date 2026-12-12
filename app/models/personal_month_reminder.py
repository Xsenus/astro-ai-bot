"""Согласие на одну сверку бесплатного личного месяца."""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PersonalMonthReminder(Base):
    """Хранит согласие и одну попытку доставки за выбранный месяц анкеты."""

    __tablename__ = "personal_month_reminders"

    birth_profile_id: Mapped[int] = mapped_column(ForeignKey("birth_profiles.id", ondelete="CASCADE"), primary_key=True)
    review_on: Mapped[date] = mapped_column(Date, primary_key=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
