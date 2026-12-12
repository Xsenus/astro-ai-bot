"""Сохраняет вторую анкету в заказе парного разбора."""

import sqlalchemy as sa
from alembic import op

revision = "0011_order_partner_profile"
down_revision = "0010_order_cover_theme"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет необязательную ссылку на вторую анкету."""
    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("partner_profile_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_orders_partner_profile", "birth_profiles", ["partner_profile_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index("ix_orders_partner_profile_id", ["partner_profile_id"])


def downgrade() -> None:
    """Удаляет ссылку на вторую анкету из заказов."""
    with op.batch_alter_table("orders") as batch:
        batch.drop_index("ix_orders_partner_profile_id")
        batch.drop_constraint("fk_orders_partner_profile", type_="foreignkey")
        batch.drop_column("partner_profile_id")
