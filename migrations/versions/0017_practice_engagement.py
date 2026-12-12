"""Фиксирует начало и повторную работу с упражнениями."""

import sqlalchemy as sa
from alembic import op

revision = "0017_practice_engagement"
down_revision = "0016_practice_week_results"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет даты активности без предположений о прошлых действиях."""
    op.add_column(
        "report_practice_progress", sa.Column("first_activity_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "report_practice_progress", sa.Column("week_return_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Удаляет даты, сохраняя упражнения, отметки и записи пользователя."""
    op.drop_column("report_practice_progress", "week_return_at")
    op.drop_column("report_practice_progress", "first_activity_at")
