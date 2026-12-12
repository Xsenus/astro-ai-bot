"""Фиксирует исходную сохранённую пробу при оформлении заказа."""

import sqlalchemy as sa
from alembic import op

revision = "0059_order_source_trial"
down_revision = "0058_order_finance_trial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет необязательный идентификатор без копирования личной записи."""
    op.add_column("orders", sa.Column("source_trial_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Удаляет указатель на пробу и сохраняет заказы."""
    op.drop_column("orders", "source_trial_id")
