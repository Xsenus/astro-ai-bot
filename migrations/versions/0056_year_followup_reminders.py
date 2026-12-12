"""Добавляет добровольные напоминания о годовом шаге."""

import sqlalchemy as sa
from alembic import op

revision = "0056_year_followup_reminders"
down_revision = "0055_year_followup_calendar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт таблицу согласий и попыток без подписки существующих владельцев."""
    op.create_table(
        "report_year_followup_reminders",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("period", sa.String(7), primary_key=True),
        sa.Column("review_on", sa.Date(), primary_key=True),
        sa.Column("source_revision", sa.String(32), nullable=False),
        sa.Column("timezone", sa.String(80)),
        sa.Column("attempted_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_report_year_followup_reminders_due", "report_year_followup_reminders", ["review_on", "attempted_at"])


def downgrade() -> None:
    """Удаляет только данные напоминаний при откате схемы."""
    op.drop_table("report_year_followup_reminders")
