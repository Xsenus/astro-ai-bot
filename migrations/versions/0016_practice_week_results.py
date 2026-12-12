"""Добавляет личные записи к неделям плана."""

import sqlalchemy as sa
from alembic import op

revision = "0016_practice_week_results"
down_revision = "0015_additional_practice"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет поле для результатов, сохраняя прежний прогресс."""
    op.add_column(
        "report_practice_progress", sa.Column("week_results", sa.JSON(none_as_null=True), nullable=True),
    )


def downgrade() -> None:
    """Удаляет поле результатов при откате ревизии."""
    op.drop_column("report_practice_progress", "week_results")
