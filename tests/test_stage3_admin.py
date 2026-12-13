"""Русский комментарий: модуль `tests/test_stage3_admin.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
from sqlalchemy import func, select

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.admin_log import AdminLog
from app.models.bot import Bot, BotPaymentSetting, BotReportSetting
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.prompt import Prompt
from app.models.report import Report
from app.repositories.products import ProductRepository
from app.services.admin.secrets import decrypt_json, encrypt_json
from app.services.admin.delivery_queue import delivery_queue
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.prompts.service import PromptService


def _extract_csrf(html: str) -> str:
    """Русский комментарий: функция `_extract_csrf` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, html[:500]
    return match.group(1)


async def _client(session):
    """Русский комментарий: функция `_client` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: функция `override_get_session` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver", follow_redirects=False)


async def _login(client: httpx.AsyncClient) -> str:
    """Русский комментарий: функция `_login` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    page = await client.get("/admin/login")
    assert page.status_code == 200
    token = _extract_csrf(page.text)
    response = await client.post("/admin/login", data={"username": "admin", "password": "password", "csrf_token": token})
    assert response.status_code in {302, 303}
    form = await client.get("/admin/bots/new")
    assert form.status_code == 200
    return _extract_csrf(form.text)


async def _csrf(client: httpx.AsyncClient, path: str = "/admin/bots/new") -> str:
    """Русский комментарий: функция `_csrf` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    page = await client.get(path)
    assert page.status_code == 200, page.text[:300]
    return _extract_csrf(page.text)


async def _paid_order_fixture(session, seeded_bot):
    """Русский комментарий: функция `_paid_order_fixture` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    flow = BotFlowService(session)
    user = await flow.upsert_user(
        bot_id=seeded_bot.id,
        telegram_user=TelegramUserData(telegram_id=88001, username="stage3", first_name="Stage"),
    )
    profile_result = await flow.create_birth_profile_and_mini_report(
        bot_id=seeded_bot.id,
        user=user,
        payload=BirthProfileInput(name="Stage", birth_date="14.08.1992", birth_time="08:45", birth_city="Москва"),
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order_payment = await flow.create_order_and_payment(
        bot_id=seeded_bot.id,
        user=user,
        product_id=product.id,
        birth_profile_id=profile_result.birth_profile.id,
    )
    return user, profile_result.birth_profile, order_payment.order, order_payment.payment


async def test_admin_prompt_copy_stays_scoped_and_logout_revokes_access(session, seeded_bot):
    """Изолирует шаблон конкретного бота и проверяет защиту форм до и после выхода."""
    prompt = await session.scalar(select(Prompt).where(Prompt.code == "finance_report"))
    original = prompt.system_prompt
    bot_id = seeded_bot.id
    async with await _client(session) as client:
        csrf = await _login(client)
        for path in ("settings", "report-settings", "prompts?bot_id=0&code=finance_report"):
            page = await client.get(f"/admin/{path}")
            assert page.status_code == 200
        copy_url = f"/admin/prompts/{prompt.id}/copy-to-bot"
        form = {"target_bot_id": bot_id}
        blocked = await client.post(copy_url, data=form)
        assert blocked.status_code == 403
        assert await session.scalar(select(Prompt).where(Prompt.bot_id == bot_id)) is None
        form["csrf_token"] = csrf
        assert (await client.post(copy_url, data=form)).status_code == 303
        clone = await session.scalar(select(Prompt).where(Prompt.bot_id == bot_id))
        assert clone.code == prompt.code and not clone.is_active
        path = f"/admin/prompts/{clone.id}"
        assert (await client.get(path + "/edit")).status_code == 200
        edit = dict(
            csrf_token=csrf, bot_id=bot_id, code=clone.code, version=clone.version,
            system_prompt="Инструкция для одного бота", user_prompt_template="Тема {name}",
        )
        assert (await client.post(path, data=edit)).status_code == 303
        for action, active in (("activate", True), ("deactivate", False)):
            response = await client.post(f"{path}/{action}", data={"csrf_token": csrf})
            assert response.status_code == 303
            await session.refresh(clone)
            assert clone.bot_id == bot_id and clone.is_active is active
            assert clone.system_prompt == edit["system_prompt"]
            await session.refresh(prompt)
            assert prompt.is_active and prompt.bot_id is None and prompt.system_prompt == original

        logout = await client.post("/admin/logout", data={"csrf_token": csrf})
        assert logout.status_code == 303 and logout.headers["location"] == "/admin/login"
        assert (await client.get("/admin/prompts")).status_code == 401
        assert (await client.post(path + "/activate", data=form)).status_code == 401
        await session.refresh(clone)
        assert not clone.is_active


async def test_admin_scoped_search_and_bot_state_log(session, seeded_bot):
    """Проверяет поиск по номеру, сочетание фильтров, состояние бота и журнал изменений."""
    user, _, order, _ = await _paid_order_fixture(session, seeded_bot)
    bot_id = seeded_bot.id
    async with await _client(session) as client:
        token = await _login(client)
        params = {"bot_id": bot_id, "q": user.telegram_id}
        for page, row in (("users", user), ("orders", order)):
            if page == "orders":
                params.update(status=order.status, product="finance_report")
            link = f"/admin/{page}/{row.id}"
            match = await client.get(f"/admin/{page}", params=params)
            assert match.status_code == 200 and link in match.text
            other = await client.get(f"/admin/{page}", params={**params, "bot_id": bot_id + 1})
            assert other.status_code == 200 and link not in other.text
        url = f"/admin/bots/{bot_id}"
        assert (await client.post(url + "/check", data={"csrf_token": token})).status_code == 303
        for status in ("inactive", "active"):
            response = await client.post(url + "/toggle", data={"csrf_token": token})
            assert response.status_code == 303
            await session.refresh(seeded_bot)
            assert seeded_bot.status == status
    actions = list(await session.scalars(select(AdminLog.action).where(AdminLog.bot_id == bot_id)))
    assert actions.count("enable_disable_bot") == 2 and actions.count("check_bot_settings") == 1


async def test_admin_login_required(session):
    """Русский комментарий: функция `test_admin_login_required` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        response = await client.get("/admin")
    assert response.status_code == 401


async def test_admin_login_success(session):
    """Русский комментарий: функция `test_admin_login_success` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        await _login(client)
        response = await client.get("/admin")
    assert response.status_code == 200


async def test_admin_dashboard_opens(session, seeded_bot):
    """Русский комментарий: функция `test_admin_dashboard_opens` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        await _login(client)
        response = await client.get(f"/admin?bot_id={seeded_bot.id}")
    assert response.status_code == 200
    assert "Dashboard" in response.text


async def test_admin_delivery_queue_keeps_payment_pdf_and_telegram_states_distinct(session, seeded_bot, monkeypatch):
    """Проверяет этапы выдачи, приватность, фильтр и исключение закрытых покупок."""
    now = datetime.now(UTC)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://example.invalid/private-config-marker")
    user = await BotFlowService(session).upsert_user(
        seeded_bot.id, identity=TelegramUserData(837304, first_name="Имя тестового покупателя"),
    )
    product = await ProductRepository(session).get_by_code(bot_id=seeded_bot.id, code="finance_report")

    async def build_order(
        *, status="completed", report_status="ready", state=None, age=0, retry=None,
        payment=True, web=False, attempts=0, has_pdf=True, amount=599,
    ):
        """Формирует отдельную покупку с заданным этапом без вызовов провайдеров."""
        order = Order(
            bot_id=seeded_bot.id, user_id=user.id, product_id=product.id, amount=Decimal(amount),
            currency="RUB", status=status, paid_at=now - timedelta(seconds=age),
            web_payment_method="sbp" if web else None,
        )
        session.add(order)
        await session.flush()
        if payment:
            session.add(Payment(
                bot_id=seeded_bot.id, order_id=order.id, provider="mock", status="succeeded",
                raw_payload={"secret_key": "ключ-только-для-проверки"},
            ))
        if report_status is not None:
            session.add(Report(
                bot_id=seeded_bot.id, user_id=user.id, order_id=order.id, product_code=product.code,
                title="Отчёт", status=report_status, content_text="Приватное содержание отчёта.",
                pdf_file_path="test.pdf" if has_pdf else None, telegram_pdf_delivery=state,
                telegram_pdf_attempt_count=attempts, telegram_pdf_retry_at=retry,
                updated_at=now - timedelta(seconds=age),
            ))
        return order.id

    expected = {
        await build_order(status="paid", report_status=None, payment=False): "receipt_missing",
        await build_order(status="paid", report_status="generation_queued", age=120): "generation_overdue",
        await build_order(status="paid", report_status="generation_queued"): "generating",
        await build_order(status="paid", report_status="pdf_failed", has_pdf=False): "report_problem",
        await build_order(status="paid"): "order_incomplete",
        await build_order(state="sending", age=120): "telegram_uncertain",
        await build_order(state="sending"): "telegram_sending",
        await build_order(state="not_delivered", attempts=4): "telegram_failed",
        await build_order(state="pending", age=180, retry=now + timedelta(minutes=2), attempts=1): "telegram_retry",
        await build_order(state="pending", age=120): "telegram_overdue",
        await build_order(state="pending"): "telegram_waiting",
    }
    excluded = [
        await build_order(state="sent"), await build_order(state="simulated"),
        await build_order(state="unconfirmed", web=True),
        await build_order(status="refunded", state="unconfirmed"),
        await build_order(state="unconfirmed", amount=0),
    ]
    await session.commit()
    queue = await delivery_queue(session, seeded_bot.id, now=now)
    assert {row.order_id: row.stage for row in queue["orders"]} == expected
    assert all(queue["counts"][stage] == 1 for stage in expected.values())
    async with await _client(session) as client:
        assert (await client.get("/admin/delivery")).status_code == 401
        await _login(client)
        page = (await client.get("/admin/delivery")).raise_for_status()
        assert page.headers["cache-control"] == "private, no-store"
        assert all(f'href="/admin/orders/{order_id}"' in page.text for order_id in expected)
        assert all(f'href="/admin/orders/{order_id}"' not in page.text for order_id in excluded)
        assert "Оплата для" in page.text and "Адрес задан" in page.text
        assert all(value not in page.text for value in (
            "Имя тестового покупателя", "Приватное содержание отчёта", "ключ-только-для-проверки",
        ))
        delayed = next(order_id for order_id, stage in expected.items() if stage == "telegram_retry")
        filtered = (await client.get("/admin/delivery?stage=telegram_retry")).raise_for_status()
        assert f'href="/admin/orders/{delayed}"' in filtered.text
        assert all(f'href="/admin/orders/{order_id}"' not in filtered.text for order_id in expected if order_id != delayed)
        assert (await client.get("/admin/delivery?stage=undefined")).status_code == 422
        report = await session.scalar(select(Report).where(Report.order_id == delayed))
        detail = (await client.get(f"/admin/reports/{report.id}")).raise_for_status().text
        assert "PDF отсутствует в хранилище" in detail and "Следующая попытка" in detail
        assert (await client.get(f"/admin/reports/{report.id}/download")).status_code == 404


async def test_create_bot(session):
    """Русский комментарий: функция `test_create_bot` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        csrf = await _login(client)
        response = await client.post(
            "/admin/bots",
            data={
                "csrf_token": csrf,
                "name": "Partner Bot",
                "slug": "partner-bot",
                "telegram_token": "123456789:stage3",
                "telegram_username": "partner_stage3_bot",
                "status": "active",
                "default_language": "ru",
                "brand_name": "Partner Astro",
                "brand_primary_color": "#111111",
                "brand_secondary_color": "#EEEEEE",
            },
        )
    assert response.status_code in {302, 303}
    bot = (await session.execute(select(Bot).where(Bot.slug == "partner-bot"))).scalar_one()
    assert bot.id is not None
    assert bot.telegram_token_encrypted and "stage3" not in bot.telegram_token_encrypted


async def test_update_bot_masked_token(session, seeded_bot):
    """Русский комментарий: функция `test_update_bot_masked_token` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    seeded_bot.telegram_token_encrypted = ""
    await session.flush()
    async with await _client(session) as client:
        csrf = await _login(client)
        await client.post(
            f"/admin/bots/{seeded_bot.id}",
            data={
                "csrf_token": csrf,
                "name": seeded_bot.name,
                "slug": seeded_bot.slug,
                "telegram_token": "999999:secret-token",
                "telegram_username": "demo",
                "status": "active",
                "default_language": "ru",
                "brand_name": seeded_bot.brand_name,
                "brand_primary_color": seeded_bot.brand_primary_color,
                "brand_secondary_color": seeded_bot.brand_secondary_color,
            },
        )
        first_encrypted = seeded_bot.telegram_token_encrypted
        csrf = await _csrf(client, f"/admin/bots/{seeded_bot.id}/edit")
        response = await client.post(
            f"/admin/bots/{seeded_bot.id}",
            data={
                "csrf_token": csrf,
                "name": seeded_bot.name,
                "slug": seeded_bot.slug,
                "telegram_token": "",
                "telegram_username": "demo2",
                "status": "active",
                "default_language": "ru",
                "brand_name": seeded_bot.brand_name,
                "brand_primary_color": seeded_bot.brand_primary_color,
                "brand_secondary_color": seeded_bot.brand_secondary_color,
            },
        )
        detail = await client.get(f"/admin/bots/{seeded_bot.id}")
    assert response.status_code in {302, 303}
    assert seeded_bot.telegram_token_encrypted == first_encrypted
    assert "••••oken" in detail.text


async def test_create_product_for_bot(session, seeded_bot):
    """Русский комментарий: функция `test_create_product_for_bot` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        csrf = await _login(client)
        response = await client.post(
            "/admin/products",
            data={"csrf_token": csrf, "bot_id": seeded_bot.id, "code": "stage3_report", "title": "Stage 3", "description": "Bot specific", "price": "777", "currency": "RUB", "is_active": "true", "sort_order": "77"},
        )
    assert response.status_code in {302, 303}
    product = (await session.execute(select(Product).where(Product.bot_id == seeded_bot.id, Product.code == "stage3_report"))).scalar_one()
    assert product.price == Decimal("777")


async def test_update_product_price(session, seeded_bot):
    """Русский комментарий: функция `test_update_product_price` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    product = Product(bot_id=seeded_bot.id, code="price_test", title="Price", price=Decimal("10"), currency="RUB", is_active=True)
    session.add(product)
    await session.flush()
    async with await _client(session) as client:
        csrf = await _login(client)
        response = await client.post(
            f"/admin/products/{product.id}",
            data={"csrf_token": csrf, "bot_id": seeded_bot.id, "code": "price_test", "title": "Price", "description": "", "price": "123.45", "currency": "RUB", "is_active": "true", "sort_order": "12"},
        )
    assert response.status_code in {302, 303}
    assert product.price == Decimal("123.45")


async def test_create_payment_settings(session, seeded_bot):
    """Русский комментарий: функция `test_create_payment_settings` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        csrf = await _login(client)
        response = await client.post(
            "/admin/payment-settings",
            data={"csrf_token": csrf, "bot_id": seeded_bot.id, "provider": "yookassa", "is_active": "true", "shop_id": "shop-1", "secret_key": "secret-value", "return_url": "https://example.test/return", "webhook_secret": "webhook-secret"},
        )
    assert response.status_code in {302, 303}
    setting = (await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == seeded_bot.id, BotPaymentSetting.provider == "yookassa"))).scalar_one()
    assert setting.is_active is True
    assert decrypt_json(setting.settings_encrypted)["shop_id"] == "shop-1"


async def test_payment_settings_secrets_encrypted_masked(session, seeded_bot):
    """Русский комментарий: функция `test_payment_settings_secrets_encrypted_masked` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        csrf = await _login(client)
        await client.post(
            "/admin/payment-settings",
            data={"csrf_token": csrf, "bot_id": seeded_bot.id, "provider": "prodamus", "is_active": "true", "payment_page_url": "https://pay.test", "secret_key": "raw-secret", "webhook_secret": "raw-webhook"},
        )
        response = await client.get(f"/admin/payment-settings?bot_id={seeded_bot.id}")
    setting = (await session.execute(select(BotPaymentSetting).where(BotPaymentSetting.bot_id == seeded_bot.id, BotPaymentSetting.provider == "prodamus"))).scalar_one()
    assert setting.settings_encrypted and "raw-secret" not in setting.settings_encrypted
    assert "raw-secret" not in response.text
    assert "••••" in response.text


async def test_admin_rejects_yookassa_live_settings_for_test_invoice(session, seeded_bot, monkeypatch):
    """Запрещает создавать тестовый заказ с рабочим магазином, даже когда API разрешён."""
    monkeypatch.setattr(settings, "allow_live_payment_calls", True)
    setting = BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"test_mode": False, "shop_id": "shop", "secret_key": "fixture-key"}),
    )
    session.add(setting)
    await session.commit()
    async with await _client(session) as client:
        csrf = await _login(client)
        assert (await client.get(f"/admin/payment-settings/{setting.id}/test")).status_code == 403

        async def deny_outbound(*args, **kwargs):
            """Тестовый счёт с рабочим магазином не доходит до провайдера."""
            raise AssertionError("Провайдер получил запрос на тестовый счёт")

        monkeypatch.setattr("app.admin_panel.routes_products.PaymentProviderManager.create_payment_for_setting", deny_outbound)
        result = await client.post(f"/admin/payment-settings/{setting.id}/test", data={"csrf_token": csrf})
    assert result.status_code == 403
    assert "выбери тестовый магазин ЮKassa" in result.json()["detail"]
    assert (await session.scalars(select(Order))).all() == []
    assert (await session.scalars(select(Payment))).all() == []


async def test_admin_checks_yookassa_test_shop_without_creating_a_payment(session, seeded_bot, monkeypatch):
    """Проверяет реквизиты тестового магазина и показывает оператору результат API."""
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "allow_live_payment_calls", False)
    monkeypatch.setattr(settings, "yookassa_test_shop_calls", True)
    setting = BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({"test_mode": True, "shop_id": "demo", "secret_key": "fixture-key"}),
    )
    session.add(setting)
    await session.commit()
    original_client = httpx.AsyncClient
    provider_calls = []

    def gateway(request):
        """Разрешает только чтение сведений о магазине по правильным реквизитам."""
        assert request.method == "GET" and request.url.path.endswith("/me")
        assert request.headers.get("authorization") == "Basic ZGVtbzpmaXh0dXJlLWtleQ=="
        provider_calls.append(request)
        return httpx.Response(200, json={"account_id": "demo", "test": True, "status": "enabled"})

    def mock_http_client(**kwargs):
        """Подменяет клиент провайдера после создания административного клиента."""
        return original_client(transport=httpx.MockTransport(gateway), **kwargs)

    async with await _client(session) as client:
        csrf = await _login(client)
        monkeypatch.setattr("app.services.payments.yookassa_provider.httpx.AsyncClient", mock_http_client)
        response = await client.post(f"/admin/payment-settings/{setting.id}/check", data={"csrf_token": csrf})
        page = await client.get(response.headers["location"])
    assert response.status_code == 303
    assert "доступ к магазину подтверждён по API ЮKassa" in page.text
    assert len(provider_calls) == 1
    assert (await session.scalars(select(Order))).all() == []
    assert (await session.scalars(select(Payment))).all() == []


async def test_yookassa_editor_preserves_store_and_secret(session, seeded_bot, monkeypatch):
    """Переключает способ веб-кассы со страницы ЮKassa, сохраняя остальные параметры."""
    monkeypatch.setattr(settings, "web_shop_enabled", True)
    stored = BotPaymentSetting(
        bot_id=seeded_bot.id, provider="yookassa", is_active=False,
        settings_encrypted=encrypt_json({
            "shop_id": "saved-shop-123", "secret_key": "saved-yookassa-secret",
            "return_url": "https://example.test/receipt", "test_mode": True,
            "web_checkout_enabled": True, "web_payment_methods": ["sbp"],
            "legacy_option": "preserved",
        }),
    )
    session.add(stored)
    await session.commit()
    form_url = f"/admin/payment-settings?bot_id={seeded_bot.id}&provider=yookassa"
    async with await _client(session) as client:
        csrf = await _login(client)
        page = await client.get(form_url)
        assert page.status_code == 200
        assert 'value="saved-shop-123"' in page.text
        assert 'value="https://example.test/receipt"' in page.text
        assert 'name="web_sbp" value="true" checked' in page.text
        assert "Локальная имитация" in page.text
        assert "saved-yookassa-secret" not in page.text
        assert 'name="price_xtr_finance_report"' not in page.text
        saved = await client.post("/admin/payment-settings", data={
            "csrf_token": csrf, "bot_id": seeded_bot.id, "provider": "yookassa", "test_mode": "true",
            "shop_id": "saved-shop-123", "return_url": "https://example.test/receipt",
            "secret_key": "", "web_checkout_enabled": "true", "web_yoo_money": "true", "web_bank_card": "true",
        })
        assert saved.status_code == 303
        assert saved.headers["location"] == form_url + "#configure"
        updated_page = await client.get(form_url)
        assert 'name="web_yoo_money" value="true" checked' in updated_page.text
        assert 'name="web_bank_card" value="true" checked' in updated_page.text
        assert 'name="web_sbp" value="true" checked' not in updated_page.text
    updated = decrypt_json(stored.settings_encrypted)
    assert updated["secret_key"] == "saved-yookassa-secret"
    assert updated["web_payment_methods"] == ["bank_card", "yoo_money"]
    assert updated["legacy_option"] == "preserved"


async def test_stars_editor_can_remove_one_price_without_exposing_secret(session, seeded_bot, monkeypatch):
    """Проверяет редактирование цены XTR и отказ от дробной суммы."""
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    monkeypatch.setattr(settings, "telegram_api_test_environment", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt("synthetic-telegram-test-token")
    stored = BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({
            "test_mode": True, "currency": "XTR", "payload_secret": "saved-stars-secret",
            "prices_xtr": {"finance_report": 120, "relationship_report": 130},
        }),
    )
    session.add(stored)
    await session.commit()
    form_url = f"/admin/payment-settings?bot_id={seeded_bot.id}&provider=telegram_stars"
    async with await _client(session) as client:
        csrf = await _login(client)
        page = await client.get(form_url)
        assert 'name="price_xtr_finance_report"' in page.text and 'value="120"' in page.text
        assert "Цены заданы для 2 из 5 платных отчётов" in page.text
        assert "saved-stars-secret" not in page.text
        legacy = await client.post("/admin/payment-settings", data={
            "csrf_token": csrf, "bot_id": seeded_bot.id, "provider": "telegram_stars",
            "test_mode": "true", "is_active": "true", "enabled": "true", "prices_xtr": "",
        })
        assert legacy.status_code == 303
        assert decrypt_json(stored.settings_encrypted)["prices_xtr"] == {
            "finance_report": 120, "relationship_report": 130,
        }
        payload = {
            "csrf_token": csrf, "bot_id": seeded_bot.id, "provider": "telegram_stars",
            "test_mode": "true", "is_active": "true", "enabled": "true", "catalog_prices": "1",
            "price_xtr_finance_report": "121.5", "price_xtr_relationship_report": "",
        }
        failed = await client.post("/admin/payment-settings", data=payload)
        assert failed.status_code == 303
        assert decrypt_json(stored.settings_encrypted)["prices_xtr"]["finance_report"] == 120
        saved = await client.post("/admin/payment-settings", data={**payload, "price_xtr_finance_report": "121"})
        assert saved.status_code == 303
        updated_page = await client.get(form_url)
        assert "Цены заданы для 1 из 5 платных отчётов" in updated_page.text
    updated = decrypt_json(stored.settings_encrypted)
    assert updated["prices_xtr"] == {"finance_report": 121}
    assert updated["payload_secret"] == "saved-stars-secret"


async def test_create_prompt_version(session, seeded_bot):
    """Русский комментарий: функция `test_create_prompt_version` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        csrf = await _login(client)
        response = await client.post(
            "/admin/prompts",
            data={"csrf_token": csrf, "bot_id": seeded_bot.id, "code": "finance_report", "version": "v2", "system_prompt": "system", "user_prompt_template": "user {profile}", "is_active": "true"},
        )
    assert response.status_code in {302, 303}
    prompt = (await session.execute(select(Prompt).where(Prompt.bot_id == seeded_bot.id, Prompt.code == "finance_report", Prompt.version == "v2"))).scalar_one()
    assert prompt.is_active is True


async def test_activate_only_one_prompt_version(session, seeded_bot):
    """Русский комментарий: функция `test_activate_only_one_prompt_version` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    p1 = await PromptService(session).create_version(bot_id=seeded_bot.id, code="relationship_report", version="v2", system_prompt="one", user_prompt_template="one", is_active=True)
    p2 = await PromptService(session).create_version(bot_id=seeded_bot.id, code="relationship_report", version="v3", system_prompt="two", user_prompt_template="two", is_active=False)
    await PromptService(session).activate(p2.id)
    prompts = list((await session.execute(select(Prompt).where(Prompt.bot_id == seeded_bot.id, Prompt.code == "relationship_report", Prompt.is_active.is_(True)))).scalars())
    assert [p.id for p in prompts] == [p2.id]
    assert p1.is_active is False


async def test_bot_specific_prompt_overrides_global_prompt(session, seeded_bot):
    """Русский комментарий: функция `test_bot_specific_prompt_overrides_global_prompt` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    await PromptService(session).create_version(bot_id=seeded_bot.id, code="child_report", version="bot-v2", system_prompt="bot-specific", user_prompt_template="bot", is_active=True)
    active = await PromptService(session).resolve_active(code="child_report", bot_id=seeded_bot.id)
    assert active.bot_id == seeded_bot.id
    assert active.system_prompt == "bot-specific"


async def test_update_report_settings(session, seeded_bot):
    """Русский комментарий: функция `test_update_report_settings` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        csrf = await _login(client)
        response = await client.post(
            "/admin/report-settings",
            data={"csrf_token": csrf, "bot_id": seeded_bot.id, "pdf_theme": "premium", "primary_color": "#000000", "secondary_color": "#FFFFFF", "footer_text": "footer", "disclaimer_text": "disclaimer", "cover_title": "cover", "cover_subtitle": "subtitle", "contact_text": "contact", "support_url": "https://support.test"},
        )
    setting = (await session.execute(select(BotReportSetting).where(BotReportSetting.bot_id == seeded_bot.id))).scalar_one()
    assert response.status_code in {302, 303}
    assert setting.cover_title == "cover"
    assert setting.support_url == "https://support.test"


async def test_preview_report_html_works(session, seeded_bot):
    """Русский комментарий: функция `test_preview_report_html_works` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        await _login(client)
        response = await client.get(f"/admin/reports/preview-html?bot_id={seeded_bot.id}")
    assert response.status_code == 200
    assert "Preview" in response.text or "персональный" in response.text


async def test_preview_report_pdf_works_or_fallback(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_preview_report_pdf_works_or_fallback` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    async with await _client(session) as client:
        await _login(client)
        response = await client.get(f"/admin/reports/preview-pdf?bot_id={seeded_bot.id}")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.content.startswith(b"%PDF")


async def test_admin_mock_pay_idempotent(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_admin_mock_pay_idempotent` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    user, profile, order, payment = await _paid_order_fixture(session, seeded_bot)
    async with await _client(session) as client:
        csrf = await _login(client)
        first = await client.post(f"/admin/payments/{payment.id}/mock-paid", data={"csrf_token": csrf})
        second = await client.post(f"/admin/payments/{payment.id}/mock-paid", data={"csrf_token": csrf})
    report_count = (await session.execute(select(func.count()).select_from(Report).where(Report.order_id == order.id))).scalar()
    assert first.status_code in {302, 303}
    assert second.status_code in {302, 303}
    assert payment.status == "succeeded"
    assert report_count == 1


async def test_admin_logs_created(session, seeded_bot):
    """Русский комментарий: функция `test_admin_logs_created` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    async with await _client(session) as client:
        csrf = await _login(client)
        await client.post(
            "/admin/products",
            data={"csrf_token": csrf, "bot_id": seeded_bot.id, "code": "log_report", "title": "Log", "description": "", "price": "10", "currency": "RUB", "is_active": "true", "sort_order": "90"},
        )
        response = await client.get("/admin/logs")
    log_count = (await session.execute(select(func.count()).select_from(AdminLog))).scalar()
    assert log_count >= 2
    assert response.status_code == 200
    assert "create_update_product" in response.text


async def test_user_order_payment_report_pages_open_with_data(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: функция `test_user_order_payment_report_pages_open_with_data` в `tests/test_stage3_admin.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    user, profile, order, payment = await _paid_order_fixture(session, seeded_bot)
    async with await _client(session) as client:
        csrf = await _login(client)
        await client.post(f"/admin/payments/{payment.id}/mock-paid", data={"csrf_token": csrf})
        paths = ["/admin/users", f"/admin/users/{user.id}", "/admin/orders", f"/admin/orders/{order.id}", "/admin/payments", f"/admin/payments/{payment.id}", "/admin/reports"]
        responses = [await client.get(path) for path in paths]
    assert all(response.status_code == 200 for response in responses)
    report = (await session.execute(select(Report).where(Report.order_id == order.id))).scalar_one()
    async with await _client(session) as client:
        await _login(client)
        response = await client.get(f"/admin/reports/{report.id}")
    assert response.status_code == 200
