"""Приватный результат дневной практики по сохранённой анкете."""

from datetime import date

from sqlalchemy import JSON, Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class DailyPracticeNote(Base):
    """Хранит запись и исходный вопрос для одного дня одной анкеты."""

    __tablename__ = "daily_practice_notes"

    birth_profile_id: Mapped[int] = mapped_column(ForeignKey("birth_profiles.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    text: Mapped[str] = mapped_column(String(600), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
    practice: Mapped[dict] = mapped_column(JSON, nullable=False)
