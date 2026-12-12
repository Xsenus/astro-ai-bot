"""Хранит повторные наблюдения отдельно от исходной недели детского отчёта."""

import sqlalchemy as sa
from alembic import op

revision = "0046_child_support_results"
down_revision = "0045_report_finance_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет необязательную историю сверок к прогрессу владельца."""
    op.add_column("report_practice_progress", sa.Column("child_support_results", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Удаляет историю повторных сверок при откате миграции."""
    op.drop_column("report_practice_progress", "child_support_results")
