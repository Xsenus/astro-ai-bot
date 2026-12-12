"""Добавляет приватные заметки к личным месяцам в оплаченных отчётах."""

import sqlalchemy as sa
from alembic import op

revision = "0024_report_month_notes"
down_revision = "0023_daily_practice_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт отдельную запись на отчёт и месяц."""
    op.create_table(
        "report_month_notes",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("period", sa.String(7), primary_key=True),
        sa.Column("text", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    """Удаляет таблицу записей к месяцам отчётов при откате."""
    op.drop_table("report_month_notes")
