"""Фиксирует год и место солнечного возвращения в заказе."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_order_solar_options"
down_revision = "0004_ai_cost_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет параметры соляра с пустым значением для старых заказов."""
    options = sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql")
    op.add_column("orders", sa.Column("solar_options", options, nullable=True))


def downgrade() -> None:
    """Удаляет поле параметров соляра."""
    op.drop_column("orders", "solar_options")
