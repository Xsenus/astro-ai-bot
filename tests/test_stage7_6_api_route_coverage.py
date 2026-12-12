"""Русский комментарий: дополнительные тесты Stage 7.6 для admin/API маршрутов.

Эти тесты закрывают основные CRUD/admin маршруты через ASGI-клиент с Basic Auth
и общей SQLite-сессией. Цель — повысить регрессионное покрытие без live Telegram,
OpenAI или платёжных провайдеров.
"""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal

import httpx

from app.database import get_session
from app.main import create_app
from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.product import Product
from app.models.report import Report
from app.services.payments.manager import PaymentProviderManager
from app.models.user import User


async def _client(session):
    """Русский комментарий: создать ASGI-клиент с подменённой тестовой БД."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: отдать ту же SQLite-сессию всем route handlers."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        auth=("admin", "password"),
        follow_redirects=False,
    )


async def _domain_rows(session, seeded_bot):
    """Русский комментарий: подготовить пользователя, профиль, заказ, оплату и отчёт."""
    user = User(bot_id=seeded_bot.id, telegram_id=777001, username="api_user", first_name="API", last_name="Tester")
    session.add(user)
    await session.flush()
    profile = BirthProfile(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="API Tester",
        birth_date=date(1990, 5, 17),
        birth_time=time(10, 30),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    session.add(profile)
    product = Product(bot_id=seeded_bot.id, code="api_extra", title="API Extra", price=Decimal("123"), currency="RUB", is_active=True)
    session.add(product)
    await session.flush()
    order = Order(
        bot_id=seeded_bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=product.price,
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
        description="api coverage payment",
    )
    report = Report(
        bot_id=seeded_bot.id,
        order_id=order.id,
        user_id=user.id,
        product_code=product.code,
        status="ready",
        title="API report",
        content_text="Раздел\nТестовый отчёт с дисклеймером: не заменяет специалиста.",
        quality_status="passed",
        quality_score=90,
    )
    session.add(report)
    await session.flush()
    return user, profile, product, order, payment, report


async def test_admin_api_me_requires_auth(session):
    """Русский комментарий: admin API должен требовать Basic/session auth."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: техническая подмена БД для ASGI-приложения."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        denied = await client.get("/api/admin-api/me")
        allowed = await client.get("/api/admin-api/me", auth=("admin", "password"))
    assert denied.status_code == 401
    assert allowed.status_code == 200
    assert allowed.json()["role"] == "super_admin"


async def test_core_admin_api_routes_crud_and_filters(session, seeded_bot):
    """Русский комментарий: проверить основные API routes для bots/users/products/orders/payments/reports."""
    user, profile, product, order, payment, report = await _domain_rows(session, seeded_bot)
    async with await _client(session) as client:
        assert (await client.get("/api/bots")).status_code == 200
        assert (await client.get(f"/api/bots/{seeded_bot.id}")).json()["slug"] == seeded_bot.slug
        assert (await client.get("/api/bots/999999")).status_code == 404

        created_bot = await client.post(
            "/api/bots",
            json={
                "name": "API Bot",
                "slug": "api-bot",
                "telegram_token": "123456:token",
                "telegram_username": "api_bot",
                "status": "active",
                "default_language": "ru",
                "brand_name": "API Brand",
            },
        )
        assert created_bot.status_code == 201, created_bot.text
        duplicate = await client.post(
            "/api/bots",
            json={"name": "API Bot", "slug": "api-bot", "status": "active", "default_language": "ru", "brand_name": "API Brand"},
        )
        assert duplicate.status_code == 409
        patched = await client.patch(f"/api/bots/{seeded_bot.id}", json={"brand_name": "Updated API Brand"})
        assert patched.status_code == 200
        assert patched.json()["brand_name"] == "Updated API Brand"

        users = await client.get(f"/api/users?bot_id={seeded_bot.id}")
        assert users.status_code == 200
        assert any(item["id"] == user.id for item in users.json())

        products = await client.get(f"/api/products?bot_id={seeded_bot.id}")
        assert products.status_code == 200
        assert any(item["id"] == product.id for item in products.json())
        new_product = await client.post(
            "/api/products",
            json={"bot_id": seeded_bot.id, "code": "api_created", "title": "API Created", "description": "test", "price": "456", "currency": "RUB", "is_active": True, "sort_order": 5},
        )
        assert new_product.status_code == 201

        orders = await client.get(f"/api/orders?bot_id={seeded_bot.id}&order_status=awaiting_payment")
        assert orders.status_code == 200
        assert any(item["id"] == order.id for item in orders.json())
        missing_product = await client.post(
            "/api/orders",
            json={"bot_id": seeded_bot.id, "user_id": user.id, "birth_profile_id": profile.id, "product_id": 999999, "currency": "RUB"},
        )
        assert missing_product.status_code == 404
        created_order = await client.post(
            "/api/orders",
            json={"bot_id": seeded_bot.id, "user_id": user.id, "birth_profile_id": profile.id, "product_id": product.id, "currency": "RUB"},
        )
        assert created_order.status_code == 201

        payments = await client.get(f"/api/payments?bot_id={seeded_bot.id}&provider=mock")
        assert payments.status_code == 200
        assert any(item["id"] == payment.id for item in payments.json())
        created_payment = await client.post(f"/api/payments/for-order/{created_order.json()['id']}")
        assert created_payment.status_code == 201
        assert (await client.post("/api/payments/for-order/999999")).status_code == 404

        reports = await client.get(f"/api/reports?bot_id={seeded_bot.id}")
        assert reports.status_code == 200
        assert any(item["id"] == report.id for item in reports.json())
        assert (await client.get(f"/api/reports/{report.id}")).status_code == 200
        assert (await client.get("/api/reports/999999")).status_code == 404
        resend = await client.post(f"/api/reports/{report.id}/resend")
        assert resend.status_code == 200
        assert resend.json()["report_id"] == report.id
