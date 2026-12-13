"""Русский комментарий: модуль `app/models/user.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.birth_profile import BirthProfile
    from app.models.bot import Bot
    from app.models.order import Order
    from app.models.report import Report


class User(Base):
    """Русский комментарий: класс `User` в `app/models/user.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("bot_id", "telegram_id", name="uq_users_bot_telegram_id"),
        UniqueConstraint("bot_id", "web_session_digest", name="uq_users_bot_web_session"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, index=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    web_session_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    interface_language: Mapped[str | None] = mapped_column(String(2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    bot: Mapped["Bot"] = relationship(back_populates="users")
    birth_profiles: Mapped[list["BirthProfile"]] = relationship(back_populates="user")
    orders: Mapped[list["Order"]] = relationship(back_populates="user")
    reports: Mapped[list["Report"]] = relationship(back_populates="user")

    @property
    def is_anonymized(self) -> bool:
        """Распознаёт архивную запись, в том числе после анонимизации старой версией."""
        return self.id is not None and self.telegram_id == -self.id and self.first_name == "Удалён"
