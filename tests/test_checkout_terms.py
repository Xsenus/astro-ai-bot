"""Проверяет фиксацию согласия с условиями покупки до выпуска счёта."""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy import select

from app.bot.handlers.payments import send_linked_order_payment, stars_success
from app.bot.handlers.reports import send_products_menu
from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.bot import BotPaymentSetting
from app.models.order import Order
from app.models.payment import Payment
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.services.admin.secrets import encrypt_json
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.checkout_terms import PurchaseTermsError, purchase_terms_url
from app.services.payments.stars_checkout import (
    available_star_prices, prepare_stars_invoice, stars_api_enabled, validate_stars_receipt,
)
from tests.test_miniapp_checkout import TOKEN, signed_init_data
from tests.test_web_shop import _field
from tests.test_web_shop import browser as browser

V1 = "https://shop.example/terms/v1"
V2 = "https://shop.example/terms/v2"


@pytest.mark.parametrize("url", [
    "http://shop.example", "javascript:alert(1)", "https://admin@shop.example", "https:///terms", "https://shop.example:broken/",
])
def test_only_public_https_terms_are_offered(url):
    """Не выдаёт ссылку с другим протоколом, без домена или с учётными данными."""
    assert purchase_terms_url(url) is None


async def test_native_invoice_checks_terms_and_preserves_an_accepted_receipt(session, seeded_bot, monkeypatch, tmp_path):
    """Отклоняет старое согласие перед списанием и обслуживает уже подтверждённую оплату."""
    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "telegram_api_test_environment", False)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "fixture_resume_bot"
    stars = BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({"test_mode": False, "prices_xtr": {"finance_report": 101}}),
    )
    session.add(stars)
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    profile = await flow.create_birth_profile(
        seeded_bot.id, user.id, BirthProfileInput("Анна", "10.07.1992", "08:45", "Бердск"),
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    await session.commit()
    issue_invoice = AsyncMock(return_value="https://t.me/$terms-fixture")

    @asynccontextmanager
    async def invoice_bot(token):
        """Выдаёт фиктивную ссылку без запроса Telegram."""
        assert token == TOKEN
        yield SimpleNamespace(create_invoice_link=issue_invoice)

    async def test_session():
        """Передаёт тестовую сессию ASGI-приложению."""
        yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    monkeypatch.setattr("app.api.routes.miniapp_checkout.TelegramBot", invoice_bot)
    base = f"/miniapp/{seeded_bot.id}"
    path = f"{base}/checkout/{product.id}"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    order_form = {"birth_profile_id": profile.id}
    receipt_options = {"bot_id": seeded_bot.id, "telegram_id": 12345, "amount": 101, "currency": "XTR"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        catalogue = (await client.get(f"{base}/catalog")).raise_for_status().json()
        finance = next(item for item in catalogue["products"] if item["id"] == product.id)
        assert finance["stars"] is None and finance["sample_pdf"]
        missing = await client.post(path, headers=auth, json=order_form)
        assert missing.status_code == 409 and missing.json()["terms_url"] is None
        seeded_bot.terms_url = V1
        await session.commit()
        catalogue = (await client.get(f"{base}/catalog")).raise_for_status().json()
        assert catalogue["terms"] == {"required": True, "url": V1}
        assert {item["code"]: item["stars"] for item in catalogue["products"] if item["stars"]} == {"finance_report": 101}
        for invalid in (None, V2):
            denied = await client.post(path, headers=auth, json={**order_form, "terms_accepted_url": invalid})
            assert denied.status_code == 409 and denied.json()["terms_url"] == V1
        assert not (await session.scalars(select(Order))).all() and issue_invoice.await_count == 0
        for _ in range(2):
            assert (await client.post(path, headers=auth, json={**order_form, "terms_accepted_url": V1})).is_success
        first = await session.scalar(select(Order))
        assert first.terms_accepted_url == V1 and first.terms_accepted_at and issue_invoice.await_count == 2
        first_payload = issue_invoice.await_args.kwargs["payload"]
        assert issue_invoice.await_args_list[0].kwargs["payload"] == first_payload
        history = f"{base}/orders?order={first.id}"
        resume = f"order-{first.id}"
        assert (await client.get(history)).status_code == 401
        foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
        assert (await client.get(history, headers=foreign)).json()["orders"] == []
        original = (await client.get(history, headers=auth)).raise_for_status()
        assert original.headers["cache-control"] == "private, no-store"
        assert original.json()["orders"][0]["payment_resume"] == {
            "url": f"https://t.me/fixture_resume_bot?start={resume}", "test": False,
        }
        assert first_payload not in original.text
        payer = SimpleNamespace(from_user=SimpleNamespace(id=12345), chat=SimpleNamespace(type="private"),
                                answer=AsyncMock(), answer_invoice=AsyncMock())
        assert (await client.post(path, headers=auth, json={
            **order_form, "terms_accepted_url": V1, "cover_theme": "lunar",
        })).is_success
        authorized_payload = issue_invoice.await_args.kwargs["payload"]
        initial_config = stars.settings_encrypted
        stars.settings_encrypted = encrypt_json({"test_mode": False, "prices_xtr": {"finance_report": 121}})
        await session.commit()
        for _ in range(2):
            await send_linked_order_payment(payer, session, seeded_bot.id, resume)
        assert payer.answer_invoice.await_count == 2
        assert all(call.kwargs["payload"] == first_payload and call.kwargs["prices"][0]["amount"] == 101
                   for call in payer.answer_invoice.await_args_list)
        assert len((await session.scalars(select(Order))).all()) == len((await session.scalars(select(Payment))).all()) == 2
        with monkeypatch.context() as switched_environment:
            switched_environment.setattr(settings, "telegram_api_test_environment", True)
            assert "payment_resume" not in (await client.get(history, headers=auth)).json()["orders"][0]
            await send_linked_order_payment(payer, session, seeded_bot.id, resume)
        await validate_stars_receipt(session, invoice_payload=authorized_payload, pre_checkout_id="in-flight", **receipt_options)
        stars.is_active = False
        await session.commit()
        with pytest.raises(ValueError, match="пока недоступна"):
            await validate_stars_receipt(session, invoice_payload=first_payload, pre_checkout_id="paused", **receipt_options)
        stars.is_active = True
        stars.settings_encrypted = initial_config
        seeded_bot.terms_url = V2
        await session.commit()
        assert "payment_resume" not in (await client.get(history, headers=auth)).json()["orders"][0]
        await send_linked_order_payment(payer, session, seeded_bot.id, resume)
        assert payer.answer_invoice.await_count == 2
        with pytest.raises(PurchaseTermsError):
            await validate_stars_receipt(session, invoice_payload=first_payload, pre_checkout_id="later", **receipt_options)
        stale = await client.post(path, headers=auth, json={**order_form, "terms_accepted_url": V1})
        assert stale.status_code == 409 and stale.json()["terms_url"] == V2
        assert (await client.post(path, headers=auth, json={**order_form, "terms_accepted_url": V2})).is_success
        assert issue_invoice.await_args.kwargs["payload"] != first_payload
        assert first.terms_accepted_url == V1
        assert (await session.scalar(select(Order).order_by(Order.id.desc()))).terms_accepted_url == V2
        stars.is_active = False
        await session.commit()
        old_order, _ = await validate_stars_receipt(session, invoice_payload=authorized_payload, **receipt_options)
        monkeypatch.setattr(settings, "allow_live_telegram_calls", False)
        accepted_receipt = SimpleNamespace(invoice_payload=authorized_payload, total_amount=101, currency="XTR",
                                          telegram_payment_charge_id="synthetic-terms-charge")
        await stars_success(SimpleNamespace(from_user=SimpleNamespace(id=12345), successful_payment=accepted_receipt), seeded_bot.id, session)
        assert (await ReportRepository(session).get_by_order(old_order.id)).status == "ready"


async def test_live_stars_pilot_only_offers_the_invoice_to_the_selected_buyer(session, seeded_bot, monkeypatch):
    """Ограничивает приватный счёт в меню, сервисе оформления и на этапе списания."""
    monkeypatch.setattr(settings, "allow_live_payment_calls", False)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "telegram_api_test_environment", False)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    pilot_buyer, second_buyer = 12345, 67890
    monkeypatch.setattr(settings, "telegram_stars_live_pilot", (seeded_bot.id, pilot_buyer))
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.terms_url = V1
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({"test_mode": False, "prices_xtr": {"finance_report": 1}}),
    ))
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(pilot_buyer, first_name="Анна"))
    other = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(second_buyer, first_name="Ирина"))
    for buyer in (user, other):
        await flow.create_birth_profile(
            seeded_bot.id, buyer.id, BirthProfileInput(buyer.first_name, "10.07.1992", "08:45", "Бердск"),
        )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    await session.commit()
    assert await available_star_prices(session, seeded_bot) == {}
    assert not stars_api_enabled(seeded_bot.id + 1)
    for chat_id, chat_type, visible in (
        (pilot_buyer, "private", True), (second_buyer, "private", False), (pilot_buyer, "supergroup", False),
    ):
        message = SimpleNamespace(chat=SimpleNamespace(id=chat_id, type=chat_type), answer=AsyncMock())
        await send_products_menu(message, session=session, bot_id=seeded_bot.id)
        keyboard = message.answer.await_args.kwargs["reply_markup"].inline_keyboard
        assert any("1 ⭐" in button.text for row in keyboard for button in row) == visible
    with pytest.raises(ValueError, match="Stars.*недоступна"):
        await prepare_stars_invoice(session, user=other, product=product, terms_accepted_url=V1)
    order, payment = await prepare_stars_invoice(session, user=user, product=product, terms_accepted_url=V1)
    repeated = await prepare_stars_invoice(session, user=user, product=product, terms_accepted_url=V1)
    assert repeated == (order, payment)
    receipt = dict(bot_id=seeded_bot.id, invoice_payload=payment.provider_payment_id, amount=1, currency="XTR")
    with pytest.raises(ValueError, match="другой анкете"):
        await validate_stars_receipt(session, telegram_id=second_buyer, pre_checkout_id="forwarded", **receipt)
    with monkeypatch.context() as switched:
        switched.setattr(settings, "telegram_stars_live_pilot", (seeded_bot.id, second_buyer))
        with pytest.raises(ValueError, match="пока недоступна"):
            await validate_stars_receipt(session, telegram_id=pilot_buyer, pre_checkout_id="expired-pilot", **receipt)
    assert await validate_stars_receipt(session, telegram_id=pilot_buyer, pre_checkout_id="accepted", **receipt) == repeated


async def test_web_requires_current_terms_to_create_an_invoice(session, seeded_bot, browser):  # noqa: F811
    """Проверяет подтверждение условий и пересоздание заказа после смены редакции."""
    seeded_bot.terms_url = V1
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"web_checkout_enabled": True, "test_mode": True}),
    ))
    await session.commit()
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    path = f"/shop/{seeded_bot.id}/products/{product.id}"
    async with httpx.AsyncClient(transport=browser, base_url="http://local") as client:
        page = (await client.get(path)).raise_for_status().text
        assert "Я прочитал(а) и принимаю условия" in page and f'href="{V1}"' in page
        form = {
            "csrf": _field(page, "csrf"), "request_key": _field(page, "request_key"), "method": "sbp",
            "name": "Анна", "birth_date": "10 июля 1992", "birth_time": "08:45", "birth_city": "Бердск",
        }
        denied = await client.post(path, data=form)
        assert denied.status_code == 422 and "подтверди согласие" in denied.text
        assert not (await session.scalars(select(Order))).all()
        ordered = await client.post(path, data={**form, "terms_accepted_url": V1})
        assert ordered.status_code == 303
        first = await session.scalar(select(Order))
        assert first.terms_accepted_url == V1 and first.terms_accepted_at
        seeded_bot.terms_url = V2
        await session.commit()
        old = await client.post(ordered.headers["location"] + "/pay", data={"csrf": form["csrf"]})
        assert old.status_code == 409 and "подтвердить актуальные условия покупки" in old.text
        assert not (await session.scalars(select(Payment))).all()
        page = (await client.get(path)).raise_for_status().text
        form |= {"request_key": _field(page, "request_key"), "terms_accepted_url": V2}
        ordered = await client.post(path, data=form)
        assert ordered.status_code == 303
        second = await session.scalar(select(Order).order_by(Order.id.desc()))
        assert second.id != first.id and second.terms_accepted_url == V2
        assert (await client.post(ordered.headers["location"] + "/pay", data={"csrf": form["csrf"]})).status_code == 303


async def test_shop_explains_unavailable_checkout_before_input(session, seeded_bot, browser):  # noqa: F811
    """Проверяет раннее предупреждение и доступ к примерам без формы."""
    seeded_bot.support_url = "https://example.org/help"
    seeded_bot.privacy_url = "javascript:alert(7)"
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    path = f"/shop/{seeded_bot.id}"
    async with httpx.AsyncClient(transport=browser, base_url="http://local") as client:
        for url in [path, f"{path}/products/{product.id}"]:
            html = (await client.get(url)).raise_for_status().text
            assert "Оплата на сайте пока недоступна" in html
            assert seeded_bot.support_url in html and seeded_bot.privacy_url not in html
        assert html.index("Оплата на сайте") < html.index('id="shop-birth-form"')
        assert "PDF с точным временем" in html and "PDF по дате и городу" in html
