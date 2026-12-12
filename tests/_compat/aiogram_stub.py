"""Русский комментарий: файл `tests/_compat/aiogram_stub.py` описывает часть проекта ASTRO AI.

Minimal test-only aiogram stub used when aiogram is unavailable.

It implements only the tiny surface needed by the project's offline tests and
simulated Telegram flow. Runtime/Docker must install real aiogram.
"""
from __future__ import annotations

import sys
import types
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable


class _MagicFilter:
    """Русский комментарий: класс `_MagicFilter` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, name: str = "") -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.name = name

    def __getattr__(self, item: str):
        """Русский комментарий: функция `__getattr__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return _MagicFilter(f"{self.name}.{item}" if self.name else item)

    def __eq__(self, other: object) -> tuple[str, str, object]:  # type: ignore[override]
        """Русский комментарий: функция `__eq__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return ("eq", self.name, other)

    def startswith(self, prefix: str) -> tuple[str, str, str]:
        """Русский комментарий: функция `startswith` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return ("startswith", self.name, prefix)

    def __bool__(self) -> bool:
        """Русский комментарий: функция `__bool__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return True


F = _MagicFilter()


class BaseMiddleware:
    """Русский комментарий: класс `BaseMiddleware` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async def __call__(self, handler: Callable[..., Any], event: Any, data: dict[str, Any]):
        """Русский комментарий: функция `__call__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await handler(event, data)


class _MiddlewareList(list):
    """Русский комментарий: список middleware с регистрацией через вызов."""

    def __call__(self, middleware: Any) -> None:
        """Русский комментарий: записывает middleware для наблюдателя."""
        self.append(middleware)


class _HandlerCollection:
    """Русский комментарий: класс `_HandlerCollection` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.handlers: list[tuple[Callable[..., Any], tuple[Any, ...], dict[str, Any]]] = []
        self.middleware = _MiddlewareList()
        self.outer_middleware = _MiddlewareList()

    def register(self, handler: Callable[..., Any], *filters: Any, **kwargs: Any) -> None:
        """Русский комментарий: функция `register` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.handlers.append((handler, filters, kwargs))

class Router:
    """Русский комментарий: класс `Router` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, name: str | None = None) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.name = name
        self.message = _HandlerCollection()
        self.callback_query = _HandlerCollection()
        self.pre_checkout_query = _HandlerCollection()
        self.sub_routers: list[Router] = []

    def include_router(self, router: "Router") -> None:
        """Русский комментарий: функция `include_router` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.sub_routers.append(router)


class Dispatcher(Router):
    """Русский комментарий: класс `Dispatcher` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, storage: Any = None, events_isolation: Any = None) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        super().__init__(name="dispatcher")
        self.storage = storage
        self.events_isolation = events_isolation
        self.update = _HandlerCollection()

    def resolve_used_update_types(self) -> list[str]:
        """Русский комментарий: функция `resolve_used_update_types` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return ["message", "callback_query"]

    async def start_polling(self, *args: Any, **kwargs: Any) -> None:
        """Русский комментарий: функция `start_polling` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return None

    async def feed_update(self, bot: Any, update: "Update") -> None:
        # The offline test flow exercises /start. We route that through the real
        # application handler so DB side effects are still tested.
        """Русский комментарий: функция `feed_update` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        message = getattr(update, "message", None)
        if message is None:
            return None
        if not str(getattr(message, "text", "") or "").startswith("/start"):
            return None

        bot_id = None
        session_factory = None
        for middleware in self.update.outer_middleware:
            if hasattr(middleware, "bot_id"):
                bot_id = middleware.bot_id
            if hasattr(middleware, "session_factory"):
                session_factory = middleware.session_factory
        if bot_id is None or session_factory is None:
            return None

        from app.bot.handlers.start import start

        state = FSMContext()
        async with session_factory() as session:
            await start(message, state, bot_id, session)
            await session.commit()
        return None


class Bot:
    """Русский комментарий: класс `Bot` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, token: str, session: Any = None, default: Any = None) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.token = token
        self.session = session or BaseSession()
        self.default = default

    async def send_message(self, chat_id: int, text: str, **kwargs: Any):
        """Русский комментарий: функция `send_message` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        method = SendMessage(chat_id=chat_id, text=text, **kwargs)
        return await self.session.make_request(self, method)

    async def send_document(self, chat_id: int, document: Any, caption: str | None = None, **kwargs: Any):
        """Русский комментарий: функция `send_document` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        method = SendDocument(chat_id=chat_id, document=document, caption=caption, **kwargs)
        return await self.session.make_request(self, method)

    async def delete_webhook(self, **kwargs: Any):
        """Русский комментарий: функция `delete_webhook` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.make_request(self, DeleteWebhook(**kwargs))

    async def set_webhook(self, **kwargs: Any):
        """Русский комментарий: функция `set_webhook` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.make_request(self, SetWebhook(**kwargs))

    async def get_me(self):
        """Русский комментарий: функция `get_me` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await self.session.make_request(self, GetMe())


class DefaultBotProperties:
    """Русский комментарий: класс `DefaultBotProperties` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, parse_mode: str | None = None) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.parse_mode = parse_mode


class TelegramAPIError(Exception):
    """Русский комментарий: класс `TelegramAPIError` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class MemoryStorage:
    """Русский комментарий: класс `MemoryStorage` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class SimpleEventIsolation:
    """Заменяет блокировки aiogram в тестах без Telegram."""


@dataclass(frozen=True)
class StorageKey:
    """Русский комментарий: идентификатор состояния бота, чата и пользователя."""

    bot_id: int
    chat_id: int
    user_id: int


class State:
    """Русский комментарий: класс `State` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class StatesGroup:
    """Русский комментарий: класс `StatesGroup` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init_subclass__(cls) -> None:
        """Русский комментарий: функция `__init_subclass__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        for name, value in list(cls.__dict__.items()):
            if isinstance(value, State):
                value.state = f"{cls.__name__}:{name}"


class FSMContext:
    """Русский комментарий: класс `FSMContext` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, storage: MemoryStorage, key: StorageKey) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.data: dict[str, Any] = {}
        self.state: Any = None

    async def clear(self) -> None:
        """Русский комментарий: функция `clear` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.data.clear()
        self.state = None

    async def set_state(self, state: Any) -> None:
        """Русский комментарий: функция `set_state` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.state = state

    async def update_data(self, **kwargs: Any) -> None:
        """Русский комментарий: функция `update_data` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.data.update(kwargs)

    async def get_data(self) -> dict[str, Any]:
        """Русский комментарий: функция `get_data` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return dict(self.data)


class Command:
    """Русский комментарий: класс `Command` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, *commands: str) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.commands = commands


class CommandStart(Command):
    """Русский комментарий: класс `CommandStart` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        super().__init__("start")


class TelegramObject:
    """Русский комментарий: класс `TelegramObject` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class _Model:
    """Русский комментарий: класс `_Model` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, **kwargs: Any) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        for key, value in kwargs.items():
            setattr(self, key, value)

    @classmethod
    def model_validate(cls, payload: dict[str, Any], context: dict[str, Any] | None = None):
        """Русский комментарий: функция `model_validate` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return cls.from_payload(payload, context=context or {})

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        """Русский комментарий: функция `model_dump` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return dict(self.__dict__)


class User(_Model):
    """Русский комментарий: класс `User` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    @classmethod
    def from_payload(cls, payload: dict[str, Any], context: dict[str, Any] | None = None):
        """Русский комментарий: функция `from_payload` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return cls(**payload)


class Chat(_Model):
    """Русский комментарий: класс `Chat` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    @classmethod
    def from_payload(cls, payload: dict[str, Any], context: dict[str, Any] | None = None):
        """Русский комментарий: функция `from_payload` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return cls(**payload)


class Message(_Model):
    """Русский комментарий: класс `Message` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    @classmethod
    def from_payload(cls, payload: dict[str, Any], context: dict[str, Any] | None = None):
        """Русский комментарий: функция `from_payload` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        from_user = payload.get("from") or payload.get("from_user")
        chat = payload.get("chat") or {}
        return cls(
            message_id=payload.get("message_id", 1),
            date=payload.get("date", int(datetime.now().timestamp())),
            chat=Chat.from_payload(chat),
            from_user=User.from_payload(from_user or {"id": chat.get("id", 0), "is_bot": False, "first_name": "Test"}),
            text=payload.get("text"),
            bot=(context or {}).get("bot"),
            answers=[],
        )

    async def answer(self, text: str, **kwargs: Any):
        """Русский комментарий: функция `answer` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.answers.append({"text": text, **kwargs})
        bot = getattr(self, "bot", None)
        if bot is not None:
            return await bot.send_message(chat_id=self.chat.id, text=text)
        return Message.from_payload({"message_id": self.message_id + 1, "chat": {"id": self.chat.id, "type": "private"}, "text": text})


class CallbackQuery(_Model):
    """Русский комментарий: класс `CallbackQuery` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async def answer(self, **kwargs: Any) -> bool:
        """Русский комментарий: функция `answer` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return True


class Update(_Model):
    """Русский комментарий: класс `Update` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    @classmethod
    def from_payload(cls, payload: dict[str, Any], context: dict[str, Any] | None = None):
        """Русский комментарий: функция `from_payload` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        message_payload = payload.get("message")
        callback_payload = payload.get("callback_query")
        message = Message.from_payload(message_payload, context=context) if message_payload else None
        callback_query = CallbackQuery(**callback_payload) if callback_payload else None
        return cls(update_id=payload.get("update_id", 1), message=message, callback_query=callback_query)


class KeyboardButton(_Model):
    """Русский комментарий: класс `KeyboardButton` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class ReplyKeyboardMarkup(_Model):
    """Русский комментарий: класс `ReplyKeyboardMarkup` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class InlineKeyboardButton(_Model):
    """Русский комментарий: класс `InlineKeyboardButton` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class InlineKeyboardMarkup(_Model):
    """Русский комментарий: класс `InlineKeyboardMarkup` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class FSInputFile:
    """Русский комментарий: класс `FSInputFile` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, path: str) -> None:
        """Русский комментарий: функция `__init__` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.path = path


class TelegramMethod(_Model):
    """Русский комментарий: класс `TelegramMethod` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class SendMessage(TelegramMethod):
    """Русский комментарий: класс `SendMessage` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class SendDocument(TelegramMethod):
    """Русский комментарий: класс `SendDocument` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class AnswerCallbackQuery(TelegramMethod):
    """Русский комментарий: класс `AnswerCallbackQuery` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class SetWebhook(TelegramMethod):
    """Русский комментарий: класс `SetWebhook` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class DeleteWebhook(TelegramMethod):
    """Русский комментарий: класс `DeleteWebhook` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class GetMe(TelegramMethod):
    """Русский комментарий: класс `GetMe` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class BaseSession:
    """Русский комментарий: класс `BaseSession` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async def close(self) -> None:
        """Русский комментарий: функция `close` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return None

    async def make_request(self, bot: Any, method: TelegramMethod, timeout: int | None = None) -> Any:
        """Русский комментарий: функция `make_request` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return True

    async def stream_content(self, *args: Any, **kwargs: Any):
        """Русский комментарий: функция `stream_content` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if False:
            yield b""


def install() -> None:
    """Русский комментарий: функция `install` в `tests/_compat/aiogram_stub.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    aiogram = types.ModuleType("aiogram")
    aiogram.F = F
    aiogram.Router = Router
    aiogram.Dispatcher = Dispatcher
    aiogram.Bot = Bot
    aiogram.BaseMiddleware = BaseMiddleware

    filters = types.ModuleType("aiogram.filters")
    filters.Command = Command
    filters.CommandStart = CommandStart

    client = types.ModuleType("aiogram.client")
    client_default = types.ModuleType("aiogram.client.default")
    client_default.DefaultBotProperties = DefaultBotProperties
    client_session = types.ModuleType("aiogram.client.session")
    client_session_base = types.ModuleType("aiogram.client.session.base")
    client_session_base.BaseSession = BaseSession

    exceptions = types.ModuleType("aiogram.exceptions")
    exceptions.TelegramAPIError = TelegramAPIError

    fsm = types.ModuleType("aiogram.fsm")
    fsm_context = types.ModuleType("aiogram.fsm.context")
    fsm_context.FSMContext = FSMContext
    fsm_state = types.ModuleType("aiogram.fsm.state")
    fsm_state.State = State
    fsm_state.StatesGroup = StatesGroup
    fsm_storage = types.ModuleType("aiogram.fsm.storage")
    fsm_storage_base = types.ModuleType("aiogram.fsm.storage.base")
    fsm_storage_base.StorageKey = StorageKey
    fsm_storage_memory = types.ModuleType("aiogram.fsm.storage.memory")
    fsm_storage_memory.MemoryStorage = MemoryStorage
    fsm_storage_memory.SimpleEventIsolation = SimpleEventIsolation

    types_mod = types.ModuleType("aiogram.types")
    for name, value in {
        "TelegramObject": TelegramObject,
        "Update": Update,
        "Message": Message,
        "User": User,
        "Chat": Chat,
        "CallbackQuery": CallbackQuery,
        "PreCheckoutQuery": TelegramObject,
        "WebAppInfo": TelegramObject,
        "KeyboardButton": KeyboardButton,
        "ReplyKeyboardMarkup": ReplyKeyboardMarkup,
        "InlineKeyboardButton": InlineKeyboardButton,
        "InlineKeyboardMarkup": InlineKeyboardMarkup,
        "FSInputFile": FSInputFile,
    }.items():
        setattr(types_mod, name, value)

    methods = types.ModuleType("aiogram.methods")
    for name, value in {
        "TelegramMethod": TelegramMethod,
        "SendMessage": SendMessage,
        "SendDocument": SendDocument,
        "AnswerCallbackQuery": AnswerCallbackQuery,
        "SetWebhook": SetWebhook,
        "DeleteWebhook": DeleteWebhook,
        "GetMe": GetMe,
    }.items():
        setattr(methods, name, value)

    modules = {
        "aiogram": aiogram,
        "aiogram.filters": filters,
        "aiogram.client": client,
        "aiogram.client.default": client_default,
        "aiogram.client.session": client_session,
        "aiogram.client.session.base": client_session_base,
        "aiogram.exceptions": exceptions,
        "aiogram.fsm": fsm,
        "aiogram.fsm.context": fsm_context,
        "aiogram.fsm.state": fsm_state,
        "aiogram.fsm.storage": fsm_storage,
        "aiogram.fsm.storage.base": fsm_storage_base,
        "aiogram.fsm.storage.memory": fsm_storage_memory,
        "aiogram.types": types_mod,
        "aiogram.methods": methods,
    }
    sys.modules.update(modules)
