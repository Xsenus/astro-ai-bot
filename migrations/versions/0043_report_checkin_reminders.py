"""Добавляет добровольные напоминания о сверках по упражнениям."""

import sqlalchemy as sa
from alembic import op

revision = "0043_report_checkin_reminders"
down_revision = "0042_report_reading_activity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Фиксирует редакцию записи и одну попытку на дату сверки."""
    op.create_table(
        "report_checkin_reminders",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("report_practice_progress.report_id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("exercise_key", sa.String(16), primary_key=True),
        sa.Column("review_on", sa.Date(), primary_key=True),
        sa.Column("source_revision", sa.String(32), nullable=False),
        sa.Column("timezone", sa.String(80)),
        sa.Column("attempted_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_report_checkin_reminders_due", "report_checkin_reminders", ["review_on", "attempted_at"])


def downgrade() -> None:
    """Удаляет только согласия и отметки напоминаний по упражнениям."""
    op.drop_table("report_checkin_reminders")
