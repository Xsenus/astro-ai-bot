"""Проверяет независимые записи, приватность и защиту от устаревшей версии."""

from datetime import date

import httpx

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.report import Report
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.ephemeris import natal_ephemeris, report_chart_data
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.token_crypto import TokenCrypto
from tests.test_miniapp_checkout import TOKEN, signed_init_data


async def test_miniapp_aspect_notes_are_independent_versioned_and_private(session, seeded_bot, monkeypatch):
    """Сохраняет практики даже для карты без домов и закрывает их после возврата."""
    monkeypatch.setattr(settings, "miniapp_public_url", "https://mini.example")
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    seeded_bot.telegram_username = "astro_test_bot"
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(56789))
    profile = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Анна", "10.07.1992", "08:45", "Новосибирск",
    ))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order = await OrderRepository(session).create(
        bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, amount=product.price, status="completed",
        birth_profile_id=profile.id,
    )
    snapshot = report_chart_data(natal_ephemeris({
        "birth_date": "1992-07-10", "birth_time": "08:45", "birth_city": "Новосибирск",
    }, as_of=date(2026, 12, 3)))
    snapshot["natal"]["positions"].pop("Асцендент")
    for point in snapshot["natal"]["positions"].values():
        point.pop("house", None)
    report = Report(
        bot_id=seeded_bot.id, order_id=order.id, user_id=owner.id, title="Финансы", product_code=product.code,
        status="ready", quality_status="passed", content_text="## Работа\nУпражнение", chart_data=snapshot,
    )
    session.add(report)
    await session.commit()
    app = create_app()

    async def database():
        """Передаёт маршрутам изолированную сессию."""
        yield session

    app.dependency_overrides[get_session] = database
    base = f"/miniapp/{seeded_bot.id}/reports/{report.id}"
    account = f"/miniapp/{seeded_bot.id}/account"
    calendar_path = f"/miniapp/{seeded_bot.id}/calendar/aspect-reviews.ics"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(56789)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        reading = (await client.get(base + "/reading", headers=auth)).raise_for_status().json()
        assert reading["aspect_notes"] == {} and reading["house_notes"] == {}
        assert reading["has_positions_csv"]
        export = (await client.get(base + "/positions.csv", headers=auth)).raise_for_status()
        assert export.headers["cache-control"] == "private, no-store"
        assert export.headers["content-disposition"] == f'attachment; filename="astro-report-{report.id}-positions.csv"'
        assert export.content.startswith(b"\xef\xbb\xbf") and "Astronomy Engine" in export.text
        assert (await client.get(base + "/positions.csv")).status_code == 401
        assert (await client.get(base + "/positions.csv", headers=other)).status_code == 404
        chart, = reading["charts"]
        assert not chart["houses"]
        first, second = (item["key"] for item in chart["aspects"][:2])
        first_path, second_path = (base + "/reading-aspect-notes/" + key for key in (first, second))
        plan = {"initial": "Сравнил время двух задач.", "review_on": "2028-02-29", "follow_up": "", "revision": None}
        assert (await client.put(first_path, json=plan)).status_code == 401
        assert (await client.put(first_path, headers=other, json=plan)).status_code == 404
        assert (await client.put(base + "/reading-aspect-notes/" + "f" * 16, headers=auth, json=plan)).status_code == 404
        for invalid in ({"initial": "Личная запись\0"}, {"review_on": "2027-02-29"}):
            assert (await client.put(first_path, headers=auth, json={**plan, **invalid})).status_code == 422
        created = (await client.put(first_path, headers=auth, json=plan)).raise_for_status()
        note = created.json()["aspect_note"]
        review = created.json()["aspect_review"]
        assert review == {
            "report_id": report.id, "report_title": report.title, "aspect_key": first,
            "profile_id": profile.id,
            "chart_title": "Карта рождения", "next_review_on": "2028-02-29",
            "next_title": f"{chart['aspects'][0]['first']} и {chart['aspects'][0]['second']} · {chart['aspects'][0]['type']}",
        }
        assert (await client.get(account)).status_code == 401
        assert (await client.get(account, headers=other)).raise_for_status().json()["aspect_reviews"] == []
        library = (await client.get(account, headers=auth)).raise_for_status()
        assert library.json()["aspect_reviews"] == [review] and library.json()["reports"] == []
        assert plan["initial"] not in library.text
        calendar = (await client.get(calendar_path, headers=auth)).raise_for_status()
        assert calendar.headers["cache-control"] == "private, no-store"
        assert calendar.headers["content-disposition"] == 'attachment; filename="astro-ai-aspect-reviews.ics"'
        lines = calendar.text.replace("\r\n ", "").splitlines()
        assert "DTSTART;VALUE=DATE:20280229" in lines
        assert f"URL:https://t.me/astro_test_bot?start=aspect_{report.id}_{first}" in lines
        assert plan["initial"] not in calendar.text
        assert (await client.get(calendar_path)).status_code == 401
        assert (await client.get(calendar_path, headers=other)).status_code == 404
        assert (await client.get(f"{calendar_path}?aspect={first}", headers=auth)).status_code == 422
        event_path = f"{calendar_path}?report_id={report.id}&aspect={first}"
        first_uid, = (line for line in lines if line.startswith("UID:"))
        assert created.headers["cache-control"] == "private, no-store"
        assert note["review_on"] == "2028-02-29" and note["initial"] == plan["initial"]
        reminder_path = first_path + "/reminder"
        consent = {"review_on": plan["review_on"], "enabled": True}
        assert (await client.put(reminder_path, json=consent)).status_code == 401
        assert (await client.put(reminder_path, headers=other, json=consent)).status_code == 404
        assert (await client.put(reminder_path, headers=auth, json={**consent, "review_on": "2028-02-28"})).status_code == 409
        opted_in = (await client.put(reminder_path, headers=auth, json=consent)).raise_for_status()
        assert opted_in.headers["cache-control"] == "private, no-store"
        assert opted_in.json()["aspect_reminder"]["enabled"]
        reread = (await client.get(base + "/reading", headers=auth)).raise_for_status().json()
        assert reread["aspect_reminders"][first]["enabled"]
        replay = (await client.put(first_path, headers=auth, json=plan)).raise_for_status().json()
        assert replay["aspect_note"] == note
        distinct = (await client.put(second_path, headers=auth, json={
            **plan, "initial": "", "review_on": "2027-02-28",
        })).raise_for_status().json()["aspect_note"]
        queue = (await client.get(account, headers=auth)).raise_for_status().json()["aspect_reviews"]
        assert [entry["aspect_key"] for entry in queue] == [second, first]
        both = (await client.get(calendar_path, headers=auth)).raise_for_status().text
        assert both.count("BEGIN:VEVENT") == 2
        assert both.index("DTSTART;VALUE=DATE:20270228") < both.index("DTSTART;VALUE=DATE:20280229")
        conflict = await client.put(first_path, headers=auth, json={**plan, "follow_up": "Устаревший итог."})
        assert conflict.status_code == 409 and conflict.json()["aspect_note"] == note
        rescheduled = (await client.put(first_path, headers=auth, json={
            **note, "review_on": "2028-03-01",
        })).raise_for_status().json()["aspect_note"]
        reread = (await client.get(base + "/reading", headers=auth)).raise_for_status().json()
        assert not reread["aspect_reminders"][first]["enabled"]
        assert (await client.put(reminder_path, headers=auth, json=consent)).status_code == 409
        selected = (await client.get(event_path, headers=auth)).raise_for_status().text.replace("\r\n ", "")
        assert selected.count("BEGIN:VEVENT") == 1
        assert first_uid in selected and "DTSTART;VALUE=DATE:20280301" in selected
        result = (await client.put(first_path, headers=auth, json={
            **rescheduled, "follow_up": "Задача заняла меньше времени.",
        })).raise_for_status().json()
        saved = result["aspect_note"]
        assert result["aspect_review"] is None
        assert (await client.get(account, headers=auth)).json()["aspect_reviews"] == queue[:1]
        assert (await client.get(event_path, headers=auth)).status_code == 404
        reading = (await client.get(base + "/reading", headers=auth)).raise_for_status().json()
        assert reading["aspect_notes"] == {first: saved, second: distinct}
        assert reading["house_notes"] == {}
        assert (await client.put(first_path, headers=auth, json={
            **saved, "initial": "", "follow_up": "", "review_on": None,
        })).json()["aspect_note"] is None
        reading = (await client.get(base + "/reading", headers=auth)).raise_for_status().json()
        assert reading["aspect_notes"] == {second: distinct}
        cleared = (await client.put(second_path, headers=auth, json={
            **distinct, "initial": "Сохранил первое действие", "review_on": None,
        })).raise_for_status().json()
        assert cleared["aspect_note"]["initial"] and cleared["aspect_review"] is None
        assert (await client.get(account, headers=auth)).json()["aspect_reviews"] == []
        assert (await client.get(calendar_path, headers=auth)).status_code == 404
        distinct = (await client.put(second_path, headers=auth, json={
            **cleared["aspect_note"], "review_on": distinct["review_on"],
        })).raise_for_status().json()["aspect_note"]
        order.status = "refunded"
        await session.commit()
        assert (await client.get(account, headers=auth)).json()["aspect_reviews"] == []
        assert (await client.get(calendar_path, headers=auth)).status_code == 404
        assert (await client.get(base + "/reading", headers=auth)).status_code == 404
        assert (await client.get(base + "/positions.csv", headers=auth)).status_code == 404
        assert (await client.put(second_path, headers=auth, json=distinct)).status_code == 404
