"""Русский комментарий: модуль `tests/test_stage5_telegram_runtime.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import re
import time
from datetime import date, time as dtime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError, TelegramRetryAfter, TelegramUnauthorizedError
from aiogram.methods import GetMe, SendDocument
from aiohttp import ClientConnectorError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.main import create_app
from app.models.admin_log import AdminLog
from app.models.bot import Bot
from app.models.order import Order
from app.models.report import Report
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.services.bots.bot_manager import BotManager
from app.services.bots import bot_manager as bot_runtime
from app.services.bots.bot_registry import BotRegistry
from app.services.bots.session_factory import ExistingSessionFactory
from app.services.bots.telegram_settings import get_bot_webhook_secret, set_bot_webhook_secret
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.processing import PaymentProcessingService
from app.services.telegram.report_actions import report_delivery_keyboard
from app.services.telegram_delivery import TelegramDeliveryService
from app.config import settings


@pytest.mark.parametrize("retryable", [True, False])
async def test_polling_retries_network_startup_but_not_unauthorized(session, seeded_bot, monkeypatch, retryable):
    """Проверяет временный сетевой сбой первого запроса и отказ авторизации."""
    monkeypatch.setattr(bot_runtime, "POLLING_START_RETRY_DELAYS", (0, 0))
    manager = BotManager(ExistingSessionFactory(session))
    stored_error = AsyncMock()
    monkeypatch.setattr(manager, "_store_runtime_error", stored_error)
    error = (TelegramNetworkError if retryable else TelegramUnauthorizedError)(method=GetMe(), message="Проверочный сбой")
    poll = AsyncMock(side_effect=[error, None])
    dispatcher = SimpleNamespace(start_polling=poll, resolve_used_update_types=lambda: ["message"])
    await manager._run_polling_for_bot(seeded_bot.id, dispatcher, object())
    assert poll.await_count == (2 if retryable else 1)
    assert all(call.kwargs["handle_signals"] is False for call in poll.await_args_list)
    if retryable:
        stored_error.assert_not_awaited()
    else:
        stored_error.assert_awaited_once_with(seeded_bot.id, str(error))


def start_update(*, telegram_id: int = 777001, update_id: int = 1) -> dict:
    """Русский комментарий: функция `start_update` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return {
        "update_id": update_id,
        "message": {
            "message_id": update_id,
            "date": int(time.time()),
            "chat": {"id": telegram_id, "type": "private", "first_name": "Runtime"},
            "from": {
                "id": telegram_id,
                "is_bot": False,
                "first_name": "Runtime",
                "last_name": "Tester",
                "username": f"runtime_{telegram_id}",
            },
            "text": "/start",
            "entities": [{"type": "bot_command", "offset": 0, "length": 6}],
        },
    }


async def async_client_with_session(session: AsyncSession) -> httpx.AsyncClient:
    """Русский комментарий: функция `async_client_with_session` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: функция `override_get_session` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        follow_redirects=False,
    )


async def login(client: httpx.AsyncClient) -> str:
    """Русский комментарий: функция `login` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    page = await client.get("/admin/login")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    response = await client.post(
        "/admin/login",
        data={"username": "admin", "password": "password", "csrf_token": token},
    )
    assert response.status_code in {302, 303}
    return token


async def csrf(client: httpx.AsyncClient, path: str) -> str:
    """Русский комментарий: функция `csrf` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    page = await client.get(path)
    assert page.status_code == 200
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


@pytest.mark.asyncio
async def test_active_bots_loaded_from_registry(session, seeded_bot):
    """Русский комментарий: функция `test_active_bots_loaded_from_registry` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    registry = BotRegistry()
    bots = await registry.load_active_bots(session)
    assert [bot.id for bot in bots] == [seeded_bot.id]
    assert registry.get_by_id(seeded_bot.id) is not None
    assert registry.get_by_slug("demo-astro") is not None


@pytest.mark.asyncio
async def test_inactive_bots_ignored(session, seeded_bot):
    """Русский комментарий: функция `test_inactive_bots_ignored` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    inactive = Bot(name="Inactive", slug="inactive", status="inactive", brand_name="Inactive")
    session.add(inactive)
    await session.flush()
    bots = await BotRegistry().load_active_bots(session)
    assert inactive.id not in {bot.id for bot in bots}


@pytest.mark.asyncio
async def test_missing_token_does_not_crash_registry(session, seeded_bot):
    """Русский комментарий: функция `test_missing_token_does_not_crash_registry` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    seeded_bot.telegram_token_encrypted = None
    bots = await BotRegistry().load_active_bots(session)
    assert bots[0].id == seeded_bot.id
    assert bots[0].runtime_status == "misconfigured"
    assert bots[0].token is None


@pytest.mark.asyncio
async def test_token_masked_in_registry(session, seeded_bot):
    """Русский комментарий: функция `test_token_masked_in_registry` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    raw_token = "123456789:ABCDEF_secret_token"
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(raw_token)
    bots = await BotRegistry().load_active_bots(session)
    assert raw_token not in bots[0].token_mask
    assert "••••" in bots[0].token_mask


@pytest.mark.asyncio
async def test_bot_manager_does_not_start_polling_when_live_calls_disabled(session, seeded_bot, monkeypatch):
    """Русский комментарий: функция `test_bot_manager_does_not_start_polling_when_live_calls_disabled` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    monkeypatch.setattr(settings, "bot_polling_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
    manager = BotManager(ExistingSessionFactory(session))
    await manager.start_polling()
    assert manager._polling_tasks == {}


@pytest.mark.asyncio
async def test_polling_startup_skips_misconfigured_bot(session, seeded_bot, monkeypatch):
    """Русский комментарий: функция `test_polling_startup_skips_misconfigured_bot` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    seeded_bot.telegram_token_encrypted = None
    monkeypatch.setattr(settings, "bot_polling_enabled", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    manager = BotManager(ExistingSessionFactory(session))
    await manager.start_polling()
    assert manager._polling_tasks == {}
    assert manager.dispatchers == {}


@pytest.mark.asyncio
async def test_webhook_endpoint_accepts_valid_bot_id_and_secret(session, seeded_bot):
    """Русский комментарий: функция `test_webhook_endpoint_accepts_valid_bot_id_and_secret` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await set_bot_webhook_secret(session, bot_id=seeded_bot.id, secret="valid-secret")
    await session.commit()
    async with await async_client_with_session(session) as client:
        response = await client.post(f"/telegram/webhook/{seeded_bot.id}/valid-secret", json=start_update())
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_webhook_endpoint_rejects_invalid_secret(session, seeded_bot):
    """Русский комментарий: функция `test_webhook_endpoint_rejects_invalid_secret` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await set_bot_webhook_secret(session, bot_id=seeded_bot.id, secret="valid-secret")
    await session.commit()
    async with await async_client_with_session(session) as client:
        response = await client.post(f"/telegram/webhook/{seeded_bot.id}/bad-secret", json=start_update())
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_webhook_endpoint_rejects_unknown_bot_id(session):
    """Русский комментарий: функция `test_webhook_endpoint_rejects_unknown_bot_id` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await async_client_with_session(session) as client:
        response = await client.post("/telegram/webhook/999/any-secret", json=start_update())
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_dev_telegram_update_endpoint_creates_user_with_bot_id(session, seeded_bot):
    """Русский комментарий: функция `test_dev_telegram_update_endpoint_creates_user_with_bot_id` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await async_client_with_session(session) as client:
        response = await client.post(f"/dev/telegram/update/{seeded_bot.id}", json=start_update(telegram_id=888001))
    assert response.status_code == 200
    assert response.json()["simulated"] is True
    user = await UserRepository(session).get_by_telegram_id(bot_id=seeded_bot.id, telegram_id=888001)
    assert user is not None
    assert user.bot_id == seeded_bot.id


@pytest.mark.asyncio
async def test_delivery_service_simulated_when_live_calls_disabled(session, seeded_bot):
    """Русский комментарий: функция `test_delivery_service_simulated_when_live_calls_disabled` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    result = await TelegramDeliveryService(session).send_message(
        bot_id=seeded_bot.id,
        telegram_id=777001,
        text="hello",
    )
    assert result.ok is True
    assert result.simulated is True
    log = await session.scalar(
        select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated")
    )
    assert log.payload["text_length"] == 5
    assert "hello" not in str(log.payload)


@pytest.mark.asyncio
async def test_send_document_simulated_success(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_send_document_simulated_success` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    result = await TelegramDeliveryService(session).send_document(
        bot_id=seeded_bot.id,
        telegram_id=777001,
        file_path=pdf,
        caption="private-caption",
    )
    assert result.ok is True
    assert result.simulated is True
    log = await session.scalar(
        select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated")
    )
    assert log.payload["caption_length"] == len("private-caption")
    assert "private-caption" not in str(log.payload)


@pytest.mark.parametrize("connection_failed", [True, False], ids=["connect-before-send", "unknown-outcome"])
async def test_live_document_retries_only_before_sending(
    session, seeded_bot, monkeypatch, tmp_path, connection_failed, caplog,
):
    """Проверяет повтор до отправки и один запрос при потере ответа."""
    token = "123456:" + "a" * 34
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(token)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    report = Report(id=61, bot_id=seeded_bot.id, product_code="finance_report", status="ready", pdf_file_path=str(pdf))
    keyboard = report_delivery_keyboard(report, 777001)
    assert keyboard is not None
    attempts = []

    async def submit(**kwargs):
        """Имитирует соединение или потерянный ответ при отправке файла."""
        assert kwargs["reply_markup"] == keyboard
        attempts.append(kwargs["chat_id"])
        if len(attempts) == 1:
            error = TelegramNetworkError(
                method=SendDocument(chat_id=777001, document="sample"),
                message=f"synthetic {token} hidden@example.org",
            )
            key = SimpleNamespace(host="api.telegram.org", port=443, ssl=True)
            error.original = (
                ClientConnectorError(key, OSError("connection refused")) if connection_failed else TimeoutError()
            )
            raise error
        return SimpleNamespace(message_id=73)

    async def close():
        """Проверяет, что сессию активного обработчика не закрывают."""
        raise AssertionError("The active bot owns this session")

    client = SimpleNamespace(token=token, session=SimpleNamespace(close=close), send_document=submit)
    result = await TelegramDeliveryService(session, bot_client=client).send_document(
        bot_id=seeded_bot.id, telegram_id=777001, file_path=pdf, reply_markup=keyboard,
    )
    assert result.ok is connection_failed
    assert attempts == [777001] * (2 if connection_failed else 1)
    log = await session.scalar(select(AdminLog).where(AdminLog.action == "telegram_delivery"))
    for value in (token, "hidden@example.org"):
        assert value not in caplog.text
        assert value not in result.message
        assert value not in str(log.payload)
    if not connection_failed:
        assert log.payload["error"] == "TelegramNetworkError"
    assert not result.retryable_before_send


async def test_live_document_passes_telegram_retry_after_to_queue(session, seeded_bot, monkeypatch, tmp_path):
    """Передаёт задержку из явного отказа Telegram без немедленного повтора."""
    token = "123456:" + "a" * 34
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(token)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    limited = TelegramRetryAfter(method=SendDocument(chat_id=777001, document="sample"), message="Flood", retry_after=75)
    submit = AsyncMock(side_effect=limited)
    client = SimpleNamespace(token=token, send_document=submit)
    result = await TelegramDeliveryService(session, bot_client=client).send_document(
        bot_id=seeded_bot.id, telegram_id=777001, file_path=pdf,
    )
    assert not result.ok and result.retryable_before_send and result.retry_after_seconds == 75
    submit.assert_awaited_once()


@pytest.mark.parametrize("reason", ["BUTTON_URL_INVALID", "other rejection"])
async def test_live_document_retries_without_a_rejected_action_only(session, seeded_bot, monkeypatch, tmp_path, reason):
    """Повторяет файл без кнопки только после явного отклонения её URL."""
    token = "123456:" + "a" * 34
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(token)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    report = Report(id=62, bot_id=seeded_bot.id, product_code="finance_report", status="ready", pdf_file_path=str(pdf))
    keyboard = report_delivery_keyboard(report, 777001)
    assert keyboard is not None and report_delivery_keyboard(report, -777001) is None
    attempts = []

    async def submit(**kwargs):
        """Отклоняет клавиатуру или ошибку, для которой повтор недопустим."""
        attempts.append(kwargs.get("reply_markup"))
        if len(attempts) == 1:
            raise TelegramBadRequest(method=SendDocument(chat_id=777001, document="sample"), message=reason)
        return SimpleNamespace(message_id=74)

    client = SimpleNamespace(token=token, send_document=submit)
    result = await TelegramDeliveryService(session, bot_client=client).send_document(
        bot_id=seeded_bot.id, telegram_id=777001, file_path=pdf, reply_markup=keyboard,
    )
    if reason == "BUTTON_URL_INVALID":
        assert result.ok and attempts == [keyboard, None]
    else:
        assert not result.ok and attempts == [keyboard]


@pytest.mark.asyncio
async def test_resend_report_uses_report_bot_id(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_resend_report_uses_report_bot_id` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=seeded_bot.id,
        telegram_id=777002,
        username="resend",
        first_name="Resend",
        last_name="Tester",
    )
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    pdf = tmp_path / "ready.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    report = Report(
        bot_id=seeded_bot.id,
        order_id=1,
        user_id=user.id,
        product_code="finance_report",
        status="ready",
        title="Ready",
        content_text="content",
        pdf_file_path=str(pdf),
    )
    session.add(report)
    await session.flush()
    result = await TelegramDeliveryService(session).resend_report(report.id)
    assert result.ok is True
    assert result.bot_id == seeded_bot.id
    assert result.report_id == report.id


@pytest.mark.asyncio
async def test_payment_completion_calls_delivery_with_correct_bot_id(session, seeded_bot):
    """Русский комментарий: функция `test_payment_completion_calls_delivery_with_correct_bot_id` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=seeded_bot.id,
        telegram_id=777003,
        username="payflow",
        first_name="Pay",
        last_name="Flow",
    )
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Pay Flow",
        birth_date=date(1990, 1, 1),
        birth_time=dtime(12, 0),
        birth_city="Amsterdam",
        timezone="Europe/Amsterdam",
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order = Order(
        bot_id=seeded_bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="awaiting_payment",
    )
    session.add(order)
    await session.flush()
    payment = await PaymentProviderManager(session).create_payment(
        bot_id=seeded_bot.id,
        order_id=order.id,
        amount=Decimal(product.price),
        currency=product.currency,
        description="stage5 payment",
    )
    result = await PaymentProcessingService(session).succeed_mock_payment(payment_id=payment.id, send_to_telegram=True)
    assert result.sent_to_telegram is True
    log_count = await session.scalar(
        select(func.count()).select_from(AdminLog).where(
            AdminLog.bot_id == seeded_bot.id,
            AdminLog.action == "telegram_delivery_simulated",
        )
    )
    assert log_count >= 1


@pytest.mark.asyncio
async def test_admin_bot_telegram_page_opens_and_generate_secret(session, seeded_bot):
    """Русский комментарий: функция `test_admin_bot_telegram_page_opens_and_generate_secret` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await async_client_with_session(session) as client:
        await login(client)
        page = await client.get(f"/admin/bots/{seeded_bot.id}/telegram")
        assert page.status_code == 200
        assert "Telegram runtime" in page.text
        token = await csrf(client, f"/admin/bots/{seeded_bot.id}/telegram")
        response = await client.post(
            f"/admin/bots/{seeded_bot.id}/telegram/generate-secret",
            data={"csrf_token": token},
        )
        assert response.status_code in {302, 303}
    assert await get_bot_webhook_secret(session, bot_id=seeded_bot.id)


def test_smoke_telegram_flow_script_exists():
    """Русский комментарий: функция `test_smoke_telegram_flow_script_exists` в `tests/test_stage5_telegram_runtime.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    path = Path("scripts/smoke_telegram_flow.sh")
    assert path.exists()
    assert path.read_text().startswith("#!/usr/bin/env bash")
