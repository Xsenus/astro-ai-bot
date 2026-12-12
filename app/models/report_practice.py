"""Хранит расписание, личные записи и попытки доставки напоминаний по отчёту."""

from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, ForeignKey, Index, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportPracticeProgress(Base):
    """Отделяет прогресс пользователя от сохранённого расчёта и текста PDF."""

    __tablename__ = "report_practice_progress"
    __table_args__ = (CheckConstraint("completed_mask BETWEEN 0 AND 15", name="completed_mask_range"),)

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    plan_key: Mapped[str] = mapped_column(String(64), nullable=False)
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_mask: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    extra_steps: Mapped[list[dict[str, str]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    week_results: Mapped[list[dict[str, str | int]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    repeat_reviews: Mapped[list[dict[str, str | int]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    child_support_results: Mapped[list[dict[str, str]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    first_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    week_return_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminder_timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)


class PracticeReminderDelivery(Base):
    """Фиксирует одну попытку сообщения на неделю и календарный день."""

    __tablename__ = "practice_reminder_deliveries"
    __table_args__ = (CheckConstraint("week BETWEEN 1 AND 4", name="practice_reminder_week_range"),)

    report_id: Mapped[int] = mapped_column(
        ForeignKey("report_practice_progress.report_id", ondelete="CASCADE"), primary_key=True,
    )
    week: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    review_on: Mapped[date] = mapped_column(Date, primary_key=True)


class ReportCheckinReminder(Base):
    """Хранит согласие и одну попытку на дату сверки конкретного упражнения."""

    __tablename__ = "report_checkin_reminders"
    __table_args__ = (Index("ix_report_checkin_reminders_due", "review_on", "attempted_at"),)

    report_id: Mapped[int] = mapped_column(
        ForeignKey("report_practice_progress.report_id", ondelete="CASCADE"), primary_key=True,
    )
    exercise_key: Mapped[str] = mapped_column(String(16), primary_key=True)
    review_on: Mapped[date] = mapped_column(Date, primary_key=True)
    source_revision: Mapped[str] = mapped_column(String(32), nullable=False)
    timezone: Mapped[str | None] = mapped_column(String(80))
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
