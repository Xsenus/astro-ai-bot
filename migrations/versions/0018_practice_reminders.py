"""Добавляет добровольные напоминания и журнал попыток отправки."""

import sqlalchemy as sa
from alembic import op

revision = "0018_practice_reminders"
down_revision = "0017_practice_engagement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт отключённую по умолчанию настройку и уникальные отметки доставки."""
    op.add_column("report_practice_progress", sa.Column("reminder_timezone", sa.String(64), nullable=True))
    op.create_table(
        "practice_reminder_deliveries",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("report_practice_progress.report_id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("week", sa.SmallInteger(), primary_key=True),
        sa.Column("review_on", sa.Date(), primary_key=True),
        sa.CheckConstraint("week BETWEEN 1 AND 4", name="practice_reminder_week_range"),
    )


def downgrade() -> None:
    """Убирает только настройки и журнал напоминаний."""
    op.drop_table("practice_reminder_deliveries")
    op.drop_column("report_practice_progress", "reminder_timezone")
