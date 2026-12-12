"""Добавляет выбранную владельцем дату сверки месяца."""

import sqlalchemy as sa
from alembic import op

revision = "0044_report_month_review_date"
down_revision = "0043_report_checkin_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет необязательный срок без изменения сохранённых записей."""
    op.add_column("report_month_notes", sa.Column("review_on", sa.Date(), nullable=True))
    op.create_index("ix_report_month_notes_review_on", "report_month_notes", ["review_on"])


def downgrade() -> None:
    """Возвращает стандартный календарь с последним днём месяца."""
    op.drop_index("ix_report_month_notes_review_on", table_name="report_month_notes")
    op.drop_column("report_month_notes", "review_on")
