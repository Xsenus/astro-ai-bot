"""Русский комментарий: модуль `app/services/bots/bot_manager.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
import logging
import secrets
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

from aiogram import Bot as AiogramBot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramNetworkError, TelegramServerError
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers import build_root_router
from app.bot.languages import localize_request, localize_update
from app.bot.middlewares.bot_context import BotContextMiddleware
from app.bot.middlewares.database import DatabaseSessionMiddleware
from app.bot.middlewares.logging import UpdateLoggingMiddleware
from app.config import settings
from app.services.bots.bot_registry import BotRegistry, RegisteredBot
from app.services.bots.telegram_settings import mark_bot_update_processed, set_bot_runtime_error
from app.services.telegram.api_session import telegram_session_options
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryService

logger = logging.getLogger(__name__)

DRY_RUN_TOKEN = "1000000000:SIMULATED_TELEGRAM_TOKEN_DO_NOT_USE"
POLLING_START_RETRY_DELAYS = (1, 3, 8, 15)


@dataclass(frozen=True)
class TelegramUpdateHandlingResult:
    """Русский комментарий: класс `TelegramUpdateHandlingResult` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot_id: int
    ok: bool
    mode: str
    live_call_allowed: bool
    simulated_calls: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


class BotManager:
    """Русский комментарий: класс `BotManager` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Loads active Telegram bots and handles polling/webhook runtime per bot.

    Missing or invalid tokens affect only that bot. API, admin and other bot
    runtimes continue working. When ALLOW_LIVE_TELEGRAM_CALLS=false, the manager
    can still process simulated/dev/webhook updates with a dry-run Telegram
    session that never performs network calls.
    """

    def __init__(
        self, session_factory: async_sessionmaker, registry: BotRegistry | None = None, *,
        fsm_storage: MemoryStorage | None = None, fsm_isolation: SimpleEventIsolation | None = None,
    ):
        """Русский комментарий: функция `__init__` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session_factory = session_factory
        self.registry = registry or BotRegistry()
        self.fsm_storage = fsm_storage
        self.fsm_isolation = fsm_isolation
        self.dispatchers: dict[int, Dispatcher] = {}
        self.telegram_bots: dict[int, AiogramBot] = {}
        self._polling_tasks: dict[int, asyncio.Task] = {}

    async def refresh(self) -> list[RegisteredBot]:
        """Русский комментарий: функция `refresh` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        async with self.session_factory() as session:
            bots = await self.registry.load_active_bots(session)
        for registered in bots:
            if registered.id in self.dispatchers:
                continue
            if settings.allow_live_telegram_calls and registered.token:
                try:
                    self.telegram_bots[registered.id] = self._create_aiogram_bot(registered, dry_run=False)
                    self.dispatchers[registered.id] = self._build_dispatcher(registered.id)
                except Exception as exc:  # noqa: BLE001 - keep other bots running
                    logger.warning("Bot %s was not initialized: %s", registered.safe_log_label, exc)
                    await self._store_runtime_error(registered.id, str(exc))
            else:
                if not registered.token:
                    logger.warning("Telegram bot %s is active but token is missing or invalid", registered.safe_log_label)
                elif not settings.allow_live_telegram_calls:
                    logger.info("Telegram bot %s loaded in dry-run mode", registered.safe_log_label)
        return bots

    def polling_active(self, bot_id: int) -> bool:
        """Показывает, что задача получения обновлений этого бота ещё выполняется."""
        task = self._polling_tasks.get(bot_id)
        return task is not None and not task.done()

    async def start_polling(self) -> None:
        """Русский комментарий: функция `start_polling` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not settings.bot_polling_enabled:
            logger.info("Telegram bot runner disabled: BOT_POLLING_ENABLED=false")
            await self.refresh()
            return
        if not settings.allow_live_telegram_calls:
            logger.warning(
                "Telegram polling was requested, but ALLOW_LIVE_TELEGRAM_CALLS=false. "
                "Polling tasks are not started; API/admin remain available."
            )
            await self.refresh()
            return
        if settings.bot_test_mode:
            logger.info("Telegram bot runner dry-run: BOT_TEST_MODE=true, polling tasks are not started")
            await self.refresh()
            return

        if not self.dispatchers:
            await self.refresh()
        for bot_id, dispatcher in self.dispatchers.items():
            if bot_id in self._polling_tasks:
                continue
            bot = self.telegram_bots[bot_id]
            self._polling_tasks[bot_id] = asyncio.create_task(
                self._run_polling_for_bot(bot_id, dispatcher, bot),
                name=f"telegram-bot-{bot_id}",
            )
        if not self._polling_tasks:
            logger.info("Telegram polling enabled, but no active bots with valid tokens were found")

    async def _run_polling_for_bot(self, bot_id: int, dispatcher: Dispatcher, bot: AiogramBot) -> None:
        """Повторяет запуск, когда первоначальный запрос к Telegram временно недоступен."""
        try:
            allowed = dispatcher.resolve_used_update_types()
            for delay in (*POLLING_START_RETRY_DELAYS, None):
                try:
                    # Сигналами процесса управляет Uvicorn. Диспетчер завершается через stop_polling.
                    await dispatcher.start_polling(bot, allowed_updates=allowed, handle_signals=False)
                    return
                except (TelegramNetworkError, TelegramServerError):
                    if delay is None:
                        raise
                    logger.warning("Telegram polling for bot_id=%s is temporarily unavailable; retry in %ss", bot_id, delay)
                    await asyncio.sleep(delay)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - one bot must not crash app
            logger.exception("Telegram polling failed for bot_id=%s", bot_id)
            await self._store_runtime_error(bot_id, str(exc))

    async def shutdown(self) -> None:
        """Русский комментарий: функция `shutdown` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        async def stop(bot_id: int, task: asyncio.Task) -> None:
            """Дожидается обработчиков или прерывает паузу перед повторным подключением."""
            if task.done():
                return
            dispatcher = self.dispatchers.get(bot_id)
            if dispatcher is not None and hasattr(dispatcher, "stop_polling"):
                try:
                    await dispatcher.stop_polling()
                    return
                except RuntimeError:
                    # Во время повтора getMe диспетчер ещё не запущен.
                    pass
            task.cancel()

        await asyncio.gather(*(stop(bot_id, task) for bot_id, task in self._polling_tasks.items()))
        for task in self._polling_tasks.values():
            with suppress(asyncio.CancelledError):
                await task
        self._polling_tasks.clear()
        for bot_id in list(self.telegram_bots):
            await self.stop_bot(bot_id)

    async def stop_bot(self, bot_id: int) -> None:
        """Русский комментарий: функция `stop_bot` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        bot = self.telegram_bots.pop(bot_id, None)
        self.dispatchers.pop(bot_id, None)
        self.registry.unregister(bot_id)
        if bot:
            await bot.session.close()

    async def handle_webhook_update(
        self,
        *,
        bot_id: int,
        payload: dict[str, Any],
        secret: str | None = None,
        require_secret: bool = True,
    ) -> TelegramUpdateHandlingResult:
        """Русский комментарий: функция `handle_webhook_update` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        registered = await self._get_or_load_bot(bot_id)
        if registered is None:
            return TelegramUpdateHandlingResult(
                bot_id=bot_id,
                ok=False,
                mode="webhook",
                live_call_allowed=settings.allow_live_telegram_calls,
                error="bot_not_found",
            )
        if require_secret and registered.webhook_secret and not secrets.compare_digest(secret or "", registered.webhook_secret):
            return TelegramUpdateHandlingResult(
                bot_id=bot_id,
                ok=False,
                mode="webhook",
                live_call_allowed=settings.allow_live_telegram_calls,
                error="invalid_webhook_secret",
            )
        return await self.process_update(bot_id=bot_id, payload=payload, mode="webhook")

    async def process_update(
        self,
        *,
        bot_id: int,
        payload: dict[str, Any],
        mode: str = "dev-simulation",
    ) -> TelegramUpdateHandlingResult:
        """Русский комментарий: функция `process_update` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        registered = await self._get_or_load_bot(bot_id)
        if registered is None:
            return TelegramUpdateHandlingResult(
                bot_id=bot_id,
                ok=False,
                mode=mode,
                live_call_allowed=settings.allow_live_telegram_calls,
                error="bot_not_found",
            )

        live = settings.allow_live_telegram_calls and bool(registered.token)
        dry_run = not live
        if settings.allow_live_telegram_calls and not registered.token:
            return TelegramUpdateHandlingResult(
                bot_id=bot_id,
                ok=False,
                mode=mode,
                live_call_allowed=True,
                error="telegram_token_missing",
            )

        dispatcher = self.dispatchers.get(bot_id) or self._build_dispatcher(bot_id)
        bot = self.telegram_bots.get(bot_id) if live else None
        created_bot = False
        if bot is None:
            bot = self._create_aiogram_bot(registered, dry_run=dry_run)
            created_bot = True
        try:
            update = Update.model_validate(payload, context={"bot": bot})
            await dispatcher.feed_update(bot, update)
            simulated_calls = []
            if isinstance(bot.session, DryRunTelegramSession):
                simulated_calls = list(bot.session.calls)
            async with self.session_factory() as session:
                await mark_bot_update_processed(session, bot_id=bot_id)
                await set_bot_runtime_error(session, bot_id=bot_id, error=None)
                await session.commit()
            return TelegramUpdateHandlingResult(
                bot_id=bot_id,
                ok=True,
                mode=mode,
                live_call_allowed=settings.allow_live_telegram_calls,
                simulated_calls=simulated_calls,
            )
        except Exception as exc:  # noqa: BLE001 - surfaced safely at HTTP/dev boundary
            logger.exception("Telegram update handling failed for bot_id=%s mode=%s", bot_id, mode)
            await self._store_runtime_error(bot_id, str(exc))
            return TelegramUpdateHandlingResult(
                bot_id=bot_id,
                ok=False,
                mode=mode,
                live_call_allowed=settings.allow_live_telegram_calls,
                error=str(exc),
            )
        finally:
            if created_bot:
                await bot.session.close()

    async def send_message(self, *, bot_id: int, telegram_id: int, text: str) -> bool:
        """Русский комментарий: функция `send_message` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        async with self.session_factory() as session:
            result = await TelegramDeliveryService(session).send_message(
                bot_id=bot_id,
                telegram_id=telegram_id,
                text=text,
            )
            await session.commit()
            return result.ok

    async def send_document(self, *, bot_id: int, telegram_id: int, file_path: str, caption: str | None = None) -> bool:
        """Русский комментарий: функция `send_document` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        async with self.session_factory() as session:
            result = await TelegramDeliveryService(session).send_document(
                bot_id=bot_id,
                telegram_id=telegram_id,
                file_path=file_path,
                caption=caption,
            )
            await session.commit()
            return result.ok

    async def set_webhook_prepared_only(self, *, bot_id: int, url: str, secret: str) -> dict[str, Any]:
        """Русский комментарий: функция `set_webhook_prepared_only` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        """Return a safe setWebhook payload. It never executes a live Telegram call."""
        registered = await self._get_or_load_bot(bot_id)
        if registered is None:
            raise ValueError("Bot not found")
        return {
            "bot_id": bot_id,
            "method": "setWebhook",
            "url": url,
            "secret_token": "masked",
            "live_call_allowed": settings.allow_live_telegram_calls,
        }

    async def _get_or_load_bot(self, bot_id: int) -> RegisteredBot | None:
        """Русский комментарий: функция `_get_or_load_bot` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        registered = self.registry.get_by_id(bot_id)
        if registered is not None:
            return registered
        async with self.session_factory() as session:
            return await self.registry.load_bot(session, bot_id)

    async def _store_runtime_error(self, bot_id: int, message: str | None) -> None:
        """Русский комментарий: функция `_store_runtime_error` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        async with self.session_factory() as session:
            await set_bot_runtime_error(session, bot_id=bot_id, error=message)
            await session.commit()

    def _create_aiogram_bot(self, registered: RegisteredBot, *, dry_run: bool) -> AiogramBot:
        """Русский комментарий: функция `_create_aiogram_bot` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        token = registered.token or DRY_RUN_TOKEN
        session_options = {"session": DryRunTelegramSession()} if dry_run else telegram_session_options()
        try:
            client = AiogramBot(
                token=token,
                default=DefaultBotProperties(parse_mode=settings.telegram_default_parse_mode or None),
                **session_options,
            )
            if hasattr(client.session, "middleware"):
                client.session.middleware(localize_request)
            return client
        except Exception as exc:  # noqa: BLE001
            if not dry_run:
                raise
            logger.warning("Dry-run bot creation failed for bot_id=%s: %s", registered.id, exc)
            return AiogramBot(
                token=DRY_RUN_TOKEN,
                session=DryRunTelegramSession(),
                default=DefaultBotProperties(parse_mode=settings.telegram_default_parse_mode or None),
            )

    def _build_dispatcher(self, bot_id: int) -> Dispatcher:
        """Русский комментарий: функция `_build_dispatcher` в `app/services/bots/bot_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        dispatcher = Dispatcher(
            storage=self.fsm_storage or MemoryStorage(),
            events_isolation=self.fsm_isolation or SimpleEventIsolation(),
        )
        dispatcher.update.outer_middleware(DatabaseSessionMiddleware(self.session_factory))
        dispatcher.update.outer_middleware(BotContextMiddleware(bot_id, self.session_factory))
        dispatcher.update.outer_middleware(localize_update)
        dispatcher.update.outer_middleware(UpdateLoggingMiddleware())
        dispatcher.include_router(build_root_router())
        return dispatcher
