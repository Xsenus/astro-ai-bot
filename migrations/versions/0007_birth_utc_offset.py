"""Сохраняет выбранное смещение UTC для неоднозначного рождения."""

import sqlalchemy as sa
from alembic import op

revision = "0007_birth_utc_offset"
down_revision = "0006_external_web_shop"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет смещение в секундах, сохраняя прежние анкеты."""
    op.add_column("birth_profiles", sa.Column("birth_utc_offset_seconds", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Удаляет столбец смещения из анкет."""
    op.drop_column("birth_profiles", "birth_utc_offset_seconds")
