"""Добавляет время чтения для порядка отчётов в библиотеке."""

import sqlalchemy as sa
from alembic import op

revision = "0032_reading_position_time"
down_revision = "0031_report_reading_positions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет время открытия, если оно известно приложению."""
    op.add_column("report_reading_positions", sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Удаляет время открытия, сохраняя главы."""
    op.drop_column("report_reading_positions", "opened_at")
