"""Добавляет разовые напоминания о бесплатной сверке личного месяца."""

import sqlalchemy as sa
from alembic import op

revision = "0035_personal_month_reminders"
down_revision = "0034_month_activity_times"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет пустую таблицу добровольных напоминаний."""
    op.create_table(
        "personal_month_reminders",
        sa.Column("birth_profile_id", sa.Integer(), sa.ForeignKey("birth_profiles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("review_on", sa.Date(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_personal_month_reminders_review_on", "personal_month_reminders", ["review_on"])


def downgrade() -> None:
    """Удаляет таблицу разовых напоминаний."""
    op.drop_table("personal_month_reminders")
