"""Фиксирует ситуацию для детского разбора перед оплатой."""

import sqlalchemy as sa
from alembic import op

revision = "0025_child_focus"
down_revision = "0024_report_month_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет необязательный выбор ситуации к новым и существующим заказам."""
    op.add_column("orders", sa.Column("child_focus", sa.String(24), nullable=True))


def downgrade() -> None:
    """Удаляет поле выбора из заказа при откате схемы."""
    op.drop_column("orders", "child_focus")
