"""Добавляет добровольные напоминания для сохранённых бесплатных проб."""

import sqlalchemy as sa
from alembic import op

revision = "0039_trial_review_reminders"
down_revision = "0038_saved_trial_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт пустую таблицу согласий и попыток без изменения сохранённых проб."""
    op.create_table(
        "saved_trial_reminders",
        sa.Column("trial_id", sa.Integer(), sa.ForeignKey("saved_report_trials.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("review_on", sa.Date(), primary_key=True),
        sa.Column("timezone", sa.String(64), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_saved_trial_reminders_due", "saved_trial_reminders", ["review_on", "attempted_at"])


def downgrade() -> None:
    """Удаляет таблицу согласий и попыток, сохраняя журнал проб."""
    op.drop_table("saved_trial_reminders")
