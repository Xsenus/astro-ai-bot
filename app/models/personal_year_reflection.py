"""Хранит личный итог и выбранный шаг за календарный год анкеты."""

from sqlalchemy import JSON, CheckConstraint, ForeignKey, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PersonalYearReflection(Base):
    """Связывает итог с исходной практикой и версией для редактирования."""

    __tablename__ = "personal_year_reflections"
    __table_args__ = (CheckConstraint("year BETWEEN 1000 AND 9999", name="personal_year_reflection_year"),)

    birth_profile_id: Mapped[int] = mapped_column(ForeignKey("birth_profiles.id", ondelete="CASCADE"), primary_key=True)
    year: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    summary: Mapped[str] = mapped_column(String(600), nullable=False)
    next_step: Mapped[str] = mapped_column(String(600), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False)
    practice: Mapped[dict] = mapped_column(JSON(none_as_null=True), nullable=False)
