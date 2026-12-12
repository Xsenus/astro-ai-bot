"""Создаёт отдельные приватные наблюдения для ежедневной практики."""

import sqlalchemy as sa
from alembic import op

revision = "0023_daily_practice_notes"
down_revision = "0022_telegram_pdf_retry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет одну запись на анкету и день с каскадным удалением."""
    op.create_table(
        "daily_practice_notes",
        sa.Column("birth_profile_id", sa.Integer(), sa.ForeignKey("birth_profiles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("text", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
        sa.Column("practice", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    """Удаляет таблицу дневных практик при откате схемы."""
    op.drop_table("daily_practice_notes")
