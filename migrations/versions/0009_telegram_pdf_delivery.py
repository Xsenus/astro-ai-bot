"""Хранит состояние автоматической отправки оплаченного PDF."""

import sqlalchemy as sa
from alembic import op

revision = "0009_telegram_pdf_delivery"
down_revision = "0008_report_chart_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет место для состояния отправки новых заказов."""
    op.add_column("reports", sa.Column("telegram_pdf_delivery", sa.String(24), nullable=True))


def downgrade() -> None:
    """Убирает состояние отправки из таблицы отчётов."""
    op.drop_column("reports", "telegram_pdf_delivery")
