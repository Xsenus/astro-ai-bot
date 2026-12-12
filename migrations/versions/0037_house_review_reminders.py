"""Добавляет добровольные напоминания о повторном наблюдении."""

import sqlalchemy as sa
from alembic import op

revision = "0037_house_review_reminders"
down_revision = "0036_house_review_date"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт пустое хранилище согласия и отметок доставки."""
    op.create_table(
        "report_house_reminders",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("house_key", sa.String(24), primary_key=True),
        sa.Column("review_on", sa.Date(), primary_key=True),
        sa.Column("timezone", sa.String(80)),
        sa.Column("attempted_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_house_reminders_due", "report_house_reminders", ["review_on", "attempted_at"])


def downgrade() -> None:
    """Удаляет расписание напоминаний и сохраняет записи наблюдений."""
    op.drop_table("report_house_reminders")
