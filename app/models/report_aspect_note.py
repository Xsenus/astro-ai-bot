"""Личная запись о практике по рассчитанному аспекту отчёта."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportAspectNote(Base):
    """Хранит черновик действия и отдельный итог для одной пары точек."""

    __tablename__ = "report_aspect_notes"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    aspect_key: Mapped[str] = mapped_column(String(16), primary_key=True)
    initial: Mapped[str] = mapped_column(String(600))
    review_on: Mapped[date | None] = mapped_column(Date)
    follow_up: Mapped[str] = mapped_column(String(600))
    revision: Mapped[str] = mapped_column(String(32))


class ReportAspectReminder(Base):
    """Хранит согласие и отметку отправки для аспекта на указанную дату."""

    __tablename__ = "report_aspect_reminders"
    __table_args__ = (Index("ix_aspect_reminders_due", "review_on", "attempted_at"),)

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    aspect_key: Mapped[str] = mapped_column(String(16), primary_key=True)
    review_on: Mapped[date] = mapped_column(Date, primary_key=True)
    timezone: Mapped[str | None] = mapped_column(String(80))
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
