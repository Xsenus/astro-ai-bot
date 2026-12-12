"""Русский комментарий: модуль `app/api/routes/health.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthcheck() -> dict:
    """Русский комментарий: функция `healthcheck` в `app/api/routes/health.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "database": "configured",
        "redis": settings.redis_url,
        "multi_bot": True,
        "telegram_runner": "enabled" if settings.bot_polling_enabled else "disabled",
        "test_mode": settings.bot_test_mode,
    }


@router.get("/health")
async def health() -> dict:
    """Русский комментарий: функция `health` в `app/api/routes/health.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await healthcheck()


@router.get("/health/db")
async def health_db(session: AsyncSession = Depends(get_session)) -> dict:
    """Русский комментарий: функция `health_db` в `app/api/routes/health.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await session.execute(text("select 1"))
    return {"status": "ok", "database": "reachable"}
