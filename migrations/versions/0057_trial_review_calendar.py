"""Хранит версию календарного события сохранённой пробы."""

import sqlalchemy as sa
from alembic import op

revision = "0057_trial_review_calendar"
down_revision = "0056_year_followup_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет версию и время изменения, сохраняя назначенные сверки и заметки."""
    with op.batch_alter_table("saved_report_trials") as batch:
        batch.add_column(sa.Column("review_calendar_sequence", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("review_calendar_updated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Удаляет реквизиты события без изменения записей пользователей."""
    with op.batch_alter_table("saved_report_trials") as batch:
        batch.drop_column("review_calendar_updated_at")
        batch.drop_column("review_calendar_sequence")
