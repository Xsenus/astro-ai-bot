"""Русский комментарий: модуль `app/services/bots/session_factory.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


class ExistingSessionFactory:
    """Русский комментарий: класс `ExistingSessionFactory` в `app/services/bots/session_factory.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Context-manager factory that reuses a request/test AsyncSession.

    It lets BotManager/aiogram middlewares run inside FastAPI routes that already
    have a dependency-injected session, including tests with dependency overrides.
    """

    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/bots/session_factory.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    def __call__(self):
        """Русский комментарий: функция `__call__` в `app/services/bots/session_factory.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self

    async def __aenter__(self) -> AsyncSession:
        """Русский комментарий: функция `__aenter__` в `app/services/bots/session_factory.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self.session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        """Русский комментарий: функция `__aexit__` в `app/services/bots/session_factory.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return None
