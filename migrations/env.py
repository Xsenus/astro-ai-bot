"""Русский комментарий: модуль `migrations/env.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.config import settings
from app.database import Base
import app.models  # noqa: F401 - import models so Base.metadata contains every table

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _is_async_url(url: str) -> bool:
    """Русский комментарий: функция `_is_async_url` в `migrations/env.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return "+asyncpg" in url or "+aiosqlite" in url


def run_migrations_offline() -> None:
    # Offline mode needs only a URL string. Use the sync URL where possible so
    # generated SQL is dialect-correct even when the runtime uses asyncpg.
    """Русский комментарий: функция `run_migrations_offline` в `migrations/env.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    context.configure(
        url=settings.sync_database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Русский комментарий: функция `do_run_migrations` в `migrations/env.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Русский комментарий: функция `run_async_migrations` в `migrations/env.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    configuration = config.get_section(config.config_ini_section, {}) or {}
    configuration["sqlalchemy.url"] = settings.async_database_url
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_sync_migrations() -> None:
    """Русский комментарий: функция `run_sync_migrations` в `migrations/env.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    configuration = config.get_section(config.config_ini_section, {}) or {}
    configuration["sqlalchemy.url"] = settings.sync_database_url
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        do_run_migrations(connection)
    connectable.dispose()


def run_migrations_online() -> None:
    """Русский комментарий: функция `run_migrations_online` в `migrations/env.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if _is_async_url(settings.async_database_url):
        asyncio.run(run_async_migrations())
    else:
        run_sync_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
