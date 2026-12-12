"""Проверяет сравнение личных итогов и календарный повтор упражнения."""

from datetime import UTC, datetime, timedelta
from itertools import count
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.report_practice import ReportPracticeProgress
from app.services.bots.bot_manager import BotManager
from app.services.reports.finance_followup_reminders import deliver_finance_followup_reminders
from app.services.reports.finance_worksheet import finance_trial_worksheet
from app.services.reports.practice_repeat_reminders import deliver_practice_repeat_reminders
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data
from tests.test_practice_reminders import ready_reports


async def test_review_and_repeat_share_the_paid_plan_across_channels(session, seeded_bot, monkeypatch):
    """Сопоставляет личные записи и скачивает повтор без правки исходного плана."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    push = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", push)
    seeded_bot.telegram_username = "astro_fixture_bot"
    [(report, order)] = await ready_reports(session, seeded_bot, 1)
    report.chart_data = {**report.chart_data, "calculation_reference": {"timezone": "Asia/Novosibirsk"},
                         "finance_worksheet": finance_trial_worksheet("spending")}
    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    transport = DryRunTelegramSession()
    calls = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", calls)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(maker)._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(value, *, callback=False, actor=12345, group=False):
        """Передаёт действия владельца и чужого аккаунта диспетчеру."""
        number = next(serial)
        sender = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": 1796126400, "from": sender,
                   "chat": {"id": -123 if group else actor, "type": "group" if group else "private"},
                   "text": "Кнопка" if callback else value}
        update = {"update_id": number}
        if callback:
            update["callback_query"] = {"id": str(number), "from": sender, "message": message,
                                        "chat_instance": "practice-review-test", "data": value}
        else:
            update["message"] = message
        await dispatcher.feed_update(bot, Update.model_validate(update, context={"bot": bot}))
        return calls.await_args.args[1]

    def button(message, label):
        """Находит действие на карточке сведений."""
        return next(item.callback_data for row in message.reply_markup.inline_keyboard for item in row if item.text == label)

    app = create_app()

    async def fixture_session():
        """Подключает Mini App к той же сессии тестовых заказов."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    path = f"/miniapp/{seeded_bot.id}/reports/{report.id}/practice"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
            plan = (await client.get(path, headers=auth)).raise_for_status().json()
            form = {"plan_key": plan["plan_key"]}
            params = {**form, "period": "repeat", "week": 2, "day": "2028-02-29"}
            assert (await client.get(path + "-calendar.ics", headers=auth, params=params)).status_code == 422
            assert (await client.get(path + "-calendar.ics", headers=foreign, params=params)).status_code == 404
            assert (await feed(f"rreview:{report.id}", callback=True)).show_alert
            (await client.put(path, headers=auth, json={**form, "day": "2026-12-02"})).raise_for_status()
            notes = {1: "Расходы записаны впервые.", 2: "Договорилась о сроке.", 4: "На сверке всё сравнила."}
            for week in (4, 2, 1):
                (await client.put(f"{path}/{week}/result", headers=auth, json={
                    **form, "text": notes[week], "revision": None,
                })).raise_for_status()
            (await client.put(path + "/3", headers=auth, json={**form, "completed": True})).raise_for_status()
            progress = await session.get(ReportPracticeProgress, report.id)
            progress.week_results = [*progress.week_results, {
                "plan_key": "a" * 64, "week": 1, "title": "Старое упражнение", "text": "Старая заметка", "revision": "b" * 32,
            }]
            await session.commit()
            week = await feed(f"rplan:{report.id}", callback=True)
            review = button(week, "Итоги практики")
            assert (await feed(review, actor=67890, callback=True)).show_alert
            assert (await feed(review, group=True, callback=True)).show_alert
            overview = await feed(review, callback=True)
            assert overview.protect_content and overview.link_preview_options.is_disabled
            assert "Сравнение недель 1 и 4" in overview.text
            assert notes[1] in overview.text and notes[4] in overview.text and notes[2] not in overview.text
            assert plan["weeks"][0]["result"] in overview.text and plan["comparison_question"] in overview.text
            assert "Старая заметка" not in overview.text
            pair = await feed(button(overview, "2 и 4"), callback=True)
            assert notes[2] in pair.text and notes[4] in pair.text and notes[1] not in pair.text
            ignored = await feed(f"{review}:2-3", callback=True)
            assert ignored.show_alert
            archive = await feed(button(pair, "Скачать итоги (.txt)"), callback=True)
            expected = (await client.get(path + "-results.txt", headers=auth)).raise_for_status()
            assert archive.document.data == expected.content and "Старая заметка" in expected.text

            picks = await feed(button(pair, "Запланировать повтор"), callback=True)
            all_buttons = [item for row in picks.reply_markup.inline_keyboard for item in row]
            third = next(item.callback_data for item in all_buttons if item.text.startswith("Неделя 3"))
            chosen = next(item.callback_data for item in all_buttons if item.text.startswith("Неделя 2"))
            assert third and chosen
            assert (await feed(chosen, actor=67890, callback=True)).show_alert
            await feed(chosen, callback=True)
            assert "Проверь дату" in (await feed("31.02.2028")).text
            document = await feed("29 февраля 2028")
            await session.refresh(progress)
            expected_calendar = (await client.get(path + "-calendar.ics", headers=auth, params=params)).raise_for_status()
            assert document.document.filename == "astro-ai-practice-repeat.ics"
            assert document.document.data == expected_calendar.content
            content = document.document.data.decode().replace("\r\n ", "")
            assert content.count("BEGIN:VEVENT") == 1 and "DTSTART;VALUE=DATE:20280229" in content
            uid = next(line for line in content.splitlines() if line.startswith("UID:"))
            assert "SEQUENCE:0" in content
            assert notes[2] not in content and "Анна" not in content
            unchanged = (await client.get(path, headers=auth)).json()
            assert unchanged["starts_on"] == "2026-12-02" and unchanged["summary"]["completed"] == 1
            assert unchanged["weeks"][1]["entry"]["text"] == notes[2]
            repeat = unchanged["repeat_review"]
            assert (repeat["week"], repeat["day"]) == (2, "2028-02-29")
            assert repeat["exercise_title"] == unchanged["weeks"][1]["title"] and repeat["first_result"] == notes[2]
            locator = f"plan_{report.id}_r_{repeat['repeat_id']}"
            assert f"URL:https://t.me/astro_fixture_bot?start={locator}" in content
            assert len(locator.encode()) <= 64
            anchor = f"/start {locator}"
            assert "недоступен" in (await feed(anchor, actor=67890)).text
            assert "личном чате" in (await feed(anchor, group=True)).text
            revision = unchanged["weeks"][1]["entry"]["revision"]
            edited = "Позже уточнила, как договаривались о сроке."
            (await client.put(path + "/2/result", headers=auth,
                              json={**form, "text": edited, "revision": revision})).raise_for_status()
            opening = button(document, "К сверке повтора")
            assert (await feed(opening, callback=True, group=True)).show_alert
            assert (await feed(opening, callback=True, actor=67890)).show_alert
            scheduled = await feed(opening, callback=True)
            assert scheduled.protect_content and notes[2] in scheduled.text and edited not in scheduled.text
            assert (await feed(anchor)).text == scheduled.text
            assert unchanged["repeat_reminder"]["available"] and not unchanged["repeat_reminder"]["enabled"]
            consent = {**form, "action": "reminder", "day": repeat["day"],
                       "revision": repeat["revision"], "enabled": True}
            old_moment = datetime(2028, 2, 29, 2, tzinfo=UTC)
            assert await deliver_practice_repeat_reminders(maker, now=old_moment) == 0
            assert (await client.put(path + "/repeat", json=consent)).status_code == 401
            assert (await client.put(path + "/repeat", headers=foreign, json=consent)).status_code == 404
            native_toggle = button(scheduled, "Напомнить в Telegram")
            assert (await feed(native_toggle, callback=True, actor=67890)).show_alert
            assert (await feed(native_toggle, callback=True, group=True)).show_alert
            enabled = await feed(native_toggle, callback=True)
            assert "Asia/Novosibirsk" in enabled.text
            assert (await client.get(path, headers=auth)).json()["repeat_reminder"]["enabled"]
            await feed(button(enabled, "Отключить напоминание"), callback=True)
            assert await deliver_practice_repeat_reminders(maker, now=old_moment) == 0
            assert (await client.put(path + "/repeat", headers=auth, json=consent)).json()["repeat_reminder"]["enabled"]
            updated = {**form, "action": "schedule", "week": 2, "day": "2028-03-02", "revision": repeat["revision"]}
            assert (await client.put(path + "/repeat", headers=foreign, json=updated)).status_code == 404
            moved = (await client.put(path + "/repeat", headers=auth, json=updated)).raise_for_status().json()["repeat_review"]
            assert moved["day"] == "2028-03-02" and moved["revision"] != repeat["revision"]
            assert moved["first_result"] == notes[2]
            assert moved["repeat_id"] == repeat["repeat_id"]
            assert (await feed(native_toggle, callback=True)).show_alert
            assert (await client.put(path + "/repeat", headers=auth, json=consent)).status_code == 409
            assert await deliver_practice_repeat_reminders(maker, now=old_moment) == 0
            fresh = {**consent, "day": moved["day"], "revision": moved["revision"]}
            due = datetime(2028, 3, 2, 2, tzinfo=UTC)
            assert await deliver_practice_repeat_reminders(maker, now=due) == 0
            confirmed = (await client.put(path + "/repeat", headers=auth, json=fresh)).raise_for_status()
            assert confirmed.headers["cache-control"] == "private, no-store"
            assert confirmed.json()["repeat_reminder"]["enabled"]
            assert await deliver_practice_repeat_reminders(maker, now=due - timedelta(seconds=1)) == 0
            assert await deliver_finance_followup_reminders(maker, now=due) == 0
            assert await deliver_practice_repeat_reminders(maker, now=due) == 1
            assert await deliver_practice_repeat_reminders(maker, now=due) == 0
            push.assert_awaited_once()
            sent = push.await_args.kwargs
            assert sent["telegram_id"] == 12345 and notes[2] not in sent["text"]
            link = button(SimpleNamespace(reply_markup=sent["reply_markup"]), "К сверке повтора")
            assert (await feed(link, callback=True, actor=67890)).show_alert
            assert "02.03.2028" in (await feed(link, callback=True)).text
            newer = (await client.get(path + "-calendar.ics", headers=auth,
                                      params={**params, "day": moved["day"]})).raise_for_status().text.replace("\r\n ", "")
            assert uid in newer and f"URL:https://t.me/astro_fixture_bot?start={locator}" in newer
            assert "SEQUENCE:1" in newer and "DTSTART;VALUE=DATE:20280302" in newer
            assert "02.03.2028" in (await feed(anchor)).text
            account = (await client.get(f"/miniapp/{seeded_bot.id}/account", headers=auth)).raise_for_status().json()
            card = next(card for card in account["reports"] if card["id"] == report.id)
            assert card["practice_repeat_review"] == {"week": 2, "day": "2028-03-02"}
            assert (await client.put(path + "/repeat", headers=auth, json={**updated, "day": "2028-03-03"})).status_code == 409
            assert (await client.put(path + "/repeat", headers=auth, json=updated)).json()["repeat_review"] == moved
            assert (await feed(button(scheduled, "Записать результат повтора"), callback=True)).show_alert
            agenda = await feed("/reviews")
            assert any(item.callback_data == opening for row in agenda.reply_markup.inline_keyboard for item in row)
            scheduled = await feed(opening, callback=True)
            await feed(button(scheduled, "Записать результат повтора"), callback=True)
            observed = "Проверила срок ещё раз и получила ответ заранее."
            assert "Результат повтора сохранён" in (await feed(observed)).text
            await session.refresh(progress)
            reviewed = (await client.get(path, headers=auth)).raise_for_status().json()
            assert reviewed["repeat_review"] is None
            assert reviewed["repeat_history"][0]["result"] == observed and reviewed["weeks"][1]["entry"]["text"] == edited
            assert reviewed["repeat_history"][0]["first_result"] == notes[2]
            archived_link = await feed(anchor)
            assert archived_link.protect_content and observed in archived_link.text and notes[2] in archived_link.text
            after = await feed("/reviews")
            assert "К сверке повтора" not in [item.text for row in after.reply_markup.inline_keyboard for item in row]
            exported = (await client.get(path + "-results.txt", headers=auth)).text
            assert f"Первый результат\n{notes[2]}\nРезультат повтора\n{observed}" in exported
            new_repeat = (await client.put(path + "/repeat", headers=auth, json={
                **updated, "revision": None, "week": 3,
            })).raise_for_status().json()["repeat_review"]
            assert new_repeat["repeat_id"] != repeat["repeat_id"]
            assert observed in (await feed(anchor)).text
            assert observed in (await feed(link, callback=True)).text
            new_consent = {**fresh, "day": new_repeat["day"], "revision": new_repeat["revision"]}
            (await client.put(path + "/repeat", headers=auth, json=new_consent)).raise_for_status()
            cancelled = (await client.put(path + "/repeat", headers=auth, json={
                **form, "action": "cancel", "revision": new_repeat["revision"],
            })).raise_for_status().json()
            assert cancelled["repeat_review"] is None and len(cancelled["repeat_history"]) == 1
            assert await deliver_practice_repeat_reminders(maker, now=due) == 0
            cancelled_link = await feed(f"/start plan_{report.id}_r_{new_repeat['repeat_id']}")
            assert "Сверка по этой ссылке недоступна" in cancelled_link.text
            progress.repeat_reviews = [*progress.repeat_reviews, {
                "plan_key": plan["plan_key"], "week": 1, "day": "2026-12-10",
                "result": "Прежний сохранённый итог.", "revision": "c" * 32,
            }]
            await session.commit()
            summary = await feed(review, callback=True)
            history = button(summary, "История повторов")
            assert (await feed(history, callback=True, actor=67890)).show_alert
            latest = await feed(history, callback=True)
            assert latest.protect_content and notes[2] in latest.text and observed in latest.text and edited not in latest.text
            legacy = await feed(button(latest, "Раньше ›"), callback=True)
            assert "Прежний сохранённый итог." in legacy.text and "Первый результат" not in legacy.text
            assert (await feed(button(legacy, "‹ Новее"), callback=True)).text == latest.text

            finance = f"rexercise:{report.id}"
            control = f"{finance}:fincontrol"
            assert (await feed(control, callback=True)).show_alert
            (await client.put(path + "/3/measurements", headers=auth, json={
                **form, "revision": None, "values": ["2000", "4"],
            })).raise_for_status()
            comparison = await feed(f"{finance}:fincheck", callback=True)
            assert button(comparison, "Контрольный замер") == control
            assert (await feed(control, actor=67890, callback=True)).show_alert
            assert (await feed(control, group=True, callback=True)).show_alert
            control_page = await feed(control, callback=True)
            assert control_page.protect_content and "2 000 ₽" in control_page.text
            await feed(f"{control}:start", callback=True)
            await feed("1 500,50")
            confirmation = await feed("3")
            saved_control = await feed(button(confirmation, "Сохранить ответы"), callback=True)
            assert "Повторный и контрольный замеры" in saved_control.text and "-499,50 ₽" in saved_control.text
            await session.refresh(progress)
            numeric = (await client.get(path, headers=auth)).raise_for_status().json()["finance_measurements"]
            assert numeric["phases"][1]["fields"][0]["value"] == "2000"
            assert numeric["review"]["control"]["fields"][0]["value"] == "1500.50"

            await feed(chosen, callback=True)
            chart = report.chart_data
            steps = chart["practice_plan"]
            report.chart_data = {**chart, "practice_plan": [{**steps[0], "title": "Обновлённое упражнение"}, *steps[1:]]}
            await session.commit()
            stale = await feed("01.03.2028")
            assert "Упражнение или запись изменились" in stale.text
            assert (await client.get(path + "-calendar.ics", headers=auth, params=params)).status_code == 409
            order.status = "refunded"
            await session.commit()
            assert (await feed(review, callback=True)).show_alert
            assert "недоступен" in (await feed(anchor)).text
            assert (await client.get(path + "-calendar.ics", headers=auth, params=params)).status_code == 404
    finally:
        await bot.session.close()
