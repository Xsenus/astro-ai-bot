"""Русский комментарий: модуль `tests/test_stage4_payments.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import re
from datetime import date, time
from decimal import Decimal

import httpx
from sqlalchemy import func, select

from app.database import get_session
from app.main import create_app
from app.models.admin_log import AdminLog
from app.models.bot import Bot, BotPaymentSetting
from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import Report
from app.models.user import User
from app.services.admin.secrets import encrypt_json
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.prodamus_provider import ProdamusProvider
from app.services.payments.security import hmac_sha256_hex


def _extract_csrf(html: str) -> str:
    """Русский комментарий: функция `_extract_csrf` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, html[:500]
    return match.group(1)


async def _client(session):
    """Русский комментарий: функция `_client` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: функция `override_get_session` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver", follow_redirects=False)


async def _login(client: httpx.AsyncClient) -> str:
    """Русский комментарий: функция `_login` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    page = await client.get("/admin/login")
    token = _extract_csrf(page.text)
    response = await client.post("/admin/login", data={"username": "admin", "password": "password", "csrf_token": token})
    assert response.status_code in {302, 303}
    form = await client.get("/admin/payment-settings")
    return _extract_csrf(form.text)


async def _setting(session, bot_id: int, provider: str, payload: dict, webhook_secret: str = "whsec", active: bool = True) -> BotPaymentSetting:
    """Русский комментарий: функция `_setting` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if active:
        existing = list((await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == bot_id))).scalars())
        for item in existing:
            item.is_active = False
    setting = BotPaymentSetting(
        bot_id=bot_id,
        provider=provider,
        is_active=active,
        settings_encrypted=encrypt_json(payload),
        webhook_secret_encrypted=TokenCrypto().encrypt(webhook_secret),
    )
    session.add(setting)
    await session.flush()
    return setting


async def _order(session, bot_id: int, *, amount: Decimal = Decimal("990"), currency: str = "RUB", code: str = "finance_report"):
    """Русский комментарий: функция `_order` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user = User(bot_id=bot_id, telegram_id=700_000 + int(amount), username=f"stage4_{code}", first_name="Stage4")
    session.add(user)
    await session.flush()
    profile = BirthProfile(bot_id=bot_id, user_id=user.id, name="Stage4", birth_date=date(1992, 8, 14), birth_time=time(8, 45), birth_city="Москва", timezone="Europe/Moscow")
    session.add(profile)
    await session.flush()
    product = (await session.execute(select(Product).where(Product.bot_id == bot_id, Product.code == code))).scalar_one_or_none()
    if product is None:
        product = (await session.execute(select(Product).where(Product.bot_id.is_(None), Product.code == code))).scalar_one_or_none()
    if product is None or currency != product.currency or amount != product.price:
        product = Product(bot_id=bot_id, code=code, title=f"{code} title", description="Stage4 product", price=amount, currency=currency, is_active=True, sort_order=77)
        session.add(product)
        await session.flush()
    order = Order(bot_id=bot_id, user_id=user.id, birth_profile_id=profile.id, product_id=product.id, amount=amount, currency=currency, status="awaiting_payment")
    session.add(order)
    await session.flush()
    return user, profile, product, order


async def _create_payment(session, setting: BotPaymentSetting, order: Order, product: Product):
    """Русский комментарий: функция `_create_payment` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return await PaymentProviderManager(session).create_payment_for_setting(
        setting=setting,
        order_id=order.id,
        amount=Decimal(order.amount),
        currency=order.currency,
        description=f"{product.title} · order #{order.id}",
    )


def _yookassa_payload(payment, order, product, *, status="succeeded", amount: str | None = None, currency: str | None = None):
    """Русский комментарий: функция `_yookassa_payload` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return {
        "type": "notification",
        "event": f"payment.{status if status != 'cancelled' else 'canceled'}",
        "object": {
            "id": payment.provider_payment_id,
            "status": status if status != "cancelled" else "canceled",
            "amount": {"value": amount or f"{Decimal(order.amount):.2f}", "currency": currency or order.currency},
            "metadata": {"bot_id": str(order.bot_id), "order_id": str(order.id), "user_id": str(order.user_id), "product_code": product.code},
        },
    }


def _prodamus_payload(payment, order, product, *, status="paid", amount: str | None = None, currency: str | None = None):
    """Русский комментарий: функция `_prodamus_payload` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return {
        "order_id": str(order.id),
        "payment_id": payment.provider_payment_id,
        "status": status,
        "amount": amount or f"{Decimal(order.amount):.2f}",
        "currency": currency or order.currency,
        "metadata_bot_id": str(order.bot_id),
        "metadata_order_id": str(order.id),
        "metadata_user_id": str(order.user_id),
        "metadata_product_code": product.code,
    }


async def test_yookassa_simulated_payment_creation(session, seeded_bot):
    """Русский комментарий: функция `test_yookassa_simulated_payment_creation` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "return_url": "http://testserver/return", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    assert payment.provider == "yookassa"
    assert payment.status == "pending"
    assert "/sandbox/yookassa/" in payment.payment_url
    assert payment.raw_payload["simulation"] is True


async def test_yookassa_webhook_success(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_yookassa_webhook_success` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _yookassa_payload(payment, order, product)
    signature = hmac_sha256_hex(payload, "whsec")
    async with await _client(session) as client:
        response = await client.post(f"/webhooks/payments/yookassa/{seeded_bot.id}", json=payload, headers={"X-YooKassa-Signature": signature})
    assert response.status_code == 200, response.text
    assert payment.status == "succeeded"
    assert order.status == "completed"
    assert (await session.scalar(select(func.count()).select_from(Report).where(Report.order_id == order.id))) == 1


async def test_yookassa_duplicate_webhook_idempotency(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_yookassa_duplicate_webhook_idempotency` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _yookassa_payload(payment, order, product)
    signature = hmac_sha256_hex(payload, "whsec")
    async with await _client(session) as client:
        first = await client.post(f"/webhooks/payments/yookassa/{seeded_bot.id}", json=payload, headers={"X-YooKassa-Signature": signature})
        second = await client.post(f"/webhooks/payments/yookassa/{seeded_bot.id}", json=payload, headers={"X-YooKassa-Signature": signature})
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True
    assert (await session.scalar(select(func.count()).select_from(Report).where(Report.order_id == order.id))) == 1
    deliveries = await session.scalars(
        select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated")
    )
    assert sum(log.payload["type"] == "document" for log in deliveries) == 1


async def test_yookassa_invalid_signature_rejected(session, seeded_bot):
    """Русский комментарий: функция `test_yookassa_invalid_signature_rejected` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _yookassa_payload(payment, order, product)
    async with await _client(session) as client:
        response = await client.post(f"/webhooks/payments/yookassa/{seeded_bot.id}", json=payload, headers={"X-YooKassa-Signature": "bad"})
    assert response.status_code == 403


async def test_yookassa_failed_cancelled_statuses_handled(session, seeded_bot):
    """Русский комментарий: функция `test_yookassa_failed_cancelled_statuses_handled` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _yookassa_payload(payment, order, product, status="cancelled")
    signature = hmac_sha256_hex(payload, "whsec")
    async with await _client(session) as client:
        response = await client.post(f"/webhooks/payments/yookassa/{seeded_bot.id}", json=payload, headers={"X-YooKassa-Signature": signature})
    assert response.status_code == 200
    assert payment.status == "cancelled"
    assert order.status == "cancelled"


async def test_prodamus_simulated_payment_creation(session, seeded_bot):
    """Русский комментарий: функция `test_prodamus_simulated_payment_creation` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "prodamus", {"payment_page_url": "https://demo.payform.ru/", "secret_key": "pay-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    assert payment.provider == "prodamus"
    assert payment.provider_payment_id == f"prodamus_order_{order.id}"
    assert "signature=" in payment.payment_url
    assert payment.raw_payload["simulation"] is True


async def test_prodamus_signature_valid(session):
    """Русский комментарий: функция `test_prodamus_signature_valid` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider = ProdamusProvider()
    payload = {"order_id": "1", "amount": "990.00", "currency": "RUB"}
    signature = provider.create_signature(payload, "whsec")
    assert await provider.verify_webhook_signature(payload, {"Sign": signature}, {"webhook_secret": "whsec"}) is True


async def test_prodamus_invalid_signature_rejected(session, seeded_bot):
    """Русский комментарий: функция `test_prodamus_invalid_signature_rejected` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "prodamus", {"payment_page_url": "https://demo.payform.ru/", "secret_key": "pay-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _prodamus_payload(payment, order, product)
    async with await _client(session) as client:
        response = await client.post(f"/webhooks/payments/prodamus/{seeded_bot.id}", data=payload, headers={"Sign": "bad"})
    assert response.status_code == 403


async def test_prodamus_webhook_success(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_prodamus_webhook_success` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    setting = await _setting(session, seeded_bot.id, "prodamus", {"payment_page_url": "https://demo.payform.ru/", "secret_key": "pay-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _prodamus_payload(payment, order, product)
    signature = ProdamusProvider().create_signature(payload, "whsec")
    async with await _client(session) as client:
        response = await client.post(f"/webhooks/payments/prodamus/{seeded_bot.id}", data=payload, headers={"Sign": signature})
    assert response.status_code == 200, response.text
    assert payment.status == "succeeded"
    assert order.status == "completed"


async def test_prodamus_duplicate_webhook_idempotency(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_prodamus_duplicate_webhook_idempotency` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    setting = await _setting(session, seeded_bot.id, "prodamus", {"payment_page_url": "https://demo.payform.ru/", "secret_key": "pay-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _prodamus_payload(payment, order, product)
    signature = ProdamusProvider().create_signature(payload, "whsec")
    async with await _client(session) as client:
        first = await client.post(f"/webhooks/payments/prodamus/{seeded_bot.id}", data=payload, headers={"Sign": signature})
        second = await client.post(f"/webhooks/payments/prodamus/{seeded_bot.id}", data=payload, headers={"Sign": signature})
    assert first.status_code == 200
    assert second.status_code == 200
    assert (await session.scalar(select(func.count()).select_from(Report).where(Report.order_id == order.id))) == 1


async def test_prodamus_failed_cancelled_statuses(session, seeded_bot):
    """Русский комментарий: функция `test_prodamus_failed_cancelled_statuses` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "prodamus", {"payment_page_url": "https://demo.payform.ru/", "secret_key": "pay-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _prodamus_payload(payment, order, product, status="failed")
    signature = ProdamusProvider().create_signature(payload, "whsec")
    async with await _client(session) as client:
        response = await client.post(f"/webhooks/payments/prodamus/{seeded_bot.id}", data=payload, headers={"Sign": signature})
    assert response.status_code == 200
    assert payment.status == "failed"
    assert order.status == "failed"


async def test_telegram_stars_invoice_payload_created(session, seeded_bot):
    """Русский комментарий: функция `test_telegram_stars_invoice_payload_created` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "telegram_stars", {"enabled": True, "currency": "XTR", "payload_secret": "stars-secret", "test_mode": True}, webhook_secret="", active=True)
    user, profile, product, order = await _order(session, seeded_bot.id, amount=Decimal("150"), currency="XTR", code="stars_report")
    payment = await _create_payment(session, setting, order, product)
    invoice = payment.raw_payload["invoice"]
    assert invoice["currency"] == "XTR"
    assert invoice["payload"].startswith("astro-stars:")
    assert invoice["prices"][0]["amount"] == 150


async def test_telegram_stars_successful_payment_parsed(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_telegram_stars_successful_payment_parsed` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    setting = await _setting(session, seeded_bot.id, "telegram_stars", {"enabled": True, "currency": "XTR", "payload_secret": "stars-secret", "test_mode": True}, webhook_secret="", active=True)
    user, profile, product, order = await _order(session, seeded_bot.id, amount=Decimal("150"), currency="XTR", code="stars_report_success")
    payment = await _create_payment(session, setting, order, product)
    update = {"successful_payment": {"currency": "XTR", "total_amount": 150, "invoice_payload": payment.provider_payment_id, "telegram_payment_charge_id": "tg_1", "provider_payment_charge_id": "stars_1"}}
    async with await _client(session) as client:
        response = await client.post("/webhooks/telegram-stars", json=update)
    assert response.status_code == 200, response.text
    assert payment.status == "succeeded"
    assert order.status == "completed"


async def test_telegram_stars_invalid_payload_rejected(session, seeded_bot):
    """Русский комментарий: функция `test_telegram_stars_invalid_payload_rejected` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "telegram_stars", {"enabled": True, "currency": "XTR", "payload_secret": "stars-secret", "test_mode": True}, webhook_secret="", active=True)
    user, profile, product, order = await _order(session, seeded_bot.id, amount=Decimal("150"), currency="XTR", code="stars_bad")
    payment = await _create_payment(session, setting, order, product)
    bad_payload = payment.provider_payment_id[:-1] + ("0" if payment.provider_payment_id[-1] != "0" else "1")
    update = {"successful_payment": {"currency": "XTR", "total_amount": 150, "invoice_payload": bad_payload, "telegram_payment_charge_id": "tg_bad", "provider_payment_charge_id": "stars_bad"}}
    async with await _client(session) as client:
        response = await client.post("/webhooks/telegram-stars", json=update)
    assert response.status_code == 403


async def test_telegram_stars_duplicate_successful_payment_does_not_duplicate_report(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_telegram_stars_duplicate_successful_payment_does_not_duplicate_report` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    setting = await _setting(session, seeded_bot.id, "telegram_stars", {"enabled": True, "currency": "XTR", "payload_secret": "stars-secret", "test_mode": True}, webhook_secret="", active=True)
    user, profile, product, order = await _order(session, seeded_bot.id, amount=Decimal("150"), currency="XTR", code="stars_dup")
    payment = await _create_payment(session, setting, order, product)
    update = {"successful_payment": {"currency": "XTR", "total_amount": 150, "invoice_payload": payment.provider_payment_id, "telegram_payment_charge_id": "tg_dup", "provider_payment_charge_id": "stars_dup"}}
    async with await _client(session) as client:
        first = await client.post("/webhooks/telegram-stars", json=update)
        second = await client.post("/webhooks/telegram-stars", json=update)
    assert first.status_code == 200
    assert second.status_code == 200
    assert (await session.scalar(select(func.count()).select_from(Report).where(Report.order_id == order.id))) == 1


async def test_payment_amount_mismatch_rejected(session, seeded_bot):
    """Русский комментарий: функция `test_payment_amount_mismatch_rejected` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _yookassa_payload(payment, order, product, amount="1.00")
    signature = hmac_sha256_hex(payload, "whsec")
    async with await _client(session) as client:
        response = await client.post(f"/webhooks/payments/yookassa/{seeded_bot.id}", json=payload, headers={"X-YooKassa-Signature": signature})
    assert response.status_code == 400
    assert "amount mismatch" in response.text


async def test_payment_currency_mismatch_rejected(session, seeded_bot):
    """Русский комментарий: функция `test_payment_currency_mismatch_rejected` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True})
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    payload = _yookassa_payload(payment, order, product, currency="USD")
    signature = hmac_sha256_hex(payload, "whsec")
    async with await _client(session) as client:
        response = await client.post(f"/webhooks/payments/yookassa/{seeded_bot.id}", json=payload, headers={"X-YooKassa-Signature": signature})
    assert response.status_code == 400
    assert "currency mismatch" in response.text


async def test_provider_selection_by_bot_id(session, seeded_bot):
    """Русский комментарий: функция `test_provider_selection_by_bot_id` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    second_bot = Bot(name="Second", slug="second", status="active", brand_name="Second")
    session.add(second_bot)
    await session.flush()
    await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "a", "secret_key": "b", "test_mode": True}, active=True)
    await _setting(session, second_bot.id, "prodamus", {"payment_page_url": "https://demo.payform.ru/", "secret_key": "c", "test_mode": True}, active=True)
    manager = PaymentProviderManager(session)
    assert (await manager.get_provider_for_bot(seeded_bot.id)).provider_name == "yookassa"
    assert (await manager.get_provider_for_bot(second_bot.id)).provider_name == "prodamus"


async def test_one_active_provider_per_bot_via_admin(session, seeded_bot):
    """Русский комментарий: функция `test_one_active_provider_per_bot_via_admin` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        csrf = await _login(client)
        y = await client.post("/admin/payment-settings", data={"csrf_token": csrf, "bot_id": seeded_bot.id, "provider": "yookassa", "is_active": "true", "shop_id": "shop", "secret_key": "secret", "webhook_secret": "whsec", "test_mode": "true"})
        csrf = _extract_csrf((await client.get("/admin/payment-settings")).text)
        p = await client.post("/admin/payment-settings", data={"csrf_token": csrf, "bot_id": seeded_bot.id, "provider": "prodamus", "is_active": "true", "payment_page_url": "https://demo.payform.ru/", "secret_key": "secret", "webhook_secret": "whsec", "test_mode": "true"})
    assert y.status_code in {302, 303}
    assert p.status_code in {302, 303}
    active = list((await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == seeded_bot.id, BotPaymentSetting.is_active.is_(True)))).scalars())
    assert len(active) == 1
    assert active[0].provider == "prodamus"


async def test_admin_payment_settings_test_page_works(session, seeded_bot):
    """Русский комментарий: функция `test_admin_payment_settings_test_page_works` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True}, active=True)
    async with await _client(session) as client:
        await _login(client)
        page = await client.get(f"/admin/payment-settings/{setting.id}/test")
        response = await client.post(f"/admin/payment-settings/{setting.id}/test", data={"csrf_token": _extract_csrf(page.text)})
    assert page.status_code == 200
    assert response.status_code in {302, 303}
    payment = (await session.execute(select(Payment).where(Payment.provider == "yookassa").order_by(Payment.id.desc()))).scalars().first()
    assert payment is not None
    assert payment.status == "pending"


async def test_no_live_http_calls_when_allow_live_disabled(session, seeded_bot, monkeypatch):
    """Русский комментарий: функция `test_no_live_http_calls_when_allow_live_disabled` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings
    monkeypatch.setattr(settings, "allow_live_payment_calls", False)

    class ExplodingClient:
        """Русский комментарий: класс `ExplodingClient` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        def __init__(self, *args, **kwargs):
            """Русский комментарий: функция `__init__` в `tests/test_stage4_payments.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
            raise AssertionError("live HTTP client must not be constructed")

    monkeypatch.setattr("app.services.payments.yookassa_provider.httpx.AsyncClient", ExplodingClient)
    setting = await _setting(session, seeded_bot.id, "yookassa", {"shop_id": "test-shop", "secret_key": "test-secret", "test_mode": True}, active=True)
    user, profile, product, order = await _order(session, seeded_bot.id)
    payment = await _create_payment(session, setting, order, product)
    assert payment.provider == "yookassa"
    assert payment.raw_payload["simulation"] is True
