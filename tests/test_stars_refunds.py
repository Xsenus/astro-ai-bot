"""Проверяет возвраты Stars и доступ к ранее выданным отчётам."""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import RefundStarPayment
from sqlalchemy import select

from app.bot.handlers.payments import stars_refunded, stars_success
from app.bot.handlers.support import payment_support
from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.admin_log import AdminLog
from app.models.bot import BotPaymentSetting
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.services.admin.secrets import encrypt_json
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.stars_checkout import prepare_stars_invoice, stars_charge_id
from app.services.payments.stars_refunds import request_stars_refund
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data
from tests.test_web_shop import _field


@pytest.fixture
async def stars_checkout(session, seeded_bot, monkeypatch, tmp_path):
    """Открывает тестовый счёт с анкетой и токеном вымышленного бота."""
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "allow_live_payment_calls", False)
    monkeypatch.setattr(settings, "telegram_api_test_environment", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({"test_mode": True, "prices_xtr": {"finance_report": 101}}),
    ))
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.create_birth_profile(seeded_bot.id, user.id, BirthProfileInput("Анна", "10.07.1992", "08:45", "Бердск"))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order, payment = await prepare_stars_invoice(session, user=user, product=product)
    await session.commit()
    receipt = SimpleNamespace(
        invoice_payload=payment.provider_payment_id, total_amount=101, currency="XTR", telegram_payment_charge_id="charge-101",
    )
    return order, payment, receipt


async def _complete_purchase(session, bot_id, monkeypatch, receipt):
    """Проводит квитанцию в настоящем обработчике с отключённой сетевой отправкой."""
    with monkeypatch.context() as offline:
        offline.setattr(settings, "allow_live_telegram_calls", False)
        await stars_success(SimpleNamespace(from_user=SimpleNamespace(id=12345), successful_payment=receipt), bot_id, session)


async def test_admin_stars_refund_requires_confirmation_and_revokes_pdf(
    session, seeded_bot, monkeypatch, stars_checkout,
):
    """Возвращает Stars из админки один раз и закрывает скачивание через Mini App."""
    order, payment, receipt = stars_checkout
    await _complete_purchase(session, seeded_bot.id, monkeypatch, receipt)
    report = await ReportRepository(session).get_by_order(order.id)
    assert report.status == "ready"
    refund = AsyncMock(return_value=True)

    @asynccontextmanager
    async def refund_bot(token, **options):
        """Подтверждает выбранный тестовый сервер и подменяет финансовый вызов."""
        assert token == TOKEN and options["session"].api.base.endswith("/test/{method}")
        yield SimpleNamespace(refund_star_payment=refund)

    async def test_session():
        """Передаёт изолированную сессию маршрутам приложения."""
        yield session

    monkeypatch.setattr("app.services.payments.stars_refunds.TelegramBot", refund_bot)
    app = create_app()
    app.dependency_overrides[get_session] = test_session
    payment_page = f"/admin/payments/{payment.id}"
    refund_path = payment_page + "/refund-stars"
    library = f"/miniapp/{seeded_bot.id}"
    private_pdf = f"{library}/reports/{report.id}"
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(private_pdf, headers=signed)).status_code == 200
        assert (await client.post(refund_path, data={"confirmed": "true"})).status_code == 401
        login = await client.get("/admin/login")
        result = await client.post("/admin/login", data={
            "csrf_token": _field(login.text, "csrf_token"),
            "username": settings.admin_username, "password": settings.admin_password,
        })
        assert result.status_code == 303
        page = await client.get(payment_page)
        assert "Вернуть Stars" in page.text
        csrf = _field(page.text, "csrf_token")
        assert (await client.post(refund_path, data={"confirmed": "true"})).status_code == 403
        assert (await client.post(refund_path, data={"csrf_token": csrf})).status_code == 400
        assert refund.await_count == 0
        payload = {"confirmed": "true", "csrf_token": csrf}
        assert (await client.post(refund_path, data=payload)).status_code == 303
        assert "Вернуть Stars" not in (await client.get(payment_page)).text
        assert (await client.post(refund_path, data=payload)).status_code == 303
        refund.assert_awaited_once_with(12345, "charge-101", request_timeout=20)
        assert (await client.get(private_pdf, headers=signed)).status_code == 404
        assert (await client.get(f"{library}/account", headers=signed)).json()["reports"] == []
    assert payment.status == order.status == report.status == "refunded"
    assert stars_charge_id(payment) == "charge-101"
    assert not (await TelegramDeliveryService(session).resend_report(report.id)).ok
    support = AsyncMock()
    await payment_support(SimpleNamespace(answer=support, from_user=SimpleNamespace(id=12345)), session, seeded_bot.id)
    assert f"№{order.id}" in support.await_args.args[0] and "платёж возвращён" in support.await_args.args[0]
    actions = (await session.scalars(select(AdminLog.action))).all()
    assert actions.count("stars_refund_from_admin") == 1
    assert actions.count("telegram_delivery_simulated") == 1


@pytest.mark.parametrize("already_paid", [False, True])
async def test_stars_refund_notice_cannot_reopen_an_order(
    session, seeded_bot, monkeypatch, stars_checkout, already_paid,
):
    """Сверяет уведомление Telegram и обрабатывает возврат, пришедший раньше успешной квитанции."""
    order, payment, receipt = stars_checkout
    bot_id = seeded_bot.id
    if already_paid:
        await _complete_purchase(session, bot_id, monkeypatch, receipt)
    suffix = "succeeded" if already_paid else "pending"
    updates = [
        SimpleNamespace(chat=SimpleNamespace(id=52345, type="private"), refunded_payment=receipt),
        SimpleNamespace(chat=SimpleNamespace(id=12345, type="group"), refunded_payment=receipt),
        SimpleNamespace(chat=SimpleNamespace(id=12345, type="private"), refunded_payment=SimpleNamespace(
            **{**vars(receipt), "total_amount": 102},
        )),
    ]
    if already_paid:
        updates.append(SimpleNamespace(chat=SimpleNamespace(id=12345, type="private"), refunded_payment=SimpleNamespace(
            **{**vars(receipt), "telegram_payment_charge_id": "different-charge"},
        )))
    for update in updates:
        await stars_refunded(update, bot_id, session)
        await session.refresh(payment)
        assert payment.status == suffix
    notice = SimpleNamespace(chat=SimpleNamespace(id=12345, type="private"), refunded_payment=receipt)
    for _ in range(2):
        await stars_refunded(notice, bot_id, session)
    await _complete_purchase(session, bot_id, monkeypatch, receipt)
    await session.refresh(order)
    await session.refresh(payment)
    assert order.status == payment.status == "refunded" and stars_charge_id(payment) == "charge-101"
    report = await ReportRepository(session).get_by_order(order.id)
    assert (report.status == "refunded") if already_paid else report is None
    statuses = (await session.scalars(select(AdminLog).where(AdminLog.action == "payment_webhook_processed"))).all()
    assert sum(event.payload["status"] == "refunded" for event in statuses) == 1


async def test_stars_refund_timeout_waits_for_confirmation(session, seeded_bot, monkeypatch, stars_checkout):
    """После сетевого сбоя сохраняет исходный статус и принимает подтверждённый Telegram повтор."""
    order, payment, receipt = stars_checkout
    await _complete_purchase(session, seeded_bot.id, monkeypatch, receipt)
    payment.raw_payload = {key: value for key, value in payment.raw_payload.items() if key != "stars_charge_id"}
    await session.flush()
    assert stars_charge_id(payment) == "charge-101"
    method = RefundStarPayment(user_id=12345, telegram_payment_charge_id="charge-101")
    refund = AsyncMock(side_effect=[TimeoutError(), TelegramBadRequest(method, message="CHARGE_ALREADY_REFUNDED")])

    @asynccontextmanager
    async def refund_bot(token, **options):
        """Имитирует обрыв ответа и известный результат повторного вызова."""
        assert token == TOKEN
        yield SimpleNamespace(refund_star_payment=refund)

    monkeypatch.setattr("app.services.payments.stars_refunds.TelegramBot", refund_bot)
    with monkeypatch.context() as wrong_environment:
        wrong_environment.setattr(settings, "telegram_api_test_environment", False)
        wrong_environment.setattr(settings, "allow_live_payment_calls", True)
        with pytest.raises(ValueError, match="среды Telegram"):
            await request_stars_refund(session, payment.id)
    assert refund.await_count == 0
    with pytest.raises(ValueError, match="пока не подтвердил"):
        await request_stars_refund(session, payment.id)
    assert payment.status == "succeeded" and order.status == "completed"
    _, changed = await request_stars_refund(session, payment.id)
    assert changed and payment.status == "refunded" and refund.await_count == 2
