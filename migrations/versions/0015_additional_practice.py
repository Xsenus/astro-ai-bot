"""Хранит начатые дополнительные планы для ранее выпущенных отчётов."""

import sqlalchemy as sa
from alembic import op

revision = "0015_additional_practice"
down_revision = "0014_report_practice_progress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет снимок упражнений, не меняя существующие отметки."""
    op.add_column("report_practice_progress", sa.Column("extra_steps", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    """Удаляет поле дополнительных упражнений при откате ревизии."""
    op.drop_column("report_practice_progress", "extra_steps")
