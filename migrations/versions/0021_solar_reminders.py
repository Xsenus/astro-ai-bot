"""Добавляет согласие и отметки отправки напоминаний для соляра."""

import sqlalchemy as sa
from alembic import op

revision = "0021_solar_reminders"
down_revision = "0020_solar_journal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт настройки уведомлений с привязкой к отчёту."""
    op.create_table(
        "solar_reminders",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("timezone", sa.String(64), nullable=True),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("attempted_mask", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("attempted_mask BETWEEN 0 AND 4095", name="solar_reminder_mask_range"),
        sa.CheckConstraint("starts_on <= ends_on", name="solar_reminder_dates_order"),
    )


def downgrade() -> None:
    """Удаляет отдельные настройки напоминаний соляра."""
    op.drop_table("solar_reminders")
