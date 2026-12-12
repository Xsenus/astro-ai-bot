"""Добавляет счётчик и расписание повторной отправки PDF."""

import sqlalchemy as sa
from alembic import op

revision = "0022_telegram_pdf_retry"
down_revision = "0021_solar_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Сохраняет сроки доставки и индексирует только готовые PDF в очереди."""
    op.add_column("reports", sa.Column("telegram_pdf_attempt_count", sa.Integer(), server_default="0", nullable=False))
    op.add_column("reports", sa.Column("telegram_pdf_retry_at", sa.DateTime(timezone=True), nullable=True))
    condition = sa.text("telegram_pdf_delivery = 'pending' AND status = 'ready'")
    op.create_index(
        "ix_reports_telegram_pdf_retry", "reports", ["telegram_pdf_retry_at", "id"],
        postgresql_where=condition, sqlite_where=condition,
    )


def downgrade() -> None:
    """Удаляет только поля расписания, сохраняя состояние доставки."""
    op.drop_index("ix_reports_telegram_pdf_retry", table_name="reports")
    op.drop_column("reports", "telegram_pdf_retry_at")
    op.drop_column("reports", "telegram_pdf_attempt_count")
