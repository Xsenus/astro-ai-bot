"""initial multi-bot schema

Русский комментарий: миграция описывает изменение схемы БД проекта ASTRO AI.

Revision ID: 0001_initial_multi_bot
Revises:
Create Date: 2026-05-20
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_multi_bot"
down_revision = None
branch_labels = None
depends_on = None


def timestamp_columns(include_updated: bool = True):
    """Русский комментарий: функция `timestamp_columns` в `migrations/versions/0001_initial_multi_bot_schema.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    columns = [sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]
    if include_updated:
        columns.append(sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    return columns


def upgrade() -> None:
    """Русский комментарий: функция `upgrade` в `migrations/versions/0001_initial_multi_bot_schema.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    op.create_table(
        "bots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("telegram_token_encrypted", sa.Text(), nullable=True),
        sa.Column("telegram_username", sa.String(255), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="inactive"),
        sa.Column("default_language", sa.String(16), nullable=False, server_default="ru"),
        sa.Column("brand_name", sa.String(255), nullable=False),
        sa.Column("brand_primary_color", sa.String(32), nullable=False, server_default="#7C3AED"),
        sa.Column("brand_secondary_color", sa.String(32), nullable=False, server_default="#F5D0FE"),
        sa.Column("logo_file_path", sa.String(500), nullable=True),
        sa.Column("support_url", sa.String(500), nullable=True),
        sa.Column("welcome_text", sa.Text(), nullable=True),
        sa.Column("privacy_url", sa.String(500), nullable=True),
        sa.Column("terms_url", sa.String(500), nullable=True),
        *timestamp_columns(),
        sa.UniqueConstraint("slug", name="uq_bots_slug"),
    )
    op.create_index("ix_bots_slug", "bots", ["slug"])
    op.create_index("ix_bots_status", "bots", ["status"])

    op.create_table(
        "bot_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(120), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        *timestamp_columns(),
        sa.UniqueConstraint("bot_id", "key", name="uq_bot_settings_bot_key"),
    )
    op.create_index("ix_bot_settings_bot_id", "bot_settings", ["bot_id"])

    op.create_table(
        "bot_payment_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("settings_encrypted", sa.Text(), nullable=True),
        sa.Column("webhook_secret_encrypted", sa.Text(), nullable=True),
        *timestamp_columns(),
        sa.UniqueConstraint("bot_id", "provider", name="uq_bot_payment_settings_bot_provider"),
    )
    op.create_index("ix_bot_payment_settings_bot_id", "bot_payment_settings", ["bot_id"])
    op.create_index("ix_bot_payment_settings_provider", "bot_payment_settings", ["provider"])

    op.create_table(
        "bot_report_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("pdf_theme", sa.String(64), nullable=False, server_default="cosmic_luxury"),
        sa.Column("primary_color", sa.String(32), nullable=False, server_default="#7C3AED"),
        sa.Column("secondary_color", sa.String(32), nullable=False, server_default="#F5D0FE"),
        sa.Column("logo_file_path", sa.String(500), nullable=True),
        sa.Column("footer_text", sa.Text(), nullable=True),
        sa.Column("disclaimer_text", sa.Text(), nullable=True),
        *timestamp_columns(),
    )
    op.create_index("ix_bot_report_settings_bot_id", "bot_report_settings", ["bot_id"])

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(255), nullable=True),
        sa.Column("first_name", sa.String(255), nullable=True),
        sa.Column("last_name", sa.String(255), nullable=True),
        *timestamp_columns(),
        sa.UniqueConstraint("bot_id", "telegram_id", name="uq_users_bot_telegram_id"),
    )
    op.create_index("ix_users_bot_id", "users", ["bot_id"])
    op.create_index("ix_users_telegram_id", "users", ["telegram_id"])

    op.create_table(
        "birth_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=False),
        sa.Column("birth_time", sa.Time(), nullable=True),
        sa.Column("birth_city", sa.String(255), nullable=True),
        sa.Column("timezone", sa.String(64), nullable=True),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_birth_profiles_bot_id", "birth_profiles", ["bot_id"])
    op.create_index("ix_birth_profiles_user_id", "birth_profiles", ["user_id"])

    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=True),
        sa.Column("code", sa.String(120), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(8), nullable=False, server_default="RUB"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
        *timestamp_columns(),
        sa.UniqueConstraint("bot_id", "code", name="uq_products_bot_code"),
    )
    op.create_index("ix_products_bot_id", "products", ["bot_id"])
    op.create_index("ix_products_code", "products", ["code"])
    op.create_index("ix_products_is_active", "products", ["is_active"])

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("birth_profile_id", sa.Integer(), sa.ForeignKey("birth_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="awaiting_payment"),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False, server_default="RUB"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_orders_bot_id", "orders", ["bot_id"])
    op.create_index("ix_orders_user_id", "orders", ["user_id"])
    op.create_index("ix_orders_birth_profile_id", "orders", ["birth_profile_id"])
    op.create_index("ix_orders_product_id", "orders", ["product_id"])
    op.create_index("ix_orders_status", "orders", ["status"])

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("provider_payment_id", sa.String(255), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("payment_url", sa.Text(), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        *timestamp_columns(),
        sa.UniqueConstraint("provider", "provider_payment_id", name="uq_payments_provider_payment_id"),
    )
    op.create_index("ix_payments_bot_id", "payments", ["bot_id"])
    op.create_index("ix_payments_order_id", "payments", ["order_id"])
    op.create_index("ix_payments_provider", "payments", ["provider"])
    op.create_index("ix_payments_provider_payment_id", "payments", ["provider_payment_id"])
    op.create_index("ix_payments_status", "payments", ["status"])

    op.create_table(
        "reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_code", sa.String(120), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=True),
        sa.Column("pdf_file_path", sa.String(500), nullable=True),
        sa.Column("ai_model", sa.String(120), nullable=True),
        sa.Column("prompt_version", sa.String(64), nullable=True),
        *timestamp_columns(),
        sa.UniqueConstraint("order_id", name="uq_reports_order_id"),
    )
    op.create_index("ix_reports_bot_id", "reports", ["bot_id"])
    op.create_index("ix_reports_order_id", "reports", ["order_id"])
    op.create_index("ix_reports_user_id", "reports", ["user_id"])
    op.create_index("ix_reports_product_code", "reports", ["product_code"])
    op.create_index("ix_reports_status", "reports", ["status"])

    op.create_table(
        "ai_generations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="SET NULL"), nullable=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", sa.String(64), nullable=False, server_default="mock"),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="created"),
        sa.Column("prompt_code", sa.String(120), nullable=True),
        sa.Column("prompt_version", sa.String(64), nullable=True),
        sa.Column("input_payload", sa.JSON(), nullable=True),
        sa.Column("output_text", sa.Text(), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        *timestamp_columns(),
    )
    op.create_index("ix_ai_generations_bot_id", "ai_generations", ["bot_id"])
    op.create_index("ix_ai_generations_report_id", "ai_generations", ["report_id"])
    op.create_index("ix_ai_generations_order_id", "ai_generations", ["order_id"])

    op.create_table(
        "prompts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=True),
        sa.Column("code", sa.String(120), nullable=False),
        sa.Column("version", sa.String(64), nullable=False, server_default="v1"),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("user_prompt_template", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("bot_id", "code", "version", name="uq_prompts_bot_code_version"),
    )
    op.create_index("ix_prompts_bot_id", "prompts", ["bot_id"])
    op.create_index("ix_prompts_code", "prompts", ["code"])
    op.create_index("ix_prompts_is_active", "prompts", ["is_active"])

    op.create_table(
        "admin_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="SET NULL"), nullable=True),
        sa.Column("admin_username", sa.String(255), nullable=True),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("entity_type", sa.String(120), nullable=True),
        sa.Column("entity_id", sa.String(120), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_admin_logs_bot_id", "admin_logs", ["bot_id"])
    op.create_index("ix_admin_logs_action", "admin_logs", ["action"])

    op.create_table(
        "promocodes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=True),
        sa.Column("code", sa.String(120), nullable=False),
        sa.Column("discount_type", sa.String(32), nullable=False, server_default="fixed"),
        sa.Column("discount_value", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        sa.Column("used_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        *timestamp_columns(),
        sa.UniqueConstraint("bot_id", "code", name="uq_promocodes_bot_code"),
    )
    op.create_index("ix_promocodes_bot_id", "promocodes", ["bot_id"])
    op.create_index("ix_promocodes_code", "promocodes", ["code"])


def downgrade() -> None:
    """Русский комментарий: функция `downgrade` в `migrations/versions/0001_initial_multi_bot_schema.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    for table in [
        "promocodes",
        "admin_logs",
        "prompts",
        "ai_generations",
        "reports",
        "payments",
        "orders",
        "products",
        "birth_profiles",
        "users",
        "bot_report_settings",
        "bot_payment_settings",
        "bot_settings",
        "bots",
    ]:
        op.drop_table(table)
