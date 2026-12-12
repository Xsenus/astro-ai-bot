"""Добавляет личные числовые сверки к периодам годового дневника."""

import sqlalchemy as sa
from alembic import op

revision = "0052_solar_goal_measurements"
down_revision = "0051_report_first_step_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт таблицу исходных и повторных замеров."""
    op.create_table(
        "solar_goal_measurements",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("period", sa.SmallInteger(), primary_key=True),
        sa.Column("metric", sa.String(120), nullable=False),
        sa.Column("baseline_first", sa.Numeric(11, 2)),
        sa.Column("baseline_second", sa.Numeric(11, 2)),
        sa.Column("repeat_first", sa.Numeric(11, 2)),
        sa.Column("repeat_second", sa.Numeric(11, 2)),
        sa.Column("revision", sa.String(32), nullable=False),
        sa.CheckConstraint("period BETWEEN 1 AND 12", name="solar_goal_measurement_period_range"),
    )


def downgrade() -> None:
    """Удаляет добавленную таблицу замеров при откате."""
    op.drop_table("solar_goal_measurements")
