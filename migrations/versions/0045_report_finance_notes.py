"""Добавляет итоги новых упражнений финансового календаря."""

import sqlalchemy as sa
from alembic import op

revision = "0045_report_finance_notes"
down_revision = "0044_report_month_review_date"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт отдельную таблицу личных записей к календарным датам."""
    op.create_table(
        "report_finance_notes",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("topic", sa.String(64), primary_key=True),
        sa.Column("start_on", sa.Date(), nullable=False),
        sa.Column("text", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    """Удаляет таблицу итогов при откате этой миграции."""
    op.drop_table("report_finance_notes")
