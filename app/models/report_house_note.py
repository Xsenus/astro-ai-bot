"""Личное наблюдение по дому сохранённой карты."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportHouseNote(Base):
    """Хранит начальную запись и результат её повторной проверки."""

    __tablename__ = "report_house_notes"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    house_key: Mapped[str] = mapped_column(String(24), primary_key=True)
    initial: Mapped[str] = mapped_column(String(600), nullable=False)
    follow_up: Mapped[str] = mapped_column(String(600), nullable=False)
    review_on: Mapped[date | None] = mapped_column(Date)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)


class ReportHouseReminder(Base):
    """Хранит согласие и одну попытку доставки на каждую дату наблюдения."""

    __tablename__ = "report_house_reminders"
    __table_args__ = (Index("ix_house_reminders_due", "review_on", "attempted_at"),)

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    house_key: Mapped[str] = mapped_column(String(24), primary_key=True)
    review_on: Mapped[date] = mapped_column(Date, primary_key=True)
    timezone: Mapped[str | None] = mapped_column(String(80))
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
