"""ai cost cache and audit fields

Русский комментарий: миграция описывает изменение схемы БД проекта ASTRO AI.

Revision ID: 0004_ai_cost_cache
Revises: 0003_stage6_ai_report_quality
Create Date: 2026-05-25
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_ai_cost_cache"
down_revision = "0003_stage6_ai_report_quality"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Русский комментарий: функция `upgrade` в `migrations/versions/0004_ai_cost_cache_and_audit.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    op.create_table(
        "ai_report_cache",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bot_id", sa.Integer(), sa.ForeignKey("bots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint", sa.String(length=128), nullable=False),
        sa.Column("product_code", sa.String(length=120), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="ru"),
        sa.Column("provider", sa.String(length=64), nullable=False, server_default="local_template"),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("prompt_id", sa.Integer(), nullable=True),
        sa.Column("prompt_version", sa.String(length=64), nullable=True),
        sa.Column("strategy_version", sa.String(length=64), nullable=False, server_default="v1"),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("quality_status", sa.String(length=64), nullable=False, server_default="passed"),
        sa.Column("quality_score", sa.Integer(), nullable=True),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_estimate", sa.Numeric(12, 6), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_ai_report_cache_bot_id", "ai_report_cache", ["bot_id"])
    op.create_index("ix_ai_report_cache_fingerprint", "ai_report_cache", ["fingerprint"], unique=True)
    op.create_index("ix_ai_report_cache_product_code", "ai_report_cache", ["product_code"])
    op.create_index("ix_ai_report_cache_expires_at", "ai_report_cache", ["expires_at"])

    with op.batch_alter_table("ai_generations") as batch_op:
        batch_op.add_column(sa.Column("generation_source", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("cache_fingerprint", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("cached_input_tokens", sa.Integer(), nullable=True))
        batch_op.create_index("ix_ai_generations_generation_source", ["generation_source"])
        batch_op.create_index("ix_ai_generations_cache_fingerprint", ["cache_fingerprint"])


def downgrade() -> None:
    """Русский комментарий: функция `downgrade` в `migrations/versions/0004_ai_cost_cache_and_audit.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    with op.batch_alter_table("ai_generations") as batch_op:
        batch_op.drop_index("ix_ai_generations_cache_fingerprint")
        batch_op.drop_index("ix_ai_generations_generation_source")
        batch_op.drop_column("cached_input_tokens")
        batch_op.drop_column("cache_fingerprint")
        batch_op.drop_column("generation_source")

    op.drop_index("ix_ai_report_cache_expires_at", table_name="ai_report_cache")
    op.drop_index("ix_ai_report_cache_product_code", table_name="ai_report_cache")
    op.drop_index("ix_ai_report_cache_fingerprint", table_name="ai_report_cache")
    op.drop_index("ix_ai_report_cache_bot_id", table_name="ai_report_cache")
    op.drop_table("ai_report_cache")
