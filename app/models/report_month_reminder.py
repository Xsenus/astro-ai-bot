"""Согласие владельца на напоминания о месяцах отчёта."""

from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportMonthReminder(Base):
    """Хранит диапазон сверок, часовой пояс и последнюю попытку уведомления."""

    __tablename__ = "report_month_reminders"
    __table_args__ = (CheckConstraint("starts_on <= ends_on", name="report_month_reminder_dates_order"),)

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    last_attempted_on: Mapped[date | None] = mapped_column(Date, nullable=True)
