"""Добавляет личные записи по отдельным практикам оплаченного отчёта."""

import sqlalchemy as sa
from alembic import op

revision = "0040_report_aspect_notes"
down_revision = "0039_trial_review_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт таблицу с независимой записью для каждого аспекта."""
    op.create_table(
        "report_aspect_notes",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("aspect_key", sa.String(16), primary_key=True),
        sa.Column("initial", sa.String(600), nullable=False),
        sa.Column("review_on", sa.Date(), nullable=True),
        sa.Column("follow_up", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    """Удаляет только новые записи об аспектах."""
    op.drop_table("report_aspect_notes")
