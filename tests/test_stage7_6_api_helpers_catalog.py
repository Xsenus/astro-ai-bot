"""Русский комментарий: тесты Stage 7.6 расширяют покрытие API, helper-слоёв и локальной базы ответов.

Файл специально проверяет не новые продуктовые функции, а уже существующие ветки:
REST API под admin-auth, mock payment pages, безопасные файловые helper-ы, клавиатуры,
middleware и расширенную локальную базу ответов. Это помогает приблизить проект к
требованию «каждый важный путь должен быть покрыт тестами» без подключения live API.
"""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException, UploadFile

from app.admin_panel import routes as admin_routes
from app.api.routes import webhooks
from app.bot.handlers import build_root_router, setup_handlers, setup_routers
from app.bot.handlers.common import ensure_telegram_user, get_bot, product_menu_intro
from app.bot.keyboards.main import BTN_MY_REPORTS, BTN_PRODUCTS, BTN_SUPPORT, main_menu_keyboard
from app.bot.keyboards.products import payment_keyboard, products_keyboard, report_resend_keyboard
from app.bot.middlewares.bot_context import BotContextMiddleware
from app.bot.middlewares.database import DatabaseSessionMiddleware
from app.bot.middlewares.logging import UpdateLoggingMiddleware
from app.database import get_session
from app.main import create_app
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot
from app.models.product import Product
from app.models.report import Report
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.services.admin.secrets import decrypt_json, encrypt_json, mask_encrypted_json, mask_encrypted_secret, mask_mapping, mask_secret
from app.services.content.local_intent import LocalIntentRouter
from app.services.content.response_catalog import ResponseCatalog
from app.services.payments.manager import PaymentProviderManager


async def _client(session):
    """Русский комментарий: создаёт ASGI-клиент с той же SQLite-сессией, что и тест."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: подменяет dependency БД, чтобы HTTP-route работал в транзакционной fixture."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        auth=("admin", "password"),
        follow_redirects=False,
    )


async def _order_with_payment(session, seeded_bot, *, code: str = "finance_report"):
    """Русский комментарий: готовит связку user/profile/product/order/payment для API и mock payment тестов."""
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=seeded_bot.id,
        telegram_id=910_001,
        username="stage76",
        first_name="Stage76",
    )
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Stage76",
        birth_date=date(1992, 8, 14),
        birth_time=time(8, 45),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    product = await ProductRepository(session).get_by_code(code=code, bot_id=seeded_bot.id)
    order = await OrderRepository(session).create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="awaiting_payment",
    )
    payment = await PaymentProviderManager(session).create_payment(
        bot_id=seeded_bot.id,
        order_id=order.id,
        amount=Decimal(product.price),
        currency=product.currency,
        description="stage7.6 payment",
    )
    await session.commit()
    return SimpleNamespace(user=user, profile=profile, product=product, order=order, payment=payment)


async def test_stage76_admin_rest_api_happy_paths(session, seeded_bot):
    """Русский комментарий: покрывает основные admin REST endpoints без live-интеграций."""
    async with await _client(session) as client:
        assert (await client.get("/api/admin-api/me")).json()["username"] == "admin"
        bots = await client.get("/api/bots")
        assert bots.status_code == 200
        assert any(item["id"] == seeded_bot.id for item in bots.json())

        create_bot = await client.post(
            "/api/bots",
            json={
                "name": "API Bot",
                "slug": "api-bot",
                "telegram_token": "123:token",
                "telegram_username": "api_bot",
                "status": "inactive",
                "default_language": "ru",
                "brand_name": "API ASTRO",
                "brand_primary_color": "#111111",
                "brand_secondary_color": "#eeeeee",
            },
        )
        assert create_bot.status_code == 201, create_bot.text
        bot_id = create_bot.json()["id"]
        duplicate = await client.post(
            "/api/bots",
            json={
                "name": "API Bot Duplicate",
                "slug": "api-bot",
                "status": "inactive",
                "default_language": "ru",
                "brand_name": "API ASTRO",
            },
        )
        assert duplicate.status_code == 409
        assert (await client.get(f"/api/bots/{bot_id}")).status_code == 200
        patch = await client.patch(f"/api/bots/{bot_id}", json={"brand_name": "API ASTRO 2", "telegram_token": "456:token"})
        assert patch.status_code == 200
        assert patch.json()["brand_name"] == "API ASTRO 2"

        assert (await client.get("/api/users", params={"bot_id": seeded_bot.id})).status_code == 200
        assert (await client.get("/api/products", params={"bot_id": seeded_bot.id})).status_code == 200
        create_product = await client.post(
            "/api/products",
            json={
                "bot_id": seeded_bot.id,
                "code": "api_extra_report",
                "title": "API extra",
                "description": "API extra product",
                "price": "321.00",
                "currency": "RUB",
                "is_active": True,
                "sort_order": 777,
            },
        )
        assert create_product.status_code == 201, create_product.text
        assert create_product.json()["code"] == "api_extra_report"


async def test_stage76_order_payment_report_api_paths(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: покрывает создание заказа, оплату, отчёт и protected API branches."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    fixture = await _order_with_payment(session, seeded_bot)

    async with await _client(session) as client:
        orders = await client.get("/api/orders", params={"bot_id": seeded_bot.id})
        assert orders.status_code == 200
        assert any(item["id"] == fixture.order.id for item in orders.json())

        created_order = await client.post(
            "/api/orders",
            json={
                "bot_id": seeded_bot.id,
                "user_id": fixture.user.id,
                "birth_profile_id": fixture.profile.id,
                "product_id": fixture.product.id,
            },
        )
        assert created_order.status_code == 201, created_order.text
        created_order_id = created_order.json()["id"]

        created_payment = await client.post(f"/api/payments/for-order/{created_order_id}")
        assert created_payment.status_code == 201, created_payment.text
        payment_list = await client.get("/api/payments", params={"bot_id": seeded_bot.id, "provider": "mock"})
        assert payment_list.status_code == 200
        assert len(payment_list.json()) >= 1

        mock_success = await client.post(f"/api/payments/{fixture.payment.id}/mock-succeed")
        assert mock_success.status_code == 200, mock_success.text
        report_id = mock_success.json()["report_id"]
        assert mock_success.json()["already_succeeded"] is False
        repeated = await client.post(f"/api/payments/{fixture.payment.id}/mock-succeed")
        assert repeated.status_code == 200, repeated.text
        assert repeated.json()["already_succeeded"] is True
        assert repeated.json()["report_id"] == report_id

        reports = await client.get("/api/reports", params={"bot_id": seeded_bot.id})
        assert reports.status_code == 200
        assert any(item["id"] == report_id for item in reports.json())
        report = await client.get(f"/api/reports/{report_id}")
        assert report.status_code == 200
        rendered = await client.post(f"/api/reports/{report_id}/render-pdf")
        assert rendered.status_code == 200, rendered.text
        resent = await client.post(f"/api/reports/{report_id}/resend")
        assert resent.status_code == 200
        generated = await client.post(f"/api/reports/for-order/{fixture.order.id}/generate")
        assert generated.status_code == 200

        missing_order = await client.post("/api/payments/for-order/999999")
        assert missing_order.status_code == 404
        bad_product = await client.post(
            "/api/orders",
            json={"bot_id": seeded_bot.id, "user_id": fixture.user.id, "birth_profile_id": fixture.profile.id, "product_id": 999999},
        )
        assert bad_product.status_code == 404


async def test_stage76_order_api_rejects_cross_tenant_entities(session, seeded_bot):
    """Русский комментарий: проверяет fail-closed tenant validation при создании заказа через API."""
    other_bot = Bot(name="Other", slug="other", status="active", default_language="ru", brand_name="Other")
    session.add(other_bot)
    await session.flush()
    user = User(bot_id=other_bot.id, telegram_id=920_001)
    session.add(user)
    await session.flush()
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    profile = BirthProfile(bot_id=other_bot.id, user_id=user.id, name="Other", birth_date=date(1990, 1, 1), birth_city="СПб")
    session.add(profile)
    await session.commit()

    async with await _client(session) as client:
        wrong_user = await client.post(
            "/api/orders",
            json={"bot_id": seeded_bot.id, "user_id": user.id, "birth_profile_id": profile.id, "product_id": product.id},
        )
        assert wrong_user.status_code == 400

        local_product = Product(bot_id=other_bot.id, code="foreign_report", title="Foreign", price=Decimal("10"), currency="RUB", is_active=True)
        session.add(local_product)
        await session.commit()
        wrong_product = await client.post(
            "/api/orders",
            json={"bot_id": seeded_bot.id, "user_id": user.id, "product_id": local_product.id},
        )
        assert wrong_product.status_code == 400


async def test_stage76_mock_payment_pages_and_health(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: покрывает mock payment HTML, POST-idempotency, GET redirect и health endpoints."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    fixture = await _order_with_payment(session, seeded_bot)
    async with await _client(session) as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/api/health")).status_code == 200
        assert (await client.get("/health/db")).status_code == 200
        page = await client.get(f"/mock-payments/{fixture.payment.id}")
        assert page.status_code == 200
        assert "Тестовая оплата" in page.text
        redirect = await client.get(f"/mock-payments/{fixture.payment.id}/pay")
        assert redirect.status_code == 303
        paid = await client.post(f"/mock-payments/{fixture.payment.id}/pay")
        assert paid.status_code == 200, paid.text
        repeated = await client.post(f"/mock-payments/{fixture.payment.id}/pay")
        assert repeated.status_code == 200
        assert "идемпотентно" in repeated.text
        missing = await client.get("/mock-payments/999999")
        assert missing.status_code == 404


async def test_stage76_webhook_helpers_cover_payload_and_inference():
    """Русский комментарий: покрывает разбор payload webhook без реальных провайдеров."""
    assert webhooks._int_or_none("123") == 123
    assert webhooks._int_or_none("") is None
    assert webhooks._int_or_none("not-int") is None
    assert webhooks._infer_bot_id("yookassa", {"object": {"metadata": {"bot_id": "7"}}}) == 7
    assert webhooks._infer_bot_id("prodamus", {"metadata_bot_id": "8"}) == 8
    assert webhooks._infer_bot_id("unknown", {"bot_id": "9"}) == 9
    assert webhooks._infer_bot_id("telegram_stars", {"successful_payment": {"invoice_payload": "bad"}}) is None

    class FakeRequest:
        """Русский комментарий: минимальный Request double для проверки content-type веток."""

        def __init__(self, content_type: str, payload):
            """Русский комментарий: сохраняет content-type и payload для приватного helper-а."""
            self.headers = {"content-type": content_type}
            self._payload = payload

        async def json(self):
            """Русский комментарий: возвращает JSON payload как это делает Starlette Request."""
            return self._payload

        async def form(self):
            """Русский комментарий: имитирует форму с методом multi_items."""
            return SimpleNamespace(multi_items=lambda: list(self._payload.items()))

        async def body(self):
            """Русский комментарий: возвращает raw body для ветки без content-type."""
            return self._payload

    assert await webhooks._request_payload(FakeRequest("application/json", [1, 2])) == {"payload": [1, 2]}
    assert await webhooks._request_payload(FakeRequest("application/x-www-form-urlencoded", {"a": "b"})) == {"a": "b"}
    assert await webhooks._request_payload(FakeRequest("text/plain", b'{"x": 1}')) == {"x": 1}
    assert await webhooks._request_payload(FakeRequest("text/plain", b"raw text")) == {"raw_body": "raw text"}


async def test_stage76_admin_route_helpers_and_safe_files(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: покрывает helper-ветки admin panel для файлов, provider payload и masked secrets."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path / "reports")
    monkeypatch.setattr(settings, "logos_storage_path", tmp_path / "logos")
    settings.reports_storage_path.mkdir(parents=True, exist_ok=True)

    assert admin_routes.checkbox(True) is True
    assert admin_routes.checkbox("yes") is True
    assert admin_routes.checkbox("off") is False
    assert admin_routes.payment_settings_payload("mock", {"success_mode": "auto"})["success_mode"] == "auto"
    assert admin_routes.payment_settings_payload("yookassa", {"shop_id": "shop", "secret_key": "sec", "test_mode": "on"})["shop_id"] == "shop"
    assert admin_routes.payment_settings_payload("prodamus", {"payment_page_url": "https://demo.test", "secret_key": "sec"})["payment_page_url"] == "https://demo.test"
    assert admin_routes.payment_settings_payload("telegram_stars", {"payload_secret": "payload"})["currency"] == "XTR"
    assert admin_routes.payment_settings_payload("unknown", {}) == {}
    assert admin_routes.webhook_url("telegram_stars", seeded_bot.id).endswith(f"/telegram/webhook/{seeded_bot.id}")

    with pytest.raises(HTTPException):
        await admin_routes.get_bot_or_404(session, 999999)
    bots, by_id = await admin_routes.bot_map(session)
    assert seeded_bot.id in by_id and bots
    assert await admin_routes.list_recent(session, Bot, limit=1)

    report_path = settings.reports_storage_path / "safe.pdf"
    report_path.write_bytes(b"%PDF-1.4\n%%EOF")
    report = Report(bot_id=seeded_bot.id, user_id=1, order_id=1, product_code="finance_report", title="Safe", status="ready", pdf_file_path=str(report_path))
    report.id = 77
    assert admin_routes._safe_report_file_response(report).media_type == "application/pdf"
    html_path = report_path.with_suffix(".html")
    html_path.write_text("<html></html>", encoding="utf-8")
    assert admin_routes._safe_report_file_response(report, html=True).media_type == "text/html"
    with pytest.raises(HTTPException):
        admin_routes._safe_report_file_response(Report(pdf_file_path=None))
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"bad")
    with pytest.raises(HTTPException):
        admin_routes._safe_report_file_response(Report(pdf_file_path=str(outside)))

    png_upload = UploadFile(filename="logo.txt", file=BytesIO(b"\x89PNG\r\n\x1a\n123"))
    saved_logo = await admin_routes.save_logo_file(seeded_bot.id, png_upload)
    assert saved_logo and saved_logo.endswith(".png")
    webp_upload = UploadFile(filename="logo.webp", file=BytesIO(b"RIFFxxxxWEBPdata"))
    assert (await admin_routes.save_logo_file(seeded_bot.id, webp_upload)).endswith(".webp")
    with pytest.raises(HTTPException):
        await admin_routes.save_logo_file(seeded_bot.id, UploadFile(filename="logo.svg", file=BytesIO(b"<svg/>")))
    with pytest.raises(HTTPException):
        await admin_routes.save_logo_file(seeded_bot.id, UploadFile(filename="big.png", file=BytesIO(b"\x89PNG\r\n\x1a\n" + b"x" * (2 * 1024 * 1024 + 1))))

    encrypted = encrypt_json({"secret_key": "abcdef", "public": "value"})
    assert decrypt_json(encrypted)["secret_key"] == "abcdef"
    assert mask_secret("abcdef") == "••••cdef"
    assert mask_encrypted_secret(encrypted) != "—"
    assert mask_mapping({"api_key": "abcdef", "public": "value"})["api_key"].startswith("••••")
    assert mask_encrypted_json(encrypted)["secret_key"].startswith("••••")


async def test_stage76_keyboards_and_router_builders(monkeypatch):
    """Русский комментарий: покрывает Telegram keyboard builders и сборку router-ов без live Telegram."""
    products = [SimpleNamespace(id=1, title="Финансы", price=Decimal("990.00"), currency="RUB")]
    keyboard = products_keyboard(products)
    assert keyboard.inline_keyboard[0][0].callback_data == "product:1"
    assert "990" in keyboard.inline_keyboard[0][0].text
    products[0].price = Decimal("742.50")
    assert products_keyboard(products).inline_keyboard[0][0].text.endswith("742,50 RUB")

    payment = SimpleNamespace(id=5, payment_url="http://pay.test", provider="mock")
    pay_keyboard = payment_keyboard(payment)
    assert len(pay_keyboard.inline_keyboard) == 2
    for local_url in ("http://127.0.0.1:8016/pay", "http://localhost/pay", "http://[::1]/pay"):
        payment.payment_url = local_url
        only_button, = payment_keyboard(payment).inline_keyboard
        assert len(only_button) == 1 and only_button[0].callback_data == "mock_paid:5"
    no_url_keyboard = payment_keyboard(SimpleNamespace(id=6, payment_url=None, provider="yookassa"))
    assert no_url_keyboard.inline_keyboard == []

    reports = [
        Report(id=1, bot_id=3, status="ready", product_code="finance_report", pdf_file_path="report.pdf", title="PDF"),
        Report(id=2, bot_id=3, status="failed", product_code="finance_report", pdf_file_path="bad.pdf", title="Bad"),
        Report(id=4, bot_id=3, status="ready", product_code="solar_year_report", pdf_file_path="solar.pdf",
               title="Соляр", chart_data={"solar_reviews": {"quarters": []}, "solar_months": {"periods": [{}] * 12}}),
    ]
    monkeypatch.setattr("app.services.reports.practice_links.settings.miniapp_public_url", "")
    resend = report_resend_keyboard(reports)
    assert [[button.callback_data for button in row] for row in resend.inline_keyboard] == [
        ["resend_report:1", "rplan:1"], ["resend_report:4", "rplan:4", "rsolar:4"],
    ]
    monkeypatch.setattr("app.services.reports.practice_links.settings.miniapp_public_url", "https://miniapp.example")
    finance, solar = report_resend_keyboard(reports).inline_keyboard
    assert [button.text for button in finance] == ["PDF #1", "План #1"]
    assert finance[1].callback_data == "rplan:1" and finance[1].web_app is None
    assert solar[2].callback_data == "rsolar:4" and solar[2].web_app is None
    menu = main_menu_keyboard()
    flat_texts = [button.text for row in menu.keyboard for button in row]
    assert {BTN_PRODUCTS, BTN_MY_REPORTS, BTN_SUPPORT}.issubset(flat_texts)

    root = build_root_router()
    assert len(root.sub_routers) >= 6
    assert setup_routers().sub_routers
    assert setup_handlers().sub_routers


async def test_stage76_middlewares_commit_rollback_and_context(session, seeded_bot):
    """Русский комментарий: покрывает middleware ветки с существующей сессией, factory, commit и rollback."""
    calls: list[dict] = []

    async def handler(event, data):
        """Русский комментарий: сохраняет data и возвращает успешный результат middleware."""
        calls.append(dict(data))
        return "ok"

    data = {"session": session}
    assert await BotContextMiddleware(seeded_bot.id)(handler, object(), data) == "ok"
    assert calls[-1]["bot_id"] == seeded_bot.id
    assert calls[-1]["current_bot"].id == seeded_bot.id

    data_no_factory: dict = {}
    assert await BotContextMiddleware(seeded_bot.id)(handler, object(), data_no_factory) == "ok"
    assert data_no_factory["bot_id"] == seeded_bot.id
    assert data_no_factory["current_bot"] is None

    class FakeSession:
        """Русский комментарий: fake async session для проверки commit/rollback без настоящей БД."""

        def __init__(self):
            """Русский комментарий: хранит признаки вызванных transaction methods."""
            self.committed = False
            self.rolled_back = False

        async def __aenter__(self):
            """Русский комментарий: возвращает self как async context manager."""
            return self

        async def __aexit__(self, exc_type, exc, tb):
            """Русский комментарий: завершает async context manager."""
            return False

        async def commit(self):
            """Русский комментарий: фиксирует успешный commit."""
            self.committed = True

        async def rollback(self):
            """Русский комментарий: фиксирует rollback при ошибке."""
            self.rolled_back = True

    fake_sessions: list[FakeSession] = []

    def factory():
        """Русский комментарий: создаёт новую fake session для каждого middleware-вызова."""
        item = FakeSession()
        fake_sessions.append(item)
        return item

    db_middleware = DatabaseSessionMiddleware(factory)  # type: ignore[arg-type]
    assert await db_middleware(handler, object(), {}) == "ok"
    assert fake_sessions[-1].committed is True

    async def failing_handler(event, data):
        """Русский комментарий: имитирует ошибку handler-а для rollback ветки."""
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await db_middleware(failing_handler, object(), {})
    assert fake_sessions[-1].rolled_back is True

    logging_middleware = UpdateLoggingMiddleware()
    assert await logging_middleware(handler, object(), {"bot_id": seeded_bot.id}) == "ok"
    with pytest.raises(RuntimeError):
        await logging_middleware(failing_handler, object(), {"bot_id": seeded_bot.id})


async def test_stage76_common_handlers_and_catalog_expansion(session, seeded_bot):
    """Русский комментарий: проверяет common helpers и расширенную локальную базу ответов/intent rules."""
    assert (await get_bot(session, seeded_bot.id)).id == seeded_bot.id
    with pytest.raises(RuntimeError):
        await get_bot(session, 999999)
    with pytest.raises(RuntimeError):
        await ensure_telegram_user(session, seeded_bot.id, None)
    user = await ensure_telegram_user(session, seeded_bot.id, SimpleNamespace(id=930_001, username="tg", first_name="T", last_name="G"))
    assert user.telegram_id == 930_001
    assert "персональный" in product_menu_intro()

    catalog = ResponseCatalog.load(Path("docs/response_catalog.json"))
    assert len(catalog.messages) >= 600
    assert len(catalog.intents) >= 520
    router = LocalIntentRouter()
    assert router.classify("что значит Марс в 7 доме?").intent != "unknown"
    assert router.classify("как проверить логи docker compose?").intent != "unknown"
    assert router.classify("хочу понять совместимость с Козерогом").intent != "unknown"
