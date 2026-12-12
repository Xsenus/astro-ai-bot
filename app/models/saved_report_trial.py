"""Сохранённая бесплатная проба отделена от заказов и платежей."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SavedReportTrial(Base):
    """Хранит увиденное упражнение и заметку владельца."""

    __tablename__ = "saved_report_trials"
    __table_args__ = (
        UniqueConstraint("user_id", "fingerprint", name="uq_saved_report_trial_fingerprint"),
        Index("ix_saved_report_trials_user_id_id", "user_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    profile_id: Mapped[int] = mapped_column(ForeignKey("birth_profiles.id", ondelete="CASCADE"))
    partner_id: Mapped[int | None] = mapped_column(ForeignKey("birth_profiles.id", ondelete="CASCADE"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[dict] = mapped_column(JSON)
    text: Mapped[str] = mapped_column(String(600))
    revision: Mapped[str] = mapped_column(String(32))
    review_on: Mapped[date | None] = mapped_column(Date)
    review_text: Mapped[str | None] = mapped_column(String(600))
    review_calendar_sequence: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    review_calendar_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SavedTrialReminder(Base):
    """Хранит отдельное согласие и единственную попытку для каждой даты сверки."""

    __tablename__ = "saved_trial_reminders"
    __table_args__ = (Index("ix_saved_trial_reminders_due", "review_on", "attempted_at"),)

    trial_id: Mapped[int] = mapped_column(ForeignKey("saved_report_trials.id", ondelete="CASCADE"), primary_key=True)
    review_on: Mapped[date] = mapped_column(Date, primary_key=True)
    timezone: Mapped[str | None] = mapped_column(String(64))
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
