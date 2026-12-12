"""Русский комментарий: файл `tests/_compat/aiosqlite_stub.py` описывает часть проекта ASTRO AI.

Tiny test-only aiosqlite compatibility layer.

This is used only when the real `aiosqlite` package is unavailable in the
execution sandbox. Project/Docker environments should install the real package
from requirements.txt.
"""
from __future__ import annotations

import asyncio
import sqlite3
from types import SimpleNamespace
from typing import Any

# DB-API attributes expected by SQLAlchemy's sqlite+aiosqlite dialect.
DatabaseError = sqlite3.DatabaseError
Error = sqlite3.Error
IntegrityError = sqlite3.IntegrityError
NotSupportedError = sqlite3.NotSupportedError
OperationalError = sqlite3.OperationalError
ProgrammingError = sqlite3.ProgrammingError
sqlite_version = sqlite3.sqlite_version
sqlite_version_info = sqlite3.sqlite_version_info


class _Tx:
    """Русский комментарий: класс `_Tx` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, connection: "Connection") -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.connection = connection

    def put_nowait(self, item: tuple[asyncio.Future, Any]) -> None:
        """Русский комментарий: функция `put_nowait` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        future, function = item
        try:
            result = function()
        except Exception as exc:  # pragma: no cover - mirrors async worker failure
            future.set_exception(exc)
        else:
            future.set_result(result)


class Cursor:
    """Русский комментарий: класс `Cursor` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, cursor: sqlite3.Cursor) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._cursor = cursor

    @property
    def description(self):
        """Русский комментарий: функция `description` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._cursor.description

    @property
    def lastrowid(self):
        """Русский комментарий: функция `lastrowid` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        """Русский комментарий: функция `rowcount` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._cursor.rowcount

    async def execute(self, operation: str, parameters: Any = None):
        """Русский комментарий: функция `execute` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if parameters is None:
            self._cursor.execute(operation)
        else:
            self._cursor.execute(operation, parameters)
        return self

    async def executemany(self, operation: str, seq_of_parameters: Any):
        """Русский комментарий: функция `executemany` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._cursor.executemany(operation, seq_of_parameters)
        return self

    async def fetchone(self):
        """Русский комментарий: функция `fetchone` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._cursor.fetchone()

    async def fetchmany(self, size: int | None = None):
        """Русский комментарий: функция `fetchmany` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._cursor.fetchmany(size or self._cursor.arraysize)

    async def fetchall(self):
        """Русский комментарий: функция `fetchall` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._cursor.fetchall()

    async def close(self) -> None:
        """Русский комментарий: функция `close` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._cursor.close()


class Connection:
    """Русский комментарий: класс `Connection` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, database: str, **kwargs: Any) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        kwargs.setdefault("check_same_thread", False)
        self._conn = sqlite3.connect(database, **kwargs)
        self._conn.row_factory = None
        self._tx = _Tx(self)
        self._thread = SimpleNamespace(daemon=True)

    def __await__(self):
        """Русский комментарий: функция `__await__` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        async def _ready():
            """Русский комментарий: функция `_ready` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
            return self

        return _ready().__await__()

    @property
    def isolation_level(self):
        """Русский комментарий: функция `isolation_level` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self._conn.isolation_level

    @isolation_level.setter
    def isolation_level(self, value):
        """Русский комментарий: функция `isolation_level` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._conn.isolation_level = value

    async def cursor(self) -> Cursor:
        """Русский комментарий: функция `cursor` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return Cursor(self._conn.cursor())

    async def execute(self, operation: str, parameters: Any = None) -> Cursor:
        """Русский комментарий: функция `execute` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        cursor = await self.cursor()
        await cursor.execute(operation, parameters)
        return cursor

    async def executemany(self, operation: str, seq_of_parameters: Any) -> Cursor:
        """Русский комментарий: функция `executemany` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        cursor = await self.cursor()
        await cursor.executemany(operation, seq_of_parameters)
        return cursor

    async def commit(self) -> None:
        """Русский комментарий: функция `commit` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._conn.commit()

    async def rollback(self) -> None:
        """Русский комментарий: функция `rollback` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._conn.rollback()

    async def close(self) -> None:
        """Русский комментарий: функция `close` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._conn.close()

    async def create_function(self, *args: Any, **kwargs: Any) -> None:
        """Русский комментарий: функция `create_function` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._conn.create_function(*args, **kwargs)

    def stop(self) -> None:
        """Русский комментарий: функция `stop` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._conn.close()


def connect(database: str, **kwargs: Any) -> Connection:
    """Русский комментарий: функция `connect` в `tests/_compat/aiosqlite_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return Connection(database, **kwargs)
