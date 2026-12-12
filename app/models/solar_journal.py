"""Хранит записи владельца к периодам соляра и согласие на уведомления."""

from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Numeric, SmallInteger, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SolarJournalNote(Base):
    """Хранит одну заметку на период конкретного отчёта."""

    __tablename__ = "solar_journal_notes"
    __table_args__ = (CheckConstraint("period BETWEEN 1 AND 12", name="solar_journal_period_range"),)

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    period: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    text: Mapped[str] = mapped_column(String(600), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
    has_observation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())


class SolarGoalMeasurement(Base):
    """Хранит один набор сопоставимых замеров к выбранному периоду."""

    __tablename__ = "solar_goal_measurements"
    __table_args__ = (CheckConstraint("period BETWEEN 1 AND 12", name="solar_goal_measurement_period_range"),)

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    period: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    metric: Mapped[str] = mapped_column(String(120), nullable=False)
    baseline_first: Mapped[Decimal | None] = mapped_column(Numeric(11, 2), nullable=True)
    baseline_second: Mapped[Decimal | None] = mapped_column(Numeric(11, 2), nullable=True)
    repeat_first: Mapped[Decimal | None] = mapped_column(Numeric(11, 2), nullable=True)
    repeat_second: Mapped[Decimal | None] = mapped_column(Numeric(11, 2), nullable=True)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)


class SolarReminder(Base):
    """Хранит согласие и отметки отправки для двенадцати сверок отчёта."""

    __tablename__ = "solar_reminders"
    __table_args__ = (
        CheckConstraint("attempted_mask BETWEEN 0 AND 4095", name="solar_reminder_mask_range"),
        CheckConstraint("starts_on <= ends_on", name="solar_reminder_dates_order"),
    )

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    attempted_mask: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
