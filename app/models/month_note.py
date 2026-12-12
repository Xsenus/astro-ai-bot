"""Приватная заметка владельца анкеты за календарный месяц."""

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MonthNote(Base):
    """Хранит единственную заметку на месяц и версию для параллельного редактирования."""

    __tablename__ = "month_notes"

    birth_profile_id: Mapped[int] = mapped_column(ForeignKey("birth_profiles.id", ondelete="CASCADE"), primary_key=True)
    period: Mapped[str] = mapped_column(String(7), primary_key=True)
    text: Mapped[str] = mapped_column(String(1200), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
    practice: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
