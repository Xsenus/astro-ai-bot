"""Проверяет настройку и доставку добровольных напоминаний о месяцах."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
from itertools import count
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import httpx
import pytest
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import Report
from app.models.report_month_note import ReportMonthNote
from app.models.report_month_reminder import ReportMonthReminder
from app.models.report_quarter_note import ReportQuarterNote
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.numerology import pair_numerology_snapshot
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.reports import month_reminders
from app.services.reports.finance_worksheet import finance_trial_worksheet
from app.services.reports.interactive_practice import (
    current_practice_entries, interactive_practice, save_finance_measurement, save_practice_result,
)
from app.services.reports.month_journal import (
    ADDITIONAL_MONTH_PLAN, add_report_month_plan, report_month_end, report_month_journal, report_month_reviews,
    report_months, save_report_month_note, save_report_review_note, save_report_year_followup,
)
from app.services.reports.month_practice import report_numerology
from app.services.reports.month_reminders import deliver_month_reminders, set_month_reminder
from app.services.reports.practice_exercises import practice_exercises, render_exercise_note
from app.services.reports.practice_links import month_report_callback
from app.services.reports.practice_queue import collect_practice_queue
from app.services.reports.year_followup_reminders import deliver_year_followup_reminders, year_followup_reminders
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data

ZONE = ZoneInfo("Asia/Novosibirsk")


async def test_archived_order_adds_private_month_plan_from_original_birth_profile(session, seeded_bot, tmp_path):
    """Проверяет дату старта, собственность, идемпотентность и сохранность исходного PDF."""
    [(report, order), (already_issued, second_order)], _ = await _reports(session, seeded_bot, 2)
    bot_id, report_id = report.bot_id, report.id
    profiles = BirthProfileRepository(session)
    profile_fields = {"bot_id": bot_id, "name": "Анна", "birth_time": None,
                      "birth_city": "Новосибирск", "timezone": str(ZONE)}
    original = await profiles.create(user_id=report.user_id, birth_date=date(1992, 8, 14), **profile_fields)
    other_user = await BotFlowService(session).upsert_user(bot_id, identity=TelegramUserData(67890))
    foreign = await profiles.create(user_id=other_user.id, birth_date=date(1980, 2, 1), **profile_fields)
    await profiles.create(user_id=report.user_id, birth_date=date(1999, 1, 1), **profile_fields)
    pdf = tmp_path / "archived.pdf"
    pdf.write_bytes(b"%PDF-1.4 source snapshot")
    report.pdf_file_path = str(pdf)
    report.content_text = "Текст ранее выданного отчёта."
    report.chart_data = {"mode": "original_snapshot"}
    order.birth_profile_id = original.id
    order.finance_focus = "spending"
    second_order.birth_profile_id = original.id
    session.add(Payment(bot_id=bot_id, order_id=second_order.id, provider="mock", status="succeeded"))
    await session.commit()

    app = create_app()

    async def test_session():
        """Передаёт запросам синтетическую сессию теста."""
        yield session

    app.dependency_overrides[get_session] = test_session
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    path = f"/miniapp/{bot_id}/reports/{report_id}/months"
    reading_url = f"/miniapp/{bot_id}/reports/{report_id}/reading"
    account = f"/miniapp/{bot_id}/account"
    instant = datetime(2028, 2, 29, 18, tzinfo=UTC)
    expected = report_numerology(original.birth_date, str(ZONE), report.product_code, now=instant, focus="spending")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as browser:
        assert (await browser.get(path, headers=signed)).status_code == 404
        assert (await browser.post(path)).status_code == 401
        assert (await browser.post(path, headers=other)).status_code == 404
        assert (await browser.post(path, headers=signed)).status_code == 404
        session.add(Payment(bot_id=bot_id, order_id=order.id, provider="mock", status="succeeded"))
        order.partner_profile_id = foreign.id
        await session.commit()
        assert await add_report_month_plan(session, bot_id, report.user_id, report_id, now=instant) is None
        order.partner_profile_id = None
        await session.commit()
        cards = (await browser.get(account, headers=signed)).raise_for_status().json()["reports"]
        assert next(card for card in cards if card["id"] == report_id)["can_add_month_plan"]
        assert report.chart_data == {"mode": "original_snapshot"}
        _, months = await add_report_month_plan(session, bot_id, report.user_id, report_id, now=instant)
        await session.commit()
        assert len(months) == 12 and months[0]["period"] == "2028-03" and months[-1]["period"] == "2029-02"
        assert months[0]["number"] == expected["months"][0]["number"]
        assert all(month["additional"] and not month["from_pdf"] for month in months)
        _, again = await add_report_month_plan(session, bot_id, report.user_id, report_id, now=instant + timedelta(days=40))
        assert months == again
        response = (await browser.post(path, headers=signed)).raise_for_status()
        assert response.headers["cache-control"] == "private, no-store"
        diary = response.json()
        assert diary["additional"] and len(diary["review"]["blocks"]) == 4
        assert [month["period"] for month in diary["periods"]] == [month["period"] for month in months]
        assert diary["reminders"]["timezone"] == str(ZONE)
        assert (await browser.get(path + ".ics", headers=signed)).raise_for_status().text.count("BEGIN:VEVENT") == 12
        reading = (await browser.get(reading_url, headers=signed)).raise_for_status().json()
        assert (await browser.get(reading_url, headers=other)).status_code == 404
        assert reading["month_journal"] == {
            "paired": False, "periods": [month["period"] for month in months],
            "review_dates": {month["period"]: month["review_on"] for month in diary["periods"]},
        }
        chapters = {chapter["heading"]: chapter for chapter in reading["chapters"]}
        final = chapters["Личные пробы · месяцы 10-12"]
        assert [entry["month_period"] for entry in final["entries"]] == [month["period"] for month in months[-3:]]
        entry = final["entries"][-1]
        assert entry["question"] == months[-1]["questions"][0]
        assert entry["formula"] == months[-1]["formula"]
        position_url = reading_url.replace("/reading", f"/reading-position/{final['key']}")
        assert (await browser.put(position_url, headers=other)).status_code == 404
        assert (await browser.put(position_url, headers=signed)).status_code == 204
        private_step = "Отмечу результат после разговора."
        scheduled = await browser.put(f"{path}/{entry['month_period']}", headers=signed, json={
            "revision": None, "text": "", "intention": private_step, "review_on": "2029-02-12",
        })
        assert scheduled.is_success
        updated = (await browser.get(reading_url, headers=signed)).raise_for_status()
        assert updated.json()["month_journal"]["review_dates"][entry["month_period"]] == "2029-02-12"
        assert updated.json()["resume_chapter"] == final["key"] and updated.json()["version"] == reading["version"]
        assert private_step not in updated.text
        original_months = already_issued.chart_data.copy()
        issued_path = f"/miniapp/{bot_id}/reports/{already_issued.id}/months"
        assert not (await browser.post(issued_path, headers=signed)).raise_for_status().json()["additional"]
        assert already_issued.chart_data == original_months
        cards = (await browser.get(account, headers=signed)).raise_for_status().json()["reports"]
        card = next(card for card in cards if card["id"] == report_id)
        assert card["has_report_months"] and card["additional_month_plan"] and not card["can_add_month_plan"]
    assert report.content_text == "Текст ранее выданного отчёта."
    assert report.chart_data == {"mode": "original_snapshot", ADDITIONAL_MONTH_PLAN: {"numbers": expected, "paired": False}}
    assert pdf.read_bytes() == b"%PDF-1.4 source snapshot"


async def _reports(session, bot, total):
    """Готовит дневники будущего месяца для подписанных синтетических пользователей."""
    bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=bot.id)
    current = datetime.now(ZONE).date().replace(day=1)
    month = (current + timedelta(days=32)).replace(day=1)
    numbers = report_numerology(date(1992, 8, 14), str(ZONE), product.code, now=datetime.combine(month, time(12), ZONE))
    rows = []
    for _ in range(total):
        order = await OrderRepository(session).create(
            bot_id=bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status="completed",
        )
        report = Report(bot_id=bot.id, user_id=owner.id, order_id=order.id, product_code=product.code,
                        title=product.title, status="ready", pdf_file_path="fixture.pdf", chart_data={"numerology": numbers})
        session.add(report)
        rows.append((report, order))
    await session.commit()
    day = report_month_end(numbers["months"][0]["period"])
    return rows, datetime.combine(day, time(9), ZONE).astimezone(UTC)


async def test_due_year_review_exposes_only_dates_until_the_owner_opens_the_journal(session, seeded_bot, monkeypatch):
    """Проверяет местные сутки, источники, оплату, сохранение и очистку годового итога."""
    rows, _ = await _reports(session, seeded_bot, 6)
    (monthly, _), (quarterly, _), (planned, _), (unrelated, _), (empty, _), (refunded, refunded_order) = rows
    months = report_months(monthly)
    start, second, end = months[0]["period"], months[1]["period"], months[-1]["period"]
    day = report_month_end(end)
    due = datetime.combine(day, time.min, ZONE)
    prior = due - timedelta(seconds=1)
    private_text = "Сравнила расходы в двух сопоставимых ситуациях."
    await save_report_month_note(session, monthly.id, start, private_text, None)
    await save_report_month_note(session, refunded.id, start, private_text, None)
    await save_report_month_note(session, planned.id, start, None, None, intention="Пока только план.")
    await save_report_review_note(session, quarterly.id, months, start, private_text, None, None)
    await save_report_review_note(session, planned.id, months, start, "", "Следующий шаг.", None)
    session.add(ReportMonthNote(report_id=unrelated.id, period="2000-01", text=private_text, revision="c" * 32))
    session.add(ReportQuarterNote(report_id=unrelated.id, start_period=second, summary=private_text,
                                  next_step="", revision="d" * 32))
    refunded_order.status = "refunded"
    await session.commit()

    reports = (monthly, quarterly, planned, unrelated, empty)
    target = {"period": end, "next_title": "Итог года отчёта", "next_review_on": day.isoformat()}
    assert not any(review.year_due for review in (await report_month_reviews(session, reports, now=prior)).values())
    overview = await report_month_reviews(session, reports, now=due.astimezone(UTC))
    assert {report_id for report_id, review in overview.items() if review.year_due == target} == {monthly.id, quarterly.id}
    assert [review["period"] for review in overview[planned.id].unfinished] == [start]
    assert private_text not in repr(overview)
    expected_history = {
        monthly.id: ([start], False), quarterly.id: ([], True), planned.id: ([], True),
    }
    for report in reports:
        detail = await report_month_journal(session, report, months, now=due)
        assert detail["review"]["year_due"] == overview[report.id].year_due
        history = detail["review"]["year"]["history"]
        if report.id in expected_history:
            outcomes, has_review = expected_history[report.id]
            assert len(history) == 1 and history[0]["period"] == start
            assert history[0]["months"] == outcomes and history[0]["has_review"] is has_review
        else:
            assert history == []

    app = create_app()

    async def test_session():
        """Передаёт личному кабинету синтетические отчёты текущего теста."""
        yield session

    app.dependency_overrides[get_session] = test_session
    monkeypatch.setattr("app.api.routes.miniapp_account.report_month_reviews", partial(report_month_reviews, now=due))
    monkeypatch.setattr("app.api.routes.miniapp_practice.report_month_journal", partial(report_month_journal, now=due))
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    someone_else = {"X-Telegram-Init-Data": signed_init_data(67890)}
    path = f"/miniapp/{seeded_bot.id}"
    saved_endpoint = f"{path}/reports/{monthly.id}/months"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        account = (await client.get(f"{path}/account", headers=signed)).raise_for_status()
        pending = {card["id"]: card["month_year_due"] for card in account.json()["reports"] if card["month_year_due"]}
        assert pending == {monthly.id: target, quarterly.id: target} and private_text not in account.text
        foreign = (await client.get(f"{path}/account", headers=someone_else)).raise_for_status()
        assert foreign.json()["reports"] == []
        assert (await client.get(saved_endpoint, params={"period": end}, headers=someone_else)).status_code == 404
        response = await client.put(f"{saved_endpoint}/{end}", headers=signed, json={
            "kind": "year", "summary": "", "next_step": "Повторю проверку в январе.", "revision": None,
        })
        review = response.raise_for_status().json()["review"]
        assert review["year_due"] is None and review["year"]["sources"][0]["text"] == private_text
        assert (await report_month_reviews(session, (monthly,), now=due))[monthly.id].year_due is None
        cleared = await client.put(f"{saved_endpoint}/{end}", headers=signed, json={
            "kind": "year", "summary": "", "next_step": "", "revision": review["year"]["entry"]["revision"],
        })
        assert cleared.raise_for_status().json()["review"]["year_due"] == target


async def test_booked_year_followup_survives_annual_edits_and_closes_with_result(session, seeded_bot):
    """Проверяет назначение сверки, отдельный снимок шага, доступ и очередь."""
    [(report, order)], _ = await _reports(session, seeded_bot, 1)
    seeded_bot.telegram_username = "astro_calendar_test_bot"
    await session.commit()
    months = report_months(report)
    end = months[-1]["period"]
    day = (report_month_end(end) + timedelta(days=7)).isoformat()
    step = "Проверю число покупок за следующую неделю."
    result = "Записала четыре покупки по выбранной категории."
    app = create_app()

    async def test_session():
        """Передаёт API изолированное состояние отчёта и заказа."""
        yield session

    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}"
    months_path = f"{path}/reports/{report.id}/months"
    calendar_path = months_path + ".ics"
    event_path = calendar_path + "?year_followup=1"
    owner = {"X-Telegram-Init-Data": signed_init_data()}
    another = {"X-Telegram-Init-Data": signed_init_data(67890)}
    create = {"kind": "year_followup", "revision": None, "review_on": day}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        endpoint = f"{months_path}/{end}"
        assert (await client.put(endpoint, json=create)).status_code == 401
        assert (await client.put(endpoint, headers=another, json=create)).status_code == 404
        assert (await client.get(event_path, headers=another)).status_code == 404
        assert (await client.get(event_path, headers=owner)).status_code == 404
        assert (await client.put(endpoint, headers=owner, json=create)).status_code == 422
        annual = {"kind": "year", "revision": None, "summary": "Сравнила две недели.", "next_step": step}
        saved = (await client.put(endpoint, headers=owner, json=annual)).raise_for_status().json()["review"]["year"]
        create["source_revision"] = saved["entry"]["revision"]
        assert (await client.put(f"{months_path}/{months[0]['period']}", headers=owner, json=create)).status_code == 422
        assert (await client.put(endpoint, headers=owner, json={**create, "source_revision": "a" * 32})).status_code == 409
        pending = (await client.put(endpoint, headers=owner, json=create)).raise_for_status().json()["review"]["year"]
        assert pending["followup"]["step"] == step
        target = {"period": end, "next_title": "Сверка шага после итогов года", "next_review_on": day}
        assert pending["followup_review"] == target
        account = (await client.get(f"{path}/account", headers=owner)).raise_for_status()
        assert account.json()["reports"][0]["month_year_followup"] == target and step not in account.text
        event = (await client.get(event_path, headers=owner)).raise_for_status()
        unfolded = event.text.replace("\r\n ", "")
        uid, = (line for line in unfolded.splitlines() if line.startswith("UID:"))
        assert "astro-ai-year-followup.ics" in event.headers["content-disposition"]
        assert event.headers["cache-control"] == "private, no-store"
        assert f"DTSTART;VALUE=DATE:{day.replace('-', '')}" in unfolded and "SEQUENCE:0" in unfolded
        assert unfolded.count("BEGIN:VEVENT") == 1 and step not in unfolded and result not in unfolded
        assert f"URL:https://t.me/astro_calendar_test_bot?start=reportmonth_{report.id}_{end.replace('-', '')}_followup" in unfolded
        whole = (await client.get(calendar_path, headers=owner)).raise_for_status().text.replace("\r\n ", "")
        assert whole.count("BEGIN:VEVENT") == 13 and whole.count(uid) == 1
        moved_day = report_month_end(end).isoformat()
        pending = (await client.put(endpoint, headers=owner, json={
            "kind": "year_followup", "review_on": moved_day, "revision": pending["followup"]["revision"],
        })).raise_for_status().json()["review"]["year"]
        target["next_review_on"] = moved_day
        moved = (await client.get(event_path, headers=owner)).raise_for_status().text.replace("\r\n ", "")
        assert uid in moved and "SEQUENCE:1" in moved and f"DTSTART;VALUE=DATE:{moved_day.replace('-', '')}" in moved
        ready = (await client.put(endpoint, headers=owner, json={
            **annual, "revision": create["source_revision"], "next_step": "",
        })).raise_for_status().json()["review"]["year"]
        assert ready["followup"] == pending["followup"]
        write = {"kind": "year_followup", "revision": pending["followup"]["revision"], "result": result}
        done = (await client.put(endpoint, headers=owner, json=write)).raise_for_status().json()["review"]["year"]
        assert done["followup_review"] is None and done["followup"]["result"] == result
        assert (await client.get(event_path, headers=owner)).status_code == 404
        assert (await client.get(calendar_path, headers=owner)).raise_for_status().text.count("BEGIN:VEVENT") == 12
        assert (await client.put(endpoint, headers=owner, json={**write, "result": ""})).status_code == 409
        account = (await client.get(f"{path}/account", headers=owner)).raise_for_status()
        assert account.json()["reports"][0]["month_year_followup"] is None and result not in account.text
        text = (await client.get(months_path + ".txt", headers=owner)).raise_for_status().text
        assert step in text and result in text
        restored = (await client.put(endpoint, headers=owner, json={
            **write, "revision": done["followup"]["revision"], "result": "",
        })).raise_for_status().json()["review"]["year"]
        assert restored["followup_review"] == target
        assert uid in (await client.get(event_path, headers=owner)).raise_for_status().text.replace("\r\n ", "")
        removed = (await client.put(endpoint, headers=owner, json={
            "kind": "year_followup", "revision": restored["followup"]["revision"], "remove": True,
        })).raise_for_status().json()["review"]["year"]
        assert removed["followup"] is None and (await client.get(event_path, headers=owner)).status_code == 404
        edited = (await client.put(endpoint, headers=owner, json={
            **annual, "revision": removed["entry"]["revision"],
        })).raise_for_status().json()["review"]["year"]
        restored = (await client.put(endpoint, headers=owner, json={
            **create, "source_revision": edited["entry"]["revision"],
        })).raise_for_status().json()["review"]["year"]
        recreated = (await client.get(event_path, headers=owner)).raise_for_status().text.replace("\r\n ", "")
        assert uid not in recreated and "SEQUENCE:0" in recreated
        order.status = "refunded"
        await session.commit()
        assert (await client.put(endpoint, headers=owner, json={**write, "revision": restored["followup"]["revision"]})).status_code == 404
        account = (await client.get(f"{path}/account", headers=owner)).raise_for_status()
        assert all(card["month_year_followup"] is None for card in account.json()["reports"])


async def test_year_followup_reminder_requires_current_consent_and_rechecks_a_moved_date(session, seeded_bot, monkeypatch):
    """Проверяет владельца, окно, отмену, перенос после резерва и однократность доставки."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    [(report, order), (web, web_order)], due = await _reports(session, seeded_bot, 2)
    day = due.astimezone(ZONE).date()
    end = report_months(report)[-1]["period"]
    step = "Сравнить личные траты по сохранённой категории."
    for item in (report, web):
        months = report_months(item)
        await save_report_review_note(session, item.id, months, end, "Вывод владельца.", step, None, kind="year")
        await session.flush()
        source = (await report_month_journal(session, item, months))["review"]["year"]["entry"]
        await save_report_year_followup(session, item.id, months, end, revision=None,
                                        source_revision=source["revision"], review_on=day)
    # Календарный дневник доступен после оплаты и без собранного PDF.
    order.status = report.status = "pdf_failed"
    report.pdf_file_path = None
    report.quality_status = "passed"
    report.content_text = "Проверенный текст после сбоя PDF."
    session.add(Payment(bot_id=order.bot_id, order_id=order.id, provider="mock", status="succeeded"))
    web_order.web_payment_method = "sbp"
    await session.commit()
    app = create_app()

    async def test_session():
        """Даёт ASGI-запросам синтетического покупателя и два заказа проверки."""
        yield session

    app.dependency_overrides[get_session] = test_session
    owner = {"X-Telegram-Init-Data": signed_init_data()}
    another = {"X-Telegram-Init-Data": signed_init_data(67890)}
    path = f"/miniapp/{seeded_bot.id}/reports/{report.id}/months"
    endpoint = f"{path}/{end}"
    send = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", send)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    assert await deliver_year_followup_reminders(maker, now=due) == 0
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        year = (await client.get(path, headers=owner)).raise_for_status().json()["review"]["year"]
        assert year["reminder"]["available"] and not year["reminder"]["enabled"]
        body = {"kind": "year_followup_reminder", "enabled": True, "revision": year["followup"]["revision"]}
        assert (await client.put(endpoint, json=body)).status_code == 401
        assert (await client.put(endpoint, headers=another, json=body)).status_code == 404
        assert (await client.put(endpoint, headers=owner, json={**body, "revision": "a" * 32})).status_code == 422
        web_path = f"/miniapp/{seeded_bot.id}/reports/{web.id}/months"
        web_year = (await client.get(web_path, headers=owner)).raise_for_status().json()["review"]["year"]
        assert web_year["reminder"] is None
        assert (await client.put(f"{web_path}/{end}", headers=owner, json={
            **body, "revision": web_year["followup"]["revision"],
        })).status_code == 422
        assert (await client.put(endpoint, headers=owner, json=body)).raise_for_status().json()["review"]["year"]["reminder"]["enabled"]
        off = (await client.put(endpoint, headers=owner, json={**body, "enabled": False})).raise_for_status().json()
        assert not off["review"]["year"]["reminder"]["enabled"]
        assert await deliver_year_followup_reminders(maker, now=due) == 0
        (await client.put(endpoint, headers=owner, json=body)).raise_for_status()
        assert await deliver_year_followup_reminders(maker, now=due - timedelta(seconds=1)) == 0
        later = day + timedelta(days=1)

        async def move_after_reserve(sessions, report_id, period, original, instant):
            """Меняет дату после первого коммита, когда служба ещё не послала сообщение."""
            reserved = await year_followup_reminders.claim(sessions, report_id, period, original, instant)
            assert reserved
            async with sessions.begin() as other:
                await save_report_year_followup(
                    other, report_id, report_months(report), period, revision=body["revision"], review_on=later,
                )
            return reserved

        assert await year_followup_reminders.deliver(maker, now=due, claim=move_after_reserve) == 0
        send.assert_not_awaited()
        moved = (await client.get(path, headers=owner)).raise_for_status().json()["review"]["year"]
        assert not moved["reminder"]["enabled"] and moved["reminder"]["timezone"] == str(ZONE)
        assert (await client.put(endpoint, headers=owner, json=body)).status_code == 422
        later_at = datetime.combine(later, time(9), ZONE).astimezone(UTC)
        assert await deliver_year_followup_reminders(maker, now=later_at) == 0
        (await client.put(endpoint, headers=owner, json={**body, "revision": moved["followup"]["revision"]})).raise_for_status()
        assert await deliver_year_followup_reminders(maker, now=later_at + timedelta(hours=12)) == 0
        assert await deliver_year_followup_reminders(maker, now=later_at) == 1
        assert await deliver_year_followup_reminders(maker, now=later_at + timedelta(minutes=1)) == 0
    sent = send.await_args.kwargs
    assert sent["telegram_id"] == 12345 and step not in sent["text"] and "Анна" not in sent["text"]
    assert sent["reply_markup"].inline_keyboard[0][0].callback_data == f"{month_report_callback(report.id, end)}:year_followup"


async def test_month_reminders_require_consent_and_skip_written_refunded_and_web_orders(session, seeded_bot, monkeypatch):
    """Проверяет приватную подписку, дневное окно и единственную доставку без HTTPS."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    reports, due = await _reports(session, seeded_bot, 5)
    app = create_app()

    async def isolated_session():
        """Предоставляет API только синтетические данные проверки."""
        yield session

    app.dependency_overrides[get_session] = isolated_session
    owner = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    transport = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", transport)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    assert await deliver_month_reminders(maker, now=due) == 0
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        for index, (report, order) in enumerate(reports):
            journal = f"/miniapp/{seeded_bot.id}/reports/{report.id}/months"
            path = journal + "/reminders"
            assert (await client.put(path, json={"enabled": True}, headers=other)).status_code == 404
            assert (await client.put(path, json={"enabled": True})).status_code == 401
            assert (await client.put(path, json={"enabled": "true"}, headers=owner)).status_code == 422
            if index == 4:
                order.web_payment_method = "sbp"
                await session.commit()
                assert (await client.put(path, json={"enabled": True}, headers=owner)).status_code == 409
                continue
            if index == 0:
                order.status = report.status = "pdf_failed"
                report.pdf_file_path = None
                report.quality_status = "passed"
                report.content_text = "Сохранённый проверенный текст."
                await session.commit()
                assert (await client.get(journal, headers=owner)).status_code == 404
                session.add(Payment(bot_id=order.bot_id, order_id=order.id, provider="mock", status="succeeded"))
                await session.commit()
                reading = (await client.get(journal.removesuffix("/months") + "/reading",
                                            headers=owner)).raise_for_status().json()
                assert len(reading["month_journal"]["periods"]) == 12 and not reading["has_pdf"]
                account = (await client.get(f"/miniapp/{seeded_bot.id}/account", headers=owner)).raise_for_status().json()
                card = next(item for item in account["reports"] if item["id"] == report.id)
                assert card["has_report_months"] and card["restore_order_id"] == order.id
                assert card["month_next_review"]["period"] == reading["month_journal"]["periods"][0]
                assert (await client.get(journal, headers=other)).status_code == 404
            state = (await client.get(journal, headers=owner)).raise_for_status().json()["reminders"]
            assert state == {"available": True, "enabled": False, "timezone": str(ZONE), "from_hour": 9, "until_hour": 21}
            enabled = (await client.put(path, json={"enabled": True}, headers=owner)).raise_for_status()
            assert enabled.json()["enabled"] and enabled.headers["cache-control"] == "private, no-store"
            if index == 0:
                period = report_months(report)[0]["period"]
                edited = (await client.put(journal + f"/{period}", headers=owner, json={
                    "text": "", "intention": "Попробую новую привычку.", "revision": None,
                })).raise_for_status().json()
                assert edited["periods"][0]["overview_status"] == "Шаг намечен"
                assert edited["review"]["upcoming"]["period"] == period and edited["review"]["recorded"] == []
            if index == 1:
                off = (await client.put(path, json={"enabled": False}, headers=owner)).raise_for_status().json()
                assert not off["enabled"]
            if index == 2:
                period = report_months(report)[0]["period"]
                after_note = (await client.put(journal + f"/{period}", headers=owner,
                                               json={"text": "Сделано заранее", "revision": None})).raise_for_status().json()
                assert after_note["reminders"]["enabled"]
            if index == 3:
                order.status = "refunded"
                await session.commit()
        assert await deliver_month_reminders(maker, now=due - timedelta(seconds=1)) == 0
        assert await deliver_month_reminders(maker, now=due) == 1
        assert await deliver_month_reminders(maker, now=due + timedelta(hours=1)) == 0
        assert await deliver_month_reminders(maker, now=due + timedelta(days=1)) == 0
    assert transport.await_count == 1
    sent = transport.await_args.kwargs
    assert sent["telegram_id"] == 12345 and "Анна" not in sent["text"] and "Сделано заранее" not in sent["text"]
    assert "Попробую новую привычку" not in sent["text"]
    report = reports[0][0]
    actions = sent["reply_markup"].inline_keyboard
    assert actions[0][0].callback_data == month_report_callback(report.id, report_months(report)[0]["period"])
    assert actions[1][0].callback_data == f"rmonth:{report.id}:off"


async def test_month_reminder_rechecks_opt_out_after_claim_and_keeps_later_months(session, seeded_bot, monkeypatch):
    """Останавливает уже зарезервированную попытку при отказе и допускает следующую дату."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    [(report, _)], due = await _reports(session, seeded_bot, 1)
    months = report_months(report)
    await set_month_reminder(session, report, months, True)
    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    original_claim = month_reminders._claim
    claimed = asyncio.Event()
    proceed = asyncio.Event()
    send = AsyncMock(side_effect=[TimeoutError, SimpleNamespace(ok=True)])

    async def pause_after_claim(sessions, report_id, moment):
        """Позволяет обработать отказ до реальной попытки отправки."""
        target = await original_claim(sessions, report_id, moment)
        claimed.set()
        await proceed.wait()
        return target

    monkeypatch.setattr(month_reminders, "_claim", pause_after_claim)
    monkeypatch.setattr(TelegramDeliveryService, "send_message", send)
    task = asyncio.create_task(deliver_month_reminders(maker, now=due))
    try:
        await asyncio.wait_for(claimed.wait(), timeout=5)
        async with maker.begin() as other:
            preference = await other.get(ReportMonthReminder, report.id)
            preference.timezone = None
    finally:
        proceed.set()
        assert await task == 0
    send.assert_not_awaited()
    monkeypatch.setattr(month_reminders, "_claim", original_claim)
    async with maker.begin() as other:
        await set_month_reminder(other, report, months, True, now=due)
    assert await deliver_month_reminders(maker, now=due) == 0
    second, third = [datetime.combine(report_month_end(month["period"]), time(9), ZONE).astimezone(UTC)
                     for month in months[1:3]]
    assert await deliver_month_reminders(maker, now=second + timedelta(hours=12)) == 0
    assert await deliver_month_reminders(maker, now=second) == 0
    assert await deliver_month_reminders(maker, now=second + timedelta(minutes=1)) == 0
    assert await deliver_month_reminders(maker, now=third) == 1
    assert send.await_count == 2


async def test_custom_month_review_day_is_private_and_delivered_once_after_a_move(session, seeded_bot, monkeypatch):
    """Связывает выбранную дату с очередью, .ics, защитой записи и одним сообщением за месяц."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    [(report, _), (finished, _)], due = await _reports(session, seeded_bot, 2)
    months = report_months(report)
    period = months[0]["period"]
    chosen = date.fromisoformat(period + "-15")
    earlier = due.replace(day=15)
    assert earlier.astimezone(ZONE).date() == chosen
    for purchase in (report, finished):
        await set_month_reminder(session, purchase, months, True)
    await save_report_month_note(session, finished.id, period, "Сделано.", None,
                                 intention="Проба.", review_on=chosen)
    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    transport = AsyncMock(return_value=SimpleNamespace(ok=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_message", transport)
    app = create_app()

    async def isolated_session():
        """Предоставляет API сессию с вымышленными отчётами."""
        yield session

    app.dependency_overrides[get_session] = isolated_session
    owner = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    base = f"/miniapp/{seeded_bot.id}/reports/{report.id}/months"
    note_url = f"{base}/{period}"
    body = {"intention": "Сверю расходы.", "text": "", "revision": None, "review_on": chosen.isoformat()}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.put(note_url, headers=other, json=body)).status_code == 404
        assert (await client.get(base + ".ics", headers=other)).status_code == 404
        assert (await client.put(note_url, headers=owner,
                                 json={**body, "review_on": (due.date() + timedelta(days=1)).isoformat()})).status_code == 422
        assert (await client.put(note_url, headers=owner, json={**body, "intention": ""})).status_code == 422
        saved = (await client.put(note_url, headers=owner, json=body)).raise_for_status().json()
        assert saved["review"]["upcoming"]["next_review_on"] == chosen.isoformat()
        assert saved["periods"][0]["review_on"] == chosen.isoformat()
        assert (await report_month_reviews(session, (report,)))[report.id].upcoming["next_review_on"] == chosen.isoformat()
        calendar = (await client.get(base + ".ics", headers=owner)).raise_for_status()
        assert calendar.headers["cache-control"] == "private, no-store"
        assert f"DTSTART;VALUE=DATE:{chosen:%Y%m%d}" in calendar.text and "Сверю расходы" not in calendar.text
        assert await deliver_month_reminders(maker, now=earlier - timedelta(seconds=1)) == 0
        assert await deliver_month_reminders(maker, now=earlier) == 1
        assert await deliver_month_reminders(maker, now=earlier + timedelta(hours=1)) == 0
        entry = saved["periods"][0]["entry"]
        omitted = {"text": "", "intention": "Сверю одну категорию.", "revision": entry["revision"]}
        changed = (await client.put(note_url, headers=owner, json=omitted)).raise_for_status().json()
        assert changed["periods"][0]["entry"]["review_on"] == chosen.isoformat()
        moved = {**omitted, "review_on": (chosen + timedelta(days=1)).isoformat()}
        assert (await client.put(note_url, headers=owner, json=moved)).status_code == 409
        moved["revision"] = changed["periods"][0]["entry"]["revision"]
        rescheduled = (await client.put(note_url, headers=owner, json=moved)).raise_for_status().json()
        assert rescheduled["review"]["upcoming"]["next_review_on"] == moved["review_on"]
        assert await deliver_month_reminders(maker, now=earlier + timedelta(days=1)) == 0
        restored = (await client.put(note_url, headers=owner, json={
            **moved, "review_on": None, "revision": rescheduled["periods"][0]["entry"]["revision"],
        })).raise_for_status().json()
        assert restored["periods"][0]["review_on"] == due.astimezone(ZONE).date().isoformat()
        assert await deliver_month_reminders(maker, now=due) == 0
    transport.assert_awaited_once()
    assert transport.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data == month_report_callback(report.id, period)


async def test_custom_month_reminder_rechecks_date_between_claim_and_send(session, seeded_bot, monkeypatch):
    """Отменяет зарезервированную отправку, если дату перенесли до обращения к Telegram."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    [(report, _)], due = await _reports(session, seeded_bot, 1)
    months = report_months(report)
    period = months[0]["period"]
    day = date.fromisoformat(period + "-15")
    await save_report_month_note(session, report.id, period, "", None, intention="Проверю условия.", review_on=day)
    await set_month_reminder(session, report, months, True)
    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    original_claim = month_reminders._claim
    delivery = AsyncMock(return_value=SimpleNamespace(ok=True))

    async def claim_then_move(sessions, report_id, moment):
        """Сдвигает дату между независимыми фазами выбора и выдачи."""
        target = await original_claim(sessions, report_id, moment)
        assert target is not None
        async with sessions.begin() as other:
            entry = await other.get(ReportMonthNote, (report_id, period))
            await save_report_month_note(other, report_id, period, None, entry.revision,
                                         review_on=day + timedelta(days=1))
        return target

    monkeypatch.setattr(month_reminders, "_claim", claim_then_move)
    monkeypatch.setattr(TelegramDeliveryService, "send_message", delivery)
    earlier = due.replace(day=15)
    assert await deliver_month_reminders(maker, now=earlier) == 0
    monkeypatch.setattr(month_reminders, "_claim", original_claim)
    assert await deliver_month_reminders(maker, now=earlier + timedelta(days=1)) == 0
    delivery.assert_not_awaited()


async def test_native_months_show_exercise_and_save_a_note_without_miniapp(session, seeded_bot, monkeypatch):
    """Проходит пользовательские кнопки и запись через имитацию транспорта Telegram."""
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    [(report, _)], _ = await _reports(session, seeded_bot, 1)
    plan = interactive_practice(report, None, paired=False)
    previous_week = "В четвёртую неделю одна проверка сэкономила 15 минут. <личное>"
    progress = save_practice_result(
        session, report_id=report.id, plan=plan, progress=None, submitted_key=plan.key,
        week=4, text=previous_week, revision=None,
    )
    save_practice_result(
        session, report_id=report.id, plan=plan, progress=progress, submitted_key=plan.key,
        week=2, text="Более поздняя правка к ранней неделе.", revision=None,
    )
    await session.commit()
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    client = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(maker)._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(text, *, actor=12345, callback=False, shared=False):
        """Передаёт диспетчеру тестовое личное сообщение или кнопку."""
        number = next(serial)
        user = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": int(datetime.now(UTC).timestamp()), "from": user,
                   "chat": {"id": -123 if shared else actor, "type": "group" if shared else "private"},
                   "text": "Кнопка" if callback else text}
        if not callback and text.startswith("/"):
            message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text)}]
        update = {"update_id": number}
        if callback:
            update["callback_query"] = {"id": str(number), "from": user, "message": message,
                                        "chat_instance": "monthly-test", "data": text}
        else:
            update["message"] = message
        await dispatcher.feed_update(client, Update.model_validate(update, context={"bot": client}))

    try:
        months = report_months(report)
        period = months[0]["period"]
        key = month_report_callback(report.id, period)
        repeated = next(item for item in months[1:] if item["number"] == months[0]["number"])
        follow_up = month_report_callback(report.id, repeated["period"])
        await feed("/my_reports")
        assert transport.calls[-1]["method"] == "SendMessage"
        await feed(key, callback=True)
        archive_key = f"rmonth:{report.id}:archive"
        week_key = f"{key}:week"
        card = requests.await_args.args[1]
        assert card.protect_content and months[0]["year_formula"] in card.text and months[0]["formula"] in card.text
        birthday = months[0]["birthday"]
        start_birthday = f"/start reportmonth_{report.id}_{period.replace('-', '')}_bday"
        assert any(button.callback_data == f"{key}:birthday" for row in card.reply_markup.inline_keyboard for button in row)
        assert any(button.callback_data == f"{key}:year" for row in card.reply_markup.inline_keyboard for button in row)
        yearly = months[0]["year_practice"]
        opening = f"/start reportmonth_{report.id}_{period.replace('-', '')}_year"
        for actor, shared in ((67890, False), (12345, True)):
            await feed(opening, actor=actor, shared=shared)
            assert "Шаг личного года" not in requests.await_args.args[1].text
        await feed(opening)
        year_message = requests.await_args.args[1]
        assert yearly["evidence"] in year_message.text and year_message.protect_content
        assert year_message.reply_markup.inline_keyboard[0][0].callback_data == f"{key}:copy_year"
        review_opening = f"/start reportmonth_{report.id}_{period.replace('-', '')}_review"
        for actor, shared in ((67890, False), (12345, True)):
            await feed(review_opening, actor=actor, shared=shared)
            assert "Сверка за три месяца" not in requests.await_args.args[1].text
        await feed(review_opening)
        review = requests.await_args.args[1]
        assert "Сверка за три месяца" in review.text and review.protect_content
        example_key = next(button.callback_data for row in review.reply_markup.inline_keyboard for button in row
                           if button.text == "Посмотреть заполненный пример")
        await feed(example_key, actor=67890, callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(example_key, callback=True)
        example = requests.await_args.args[1]
        assert "Сверить платежи с выпиской" in example.text and example.protect_content
        assert example.reply_markup.inline_keyboard[0][0].callback_data == f"{key}:review"
        assert await session.get(ReportMonthNote, (report.id, period)) is None
        for actor, shared in ((67890, False), (12345, True)):
            await feed(start_birthday, actor=actor, shared=shared)
            assert "Проба по числу дня рождения" not in requests.await_args.args[1].text
        await feed(start_birthday)
        shown = requests.await_args.args[1]
        assert birthday["actions"][0] in shown.text and birthday["question"] in shown.text and shown.protect_content
        assert shown.reply_markup.inline_keyboard[0][0].callback_data == f"{key}:copy_birthday"
        assert await session.get(ReportMonthNote, (report.id, period)) is None
        await feed(f"{follow_up}:copy_year", callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(f"{follow_up}:copy_birthday", callback=True)
        assert requests.await_args.args[1].show_alert
        assert previous_week not in card.text
        assert any(button.callback_data == week_key for row in card.reply_markup.inline_keyboard for button in row)
        for actor, shared in ((67890, False), (12345, True)):
            await feed(week_key, actor=actor, callback=True, shared=shared)
            assert requests.await_args.args[1].show_alert
        await feed(week_key, callback=True)
        shown = requests.await_args.args[1]
        assert previous_week in shown.text and "Из недельного плана · неделя 4" in shown.text
        assert shown.parse_mode is None and shown.protect_content and shown.link_preview_options.is_disabled
        buttons = {button.callback_data for row in shown.reply_markup.inline_keyboard for button in row}
        assert {f"rplan:{report.id}:4", f"{key}:week2"} <= buttons
        await feed(key, callback=True)
        assert all(button.callback_data != archive_key for row in requests.await_args.args[1].reply_markup.inline_keyboard for button in row)
        await feed(archive_key, callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(f"{key}:week2", callback=True)
        earlier = requests.await_args.args[1]
        assert "Более поздняя правка к ранней неделе." in earlier.text and earlier.protect_content
        copy = next(button.callback_data for row in earlier.reply_markup.inline_keyboard
                    for button in row if button.text == "Сохранить как шаг месяца")
        assert len(copy.encode("utf-8")) <= 64
        await feed(copy, actor=67890, callback=True)
        assert requests.await_args.args[1].show_alert
        assert await session.get(ReportMonthNote, (report.id, period)) is None
        source = next(entry for entry in progress.week_results if entry["week"] == 2)
        followup_step = "Проверю, сколько времени уходит на одну и ту же задачу."
        save_practice_result(
            session, report_id=report.id, plan=plan, progress=progress, submitted_key=plan.key,
            week=2, text=followup_step, revision=source["revision"],
        )
        await session.commit()
        await feed(copy, callback=True)
        assert requests.await_args.args[1].show_alert
        assert await session.get(ReportMonthNote, (report.id, period)) is None
        await feed(f"{key}:week2", callback=True)
        copy = next(button.callback_data for row in requests.await_args.args[1].reply_markup.inline_keyboard
                    for button in row if button.text == "Сохранить как шаг месяца")
        await feed(copy, callback=True)
        await feed(f"{key}:read", callback=True)
        assert followup_step in requests.await_args.args[1].text
        await feed(copy, callback=True)
        assert requests.await_args.args[1].show_alert
        order = await session.get(Order, report.order_id)
        report.status = order.status = "pdf_failed"
        report.quality_status = "passed"
        report.content_text = "Проверенный текст до завершения PDF."
        report.pdf_file_path = None
        session.add(Payment(bot_id=order.bot_id, order_id=order.id, provider="mock", status="succeeded"))
        await session.commit()
        await feed("/my_reports")
        assert "PDF недоступен" in requests.await_args.args[1].text
        callbacks = [button.callback_data for row in requests.await_args.args[1].reply_markup.inline_keyboard for button in row]
        assert month_report_callback(report.id) in callbacks and f"resend_report:{report.id}" not in callbacks
        await feed("/reviews")
        assert any(button.callback_data == key for row in requests.await_args.args[1].reply_markup.inline_keyboard for button in row)
        await feed(f"rmonth:{report.id}:on", actor=67890, callback=True)
        assert await session.get(ReportMonthReminder, report.id) is None
        await feed(f"rmonth:{report.id}:on", callback=True)
        intention = "Запишу расходы за три дня."
        await feed(f"{key}:plan", callback=True)
        await feed(intention)
        assert intention not in requests.await_args.args[1].text
        await feed(f"{key}:read", callback=True)
        assert intention in requests.await_args.args[1].text and requests.await_args.args[1].protect_content
        chosen = date.fromisoformat(period + "-15")
        await feed(f"{key}:checkin", callback=True)
        await feed("15")
        await feed(f"{key}:read", callback=True)
        assert f"Дата сверки · {chosen:%d.%m.%Y}" in requests.await_args.args[1].text
        await feed(f"{key}:ics", callback=True, actor=67890)
        assert requests.await_args.args[1].show_alert
        await feed(f"{key}:ics", callback=True)
        attachment = requests.await_args.args[1].document
        assert f"DTSTART;VALUE=DATE:{chosen:%Y%m%d}".encode() in attachment.data
        assert b"BEGIN:VEVENT" in attachment.data and attachment.data.count(b"BEGIN:VEVENT") == 1
        assert intention.encode() not in attachment.data
        await feed(f"{key}:note", callback=True)
        note = "Сравнила расходы и повторю замер через неделю. <личное> https://notes.example/private"
        await feed(note)
        month_message = requests.await_args.args[1]
        assert note not in month_message.text
        assert any(button.callback_data == archive_key for row in month_message.reply_markup.inline_keyboard for button in row)
        review_key = f"{key}:review"
        assert any(button.callback_data == review_key for row in month_message.reply_markup.inline_keyboard for button in row)
        for actor, shared in ((67890, False), (12345, True)):
            await feed(review_key, actor=actor, shared=shared, callback=True)
            assert requests.await_args.args[1].show_alert
        await feed(review_key, callback=True)
        review = requests.await_args.args[1]
        assert review.protect_content and review.parse_mode is None and review.link_preview_options.is_disabled
        assert "1 из 3" in review.text and intention in review.text and note in review.text
        assert "Какой вывод подтверждают твои цифры" in review.text
        first_group = [month["label"] for month in months[:3]]
        assert all(label in review.text for label in first_group) and months[3]["label"] not in review.text
        follow = month_report_callback(report.id, months[3]["period"])
        buttons = [button.callback_data for row in review.reply_markup.inline_keyboard for button in row]
        assert f"{follow}:plan" in buttons and f"{follow}:review" in buttons
        await feed(f"{follow}:review", callback=True)
        following_summary = requests.await_args.args[1]
        assert "0 из 3" in following_summary.text and note not in following_summary.text
        assert all(month["label"] in following_summary.text for month in months[3:6])
        quarter_summary = "Сверка показала, что помогает одна проверяемая цифра."
        quarter_step = "В следующем месяце сравню два похожих замера."
        await feed(f"{key}:quarter_summary", callback=True, actor=67890)
        assert requests.await_args.args[1].show_alert
        await feed(f"{key}:quarter_summary", callback=True)
        await feed(quarter_summary)
        assert quarter_summary in requests.await_args.args[1].text and requests.await_args.args[1].protect_content
        await feed(f"{key}:quarter_step", callback=True)
        app = create_app()

        async def quarter_session():
            """Использует ту же покупку в Mini App и диспетчере Telegram."""
            yield session

        app.dependency_overrides[get_session] = quarter_session
        months_path = f"/miniapp/{seeded_bot.id}/reports/{report.id}/months"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as api:
            headers = {"X-Telegram-Init-Data": signed_init_data()}
            journal = (await api.get(months_path, headers=headers)).raise_for_status().json()
            entry = journal["review"]["blocks"][0]["entry"]
            body = {"kind": "quarter", "summary": quarter_summary, "next_step": quarter_step, "revision": entry["revision"]}
            assert (await api.put(f"{months_path}/{period}", json=body)).status_code == 401
            foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
            assert (await api.put(f"{months_path}/{period}", headers=foreign, json=body)).status_code == 404
            assert (await api.put(f"{months_path}/{months[1]['period']}", headers=headers, json=body)).status_code == 422
            saved = (await api.put(f"{months_path}/{period}", headers=headers, json=body)).raise_for_status()
            assert saved.headers["cache-control"] == "private, no-store"
            assert saved.json()["periods"][0]["entry"]["text"] == note
            assert saved.json()["review"]["blocks"][0]["recorded"] == 1
            later = (await api.get(months_path, headers=headers, params={"period": months[3]["period"]})).json()
            assert later["review"]["previous_block"]["entry"]["next_step"] == quarter_step
            assert (await api.put(f"{months_path}/{period}", headers=headers,
                                  json={**body, "next_step": "Просроченная правка."})).status_code == 409
        await feed("Черновик из прежнего окна")
        assert "изменился в другом окне" in requests.await_args.args[1].text
        await feed(review_key, callback=True)
        assert quarter_step in requests.await_args.args[1].text
        end = months[-1]["period"]
        year_key = month_report_callback(report.id, end)
        year_target = f"{year_key}:year_review"
        final_day = datetime.combine(report_month_end(end), time.min, ZONE)
        monkeypatch.setattr("app.services.reports.practice_queue.collect_practice_queue",
                            partial(collect_practice_queue, now=final_day))
        await feed("/reviews")
        queue = requests.await_args.args[1]
        assert "Итог года отчёта" in queue.text and quarter_summary not in queue.text
        assert any(button.callback_data == year_target for row in queue.reply_markup.inline_keyboard for button in row)
        await feed(year_target, callback=True)
        assert quarter_summary in requests.await_args.args[1].text
        year_opening = f"/start reportmonth_{report.id}_{end.replace('-', '')}_finish"
        for actor, shared in ((67890, False), (12345, True)):
            await feed(year_opening, actor=actor, shared=shared)
            assert "Итог года отчёта" not in requests.await_args.args[1].text
        await feed(year_opening)
        year_message = requests.await_args.args[1]
        assert quarter_summary in year_message.text and "Итог года отчёта" in year_message.text
        assert note not in year_message.text and year_message.protect_content
        assert any(button.callback_data == review_key for row in year_message.reply_markup.inline_keyboard for button in row)
        history_key = f"{year_key}:year_history"
        block_key = f"{key}:year_block"
        assert any(button.callback_data == history_key for row in year_message.reply_markup.inline_keyboard for button in row)
        for action in (history_key, block_key):
            await feed(action, actor=67890, callback=True)
            assert requests.await_args.args[1].show_alert
            await feed(action, shared=True, callback=True)
            assert requests.await_args.args[1].show_alert
        await feed(history_key, callback=True)
        history = requests.await_args.args[1]
        assert history.protect_content and "1 из 3 месячных итогов" in history.text
        assert note not in history.text and quarter_summary not in history.text
        assert [button.callback_data for row in history.reply_markup.inline_keyboard for button in row] == [
            block_key, year_target,
        ]
        await feed(block_key, callback=True)
        quarterly = requests.await_args.args[1]
        assert note in quarterly.text and quarter_summary in quarterly.text and quarterly.protect_content
        assert any(button.callback_data == history_key for row in quarterly.reply_markup.inline_keyboard for button in row)
        await feed(f"{month_report_callback(report.id, months[3]['period'])}:year_block", callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(f"{key}:year_summary", callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(f"{year_key}:year_summary", callback=True)
        year_text = "За год я нашла подходящий способ проверять повторяющиеся траты."
        year_step = "Повторю один замер в следующую рабочую неделю."
        await feed(year_text)
        assert year_text in requests.await_args.args[1].text
        await feed("/reviews")
        assert "Итог года отчёта" not in requests.await_args.args[1].text
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as api:
            data = (await api.get(months_path, headers=headers)).raise_for_status().json()
            annual = data["review"]["year"]
            assert annual["period"] == end and annual["entry"]["summary"] == year_text
            body = {"kind": "year", "summary": year_text, "next_step": year_step, "revision": annual["entry"]["revision"]}
            assert (await api.put(f"{months_path}/{end}", json=body)).status_code == 401
            assert (await api.put(f"{months_path}/{end}", headers=foreign, json=body)).status_code == 404
            assert (await api.put(f"{months_path}/{period}", headers=headers, json=body)).status_code == 422
            updated = (await api.put(f"{months_path}/{end}", headers=headers, json=body)).raise_for_status()
            assert updated.headers["cache-control"] == "private, no-store"
            assert updated.json()["review"]["year"]["entry"]["next_step"] == year_step
            assert updated.json()["periods"][0]["entry"]["text"] == note
            assert (await api.put(f"{months_path}/{end}", headers=headers,
                                  json={**body, "summary": "Запись из старого окна."})).status_code == 409
        await feed(f"{year_key}:year_review", callback=True)
        assert year_step in requests.await_args.args[1].text and requests.await_args.args[1].protect_content
        step_action = f"{year_key}:year_followup"
        await feed(step_action, callback=True)
        assert year_step in requests.await_args.args[1].text and requests.await_args.args[1].protect_content
        await feed(f"{year_key}:year_date", actor=67890, callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(f"{year_key}:year_date", callback=True)
        await feed("31 февраля 2027")
        assert "Проверь дату" in requests.await_args.args[1].text
        await feed("9 декабря 2027")
        assert "09.12.2027" in requests.await_args.args[1].text
        event_key = f"{year_key}:year_ics"
        for actor, shared in ((67890, False), (12345, True)):
            await feed(event_key, actor=actor, shared=shared, callback=True)
            assert requests.await_args.args[1].show_alert
        await feed(event_key, callback=True)
        event = requests.await_args.args[1]
        assert event.protect_content is False and event.document.filename == "astro-ai-year-followup.ics"
        text = event.document.data.decode().replace("\r\n ", "")
        assert "DTSTART;VALUE=DATE:20271209" in text and "SEQUENCE:0" in text and year_step not in text
        event_link = f"/start reportmonth_{report.id}_{end.replace('-', '')}_followup"
        for actor, shared in ((67890, False), (12345, True)):
            await feed(event_link, actor=actor, shared=shared)
            assert "Сверка следующего шага" not in requests.await_args.args[1].text
        await feed(event_link)
        assert "09.12.2027" in requests.await_args.args[1].text
        await feed(f"{year_key}:year_date", callback=True)
        future = datetime.now(ZONE).date() + timedelta(days=90)
        await feed(future.strftime("%d.%m.%Y"))
        reminder_message = requests.await_args.args[1]
        enable = next(button.callback_data for row in reminder_message.reply_markup.inline_keyboard
                      for button in row if button.text == "Напомнить в Telegram")
        assert len(enable.encode()) <= 64
        await feed(enable, actor=67890, callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(enable, callback=True)
        reminder_message = requests.await_args.args[1]
        assert "Напоминание включено" in reminder_message.text
        disable = next(button.callback_data for row in reminder_message.reply_markup.inline_keyboard
                       for button in row if button.text == "Отключить напоминание")
        await feed(disable, callback=True)
        assert "Напоминание включено" not in requests.await_args.args[1].text
        await feed("/reviews")
        queued = requests.await_args.args[1]
        assert "Сверка шага после итогов года" in queued.text and year_step not in queued.text
        assert any(button.callback_data == step_action for row in queued.reply_markup.inline_keyboard for button in row)
        await feed(f"{year_key}:year_result", callback=True)
        await feed("Проверка заняла одну рабочую неделю.")
        saved_followup = requests.await_args.args[1]
        delete_followup = next(button.callback_data for row in saved_followup.reply_markup.inline_keyboard
                               for button in row if button.text == "Удалить сверку")
        assert len(delete_followup.encode()) <= 64
        await feed("/reviews")
        assert "Сверка шага после итогов года" not in requests.await_args.args[1].text
        await feed(event_key, callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(delete_followup, callback=True)
        assert "Дата сверки" not in requests.await_args.args[1].text
        await feed(follow, callback=True)
        previous_review_key = f"{follow}:prior_review"
        assert any(button.callback_data == previous_review_key
                   for row in requests.await_args.args[1].reply_markup.inline_keyboard for button in row)
        await feed(previous_review_key, callback=True)
        previous_review = requests.await_args.args[1]
        assert quarter_step in previous_review.text and previous_review.protect_content
        copy = next(button.callback_data for row in previous_review.reply_markup.inline_keyboard
                    for button in row if button.text == "Сохранить как шаг месяца")
        assert copy.startswith(f"{follow}:copy_q") and len(copy.encode("utf-8")) <= 64
        follow_period = months[3]["period"]
        for actor, shared in ((67890, False), (12345, True)):
            await feed(copy, actor=actor, shared=shared, callback=True)
            assert requests.await_args.args[1].show_alert
        await feed(f"{key}:copy_{copy.rsplit('copy_', 1)[1]}", callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(f"{key}:quarter_step", callback=True)
        quarter_step = "Сравню число записей в двух похожих ситуациях."
        await feed(quarter_step)
        await feed(copy, callback=True)
        assert requests.await_args.args[1].show_alert
        assert await session.get(ReportMonthNote, (report.id, follow_period)) is None
        await feed(previous_review_key, callback=True)
        updated_review = requests.await_args.args[1]
        copy = next(button.callback_data for row in updated_review.reply_markup.inline_keyboard
                    for button in row if button.text == "Сохранить как шаг месяца")
        await feed(copy, callback=True)
        await feed(f"{follow}:read", callback=True)
        assert quarter_step in requests.await_args.args[1].text
        await feed(copy, callback=True)
        assert requests.await_args.args[1].show_alert
        for action in (archive_key, f"{key}:read"):
            await feed(action, actor=67890, callback=True)
            assert requests.await_args.args[1].show_alert
            await feed(action, callback=True, shared=True)
            assert requests.await_args.args[1].show_alert
        await feed(f"{key}:read", callback=True)
        shown = requests.await_args.args[1]
        assert note in shown.text and shown.parse_mode is None and shown.protect_content
        assert months[0]["year_formula"] in shown.text and months[0]["formula"] in shown.text
        assert shown.link_preview_options.is_disabled
        await feed(archive_key, callback=True)
        document = requests.await_args.args[1]
        assert document.chat_id == 12345 and document.document.filename == "astro-ai-report-month-notes.txt"
        exported = document.document.data.decode("utf-8")
        assert intention in exported and note in exported
        assert months[0]["year_formula"] in exported and months[0]["formula"] in exported
        assert quarter_summary in exported and quarter_step in exported
        assert exported.count(quarter_summary) == 1 and exported.count(note) == 1
        assert "Итог года отчёта" in exported and year_text in exported and year_step in exported
        assert months[0]["questions"][0] in exported and months[1]["label"] not in exported
        assert previous_week not in exported
        next_month = month_report_callback(report.id, months[1]["period"])
        await feed(next_month, callback=True)
        next_card = requests.await_args.args[1]
        assert note not in next_card.text
        assert any(button.callback_data == f"{next_month}:recent"
                   for row in next_card.reply_markup.inline_keyboard for button in row)
        assert all(button.callback_data != f"{next_month}:week" for row in next_card.reply_markup.inline_keyboard for button in row)
        await feed(f"{next_month}:week", callback=True)
        assert requests.await_args.args[1].show_alert
        for actor, shared in ((67890, False), (12345, True)):
            await feed(f"{next_month}:recent", actor=actor, shared=shared, callback=True)
            assert requests.await_args.args[1].show_alert
        await feed(f"{next_month}:recent", callback=True)
        shown = requests.await_args.args[1]
        assert intention in shown.text and note in shown.text and "Какой шаг из этой записи стоит повторить?" in shown.text
        assert shown.parse_mode is None and shown.protect_content and shown.link_preview_options.is_disabled
        copy_step = shown.reply_markup.inline_keyboard[0][0].callback_data
        assert copy_step.startswith(f"{next_month}:copy_") and len(copy_step) <= 64
        await feed(follow_up, callback=True)
        follow_up_card = requests.await_args.args[1]
        assert note not in follow_up_card.text
        assert any(button.callback_data == f"{follow_up}:previous"
                   for row in follow_up_card.reply_markup.inline_keyboard for button in row)
        assert all(button.callback_data != f"{follow_up}:recent"
                   for row in follow_up_card.reply_markup.inline_keyboard for button in row)
        for actor, shared in ((67890, False), (12345, True)):
            await feed(f"{follow_up}:previous", actor=actor, shared=shared, callback=True)
            assert requests.await_args.args[1].show_alert
        await feed(f"{follow_up}:previous", callback=True)
        shown = requests.await_args.args[1]
        assert note in shown.text and months[0]["label"] in shown.text
        assert shown.parse_mode is None and shown.protect_content and shown.link_preview_options.is_disabled
        target_period = months[1]["period"]
        for actor, shared in ((67890, False), (12345, True)):
            await feed(copy_step, actor=actor, shared=shared, callback=True)
            assert requests.await_args.args[1].show_alert
        await feed(f"{next_month}:copy_{'0' * 32}", callback=True)
        assert requests.await_args.args[1].show_alert
        assert await session.get(ReportMonthNote, (report.id, target_period)) is None
        await save_report_month_note(session, report.id, target_period, "Итог уже записан.", None)
        await session.commit()
        await feed(copy_step, callback=True)
        copied = await session.get(ReportMonthNote, (report.id, target_period), populate_existing=True)
        assert copied.text == "Итог уже записан." and copied.intention == intention
        copied_revision = copied.revision
        await feed(copy_step, callback=True)
        assert requests.await_args.args[1].show_alert
        assert (await session.get(ReportMonthNote, (report.id, target_period), populate_existing=True)).revision == copied_revision
        await feed(f"rmonth:{report.id}:off", callback=True)
        entry = await session.get(ReportMonthNote, (report.id, period))
        assert entry.text == note and entry.intention == intention
        preference = await session.get(ReportMonthReminder, report.id)
        assert preference.timezone is None
        await save_report_month_note(session, report.id, period, "", entry.revision)
        await session.commit()
        await feed(f"{follow_up}:previous", callback=True)
        assert requests.await_args.args[1].show_alert
        await feed(f"{next_month}:recent", callback=True)
        assert requests.await_args.args[1].show_alert
        target_period = months[-1]["period"]
        finance_key = f"{month_report_callback(report.id, target_period)}:finance"
        await feed(finance_key, callback=True)
        assert requests.await_args.args[1].show_alert
        report.status, report.pdf_file_path, order.status = "ready", "fixture.pdf", "completed"
        report.chart_data = {**report.chart_data, "finance_worksheet": finance_trial_worksheet("work")}
        plan = interactive_practice(report, progress, paired=False)
        for week, values in ((1, ["50", "2"]), (3, ["40", "0"])):
            progress = save_finance_measurement(session, report_id=report.id, plan=plan, progress=progress,
                                                submitted_key=plan.key, week=week, revision=None, values=values)
        followup = next(sheet for sheet in practice_exercises(plan) if sheet.key == "fincheck")
        measured = current_practice_entries(plan, progress)[3]
        step = "Проверю те же договорённости в похожей задаче."
        written = render_exercise_note(followup, measured["text"], [step, "Ноль уточнений", "Пятница"])
        save_practice_result(session, report_id=report.id, plan=plan, progress=progress, submitted_key=plan.key,
                             week=3, text=written, revision=measured["revision"])
        await session.commit()
        for actor, shared in ((67890, False), (12345, True)):
            await feed(finance_key, actor=actor, callback=True, shared=shared)
            assert requests.await_args.args[1].show_alert
        await feed(finance_key, callback=True)
        shown = requests.await_args.args[1]
        assert shown.protect_content and shown.link_preview_options.is_disabled
        assert all(value in shown.text for value in ("50 мин → 40 мин", "2 → 0", step, "Ноль уточнений", "Пятница"))
        copy_finance = shown.reply_markup.inline_keyboard[0][0].callback_data
        assert copy_finance and len(copy_finance) <= 64
        assert await session.get(ReportMonthNote, (report.id, target_period)) is None
        await save_report_month_note(session, report.id, target_period, "Мой итог уже есть.", None)
        await session.commit()
        await feed(copy_finance, callback=True)
        carried = await session.get(ReportMonthNote, (report.id, target_period), populate_existing=True)
        assert carried.intention == step and carried.text == "Мой итог уже есть."
        await feed(copy_finance, callback=True)
        assert requests.await_args.args[1].show_alert
        entry = await session.get(ReportMonthNote, (report.id, period), populate_existing=True)
        birth_step = f"{key}:copy_birthday"
        await feed(birth_step, callback=True)
        assert requests.await_args.args[1].show_alert
        await save_report_month_note(session, report.id, period, "Вторая попытка началась быстрее.", entry.revision, intention="")
        await session.commit()
        await feed(birth_step, callback=True)
        saved = await session.get(ReportMonthNote, (report.id, period), populate_existing=True)
        assert saved.intention == birthday["step"] and saved.text == "Вторая попытка началась быстрее."
        year_step = f"{key}:copy_year"
        await feed(year_step, callback=True)
        assert requests.await_args.args[1].show_alert
        await save_report_month_note(session, report.id, period, None, saved.revision, intention="")
        await session.commit()
        await feed(year_step, callback=True)
        saved = await session.get(ReportMonthNote, (report.id, period), populate_existing=True)
        assert saved.intention == yearly["step"] and saved.text == "Вторая попытка началась быстрее."
    finally:
        await client.session.close()


@pytest.mark.parametrize("paired", [False, True], ids=["personal", "paired"])
async def test_native_month_comparison_chooses_two_paid_results(session, seeded_bot, paired):
    """Проверяет сравнение, выбор произвольной пары и закрытие доступа после возврата."""
    [(report, order)], instant = await _reports(session, seeded_bot, 1)
    if paired:
        product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
        order.product_id, order.amount = product.id, product.price
        report.product_code, report.title = product.code, product.title
        report.chart_data = {"pair_numerology": pair_numerology_snapshot(
            date(1992, 8, 14), date(1991, 5, 23), str(ZONE), now=instant,
        )}
    months = report_months(report)
    first, second, missing, latest = (month["period"] for month in months[:4])
    first_result = "Первый результат <личное>"
    next_result = "🌕" * 600
    latest_result = "🌟" * 600
    for period, result in ((first, first_result), (second, next_result), (latest, latest_result)):
        await save_report_month_note(session, report.id, period, result, None, intention="✨" * 600)
    review_day = date.fromisoformat(f"{missing}-15")
    await save_report_month_note(session, report.id, missing, None, None,
                                 intention="Шаг без итога", review_on=review_day)
    await session.commit()

    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    transport = DryRunTelegramSession()
    transport.make_request = AsyncMock(wraps=transport.make_request)
    dispatcher = BotManager(maker)._build_dispatcher(seeded_bot.id)
    serial = count(1)

    def buttons(message):
        """Собирает подписи и данные кнопок для проверки следующего перехода."""
        return {button.text: button.callback_data for row in message.reply_markup.inline_keyboard for button in row}

    async def press(client, data, *, actor=12345, shared=False):
        """Передаёт нажатие диспетчеру с выбранным пользователем и типом чата."""
        number = next(serial)
        user = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": int(instant.timestamp()), "from": user, "text": "Кнопка",
                   "chat": {"id": -123 if shared else actor, "type": "group" if shared else "private"}}
        update = {"update_id": number, "callback_query": {"id": str(number), "from": user, "message": message,
                                                          "chat_instance": "comparison", "data": data}}
        await dispatcher.feed_update(client, Update.model_validate(update, context={"bot": client}))
        return transport.make_request.await_args.args[1]

    origin = month_report_callback(report.id, latest)
    client = Bot(token=TOKEN, session=transport)
    try:
        card = await press(client, origin)
        comparison = buttons(card)["Сравнить два итога"]
        assert (await press(client, comparison, actor=67890)).show_alert
        assert (await press(client, comparison, shared=True)).show_alert
        view = await press(client, comparison)
        assert view.protect_content and view.parse_mode is None and view.link_preview_options.is_disabled
        assert next_result in view.text and latest_result in view.text and first_result not in view.text
        assert all(question in view.text for month in (months[1], months[3]) for question in month["questions"])
        assert ("повторить вместе" in view.text) == paired
        assert len(view.text.encode("utf-16-le")) // 2 <= 4096
        assert buttons(view)["К месяцу"] == origin
        upcoming = f"К следующей сверке · {review_day:%d.%m.%Y}"
        assert buttons(view)[upcoming] == month_report_callback(report.id, missing)

        previous = await press(client, buttons(card)[f"Предыдущая запись · {months[1]['label']}"])
        shortcut = buttons(previous)["Сравнить итоги"]
        assert shortcut == f"{origin}:compare_{second.replace('-', '')}_{latest.replace('-', '')}"
        assert (await press(client, shortcut)).text == view.text

        choices = buttons(await press(client, buttons(view)["Выбрать другие месяцы"]))
        assert months[2]["label"] not in choices
        options = buttons(await press(client, choices[months[0]["label"]]))
        assert months[0]["label"] not in options and months[2]["label"] not in options
        selected = options[months[3]["label"]]
        assert len(selected.encode("utf-8")) <= 64
        view = await press(client, selected)
        assert first_result in view.text and latest_result in view.text and next_result not in view.text
        assert first_result in (await press(client, buttons(view)[f"К записи · {months[0]['label']}"])).text

        entry = await session.get(ReportMonthNote, (report.id, first), populate_existing=True)
        await save_report_month_note(session, report.id, first, "", entry.revision)
        await session.commit()
        assert (await press(client, selected)).show_alert
        order.status = "refunded"
        await session.commit()
        assert (await press(client, comparison)).show_alert
    finally:
        await client.session.close()


async def test_month_previous_notes_keep_pair_order_and_report_ownership(session, seeded_bot):
    """Связывает ближайшую запись с теми же числами обоих и пропускает соседнюю тему."""
    [(report, _), (another, _)], _ = await _reports(session, seeded_bot, 2)
    participants = [(1, 2), (2, 1), (1, 2), (1, 3), (1, 2)]
    periods = [f"2027-{index:02d}" for index in range(1, 6)]
    months = [{"period": period, "paired": True, "people": [{"number": a}, {"number": b}]}
              for period, (a, b) in zip(periods, participants, strict=True)]
    for period in (periods[0], periods[1], periods[2], periods[3]):
        await save_report_month_note(session, report.id, period, f"Наблюдение за {period}", None)
    await save_report_month_note(session, another.id, periods[4], "Другой отчёт", None)
    await session.flush()
    state = await report_month_journal(session, report, months, periods[-1])
    assert [month.get("previous_period") for month in state["periods"]] == [None, None, periods[0], None, periods[2]]
    assert [month.get("last_recorded_period") for month in state["periods"]] == [None, *periods[:4]]
    assert state["periods"][-1]["entry"] is None
    other_state = await report_month_journal(session, another, months, periods[-1])
    assert all("previous_period" not in month and "last_recorded_period" not in month for month in other_state["periods"])
    earlier = state["periods"][2]["entry"]
    await save_report_month_note(session, report.id, periods[2], "", earlier["revision"])
    await session.flush()
    refreshed = await report_month_journal(session, report, months, periods[-1])
    assert refreshed["periods"][-1]["previous_period"] == periods[0]
    assert refreshed["periods"][3]["last_recorded_period"] == periods[1]


async def test_year_overview_uses_the_report_zone_and_saved_notes(session, seeded_bot, monkeypatch):
    """Проверяет статусы месяцев до и после полуночи в часовом поясе отчёта."""
    [(report, _)], _ = await _reports(session, seeded_bot, 1)
    plan = interactive_practice(report, None, paired=False)
    progress = save_practice_result(
        session, report_id=report.id, plan=plan, progress=None, submitted_key=plan.key,
        week=3, text="Сохранила конкретный результат недели.", revision=None,
    )
    await session.flush()
    months = report_months(report)
    first, second, third = [month["period"] for month in months[:3]]
    next_day = report_month_end(first) + timedelta(days=1)
    rollover = datetime.combine(next_day, time.min, ZONE).astimezone(UTC)

    before = await report_month_journal(session, report, months, now=rollover - timedelta(seconds=1))
    assert before["review"]["upcoming"]["period"] == first
    assert before["periods"][0]["has_week_reference"]
    assert [row["overview_status"] for row in before["periods"][:3]] == [
        "Ближайшая сверка", "Запланировано", "Запланировано",
    ]
    groups = before["review"]["blocks"]
    assert len(groups) == 4
    assert [period for group in groups for period in group["periods"]] == [month["period"] for month in months]
    assert [group["next_period"] for group in groups] == [months[index]["period"] for index in (3, 6, 9)] + [None]
    after = await report_month_journal(session, report, months, now=rollover)
    assert after["review"]["upcoming"]["period"] == second
    assert not after["periods"][0].get("has_week_reference") and after["periods"][1]["has_week_reference"]
    assert after["week_reference"]["week"] == 3 and after["week_reference"]["text"] == progress.week_results[0]["text"]
    assert [row["overview_status"] for row in after["periods"][:3]] == [
        "Без записи", "Ближайшая сверка", "Запланировано",
    ]

    await save_report_month_note(session, report.id, second, "Проверила привычку.", None)
    saved = await report_month_journal(session, report, months, now=rollover)
    assert saved["review"]["recorded"] == [second] and saved["review"]["upcoming"]["period"] == third
    assert saved["periods"][1]["overview_status"] == "Есть запись"
    assert [group["recorded"] for group in saved["review"]["blocks"]] == [1, 0, 0, 0]
    assert saved["periods"][2]["has_week_reference"] and not saved["periods"][3].get("has_week_reference")
    save_practice_result(session, report_id=report.id, plan=plan, progress=progress, submitted_key=plan.key,
                         week=3, text="", revision=progress.week_results[0]["revision"])
    await session.flush()
    deleted = await report_month_journal(session, report, months, now=rollover)
    assert deleted["week_reference"] is None

    finished_day = report_month_end(months[-1]["period"]) + timedelta(days=1)
    finished = await report_month_journal(session, report, months, now=datetime.combine(finished_day, time.min, ZONE))
    assert finished["review"]["upcoming"] is None
    assert [row["overview_status"] for row in finished["periods"]].count("Без записи") == 11
    assert all(group["next_period"] is None for group in finished["review"]["blocks"])
    later = date.fromisoformat(months[7]["period"] + "-01")
    after_two_groups = await report_month_journal(session, report, months, now=datetime.combine(later, time.min, ZONE))
    assert after_two_groups["review"]["blocks"][0]["next_period"] == months[7]["period"]

    intention = "Личный шаг, который виден только в дневнике."
    await save_report_month_note(session, report.id, first, None, None, intention=intention)
    await save_report_month_note(session, report.id, third, None, None, intention="Шаг будущего месяца.")
    await session.flush()
    from app.services.reports import month_journal as journal_module

    with monkeypatch.context() as summary_check:
        def fail_on_details(_):
            """Сводке не нужны формулы, которые показывает редактор выбранного месяца."""
            raise AssertionError("Сводка заново собрала формулы для каждого месяца")

        summary_check.setattr(journal_module, "_report_month_calculations", fail_on_details)
        before_rollover = (await report_month_reviews(session, (report,), now=rollover - timedelta(seconds=1)))[report.id]
    assert before_rollover.unfinished == () and before_rollover.upcoming["period"] == first
    crossed = (await report_month_reviews(session, (report,), now=rollover))[report.id]
    assert [review["period"] for review in crossed.unfinished] == [first] and crossed.upcoming["period"] == third
    assert intention not in repr(crossed)
    detail = await report_month_journal(session, report, months, now=rollover)
    assert detail["selected"] == second and detail["review"]["unfinished"] == crossed.unfinished
    assert detail["review"]["blocks"][0]["recorded"] == 1
    assert detail["periods"][0]["entry"]["intention"] == intention
    ended = (await report_month_reviews(session, (report,), now=datetime.combine(finished_day, time.min, ZONE)))[report.id]
    assert ended.upcoming is None and [review["period"] for review in ended.unfinished] == [third, first]
    await save_report_month_note(session, report.id, first, "Итог прошлого месяца.", detail["periods"][0]["entry"]["revision"])
    await session.flush()
    refreshed = (await report_month_reviews(session, (report,), now=rollover))[report.id]
    assert refreshed.unfinished == () and refreshed.upcoming == crossed.upcoming
