"""Добавляет прогресс по сохранённым планам отчётов."""

import sqlalchemy as sa
from alembic import op

revision = "0014_report_practice_progress"
down_revision = "0013_month_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт таблицу дат и отметок, связанных с готовыми отчётами."""
    op.create_table(
        "report_practice_progress",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("plan_key", sa.String(64), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=True),
        sa.Column("completed_mask", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("completed_mask BETWEEN 0 AND 15", name="completed_mask_range"),
    )


def downgrade() -> None:
    """Удаляет только таблицу прогресса при откате версии."""
    op.drop_table("report_practice_progress")
