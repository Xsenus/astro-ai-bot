"""Фиксирует выбранное продолжение бесплатной финансовой пробы в заказе."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0058_order_finance_trial"
down_revision = "0057_trial_review_calendar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет необязательный снимок упражнения рядом с параметрами заказа."""
    kind = sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")
    op.add_column("orders", sa.Column("finance_trial", kind, nullable=True))


def downgrade() -> None:
    """Удаляет параметр продолжения, сохраняя заказы и отчёты."""
    op.drop_column("orders", "finance_trial")
