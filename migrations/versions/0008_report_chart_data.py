"""Хранит рассчитанную карту вместе с отчётом."""

import sqlalchemy as sa
from alembic import op

revision = "0008_report_chart_data"
down_revision = "0007_birth_utc_offset"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет карту для новых отчётов, сохраняя прежние документы."""
    op.add_column("reports", sa.Column("chart_data", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    """Убирает данные карты из таблицы отчётов."""
    op.drop_column("reports", "chart_data")
