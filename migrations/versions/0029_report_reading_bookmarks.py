"""Хранит закладки на главы независимо от устройства."""

import sqlalchemy as sa
from alembic import op

revision = "0029_report_reading_bookmarks"
down_revision = "0028_solar_review_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт таблицу закладок для существующих и новых отчётов."""
    op.create_table(
        "report_reading_bookmarks",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("chapter_key", sa.String(24), primary_key=True),
    )


def downgrade() -> None:
    """Удаляет таблицу закладок."""
    op.drop_table("report_reading_bookmarks")
