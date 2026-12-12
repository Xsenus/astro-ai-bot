"""Сохраняет выбранное покупателем оформление в заказе."""

import sqlalchemy as sa
from alembic import op

revision = "0010_order_cover_theme"
down_revision = "0009_telegram_pdf_delivery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет поле темы для новых заказов."""
    op.add_column("orders", sa.Column("cover_theme", sa.String(24), nullable=True))


def downgrade() -> None:
    """Удаляет поле темы из таблицы заказов."""
    op.drop_column("orders", "cover_theme")
