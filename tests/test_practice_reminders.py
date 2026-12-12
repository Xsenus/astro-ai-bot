"""Проверяет добровольные напоминания и повторные обходы очереди."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.report import Report
from app.models.report_practice import PracticeReminderDelivery, ReportPracticeProgress
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.reports import practice_reminders
from app.services.reports.finance_worksheet import finance_trial_worksheet
from app.services.reports.interactive_practice import interactive_practice
from app.services.reports.practice_plan import practice_plan
from app.services.reports.practice_reminders import deliver_practice_reminders
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data

REVIEW_TIME = datetime(2026, 12, 8, 2, tzinfo=UTC)
START_DATE = "2026-12-02"


async def ready_reports(session, bot, count):
    """Создаёт готовые тестовые планы одного владельца."""
    bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    bot.status = "active"
    flow = BotFlowService(session)
    owner = await flow.upsert_user(bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=bot.id)
    reports = []
    for _ in range(count):
        order = await OrderRepository(session).create(
            bot_id=bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status="completed",
        )
        report = Report(
            bot_id=bot.id, user_id=owner.id, order_id=order.id,
            product_code=product.code, title="Финансы", status="ready", pdf_file_path="tests/report.pdf",
            chart_data={"practice_plan": practice_plan(product.code)},
        )
        reports.append((report, order))
        session.add(report)
    await session.commit()
    return reports


async def test_reminder_requires_consent_and_sends_once_on_review_day(session, seeded_bot, monkeypatch):
    """Проверяет расписание, отключение, прогресс, возврат и повтор обхода."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    reports = await ready_reports(session, seeded_bot, 5)
    app = create_app()

    async def isolated_session():
        """Привязывает обработчики к тестовым анкетам."""
        yield session

    app.dependency_overrides[get_session] = isolated_session
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    sent = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", sent)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        for index, (report, order) in enumerate(reports):
            path = f"/miniapp/{seeded_bot.id}/reports/{report.id}/practice"
            plan = interactive_practice(report, None, paired=False)
            form = {"plan_key": plan.key, "timezone": "Asia/Novosibirsk"}
            assert (await client.put(path + "/reminders", json=form, headers=foreign)).status_code == 404
            assert (await client.put(path + "/reminders", json=form, headers=headers)).status_code == 409
            start = await client.put(path, json={"plan_key": plan.key, "day": START_DATE}, headers=headers)
            assert start.raise_for_status().json()["reminder_timezone"] is None
            if index == 4:
                continue
            invalid = await client.put(path + "/reminders", json={**form, "timezone": "../bad"}, headers=headers)
            assert invalid.status_code == 422
            opt_in = (await client.put(path + "/reminders", json=form, headers=headers)).raise_for_status()
            assert opt_in.json()["reminder_timezone"] == "Asia/Novosibirsk"
            assert opt_in.headers["cache-control"] == "private, no-store"
            if index == 1:
                form["timezone"] = None
                state = (await client.put(path + "/reminders", json=form, headers=headers)).raise_for_status().json()
                assert state["reminder_timezone"] is None
            if index == 2:
                marked = await client.put(path + "/1", json={"plan_key": plan.key, "completed": True}, headers=headers)
                assert marked.is_success
            if index == 3:
                order.status = "refunded"
                await session.commit()

        assert await deliver_practice_reminders(maker, now=REVIEW_TIME - timedelta(seconds=1)) == 0
        assert await deliver_practice_reminders(maker, now=REVIEW_TIME) == 1
        assert await deliver_practice_reminders(maker, now=REVIEW_TIME + timedelta(hours=1)) == 0
        assert await deliver_practice_reminders(maker, now=REVIEW_TIME + timedelta(days=1)) == 0
    assert sent.await_count == 1
    notice = sent.await_args.kwargs
    assert notice["telegram_id"] == 12345 and notice["bot_id"] == seeded_bot.id and "недели 1" in notice["text"]
    assert "Анна" not in notice["text"] and "Финансы" not in notice["text"]
    action = notice["reply_markup"].inline_keyboard[0][0]
    assert action.callback_data == f"rplan:{reports[0][0].id}:1"
    [delivery] = (await session.scalars(select(PracticeReminderDelivery))).all()
    assert delivery.report_id == reports[0][0].id and delivery.week == 1


async def test_finance_repeat_calendar_and_reminder_open_the_same_worksheet(session, seeded_bot, monkeypatch):
    """Сопоставляет дату и лист повтора, включая первый ноль и закрытый замер."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    seeded_bot.telegram_username = "finance_repeat_fixture_bot"
    reports = await ready_reports(session, seeded_bot, 2)
    for report, _ in reports:
        report.chart_data = {**report.chart_data, "finance_worksheet": finance_trial_worksheet("spending")}
    await session.commit()
    app = create_app()

    async def isolated_session():
        """Выдаёт маршрутам сессию тестовых заказов."""
        yield session

    app.dependency_overrides[get_session] = isolated_session
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    sent = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", sent)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    paths = []

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local", headers=headers) as client:
        for index, (report, _) in enumerate(reports):
            path = f"/miniapp/{seeded_bot.id}/reports/{report.id}/practice"
            paths.append(path)
            plan = (await client.get(path)).raise_for_status().json()
            request = {"plan_key": plan["plan_key"]}
            assert plan["finance_repeat"] is None
            first = (await client.put(path + "/1/measurements", json={
                **request, "revision": None, "values": ["0", ""],
            })).raise_for_status().json()
            assert first["finance_repeat"] == {"week": 3, "review_on": None}
            partial = (await client.put(path + "/3/measurements", json={
                **request, "revision": None, "values": ["4" if index else "", "2"],
            })).raise_for_status().json()
            scheduled = (await client.put(path, json={**request, "day": START_DATE})).raise_for_status().json()
            calendar_url = path + "-calendar.ics"
            single = (await client.get(calendar_url + "?week=3")).raise_for_status()
            series = (await client.get(calendar_url)).raise_for_status()
            assert single.headers["cache-control"] == "private, no-store"
            assert single.text.count("BEGIN:VEVENT") == 1 and "DTSTART;VALUE=DATE:20261222" in single.text
            assert all(line in series.text for line in single.text.splitlines() if line.startswith("UID:"))
            target = f"https://t.me/finance_repeat_fixture_bot?start=plan_{report.id}"
            unfolded = single.text.replace("\r\n ", "")
            if index:
                assert scheduled["finance_repeat"] is None
                assert f"URL:{target}_w3" in unfolded
            else:
                assert partial["finance_repeat"] == first["finance_repeat"]
                assert scheduled["finance_repeat"] == {"week": 3, "review_on": "2026-12-22"}
                assert f"URL:{target}_fin3" in unfolded and "SUMMARY:Astro AI · повторный замер" in unfolded
            assert (await client.put(path + "/reminders", json={
                **request, "timezone": "Asia/Novosibirsk",
            })).is_success

        account = f"/miniapp/{seeded_bot.id}/account"
        library = {item["id"]: item for item in (await client.get(account)).raise_for_status().json()["reports"]}
        assert library[reports[0][0].id]["finance_repeat"] == {"week": 3, "review_on": "2026-12-22"}
        assert library[reports[1][0].id]["finance_repeat"] is None
        other = {"X-Telegram-Init-Data": signed_init_data(67890)}
        assert (await client.get(account, headers=other)).raise_for_status().json()["reports"] == []

        due = REVIEW_TIME + timedelta(days=14)
        assert await deliver_practice_reminders(maker, now=due - timedelta(seconds=1)) == 0
        assert await deliver_practice_reminders(maker, now=due) == 2
        assert await deliver_practice_reminders(maker, now=due + timedelta(hours=1)) == 0
        actions = [call.kwargs["reply_markup"].inline_keyboard[0][0] for call in sent.await_args_list]
        assert actions[0].callback_data == f"rexercise:{reports[0][0].id}:fin3"
        assert actions[0].text == "Открыть повторный замер"
        assert actions[1].callback_data == f"rplan:{reports[1][0].id}:3"
        assert "повторный замер" in sent.await_args_list[0].kwargs["text"]
        assert "Обычные расходы" not in sent.await_args_list[0].kwargs["text"]

        path = paths[0]
        plan = (await client.get(path)).raise_for_status().json()
        complete = (await client.put(path + "/3/measurements", json={
            "plan_key": plan["plan_key"], "revision": plan["weeks"][2]["entry"]["revision"], "values": ["0", "2"],
        })).raise_for_status().json()
        assert complete["finance_repeat"] is None
        library = {item["id"]: item for item in (await client.get(account)).raise_for_status().json()["reports"]}
        assert library[reports[0][0].id]["finance_repeat"] is None


async def test_uncertain_send_is_not_retried_and_later_weeks_are_delivered(session, seeded_bot, monkeypatch):
    """Сохраняет отметку попытки до сбоя и продолжает по следующей неделе."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    [(report, _)] = await ready_reports(session, seeded_bot, 1)
    plan = interactive_practice(report, None, paired=False)
    session.add(ReportPracticeProgress(
        report_id=report.id, plan_key=plan.key, starts_on=REVIEW_TIME.date() - timedelta(days=6),
        reminder_timezone="Asia/Novosibirsk", completed_mask=0,
    ))
    await session.commit()
    sent = AsyncMock(side_effect=[TimeoutError, SimpleNamespace(ok=True)])
    monkeypatch.setattr(TelegramDeliveryService, "send_message", sent)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    assert await deliver_practice_reminders(maker, now=REVIEW_TIME) == 0
    assert await deliver_practice_reminders(maker, now=REVIEW_TIME + timedelta(minutes=1)) == 0
    assert await deliver_practice_reminders(maker, now=REVIEW_TIME + timedelta(days=7)) == 1
    assert [call.kwargs["text"].split(".")[0] for call in sent.await_args_list] == [
        "Сегодня сверка недели 1", "Сегодня сверка недели 2",
    ]


async def test_opt_out_after_claim_cancels_the_message(session, seeded_bot, monkeypatch):
    """Проверяет отмену согласия между резервированием и отправкой."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    [(report, _)] = await ready_reports(session, seeded_bot, 1)
    plan = interactive_practice(report, None, paired=False)
    session.add(ReportPracticeProgress(
        report_id=report.id, plan_key=plan.key, starts_on=REVIEW_TIME.date() - timedelta(days=6),
        reminder_timezone="Asia/Novosibirsk", completed_mask=0,
    ))
    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    claim = practice_reminders._claim
    reserved = asyncio.Event()
    proceed = asyncio.Event()
    sent = AsyncMock()

    async def pause_before_send(sessions, report_id, moment):
        """Позволяет отозвать согласие после сохранения отметки."""
        target = await claim(sessions, report_id, moment)
        reserved.set()
        await proceed.wait()
        return target

    monkeypatch.setattr(practice_reminders, "_claim", pause_before_send)
    monkeypatch.setattr(TelegramDeliveryService, "send_message", sent)
    job = asyncio.create_task(deliver_practice_reminders(maker, now=REVIEW_TIME))
    try:
        await asyncio.wait_for(reserved.wait(), timeout=5)
        async with maker.begin() as other:
            progress = await other.get(ReportPracticeProgress, report.id)
            progress.reminder_timezone = None
    finally:
        proceed.set()
        assert await job == 0
    sent.assert_not_awaited()
