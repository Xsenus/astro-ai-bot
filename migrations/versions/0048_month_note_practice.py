"""Хранит формулу и упражнение, по которым началась месячная запись."""

import sqlalchemy as sa
from alembic import op

revision = "0048_month_note_practice"
down_revision = "0047_practice_repeat_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет исходное упражнение для будущих записей."""
    op.add_column("month_notes", sa.Column("practice", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    """Удаляет сохранённые упражнения, сохраняя тексты заметок."""
    op.drop_column("month_notes", "practice")
