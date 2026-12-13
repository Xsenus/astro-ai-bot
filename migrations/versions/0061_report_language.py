"""Фиксирует язык в момент создания заказа."""

import sqlalchemy as sa
from alembic import op

revision = "0061_report_language"
down_revision = "0060_interface_language"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Сохраняет прежний язык ранее созданных заказов."""
    op.add_column("orders", sa.Column("report_language", sa.String(2), nullable=True))


def downgrade() -> None:
    """Удаляет выбор языка из заказа, не изменяя сохранённые отчёты."""
    op.drop_column("orders", "report_language")
