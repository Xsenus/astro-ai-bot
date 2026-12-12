"""stage3 report settings fields

Русский комментарий: миграция описывает изменение схемы БД проекта ASTRO AI.

Revision ID: 0002_stage3_report_settings
Revises: 0001_initial_multi_bot
Create Date: 2026-05-21
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_stage3_report_settings"
down_revision = "0001_initial_multi_bot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Русский комментарий: функция `upgrade` в `migrations/versions/0002_stage3_report_settings_fields.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    with op.batch_alter_table("bot_report_settings") as batch_op:
        batch_op.add_column(sa.Column("cover_title", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("cover_subtitle", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("contact_text", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("support_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    """Русский комментарий: функция `downgrade` в `migrations/versions/0002_stage3_report_settings_fields.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    with op.batch_alter_table("bot_report_settings") as batch_op:
        batch_op.drop_column("support_url")
        batch_op.drop_column("contact_text")
        batch_op.drop_column("cover_subtitle")
        batch_op.drop_column("cover_title")
