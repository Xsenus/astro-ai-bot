"""Добавляет отдельный журнал бесплатных персональных проб."""

import sqlalchemy as sa
from alembic import op

revision = "0027_saved_report_trials"
down_revision = "0026_month_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт записи и индекс списка по владельцу."""
    op.create_table(
        "saved_report_trials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.Integer(), sa.ForeignKey("birth_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("partner_id", sa.Integer(), sa.ForeignKey("birth_profiles.id", ondelete="CASCADE")),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="SET NULL")),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("text", sa.String(600), nullable=False),
        sa.Column("revision", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "fingerprint", name="uq_saved_report_trial_fingerprint"),
    )
    op.create_index("ix_saved_report_trials_user_id_id", "saved_report_trials", ["user_id", "id"])


def downgrade() -> None:
    """Удаляет таблицу проб при откате миграции."""
    op.drop_table("saved_report_trials")
