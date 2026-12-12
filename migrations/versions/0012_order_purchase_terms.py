"""Сохраняет согласие с условиями покупки в заказе."""

import sqlalchemy as sa
from alembic import op

revision = "0012_order_purchase_terms"
down_revision = "0011_order_partner_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет адрес редакции условий и время согласия."""
    op.add_column("orders", sa.Column("terms_accepted_url", sa.String(500), nullable=True))
    op.add_column("orders", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Удаляет поля подтверждения условий из заказов."""
    op.drop_column("orders", "terms_accepted_at")
    op.drop_column("orders", "terms_accepted_url")
