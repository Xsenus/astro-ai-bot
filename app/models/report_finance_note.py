"""Хранит личный итог упражнения из финансового календаря."""

from datetime import date

from sqlalchemy import Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportFinanceNote(Base):
    """Связывает запись с отчётом, местной датой и темой упражнения."""

    __tablename__ = "report_finance_notes"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    topic: Mapped[str] = mapped_column(String(64), primary_key=True)
    start_on: Mapped[date] = mapped_column(Date, nullable=False)
    text: Mapped[str] = mapped_column(String(600), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
