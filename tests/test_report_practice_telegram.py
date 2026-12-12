"""Проверяет, как одна тестовая покупка открывает общий план в чате и Mini App."""

from datetime import UTC, date, datetime, timedelta
from itertools import count
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.payment import Payment
from app.models.report_practice import ReportPracticeProgress
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.transit_calendar import build_finance_calendar
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.processing import PaymentProcessingService
from app.services.reports.interactive_practice import add_practice_month_continuation, interactive_practice, practice_payload
from app.services.reports.month_journal import report_months
from app.services.reports.practice_links import month_report_callback
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryResult, TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data


async def test_paid_weekly_practice_in_telegram_and_miniapp(session, seeded_bot, tmp_path, monkeypatch):
    """Проходит оплату дважды, одну выдачу PDF и общую работу с неделей."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr("app.services.astro.ephemeris.build_finance_calendar",
                        lambda chart, *, day, zone: build_finance_calendar(chart, day=date(2026, 12, 1), zone=zone))
    monkeypatch.setattr("app.services.reports.finance_calendar.utc_now", lambda: datetime(2026, 12, 6, tzinfo=UTC))
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    sent = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_document", sent)
    seeded_bot.telegram_username = "astro_fixture_bot"
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Чужой аккаунт"))
    profile = await flow.create_birth_profile(
        seeded_bot.id, owner.id, BirthProfileInput("Анна", "10.07.1992", "08:45", "Новосибирск"),
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order = await OrderRepository(session).create(
        bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, birth_profile_id=profile.id,
        amount=product.price, currency=product.currency, status="awaiting_payment",
    )
    payment = Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock",
                      provider_payment_id="native-practice-checkout", status="pending")
    session.add(payment)
    await session.flush()
    processing = PaymentProcessingService(session)
    with monkeypatch.context() as miniapp_enabled:
        miniapp_enabled.setattr(settings, "miniapp_public_url", "https://mini.example")
        first = await processing.succeed_mock_payment(payment_id=payment.id)
    second = await processing.succeed_mock_payment(payment_id=payment.id)
    report = first.report
    await session.commit()
    assert first.sent_to_telegram and second.already_succeeded and second.report.id == report.id
    sent.assert_awaited_once()
    pdf = Path(report.pdf_file_path)
    original_pdf = pdf.read_bytes()
    assert original_pdf.startswith(b"%PDF")
    html = pdf.with_suffix(".html").read_text(encoding="utf-8")
    assert f"https://t.me/astro_fixture_bot?start=plan_{report.id}" in html
    steps = report.chart_data["practice_plan"]
    assert 'href="#report-practice-week-1"' in html
    assert steps[0]["result"] in html.split('class="first-practice"', 1)[1].split("</aside>", 1)[0]
    assert all(f"https://t.me/astro_fixture_bot?start=plan_{report.id}_w{week}" in html for week in range(1, 5))
    plan_button = sent.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert plan_button.callback_data == f"rplan:{report.id}" and plan_button.web_app is None
    reader_button = next(button for row in sent.await_args.kwargs["reply_markup"].inline_keyboard
                         for button in row if button.text == "Читать отчёт в Mini App")
    assert reader_button.web_app.url == f"https://mini.example/miniapp/{report.bot_id}?view=library&report={report.id}&section=reading"
    finance_button = next(button for row in sent.await_args.kwargs["reply_markup"].inline_keyboard
                          for button in row if button.text == "Финансовые даты")

    transport = DryRunTelegramSession()
    calls = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", calls)
    bot = Bot(token=TOKEN, session=transport)
    maker = async_sessionmaker(session.bind, expire_on_commit=False)
    dispatcher = BotManager(maker)._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(value, *, callback=False, actor=12345, group=False):
        """Передаёт команду, кнопку или запись через настоящий диспетчер."""
        number = next(serial)
        user = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": number, "date": int(datetime.now(UTC).timestamp()), "from": user,
                   "chat": {"id": -123 if group else actor, "type": "group" if group else "private"},
                   "text": "Кнопка" if callback else value}
        data = {"update_id": number}
        if callback:
            data["callback_query"] = {"id": str(number), "from": user, "message": message,
                                      "chat_instance": "weekly-practice-test", "data": value}
        else:
            data["message"] = message
        await dispatcher.feed_update(bot, Update.model_validate(data, context={"bot": bot}))
        return calls.await_args.args[1]

    def action(message, label):
        """Находит кнопку в отправленной карточке упражнения."""
        return next(button.callback_data for row in message.reply_markup.inline_keyboard
                    for button in row if button.text == label)

    try:
        opened = await feed(plan_button.callback_data, callback=True)
        assert "Неделя 1" in opened.text and report.chart_data["practice_plan"][0]["action"] in opened.text
        assert all(button.web_app is None for row in opened.reply_markup.inline_keyboard for button in row)
        assert await session.get(ReportPracticeProgress, report.id) is None
        assert (await feed(plan_button.callback_data, callback=True, actor=67890)).show_alert
        assert (await feed(plan_button.callback_data, callback=True, group=True)).show_alert
        done_action = action(opened, "Отметить выполнение")
        done = await feed(done_action, callback=True)
        assert "Выполнено 1 из 4" in done.text
        assert "Выполнено 1 из 4" in (await feed(done_action, callback=True)).text
        assert "Неделя 2" in (await feed(f"/start plan_{report.id}")).text
        assert "Выполнено 0 из 4" in (await feed(action(done, "Вернуть неделю в работу"), callback=True)).text
        first_week = f"rplan:{report.id}:1"
        opened = await feed(first_week, callback=True)
        await feed(action(opened, "Записать итог"), callback=True)
        stored = "Сравнила расходы за две недели."
        noted = await feed(stored)
        assert stored not in noted.text
        read_action = action(noted, "Показать мой итог")
        shown = await feed(read_action, callback=True)
        assert stored in shown.text and shown.protect_content and shown.link_preview_options.is_disabled
        assert (await feed(read_action, callback=True, actor=67890)).show_alert
        second_week = await feed(f"rplan:{report.id}:2", callback=True)
        previous_action = action(second_week, "Предыдущая запись · неделя 1")
        assert len(previous_action.encode()) <= 64 and stored not in second_week.text
        recalled = await feed(previous_action, callback=True)
        assert stored in recalled.text and "пригодится сейчас" in recalled.text
        assert recalled.protect_content and recalled.link_preview_options.is_disabled
        assert "Неделя 2" in (await feed(action(recalled, "К неделе 2"), callback=True)).text
        assert (await feed(previous_action, callback=True, actor=67890)).show_alert
        assert (await feed(previous_action, callback=True, group=True)).show_alert

        app = create_app()

        async def fixture_session():
            """Выдаёт Mini App сессию той же тестовой БД."""
            yield session

        app.dependency_overrides[get_session] = fixture_session
        path = f"/miniapp/{seeded_bot.id}/reports/{report.id}/practice"
        auth = {"X-Telegram-Init-Data": signed_init_data()}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
            plan = (await client.get(path, headers=auth)).raise_for_status().json()
            assert plan["telegram_week_links"] == {
                str(week): f"https://t.me/astro_fixture_bot?start=plan_{report.id}_w{week}" for week in range(1, 5)
            }
            assert (await client.get(path, headers={"X-Telegram-Init-Data": signed_init_data(67890)})).status_code == 404
            reading_path = path.removesuffix("practice") + "reading"
            reading = (await client.get(reading_path, headers=auth)).raise_for_status().json()
            chapter = next(chapter for chapter in reading["chapters"] if chapter["heading"] == "План на четыре недели")
            assert reading["has_practice"] and [entry["practice_week"] for entry in chapter["entries"]] == [1, 2, 3, 4]
            for PDF_step, reader_step, week in zip(steps, chapter["entries"], plan["weeks"], strict=True):
                assert reader_step["paragraphs"] == [PDF_step["action"]] == [week["action"]]
                assert reader_step["formula"] == week.get("basis")
                assert reader_step["question"] == f"Что записать · {week['result']}"
            assert stored not in str(chapter)
            with monkeypatch.context() as miniapp_enabled:
                miniapp_enabled.setattr(settings, "miniapp_public_url", "https://mini.example")
                selected = await feed(f"/start plan_{report.id}_w3")
                assert "Неделя 3" in selected.text
                switch = next(button for row in selected.reply_markup.inline_keyboard for button in row if button.web_app)
                assert switch.web_app.url == f"https://mini.example/miniapp/{report.bot_id}?view=library&report={report.id}&week=3"
                history = await feed("/my_reports")
                reopened = next(button for row in history.reply_markup.inline_keyboard for button in row
                                if button.text == f"Читать отчёт #{report.id}")
                assert reopened.web_app.url == reader_button.web_app.url
            entry = plan["weeks"][0]["entry"]
            assert entry["text"] == stored and plan["summary"]["completed"] == 0
            assert [week["previous_result_week"] for week in plan["weeks"]] == [None, 1, 1, 1]
            await feed(action(noted, "Изменить итог"), callback=True)
            replacement = "Сохранила уточнение из Mini App."
            (await client.put(f"{path}/1/result", headers=auth,
                              json={"text": replacement, "plan_key": plan["plan_key"], "revision": entry["revision"]})).raise_for_status()
            conflict = await feed("Эта запись уже устарела.")
            assert "изменилась в другом окне" in conflict.text
            assert replacement in (await feed(read_action, callback=True)).text
            assert replacement in (await feed(previous_action, callback=True)).text
            (await client.put(path, headers=auth, json={"plan_key": plan["plan_key"], "day": "2026-12-01"})).raise_for_status()
            calendar = (await client.get(path + "-calendar.ics?week=2", headers=auth)).raise_for_status().text
            assert f"https://t.me/astro_fixture_bot?start=plan_{report.id}_w2" in calendar
            reminder_link = await feed(f"/start plan_{report.id}_w2")
            assert "Неделя 2" in reminder_link.text and "Сверка · 14.12.2026" in reminder_link.text
            assert replacement not in calendar and "Анна" not in calendar
            finance = (await client.get(path, headers=auth)).raise_for_status().json()["finance_calendar"]
            item = finance["events"][0]
            year_day = item["day"].replace("-", "")
            locator = f"plan_{report.id}_fin_{year_day}"
            assert f"https://t.me/astro_fixture_bot?start={locator}" in html
            assert "Финансовые даты недоступны" in (await feed(f"/start {locator}", actor=67890)).text
            assert "личном чате" in (await feed(f"/start {locator}", group=True)).text
            card = await feed(f"/start {locator}")
            assert item["question"] in card.text and item["measure"] in card.text
            moment = item["transit_details"]
            assert moment["label"] in card.text and moment["longitude_note"] in card.text
            assert f"{moment['clock']} ({moment['offset']})" in card.text and moment["longitude_note"] in html
            assert all(button.text != "Сверить угол" for row in card.reply_markup.inline_keyboard for button in row)
            with monkeypatch.context() as miniapp_enabled:
                miniapp_enabled.setattr(settings, "miniapp_public_url", "https://mini.example")
                card_with_app = await feed(f"/start {locator}")
                comparison_button = next(button for row in card_with_app.reply_markup.inline_keyboard for button in row
                                         if button.text == "Сверить угол")
                assert comparison_button.web_app.url.endswith("?" + moment["comparison_query"])
            assert "Сверить угол" in html
            reading = (await client.get(path.replace("/practice", "/reading"), headers=auth)).raise_for_status().json()
            chapter = next(chapter for chapter in reading["chapters"] if chapter["heading"] == "Финансовый календарь на 30 дней")
            assert chapter["entries"][0]["finance_day"] == item["day"]
            assert chapter["entries"][0]["transit_details"] == moment
            missing = await feed(f"/start plan_{report.id}_fin_21000101")
            assert "Этой даты нет" in missing.text
            dates = await feed(action(card, "Все финансовые даты"), callback=True)
            assert "Финансовые даты" in dates.text
            assert (await feed(finance_button.callback_data, callback=True)).text == dates.text
            current_action = action(dates, "Ближайшие 30 дней")
            current_url = path + "/finance-current"
            assert (await feed(current_action, callback=True, actor=67890)).show_alert
            assert (await feed(current_action, callback=True, group=True)).show_alert
            assert (await client.get(current_url)).status_code == 401
            foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
            assert (await client.get(current_url, headers=foreign)).status_code == 404
            prior_plan = (await client.get(path, headers=auth)).raise_for_status().json()
            current_api = (await client.get(current_url, headers=auth)).raise_for_status()
            assert current_api.headers["cache-control"] == "private, no-store"
            assert prior_plan["finance_current_available"]
            current_chat = await feed(current_action, callback=True)
            current = current_api.json()
            assert "Ближайшие 30 дней" in current_chat.text and current["timezone"] in current_chat.text
            assert all(event["question"] in current_chat.text for event in current["events"])
            assert replacement not in current_chat.text
            current_download = action(current_chat, "Скачать период (.ics)")
            export_url = path + f"-calendar.ics?period=finance-current&day={current['start_date']}"
            assert (await feed(current_download, callback=True, actor=67890)).show_alert
            assert (await feed(current_download, callback=True, group=True)).show_alert
            assert (await client.get(export_url, headers=foreign)).status_code == 404
            current_file = (await feed(current_download, callback=True)).document
            response = (await client.get(export_url, headers=auth)).raise_for_status()
            assert current_file.filename == "astro-ai-finance-next-30-days.ics"
            assert current_file.data == response.content
            assert response.headers["cache-control"] == "private, no-store"
            assert [line for line in response.text.splitlines() if line.startswith("DTSTART")] == [
                "DTSTART;VALUE=DATE:" + event["day"].replace("-", "") for event in current["events"]
            ]
            assert replacement not in response.text and "Анна" not in response.text
            link = next(
                line.removeprefix("URL:") for line in response.text.replace("\r\n ", "").splitlines()
                if line.startswith("URL:") and "_finc_" in line
            )
            locator_current = link.split("?start=", 1)[1]
            selected = date.fromisoformat(locator_current.rsplit("_", 1)[1]).isoformat()
            exercise = next(event for event in current["events"] if event["day"] == selected)
            with monkeypatch.context() as clock:
                clock.setattr("app.services.reports.finance_calendar.utc_now", lambda: datetime(2027, 2, 3, tzinfo=UTC))
                clock.setattr(settings, "miniapp_public_url", "https://mini.example")
                past = await feed(f"/start {locator_current}")
                assert "Финансовое упражнение" in past.text and exercise["question"] in past.text
                assert current["events"][0]["question"] not in past.text
                buttons = {button.text: button.web_app.url for row in past.reply_markup.inline_keyboard
                           for button in row if button.web_app}
                mini = buttons["Открыть в Mini App"]
                assert mini.endswith(f"&section=finance-current&finance_from={current['start_date']}&finance_day={selected}")
                assert buttons["Сверить угол"].endswith("?" + exercise["transit_details"]["comparison_query"])
                historic = await client.get(current_url, params={"start_on": current["start_date"]}, headers=auth)
                assert historic.raise_for_status().json() == current
                assert (await client.get(current_url, headers=auth)).json()["start_date"] == "2027-02-03"
                assert "недоступны" in (await feed(f"/start {locator_current}", actor=67890)).text
                assert "личном чате" in (await feed(f"/start {locator_current}", group=True)).text
                missing_current = f"{locator_current.rsplit('_', 1)[0]}_20261207"
                assert "Упражнение с этой датой недоступно" in (await feed(f"/start {missing_current}")).text
                date_note_button = action(past, "Записать итог")
                assert (await feed(date_note_button, callback=True, actor=67890)).show_alert
                assert (await feed(date_note_button, callback=True, group=True)).show_alert
                assert exercise["question"] in (await feed(date_note_button, callback=True)).text
                recorded = await feed("Сравнила две недели. Один расход повторяется.")
                assert "Один расход повторяется." in recorded.text and recorded.protect_content
                later = (await client.get(current_url, headers=auth)).raise_for_status().json()
                assert later["note_history"] == [{
                    "day": selected, "topic": exercise["topic"], "start_on": current["start_date"],
                }]
                agenda = await feed(current_action, callback=True)
                archive_action = action(agenda, "Скачать итоги (.txt)")
                assert (await feed(archive_action, callback=True, actor=67890)).show_alert
                assert (await feed(archive_action, callback=True, group=True)).show_alert
                archive_url = path + "-results.txt"
                assert (await client.get(archive_url)).status_code == 401
                assert (await client.get(archive_url, headers=foreign)).status_code == 404
                initial_export = (await client.get(archive_url, headers=auth)).raise_for_status()
                assert initial_export.headers["cache-control"] == "private, no-store"
                assert "Итоги финансового календаря" in initial_export.text
                assert "Один расход повторяется." in initial_export.text
                result_document = (await feed(archive_action, callback=True)).document
                assert result_document.filename == "astro-ai-practice-results.txt"
                assert result_document.data == initial_export.content
                archived_button = next(
                    button.callback_data for row in agenda.reply_markup.inline_keyboard
                    for button in row if button.text.startswith("Мой итог · ")
                )
                assert "Один расход повторяется." in (await feed(archived_button, callback=True)).text
                note_url = f"{current_url}/{selected}"
                initial = (await client.get(current_url, params={"start_on": current["start_date"]}, headers=auth)).json()
                saved_note = next(event["note"] for event in initial["events"] if event["day"] == selected)
                payload = {"start_on": current["start_date"], "text": "Уточнила результаты.",
                           "revision": saved_note["revision"]}
                assert (await client.put(note_url, headers=foreign, json=payload)).status_code == 404
                assert (await client.put(f"{current_url}/2026-12-07", headers=auth, json=payload)).status_code == 404
                published_date = next(event["day"] for event in current["events"] if event["published"])
                assert (await client.put(f"{current_url}/{published_date}", headers=auth, json=payload)).status_code == 404
                edited = (await client.put(note_url, headers=auth, json=payload)).raise_for_status().json()["note"]
                assert edited["text"] == payload["text"]
                stale = await client.put(note_url, headers=auth, json={**payload, "text": "Чужой черновик."})
                assert stale.status_code == 409 and stale.json()["finance_note"] == edited
                assert "Уточнила результаты." in (await feed(f"/start {locator_current}")).text
                assert (await client.get(export_url, headers=auth)).content == current_file.data
                for start_on, other_day, other_note in (
                    ("2027-01-01", "2027-01-20", "Согласовала сроки в письме."),
                    ("2027-03-01", "2027-03-13", "Договорились о критерии заранее."),
                ):
                    assert (await client.put(f"{current_url}/{other_day}", headers=auth, json={
                        "start_on": start_on, "text": other_note, "revision": None,
                    })).status_code == 200
                january = (await client.get(current_url, headers=auth, params={"start_on": "2027-01-01"})).raise_for_status()
                january_event = next(event for event in january.json()["events"] if event["day"] == "2027-01-20")
                assert january_event["previous_note"]["day"] == selected
                assert january_event["previous_note"]["text"] == "Уточнила результаты."
                assert "Договорились о критерии заранее." not in january.text
                current_january = await feed(f"/start plan_{report.id}_finc_20270101_20270120")
                assert "Уточнила результаты." not in current_january.text
                previous_button = action(current_january, "Сравнить с прошлым итогом")
                assert (await feed(previous_button, callback=True, actor=67890)).show_alert
                assert (await feed(previous_button, callback=True, group=True)).show_alert
                previous_chat = await feed(previous_button, callback=True)
                assert previous_chat.protect_content and "Уточнила результаты." in previous_chat.text
                assert previous_chat.link_preview_options.is_disabled
                assert "Что повторишь из прошлой попытки?" in previous_chat.text
                assert action(previous_chat, "Изменить итог") == previous_button.removesuffix(":previous")
                comparison_url = path + "/finance-compare"
                pair = {"topic": exercise["topic"], "first": selected, "second": "2027-01-20"}
                assert (await client.get(comparison_url, headers=foreign, params=pair)).status_code == 404
                chosen = (await client.get(comparison_url, headers=auth, params=pair)).raise_for_status()
                assert chosen.headers["cache-control"] == "private, no-store"
                assert [note["text"] for note in chosen.json()["entries"]] == [
                    "Уточнила результаты.", "Согласовала сроки в письме.",
                ]
                assert (await client.get(comparison_url, headers=auth,
                                         params={**pair, "second": selected})).status_code == 422
                assert (await client.get(comparison_url, headers=auth,
                                         params={**pair, "topic": "Расходы"})).status_code == 404
                compared_button = action(await feed(current_action, callback=True), f"Сравнить · {exercise['topic']}")
                assert (await feed(compared_button, callback=True, actor=67890)).show_alert
                assert (await feed(compared_button, callback=True, group=True)).show_alert
                compared_chat = await feed(compared_button, callback=True)
                assert "Согласовала сроки в письме." in compared_chat.text
                assert "Договорились о критерии заранее." in compared_chat.text and compared_chat.protect_content
                assert "Уточнила результаты." not in compared_chat.text
                opened_first = action(compared_chat, "Открыть итог за 20.01.2027")
                assert "Согласовала сроки в письме." in (await feed(opened_first, callback=True)).text
            assert (await client.get(path, headers=auth)).json() == prior_plan
            assert pdf.read_bytes() == original_pdf
            export = action(dates, "Скачать даты (.ics)")
            assert (await feed(export, callback=True, actor=67890)).show_alert
            assert (await feed(export, callback=True, group=True)).show_alert
            attachment = (await feed(export, callback=True)).document
            web_export = await client.get(path + "-calendar.ics?period=finance", headers=auth)
            assert attachment.filename == "astro-ai-finance-dates.ics" and attachment.data == web_export.content
            assert locator in attachment.data.decode().replace("\r\n ", "")
            assert "Анна" not in attachment.data.decode() and replacement not in attachment.data.decode()

            note_action = action(card, "Записать наблюдение")
            assert (await feed(note_action, callback=True, actor=67890)).show_alert
            week = item["week"]
            prompt = await feed(note_action, callback=True)
            assert item["question"] in prompt.text
            draft = (await client.get(path, headers=auth)).raise_for_status().json()
            before = draft["weeks"][week - 1]["entry"]
            preserved = "Проверила постоянные расходы из Mini App."
            (await client.put(f"{path}/{week}/result", headers=auth,
                              json={"text": preserved, "plan_key": draft["plan_key"],
                                    "revision": before["revision"] if before else None})).raise_for_status()
            assert "изменилась в другом окне" in (await feed("Запись из устаревшего черновика.")).text
            await feed(note_action, callback=True)
            assert "символов" in (await feed("а" * 600)).text
            observation = "Сумма за неделю 810 ₽. Сравню с прошлой неделей."
            await feed(observation)
            updated = (await client.get(path, headers=auth)).raise_for_status().json()
            saved = updated["weeks"][week - 1]["entry"]["text"]
            assert saved.startswith(preserved) and item["note_marker"] in saved and observation in saved
            assert updated["finance_calendar"]["events"][0]["recorded"]
            combined = (await client.get(archive_url, headers=auth)).raise_for_status().text
            assert observation in combined and "Уточнила результаты." in combined
            assert "Один расход повторяется." not in combined
            assert combined.index("Уточнила результаты.") < combined.index("Согласовала сроки в письме.")
            assert combined.index("Согласовала сроки в письме.") < combined.index("Договорились о критерии заранее.")
            removed = (await client.put(note_url, headers=auth, json={
                **payload, "text": "", "revision": edited["revision"],
            })).raise_for_status().json()
            assert removed["note"] is None and removed["previous_notes"][selected] is None
            assert (await feed(previous_button, callback=True)).show_alert
            assert updated["starts_on"] == draft["starts_on"] and updated["summary"]["completed"] == 0
            assert (await feed(note_action, callback=True)).show_alert
            card = await feed(f"/start {locator}")
            assert observation not in card.text
            shown = await feed(action(card, "Показать мой итог"), callback=True)
            assert observation in shown.text and shown.protect_content and shown.link_preview_options.is_disabled
            start = datetime.now(UTC).date()
            current = (await client.put(path, headers=auth, json={
                "plan_key": plan["plan_key"], "day": start.isoformat(),
            })).raise_for_status().json()
            assert "month_continuation" not in current
            last_day = start + timedelta(days=27)
            closing = datetime(last_day.year, last_day.month, last_day.day, 17, tzinfo=UTC)
            before_end = await add_practice_month_continuation(session, report, current, now=closing - timedelta(seconds=1))
            assert "month_continuation" not in before_end
            after_end = await add_practice_month_continuation(session, report, current, now=closing)
            assert after_end["month_continuation"]["period"]
            for number in range(1, 5):
                current = (await client.put(f"{path}/{number}", headers=auth, json={
                    "plan_key": plan["plan_key"], "completed": True,
                })).raise_for_status().json()
            months = report_months(report)
            period = current["month_continuation"]["period"]
            index = [month["period"] for month in months].index(period)
            assert current["month_continuation"]["action"] == months[index]["action"]
            review = await feed(f"rreview:{report.id}", callback=True)
            monthly_button = action(review, "Открыть личный месяц")
            assert monthly_button == month_report_callback(report.id, period)
            assert (await feed(monthly_button, callback=True, actor=67890)).show_alert
            month_card = await feed(monthly_button, callback=True)
            assert months[index]["questions"][0] in month_card.text
            journal = f"/miniapp/{seeded_bot.id}/reports/{report.id}/months/{period}"
            (await client.put(journal, headers=auth, json={
                "revision": None, "text": "Повторю наблюдение в этом месяце.",
            })).raise_for_status()
            continued = (await client.get(path, headers=auth)).raise_for_status().json()
            assert continued["month_continuation"]["period"] == months[index + 1]["period"]
            assert continued["weeks"][week - 1]["entry"]["text"] == saved

            ongoing = await session.get(ReportPracticeProgress, report.id, populate_existing=True)
            view = interactive_practice(report, ongoing, paired=False)
            after_year = date.fromisoformat(months[-1]["period"] + "-01") + timedelta(days=32)
            archived = await add_practice_month_continuation(
                session, report, practice_payload(view, ongoing),
                now=datetime(after_year.year, after_year.month, after_year.day, tzinfo=UTC),
            )
            assert archived["month_continuation"] == {"period": None, "paired": False}
            chart = report.chart_data
            steps = chart["practice_plan"]
            report.chart_data = {**chart, "practice_plan": [{**steps[0], "title": "Уточнённая практика"}, *steps[1:]]}
            await session.commit()
            stale = await feed(done_action, callback=True)
            assert stale.show_alert and "План обновился" in stale.text
            assert "Уточнённая практика" in (await feed(first_week, callback=True)).text
            order.status = "awaiting_payment"
            await session.commit()
            assert (await feed(first_week, callback=True)).show_alert
            assert (await client.get(path, headers=auth)).status_code == 404
            order.status = "refunded"
            await session.commit()
            assert "план недоступен" in (await feed(f"/start plan_{report.id}_w2")).text
            assert (await feed(read_action, callback=True)).show_alert
            assert "Финансовые даты недоступны" in (await feed(f"/start {locator}")).text
            assert (await feed(export, callback=True)).show_alert
            assert (await feed(current_action, callback=True)).show_alert
            assert (await feed(current_download, callback=True)).show_alert
            assert (await client.get(export_url, headers=auth)).status_code == 404
            assert (await client.put(note_url, headers=auth, json=payload)).status_code == 404
            assert (await client.get(comparison_url, headers=auth, params=pair)).status_code == 404
            assert (await client.get(archive_url, headers=auth)).status_code == 404
            assert (await feed(archive_action, callback=True)).show_alert
            assert (await feed(compared_button, callback=True)).show_alert
            assert "недоступны" in (await feed(f"/start {locator_current}")).text
            assert (await client.get(current_url, headers=auth)).status_code == 404
            assert (await feed(note_action, callback=True)).show_alert
            assert (await feed(monthly_button, callback=True)).show_alert
        sent.assert_awaited_once()
    finally:
        await bot.session.close()
