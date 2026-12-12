"""Русский комментарий: модуль `app/services/telegram/dry_run.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, DeleteWebhook, GetMe, SendDocument, SendMessage, SetWebhook, TelegramMethod
from aiogram.types import Message, User


class DryRunTelegramSession(BaseSession):
    """Русский комментарий: класс `DryRunTelegramSession` в `app/services/telegram/dry_run.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Aiogram session that records Telegram API calls without network I/O.

    This lets webhook/dev simulations exercise the real aiogram handlers while
    guaranteeing that no live Telegram API calls are made.
    """

    def __init__(self) -> None:
        """Русский комментарий: функция `__init__` в `app/services/telegram/dry_run.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        super().__init__()
        self.calls: list[dict[str, Any]] = []
        self._message_id = 10_000

    async def close(self) -> None:
        """Русский комментарий: функция `close` в `app/services/telegram/dry_run.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return None

    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes, None]:
        """Русский комментарий: функция `stream_content` в `app/services/telegram/dry_run.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if False:  # pragma: no cover - keeps this an async generator
            yield b""
        return

    async def make_request(
        self,
        bot: Any,
        method: TelegramMethod[Any],
        timeout: int | None = None,
    ) -> Any:
        """Русский комментарий: функция `make_request` в `app/services/telegram/dry_run.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        method_name = type(method).__name__
        try:
            payload = method.model_dump(mode="json", exclude_none=True, warnings=False)
        except Exception:
            payload = {"repr": repr(method)}
        self.calls.append({"method": method_name, "payload": payload})

        if isinstance(method, SendMessage):
            return self._message(chat_id=int(method.chat_id), text=method.text or "", bot=bot)
        if isinstance(method, SendDocument):
            return self._message(chat_id=int(method.chat_id), text=method.caption or "", bot=bot)
        if isinstance(method, AnswerCallbackQuery | SetWebhook | DeleteWebhook):
            return True
        if isinstance(method, GetMe):
            return User(id=1000000000, is_bot=True, first_name="ASTRO Dry Run", username="astro_dry_run_bot")
        # Most rarely used methods in MVP handlers return bool or are ignored.
        return True

    def _message(self, *, chat_id: int, text: str, bot: Any) -> Message:
        """Русский комментарий: функция `_message` в `app/services/telegram/dry_run.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self._message_id += 1
        return Message.model_validate(
            {
                "message_id": self._message_id,
                "date": int(datetime.now(UTC).timestamp()),
                "chat": {"id": chat_id, "type": "private"},
                "text": text,
            },
            context={"bot": bot},
        )


async def close_bot_safely(bot: Any) -> None:
    """Русский комментарий: функция `close_bot_safely` в `app/services/telegram/dry_run.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    session = getattr(bot, "session", None)
    if session is not None:
        await session.close()
    await asyncio.sleep(0)
