"""Хранит назначенную сверку следующего шага годового отчёта."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportYearFollowup(Base):
    """Сохраняет исходный шаг, чтобы его сверка пережила изменение годового вывода."""

    __tablename__ = "report_year_followups"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    step: Mapped[str] = mapped_column(String(600), nullable=False)
    review_on: Mapped[date] = mapped_column(Date, nullable=False)
    result: Mapped[str] = mapped_column(String(600), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
    calendar_key: Mapped[str] = mapped_column(String(32), nullable=False, server_default="initial")
    calendar_sequence: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    calendar_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
