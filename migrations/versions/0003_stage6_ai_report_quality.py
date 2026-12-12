"""stage6 ai report quality fields

Русский комментарий: миграция описывает изменение схемы БД проекта ASTRO AI.

Revision ID: 0003_stage6_ai_report_quality
Revises: 0002_stage3_report_settings
Create Date: 2026-05-22
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_stage6_ai_report_quality"
down_revision = "0002_stage3_report_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Русский комментарий: функция `upgrade` в `migrations/versions/0003_stage6_ai_report_quality.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    with op.batch_alter_table("prompts") as batch_op:
        batch_op.add_column(sa.Column("safety_rules", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("output_structure", sa.Text(), nullable=True))

    with op.batch_alter_table("reports") as batch_op:
        batch_op.add_column(sa.Column("quality_status", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("quality_score", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("quality_warnings", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("quality_errors", sa.JSON(), nullable=True))

    with op.batch_alter_table("ai_generations") as batch_op:
        batch_op.add_column(sa.Column("prompt_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("prompt_type", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("input_tokens", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("output_tokens", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("cost_estimate", sa.Numeric(12, 6), nullable=True))
        batch_op.add_column(sa.Column("prompt_input", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("prompt_output", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("quality_score", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("quality_warnings", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("quality_errors", sa.JSON(), nullable=True))
        batch_op.create_foreign_key(
            "fk_ai_generations_prompt_id_prompts",
            "prompts",
            ["prompt_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_ai_generations_prompt_id", ["prompt_id"])


def downgrade() -> None:
    """Русский комментарий: функция `downgrade` в `migrations/versions/0003_stage6_ai_report_quality.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    with op.batch_alter_table("ai_generations") as batch_op:
        batch_op.drop_index("ix_ai_generations_prompt_id")
        batch_op.drop_constraint("fk_ai_generations_prompt_id_prompts", type_="foreignkey")
        batch_op.drop_column("quality_errors")
        batch_op.drop_column("quality_warnings")
        batch_op.drop_column("quality_score")
        batch_op.drop_column("prompt_output")
        batch_op.drop_column("prompt_input")
        batch_op.drop_column("cost_estimate")
        batch_op.drop_column("output_tokens")
        batch_op.drop_column("input_tokens")
        batch_op.drop_column("prompt_type")
        batch_op.drop_column("prompt_id")

    with op.batch_alter_table("reports") as batch_op:
        batch_op.drop_column("quality_errors")
        batch_op.drop_column("quality_warnings")
        batch_op.drop_column("quality_score")
        batch_op.drop_column("quality_status")

    with op.batch_alter_table("prompts") as batch_op:
        batch_op.drop_column("output_structure")
        batch_op.drop_column("safety_rules")
