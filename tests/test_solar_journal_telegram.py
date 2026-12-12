"""Проверяет годовой дневник купленного PDF в личном Telegram и Mini App."""

from datetime import UTC, date, datetime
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
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.solar_options import SolarSelection, resolve_solar_options
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.processing import PaymentProcessingService
from app.services.reports.solar_journal import save_solar_note
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryResult, TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data


async def test_paid_solar_journal_opens_and_syncs_in_telegram_without_miniapp(session, seeded_bot, tmp_path, monkeypatch):
    """Проходит оплату, точную дату из PDF, правку из другого окна, календарь и отзыв согласия."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    sent = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_document", sent)
    seeded_bot.telegram_username = "astro_solar_fixture_bot"
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Чужой аккаунт"))
    profile = await flow.create_birth_profile(
        seeded_bot.id, user.id, BirthProfileInput("Анна", "10.07.1992", "08:45", "Новосибирск"),
    )
    product = await ProductRepository(session).get_by_code(code="solar_year_report", bot_id=seeded_bot.id)
    options = resolve_solar_options(profile, SolarSelection(year=date.today().year + 1))
    order = await OrderRepository(session).create(bot_id=seeded_bot.id, user_id=user.id, product_id=product.id,
                                                   birth_profile_id=profile.id, amount=product.price, solar_options=options)
    payment = Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock",
                      provider_payment_id="native-solar-checkout", status="pending")
    session.add(payment)
    await session.flush()
    processor = PaymentProcessingService(session)
    initial = await processor.succeed_mock_payment(payment_id=payment.id)
    report = initial.report
    assert report and initial.sent_to_telegram
    assert (await processor.succeed_mock_payment(payment_id=payment.id)).already_succeeded
    sent.assert_awaited_once()
    await session.commit()
    rid = report.id
    period = next(item for item in report.chart_data["solar_months"]["periods"] if item["quarterly"])
    number = period["number"]
    locator = f"solar_{rid}_{number}"
    html = Path(report.pdf_file_path).with_suffix(".html").read_text(encoding="utf-8")
    assert f"https://t.me/astro_solar_fixture_bot?start={locator}" in html
    example = report.chart_data["solar_months"]["goal_example"]
    assert example["heading"] in html
    assert [stage["period"] for stage in example["stages"]] == [1, 2, 3, 6]
    assert example["house"] == report.chart_data["solar"]["positions"]["Солнце"]["house"]
    for stage in example["stages"]:
        assert stage["text"] in html and stage["date"] in html
    for quarter in range(1, 5):
        assert f'https://t.me/astro_solar_fixture_bot?start=solar_{rid}_q{quarter}' in html
    journal_button = next(button for row in sent.await_args.kwargs["reply_markup"].inline_keyboard
                          for button in row if button.text == "Годовой дневник")
    assert journal_button.callback_data == f"rsolar:{rid}" and journal_button.web_app is None

    past_order = await OrderRepository(session).create(
        bot_id=seeded_bot.id, user_id=user.id, product_id=product.id, birth_profile_id=profile.id,
        amount=product.price, solar_options=resolve_solar_options(profile, SolarSelection(year=date.today().year)),
    )
    past_payment = Payment(bot_id=seeded_bot.id, order_id=past_order.id, provider="mock",
                           provider_payment_id="native-solar-previous", status="pending")
    session.add(past_payment)
    await session.flush()
    past = (await processor.succeed_mock_payment(payment_id=past_payment.id)).report
    assert (await processor.succeed_mock_payment(payment_id=past_payment.id)).already_succeeded
    assert sent.await_count == 2
    past_note = "Прошлое наблюдение <личное> https://example.test"
    await save_solar_note(session, past.id, number, past_note, None)
    await save_solar_note(session, past.id, 12, "Текст другого периода.", None)
    await session.commit()

    transport = DryRunTelegramSession()
    calls = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", calls)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(value, *, callback=False, actor=12345, group=False):
        """Передаёт команду, кнопку или запись через диспетчер Telegram."""
        seq = next(serial)
        sender = {"id": actor, "first_name": "Тест", "is_bot": False}
        message = {"message_id": seq, "date": int(datetime.now(UTC).timestamp()), "from": sender,
                   "chat": {"id": -15 if group else actor, "type": "group" if group else "private"},
                   "text": "Кнопка" if callback else value}
        update = {"update_id": seq}
        if callback:
            update["callback_query"] = {"id": str(seq), "from": sender, "message": message,
                                        "chat_instance": "solar-journal-telegram", "data": value}
        else:
            update["message"] = message
        await dispatcher.feed_update(bot, Update.model_validate(update, context={"bot": bot}))
        return calls.await_args.args[1]

    def button(message, label):
        """Выбирает кнопку по подписи в карточке."""
        return next(item.callback_data for row in message.reply_markup.inline_keyboard for item in row if item.text == label)

    app = create_app()

    async def test_session():
        """Передаёт Mini App ту же базу с данными купленного отчёта."""
        yield session

    app.dependency_overrides[get_session] = test_session
    base = f"/miniapp/{seeded_bot.id}/reports/{rid}"
    path = base + "/solar-journal"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local", headers=headers) as client:
            overview = await feed(journal_button.callback_data, callback=True)
            assert "Наблюдения за 0 из 12" in overview.text and "Ближайшая сверка" in overview.text
            assert report.chart_data["solar_months"]["annual_focus"] in overview.text
            assert all(item.web_app is None for row in overview.reply_markup.inline_keyboard for item in row)
            worked = button(overview, "Как проверить годовую цель")
            assert (await feed(worked, callback=True, actor=67890)).show_alert
            assert (await feed(worked, callback=True, group=True)).show_alert
            guide = await feed(worked, callback=True)
            assert example["intro"] in guide.text and guide.protect_content
            assert all(stage["text"] in guide.text for stage in example["stages"])
            assert button(guide, "Период 6") == f"rsolar:{rid}:6"
            reading = (await client.get(base + "/reading")).raise_for_status().json()
            chapter = next(item for item in reading["chapters"] if item["heading"] == example["heading"])
            assert [item["solar_period"] for item in chapter["entries"]] == [1, 2, 3, 6]
            assert chapter["entries"][-1]["paragraphs"][-1] == example["stages"][-1]["text"]
            recap_button = button(overview, "Квартал 1")
            empty = await feed(recap_button, callback=True)
            assert "Итоги квартала 1" in empty.text and "за 0 из 3" in empty.text
            assert (await feed(recap_button, callback=True, actor=67890)).show_alert
            assert (await feed(recap_button, callback=True, group=True)).show_alert
            assert "дневник недоступен" in (await feed(f"/start solar_{rid}_q1", actor=67890)).text
            assert "личном чате" in (await feed(f"/start solar_{rid}_q1", group=True)).text
            assert "дневник недоступен" in (await feed(f"/start solar_{rid}_q5")).text
            enable = button(overview, "Включить напоминания")
            armed = await feed(enable, callback=True)
            assert "Напоминания включены" in armed.text and options["timezone"] in armed.text
            subscribed = (await client.get(path)).raise_for_status().json()["reminders"]
            assert subscribed["timezone"] == options["timezone"]
            assert "После включения" in (await feed(button(armed, "Отключить напоминания"), callback=True)).text
            assert (await client.get(path)).raise_for_status().json()["reminders"]["timezone"] is None

            for label, query, total in (("12 сверок (.ics)", "month", 12), ("4 квартала (.ics)", "quarter", 4)):
                action = button(overview, label)
                assert (await feed(action, callback=True, actor=67890)).show_alert
                attachment = (await feed(action, callback=True)).document
                calendar = (await client.get(base + "/solar-calendar.ics", params={"period": query})).raise_for_status()
                assert attachment.data == calendar.content and attachment.data.count(b"BEGIN:VEVENT") == total
                assert locator in attachment.data.decode().replace("\r\n ", "")
                if query == "month":
                    monthly = next(item for item in report.chart_data["solar_months"]["periods"] if not item["quarterly"])
                    assert monthly["roadmap_step"]["title"] in calendar.text.replace("\r\n ", "")

            assert "дневник недоступен" in (await feed(f"/start {locator}", actor=67890)).text
            assert "личном чате" in (await feed(f"/start {locator}", group=True)).text
            card = await feed(f"/start {locator}")
            assert f"Период {number} из 12" in card.text and period["personal_month"]["question"] in card.text
            assert period["roadmap_step"]["action"] in card.text and period["roadmap_step"]["record"] in card.text
            assert "Сверка квартала" in card.text
            compare_button = button(card, "Сравнить с прошлым циклом")
            comparison_url = f"{path}?compare_period={number}"
            assert (await feed(compare_button, callback=True, actor=67890)).show_alert
            assert (await feed(compare_button, callback=True, group=True)).show_alert
            assert (await client.get(comparison_url, headers={"X-Telegram-Init-Data": ""})).status_code == 401
            foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
            assert (await client.get(comparison_url, headers=foreign)).status_code == 404
            assert (await client.get(path + "?compare_period=13")).status_code == 422
            comparison = (await client.get(comparison_url)).raise_for_status()
            assert comparison.headers["cache-control"] == "private, no-store"
            data = comparison.json()
            assert data["previous"]["report_id"] == past.id and data["previous"]["observation"] == past_note
            assert data["current"]["report_id"] == rid and data["current"]["observation"] == ""
            assert data["current"]["start_date"] == period["start_date"]
            assert data["previous"]["start_date"] == past.chart_data["solar_months"]["periods"][number - 1]["start_date"]
            assert "Текст другого периода." not in comparison.text
            shown_comparison = await feed(compare_button, callback=True)
            assert shown_comparison.protect_content and shown_comparison.link_preview_options.is_disabled
            assert shown_comparison.parse_mode is None and past_note in shown_comparison.text
            assert "Пока без наблюдения." in shown_comparison.text
            assert button(shown_comparison, "К записи прошлого цикла") == f"rsolar:{past.id}:{number}"
            journal = (await client.get(path)).raise_for_status().json()
            assert journal["goal_example"] == example
            anchor = next(quarter for quarter in journal["quarters"] if quarter["review_period"] == number)
            moment = anchor["transit_details"]
            assert moment["label"] in card.text and moment["longitude_note"] in card.text
            assert "Период 12 из 12" in (await feed(f"/start solar_{rid}_12")).text
            assert "дневник недоступен" in (await feed(f"/start solar_{rid}_13")).text
            write = button(card, "Записать наблюдение")
            prompt = await feed(write, callback=True)
            assert period["roadmap_step"]["record"] in prompt.text
            note = "Сверила время на задачи. <личная запись> https://example.test"
            saved = await feed(note)
            assert note not in saved.text
            shown = await feed(button(saved, "Показать запись"), callback=True)
            assert note in shown.text and shown.protect_content and shown.parse_mode is None and shown.link_preview_options.is_disabled
            updated = (await client.get(path)).raise_for_status().json()
            assert past_note not in str(updated)
            assert (await client.get(comparison_url)).raise_for_status().json()["current"]["observation"] == note
            past_order.status = "refunded"
            past_payment.status = "refunded"
            await session.commit()
            assert (await client.get(comparison_url)).status_code == 404
            assert (await feed(compare_button, callback=True)).show_alert
            entry = updated["periods"][number - 1]["entry"]
            assert entry["text"] == note and updated["review"]["recorded"] == [number]
            summary = await feed(button(saved, "Все сверки года"), callback=True)
            archive = button(summary, "Скачать записи (.txt)")
            assert (await feed(archive, callback=True, group=True)).show_alert
            assert (await feed(archive, callback=True)).document.data == (await client.get(path + ".txt")).content

            await feed(button(saved, "Изменить запись"), callback=True)
            api_note = {"text": "Исправление из Mini App.", "revision": entry["revision"]}
            replacement = (await client.put(f"{path}/{number}", json=api_note)).raise_for_status().json()
            assert "в другом окне" in (await feed("Устаревшая правка.")).text
            prompt = await feed(button(saved, "Удалить запись"), callback=True)
            stale_delete = button(prompt, "Да, удалить")
            revision = replacement["periods"][number - 1]["entry"]["revision"]
            (await client.put(f"{path}/{number}", json={"text": "Новый итог.", "revision": revision})).raise_for_status()
            assert (await feed(stale_delete, callback=True)).show_alert
            prompt = await feed(button(saved, "Удалить запись"), callback=True)
            cleared = await feed(button(prompt, "Да, удалить"), callback=True)
            assert button(cleared, "Записать наблюдение") == write and (await client.get(path + ".txt")).status_code == 404

            measurement = f"{path}/2/measurement"
            baseline = {"metric": "Время до черновика, минуты", "values": ["0", "2,25", "", ""], "revision": None}
            assert (await client.put(measurement, json=baseline, headers={"X-Telegram-Init-Data": ""})).status_code == 401
            assert (await client.put(measurement, json=baseline, headers=foreign)).status_code == 404
            assert (await client.put(measurement, json={**baseline, "metric": ""})).status_code == 422
            assert (await client.put(measurement, json={**baseline, "values": ["0", "2,252", "", ""]})).status_code == 422
            partial = (await client.put(measurement, json=baseline)).raise_for_status().json()
            sheet, = partial["measurements"]
            assert sheet["values"] == baseline["values"] and sheet["before"] == "1,125"
            assert sheet["after"] == sheet["difference"] == ""
            assert partial["periods"][1]["entry"] is None and partial["has_notes"]
            chapter = f"rsolar:{rid}:2:measure"
            second_path = f"{path}/6/measurement"
            another = (await client.put(second_path, json={
                "metric": "Второй показатель", "values": ["", "", "", ""], "revision": None,
            })).raise_for_status().json()
            assert [item["progress"] for item in another["measurement_reviews"]] == ["2 из 4", "0 из 4"]
            assert all("metric" not in item and "values" not in item for item in another["measurement_reviews"])
            account_path = f"/miniapp/{seeded_bot.id}/account"
            own_reports = (await client.get(account_path)).raise_for_status().json()["reports"]
            card = next(item for item in own_reports if item["id"] == rid)
            assert card["solar_measurement_review"] == another["measurement_reviews"][0]
            assert (await client.get(account_path, headers=foreign)).raise_for_status().json()["reports"] == []
            agenda = await feed("/reviews")
            assert "Личные замеры · период 2 · заполнено 2 из 4" in agenda.text
            assert "Время до черновика" not in agenda.text
            assert any(item.callback_data == chapter and "Дополнить замеры" in item.text
                       for row in agenda.reply_markup.inline_keyboard for item in row)
            assert "Личные замеры" not in (await feed("/reviews", actor=67890)).text
            assert "личном чате" in (await feed("/reviews", group=True)).text
            all_periods = await feed(journal_button.callback_data, callback=True)
            assert button(all_periods, "Замеры · период 2 · 2 из 4") == chapter
            assert button(all_periods, "Замеры · период 6 · 0 из 4") == f"rsolar:{rid}:6:measure"
            assert (await feed(chapter, callback=True, actor=67890)).show_alert
            assert (await feed(chapter, callback=True, group=True)).show_alert
            view = await feed(chapter, callback=True)
            assert "Среднее до · 1,125" in view.text and view.protect_content
            await feed(button(view, "Изменить замеры"), callback=True)
            written = await feed("\n".join([baseline["metric"], "0", "2,25", "1", "1,5"]))
            assert "Разница · +0,125" in written.text
            workbook = (await client.get(path)).raise_for_status().json()["measurements"][0]
            assert workbook["after"] == "1,25" and workbook["difference"] == "+0,125"
            agenda = await feed("/reviews")
            assert "Личные замеры · период 6 · заполнено 0 из 4" in agenda.text
            assert "Личные замеры · период 2" not in agenda.text
            (await client.put(second_path, json={
                "metric": "", "values": ["", "", "", ""], "revision": another["measurements"][1]["revision"],
            })).raise_for_status()
            assert "Личные замеры" not in (await feed("/reviews")).text
            assert (await client.put(measurement, json={**baseline, "revision": sheet["revision"]})).status_code == 409
            assert (await client.get(path + ".txt")).status_code == 200
            export = (await client.get(path + ".txt")).text
            assert "До пробы · 1 · 0" in export and "разница · +0,125" in export
            later_journal = await feed(f"rsolar:{rid}:6", callback=True)
            assert button(later_journal, "К замерам периода 2") == chapter
            confirmation = await feed(button(written, "Удалить замеры"), callback=True)
            deletion = button(confirmation, "Да, удалить замеры")
            assert len(deletion.encode()) <= 64
            await feed(deletion, callback=True)
            assert (await feed(deletion, callback=True)).show_alert
            assert (await client.get(path)).raise_for_status().json()["measurements"] == []

            original = "Хочу оставить эту заметку рядом с приоритетом."
            (await client.put(f"{path}/2", json={"text": original, "revision": None})).raise_for_status()
            second_quarter_observation = "Испытала условие только во втором квартале."
            (await client.put(f"{path}/5", json={"text": second_quarter_observation, "revision": None})).raise_for_status()
            start = await feed(f"/start solar_{rid}_2")
            priority_button = button(start, "Записать приоритет здесь")
            assert (await feed(priority_button, callback=True, actor=67890)).show_alert
            assert "с новой строки" in (await feed(priority_button, callback=True)).text
            assert "отдельными строками" in (await feed("Одно поле")).text
            saved = await feed("Рисовать раз в неделю\nОдна зарисовка\nДва рисунка за месяц")
            assert saved.protect_content and saved.link_preview_options.is_disabled
            assert "Рисовать раз в неделю" in saved.text and original not in saved.text
            data = (await client.get(path)).raise_for_status().json()
            assert data["periods"][1]["entry"]["text"].startswith(original + "\n\n")
            assert data["periods"][0]["active_priority"] is None
            assert data["periods"][11]["active_priority"] == {
                "period": 2, "goal": "Рисовать раз в неделю", "indicator": "Одна зарисовка", "baseline": "Два рисунка за месяц",
            }
            later = await feed(f"/start solar_{rid}_6")
            assert button(later, "К исходной записи приоритета").endswith(":2")
            new_note = data["priority_template"]["note_template"].replace(
                "Приоритет —", "Приоритет — Оставлять вечер без встреч",
            ).replace("Признак результата —", "Признак результата — Один свободный вечер")
            revised = (await client.put(f"{path}/6", json={"text": new_note, "revision": None})).raise_for_status().json()
            first, second = [quarter["recap"] for quarter in revised["quarters"][:2]]
            assert first["start_priority_period"] is None and first["priority_periods"] == [2]
            assert second["start_priority_period"] == 2 and second["priority_periods"] == [2, 6]
            assert first["recorded"] == [2] and second["recorded"] == [5] and first["next_period"] == 4
            assert revised["quarters"][-1]["recap"]["next_period"] is None
            recap = await feed(f"/start solar_{rid}_q1")
            assert recap.protect_content and recap.link_preview_options.is_disabled
            assert original in recap.text and second_quarter_observation not in recap.text
            assert button(recap, "К сверке следующего квартала").endswith(":4")
            recap = await feed(f"/start solar_{rid}_q2")
            assert "Приоритет на первый период · запись периода 2" in recap.text
            assert "Приоритет с периода 6" in recap.text and second_quarter_observation in recap.text
            assert original not in recap.text
            read = await feed(button(recap, "Запись · период 5"), callback=True)
            assert second_quarter_observation in read.text and read.protect_content
            assert revised["periods"][4]["active_priority"]["period"] == 2
            assert revised["periods"][5]["active_priority"]["period"] == 6
            assert "Оставлять вечер без встреч" in (await feed(f"/start solar_{rid}_7")).text
            assert "Оставлять вечер без встреч" not in (await feed(f"/start solar_{rid}_5")).text
            assert "Мой приоритет" in (await client.get(path + ".txt")).text
            old = revised["periods"][5]["entry"]
            restored = (await client.put(f"{path}/6", json={"text": "", "revision": old["revision"]})).raise_for_status().json()
            assert restored["periods"][6]["active_priority"]["period"] == 2
            assert restored["quarters"][1]["recap"]["priority_periods"] == [2]

            annual = restored["quarters"][3]
            annual_period = annual["review_period"]
            goal = "Рисовать по субботам."
            next_field = "Что беру в следующий цикл —"
            anchor = f"{path}/{annual_period}"
            year_note = annual["note_template"].replace(next_field, f"{next_field} {goal}")
            source = (await client.put(anchor, json={"text": year_note, "revision": None})).raise_for_status().json()
            assert source["cycles"] == {}
            following_year = options["year"] + 1
            following_options = resolve_solar_options(profile, SolarSelection(year=following_year))
            following_order = await OrderRepository(session).create(
                bot_id=seeded_bot.id, user_id=user.id, product_id=product.id, birth_profile_id=profile.id,
                amount=product.price, solar_options=following_options,
            )
            following_payment = Payment(bot_id=seeded_bot.id, order_id=following_order.id, provider="mock",
                                        provider_payment_id="native-solar-next-cycle", status="pending")
            session.add(following_payment)
            await session.flush()
            follow = await processor.succeed_mock_payment(payment_id=following_payment.id)
            assert (await processor.succeed_mock_payment(payment_id=following_payment.id)).already_succeeded
            assert sent.await_count == 3
            await session.commit()
            following_id = follow.report.id
            next_path = f"/miniapp/{seeded_bot.id}/reports/{following_id}/solar-journal"
            (await client.put(f"{next_path}/1", json={"text": "Сохраню это исходное наблюдение.", "revision": None})).raise_for_status()
            closing = await feed(f"/start solar_{rid}_q4")
            assert button(closing, f"К циклу {following_year}") == f"rsolar:{following_id}:1"
            next_period = await feed(f"rsolar:{following_id}:1", callback=True)
            previous_action = button(next_period, "Из предыдущего цикла")
            assert (await feed(previous_action, callback=True, actor=67890)).show_alert
            assert (await feed(previous_action, callback=True, group=True)).show_alert
            previous = await feed(previous_action, callback=True)
            assert previous.protect_content and goal in previous.text
            assert button(previous, "К записи прошлого цикла") == f"rsolar:{rid}:{annual_period}:read"
            copy = button(previous, "Сохранить как приоритет периода 1")
            assert len(copy.encode()) <= 64
            updated_goal = "Раз в неделю оставлять вечер для рисунка."
            revision = source["periods"][annual_period - 1]["entry"]["revision"]
            (await client.put(anchor, json={"text": year_note.replace(goal, updated_goal), "revision": revision})).raise_for_status()
            assert (await feed(copy, callback=True)).show_alert
            previous = await feed(previous_action, callback=True)
            copy = button(previous, "Сохранить как приоритет периода 1")
            assert (await feed(copy, callback=True, actor=67890)).show_alert
            assert updated_goal in (await feed(copy, callback=True)).text
            assert (await feed(copy, callback=True)).show_alert
            new_cycle = (await client.get(next_path)).raise_for_status().json()
            assert new_cycle["cycles"]["previous"]["goal"] == updated_goal
            assert new_cycle["periods"][0]["active_priority"] == {
                "period": 1, "goal": updated_goal, "indicator": "", "baseline": "",
            }
            assert new_cycle["periods"][0]["observation"] == "Сохраню это исходное наблюдение."
            long_goal = "Ф" * 560
            source_revision = new_cycle["cycles"]["previous"]["revision"]
            (await client.put(anchor, json={"text": f"{next_field} {long_goal}", "revision": source_revision})).raise_for_status()
            long_source = (await client.get(next_path)).raise_for_status().json()["cycles"]["previous"]
            assert long_source["goal"] == long_goal and "priority_template" not in long_source

            order.status = "awaiting_payment"
            await session.commit()
            assert (await feed(journal_button.callback_data, callback=True)).show_alert
            assert (await client.get(path)).status_code == 404
            order.status = "refunded"
            await session.commit()
            assert (await client.get(next_path)).raise_for_status().json()["cycles"] == {}
            assert (await client.put(measurement, json=baseline)).status_code == 404
            assert (await feed(archive, callback=True)).show_alert
            assert "дневник недоступен" in (await feed(f"/start {locator}")).text
    finally:
        await bot.session.close()
