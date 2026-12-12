"""Добавляет независимых покупателей и заказы внешней веб-витрины."""

import sqlalchemy as sa
from alembic import op

revision = "0006_external_web_shop"
down_revision = "0005_order_solar_options"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Оставляет Telegram-привязку у старых пользователей и добавляет веб-сессии."""
    with op.batch_alter_table("users") as batch:
        batch.alter_column("telegram_id", existing_type=sa.BigInteger(), nullable=True)
        batch.add_column(sa.Column("web_session_digest", sa.String(64), nullable=True))
        batch.create_unique_constraint("uq_users_bot_web_session", ["bot_id", "web_session_digest"])
    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("web_request_key", sa.String(64), nullable=True))
        batch.add_column(sa.Column("web_payment_method", sa.String(32), nullable=True))
        batch.add_column(sa.Column("web_payment_test", sa.Boolean(), nullable=True))
        batch.create_unique_constraint("uq_orders_web_request_key", ["web_request_key"])


def downgrade() -> None:
    """Возвращает прежнюю схему, если в базе ещё нет покупателей веб-витрины."""
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT id FROM users WHERE telegram_id IS NULL LIMIT 1")).first():
        raise RuntimeError("В базе есть покупатели веб-витрины. Для отката нужна их миграция.")
    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("uq_orders_web_request_key", type_="unique")
        batch.drop_column("web_payment_method")
        batch.drop_column("web_payment_test")
        batch.drop_column("web_request_key")
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("uq_users_bot_web_session", type_="unique")
        batch.drop_column("web_session_digest")
        batch.alter_column("telegram_id", existing_type=sa.BigInteger(), nullable=False)
