"""Русский комментарий: тесты Stage 7.6 для dev/mock маршрутов server validation.

Проверяем тот же путь, который используют smoke-скрипты: создать demo order,
открыть mock payment page, оплатить POST-запросом, убедиться в идемпотентности
и проверить статусы без live Telegram/payments/OpenAI.
"""

from __future__ import annotations

import httpx
from sqlalchemy import select

from app.database import get_session
from app.main import create_app
from app.models.admin_log import AdminLog


async def _client(session):
    """Русский комментарий: создать ASGI-клиент с единой тестовой SQLite-сессией."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: подменить dependency FastAPI на тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver", follow_redirects=False)


async def test_dev_create_order_and_mock_payment_e2e(session):
    """Русский комментарий: dev/mock payment E2E должен проходить идемпотентно."""
    async with await _client(session) as client:
        created = await client.post("/dev/create-demo-order")
        assert created.status_code == 200, created.text
        payload = created.json()
        payment_id = payload["payment_id"]
        order_id = payload["order_id"]

        page = await client.get(f"/mock-payments/{payment_id}")
        assert page.status_code == 200
        assert "Тестовая оплата ASTRO AI" in page.text

        redirect = await client.get(f"/mock-payments/{payment_id}/pay")
        assert redirect.status_code == 303
        assert redirect.headers["location"].endswith(f"/mock-payments/{payment_id}")

        paid = await client.post(f"/mock-payments/{payment_id}/pay")
        assert paid.status_code == 200, paid.text
        assert "Оплата получена" in paid.text

        repeated = await client.post(f"/mock-payments/{payment_id}/pay")
        assert repeated.status_code == 200
        assert "идемпотентно" in repeated.text

        order_status = await client.get(f"/dev/orders/{order_id}/status")
        assert order_status.status_code == 200
        status = order_status.json()
        assert status["order_status"] == "completed"
        assert status["payment_status"] == "succeeded"
        assert status["report_count"] == 1
        assert status["pdf_file_exists"] is True
        assert paid.text.count(f'/admin/reports/{status["report_id"]}/download') == 1

        deliveries = await session.scalars(
            select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated")
        )
        documents = [log for log in deliveries if log.payload["type"] == "document"]
        assert len(documents) == 1
        assert documents[0].payload["ok"] is True

        payment_status = await client.get(f"/dev/mock-payment-status/{payment_id}")
        assert payment_status.status_code == 200
        assert payment_status.json()["report_count"] == 1


async def test_dev_and_mock_routes_return_404_for_missing_entities(session):
    """Русский комментарий: отсутствующие dev/mock сущности должны давать понятные 404."""
    async with await _client(session) as client:
        assert (await client.get("/dev/orders/999999/status")).status_code == 404
        assert (await client.get("/dev/mock-payment-status/999999")).status_code == 404
        assert (await client.get("/mock-payments/999999")).status_code == 404
        assert (await client.post("/mock-payments/999999/pay")).status_code == 404
