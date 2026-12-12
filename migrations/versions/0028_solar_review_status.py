"""Уточняет, за какие периоды сохранены итоги, по содержимому существующих заметок."""

import re

import sqlalchemy as sa
from alembic import op

from app.services.reports.solar_note_content import (
    EMPTY_QUARTER_TEMPLATES, SOLAR_PRIORITY_FIELDS, SOLAR_PRIORITY_MARKER,
)

revision = "0028_solar_review_status"
down_revision = "0027_saved_report_trials"
branch_labels = None
depends_on = None


def _without_observation_pattern() -> str:
    """Сопоставляет блоки планирования в SQL при применении и выгрузке миграции."""
    line_break = r"\r?\n"
    blank_line = line_break * 2
    priority = line_break.join([
        re.escape(SOLAR_PRIORITY_MARKER),
        *(re.escape(f"{label} —") + r"(?: [^\r\n]*)?" for _, label in SOLAR_PRIORITY_FIELDS),
    ])
    quarter_templates = [
        blank_line.join(r"[ \t]*" + re.escape(part) + r"[ \t]*" for part in (marker, *fields))
        for marker, fields in EMPTY_QUARTER_TEMPLATES.items()
    ]
    block = "(?:" + "|".join((priority, *quarter_templates)) + ")"
    return rf"^\s*(?:{block}(?:{blank_line}\s*{block})*)?\s*$"


def upgrade() -> None:
    """Добавляет признак итога с сохранением текста и редакции заметки."""
    op.add_column(
        "solar_journal_notes",
        sa.Column("has_observation", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    notes = sa.table("solar_journal_notes", sa.column("text", sa.String()), sa.column("has_observation", sa.Boolean()))
    op.execute(sa.update(notes).where(notes.c.text.regexp_match(_without_observation_pattern())).values(
        has_observation=False,
    ))


def downgrade() -> None:
    """Удаляет добавленный признак и сохраняет текст заметок."""
    op.drop_column("solar_journal_notes", "has_observation")
