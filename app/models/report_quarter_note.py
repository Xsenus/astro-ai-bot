"""Личный вывод по трём месяцам оплаченного отчёта."""

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportQuarterNote(Base):
    """Хранит итог и следующий шаг отдельно от месячных записей."""

    __tablename__ = "report_quarter_notes"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    start_period: Mapped[str] = mapped_column(String(7), primary_key=True)
    summary: Mapped[str] = mapped_column(String(600), nullable=False)
    next_step: Mapped[str] = mapped_column(String(600), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
