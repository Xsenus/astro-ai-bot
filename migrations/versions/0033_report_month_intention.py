"""Добавляет шаг месяца к существующей записи дневника."""

import sqlalchemy as sa
from alembic import op

revision = "0033_report_month_intention"
down_revision = "0032_reading_position_time"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет отдельное поле, сохраняя итоги и редакции старых записей."""
    op.add_column("report_month_notes", sa.Column("intention", sa.String(600), nullable=False, server_default=""))


def downgrade() -> None:
    """Возвращает прежнюю схему дневника месяца."""
    op.drop_column("report_month_notes", "intention")
