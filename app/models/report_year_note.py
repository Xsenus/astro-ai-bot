"""Хранит личный итог за двенадцать месяцев оплаченного отчёта."""

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportYearNote(Base):
    """Хранит вывод и следующий шаг владельца отдельно от итогов месяцев."""

    __tablename__ = "report_year_notes"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    summary: Mapped[str] = mapped_column(String(600), nullable=False)
    next_step: Mapped[str] = mapped_column(String(600), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
