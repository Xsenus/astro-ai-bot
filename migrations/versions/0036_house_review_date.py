"""Добавляет необязательную дату повторной проверки наблюдения."""

import sqlalchemy as sa
from alembic import op

revision = "0036_house_review_date"
down_revision = "0035_personal_month_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Сохраняет старые записи без назначенной даты."""
    op.add_column("report_house_notes", sa.Column("review_on", sa.Date(), nullable=True))


def downgrade() -> None:
    """Удаляет поле даты сверки, сохраняя оба наблюдения."""
    op.drop_column("report_house_notes", "review_on")
