"""Русский комментарий: модуль `app/services/admin/logger.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_log import AdminLog


async def log_admin_action(
    session: AsyncSession,
    *,
    admin_username: str | None,
    action: str,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    bot_id: int | None = None,
    payload: dict | None = None,
    request: Request | None = None,
) -> AdminLog:
    """Русский комментарий: функция `log_admin_action` в `app/services/admin/logger.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    log = AdminLog(
        bot_id=bot_id,
        admin_username=admin_username,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        payload=payload,
        ip_address=(request.client.host if request and request.client else None),
        user_agent=(request.headers.get("user-agent") if request else None),
    )
    session.add(log)
    await session.flush()
    return log
