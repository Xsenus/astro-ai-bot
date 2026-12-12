"""Добавляет даты первого сохранения шага месяца и его итога."""

import sqlalchemy as sa
from alembic import op

revision = "0034_month_activity_times"
down_revision = "0033_report_month_intention"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет даты, оставляя время прежних записей неизвестным."""
    op.add_column("report_month_notes", sa.Column("intention_recorded_at", sa.DateTime(timezone=True)))
    op.add_column("report_month_notes", sa.Column("result_recorded_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    """Удаляет даты, сохраняя шаги, итоги и версии записей."""
    op.drop_column("report_month_notes", "result_recorded_at")
    op.drop_column("report_month_notes", "intention_recorded_at")
