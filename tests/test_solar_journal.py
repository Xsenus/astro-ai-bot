"""Проверяет выбор следующей сверки и порядок записей годового дневника."""

from importlib import import_module

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text

from app.services.reports.solar_journal import _journal_review
from app.services.reports.solar_note_content import EMPTY_QUARTER_TEMPLATES, merge_chat_solar_priority, solar_note_observation


def test_solar_journal_review_uses_period_order_and_suggests_a_live_unwritten_period():
    """Выбирает записи по порядку цикла и учитывает последний день текущего периода."""
    periods = [
        {"number": 1, "end_date": "2028-01-31", "observation": ""},
        {"number": 2, "end_date": "2028-02-29", "observation": "Записано после периода 3"},
        {"number": 3, "end_date": "2028-03-31", "observation": "Записано раньше периода 2"},
        {"number": 4, "end_date": "2028-04-30", "observation": ""},
    ]
    assert _journal_review(periods, "2028-01-31")["upcoming"] == 1
    in_progress = _journal_review(periods, "2028-02-29")
    assert in_progress["upcoming"] == 4
    assert in_progress["recorded"] == [2, 3]
    assert "Что изменилось" in in_progress["question"]
    ended = _journal_review(periods, "2028-05-01")
    assert ended["upcoming"] is None and "следующий цикл" in ended["question"]


def test_solar_priority_replaces_only_its_own_block():
    """Сохраняет обычную заметку и обновляет приоритет одним блоком."""
    source = "Отдельное наблюдение.\n\nСверка квартала · свой текст"
    first = merge_chat_solar_priority(source, "Рисовать раз в неделю\nОдна зарисовка\nДва рисунка за месяц")
    result = merge_chat_solar_priority(first, "Читать по вечерам\nДесять страниц")
    assert result.startswith(source + "\n\n")
    assert result.count("Мой приоритет") == 1 and "Два рисунка" not in result
    assert result.endswith("Приоритет — Читать по вечерам\nПризнак результата — Десять страниц\nИсходная точка —")
    with pytest.raises(ValueError, match="отдельными строками"):
        merge_chat_solar_priority(first, "Только приоритет")


def test_observation_ignores_priority_and_unfilled_quarter_templates():
    """Отделяет заполненный приоритет и каркас сверки от результата."""
    priority = merge_chat_solar_priority("", "Рисовать раз в неделю\nОдна зарисовка")
    templates = ["\n\n".join((marker, *fields)) for marker, fields in EMPTY_QUARTER_TEMPLATES.items()]
    raw = "\n\n".join((priority, *templates, priority))
    assert solar_note_observation(raw) == ""
    assert solar_note_observation(raw + "\r\n\r\nЗарисовка получилась.") == "Зарисовка получилась."
    filled = templates[1].replace("Что попробовал —", "Что попробовал — Рисовал по субботам.")
    assert solar_note_observation("\n\n".join((priority, filled))) == filled
    # Если пользователь сам написал заголовок и обычный текст, они остаются частью наблюдения.
    assert solar_note_observation("Мой приоритет\nСегодня успела закончить эскиз.") == (
        "Мой приоритет\nСегодня успела закончить эскиз."
    )


def test_solar_observation_migration_preserves_existing_text_and_revision():
    """Вычисляет признаки для старых записей и проверяет обратный переход схемы."""
    engine = create_engine("sqlite://")
    migration = import_module("migrations.versions.0028_solar_review_status")
    priority = merge_chat_solar_priority("", "Рисовать по выходным\nГотовый рисунок")
    marker, fields = next(iter(EMPTY_QUARTER_TEMPLATES.items()))
    empty_template = "\n\n".join((marker, *fields))
    rows = [
        priority, "Зарисовка получилась.\n\n" + priority, empty_template,
        priority + "\n\n" + empty_template, empty_template.replace(fields[0], fields[0] + " Сделала пробу."),
    ]
    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE solar_journal_notes (
                report_id INTEGER, period INTEGER, text TEXT, revision TEXT, PRIMARY KEY (report_id, period)
            )
        """))
        connection.execute(
            text("INSERT INTO solar_journal_notes VALUES (1, :period, :body, 'original')"),
            [{"period": period, "body": body} for period, body in enumerate(rows, 1)],
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            upgraded = connection.execute(
                text("SELECT text, revision, has_observation FROM solar_journal_notes ORDER BY period"),
            ).all()
            assert upgraded == [(body, "original", int(bool(solar_note_observation(body)))) for body in rows]
            migration.downgrade()
        assert connection.execute(text("SELECT text, revision FROM solar_journal_notes ORDER BY period")).all() == [
            (body, "original") for body in rows
        ]
    engine.dispose()
