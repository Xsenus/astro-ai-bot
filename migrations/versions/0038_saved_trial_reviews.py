"""Добавляет дату и результат сверки сохранённой бесплатной пробы."""

import sqlalchemy as sa
from alembic import op

revision = "0038_saved_trial_reviews"
down_revision = "0037_house_review_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет необязательные поля к существующему журналу проб."""
    op.add_column("saved_report_trials", sa.Column("review_on", sa.Date(), nullable=True))
    op.add_column("saved_report_trials", sa.Column("review_text", sa.String(600), nullable=True))


def downgrade() -> None:
    """Убирает сведения о сверках из сохранённых проб."""
    op.drop_column("saved_report_trials", "review_text")
    op.drop_column("saved_report_trials", "review_on")
