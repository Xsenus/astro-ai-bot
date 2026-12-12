"""Добавляет приватные заметки для сохранённых анкет рождения."""

import sqlalchemy as sa
from alembic import op

revision = "0013_month_notes"
down_revision = "0012_order_purchase_terms"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт одну запись на анкету и месяц с каскадным удалением."""
    op.create_table(
        "month_notes",
        sa.Column("birth_profile_id", sa.Integer(), sa.ForeignKey("birth_profiles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("period", sa.String(7), primary_key=True),
        sa.Column("text", sa.String(1200), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
    )


def downgrade() -> None:
    """Удаляет таблицу заметок при откате версии."""
    op.drop_table("month_notes")
