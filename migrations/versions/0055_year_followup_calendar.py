"""Сохраняет идентификатор и версию события сверки годового шага."""

import sqlalchemy as sa
from alembic import op

revision = "0055_year_followup_calendar"
down_revision = "0054_report_year_followups"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет реквизиты выгрузки, сохраняя даты, шаги и результаты сверок."""
    with op.batch_alter_table("report_year_followups") as batch:
        batch.add_column(sa.Column("calendar_key", sa.String(32), nullable=False, server_default="initial"))
        batch.add_column(sa.Column("calendar_sequence", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("calendar_updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))


def downgrade() -> None:
    """Откатывает реквизиты календаря, оставляя записи сверок."""
    with op.batch_alter_table("report_year_followups") as batch:
        batch.drop_column("calendar_updated_at")
        batch.drop_column("calendar_sequence")
        batch.drop_column("calendar_key")
