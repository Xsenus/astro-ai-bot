"""Добавляет отдельные напоминания о месячных упражнениях."""

import sqlalchemy as sa
from alembic import op

revision = "0026_month_reminders"
down_revision = "0025_child_focus"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт пустую таблицу согласий без включения уведомлений для старых отчётов."""
    op.create_table(
        "report_month_reminders",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("timezone", sa.String(64), nullable=True),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("last_attempted_on", sa.Date(), nullable=True),
        sa.CheckConstraint("starts_on <= ends_on", name="report_month_reminder_dates_order"),
    )


def downgrade() -> None:
    """Удаляет настройки месячных напоминаний при откате схемы."""
    op.drop_table("report_month_reminders")
