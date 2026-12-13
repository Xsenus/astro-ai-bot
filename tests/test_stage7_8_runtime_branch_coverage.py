"""Русский комментарий: Stage 7.8 добирает runtime-ветки без live Telegram/OpenAI."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from aiogram.methods import AnswerCallbackQuery, DeleteWebhook, GetMe, SendDocument, SendMessage, SetWebhook
from aiogram.types import TelegramObject

from app.bot.middlewares.bot_context import BotContextMiddleware
from app.config import settings
from app.services.ai.base import AIGenerationResult, AIProvider
from app.services.analysis.base import AnalysisContext
from app.services.analysis.message_analyzer import MessageAnalysisService
from app.services.analysis.knowledge_base import LocalKnowledgeBaseService
from app.services.content.local_intent import LocalIntent
from app.services.content.response_catalog import DEFAULT_UNKNOWN_RESPONSE_KEY, ResponseCatalog
from app.services.bots.bot_manager import BotManager
from app.services.bots.bot_registry import RegisteredBot
from app.services.telegram.dry_run import DryRunTelegramSession, close_bot_safely


class FakeSession:
    """Русский комментарий: минимальная async-сессия для middleware/manager тестов."""

    def __init__(self) -> None:
        """Русский комментарий: фиксирует commit/rollback/close события."""

        self.committed = False
        self.rolled_back = False
        self.closed = False

    async def commit(self) -> None:
        """Русский комментарий: отмечает успешное завершение unit-of-work."""

        self.committed = True

    async def rollback(self) -> None:
        """Русский комментарий: отмечает откат unit-of-work."""

        self.rolled_back = True

    async def close(self) -> None:
        """Русский комментарий: закрывает fake session."""

        self.closed = True


class FakeSessionContext:
    """Русский комментарий: async context manager, похожий на async_sessionmaker()."""

    def __init__(self, session: FakeSession) -> None:
        """Русский комментарий: хранит session для входа в контекст."""

        self.session = session

    async def __aenter__(self) -> FakeSession:
        """Русский комментарий: возвращает fake session."""

        return self.session

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        """Русский комментарий: закрытие контекста не скрывает исключения."""

        return None


class FakeSessionFactory:
    """Русский комментарий: callable-фабрика async context managers для тестов."""

    def __init__(self, session: FakeSession | None = None) -> None:
        """Русский комментарий: создаёт или принимает fake session."""

        self.session = session or FakeSession()

    def __call__(self) -> FakeSessionContext:
        """Русский комментарий: возвращает async context manager."""

        return FakeSessionContext(self.session)


class FakeBotRepository:
    """Русский комментарий: подменяет BotRepository, чтобы middleware не ходил в БД."""

    def __init__(self, session: FakeSession) -> None:
        """Русский комментарий: session сохраняется только для проверки факта вызова."""

        self.session = session

    async def get(self, bot_id: int) -> dict[str, Any]:
        """Русский комментарий: возвращает безопасный fake bot payload."""

        return {"id": bot_id, "slug": "fake"}


class ErrorAIProvider(AIProvider):
    """Русский комментарий: fake provider возвращает ошибку без сетевого вызова."""

    provider_name = "fake-error"

    async def generate_text(self, system_prompt: str, user_prompt: str, metadata: dict[str, Any] | None = None) -> AIGenerationResult:
        """Русский комментарий: имитирует ошибку OpenAI provider."""

        return AIGenerationResult(
            content_text="",
            model="fake",
            provider=self.provider_name,
            cost_estimate=Decimal("0"),
            error_code="fake_error",
            error_message="safe fake error",
            finish_reason="error",
        )


class PlainTextAIProvider(AIProvider):
    """Русский комментарий: fake provider возвращает не-JSON текст для parse fallback."""

    provider_name = "fake-plain"

    async def generate_text(self, system_prompt: str, user_prompt: str, metadata: dict[str, Any] | None = None) -> AIGenerationResult:
        """Русский комментарий: имитирует успешный plain-text ответ внешнего AI."""

        return AIGenerationResult(
            content_text="Обычный текст без JSON, но безопасный.",
            model="fake",
            provider=self.provider_name,
            cost_estimate=Decimal("0"),
        )


class FakeRegistry:
    """Русский комментарий: registry для BotManager без БД."""

    def __init__(self, bots: list[RegisteredBot] | None = None) -> None:
        """Русский комментарий: индексирует переданные registered bots."""

        self.bots = {bot.id: bot for bot in bots or []}
        self.unregistered: list[int] = []

    async def load_active_bots(self, session: FakeSession) -> list[RegisteredBot]:
        """Русский комментарий: возвращает активных fake bots."""

        return list(self.bots.values())

    def get_by_id(self, bot_id: int) -> RegisteredBot | None:
        """Русский комментарий: ищет bot по id."""

        return self.bots.get(bot_id)

    async def load_bot(self, session: FakeSession, bot_id: int) -> RegisteredBot | None:
        """Русский комментарий: имитирует lazy-load bot по id."""

        return self.bots.get(bot_id)

    def unregister(self, bot_id: int) -> None:
        """Русский комментарий: фиксирует unregister и удаляет bot."""

        self.unregistered.append(bot_id)
        self.bots.pop(bot_id, None)


class TinyUnknownRouter:
    """Русский комментарий: tiny-router помогает тестировать AI branches без огромного каталога."""

    def __init__(self, catalog: ResponseCatalog) -> None:
        """Русский комментарий: сохраняет маленький каталог для fallback текста."""

        self.catalog = catalog

    def classify(self, text: str | None) -> LocalIntent:
        """Русский комментарий: всегда возвращает unknown, чтобы дойти до AI fallback."""

        return LocalIntent(intent="unknown", response_key=DEFAULT_UNKNOWN_RESPONSE_KEY, text=self.catalog.get(DEFAULT_UNKNOWN_RESPONSE_KEY))


def registered_bot(bot_id: int = 42, *, token: str | None = None, secret: str | None = "secret") -> RegisteredBot:
    """Русский комментарий: создаёт RegisteredBot для unit-тестов BotManager."""

    return RegisteredBot(
        id=bot_id,
        slug=f"bot-{bot_id}",
        name="Bot",
        username="bot_username",
        token=token,
        token_mask="masked",
        language="ru",
        brand_name="ASTRO",
        status="active",
        webhook_secret=secret,
        has_token=bool(token),
    )


@pytest.mark.asyncio
async def test_dry_run_session_covers_common_telegram_methods() -> None:
    """Русский комментарий: dry-run Telegram session должна отвечать без сетевого I/O."""

    session = DryRunTelegramSession()
    bot = SimpleNamespace(session=session)

    message = await session.make_request(bot, SendMessage(chat_id=123, text="Привет"))
    document_message = await session.make_request(bot, SendDocument(chat_id=123, document="file_id", caption="PDF"))
    me = await session.make_request(bot, GetMe())
    assert await session.make_request(bot, SetWebhook(url="https://example.test/hook")) is True
    assert await session.make_request(bot, DeleteWebhook()) is True
    assert await session.make_request(bot, AnswerCallbackQuery(callback_query_id="abc")) is True

    class BadMethod:
        """Русский комментарий: объект с падающим model_dump для except-ветки."""

        def model_dump(self, *args: object, **kwargs: object) -> dict[str, Any]:
            """Русский комментарий: имитирует ошибку сериализации метода."""

            raise RuntimeError("dump failed")

    assert await session.make_request(bot, BadMethod()) is True  # type: ignore[arg-type]
    chunks = [chunk async for chunk in session.stream_content("https://example.test/file")]
    await close_bot_safely(bot)
    await close_bot_safely(SimpleNamespace())

    assert message.text == "Привет"
    assert document_message.text == "PDF"
    assert me.username == "astro_dry_run_bot"
    assert chunks == []
    assert any(call["method"] == "BadMethod" and "repr" in call["payload"] for call in session.calls)


@pytest.mark.asyncio
async def test_bot_context_middleware_session_factory_commit_and_rollback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: middleware должен commit-ить успех и rollback-ить ошибку."""

    import app.bot.middlewares.bot_context as bot_context_module

    monkeypatch.setattr(bot_context_module, "BotRepository", FakeBotRepository)
    session = FakeSession()
    middleware = BotContextMiddleware(bot_id=77, session_factory=FakeSessionFactory(session))  # type: ignore[arg-type]

    async def ok_handler(event: TelegramObject, data: dict[str, Any]) -> str:
        """Русский комментарий: проверяет данные, добавленные middleware."""

        assert data["bot_id"] == 77
        assert data["current_bot"]["id"] == 77
        assert data["session"] is session
        return "ok"

    result = await middleware(ok_handler, TelegramObject(), {})
    assert result == "ok"
    assert session.committed is True

    async def failing_handler(event: TelegramObject, data: dict[str, Any]) -> None:
        """Русский комментарий: имитирует ошибку handler-а для rollback ветки."""

        raise RuntimeError("handler failed")

    failing_session = FakeSession()
    failing_middleware = BotContextMiddleware(bot_id=78, session_factory=FakeSessionFactory(failing_session))  # type: ignore[arg-type]
    with pytest.raises(RuntimeError):
        await failing_middleware(failing_handler, TelegramObject(), {})
    assert failing_session.rolled_back is True


@pytest.mark.asyncio
async def test_message_analyzer_error_and_plain_text_ai_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: покрывает ошибочный AI result и plain-text JSON fallback."""

    monkeypatch.setattr(settings, "allow_live_ai_calls", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")

    tiny_catalog = ResponseCatalog(messages={DEFAULT_UNKNOWN_RESPONSE_KEY: "Локальный fallback без OpenAI."}, intents=[])
    tiny_router = TinyUnknownRouter(tiny_catalog)
    tiny_kb = LocalKnowledgeBaseService(catalog=tiny_catalog, router=tiny_router)  # type: ignore[arg-type]

    error_result = await MessageAnalysisService(router=tiny_router, knowledge_base=tiny_kb, provider=ErrorAIProvider()).analyze_text(  # type: ignore[arg-type]
        "уникальный вопрос без локального совпадения qwerty-stage78",
        context=AnalysisContext(bot_id=1),
        allow_external_ai=True,
    )
    assert error_result.source == "local_fallback_after_ai_error"
    assert error_result.ai_skipped_reason == "fake_error"

    plain_result = await MessageAnalysisService(router=tiny_router, knowledge_base=tiny_kb, provider=PlainTextAIProvider()).analyze_text(  # type: ignore[arg-type]
        "другой уникальный вопрос без локального совпадения zxcv-stage78",
        context=AnalysisContext(bot_id=2),
        allow_external_ai=True,
    )
    assert plain_result.source == "external_ai_analysis"
    assert plain_result.ai_used is True
    assert plain_result.answer_text.startswith("Обычный текст")
    assert plain_result.safe_metadata["provider"] == "fake-plain"


@pytest.mark.asyncio
async def test_bot_manager_webhook_and_prepared_payload_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: покрывает safe branches BotManager без live polling."""

    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    manager = BotManager(FakeSessionFactory(), registry=FakeRegistry([registered_bot(5, secret="good")]))  # type: ignore[arg-type]

    missing = await manager.handle_webhook_update(bot_id=404, payload={}, secret="good")
    invalid_secret = await manager.handle_webhook_update(bot_id=5, payload={}, secret="bad")
    payload = await manager.set_webhook_prepared_only(bot_id=5, url="https://example.test/tg", secret="hidden")

    assert missing.error == "bot_not_found"
    assert invalid_secret.error == "invalid_webhook_secret"
    assert payload["secret_token"] == "masked"
    assert payload["live_call_allowed"] is False

    with pytest.raises(ValueError):
        await manager.set_webhook_prepared_only(bot_id=999, url="https://example.test/tg", secret="hidden")


@pytest.mark.asyncio
async def test_bot_manager_start_polling_shutdown_and_stop_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: проверяет dry-run polling guards, shutdown и stop_bot."""

    monkeypatch.setattr(settings, "bot_polling_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    registry = FakeRegistry([registered_bot(9, token=None)])
    manager = BotManager(FakeSessionFactory(), registry=registry)  # type: ignore[arg-type]

    await manager.start_polling()
    assert manager._polling_tasks == {}

    closed: list[str] = []

    class FakeTelegramSession:
        """Русский комментарий: fake Telegram session для stop_bot."""

        async def close(self) -> None:
            """Русский комментарий: фиксирует закрытие session."""

            closed.append("closed")

    manager.telegram_bots[9] = SimpleNamespace(session=FakeTelegramSession())
    manager.dispatchers[9] = object()  # type: ignore[assignment]
    await manager.shutdown()

    assert registry.unregistered == [9]
    assert closed == ["closed"]

@pytest.mark.asyncio
async def test_bot_manager_refresh_and_polling_error_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: покрывает live-guard ветки refresh/start_polling без Telegram API."""

    token_bot = registered_bot(31, token="1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi", secret=None)
    registry = FakeRegistry([token_bot])
    manager = BotManager(FakeSessionFactory(), registry=registry)  # type: ignore[arg-type]

    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    bots = await manager.refresh()
    assert bots == [token_bot]

    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)

    def broken_create(registered: RegisteredBot, *, dry_run: bool) -> object:
        """Русский комментарий: имитирует ошибку создания live AiogramBot."""

        raise RuntimeError("create failed")

    stored_errors: list[tuple[int, str | None]] = []

    async def fake_store_runtime_error(bot_id: int, message: str | None) -> None:
        """Русский комментарий: фиксирует runtime error без БД."""

        stored_errors.append((bot_id, message))

    monkeypatch.setattr(manager, "_create_aiogram_bot", broken_create)
    monkeypatch.setattr(manager, "_store_runtime_error", fake_store_runtime_error)
    await manager.refresh()
    assert stored_errors and stored_errors[-1][0] == 31
    assert "create failed" in (stored_errors[-1][1] or "")

    class BrokenDispatcher:
        """Русский комментарий: fake dispatcher падает при polling."""

        def resolve_used_update_types(self) -> list[str]:
            """Русский комментарий: возвращает пустой список updates."""

            return []

        async def start_polling(self, bot: object, allowed_updates: list[str], *, handle_signals: bool) -> None:
            """Русский комментарий: имитирует ошибку polling loop."""

            assert handle_signals is False
            raise RuntimeError("polling failed")

    stored_errors.clear()
    await manager._run_polling_for_bot(31, BrokenDispatcher(), object())  # type: ignore[arg-type]
    assert stored_errors and "polling failed" in (stored_errors[-1][1] or "")


@pytest.mark.asyncio
async def test_bot_manager_start_tasks_shutdown_process_error_and_delivery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Русский комментарий: покрывает task lifecycle, process_update error и delivery wrappers."""

    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_polling_enabled", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)

    manager = BotManager(FakeSessionFactory(), registry=FakeRegistry([registered_bot(41, token="1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi")]))  # type: ignore[arg-type]
    run_calls: list[int] = []

    class ClosableSession:
        """Русский комментарий: session с close для shutdown path."""

        async def close(self) -> None:
            """Русский комментарий: закрытие проходит без ошибок."""

            return None

    async def fake_refresh() -> list[RegisteredBot]:
        """Русский комментарий: подготавливает dispatcher/bot без реального refresh."""

        manager.dispatchers[41] = object()  # type: ignore[assignment]
        manager.telegram_bots[41] = SimpleNamespace(session=ClosableSession())  # type: ignore[assignment]
        return [registered_bot(41, token="1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi")]

    async def fake_run_polling(bot_id: int, dispatcher: object, bot: object) -> None:
        """Русский комментарий: короткая polling task для проверки create_task/shutdown."""

        run_calls.append(bot_id)
        await asyncio.sleep(60)

    monkeypatch.setattr(manager, "refresh", fake_refresh)
    monkeypatch.setattr(manager, "_run_polling_for_bot", fake_run_polling)
    await manager.start_polling()
    assert 41 in manager._polling_tasks
    await asyncio.sleep(0)
    await manager.shutdown()
    assert run_calls == [41]

    manager = BotManager(FakeSessionFactory(), registry=FakeRegistry([registered_bot(51, token=None)]))  # type: ignore[arg-type]

    class RaisingDispatcher:
        """Русский комментарий: fake dispatcher падает на feed_update."""

        async def feed_update(self, bot: object, update: object) -> None:
            """Русский комментарий: имитирует ошибку handler pipeline."""

            raise RuntimeError("feed failed")

    stored_errors: list[str | None] = []

    async def fake_store_runtime_error(bot_id: int, message: str | None) -> None:
        """Русский комментарий: сохраняет ошибку в список."""

        stored_errors.append(message)

    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    monkeypatch.setattr(manager, "_build_dispatcher", lambda bot_id: RaisingDispatcher())
    monkeypatch.setattr(manager, "_store_runtime_error", fake_store_runtime_error)
    result = await manager.process_update(bot_id=51, payload={"update_id": 1}, mode="dev-test")
    assert result.ok is False
    assert result.error and "feed failed" in result.error
    assert stored_errors and "feed failed" in (stored_errors[-1] or "")

    class FakeDeliveryResult:
        """Русский комментарий: результат fake TelegramDeliveryService."""

        def __init__(self, ok: bool) -> None:
            """Русский комментарий: сохраняет ok."""

            self.ok = ok

    class FakeTelegramDeliveryService:
        """Русский комментарий: fake service для send_message/send_document wrappers."""

        def __init__(self, session: FakeSession) -> None:
            """Русский комментарий: принимает session как реальный сервис."""

            self.session = session

        async def send_message(self, *, bot_id: int, telegram_id: int, text: str) -> FakeDeliveryResult:
            """Русский комментарий: возвращает успешный результат."""

            return FakeDeliveryResult(True)

        async def send_document(self, *, bot_id: int, telegram_id: int, file_path: str, caption: str | None = None) -> FakeDeliveryResult:
            """Русский комментарий: возвращает неуспешный результат для проверки False."""

            return FakeDeliveryResult(False)

    import app.services.bots.bot_manager as bot_manager_module

    monkeypatch.setattr(bot_manager_module, "TelegramDeliveryService", FakeTelegramDeliveryService)
    assert await manager.send_message(bot_id=1, telegram_id=2, text="hi") is True
    assert await manager.send_document(bot_id=1, telegram_id=2, file_path="storage/reports/a.pdf") is False
