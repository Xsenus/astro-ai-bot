"""Русский комментарий: модуль `app/api/routes/telegram.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from typing import Any

from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.services.bots.bot_manager import BotManager
from app.services.bots.session_factory import ExistingSessionFactory

router = APIRouter(prefix="/telegram", tags=["telegram"])


@router.post("/webhook/{bot_id}")
async def telegram_webhook_with_header_secret(
    bot_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Русский комментарий: функция `telegram_webhook_with_header_secret` в `app/api/routes/telegram.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payload = await request.json()
    secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
    return await _handle_update(
        bot_id=bot_id, secret=secret, payload=payload, session=session, require_secret=True, request=request,
    )


@router.post("/webhook/{bot_id}/{secret}")
async def telegram_webhook_with_path_secret(
    bot_id: int,
    secret: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Русский комментарий: функция `telegram_webhook_with_path_secret` в `app/api/routes/telegram.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    payload = await request.json()
    return await _handle_update(
        bot_id=bot_id, secret=secret, payload=payload, session=session, require_secret=True, request=request,
    )


async def _handle_update(
    *,
    bot_id: int,
    secret: str | None,
    payload: dict[str, Any],
    session: AsyncSession,
    require_secret: bool,
    request: Request,
) -> dict[str, Any]:
    """Русский комментарий: функция `_handle_update` в `app/api/routes/telegram.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    runtimes = request.app.state.webhook_fsm
    if bot_id not in runtimes:
        runtimes[bot_id] = (MemoryStorage(), SimpleEventIsolation())
    storage, isolation = runtimes[bot_id]
    manager = BotManager(
        ExistingSessionFactory(session),
        fsm_storage=storage, fsm_isolation=isolation,
    )
    result = await manager.handle_webhook_update(
        bot_id=bot_id,
        payload=payload,
        secret=secret,
        require_secret=require_secret,
    )
    if result.error == "bot_not_found":
        runtimes.pop(bot_id, None)
        raise HTTPException(status_code=404, detail="Bot not found")
    if result.error == "invalid_webhook_secret":
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret")
    if not result.ok:
        raise HTTPException(status_code=500, detail="Telegram update handling failed")
    await session.commit()
    return {
        "status": "ok",
        "bot_id": bot_id,
        "mode": result.mode,
        "live_call_allowed": result.live_call_allowed,
        "simulated": not result.live_call_allowed,
        "simulated_call_count": len(result.simulated_calls),
    }
