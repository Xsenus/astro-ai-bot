"""Добавляет наблюдения по домам сохранённых карт."""

import sqlalchemy as sa
from alembic import op

revision = "0030_report_house_notes"
down_revision = "0029_report_reading_bookmarks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт хранилище записей с привязкой к отчёту и дому."""
    op.create_table(
        "report_house_notes",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("house_key", sa.String(24), primary_key=True),
        sa.Column("initial", sa.String(600), nullable=False),
        sa.Column("follow_up", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    """Удаляет хранилище записей по домам."""
    op.drop_table("report_house_notes")
