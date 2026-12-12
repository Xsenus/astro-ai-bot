"""Добавляет два времени для подсчёта повторных открытий читалки."""

import sqlalchemy as sa
from alembic import op

revision = "0042_report_reading_activity"
down_revision = "0041_report_aspect_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт одну строку активности на оплаченный отчёт."""
    op.create_table(
        "report_reading_activity",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("first_opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("week_return_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    """Удаляет только две даты активности читалки."""
    op.drop_table("report_reading_activity")
