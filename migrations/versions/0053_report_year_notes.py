"""Добавляет личный итог годового плана оплаченного отчёта."""

import sqlalchemy as sa
from alembic import op

revision = "0053_report_year_notes"
down_revision = "0052_solar_goal_measurements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт таблицу годовых итогов для существующих и новых отчётов."""
    op.create_table(
        "report_year_notes",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("summary", sa.String(600), nullable=False),
        sa.Column("next_step", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    """Удаляет таблицу годовых итогов при откате миграции."""
    op.drop_table("report_year_notes")
