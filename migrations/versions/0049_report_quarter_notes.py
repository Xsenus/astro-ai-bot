"""Добавляет личные выводы по трёхмесячным периодам отчётов."""

import sqlalchemy as sa
from alembic import op

revision = "0049_report_quarter_notes"
down_revision = "0048_month_note_practice"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт отдельное хранилище выводов."""
    op.create_table(
        "report_quarter_notes",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("start_period", sa.String(7), primary_key=True),
        sa.Column("summary", sa.String(600), nullable=False),
        sa.Column("next_step", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    """Удаляет таблицу выводов при откате миграции."""
    op.drop_table("report_quarter_notes")
