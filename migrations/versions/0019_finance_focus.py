"""Сохраняет необязательную задачу для финансового отчёта."""

import sqlalchemy as sa
from alembic import op

revision = "0019_finance_focus"
down_revision = "0018_practice_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет задачу в заказ, сохраняя прежние заказы без выбора."""
    op.add_column("orders", sa.Column("finance_focus", sa.String(24), nullable=True))


def downgrade() -> None:
    """Удаляет поле задачи из заказа. Выпущенный PDF сохраняет свой план."""
    op.drop_column("orders", "finance_focus")
