"""Проверки прямого перевода ЮMoney без сетевых запросов и реальных денег."""

import hashlib
import hmac
from decimal import Decimal
from urllib.parse import quote, urlencode

import httpx
import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models.bot import BotPaymentSetting
from app.models.payment import Payment
from app.models.report import Report
from app.repositories.products import ProductRepository
from app.services.admin.secrets import encrypt_json
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.base import PaymentCreateRequest
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.web_checkout import available_web_methods
from app.services.payments.yoomoney import YOOMONEY, YooMoneyProvider
from tests.test_stage3_admin import _client, _login
from tests.test_web_shop import _field, _make_order
from tests.test_web_shop import browser as browser

ORIGIN = "https://shop.example"
RECEIVER = "410000000000001"
KEY = "offline-notification-fixture"


@pytest.fixture
async def wallet(session, seeded_bot, monkeypatch):
    """Создаёт независимые настройки в тестовой БД, приём денег эмулирует тест."""
    monkeypatch.setattr(settings, "web_shop_enabled", True)
    monkeypatch.setattr(settings, "base_url", ORIGIN)
    monkeypatch.setattr(settings, "payment_webhook_base_url", ORIGIN)
    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    seeded_bot.terms_url = ORIGIN + "/terms"
    row = BotPaymentSetting(
        bot_id=seeded_bot.id,
        provider=YOOMONEY,
        is_active=False,
        settings_encrypted=encrypt_json(
            {"receiver": RECEIVER, "web_checkout_enabled": True, "test_mode": False}
        ),
        webhook_secret_encrypted=TokenCrypto().encrypt(KEY),
    )
    session.add(row)
    await session.commit()
    return row


def _notification(label, **overrides):
    """Подписывает независимую форму с комиссией и дополнительными параметрами."""
    form = {
        "notification_type": "p2p-incoming",
        "operation_id": "1230000000000001",
        "amount": "593.07",
        "withdraw_amount": "599.00",
        "currency": "643",
        "datetime": "2026-12-01T00:00:00Z",
        "sender": "410000000000002",
        "label": label,
        "unaccepted": "false",
        "codepro": "false",
        "empty": "",
        "extra": "слово + знак & /",
        **overrides,
    }
    message = "&".join(f"{k}={quote(form[k], safe='')}" for k in sorted(form))
    form["sign"] = hmac.new(KEY.encode(), message.encode(), hashlib.sha256).hexdigest()
    return form


async def test_wallet_admin_keeps_payment_keys_private_and_web_only(session, seeded_bot):
    """Проверяет сохранение, очистку при смене кошелька и запрет тестовых платежей."""
    async with await _client(session) as client:
        path = "/admin/payment-settings"
        csrf = await _login(client)
        form = {
            "bot_id": str(seeded_bot.id),
            "provider": YOOMONEY,
            "is_active": "true",
            "web_checkout_enabled": "true",
            "csrf_token": csrf,
        }
        query = select(BotPaymentSetting).where(BotPaymentSetting.provider == YOOMONEY)
        await client.post(path, data={**form, "receiver": "incorrect"})
        assert await session.scalar(query) is None
        saved = await client.post(path, data={**form, "receiver": RECEIVER, "webhook_secret": KEY})
        assert saved.status_code == 303
        row = await session.scalar(query)
        assert row and not row.is_active
        assert RECEIVER not in row.settings_encrypted and KEY not in row.webhook_secret_encrypted
        page = (await client.get(saved.headers["location"])).raise_for_status().text
        assert "ЮMoney напрямую" in page and f"/webhooks/payments/yoomoney/{seeded_bot.id}" in page
        assert RECEIVER not in page and KEY not in page and 'name="is_active"' not in page
        manager = PaymentProviderManager(session)
        assert (await manager.get_provider_for_bot(seeded_bot.id)).provider_name == "mock"
        await client.post(path, data=form)
        assert manager.decrypt_setting(row)["receiver"] == RECEIVER
        assert manager.decrypt_setting(row)["webhook_secret"] == KEY
        base = f"{path}/{row.id}"
        assert (await client.get(base + "/test")).status_code == 403
        assert (await client.post(base + "/test", data=form)).status_code == 403
        assert (await client.post(base + "/check", data=form)).status_code == 303
        assert await session.scalar(select(Payment)) is None
        await client.post(path, data={**form, "receiver": "410000000000003"})
        assert not row.webhook_secret_encrypted


async def test_wallet_gates_and_telegram_isolation(session, wallet, seeded_bot, monkeypatch):
    """Требует рабочие настройки, опубликованные условия и заказ именно с витрины."""
    assert set(await available_web_methods(session, wallet.bot_id)) == {YOOMONEY}
    config = PaymentProviderManager(session).decrypt_setting(wallet)
    request = PaymentCreateRequest(
        bot_id=wallet.bot_id,
        order_id=1,
        currency="RUB",
        amount=Decimal("599.00"),
        description="Финансы",
        return_url=ORIGIN,
    )
    with pytest.raises(ValueError):
        await YooMoneyProvider().create_payment(request, config)
    for key, value in (
        ("allow_live_payment_calls", False),
        ("base_url", "http://shop.example"),
        ("payment_webhook_base_url", "http://shop.example"),
        ("web_shop_enabled", False),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(settings, key, value)
            assert not await available_web_methods(session, wallet.bot_id)
    seeded_bot.terms_url = None
    await session.flush()
    assert not await available_web_methods(session, wallet.bot_id)
    seeded_bot.terms_url = ORIGIN + "/terms"
    wallet.webhook_secret_encrypted = None
    await session.flush()
    assert not await available_web_methods(session, wallet.bot_id)


async def test_wallet_rejects_non_settled_transfers(wallet, session):
    """Отклоняет пробные, неподписанные, замороженные и некорректные уведомления."""
    provider = YooMoneyProvider()
    config = PaymentProviderManager(session).decrypt_setting(wallet)
    label = "ym1_1_1_" + "a" * 24
    parsed = await provider.parse_webhook(_notification(label), {}, config)
    assert parsed.amount == Decimal("599.00")
    for change in (
        {"test_notification": "true"},
        {"unaccepted": "true"},
        {"codepro": "true"},
        {"currency": "840"},
        {"notification_type": "card-incoming"},
        {"operation_id": ""},
        {"amount": "999.00"},
        {"withdraw_amount": ""},
        {"amount": "0.00"},
        {"amount": "NaN"},
    ):
        with pytest.raises(ValueError):
            await provider.parse_webhook(_notification(label, **change), {}, config)
    old = _notification(label)
    old["sha1_hash"] = old.pop("sign")[:40]
    with pytest.raises(ValueError):
        await provider.parse_webhook(old, {}, config)


async def test_wallet_web_order_issues_one_private_pdf(session, wallet, browser):  # noqa: F811
    """Проводит покупку и повтор уведомления, проверяет защиту файла и возврат в браузер."""
    bot_id = wallet.bot_id
    endpoint = f"/webhooks/payments/yoomoney/{bot_id}"
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=bot_id)
    product.price = Decimal("599")
    await session.commit()
    async with httpx.AsyncClient(transport=browser, base_url=ORIGIN) as client:
        path, csrf = await _make_order(client, session, bot_id, YOOMONEY)
        assert "yoomoney.ru" not in (await client.get(path)).headers["content-security-policy"]
        for _ in range(2):
            assert (await client.post(path + "/pay", data={"csrf": csrf})).status_code == 303
        page = (await client.get(path)).raise_for_status()
        assert "form-action 'self' https://yoomoney.ru;" in page.headers["content-security-policy"]
        assert 'action="https://yoomoney.ru/quickpay/confirm" method="post"' in page.text
        assert _field(page.text, "receiver") == RECEIVER and KEY not in page.text
        assert (
            _field(page.text, "paymentType") == "PC"
            and _field(page.text, "quickpay-form") == "button"
        )
        assert _field(page.text, "sum") == "599.00"
        success = _field(page.text, "successURL")
        assert success == ORIGIN + path + "?from=yoomoney"
        returned = (await client.get(success)).raise_for_status()
        assert "Ждём подтверждения" in returned.text and "quickpay/confirm" not in returned.text
        label = _field(page.text, "label")
        assert label == (await session.scalar(select(Payment))).provider_payment_id
        assert len(label) <= 64 and await session.scalar(select(func.count(Payment.id))) == 1
        confirm = await client.post(path + "/confirm", data={"csrf": csrf})
        assert confirm.status_code == 303 and confirm.headers["location"] == path + "?from=yoomoney"
        payload = _notification(label)
        assert (await client.post(endpoint, json=payload)).status_code == 415
        double = urlencode(payload) + "&amount=" + payload["amount"]
        assert (
            await client.post(
                endpoint,
                content=double,
                headers={
                    "content-type": "application/x-www-form-urlencoded",
                },
            )
        ).status_code == 400
        assert (
            await client.post(endpoint, data={**payload, "amount": "593.06"})
        ).status_code == 403
        other_label = label[:-1] + ("x" if label[-1] != "x" else "y")
        for bad in (
            _notification(label, withdraw_amount="598.00"),
            _notification(other_label),
            _notification(label.replace(f"ym1_{bot_id:x}_", "ym1_ff_")),
        ):
            assert (await client.post(endpoint, data=bad)).status_code in {400, 404}
        assert (await client.get(path + "/pdf")).status_code == 404
        assert await session.scalar(select(Report)) is None
        first = (await client.post(endpoint, data=payload)).raise_for_status().json()
        original_pdf = (await client.get(path + "/pdf")).content
        assert original_pdf.startswith(b"%PDF")
        session.expire_all()
        second = (await client.post(endpoint, data=payload)).raise_for_status().json()
        assert not first["duplicate"] and second["duplicate"]
        assert first["report_id"] == second["report_id"] and first["report_id"]
        assert await session.scalar(select(func.count(Report.id))) == 1
        assert (
            await client.post(endpoint, data=_notification(label, operation_id="7"))
        ).status_code == 400
        raw = (await session.scalar(select(Payment))).raw_payload
        assert raw["last_event_id"] == payload["operation_id"]
        assert raw["last_webhook"]["credited"] == "593.07"
        for private in (payload["sender"], RECEIVER, KEY, payload["sign"], payload["extra"]):
            assert private not in str(raw)
        assert (await client.get(path + "/pdf")).content == original_pdf
        assert "quickpay/confirm" not in (await client.get(path)).text
        async with httpx.AsyncClient(transport=browser, base_url=ORIGIN) as visitor:
            assert (await visitor.get(path + "/pdf")).status_code == 404


async def test_wallet_rotation_blocks_old_invoice(session, wallet, browser):  # noqa: F811
    """Старую метку нельзя использовать при смене реквизитов продавца."""
    endpoint = f"/webhooks/payments/yoomoney/{wallet.bot_id}"
    async with httpx.AsyncClient(transport=browser, base_url=ORIGIN) as client:
        path, csrf = await _make_order(client, session, wallet.bot_id, YOOMONEY)
        assert (await client.post(path + "/pay", data={"csrf": csrf})).status_code == 303
        label = _field((await client.get(path)).text, "label")
        wallet.settings_encrypted = encrypt_json(
            {
                "receiver": "410000000000003",
                "web_checkout_enabled": True,
                "test_mode": False,
            }
        )
        await session.commit()
        assert "quickpay/confirm" not in (await client.get(path)).text
        data = _notification(label, amount="980.20", withdraw_amount="990.00")
        rejected = await client.post(endpoint, data=data)
        assert rejected.status_code == 400 and "transfer mismatch" in rejected.text
        assert (await client.get(path + "/pdf")).status_code == 404


async def test_wallet_and_store_use_separate_credentials(session, wallet):
    """Оба способа доступны одновременно, отключение кошелька не меняет магазин."""
    store = BotPaymentSetting(
        bot_id=wallet.bot_id,
        provider="yookassa",
        is_active=False,
        settings_encrypted=encrypt_json(
            {
                "web_checkout_enabled": True,
                "test_mode": False,
                "shop_id": "offline",
                "secret_key": "offline-store-key",
                "web_payment_methods": ["sbp", "yoo_money"],
            }
        ),
    )
    session.add(store)
    await session.flush()
    methods = await available_web_methods(session, wallet.bot_id)
    assert set(methods) == {"sbp", "yoo_money", YOOMONEY}
    assert methods["yoo_money"].setting is store and methods[YOOMONEY].setting is wallet
    wallet.webhook_secret_encrypted = None
    await session.flush()
    assert set(await available_web_methods(session, wallet.bot_id)) == {"sbp", "yoo_money"}
