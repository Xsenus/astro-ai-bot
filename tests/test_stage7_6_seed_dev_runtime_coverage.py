"""Русский комментарий: тесты Stage 7.6 для seed/dev runtime путей.

Эти проверки специально закрывают те ветки, которые раньше запускались shell-smoke
скриптами, но не попадали в coverage: seed идемпотентность, dev endpoints и
mock-payment E2E через ASGI без live Telegram/OpenAI/payment API.
"""

from __future__ import annotations

import time
from sqlalchemy import func, select
import httpx

from app.database import get_session
from app.main import create_app
from app.models.bot import Bot, BotPaymentSetting, BotReportSetting
from app.models.product import Product
from app.models.prompt import Prompt
from app.seed import seed_session


async def _client(session):
    """Русский комментарий: возвращает ASGI-клиент с подменённой SQLite-сессией."""
    app = create_app()

    async def override_get_session():
        """Русский комментарий: dependency override не создаёт внешних подключений к БД."""
        yield session

    app.dependency_overrides[get_session] = override_get_session
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


async def test_seed_session_is_idempotent_and_updates_existing_rows(session):
    """Русский комментарий: seed можно запускать повторно без дублей и без live API."""
    first = await seed_session(session)
    await session.commit()
    first_id = first.id
    second = await seed_session(session)
    await session.commit()

    assert second.id == first_id
    assert await session.scalar(select(func.count()).select_from(Bot).where(Bot.slug == "demo-astro")) == 1
    assert await session.scalar(select(func.count()).select_from(Product)) == 6
    assert await session.scalar(select(func.count()).select_from(Prompt)) == 6
    assert await session.scalar(select(func.count()).select_from(BotPaymentSetting)) == 1
    assert await session.scalar(select(func.count()).select_from(BotReportSetting)) == 1


async def test_dev_endpoints_create_status_pay_and_simulate_telegram(session, tmp_path, monkeypatch):
    """Русский комментарий: проверяет dev smoke цепочку внутри pytest/coverage."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    async with await _client(session) as client:
        created = await client.post("/dev/create-demo-order")
        assert created.status_code == 200, created.text
        payload = created.json()
        assert payload["payment_status"] == "pending"

        status_before = await client.get(f"/dev/orders/{payload['order_id']}/status")
        assert status_before.status_code == 200
        assert status_before.json()["report_count"] == 0

        payment_status_before = await client.get(f"/dev/mock-payment-status/{payload['payment_id']}")
        assert payment_status_before.status_code == 200
        assert payment_status_before.json()["payment_status"] == "pending"

        paid = await client.post(f"/mock-payments/{payload['payment_id']}/pay")
        assert paid.status_code == 200, paid.text
        payment_status_after = await client.get(f"/dev/mock-payment-status/{payload['payment_id']}")
        assert payment_status_after.status_code == 200
        assert payment_status_after.json()["payment_status"] == "succeeded"
        assert payment_status_after.json()["report_count"] == 1

        update = {
            "update_id": int(time.time()),
            "message": {
                "message_id": 1,
                "date": int(time.time()),
                "chat": {"id": 940001, "type": "private", "first_name": "Dev"},
                "from": {"id": 940001, "is_bot": False, "first_name": "Dev", "last_name": "Runtime", "username": "dev_runtime"},
                "text": "/start",
                "entities": [{"type": "bot_command", "offset": 0, "length": 6}],
            },
        }
        telegram = await client.post(f"/dev/telegram/update/{payload['bot_id']}", json=update)
        assert telegram.status_code == 200, telegram.text
        assert telegram.json()["simulated"] is True
        assert telegram.json()["user_count"] >= 1

        assert (await client.get("/dev/orders/999999/status")).status_code == 404
        assert (await client.get("/dev/mock-payment-status/999999")).status_code == 404
