"""Добавляет личные итоги календарного года отдельно от месячных заметок."""

import sqlalchemy as sa
from alembic import op

revision = "0050_personal_year_reflections"
down_revision = "0049_report_quarter_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт отдельную таблицу итогов личного года."""
    op.create_table(
        "personal_year_reflections",
        sa.Column("birth_profile_id", sa.Integer(), sa.ForeignKey("birth_profiles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("year", sa.SmallInteger(), primary_key=True),
        sa.Column("summary", sa.String(600), nullable=False),
        sa.Column("next_step", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
        sa.Column("practice", sa.JSON(none_as_null=True), nullable=False),
        sa.CheckConstraint("year BETWEEN 1000 AND 9999", name="personal_year_reflection_year"),
    )


def downgrade() -> None:
    """Удаляет добавленное хранилище при откате миграции."""
    op.drop_table("personal_year_reflections")
