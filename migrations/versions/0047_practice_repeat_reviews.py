"""Хранит даты повторов и результаты отдельно от исходных итогов."""

import sqlalchemy as sa
from alembic import op

revision = "0047_practice_repeat_reviews"
down_revision = "0046_child_support_results"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет историю повторов без изменения прежних записей."""
    op.add_column("report_practice_progress", sa.Column("repeat_reviews", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Удаляет данные повторов при откате миграции."""
    op.drop_column("report_practice_progress", "repeat_reviews")
