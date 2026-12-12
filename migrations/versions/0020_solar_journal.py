"""Добавляет личные записи к годовым отчётам."""

import sqlalchemy as sa
from alembic import op

revision = "0020_solar_journal"
down_revision = "0019_finance_focus"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт журнал с одной запиской на период готового отчёта."""
    op.create_table(
        "solar_journal_notes",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("period", sa.SmallInteger(), primary_key=True),
        sa.Column("text", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
        sa.CheckConstraint("period BETWEEN 1 AND 12", name="solar_journal_period_range"),
    )


def downgrade() -> None:
    """Удаляет журнал соляра."""
    op.drop_table("solar_journal_notes")
