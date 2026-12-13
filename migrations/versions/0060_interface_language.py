"""Сохраняет ручной выбор языка пользователя в пределах одного бота."""

import sqlalchemy as sa
from alembic import op

revision = "0060_interface_language"
down_revision = "0059_order_source_trial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Без обновления старых строк оставляет автоматическое определение по умолчанию."""
    op.add_column("users", sa.Column("interface_language", sa.String(2), nullable=True))


def downgrade() -> None:
    """Возвращает автоматический выбор языка."""
    op.drop_column("users", "interface_language")
