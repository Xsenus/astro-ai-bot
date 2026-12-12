"""Русский комментарий: покрывает CLI-скрипты и entrypoint-обёртки, чтобы ручные проверки тоже учитывались coverage."""

from __future__ import annotations

import asyncio
import runpy
import sys
import importlib.util
from pathlib import Path

import pytest


def test_export_response_catalog_cli_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: проверяет экспорт, успешный --check и ошибку рассинхронизации JSON-каталога."""

    from scripts import export_response_catalog

    catalog_path = tmp_path / "docs" / "response_catalog.json"
    monkeypatch.setattr(sys, "argv", ["export_response_catalog.py", "--path", str(catalog_path)])
    assert export_response_catalog.main() == 0
    exported = catalog_path.read_text(encoding="utf-8")
    assert '"message_count"' in exported

    monkeypatch.setattr(sys, "argv", ["export_response_catalog.py", "--check", "--path", str(catalog_path)])
    assert export_response_catalog.main() == 0

    catalog_path.write_text(exported.replace('"message_count"', '"broken_count"', 1), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["export_response_catalog.py", "--check", "--path", str(catalog_path)])
    with pytest.raises(SystemExit) as exc:
        export_response_catalog.main()
    assert "out of sync" in str(exc.value)

    missing_path = tmp_path / "missing" / "response_catalog.json"
    monkeypatch.setattr(sys, "argv", ["export_response_catalog.py", "--check", "--path", str(missing_path)])
    with pytest.raises(SystemExit) as missing_exc:
        export_response_catalog.main()
    assert "does not exist" in str(missing_exc.value)


def test_comment_audit_helpers_and_main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Русский комментарий: проверяет аудит русских docstring и ветки успеха/ошибки CLI."""

    from scripts import comment_audit

    source_root = tmp_path / "pkg"
    source_root.mkdir()
    bad_file = source_root / "bad.py"
    bad_file.write_text("def bad():\n    return 1\n", encoding="utf-8")

    monkeypatch.setattr(comment_audit, "ROOT", tmp_path)
    monkeypatch.setattr(comment_audit, "SOURCE_ROOTS", [source_root])

    assert comment_audit.has_russian_text("Русский текст") is True
    assert comment_audit.has_russian_text("English text") is False
    assert comment_audit.iter_python_files() == [bad_file]
    errors = comment_audit.audit_file(bad_file)
    assert any("missing Russian module docstring" in error for error in errors)
    assert comment_audit.main() == 1
    assert "failed" in capsys.readouterr().out

    good_file = source_root / "good.py"
    good_file.write_text(
        '"""Русский комментарий: модуль."""\n\n'
        'class Good:\n    """Русский комментарий: класс."""\n\n'
        '    def method(self):\n        """Русский комментарий: метод."""\n        return 1\n\n'
        'async def async_good():\n    """Русский комментарий: async функция."""\n    return 2\n',
        encoding="utf-8",
    )
    bad_file.unlink()
    assert comment_audit.audit_file(good_file) == []
    assert comment_audit.main() == 0
    assert "passed" in capsys.readouterr().out


def test_static_docker_check_success_and_failure_branches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: проверяет статический Docker-аудит и fail-closed helpers."""

    from scripts import static_docker_check

    assert static_docker_check.contains("abc\nFROM python:3.12-slim", r"FROM\s+python") is True
    static_docker_check.require(True, "не должно падать")
    with pytest.raises(SystemExit):
        static_docker_check.require(False, "ожидаемая ошибка")
    with pytest.raises(SystemExit):
        static_docker_check.fail("ожидаемый fail")

    static_docker_check.check_dockerfile()
    static_docker_check.check_compose()
    static_docker_check.check_env_templates()
    static_docker_check.check_stage7_assets()
    static_docker_check.main()

    monkeypatch.setattr(static_docker_check, "ROOT", tmp_path / "missing-root")
    with pytest.raises(SystemExit):
        static_docker_check.check_dockerfile()


def test_validate_migrations_sqlite_script_with_fake_alembic_and_seed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Русский комментарий: покрывает migration-check CLI без запуска тяжёлых внешних сервисов."""

    real_find_spec = importlib.util.find_spec

    def fake_find_spec(name: str, package: str | None = None):
        """Русский комментарий: обходит test-only stub-модули без __spec__ при импорте CLI."""

        if name in {"aiogram", "aiosqlite"}:
            return object()
        return real_find_spec(name, package)

    monkeypatch.setattr(importlib.util, "find_spec", fake_find_spec)
    from scripts import validate_migrations_sqlite
    import app.database as database
    import app.seed as seed_module

    upgrade_calls: list[tuple[str, str]] = []
    seed_calls: list[str] = []
    generated_paths: list[Path] = []
    environ = validate_migrations_sqlite.os.environ.copy()
    monkeypatch.setattr(validate_migrations_sqlite.os, "environ", environ)

    class FakeEngine:
        """Имитирует привязку SQLAlchemy к временной БД из настроек."""

        @property
        def url(self) -> str:
            """Возвращает URL текущего запуска CLI."""
            return validate_migrations_sqlite.os.environ["DATABASE_URL"]

        async def dispose(self) -> None:
            """Проверяет очистку временных файлов после закрытия соединений."""
            path = Path(self.url.removeprefix("sqlite+aiosqlite:///"))
            path.touch()
            generated_paths.append(path)

    monkeypatch.setattr(database, "engine", FakeEngine())

    def fake_upgrade(cfg: object, revision: str) -> None:
        """Русский комментарий: имитирует Alembic upgrade и фиксирует вызовы."""

        upgrade_calls.append((str(cfg), revision))

    async def fake_seed() -> None:
        """Русский комментарий: имитирует seed без реальной БД."""

        seed_calls.append("seed")

    db_path = tmp_path / "migration_check.db"
    db_path.write_text("old", encoding="utf-8")
    monkeypatch.setattr(validate_migrations_sqlite.command, "upgrade", fake_upgrade)
    monkeypatch.setattr(seed_module, "seed", fake_seed)

    validate_migrations_sqlite.configure_environment(tmp_path / "check.db")
    assert "sqlite+aiosqlite" in validate_migrations_sqlite.os.environ["DATABASE_URL"]

    validate_migrations_sqlite.run_migrations_twice()
    validate_migrations_sqlite.run_seed_twice()
    assert [revision for _, revision in upgrade_calls] == ["head", "head"]
    assert seed_calls == ["seed", "seed"]

    upgrade_calls.clear()
    seed_calls.clear()
    assert validate_migrations_sqlite.main() == 0
    assert db_path.read_text(encoding="utf-8") == "old"
    assert len(generated_paths) == 2
    assert generated_paths[0] != generated_paths[1]
    assert not generated_paths[-1].exists()
    assert [revision for _, revision in upgrade_calls] == ["head", "head"]
    assert seed_calls == ["seed", "seed"]
    assert "seed twice" in capsys.readouterr().out
    monkeypatch.setattr(database, "engine", type("Other", (), {"url": "sqlite://"}))
    with pytest.raises(RuntimeError, match="fresh Python process"):
        validate_migrations_sqlite.main()
    assert len(upgrade_calls) == len(seed_calls) == 2


def test_bot_runner_and_legacy_seed_entrypoints(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: проверяет тонкие entrypoint-обёртки без запуска реального polling или БД."""

    from app.bot import runner
    import app.seed as seed_module

    calls: list[str] = []

    class FakeManager:
        """Русский комментарий: fake BotManager для безопасной проверки runner.main."""

        def __init__(self, session_factory: object) -> None:
            """Русский комментарий: сохраняет факт создания менеджера."""

            calls.append(f"manager:{bool(session_factory)}")

        async def start_polling(self) -> None:
            """Русский комментарий: имитирует запуск polling без Telegram API."""

            calls.append("polling")

    monkeypatch.setattr(runner, "BotManager", FakeManager)
    asyncio.run(runner.main())
    assert calls == ["manager:True", "polling"]

    def fake_run() -> None:
        """Русский комментарий: fake seed.run для проверки scripts.seed как __main__."""

        calls.append("seed-run")

    monkeypatch.setattr(seed_module, "run", fake_run)
    runpy.run_module("scripts.seed", run_name="__main__")
    assert calls[-1] == "seed-run"
def test_report_sample_chapter_link_skips_the_outline():
    """Ссылка из примера ведёт к тексту главы, даже если заголовок повторён в оглавлении."""
    from scripts.build_report_samples import chapter_page, compact

    pages = [compact(line) for line in (
        "Оглавление. Числа для двоих. Годовой план.",
        "Числа для двоих. Выберите один общий шаг.",
        "Ответьте на вопрос месяца.",
    )]
    assert chapter_page(pages, "Числа для двоих", ["Выберите один общий шаг.", "Ответьте на вопрос месяца."]) == 2


def test_report_sample_entry_link_requires_one_page_with_matching_body():
    """Открывает страницу самой карточки и отбрасывает неоднозначный заголовок."""
    from scripts.build_report_samples import compact, sample_entry_page

    entry = {"heading": "Выбрать, что повторить", "paragraphs": ["Сравни две попытки."]}
    pages = [compact(line) for line in (
        "Оглавление. Выбрать, что повторить.",
        "Календарь. Выбрать, что повторить.",
        "Выбрать, что повторить. Сравни две попытки.",
    )]
    assert sample_entry_page(pages, entry, 2) == 3
    assert sample_entry_page(pages + [pages[-1]], entry, 2) is None
    assert sample_entry_page(pages[:2], entry, 2) is None
