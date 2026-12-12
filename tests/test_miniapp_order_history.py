"""Проверяет видимость заказов и восстановление оплаченного PDF из сохранённого текста."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock

import httpx
from sqlalchemy import select

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.payment import Payment
from app.models.report import Report, ReportReadingActivity, ReportReadingPosition
from app.models.report_aspect_note import ReportAspectNote
from app.models.report_house_note import ReportHouseNote
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.ai.report_generator import ReportGenerator
from app.services.astro.ephemeris import natal_ephemeris, report_chart_data
from app.services.astro.relationship import compare_birth_charts
from app.services.bot_flow import BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from app.services.reports.chart_figure import chart_review
from app.services.reports.house_notes import house_reading_key
from app.services.reports.renderer import ReportRenderer
from app.services.telegram_delivery import TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data


async def test_reading_bookmarks_reopen_houses_of_the_correct_saved_chart(session, seeded_bot, monkeypatch):
    """Проверяет независимые закладки двух карт, прежние главы и доступ владельца."""
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "fixture_astro_bot"
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example.com")
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890))
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    order = await OrderRepository(session).create(
        bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status="completed",
    )
    profile = {"birth_date": "1992-07-10", "birth_city": "Новосибирск", "birth_time": "20:17"}
    natal = report_chart_data(natal_ephemeris(profile, include_birth_time_comparison=True))
    partner = {**profile, "birth_time": "20:22"}
    snapshot = {**natal, **compare_birth_charts(natal, partner, include_birth_time_comparison=True)}
    report = Report(bot_id=seeded_bot.id, order_id=order.id, user_id=owner.id, product_code=product.code,
                    title="Отношения", status="ready", quality_status="passed",
                    content_text="## Разговор\nОбсудите одну общую задачу.", chart_data=snapshot)
    session.add(report)
    await session.commit()
    report_id = report.id

    async def test_session():
        """Передаёт маршруту сессию с вымышленными отчётами."""
        yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}/reports/{report_id}/reading"
    bookmark = path + "-bookmarks/"
    note_path = path + "-house-notes/"
    account_path = f"/miniapp/{seeded_bot.id}/account"
    archive_path = f"/miniapp/{seeded_bot.id}/house-observations"
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(path)).status_code == 401
        assert (await client.get(path, headers=other)).status_code == 404
        reply = (await client.get(path, headers=signed)).raise_for_status()
        assert reply.headers["cache-control"] == "private, no-store"
        reading = reply.json()
        assert reading["birth_sky"] == {
            "natal": "view=sky&on=1992-07-10&at=12%3A17",
            "partner": "view=sky&on=1992-07-10&at=12%3A22",
        }
        primary_time, partner_time = [chart["time_comparison"] for chart in reading["charts"]]
        assert primary_time["date"] == "10.07.1992"
        assert [sample["clock"] for sample in primary_time["columns"]] == ["20:02", "20:17", "20:32"]
        assert [sample["clock"] for sample in partner_time["columns"]] == ["20:07", "20:22", "20:37"]
        assert [sample["moon"]["sign"] for sample in primary_time["columns"]] == ["Скорпион", "Скорпион", "Стрелец"]
        assert [sample["moon"]["house"] for sample in primary_time["columns"]] == [12, 12, 1]
        chapter = reading["chapters"][0]["key"]
        first, second = [chart["houses"][6]["bookmark_key"] for chart in reading["charts"]]
        assert first != second
        assert (await client.put(bookmark + second, json={"bookmark": True})).status_code == 401
        assert (await client.put(bookmark + second, json={"bookmark": True}, headers=other)).status_code == 404
        for key in (second, chapter, first, second):
            response = await client.put(bookmark + key, json={"bookmark": True}, headers=signed)
            response.raise_for_status()
        assert (await client.get(path, headers=signed)).json()["bookmarks"] == [chapter, first, second]
        removed = (await client.put(bookmark + first, json={"bookmark": False}, headers=signed)).raise_for_status()
        assert removed.json()["bookmarks"] == [chapter, second]
        assert removed.headers["cache-control"] == "private, no-store"

        note = {"initial": " Сравнили ожидания. ", "follow_up": ""}
        assert reading["house_notes"] == {}
        assert (await client.put(note_path + second, json=note)).status_code == 401
        assert (await client.put(note_path + second, json=note, headers=other)).status_code == 404
        assert (await client.put(note_path + chapter, json=note, headers=signed)).status_code == 404
        assert (await client.put(note_path + second, json={**note, "initial": "a" * 601}, headers=signed)).status_code == 422
        created = (await client.put(note_path + second, json=note, headers=signed)).raise_for_status()
        entry = created.json()["house_note"]
        assert created.headers["cache-control"] == "private, no-store"
        assert entry["initial"] == "Сравнили ожидания."
        assert (await client.put(note_path + second, json=note, headers=signed)).json()["house_note"] == entry
        assert (await client.get(account_path)).status_code == 401
        assert (await client.get(account_path, headers=other)).json()["house_reviews"] == []
        assert (await client.post(archive_path, json={})).status_code == 401
        assert (await client.post(archive_path, json={"query": "ОЖИДАНИЯ"}, headers=other)).json() == {
            "items": [], "next": None,
        }
        archive = (await client.post(archive_path, json={"query": "ОЖИДАНИЯ", "state": "open"},
                                     headers=signed)).raise_for_status()
        assert archive.headers["cache-control"] == "private, no-store"
        assert archive.json()["items"] == [{
            "report_id": report_id, "order_id": order.id, "report_title": "Отношения", "chart_title": "Карта второго человека",
            "house_key": second, "house_number": 7, "theme": "Партнёрство", "initial": entry["initial"], "follow_up": "",
        }]
        library = (await client.get(account_path, headers=signed)).raise_for_status()
        assert library.json()["reports"] == []  # Читалка доступна и ожидает восстановления PDF.
        assert library.json()["house_reviews"] == [{
            "report_id": report_id, "order_id": order.id, "report_title": "Отношения", "chart_title": "Карта второго человека",
            "profile_name": None, "house_key": second, "house_number": 7, "theme": "Партнёрство",
        }]
        assert entry["initial"] not in library.text and entry["revision"] not in library.text
        calendar_path = note_path + second + "/review.ics"
        assert (await client.get(calendar_path, headers=signed)).status_code == 404
        for malformed in ("2026-02-29", "2026-W50-1", 1796784000):
            assert (await client.put(note_path + second, json={**entry, "review_on": malformed}, headers=signed)).status_code == 422
        scheduled = (await client.put(note_path + second, json={**entry, "review_on": "2026-12-11"}, headers=signed)).raise_for_status()
        unscheduled = entry
        entry = scheduled.json()["house_note"]
        assert entry["review_on"] == "2026-12-11" and entry["revision"] != unscheduled["revision"]
        assert (await client.get(calendar_path)).status_code == 401
        assert (await client.get(calendar_path, headers=other)).status_code == 404
        calendar = (await client.get(calendar_path, headers=signed)).raise_for_status()
        assert calendar.headers["cache-control"] == "private, no-store"
        assert "DTSTART;VALUE=DATE:20261211" in calendar.text
        unfolded = calendar.text.replace("\r\n ", "")
        assert f"URL:https://t.me/fixture_astro_bot?start=house_{report_id}_{second}" in unfolded
        assert entry["initial"] not in unfolded
        earlier = (await client.put(note_path + first, json={**note, "review_on": "2026-12-09"}, headers=signed)).raise_for_status().json()["house_note"]
        planned = (await client.get(account_path, headers=signed)).raise_for_status().json()["house_reviews"]
        assert [(item["house_key"], item["review_on"]) for item in planned] == [(first, "2026-12-09"), (second, "2026-12-11")]
        emptied = {"initial": "", "follow_up": "", "revision": earlier["revision"]}
        assert (await client.put(note_path + first, json=emptied, headers=signed)).json()["house_note"] is None
        legacy = {key: value for key, value in entry.items() if key != "review_on"}
        assert (await client.put(note_path + second, json=legacy, headers=signed)).json()["house_note"] == entry
        stale_date = await client.put(note_path + second, json={**unscheduled, "review_on": "2026-12-10"}, headers=signed)
        assert stale_date.status_code == 409 and stale_date.json()["house_note"] == entry
        reminder_url = note_path + second + "/reminder"
        future_day = date.today() + timedelta(days=30)
        future = (await client.put(note_path + second, json={**entry, "review_on": future_day.isoformat()},
                                   headers=signed)).raise_for_status().json()
        assert future["house_reminder"]["available"] and not future["house_reminder"]["enabled"]
        consent = {"review_on": future_day.isoformat(), "enabled": True}
        assert (await client.put(reminder_url, json=consent)).status_code == 401
        assert (await client.put(reminder_url, json=consent, headers=other)).status_code == 404
        subscribed = (await client.put(reminder_url, json=consent, headers=signed)).raise_for_status().json()["house_reminder"]
        assert subscribed["enabled"] and not subscribed["sent"]
        next_day = future_day + timedelta(days=1)
        rescheduled = (await client.put(note_path + second, json={**future["house_note"], "review_on": next_day.isoformat()},
                                        headers=signed)).raise_for_status().json()
        assert not rescheduled["house_reminder"]["enabled"]
        assert (await client.put(reminder_url, json=consent, headers=signed)).status_code == 409
        restored = (await client.put(note_path + second, json={**rescheduled["house_note"], "review_on": future_day.isoformat()},
                                     headers=signed)).raise_for_status().json()
        assert not restored["house_reminder"]["enabled"]
        entry = restored["house_note"]
        updated_note = {**entry, "follow_up": "Срок поняли одинаково."}
        updated_response = (await client.put(note_path + second, json=updated_note, headers=signed)).raise_for_status()
        saved_note = updated_response.json()["house_note"]
        assert saved_note["revision"] != entry["revision"]
        assert saved_note["follow_up"] == updated_note["follow_up"]
        assert saved_note["review_on"] == entry["review_on"]
        assert (await client.put(reminder_url, json=consent, headers=signed)).status_code == 409
        assert (await client.get(calendar_path, headers=signed)).status_code == 404
        stale = await client.put(note_path + second, json={**entry, "follow_up": "Старый черновик"}, headers=signed)
        assert stale.status_code == 409 and stale.json()["house_note"] == saved_note
        assert (await client.get(path, headers=signed)).json()["house_notes"] == {second: saved_note}
        assert (await client.get(account_path, headers=signed)).json()["house_reviews"] == []
        archive = (await client.post(archive_path, json={"query": "ПАРТНЕРСТВО одинаково", "state": "completed"},
                                     headers=signed)).raise_for_status().json()
        assert [item["house_key"] for item in archive["items"]] == [second]
        assert archive["items"][0]["follow_up"] == saved_note["follow_up"]
        assert (await client.post(archive_path, json={"state": "open"}, headers=signed)).json()["items"] == []
        first_response = (await client.put(note_path + first, json=note, headers=signed)).raise_for_status()
        blank = {"initial": "", "follow_up": "", "revision": first_response.json()["house_note"]["revision"]}
        assert (await client.put(note_path + first, json=blank, headers=signed)).json()["house_note"] is None
        assert (await client.get(account_path, headers=signed)).json()["house_reviews"] == []

        reopened = (await client.put(note_path + second, json={**saved_note, "follow_up": ""}, headers=signed)).raise_for_status()
        assert reopened.json()["house_note"]["follow_up"] == ""
        report.chart_data = {**natal, **compare_birth_charts(natal, {**partner, "birth_time": None})}
        await session.commit()
        updated = (await client.get(path, headers=signed)).raise_for_status().json()
        assert updated["charts"][1]["houses"] == []
        assert updated["bookmarks"] == [chapter]
        assert updated["house_notes"] == {}
        assert (await client.post(archive_path, json={}, headers=signed)).json()["items"] == []
        assert (await client.get(account_path, headers=signed)).json()["house_reviews"] == []
        assert (await client.post(archive_path, json={}, headers=signed)).json()["items"] == []
        assert (await client.put(bookmark + second, json={"bookmark": True}, headers=signed)).status_code == 409
        assert (await client.put(note_path + second, json=note, headers=signed)).status_code == 404
        (await client.put(note_path + first, json=note, headers=signed)).raise_for_status()
        assert (await client.get(account_path, headers=signed)).json()["house_reviews"][0]["house_key"] == first
        order.status = "refunded"
        await session.commit()
        assert (await client.get(account_path, headers=signed)).json()["house_reviews"] == []
        assert (await client.put(bookmark + first, json={"bookmark": True}, headers=signed)).status_code == 404
        assert (await client.put(note_path + first, json=note, headers=signed)).status_code == 404


async def test_house_observation_search_pages_visible_notes(session, seeded_bot):
    """Проверяет переход между заказами без пропуска и повторов в результатах."""
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    user = await BotFlowService(session).upsert_user(seeded_bot.id, identity=TelegramUserData(12345))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    natal = report_chart_data(natal_ephemeris({
        "birth_date": "1992-07-10", "birth_city": "Новосибирск", "birth_time": "08:45",
    }))
    visible = []
    for order_status, report_status, quality, count in (
        ("pdf_failed", "pdf_failed", "passed", 7), ("completed", "ready", "passed", 9),
        ("refunded", "ready", "passed", 3), ("completed", "ready", "failed", 3),
    ):
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=user.id, product_id=product.id, amount=product.price, status=order_status,
        )
        report = Report(bot_id=seeded_bot.id, order_id=order.id, user_id=user.id, product_code=product.code,
                        title="Финансы", status=report_status, quality_status=quality,
                        content_text="## Расходы\nСравните похожие недели.", chart_data=natal)
        session.add(report)
        await session.flush()
        keys = [house_reading_key("natal", number) for number in range(1, count + 1)]
        session.add_all(ReportHouseNote(report_id=report.id, house_key=key, initial="Документ", follow_up="Уточнён",
                                        revision="a" * 32) for key in keys)
        if order_status != "refunded" and quality == "passed":
            visible.extend((report.id, key) for key in keys)
    await session.commit()

    async def test_session():
        """Использует только тестовую сессию."""
        yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    url = f"/miniapp/{seeded_bot.id}/house-observations"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        query = {"query": "УТОЧНЕН", "state": "completed"}
        first = (await client.post(url, json=query, headers=signed)).raise_for_status().json()
        second = (await client.post(url, json={**query, "after": first["next"]}, headers=signed)).raise_for_status().json()
        assert len(first["items"]) == 12 and second["next"] is None
        actual = [(item["report_id"], item["house_key"]) for item in first["items"] + second["items"]]
        assert actual == sorted(visible, key=lambda item: (-item[0], item[1]))
        assert (await client.post(url, json={"query": "x" * 121}, headers=signed)).status_code == 422


async def test_chart_archive_finds_aspects_across_reports_and_preserves_mixed_cursor(session, seeded_bot, monkeypatch):
    """Проверяет поиск через несколько порций записей, разные карты и отзыв доступа."""
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "astro_test_bot"
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example.com")
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345))
    other = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890))
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    profile = {"birth_date": "1992-07-10", "birth_city": "Новосибирск", "birth_time": "08:45"}
    natal = report_chart_data(natal_ephemeris(profile))
    snapshot = {**natal, **compare_birth_charts(natal, {**profile, "birth_time": "20:22"})}
    first, partner = chart_review(snapshot)
    scheduled = partner["aspects"][0]
    partner_key = scheduled["key"]

    async def report_for(user, title, *, status="completed", chart_status="ready"):
        """Пишет текст отчёта в изолированном заказе нужного владельца."""
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=user.id, product_id=product.id, amount=product.price, status=status,
        )
        report = Report(bot_id=seeded_bot.id, order_id=order.id, user_id=user.id, product_code=product.code,
                        title=title, status=chart_status, quality_status="passed",
                        content_text="## Наблюдение\nСравни две ситуации.", chart_data=snapshot)
        session.add(report)
        await session.flush()
        return report, order

    report, purchase = await report_for(owner, "Бюджет на двоих", status="pdf_failed", chart_status="pdf_failed")
    keys = [item["key"] for chart in (first, partner) for item in chart["aspects"] if item["key"] != partner_key][:15]
    session.add(ReportAspectNote(report_id=report.id, aspect_key=partner_key, initial="",
                                 follow_up="", review_on=date(2028, 2, 29), revision="a" * 32))
    full_note = "Ёлки и личный договор\n" + "Длинная подробность. " * 10 + "\nСтрока в конце записи."
    session.add_all(
        ReportAspectNote(report_id=report.id, aspect_key=key, initial=full_note if key == keys[0] else "Ёлки и личный договор",
                         follow_up="Проверено", revision="a" * 32)
        for key in keys
    )
    house_key = house_reading_key("partner", 7)
    session.add(ReportHouseNote(report_id=report.id, house_key=house_key, initial="Ёлки и разговор о бюджете",
                                follow_up="", revision="a" * 32))
    session.add(ReportAspectNote(report_id=report.id, aspect_key="f" * 16, initial="Ёлки и договор без карты",
                                 follow_up="", revision="a" * 32))
    for _ in range(4):
        unrelated, _ = await report_for(owner, "Другой отчёт")
        session.add_all(ReportAspectNote(report_id=unrelated.id, aspect_key=key,
                                         initial="Посторонняя тема", follow_up="", revision="a" * 32) for key in keys[:10])
    for user, status in ((owner, "refunded"), (other, "completed")):
        protected, _ = await report_for(user, "Бюджет на двоих", status=status)
        session.add(ReportAspectNote(report_id=protected.id, aspect_key=partner_key,
                                     initial="Чужая запись", follow_up="", revision="a" * 32))
    await session.commit()

    async def test_session():
        """Передаёт изолированную сессию маршруту поиска."""
        yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    guest = {"X-Telegram-Init-Data": signed_init_data(67890)}
    url = f"/miniapp/{seeded_bot.id}/chart-observations"
    archive_path = f"{url}/export.txt"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.post(url, json={})).status_code == 401
        search = {"query": "БЮДЖЕТ"}
        first_page = (await client.post(url, json=search, headers=auth)).raise_for_status()
        assert first_page.headers["cache-control"] == "private, no-store"
        first_result = first_page.json()
        second = (await client.post(url, json={**search, "after": first_result["next"]}, headers=auth)).raise_for_status().json()
        all_items = first_result["items"] + second["items"]
        assert len(first_result["items"]) == 12 and second["next"] is None
        assert [item["key"] for item in all_items] == sorted([*keys, partner_key]) + [house_key]
        assert {item["report_id"] for item in all_items} == {report.id}
        assert "Чужая запись" not in first_page.text and "договор без карты" not in first_page.text
        chosen = next(item for item in all_items if item["key"] == partner_key)
        assert chosen["chart_title"] == "Карта второго человека" and chosen["review_on"] == "2028-02-29"
        terms = {"query": "ЕЛКИ ДОГОВОР", "state": "completed", "kind": "aspect"}
        matches = (await client.post(url, json=terms, headers=auth)).raise_for_status().json()
        assert len(matches["items"]) == 12 and all(item["key"] in keys for item in matches["items"])
        filtered = (await client.post(url, json={**search, "kind": "house", "state": "open"}, headers=auth)).json()
        assert [item["key"] for item in filtered["items"]] == [house_key]
        exported = (await client.post(archive_path, json=terms, headers=auth)).raise_for_status()
        assert exported.headers["cache-control"] == "private, no-store"
        assert exported.headers["content-disposition"] == 'attachment; filename="astro-ai-chart-observations.txt"'
        assert exported.text.count("Итог сверки\nПроверено") == len(keys)
        assert full_note in exported.text and "Ёлки и разговор о бюджете" not in exported.text
        assert f"https://t.me/astro_test_bot?start=aspect_{report.id}_{keys[0]}" in exported.text
        mixed = (await client.post(archive_path, json=search, headers=auth)).raise_for_status().text
        assert f"https://t.me/astro_test_bot?start=house_{report.id}_{house_key}" in mixed
        assert "Дата сверки · 29.02.2028" in mixed and "Карта второго человека" in mixed
        assert "Посторонняя тема" not in mixed and "Чужая запись" not in mixed
        assert (await client.post(archive_path, json=terms)).status_code == 401
        assert (await client.post(archive_path, json=terms, headers=guest)).status_code == 404
        invalid = {"after": {"report_id": report.id, "kind": "house", "key": partner_key}}
        assert (await client.post(url, json=invalid, headers=auth)).status_code == 422
        assert (await client.post(url, json=terms, headers=guest)).json() == {"items": [], "next": None}
        purchase.status = "refunded"
        await session.commit()
        assert (await client.post(url, json=search, headers=auth)).json() == {"items": [], "next": None}
        assert (await client.post(archive_path, json=search, headers=auth)).status_code == 404


async def test_order_history_and_paid_pdf_recovery(session, seeded_bot, monkeypatch, tmp_path):
    """Проверяет статусы, закрытые заказы, доступ владельца и идемпотентную сборку."""
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    other = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id, user_id=owner.id, name="Анна", birth_date=date(1992, 8, 14),
        birth_time=None, birth_city="Новосибирск", timezone="Asia/Novosibirsk",
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    orders = OrderRepository(session)
    rows = {}
    saved_text = "## Денежный стиль\nВ тексте есть <звезда>.\n- Запиши один наблюдаемый результат.\n## Риски\nВыбери одну задачу."
    for status, payment_status, report_status in (
        ("awaiting_payment", "pending", None), ("paid", "succeeded", None), ("completed", "succeeded", "ready"),
        ("pdf_failed", "succeeded", "pdf_failed"), ("refunded", "refunded", "refunded"),
        ("failed_quality_check", "succeeded", "failed_quality_check"),
    ):
        order = await orders.create(bot_id=seeded_bot.id, user_id=owner.id, birth_profile_id=profile.id,
                                    product_id=product.id, amount=Decimal("599"), status=status)
        rows[status] = order.id
        session.add(Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock", status=payment_status))
        if report_status:
            session.add(Report(
                bot_id=seeded_bot.id, order_id=order.id, user_id=owner.id, product_code=product.code,
                title="Финансы", status=report_status, quality_status="passed", content_text=saved_text,
                pdf_file_path=str(tmp_path / "final.pdf") if status == "completed" else None,
                telegram_pdf_delivery="unconfirmed" if status == "completed" else "pending",
                chart_data={"numerology": {"life_path": 7, "formula": "2 + 5 = 7", "months": []},
                            "finance_calendar": {"start_date": "2026-12-01", "end_date": "2026-12-30", "events": [{
                                "local_date": "2026-12-10", "topic": "Расходы", "question": "Что изменилось?",
                            }]}},
            ))
    await orders.create(bot_id=seeded_bot.id, user_id=other.id, product_id=product.id, amount=Decimal("813"))
    await orders.create(bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=Decimal("0"))
    await session.commit()
    issued_pdf = tmp_path / "final.pdf"
    issued_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    pdf = tmp_path / "restored.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    render = AsyncMock(return_value=pdf)
    generate = AsyncMock(side_effect=AssertionError("PDF recovery must use saved text"))
    send = AsyncMock(side_effect=AssertionError("PDF recovery must not send Telegram messages"))
    monkeypatch.setattr(ReportRenderer, "render_pdf", render)
    monkeypatch.setattr(ReportGenerator, "generate", generate)
    monkeypatch.setattr(TelegramDeliveryService, "complete_paid_report", send)

    async def test_session():
        """Передаёт маршрутам сессию с изолированными заказами."""
        yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    path = f"/miniapp/{seeded_bot.id}/orders"
    restore = f"{path}/{rows['pdf_failed']}/restore-pdf"
    signed = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(path)).status_code == 401
        assert (await client.post(restore)).status_code == 401
        assert (await client.post(restore, headers=foreign)).status_code == 404
        response = await client.get(path, headers=signed)
        assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
        history = {item["id"]: item for item in response.json()["orders"]}
        assert set(history) == set(rows.values())
        assert {status: history[order_id]["status"] for status, order_id in rows.items()} == {
            "awaiting_payment": "awaiting_payment", "paid": "preparing", "completed": "ready",
            "pdf_failed": "restore_pdf", "refunded": "refunded", "failed_quality_check": "needs_help",
        }
        assert history[rows["completed"]]["delivery_unconfirmed"] is True
        assert history[rows["completed"]]["reading_report_id"] == history[rows["completed"]]["report_id"]
        selected_url = path + f"?order={rows['completed']}"
        assert (await client.get(selected_url)).status_code == 401
        selected = (await client.get(selected_url, headers=signed)).raise_for_status()
        assert selected.headers["cache-control"] == "private, no-store"
        assert selected.json() == {"orders": [history[rows["completed"]]], "next_before": None}
        assert (await client.get(selected_url, headers=foreign)).json() == {"orders": [], "next_before": None}
        assert (await client.get(path + "?order=2147483648", headers=signed)).status_code == 422
        assert history[rows["refunded"]]["report_id"] is None
        for blocked in ("awaiting_payment", "paid", "refunded", "failed_quality_check"):
            assert history[rows[blocked]]["reading_report_id"] is None
            assert (await client.post(f"{path}/{rows[blocked]}/restore-pdf", headers=signed)).status_code == 409
        report_id = history[rows["pdf_failed"]]["reading_report_id"]
        reading_path = f"/miniapp/{seeded_bot.id}/reports/{report_id}/reading"
        unsigned_reading = await client.get(reading_path)
        assert unsigned_reading.status_code == 401
        assert unsigned_reading.headers["cache-control"] == "private, no-store"
        assert (await client.get(reading_path, headers=foreign)).status_code == 404
        before = (await client.get(reading_path, headers=signed)).raise_for_status()
        assert before.headers["cache-control"] == "private, no-store"
        reading = before.json()
        assert reading["report"]["id"] == report_id and not reading["has_pdf"] and not reading["has_practice"]
        assert not reading["has_live_transits"]
        assert dict(reading["calculation"])["Источник положений"] == (
            "В сохранённом отчёте нет данных об астрономическом расчёте."
        )
        assert reading["charts"] == []
        assert [chapter["heading"] for chapter in reading["chapters"]] == [
            "Денежный стиль", "Риски", "Числа рождения и личные месяцы", "Финансовый календарь на 30 дней",
        ]
        assert reading["chapters"][0]["paragraphs"] == ["В тексте есть <звезда>."]
        assert reading["chapters"][0]["bullets"] == ["Запиши один наблюдаемый результат."]
        assert reading["chapters"][2]["paragraphs"][-1] == "2 + 5 = 7"
        assert reading["chapters"][3]["entries"] == [{
            "heading": "10.12.2026 · Расходы", "paragraphs": [], "question": "Что изменилось?",
            "finance_day": "2026-12-10",
        }]
        assert reading["bookmarks"] == [] and reading["resume_chapter"] is None
        first, risks, numbers, _ = (chapter["key"] for chapter in reading["chapters"])
        assert len({chapter["key"] for chapter in reading["chapters"]}) == 4
        bookmark_path = reading_path + "-bookmarks/"
        mark = {"bookmark": True}
        assert (await client.put(bookmark_path + first, json=mark)).status_code == 401
        assert (await client.put(bookmark_path + first, json=mark, headers=foreign)).status_code == 404
        refunded_report = await session.scalar(select(Report.id).where(Report.order_id == rows["refunded"]))
        open_path = reading_path + "-open"
        assert await session.get(ReportReadingActivity, report_id) is None
        assert (await client.put(open_path)).status_code == 401
        assert (await client.put(open_path, headers=foreign)).status_code == 404
        refunded_open = f"/miniapp/{seeded_bot.id}/reports/{refunded_report}/reading-open"
        assert (await client.put(refunded_open, headers=signed)).status_code == 404
        first_open = await client.put(open_path, headers=signed)
        assert first_open.status_code == 204 and first_open.headers["cache-control"] == "private, no-store"
        activity = await session.get(ReportReadingActivity, report_id, populate_existing=True)
        original_open = activity.first_opened_at
        assert await session.get(ReportReadingPosition, report_id) is None
        assert (await client.put(open_path, headers=signed)).status_code == 204
        assert (await session.get(ReportReadingActivity, report_id, populate_existing=True)).week_return_at is None
        activity.first_opened_at = datetime.now(UTC) - timedelta(days=8)
        await session.commit()
        assert (await client.put(open_path, headers=signed)).status_code == 204
        assert (await session.get(ReportReadingActivity, report_id, populate_existing=True)).week_return_at is None
        activity.first_opened_at = original_open - timedelta(days=3)
        await session.commit()
        assert (await client.put(open_path, headers=signed)).status_code == 204
        repeated = (await session.get(ReportReadingActivity, report_id, populate_existing=True)).week_return_at
        assert timedelta(days=1) <= repeated - activity.first_opened_at <= timedelta(days=7)
        assert (await client.put(open_path, headers=signed)).status_code == 204
        assert (await session.get(ReportReadingActivity, report_id, populate_existing=True)).week_return_at == repeated
        position = reading_path + "-position/"
        assert (await client.put(position + numbers)).status_code == 401
        assert (await client.put(position + numbers, headers=foreign)).status_code == 404
        assert (await client.put(position + "b" * 24, headers=signed)).status_code == 409
        refunded_position = f"/miniapp/{seeded_bot.id}/reports/{refunded_report}/reading-position/{numbers}"
        assert (await client.put(refunded_position, headers=signed)).status_code == 404
        for _ in range(2):
            synced = await client.put(position + numbers, headers=signed)
            assert synced.status_code == 204 and synced.headers["cache-control"] == "private, no-store"
        refunded_url = f"/miniapp/{seeded_bot.id}/reports/{refunded_report}/reading-bookmarks/{first}"
        assert (await client.put(refunded_url, json=mark, headers=signed)).status_code == 404
        assert (await client.put(bookmark_path + first, json={"bookmark": "true"}, headers=signed)).status_code == 422
        assert (await client.put(bookmark_path + "a" * 24, json=mark, headers=signed)).status_code == 409
        saved = await client.put(bookmark_path + numbers, json=mark, headers=signed)
        assert saved.headers["cache-control"] == "private, no-store"
        assert saved.raise_for_status().json()["bookmarks"] == [numbers]
        for _ in range(2):
            assert (await client.put(bookmark_path + first, json=mark, headers=signed)).json()["bookmarks"] == [first, numbers]
        render.assert_not_awaited()
        restored = await client.post(restore, headers=signed)
        assert restored.status_code == 200
        assert restored.json()["report_id"] == report_id
        assert (await client.post(restore, headers=signed)).json() == {"report_id": report_id}
        after = (await client.get(reading_path, headers=signed)).raise_for_status().json()
        assert after["version"] == reading["version"] and after["chapters"] == reading["chapters"] and after["has_pdf"]
        assert after["bookmarks"] == [first, numbers]
        assert after["resume_chapter"] == numbers
        for _ in range(2):
            cleared = await client.put(bookmark_path + first, json={"bookmark": False}, headers=signed)
            assert cleared.raise_for_status().json()["bookmarks"] == [numbers]
        stored = (await client.get(reading_path, headers=signed)).raise_for_status().json()
        assert stored["version"] == reading["version"] and stored["bookmarks"] == [numbers]
        report = await session.get(Report, report_id)
        report.content_text = f"## Раздел перед прежними главами\nНовое вступление.\n{saved_text}"
        await session.commit()
        restructured = (await client.get(reading_path, headers=signed)).raise_for_status().json()
        assert restructured["version"] != reading["version"] and restructured["bookmarks"] == [numbers]
        assert restructured["chapters"][3]["key"] == restructured["resume_chapter"] == numbers
        assert (await client.put(position + risks, headers=signed)).status_code == 204
        report.content_text = saved_text.split("\n## Риски")[0]
        await session.commit()
        assert (await client.get(reading_path, headers=signed)).json()["resume_chapter"] is None
        report.content_text = saved_text
        await session.commit()
        assert (await client.put(position + first, headers=signed)).status_code == 204
        assert (await client.get(reading_path, headers=signed)).json()["resume_chapter"] == first
        download = await client.get(f"/miniapp/{seeded_bot.id}/reports/{report_id}", headers=signed)
        assert download.status_code == 200 and download.content == pdf.read_bytes()
        assert (await client.get(f"/miniapp/{seeded_bot.id}/reports/{report_id}", headers=foreign)).status_code == 404
        history = (await client.get(path, headers=signed)).json()["orders"]
        recovered = next(item for item in history if item["id"] == rows["pdf_failed"])
        assert recovered["status"] == "ready" and recovered["report_id"] == report_id

        issued_pdf.write_bytes(b"")
        issued_report = next(item for item in history if item["id"] == rows["completed"])["report_id"]
        issued_url = f"/miniapp/{seeded_bot.id}/reports/{issued_report}"
        missing = next(item for item in (await client.get(path, headers=signed)).json()["orders"]
                       if item["id"] == rows["completed"])
        assert missing["status"] == "restore_pdf" and missing["reading_report_id"] == issued_report
        assert (await client.get(issued_url, headers=signed)).status_code == 404
        account = (await client.get(f"/miniapp/{seeded_bot.id}/account", headers=signed)).raise_for_status().json()
        card = next(item for item in account["reports"] if item["id"] == issued_report)
        assert not card["ready"] and card["restore_order_id"] == rows["completed"]
        assert not (await client.get(issued_url + "/reading", headers=signed)).json()["has_pdf"]

        restore_issued = f"{path}/{rows['completed']}/restore-pdf"
        render.side_effect = [OSError("runtime storage unavailable"), pdf]
        assert (await client.post(restore_issued, headers=foreign)).status_code == 404
        assert (await client.post(restore_issued, headers=signed)).status_code == 503
        assert (await client.get(issued_url + "/reading", headers=signed)).is_success
        assert (await client.post(restore_issued, headers=signed)).json() == {"report_id": issued_report}
        assert (await client.post(restore_issued, headers=signed)).json() == {"report_id": issued_report}
        assert (await client.get(issued_url, headers=signed)).content == pdf.read_bytes()
        assert (await session.get(Report, issued_report)).telegram_pdf_delivery == "unconfirmed"

        recent = [
            await orders.create(bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=Decimal("599"))
            for _ in range(22)
        ]
        await session.commit()
        first_page = (await client.get(path, headers=signed)).json()
        assert len(first_page["orders"]) == 20
        second_page = (await client.get(path, headers=signed, params={"before": first_page["next_before"]})).json()
        all_ids = [item["id"] for item in first_page["orders"] + second_page["orders"]]
        assert all_ids == sorted([*rows.values(), *(order.id for order in recent)], reverse=True)
        assert second_page["next_before"] is None
    assert render.await_count == 3
    assert all(call.kwargs["content_text"] == saved_text for call in render.await_args_list)
    generate.assert_not_awaited()
    send.assert_not_awaited()
    saved = await session.get(Report, report_id)
    assert saved.telegram_pdf_delivery == "pending"
    payments = (await session.scalars(select(Payment).where(Payment.order_id == saved.order_id))).all()
    assert len(payments) == 1 and payments[0].status == "succeeded"


async def test_reading_queue_is_private_recent_and_keeps_readable_orders_without_pdf(session, seeded_bot):
    """Показывает до трёх актуальных глав владельца, включая отчёт без файла."""
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    other = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой"))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order_repository = OrderRepository(session)

    async def issue(user):
        """Создаёт отчёт с готовым текстом и ещё недоступным PDF."""
        order = await order_repository.create(
            bot_id=seeded_bot.id, user_id=user.id, product_id=product.id, amount=Decimal("599"), status="pdf_failed",
        )
        report = Report(
            bot_id=seeded_bot.id, order_id=order.id, user_id=user.id, product_code=product.code,
            title="Финансовый отчёт", status="pdf_failed", quality_status="passed",
            content_text="## Начало\nПервое пояснение.\n## Практика\nВторое пояснение.",
        )
        session.add(report)
        await session.flush()
        return order, report

    examples = [await issue(owner) for _ in range(4)]
    _, outside = await issue(other)
    await session.commit()

    async def test_session():
        """Передаёт проверке сессию с вымышленными покупками."""
        yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}"
    queue_url = base + "/reading-queue"
    owner_headers = {"X-Telegram-Init-Data": signed_init_data()}
    other_headers = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(queue_url)).status_code == 401
        for _, report in [*examples, (None, outside)]:
            headers = owner_headers if report.user_id == owner.id else other_headers
            url = base + f"/reports/{report.id}/reading"
            reading = (await client.get(url, headers=headers)).raise_for_status().json()
            first, second = [chapter["key"] for chapter in reading["chapters"]]
            assert not reading["has_pdf"]
            assert (await client.put(url + "-position/" + second, headers=headers)).status_code == 204
        rows = (await client.get(queue_url, headers=owner_headers)).raise_for_status()
        assert rows.headers["cache-control"] == "private, no-store"
        assert [item["report_id"] for item in rows.json()["items"]] == [
            report.id for _, report in reversed(examples[1:])
        ]
        foreign = (await client.get(queue_url, headers=other_headers)).json()["items"]
        assert [item["report_id"] for item in foreign] == [outside.id]
        latest_order, latest_report = examples[-1]
        assert rows.json()["items"][0] == {
            "report_id": latest_report.id, "title": latest_report.title, "order_id": latest_order.id,
            "profile_name": None, "chapter": "Практика", "number": 2, "total": 2,
        }
        assert (await client.get(base + "/account", headers=owner_headers)).json()["reports"] == []
        reset_url = base + f"/reports/{latest_report.id}/reading-position/{first}"
        assert (await client.put(reset_url, headers=owner_headers)).status_code == 204
        for position, status in ((2, "refunded"), (1, "cancelled")):
            examples[position][0].status = status
        await session.commit()
        remaining = (await client.get(queue_url, headers=owner_headers)).json()["items"]
        assert [item["report_id"] for item in remaining] == [examples[0][1].id]
