"""Проверяет согласие, расписание и однократную отправку напоминаний соляра."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.report import Report
from app.models.solar_journal import SolarReminder
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.reports import solar_reminders
from app.services.reports.solar_journal import save_solar_note
from app.services.reports.solar_note_content import merge_chat_solar_priority
from app.services.reports.solar_reminders import deliver_solar_reminders, set_solar_reminder
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data

ZONE = "Asia/Novosibirsk"


async def _reports(session, bot, count):
    """Собирает планер с будущими датами для синтетических заказов."""
    bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    bot.status = "active"
    flow = BotFlowService(session)
    owner = await flow.upsert_user(bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    product = await ProductRepository(session).get_by_code(code="solar_year_report", bot_id=bot.id)
    day = date.today() + timedelta(days=7)
    periods = []
    for index in range(12):
        start = day + timedelta(days=30 * index)
        periods.append({
            "number": index + 1, "start_date": start.isoformat(), "review_date": start.isoformat(),
            "end_date": (start + timedelta(days=29)).isoformat(),
            "personal_month": {"theme": "Упражнение", "number": 3, "question": "Что получилось?"},
        })
    planner = {"timezone": ZONE, "periods": periods}
    rows = []
    for _ in range(count):
        order = await OrderRepository(session).create(
            bot_id=bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status="completed",
        )
        report = Report(
            bot_id=bot.id, user_id=owner.id, order_id=order.id, product_code=product.code, title="Соляр",
            status="ready", pdf_file_path="tests/report.pdf",
            chart_data={"solar_reviews": {"timezone": ZONE}, "solar_months": planner},
        )
        session.add(report)
        rows.append((report, order))
    await session.commit()
    first = datetime.combine(day, time(9), ZoneInfo(ZONE)).astimezone(UTC)
    return rows, planner, first


async def test_solar_reminders_offer_consent_and_deliver_one_notification(session, seeded_bot, monkeypatch):
    """Различает согласие, отказ, заполненную запись и возвращённый заказ."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    reports, _, first = await _reports(session, seeded_bot, 5)
    app = create_app()

    async def isolated_session():
        """Передаёт запросам изолированную тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = isolated_session
    owner = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    send = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", send)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        for index, (report, order) in enumerate(reports):
            journal = f"/miniapp/{seeded_bot.id}/reports/{report.id}/solar-journal"
            path = journal + "/reminders"
            initial = (await client.get(journal, headers=owner)).raise_for_status().json()["reminders"]
            assert initial == {"available": True, "timezone": None, "from_hour": 9, "until_hour": 21}
            assert (await client.put(path, json={"timezone": ZONE}, headers=other)).status_code == 404
            if index == 4:
                order.web_payment_method = "sbp"
                await session.commit()
                state = (await client.get(journal, headers=owner)).raise_for_status().json()["reminders"]
                assert state["available"] is False
                assert (await client.put(path, json={"timezone": ZONE}, headers=owner)).status_code == 404
                continue
            broken = await client.put(path, json={"timezone": "not-a-timezone"}, headers=owner)
            assert broken.status_code == 422
            subscribed = (await client.put(path, json={"timezone": ZONE}, headers=owner)).raise_for_status()
            assert subscribed.json()["reminders"]["timezone"] == ZONE
            assert subscribed.headers["cache-control"] == "private, no-store"
            if index == 0:
                priority = merge_chat_solar_priority("", "Рисовать по выходным\nГотовая зарисовка")
                saved = (await client.put(journal + "/1", json={
                    "text": priority, "revision": None,
                }, headers=owner)).raise_for_status().json()
                assert saved["count"] == 0 and saved["has_notes"]
                assert saved["review"]["recorded"] == [] and saved["review"]["upcoming"] == 1
                assert saved["periods"][0]["active_priority"]["goal"] == "Рисовать по выходным"
                assert "Рисовать по выходным" in (await client.get(journal + ".txt", headers=owner)).raise_for_status().text
            if index == 1:
                unsubscribed = (await client.put(path, json={"timezone": None}, headers=owner)).raise_for_status()
                assert unsubscribed.json()["reminders"]["timezone"] is None
            if index == 2:
                complete = merge_chat_solar_priority("Сделала заранее", "Рисовать по выходным\nГотовая зарисовка")
                saved = (await client.put(journal + "/1", json={"text": complete, "revision": None},
                                          headers=owner)).raise_for_status().json()
                assert saved["review"]["recorded"] == [1] and saved["review"]["upcoming"] == 2
                assert saved["periods"][0]["observation"] == "Сделала заранее"
            if index == 3:
                order.status = "refunded"
                await session.commit()
        assert await deliver_solar_reminders(maker, now=first - timedelta(seconds=1)) == 0
        assert await deliver_solar_reminders(maker, now=first) == 1
        assert await deliver_solar_reminders(maker, now=first + timedelta(hours=1)) == 0
        assert await deliver_solar_reminders(maker, now=first + timedelta(days=1)) == 0
    assert send.await_count == 1
    notice = send.await_args.kwargs
    report_id = reports[0][0].id
    assert notice["telegram_id"] == 12345 and "период 1" in notice["text"]
    assert "Анна" not in notice["text"] and "Рисовать" not in notice["text"] and "Сделала заранее" not in notice["text"]
    button = notice["reply_markup"].inline_keyboard[0][0]
    assert button.callback_data == f"rsolar:{report_id}:1" and button.web_app is None


@pytest.mark.parametrize("change", ["unsubscribe", "observation"])
async def test_solar_reminders_recheck_state_after_claim_and_keep_later_periods(session, seeded_bot, monkeypatch, change):
    """Отзыв согласия и запись итога действуют даже после резерва попытки."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example.test")
    [(report, _)], planner, first = await _reports(session, seeded_bot, 1)
    await set_solar_reminder(session, report.id, planner, ZONE)
    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    original_claim = solar_reminders._claim
    claimed = asyncio.Event()
    proceed = asyncio.Event()
    sent = AsyncMock(side_effect=[TimeoutError, SimpleNamespace(ok=True)])

    async def pause_after_claim(sessions, report_id, instant):
        """Даёт другому запросу выключить напоминание после резерва."""
        target = await original_claim(sessions, report_id, instant)
        claimed.set()
        await proceed.wait()
        return target

    monkeypatch.setattr(solar_reminders, "_claim", pause_after_claim)
    monkeypatch.setattr(TelegramDeliveryService, "send_message", sent)
    job = asyncio.create_task(deliver_solar_reminders(maker, now=first))
    try:
        await asyncio.wait_for(claimed.wait(), timeout=5)
        async with maker.begin() as other:
            if change == "unsubscribe":
                preference = await other.get(SolarReminder, report.id)
                preference.timezone = None
            else:
                await save_solar_note(other, report.id, 1, "Сохранила итог", None)
    finally:
        proceed.set()
        assert await job == 0
    sent.assert_not_awaited()
    monkeypatch.setattr(solar_reminders, "_claim", original_claim)
    async with maker.begin() as other:
        await set_solar_reminder(other, report.id, planner, ZONE)
    assert await deliver_solar_reminders(maker, now=first) == 0
    second = first + timedelta(days=30)
    assert await deliver_solar_reminders(maker, now=second + timedelta(hours=12)) == 0
    assert await deliver_solar_reminders(maker, now=second) == 0
    assert await deliver_solar_reminders(maker, now=second + timedelta(minutes=10)) == 0
    assert await deliver_solar_reminders(maker, now=second + timedelta(days=30)) == 1
    assert sent.await_count == 2
