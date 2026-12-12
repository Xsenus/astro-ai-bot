"""Добавляет согласия на Telegram-напоминание о практике аспекта."""

import sqlalchemy as sa
from alembic import op

revision = "0041_report_aspect_reminders"
down_revision = "0040_report_aspect_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт расписание со служебными отметками для защиты от повтора."""
    op.create_table(
        "report_aspect_reminders",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("aspect_key", sa.String(16), primary_key=True),
        sa.Column("review_on", sa.Date(), primary_key=True),
        sa.Column("timezone", sa.String(80)),
        sa.Column("attempted_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_aspect_reminders_due", "report_aspect_reminders", ["review_on", "attempted_at"])


def downgrade() -> None:
    """Удаляет расписание напоминаний, сохраняя личные записи."""
    op.drop_table("report_aspect_reminders")
