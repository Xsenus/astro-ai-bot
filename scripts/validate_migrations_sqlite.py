#!/usr/bin/env python
"""Русский комментарий: проверяет Alembic и seed на SQLite test DB с test-only shims при необходимости."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if importlib.util.find_spec("aiosqlite") is None:
    from tests._compat import aiosqlite_stub as _aiosqlite_stub

    sys.modules.setdefault("aiosqlite", _aiosqlite_stub)

if importlib.util.find_spec("aiogram") is None:
    from tests._compat.aiogram_stub import install as _install_aiogram_stub

    _install_aiogram_stub()

from alembic import command
from alembic.config import Config


def configure_environment(db_path: Path) -> None:
    """Русский комментарий: выставляет безопасный test env без live Telegram/payment/OpenAI."""

    os.environ.update(
        {
            "APP_ENV": "test",
            "DEBUG": "true",
            "DATABASE_URL": f"sqlite+aiosqlite:///{db_path.as_posix()}",
            "SEED_DEMO_DATA": "true",
            "TELEGRAM_STARS_LIVE_PILOT": "null",
            "SECRET_KEY": "test-secret",
            "TOKEN_ENCRYPTION_KEY": "replace-with-fernet-key",
            "ADMIN_USERNAME": "admin",
            "ADMIN_PASSWORD": "password",
            "BOT_POLLING_ENABLED": "false",
            "BOT_WEBHOOK_ENABLED": "false",
            "ALLOW_LIVE_TELEGRAM_CALLS": "false",
            "ALLOW_LIVE_PAYMENT_CALLS": "false",
            "ALLOW_LIVE_AI_CALLS": "false",
            "DEFAULT_PAYMENT_PROVIDER": "mock",
            "FILE_STORAGE_PATH": "storage",
            "PDF_RENDER_ENGINE": "fallback",
            "PDF_ENGINE": "fallback",
        }
    )


def run_migrations_twice() -> None:
    """Русский комментарий: применяет Alembic дважды, чтобы проверить идемпотентность."""

    cfg = Config(str(ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")


def run_seed_twice() -> None:
    """Русский комментарий: запускает seed дважды и проверяет отсутствие дублей на уровне ошибок."""

    import asyncio

    from app.database import engine
    from app.seed import seed

    async def verify() -> None:
        """Закрывает соединения до удаления временного каталога на Windows."""
        try:
            await seed()
            await seed()
        finally:
            await engine.dispose()

    asyncio.run(verify())


def main() -> int:
    """Русский комментарий: основной entrypoint проверки миграций и seed."""

    with TemporaryDirectory(prefix="astro-migrations-") as folder:
        configure_environment(Path(folder) / "check.db")
        from app.database import engine

        if str(engine.url) != os.environ["DATABASE_URL"]:
            raise RuntimeError("Run the migration check in a fresh Python process")
        run_migrations_twice()
        run_seed_twice()
    print("[migration-check] alembic upgrade head twice: passed")
    print("[migration-check] seed twice: passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
