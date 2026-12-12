"""Добавляет назначенную сверку шага из годового итога отчёта."""

import sqlalchemy as sa
from alembic import op

revision = "0054_report_year_followups"
down_revision = "0053_report_year_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт отдельную таблицу, сохраняя данные годовых итогов."""
    op.create_table(
        "report_year_followups",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("step", sa.String(600), nullable=False),
        sa.Column("review_on", sa.Date(), nullable=False),
        sa.Column("result", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    """Удаляет таблицу сверок при откате миграции."""
    op.drop_table("report_year_followups")
