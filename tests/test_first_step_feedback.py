"""Проверяет смену и отзыв ответа владельца в читалке и Telegram."""

from datetime import UTC, datetime, timedelta
from itertools import count
from unittest.mock import AsyncMock

import httpx
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.database import get_session
from app.main import create_app
from app.models.payment import Payment
from app.models.report import ReportFirstStepFeedback
from app.services.admin.report_engagement import first_step_report_engagement
from app.services.bots.bot_manager import BotManager
from app.services.telegram.dry_run import DryRunTelegramSession
from tests.test_miniapp_checkout import TOKEN, signed_init_data
from tests.test_practice_reminders import ready_reports


async def test_report_owner_can_change_and_withdraw_one_first_step_answer(session, seeded_bot, monkeypatch):
    """Проверяет замену ответа, сводку, отзыв доступа и повтор удаления."""
    (report, order), (second, second_order) = await ready_reports(session, seeded_bot, 2)
    order.finance_focus = "work"
    report.content_text = second.content_text = "# Финансы\n\n## Первый шаг\nЗапиши наблюдение."
    session.add_all([
        Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock", status="succeeded"),
        Payment(bot_id=seeded_bot.id, order_id=second_order.id, provider="mock", status="succeeded"),
    ])
    await session.commit()
    app = create_app()

    async def isolated():
        """Использует общее изолированное хранилище для Mini App."""
        yield session

    app.dependency_overrides[get_session] = isolated
    prefix = f"/miniapp/{seeded_bot.id}/reports/{report.id}/reading"
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    filters = {"bot_id": seeded_bot.id, "days": 30, "mode": "test", "now": datetime.now(UTC) + timedelta(seconds=1)}
    transport = DryRunTelegramSession()
    calls = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", calls)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def press(choice, *, actor=12345, group=False):
        """Передаёт кнопку в тестовый диспетчер от заданного пользователя."""
        number = next(serial)
        sender = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": int(datetime.now(UTC).timestamp()), "from": sender, "text": "Кнопка",
                   "chat": {"id": -20 if group else actor, "type": "group" if group else "private"}}
        update = {"update_id": number, "callback_query": {"id": str(number), "from": sender, "message": message,
                  "chat_instance": "first-step", "data": f"rfirst:{report.id}:{choice}"}}
        await dispatcher.feed_update(bot, Update.model_validate(update, context={"bot": bot}))
        return calls.await_args.args[1]

    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
            path = prefix + "-first-step"
            body = {"answer": "example"}
            assert (await client.put(path, json=body)).status_code == 401
            assert (await client.put(path, json=body, headers=foreign)).status_code == 404
            assert (await client.put(path, json={}, headers=signed)).status_code == 422
            assert (await client.put(path, json={"answer": "invalid"}, headers=signed)).status_code == 422
            initial = (await client.get(prefix, headers=signed)).raise_for_status().json()["first_step_feedback"]
            assert initial["answer"] is None
            for _ in range(2):
                response = (await client.put(path, json=body, headers=signed)).raise_for_status()
                assert response.headers["cache-control"] == "private, no-store"
                assert "рабочей задачи" in response.json()["message"]
            counts = (await first_step_report_engagement(session, **filters))[0]
            assert (counts["issued"], counts["answered"], counts["example"]) == (2, 1, 1)
            assert (await press("find", actor=67890)).show_alert
            assert (await press("find", group=True)).show_alert
            shown = await press("find")
            assert shown.protect_content and "первую неделю" in shown.text
            assert shown.reply_markup.inline_keyboard[-1][0].callback_data == f"rplan:{report.id}:1"
            current = (await client.get(prefix, headers=signed)).raise_for_status().json()["first_step_feedback"]
            assert current["answer"] == "find"
            counts = (await first_step_report_engagement(session, **filters))[0]
            assert (counts["answered"], counts["example"], counts["find"]) == (1, 0, 1)
            for _ in range(2):
                cleared = (await client.put(path, json={"answer": None}, headers=signed)).raise_for_status().json()
                assert cleared["answer"] is None and cleared["message"] is None
            assert await session.get(ReportFirstStepFeedback, report.id) is None
            await press("found")
            order.status = "refunded"
            await session.commit()
            assert (await client.put(path, json=body, headers=signed)).status_code == 404
            assert (await press("clear")).show_alert
            final = (await first_step_report_engagement(session, **filters))[0]
            assert (final["issued"], final["answered"]) == (1, 0)
    finally:
        await bot.session.close()
