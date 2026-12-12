"""Добавляет синхронизацию последней открытой главы отчёта."""

import sqlalchemy as sa
from alembic import op

revision = "0031_report_reading_positions"
down_revision = "0030_report_house_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт место чтения с привязкой к одному отчёту."""
    op.create_table(
        "report_reading_positions",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("chapter_key", sa.String(24), nullable=False),
    )


def downgrade() -> None:
    """Удаляет сохранённые места чтения."""
    op.drop_table("report_reading_positions")
