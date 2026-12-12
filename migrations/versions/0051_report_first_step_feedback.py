"""Хранит один ответ владельца о первом шаге в выданном отчёте."""

import sqlalchemy as sa
from alembic import op

revision = "0051_report_first_step_feedback"
down_revision = "0050_personal_year_reflections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт таблицу текущих ответов владельцев отчётов."""
    op.create_table(
        "report_first_step_feedback",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("answer", sa.String(12), nullable=False),
        sa.CheckConstraint("answer IN ('found', 'example', 'find')", name="report_first_step_answer"),
    )


def downgrade() -> None:
    """Удаляет добавленную таблицу ответов при откате миграции."""
    op.drop_table("report_first_step_feedback")
