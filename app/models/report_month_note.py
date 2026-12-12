"""Приватная запись к месяцу купленного отчёта."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportMonthNote(Base):
    """Хранит одну запись на месяц конкретного отчёта."""

    __tablename__ = "report_month_notes"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    period: Mapped[str] = mapped_column(String(7), primary_key=True)
    text: Mapped[str] = mapped_column(String(600), nullable=False)
    intention: Mapped[str] = mapped_column(String(600), nullable=False, server_default="")
    review_on: Mapped[date | None] = mapped_column(Date, index=True)
    intention_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
