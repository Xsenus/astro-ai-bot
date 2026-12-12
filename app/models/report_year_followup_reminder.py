"""Хранит добровольное напоминание о сверке годового шага."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportYearFollowupReminder(Base):
    """Связывает согласие и попытку доставки с выбранной датой и версией сверки."""

    __tablename__ = "report_year_followup_reminders"
    __table_args__ = (Index("ix_report_year_followup_reminders_due", "review_on", "attempted_at"),)

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    period: Mapped[str] = mapped_column(String(7), primary_key=True)
    review_on: Mapped[date] = mapped_column(Date, primary_key=True)
    source_revision: Mapped[str] = mapped_column(String(32), nullable=False)
    timezone: Mapped[str | None] = mapped_column(String(80))
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
