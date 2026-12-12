"""Проверяет приватный журнал проб и сохранение исходного упражнения."""

from datetime import UTC, date, datetime, time, timedelta
from itertools import count
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from aiogram import Bot
from aiogram.types import Update
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import trial_worksheet as trial_worksheet_routes
from app.api.routes import miniapp_checkout as miniapp_routes
from app.bot.handlers.my_reports import send_linked_report_plan
from app.config import settings
from app.database import get_session
from app.main import create_app
from app.models.bot import BotPaymentSetting
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import AIGeneration, Report
from app.models.saved_report_trial import SavedReportTrial, SavedTrialReminder
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.ephemeris import birth_profile_context, natal_ephemeris
from app.services.astro.solar_options import SolarSelection, resolve_solar_options
from app.services.admin.secrets import encrypt_json
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.processing import PaymentProcessingService
from app.services.reports.pair_checkin_reminders import deliver_pair_checkin_reminders, pair_reminders
from app.services.reports.practice_queue import telegram_practice_queue
from app.services.reports.saved_trials import issue_trial_save_token, matching_trial_notes
from app.services.reports.snapshot import report_snapshot
from app.services.reports.trial_pdf import trial_worksheet_html
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryResult, TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data


async def test_solar_trial_priority_follows_the_purchase_and_does_not_complete_a_review(
    session, seeded_bot, tmp_path, monkeypatch,
):
    """Переносит цель подходящей пробы в первый период с отдельным подтверждением."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    delivery = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_document", delivery)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другая"))
    profile = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Анна", "14.08.1992", "08:45", "Новосибирск",
    ))
    product = await ProductRepository(session).get_by_code(code="solar_year_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()

    async def fixture_session():
        """Подключает изолированную сессию покупателя."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    base = f"/miniapp/{seeded_bot.id}"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(user_id=67890)}
    year = date.today().year + 1
    goal, indicator = "Отвести время на рисунок", "Две зарисовки за неделю"
    other_goal = "Другая цель в другом городе"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        for city, task in (("Лиссабон", goal), ("Москва", other_goal)):
            trial = (await client.post(f"{base}/report-trial/{product.id}", headers=auth, json={
                "birth_profile_id": profile.id, "year": year, "city": city,
            })).raise_for_status().json()
            note = trial["worksheet"]["note_template"].replace("Задача на квартал —", f"Задача на квартал — {task}")
            note = note.replace("Признак результата —", f"Признак результата — {indicator}")
            note = note.replace("Первый шаг —", "Первый шаг — Подготовить альбом")
            saved = (await client.post(f"{base}/saved-trials", headers=auth, json={
                "token": trial["save_token"], "text": note,
            })).raise_for_status().json()
            if city == "Лиссабон":
                source = saved
        assert await session.scalar(select(func.count()).select_from(Order)) == 0
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, birth_profile_id=profile.id,
            amount=product.price, currency=product.currency, solar_options=resolve_solar_options(
                profile, SolarSelection(year, "Лиссабон"),
            ),
        )
        payment = Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock",
                          provider_payment_id="solar-trial-priority", status="pending")
        session.add(payment)
        await session.flush()
        processing = PaymentProcessingService(session)
        paid = await processing.succeed_mock_payment(payment_id=payment.id)
        repeat = await processing.succeed_mock_payment(payment_id=payment.id)
        assert paid.report.status == "ready" and repeat.already_succeeded
        delivery.assert_awaited_once()
        rid = paid.report.id
        path = f"{base}/reports/{rid}/solar-journal"
        journal = (await client.get(path, headers=auth)).raise_for_status().json()
        assert (await client.get(path, headers=foreign)).status_code == 404
        assert journal["trial_priority"]["goal"] == goal and journal["trial_priority"]["indicator"] == indicator
        assert journal["trial_priority"]["first_step"] == "Подготовить альбом"
        assert not journal["has_notes"] and journal["count"] == 0

        transport = DryRunTelegramSession()
        calls = AsyncMock(wraps=transport.make_request)
        monkeypatch.setattr(transport, "make_request", calls)
        bot = Bot(token=TOKEN, session=transport)
        dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
        sequence = count(1)

        async def press(data, account=12345):
            """Проверяет кнопки годового дневника через тестовый Telegram-диспетчер."""
            number = next(sequence)
            sender = {"id": account, "first_name": "Тест", "is_bot": False}
            update = Update.model_validate({"update_id": number, "callback_query": {
                "id": str(number), "from": sender, "chat_instance": "solar-trial-priority", "data": data,
                "message": {"message_id": number, "date": int(datetime.now(UTC).timestamp()),
                            "from": sender, "chat": {"id": account, "type": "private"}, "text": "Дневник"},
            }}, context={"bot": bot})
            await dispatcher.feed_update(bot, update)
            return calls.await_args.args[1]

        try:
            preview = await press(f"rsolar:{rid}:trial")
            assert preview.protect_content and goal in preview.text and other_goal not in preview.text
            confirm = preview.reply_markup.inline_keyboard[0][0].callback_data
            assert confirm == f"rsolar:{rid}:1:trycarry:{source['revision']}" and len(confirm.encode()) <= 64
            assert (await press(confirm, 67890)).show_alert
            assert (await client.get(f"{path}.txt", headers=auth)).status_code == 404
            changed = (await client.put(f"{base}/saved-trials/{source['id']}", headers=auth, json={
                "text": source["text"].replace("Подготовить альбом", "Купить блокнот"), "revision": source["revision"],
            })).raise_for_status().json()
            assert (await press(confirm)).show_alert
            updated_preview = await press(f"rsolar:{rid}:trial")
            assert "Купить блокнот" in updated_preview.text
            confirm = updated_preview.reply_markup.inline_keyboard[0][0].callback_data
            assert confirm.endswith(changed["revision"])
            await press(confirm)
            assert (await press(confirm)).show_alert
            journal = (await client.get(path, headers=auth)).raise_for_status().json()
            assert journal["periods"][0]["entry"] and journal["count"] == 0
            assert journal["periods"][2]["active_priority"] == {
                "period": 1, "goal": goal, "indicator": indicator, "baseline": "",
            }
            assert journal["quarters"][0]["recap"]["priority_periods"] == [1]
            archive = (await client.get(f"{path}.txt", headers=auth)).raise_for_status().text
            assert goal in archive and "Купить блокнот" not in archive
            original = (await client.get(f"{base}/saved-trials/{source['id']}", headers=auth)).raise_for_status().json()
            assert original["text"] == changed["text"] and original["revision"] == changed["revision"]
        finally:
            await bot.session.close()


@pytest.mark.parametrize("paired", [False, True])
async def test_relationship_trial_answers_continue_in_the_paid_checkin(session, seeded_bot, tmp_path, monkeypatch, paired):
    """Переносит только пустые поля того же листа и показывает их при последующей сверке."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "telegram_delivery_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    delivery = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_document", delivery)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой"))
    first = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Анна", "14.08.1992", "08:45", "Новосибирск",
    ))
    second = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Павел", "03.12.1991", "17:30", "Москва",
    ))
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()

    async def fixture_session():
        """Подключает тестовую сессию покупателя и его анкет."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    base = f"/miniapp/{seeded_bot.id}"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(user_id=67890)}
    exercise = "talk" if paired else "request"
    day = datetime.now(UTC).date() + timedelta(days=7)
    target_values = ["Исходный эпизод из пробы", "", "Предупредить заранее",
                     f"{day:%d.%m.%Y} · Согласованы два вечера" if paired else "Выбрали два вечера"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        for mode in (paired, not paired):
            trial = (await client.post(f"{base}/report-trial/{product.id}", headers=auth, json={
                "birth_profile_id": first.id, "partner_profile_id": second.id if mode else None,
            })).raise_for_status().json()
            worksheet = trial["worksheet"]
            marker, *labels = worksheet["note_template"].splitlines()
            values = target_values if mode == paired else ["Чужой вариант пробы"] * len(labels)
            note = "\n".join([marker, *(f"{label} {value}".rstrip() for label, value in zip(labels, values, strict=True))])
            saved = (await client.post(f"{base}/saved-trials", headers=auth, json={
                "token": trial["save_token"], "text": note,
            })).raise_for_status().json()
            if mode == paired:
                source, source_sheet = saved, worksheet
        original = await session.get(SavedReportTrial, source["id"])
        sibling = SavedReportTrial(
            user_id=owner.id, product_id=product.id, profile_id=first.id, partner_id=second.id if paired else None,
            fingerprint="b6" * 32, snapshot=original.snapshot, text="Более новая похожая проба", revision="f1" * 16,
        )
        session.add(sibling)
        await session.flush()
        assert sibling.id > original.id
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, birth_profile_id=first.id,
            partner_profile_id=second.id if paired else None, amount=product.price, currency=product.currency,
            source_trial_id=source["id"],
        )
        payment = Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock",
                          provider_payment_id="relationship-transfer", status="pending")
        session.add(payment)
        await session.flush()
        processing = PaymentProcessingService(session)
        paid = await processing.succeed_mock_payment(payment_id=payment.id)
        repeat = await processing.succeed_mock_payment(payment_id=payment.id)
        assert paid.report.status == "ready" and repeat.already_succeeded
        delivery.assert_awaited_once()
        assert target_values[2] not in paid.report.content_text
        rid = paid.report.id
        path = f"{base}/reports/{rid}/practice"
        plan = (await client.get(path, headers=auth)).raise_for_status().json()
        assert (await client.get(path, headers=other)).status_code == 404
        assert plan["trial_note"]["text"] == source["text"]
        assert plan["trial_sources"] == {"2": source["id"]}
        assert plan["trial_note"]["exercise_transfer"] == {
            "exercise": exercise, "values": target_values, "note_template": source_sheet["note_template"],
            "revision": source["revision"],
        }
        assert plan["weeks"][1]["entry"] is None
        marker, first_label, *labels = source_sheet["note_template"].splitlines()
        paid_note = f"Мои условия для разговора.\n\n{marker}\n{first_label} Моя новая формулировка\n" + "\n".join(labels)
        baseline = (await client.put(f"{path}/2/result", headers=auth, json={
            "text": paid_note, "revision": None, "plan_key": plan["plan_key"],
        })).raise_for_status().json()

        transport = DryRunTelegramSession()
        calls = AsyncMock(wraps=transport.make_request)
        monkeypatch.setattr(transport, "make_request", calls)
        bot = Bot(token=TOKEN, session=transport)
        dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
        sequence = count(1)

        async def press(data, account=12345):
            """Нажимает кнопку листа через Telegram-диспетчер с тестовым транспортом."""
            number = next(sequence)
            sender = {"id": account, "first_name": "Тест", "is_bot": False}
            update = Update.model_validate({"update_id": number, "callback_query": {
                "id": str(number), "from": sender, "chat_instance": "relationship-transfer", "data": data,
                "message": {"message_id": number, "date": int(datetime.now(UTC).timestamp()),
                            "from": sender, "chat": {"id": account, "type": "private"}, "text": "План"},
            }}, context={"bot": bot})
            await dispatcher.feed_update(bot, update)
            return calls.await_args.args[1]

        try:
            week_card = await press(f"rplan:{rid}:2")
            trial_button = next(button for row in week_card.reply_markup.inline_keyboard for button in row
                                if button.text == "Открыть исходную пробу")
            assert trial_button.web_app.url == f"https://miniapp.example/miniapp/{seeded_bot.id}?view=trials&trial={source['id']}"
            card = await press(f"rplan:{rid}:2:trial:{plan['plan_key'][:24]}")
            assert source["text"] in card.text and card.protect_content
            transfer = next(button.callback_data for row in card.reply_markup.inline_keyboard
                            for button in row if button.text == "Перенести ответы из пробы")
            assert transfer == f"rexercise:{rid}:{exercise}:transfer"
            assert (await press(transfer, 67890)).show_alert
            draft = await press(transfer)
            assert draft.protect_content and "Моя новая формулировка" in draft.text
            assert target_values[2] in draft.text and target_values[0] not in draft.text
            assert (await client.get(path, headers=auth)).raise_for_status().json()["weeks"] == baseline["weeks"]
            save = next(button.callback_data for row in draft.reply_markup.inline_keyboard
                        for button in row if button.text == "Сохранить ответы")
            await press(save)
            merged = (await client.get(path, headers=auth)).raise_for_status().json()
            text = merged["weeks"][1]["entry"]["text"]
            assert text.startswith("Мои условия для разговора.") and text.count(marker) == 1
            assert "Моя новая формулировка" in text and target_values[0] not in text
            assert (await press(transfer)).show_alert
            if paired:
                assert merged["pair_checkin"] == {
                    "day": day.isoformat(), "step": target_values[2], "criterion": "Согласованы два вечера",
                }
                due = merged["pair_checkin_review"]
                assert due == {"next_review_on": day.isoformat(), "next_title": "Сверка договорённости"}
                queue = await telegram_practice_queue(session, bot_id=seeded_bot.id, user_id=owner.id)
                assert any(item["kind"] == "pair-checkin" and item["next_review_on"] == day.isoformat() for item in queue)
                library = (await client.get(f"{base}/account", headers=auth)).raise_for_status().json()["reports"]
                assert library[0]["pair_checkin_review"] == due
                endpoint = f"{path}/reminders"
                notice = merged["pair_checkin_reminder"]
                opt_in = {"kind": "pair", "day": day.isoformat(), "revision": notice["revision"], "enabled": True}
                assert notice["available"] and not notice["enabled"] and notice["timezone"] == "Asia/Novosibirsk"
                assert (await client.put(endpoint, json=opt_in)).status_code == 401
                assert (await client.put(endpoint, headers=other, json=opt_in)).status_code == 404
                card = await press(f"rexercise:{rid}:agreement")
                consent = next(button.callback_data for row in card.reply_markup.inline_keyboard
                               for button in row if button.text == "Напомнить о сверке")
                assert (await press(consent, 67890)).show_alert
                assert "Напоминание включено" in (await press(consent)).text
                read = (await client.get(path, headers=auth)).raise_for_status().json()
                assert read["pair_checkin_reminder"]["enabled"]

                push = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
                monkeypatch.setattr(TelegramDeliveryService, "send_message", push)
                maker = async_sessionmaker(session.bind, expire_on_commit=False)
                moment = datetime.combine(day, time(2), tzinfo=UTC)
                assert await deliver_pair_checkin_reminders(maker, now=moment - timedelta(seconds=1)) == 0
                assert [row["before"] for row in read["pair_agreement"]["fields"]][1:3] == [
                    "Моя новая формулировка", target_values[1],
                ]
                agreement_path = f"{path}/4/result"
                result_form = {"text": "", "plan_key": plan["plan_key"], "revision": None,
                               "agreement_answers": ["Договорились о сообщении", "Сообщение пришло вовремя.", "", "", ""]}
                assert (await client.put(agreement_path, headers=other, json=result_form)).status_code == 404
                partial = (await client.put(agreement_path, headers=auth, json=result_form)).raise_for_status().json()
                assert partial["pair_checkin_reminder"]["enabled"]
                assert partial["pair_agreement"]["fields"][1]["value"] == result_form["agreement_answers"][1]
                result_form["agreement_answers"][2] = "Удобнее отправлять до выезда."
                assert (await client.put(agreement_path, headers=auth, json=result_form)).status_code == 409
                result_form["revision"] = partial["pair_agreement"]["revision"]

                async def finish_after_claim(sessions, report_id, key, due_on, now):
                    """Подводит итог после резервирования, пока сообщение ещё не отправлено."""
                    claimed = await pair_reminders.claim(sessions, report_id, key, due_on, now)
                    assert claimed and report_id == rid
                    done = (await client.put(f"{path}/4/result", headers=auth, json=result_form)).raise_for_status().json()
                    assert done["pair_checkin_review"] is None and "pair_checkin_reminder" not in done
                    assert done["pair_agreement"]["fields"][2]["value"] == result_form["agreement_answers"][2]
                    result_form["revision"] = done["weeks"][3]["entry"]["revision"]
                    return claimed

                assert await pair_reminders.deliver(maker, now=moment, claim=finish_after_claim) == 0
                push.assert_not_awaited()
                queue = await telegram_practice_queue(session, bot_id=seeded_bot.id, user_id=owner.id)
                assert all(item["kind"] != "pair-checkin" for item in queue)
                assert (await client.put(endpoint, headers=auth, json=opt_in)).status_code == 409
                date_endpoint = f"{path}/pair-checkin-date"
                moved_day = day + timedelta(days=1)
                date_form = {"day": moved_day.isoformat(), "revision": notice["revision"], "plan_key": plan["plan_key"]}
                assert (await client.put(date_endpoint, headers=auth, json=date_form)).status_code == 409
                reopened = (await client.put(f"{path}/4/result", headers=auth, json={
                    **result_form, "agreement_answers": None,
                })).raise_for_status().json()
                assert not reopened["pair_checkin_reminder"]["enabled"]
                assert (await client.put(date_endpoint, json=date_form)).status_code == 401
                assert (await client.put(date_endpoint, headers=other, json=date_form)).status_code == 404
                moved_response = (await client.put(date_endpoint, headers=auth, json=date_form)).raise_for_status()
                assert moved_response.headers["cache-control"] == "private, no-store"
                snapshot = moved_response.json()
                moved = snapshot["pair_checkin_reminder"]
                assert not moved["enabled"] and moved["review_on"] == moved_day.isoformat()
                assert snapshot["pair_checkin_review"]["next_review_on"] == moved_day.isoformat()
                assert snapshot["weeks"][1]["entry"]["text"] == text.replace(f"{day:%d.%m.%Y}", f"{moved_day:%d.%m.%Y}")
                retried = (await client.put(date_endpoint, headers=auth, json=date_form)).raise_for_status().json()
                assert retried["pair_checkin_edit_revision"] == snapshot["pair_checkin_edit_revision"]
                assert (await client.put(date_endpoint, headers=auth, json={**date_form, "day": day.isoformat()})).status_code == 409
                denied = await client.put(endpoint, headers=auth, json={**opt_in, "day": moved["review_on"]})
                assert denied.status_code == 409
                accepted = (await client.put(endpoint, headers=auth, json={
                    **opt_in, "day": moved["review_on"], "revision": moved["revision"],
                })).raise_for_status()
                assert accepted.headers["cache-control"] == "private, no-store" and accepted.json()["enabled"]
                assert await deliver_pair_checkin_reminders(maker, now=moment) == 0
                latest_day = moved_day + timedelta(days=1)
                latest = (await client.put(date_endpoint, headers=auth, json={
                    **date_form, "day": latest_day.isoformat(), "revision": moved["revision"],
                })).raise_for_status().json()["pair_checkin_reminder"]
                assert not latest["enabled"]
                assert await deliver_pair_checkin_reminders(maker, now=moment + timedelta(days=1)) == 0
                push.assert_not_awaited()
                assert (await client.put(endpoint, headers=auth, json={
                    **opt_in, "day": latest["review_on"], "revision": latest["revision"],
                })).raise_for_status().json()["enabled"]
                assert await deliver_pair_checkin_reminders(maker, now=moment + timedelta(days=2)) == 1
                assert await deliver_pair_checkin_reminders(maker, now=moment + timedelta(days=2)) == 0
                push.assert_awaited_once()
                sent = push.await_args.kwargs
                assert sent["telegram_id"] == 12345 and "Павел" not in sent["text"] and target_values[2] not in sent["text"]
                destination = sent["reply_markup"].inline_keyboard[0][0].callback_data
                assert destination == f"rexercise:{rid}:agreement"
                assert target_values[2] in (await press(destination)).text
            else:
                assert merged["request_review"]["previous"] == [
                    {"label": "Просьба", "value": target_values[2]}, {"label": "Отклик", "value": target_values[3]},
                ]
                assert merged["pair_checkin_review"] is None and "pair_checkin_reminder" not in merged
            saved_again = (await client.get(f"{base}/saved-trials/{source['id']}", headers=auth)).raise_for_status().json()
            assert saved_again["text"] == source["text"] and saved_again["revision"] == source["revision"]
            deleted = await client.delete(f"{base}/saved-trials/{source['id']}", headers=auth,
                                          params={"revision": source["revision"]})
            assert deleted.status_code == 204
            after = (await client.get(path, headers=auth)).raise_for_status().json()
            assert "trial_note" not in after and "trial_sources" not in after and after["weeks"][1]["entry"]["text"]
        finally:
            await bot.session.close()


async def test_saved_report_trial_keeps_owner_snapshot_and_note_versions(session, seeded_bot, monkeypatch):
    """Проверяет подпись, отсутствие счёта, повтор записи, конфликт и удаление."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    profile = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Анна", "14.08.1992", "08:45", "Новосибирск",
    ))
    partner = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Михаил", "23.05.1991", "16:20", "Томск",
    ))
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()

    async def fixture_session():
        """Передаёт маршрутам изолированную тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    base = f"/miniapp/{seeded_bot.id}"
    library = base + "/saved-trials"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        assert (await client.get(library)).status_code == 401
        response = await client.post(f"{base}/report-trial/{product.id}", headers=auth, json={
            "birth_profile_id": profile.id, "partner_profile_id": partner.id,
        })
        trial = response.raise_for_status().json()
        token = trial.pop("save_token")
        assert (await client.get(library, headers=auth)).raise_for_status().json()["items"] == []
        statement = {"token": token, "text": "Попробовали спокойно обсудить разговор."}
        assert (await client.post(library, headers=other, json=statement)).status_code == 404
        invalid = token[:-1] + ("0" if token[-1] != "0" else "1")
        assert (await client.post(library, headers=auth, json={**statement, "token": invalid})).status_code == 404
        first = await client.post(library, headers=auth, json=statement)
        assert first.status_code == 201 and first.headers["cache-control"] == "private, no-store"
        saved = first.json()
        assert saved["trial"] == trial and saved["text"] == statement["text"]
        calculations = saved["trial"]["calculation"]
        assert len(calculations["month_formulas"]) == 2 and calculations["transit"] is None
        assert len(saved["trial"]["month_practice"]["questions"]) == 2
        assert saved["trial"]["worksheet"]["title"] == "Десять минут для разговора"
        assert saved["selection"]["partner_profile_id"] == partner.id
        replay = (await client.post(library, headers=auth, json=statement)).raise_for_status().json()
        assert replay == saved
        old = issue_trial_save_token(owner, product_id=product.id, title=product.title, selection=saved["selection"],
                                     trial={key: value for key, value in trial.items()
                                            if key not in ("calculation", "month_practice", "worksheet")})
        old_replay = (await client.post(library, headers=auth, json={**statement, "token": old})).raise_for_status().json()
        assert old_replay == saved
        conflict = await client.post(library, headers=auth, json={**statement, "text": "Черновик с другого устройства."})
        assert conflict.status_code == 409 and conflict.json()["saved_trial_id"] == saved["id"]
        for model in (Order, Payment, Report, AIGeneration):
            assert await session.scalar(select(func.count()).select_from(model)) == 0
        assert await session.scalar(select(func.count()).select_from(SavedReportTrial)) == 1
        items = (await client.get(library, headers=auth)).raise_for_status().json()["items"]
        assert len(items) == 1 and items[0]["has_note"] and "text" not in items[0]
        assert (await client.get(library, headers=other)).json()["items"] == []

        entry = f"{library}/{saved['id']}"
        update = {"text": "Решили продолжить в воскресенье.", "revision": saved["revision"]}
        assert (await client.get(entry, headers=other)).status_code == 404
        assert (await client.put(entry, headers=other, json=update)).status_code == 404
        product.is_active = False
        await session.commit()
        changed = (await client.put(entry, headers=auth, json=update)).raise_for_status().json()
        assert changed["revision"] != saved["revision"] and changed["trial"] == trial
        duplicate = (await client.put(entry, headers=auth, json=update)).raise_for_status().json()
        assert duplicate == changed
        assert (await client.put(entry, headers=auth, json={**update, "text": "Просроченная запись."})).status_code == 409
        assert (await client.delete(entry, headers=auth, params={"revision": saved["revision"]})).status_code == 409
        assert (await client.delete(entry, headers=other, params={"revision": changed["revision"]})).status_code == 404
        assert (await client.delete(entry, headers=auth, params={"revision": changed["revision"]})).status_code == 204
        assert (await client.get(entry, headers=auth)).status_code == 404
        assert (await client.get(library, headers=auth)).json()["items"] == []
        blank = await client.post(library, headers=auth, json={"token": token})
        assert blank.status_code == 201 and blank.json()["text"] == "" and not blank.json()["has_note"]


async def test_download_trial_worksheet_keeps_preview_ephemeral_and_saved_notes_private(session, seeded_bot, monkeypatch):
    """Проверяет скачивание до сохранения, повтор из журнала и ограничение рендера."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Мария"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой аккаунт"))
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id, user_id=owner.id, name="Закрытое имя", birth_date=date(1992, 7, 10),
        birth_time=None, birth_city="Новосибирск", timezone="Asia/Novosibirsk",
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    trial_path = f"/miniapp/{seeded_bot.id}/report-trial"
    journal_path = f"/miniapp/{seeded_bot.id}/saved-trials"
    profile_id, product_id = profile.id, product.id
    await session.commit()
    app = create_app()

    async def fixture_session():
        """Открывает сохранённый лист из изолированной тестовой сессии."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    renderer = AsyncMock(return_value=b"%PDF-1.7\nfixture")
    monkeypatch.setattr(trial_worksheet_routes, "render_trial_worksheet", renderer)
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    secret = "Моя закрытая заметка о доходе."
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        trial = (await client.post(f"{trial_path}/{product_id}", headers=auth, json={
            "birth_profile_id": profile_id, "finance_focus": "work",
        })).raise_for_status().json()
        body = {"token": trial["save_token"]}
        download = f"{trial_path}/worksheet.pdf"
        assert (await client.post(download, json=body)).status_code == 401
        assert (await client.post(download, headers=foreign, json=body)).status_code == 404
        renderer.assert_not_awaited()
        async with app.state.trial_pdf_slot:
            assert (await client.post(download, headers=auth, json=body)).status_code == 429
        instant = (await client.post(download, headers=auth, json=body)).raise_for_status()
        assert instant.content.startswith(b"%PDF") and instant.headers["content-type"] == "application/pdf"
        assert instant.headers["cache-control"] == "private, no-store" and "attachment" in instant.headers["content-disposition"]
        assert (await client.get(journal_path, headers=auth)).json()["items"] == []

        saved = (await client.post(journal_path, headers=auth, json={**body, "text": secret})).raise_for_status().json()
        saved_pdf = f"{journal_path}/{saved['id']}/worksheet.pdf"
        assert (await client.get(saved_pdf, headers=foreign)).status_code == 404
        assert (await client.get(saved_pdf, headers=auth)).raise_for_status().content == instant.content
        preview_snapshot, saved_snapshot = (item.args[0] for item in renderer.await_args_list)
        assert preview_snapshot == saved_snapshot
        html = trial_worksheet_html(saved_snapshot)
        assert trial["step"]["action"] in html and trial["step"]["result"] in html
        assert secret not in html and "Закрытое имя" not in html
        for model in (Order, Payment, Report, AIGeneration):
            assert await session.scalar(select(func.count()).select_from(model)) == 0


async def test_saved_trial_review_has_private_calendar_and_bot_link(session, seeded_bot, monkeypatch):
    """Проверяет срок, повторный результат и ссылку на пробу по всему маршруту."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "practice_reminders_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example.com")
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.telegram_username = "fixture_astro_bot"
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    profile = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Личное имя", "14.08.1992", "08:45", "Новосибирск",
    ))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()

    async def fixture_session():
        """Использует только изолированную сессию."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    base = f"/miniapp/{seeded_bot.id}"
    owner_headers = {"X-Telegram-Init-Data": signed_init_data()}
    other_headers = {"X-Telegram-Init-Data": signed_init_data(67890)}
    initial = "Содержание личного наблюдения."
    follow_up = "Новая формулировка помогла согласовать задачу."
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        records = []
        for focus in ("work", "spending"):
            trial = (await client.post(f"{base}/report-trial/{product.id}", headers=owner_headers, json={
                "birth_profile_id": profile.id, "finance_focus": focus,
            })).raise_for_status().json()
            saved = (await client.post(f"{base}/saved-trials", headers=owner_headers, json={
                "token": trial["save_token"], "text": initial,
            })).raise_for_status().json()
            records.append(saved)

        original, another = records
        trial_id = original["id"]
        path = f"{base}/saved-trials/{trial_id}"
        review_url = path + "/review"
        reminder_url = path + "/reminder"
        calendar_url = review_url + ".ics"
        queue_calendar = f"{base}/calendar/trial-reviews.ics"
        review = {"review_on": "2028-02-29", "text": "", "revision": original["revision"]}
        assert (await client.get(calendar_url, headers=owner_headers)).status_code == 404
        assert (await client.get(calendar_url)).status_code == 401
        assert (await client.get(queue_calendar)).status_code == 401
        assert (await client.get(queue_calendar, headers=owner_headers)).status_code == 404
        assert (await client.put(review_url, headers=other_headers, json=review)).status_code == 404
        assert (await client.put(review_url, headers=owner_headers, json={**review, "review_on": "2027-02-29"})).status_code == 422
        dated = (await client.put(review_url, headers=owner_headers, json=review)).raise_for_status().json()
        assert dated["text"] == initial and dated["review_on"] == review["review_on"]
        assert dated["review_text"] == "" and dated["revision"] != original["revision"]
        assert dated["review_reminder"]["available"] and not dated["review_reminder"]["enabled"]
        consent = {"review_on": review["review_on"], "revision": dated["revision"], "enabled": True}
        assert (await client.put(reminder_url, json=consent)).status_code == 401
        assert (await client.put(reminder_url, headers=other_headers, json=consent)).status_code == 404
        assert (await client.put(reminder_url, headers=owner_headers, json={**consent, "enabled": "true"})).status_code == 422
        enabled = (await client.put(reminder_url, headers=owner_headers, json=consent)).raise_for_status()
        assert enabled.headers["cache-control"] == "private, no-store"
        assert enabled.json()["review_reminder"]["enabled"]
        assert (await client.put(reminder_url, headers=owner_headers, json=consent)).json() == enabled.json()
        calendar = (await client.get(calendar_url, headers=owner_headers)).raise_for_status()
        event = calendar.text.replace("\r\n ", "")
        assert calendar.headers["cache-control"] == "private, no-store"
        assert "DTSTART;VALUE=DATE:20280229" in event
        assert f"URL:https://t.me/fixture_astro_bot?start=trialcheck_{trial_id}" in event
        assert "Личное имя" not in event and initial not in event
        uid = next(line for line in event.splitlines() if line.startswith("UID:"))
        assert (await client.get(calendar_url, headers=other_headers)).status_code == 404
        assert (await client.put(review_url, headers=owner_headers, json={**review, "text": follow_up})).status_code == 409

        other_review = f'{base}/saved-trials/{another["id"]}/review'
        (await client.put(other_review, headers=owner_headers, json={
            **review, "review_on": "2028-02-27", "revision": another["revision"],
        })).raise_for_status()
        moved = (await client.put(review_url, headers=owner_headers, json={
            **review, "review_on": "2028-03-01", "revision": dated["revision"],
        })).raise_for_status().json()
        assert not moved["review_reminder"]["enabled"]
        assert (await session.get(SavedTrialReminder, (trial_id, date(2028, 2, 29)))).timezone is None
        assert (await client.put(reminder_url, headers=owner_headers, json=consent)).status_code == 409
        consent = {**consent, "review_on": moved["review_on"], "revision": moved["revision"]}
        assert (await client.put(reminder_url, headers=owner_headers, json=consent)).json()["review_reminder"]["enabled"]
        moved_calendar = (await client.get(calendar_url, headers=owner_headers)).raise_for_status().text.replace("\r\n ", "")
        assert uid in moved_calendar and "DTSTART;VALUE=DATE:20280301" in moved_calendar
        assert "SEQUENCE:2" in moved_calendar
        listing = (await client.get(f"{base}/saved-trials", headers=owner_headers)).raise_for_status()
        assert [item["id"] for item in listing.json()["reviews"]] == [another["id"], trial_id]
        assert initial not in listing.text and follow_up not in listing.text
        account = (await client.get(f"{base}/account", headers=owner_headers)).raise_for_status()
        assert [item["id"] for item in account.json()["trial_reviews"]] == [another["id"], trial_id]
        assert all(item["profile_id"] == profile.id and item["partner_profile_id"] is None
                   for item in account.json()["trial_reviews"])
        assert initial not in account.text and "Личное имя" not in str(account.json()["trial_reviews"])
        foreign = (await client.get(f"{base}/account", headers=other_headers)).raise_for_status()
        assert foreign.json()["trial_reviews"] == []
        calendar = (await client.get(queue_calendar, headers=owner_headers)).raise_for_status()
        bundle = calendar.text.replace("\r\n ", "")
        assert calendar.headers["cache-control"] == "private, no-store"
        assert bundle.count("BEGIN:VEVENT") == 2 and uid in bundle
        assert bundle.index("DTSTART;VALUE=DATE:20280227") < bundle.index("DTSTART;VALUE=DATE:20280301")
        assert f"?start=trialcheck_{another['id']}" in bundle and initial not in bundle
        assert (await client.get(queue_calendar, headers=other_headers)).status_code == 404

        finished = (await client.put(review_url, headers=owner_headers, json={
            "review_on": moved["review_on"], "text": " " + follow_up + " ", "revision": moved["revision"],
        })).raise_for_status().json()
        assert finished["review_done"] and finished["review_text"] == follow_up and finished["text"] == initial
        assert finished["review_reminder"] is None
        assert (await session.get(SavedTrialReminder, (trial_id, date(2028, 3, 1)))).timezone is None
        assert (await client.get(calendar_url, headers=owner_headers)).status_code == 404
        listing = (await client.get(f"{base}/saved-trials", headers=owner_headers)).raise_for_status().json()
        assert [item["id"] for item in listing["reviews"]] == [another["id"]]
        assert [item["id"] for item in (await client.get(f"{base}/account", headers=owner_headers)).json()["trial_reviews"]] == [
            another["id"],
        ]
        remaining_calendar = (await client.get(queue_calendar, headers=owner_headers)).raise_for_status().text
        assert uid not in remaining_calendar.replace("\r\n ", "") and remaining_calendar.count("BEGIN:VEVENT") == 1
        assert (await client.get(f"{base}/saved-trials", headers=other_headers)).json()["reviews"] == []
        saved_note = (await client.put(path, headers=owner_headers, json={
            "text": initial + "\nСохранил уточнение.", "revision": finished["revision"],
        })).raise_for_status().json()
        assert saved_note["review_text"] == follow_up
        assert await session.scalar(select(func.count()).select_from(Order)) == 0

        transport = DryRunTelegramSession()
        calls = AsyncMock(wraps=transport.make_request)
        monkeypatch.setattr(transport, "make_request", calls)
        bot = Bot(token=TOKEN, session=transport)
        dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)

        async def native(number, account, group=False, *, text=f"/start trialcheck_{trial_id}", callback=None):
            """Проверяет команды и выгрузки в тестовом диспетчере."""
            message = {
                "message_id": number, "date": int(datetime.now(UTC).timestamp()),
                "from": {"id": account, "first_name": "Тест", "is_bot": False},
                "chat": {"id": -123 if group else account, "type": "group" if group else "private"},
                "text": text, "entities": [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}],
            }
            event = {"message": message} if callback is None else {"callback_query": {
                "id": str(number), "from": message["from"], "message": message, "chat_instance": "trial-calendar", "data": callback,
            }}
            await dispatcher.feed_update(bot, Update.model_validate({"update_id": number, **event}, context={"bot": bot}))
            return calls.await_args.args[1]

        try:
            opened = await native(101, 12345)
            assert opened.protect_content
            assert opened.reply_markup.inline_keyboard[0][0].web_app.url == (
                f"https://astro.example.com{base}?view=trials&trial={trial_id}"
            )
            assert follow_up not in opened.text and initial not in opened.text
            assert (await native(102, 67890)).reply_markup is None
            assert (await native(103, 12345, group=True)).reply_markup is None
            assert (await client.delete(path, headers=owner_headers, params={"revision": saved_note["revision"]})).status_code == 204
            assert (await native(104, 12345)).reply_markup is None
            queue = await native(105, 12345, text="/reviews")
            assert "27.02.2028" in queue.text and "01.03.2028" not in queue.text and initial not in queue.text
            trial_button = queue.reply_markup.inline_keyboard[0][0]
            assert trial_button.web_app.url.endswith(f"?view=trials&trial={another['id']}")
            assert (await native(106, 67890, callback="trialcal")).show_alert
            assert (await native(107, 12345, group=True, callback="trialcal")).show_alert
            file = await native(108, 12345, callback="trialcal")
            assert file.protect_content and file.document.filename == "astro-ai-trial-reviews.ics"
            assert "DTSTART;VALUE=DATE:20280227" in file.document.data.decode()
        finally:
            await bot.session.close()


async def test_trial_note_follows_the_same_finance_exercise_after_payment(session, seeded_bot, tmp_path, monkeypatch):
    """Находит нужную пробу, сохраняет одну выдачу PDF и защищает личную заметку."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    send_pdf = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_document", send_pdf)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    profile = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Анна", "14.08.1992", "08:45", "Новосибирск",
    ))
    alternate = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Мария", "14.08.1992", "08:45", "Новосибирск",
    ))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()

    async def fixture_session():
        """Передаёт маршрутам изолированную тестовую сессию."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    base = f"/miniapp/{seeded_bot.id}"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        saved = []
        for selected, focus, text in (
            (profile, "work", "Уточнила срок заранее."),
            (profile, "spending", "Записала покупки."),
            (alternate, "work", "Скопировано для другой анкеты."),
        ):
            trial = (await client.post(f"{base}/report-trial/{product.id}", headers=auth, json={
                "birth_profile_id": selected.id, "finance_focus": focus,
            })).raise_for_status().json()
            if selected.id == profile.id and focus == "work":
                worksheet = trial["worksheet"]
                assert worksheet["title"] == "Первый замер" and worksheet["measurement_focus"] == "work"
                assert [heading for heading, _ in worksheet["fields"]] == ["Время работы, мин", "Число уточнений"]
                block = worksheet["note_template"].replace("Время работы, мин —", "Время работы, мин — 60,50")
                invalid = {"token": trial["save_token"], "text": block.replace("Число уточнений —", "Число уточнений — 2,5")}
                assert (await client.post(f"{base}/saved-trials", headers=auth, json=invalid)).status_code == 422
                text += "\n\n" + block.replace("Число уточнений —", "Число уточнений — 0")
            entry = await client.post(f"{base}/saved-trials", headers=auth, json={"token": trial["save_token"], "text": text})
            saved.append(entry.raise_for_status().json())
        assert "Время работы, мин — 60.50\nЧисло уточнений — 0" in saved[0]["text"]
        first_entry = f"{base}/saved-trials/{saved[0]['id']}"
        invalid_update = {"text": saved[0]["text"].replace("Число уточнений — 0", "Число уточнений — 2,5"),
                          "revision": saved[0]["revision"]}
        assert (await client.put(first_entry, headers=auth, json=invalid_update)).status_code == 422
        assert (await client.get(first_entry, headers=auth)).raise_for_status().json() == saved[0]
        outcome = "После короткого уточнения задача заняла меньше часа."
        planned = "2028-02-29"
        review = (await client.put(f"{first_entry}/review", headers=auth, json={
            "review_on": planned, "text": outcome, "revision": saved[0]["revision"],
        })).raise_for_status().json()

        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, birth_profile_id=profile.id,
            amount=product.price, currency=product.currency, finance_focus="work",
        )
        payment = Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock",
                          provider_payment_id="trial-note-payment", status="pending")
        session.add(payment)
        await session.flush()
        processing = PaymentProcessingService(session)
        first = await processing.succeed_mock_payment(payment_id=payment.id)
        second = await processing.succeed_mock_payment(payment_id=payment.id)
        await session.commit()
        assert first.report.status == "ready" and second.already_succeeded and second.report.id == first.report.id
        send_pdf.assert_awaited_once()
        numerology = first.report.chart_data["numerology"]
        first_month = numerology["months"][0]
        assert saved[0]["trial"]["month_practice"] == {
            "title": numerology["focus"]["label"], "action": first_month["action"], "questions": [first_month["question"]],
        }
        assert saved[1]["trial"]["month_practice"]["action"] != first_month["action"]
        path = f"{base}/reports/{first.report.id}/practice"
        assert (await client.get(path)).status_code == 401
        assert (await client.get(path, headers=other)).status_code == 404
        view = await client.get(path, headers=auth)
        assert view.headers["cache-control"] == "private, no-store"
        plan = view.raise_for_status().json()
        assert plan["trial_note"] == {
            "text": saved[0]["text"], "week": 1, "created_at": saved[0]["created_at"],
            "worksheet_marker": saved[0]["trial"]["worksheet"]["note_marker"],
            "measurement_answers": ["60.50", "0"],
            "review_on": planned, "review_text": outcome,
        }
        assert plan["trial_notes"] == [plan["trial_note"]]
        assert plan["weeks"][0]["entry"] is None and not plan["has_results"]
        assert saved[0]["text"] not in first.report.content_text
        assert outcome not in first.report.content_text

        transport = DryRunTelegramSession()
        calls = AsyncMock(wraps=transport.make_request)
        monkeypatch.setattr(transport, "make_request", calls)
        bot = Bot(token=TOKEN, session=transport)
        dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
        updates = count(1)

        async def chat_button(data, *, account=12345, group=False):
            """Нажимает кнопку платного плана через диспетчер тестового бота."""
            number = next(updates)
            sender = {"id": account, "first_name": "Тест", "is_bot": False}
            chat = {"id": -123 if group else account, "type": "group" if group else "private"}
            update = Update.model_validate({"update_id": number, "callback_query": {
                "id": str(number), "from": sender, "chat_instance": "saved-trial", "data": data,
                "message": {"message_id": number, "date": int(datetime.now(UTC).timestamp()),
                            "from": sender, "chat": chat, "text": "План"},
            }}, context={"bot": bot})
            await dispatcher.feed_update(bot, update)
            return calls.await_args.args[1]

        try:
            report_id = first.report.id
            card = await chat_button(f"rplan:{report_id}:1")
            assert saved[0]["text"] not in card.text
            callback = next(button.callback_data for row in card.reply_markup.inline_keyboard
                            for button in row if button.text == "Заметка из бесплатной пробы")
            assert len(callback.encode()) <= 64
            note = await chat_button(callback)
            assert saved[0]["text"] in note.text and saved[1]["text"] not in note.text
            assert f"Итог сверки\n{outcome}" in note.text and "29.02.2028" in note.text
            assert note.protect_content and note.link_preview_options.is_disabled
            assert {button.text for row in note.reply_markup.inline_keyboard for button in row} == {
                "К неделе 1", "Записать итог", "Перенести замер из пробы",
            }
            transfer = next(button.callback_data for row in note.reply_markup.inline_keyboard
                            for button in row if button.text == "Перенести замер из пробы")
            wrong_week = f"rplan:{report_id}:2:trial:{plan['plan_key'][:24]}"
            for denied in (await chat_button(callback, account=67890), await chat_button(callback, group=True),
                           await chat_button(wrong_week), await chat_button(transfer, account=67890),
                           await chat_button(transfer, group=True)):
                assert denied.show_alert
            unchanged = (await client.get(path, headers=auth)).raise_for_status().json()
            assert unchanged["weeks"][0]["entry"] is None and unchanged["summary"]["completed"] == 0
            previous = "Сверила условия работы перед замером."
            entry = (await client.put(f"{path}/1/result", headers=auth, json={
                "text": previous, "revision": None, "plan_key": plan["plan_key"],
            })).raise_for_status().json()["weeks"][0]["entry"]
            baseline = (await client.put(f"{path}/1/measurements", headers=auth, json={
                "values": ["71", ""], "revision": entry["revision"], "plan_key": plan["plan_key"],
            })).raise_for_status().json()
            draft = await chat_button(transfer)
            assert draft.protect_content
            assert "Время работы, мин · 71" in draft.text and "Число уточнений · 0" in draft.text
            assert "60.50" not in draft.text and outcome not in draft.text
            assert (await client.get(path, headers=auth)).raise_for_status().json()["weeks"] == baseline["weeks"]
            confirm = next(button.callback_data for row in draft.reply_markup.inline_keyboard
                           for button in row if button.text == "Сохранить ответы")
            await chat_button(confirm)
            merged = (await client.get(path, headers=auth)).raise_for_status().json()
            assert [item["value"] for item in merged["finance_measurements"]["phases"][0]["fields"]] == ["71", "0"]
            text = merged["weeks"][0]["entry"]["text"]
            assert text.startswith(previous) and text.count("Число уточнений — 0") == 1
            assert "Уточнила срок заранее." not in text
            repeated = await chat_button(transfer)
            assert repeated.show_alert and "уже заполнены" in repeated.text
            scheduled = (await client.put(path, headers=auth, json={
                "day": "2026-12-02", "plan_key": plan["plan_key"],
            })).raise_for_status().json()
            assert scheduled["finance_repeat"] == {"week": 3, "review_on": "2026-12-22"}
            first_measure = await chat_button(f"rexercise:{report_id}:fin1")
            assert "Повторный замер · 22.12.2026 · неделя 3" in first_measure.text
            calendar = next(button.callback_data for row in first_measure.reply_markup.inline_keyboard
                            for button in row if button.text == "Скачать дату замера (.ics)")
            assert (await chat_button(calendar, account=67890)).show_alert
            attachment = await chat_button(calendar)
            assert attachment.protect_content and attachment.document.filename == "astro-ai-practice-week-3.ics"
            assert "DTSTART;VALUE=DATE:20261222" in attachment.document.data.decode()
            compared = (await client.put(f"{path}/3/measurements", headers=auth, json={
                "values": ["50", "2"], "revision": None, "plan_key": plan["plan_key"],
            })).raise_for_status().json()["finance_measurements"]["comparison"]
            assert [row["delta"] for row in compared] == ["-21 мин", "+2"]
            assert (await chat_button(calendar)).show_alert

            latest = await session.get(SavedReportTrial, saved[0]["id"])
            recorded = latest.text
            latest.text = recorded.replace("Число уточнений — 0", "Число уточнений — 1,5")
            await session.commit()
            legacy = (await client.get(path, headers=auth)).raise_for_status().json()["trial_note"]
            assert "Число уточнений — 1,5" in legacy["text"] and "measurement_answers" not in legacy
            latest.text = recorded
            await session.commit()
            (await client.put(first_entry, headers=auth, json={
                "text": "", "revision": review["revision"],
            })).raise_for_status()
            trial_only = (await client.get(path, headers=auth)).raise_for_status().json()
            assert trial_only["trial_notes"][0]["review_text"] == outcome
            assert trial_only["trial_notes"][0]["text"] == ""
            assert "worksheet_marker" not in trial_only["trial_notes"][0]
            assert "measurement_answers" not in trial_only["trial_notes"][0]
            assert (await chat_button(callback)).text.count(outcome) == 1
            latest.created_at = first.order.paid_at + timedelta(seconds=1)
            await session.commit()
            assert "trial_note" not in (await client.get(path, headers=auth)).raise_for_status().json()
            assert (await chat_button(callback)).show_alert
        finally:
            await bot.session.close()


async def test_miniapp_stars_invoice_binds_continued_finance_trial_to_the_same_profile(session, seeded_bot, monkeypatch):
    """Сохраняет исходную задачу в счёте Stars и отделяет её от нового подбора."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "telegram_api_test_environment", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    invoice = AsyncMock(return_value="https://t.me/$fixture_invoice")
    monkeypatch.setattr(miniapp_routes.TelegramBot, "create_invoice_link", invoice)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.terms_url = None
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({"currency": "XTR", "test_mode": True, "prices_xtr": {"finance_report": 101}}),
    ))
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Ирина"))
    first = await flow.create_birth_profile(seeded_bot.id, user.id, BirthProfileInput("Анна", "14.08.1992", "не знаю", "Бердск"))
    second = await flow.create_birth_profile(seeded_bot.id, user.id, BirthProfileInput("Мария", "14.08.1992", "не знаю", "Бердск"))
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()

    async def fixture_session():
        """Подключает изолированную тестовую сессию покупателя."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    base = f"/miniapp/{seeded_bot.id}"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    other = {"X-Telegram-Init-Data": signed_init_data(67890)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        preview = (await client.post(f"{base}/report-trial/{product.id}", headers=auth, json={
            "birth_profile_id": first.id,
        })).raise_for_status().json()
        saved = (await client.post(f"{base}/saved-trials", headers=auth, json={
            "token": preview["save_token"], "text": "Первая неделя наблюдений",
        })).raise_for_status().json()
        assert saved["finance_continuation_title"] == preview["step"]["title"]
        payload = {"birth_profile_id": first.id, "finance_trial_id": saved["id"]}
        checkout = f"{base}/checkout/{product.id}"
        wrong_profile = await client.post(checkout, headers=auth, json={**payload, "birth_profile_id": second.id})
        assert wrong_profile.status_code == 409 and "исходную анкету" in wrong_profile.json()["detail"]
        both = await client.post(checkout, headers=auth, json={**payload, "finance_focus": "work"})
        assert both.status_code == 409 and "другую задачу" in both.json()["detail"]
        assert (await client.post(checkout, headers=other, json=payload)).status_code == 409
        invoice.assert_not_awaited()
        for _ in range(2):
            response = (await client.post(checkout, headers=auth, json=payload)).raise_for_status().json()
            assert response["invoice_url"] == "https://t.me/$fixture_invoice"
        pinned = (await session.scalars(select(Order))).one()
        assert pinned.finance_trial["step"] == preview["step"] and pinned.finance_trial["focus"] == "spending"
        assert pinned.finance_focus is None and pinned.amount == 101 and pinned.source_trial_id == saved["id"]
        assert (await client.post(checkout, headers=auth, json={"birth_profile_id": first.id})).status_code == 200
        orders = (await session.scalars(select(Order).order_by(Order.id))).all()
        assert len(orders) == 2 and orders[1].finance_trial is None


async def test_stars_checkout_from_saved_pair_reuses_only_the_same_source(session, seeded_bot, monkeypatch):
    """Сверяет обе анкеты, владельца и выбранную пробу при повторном открытии счёта."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "telegram_api_test_environment", True)
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    monkeypatch.setattr(settings, "bot_test_mode", False)
    invoice = AsyncMock(return_value="https://t.me/$fixture_invoice")
    monkeypatch.setattr(miniapp_routes.TelegramBot, "create_invoice_link", invoice)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    seeded_bot.terms_url = None
    session.add(BotPaymentSetting(
        bot_id=seeded_bot.id, provider="telegram_stars", is_active=True,
        settings_encrypted=encrypt_json({"currency": "XTR", "test_mode": True, "prices_xtr": {"relationship_report": 101}}),
    ))
    flow = BotFlowService(session)
    user = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    stranger = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой"))
    first, second, other_first, other_second = [
        await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(name, "14.08.1992", "не знаю", "Бердск"))
        for owner, name in ((user, "Анна"), (user, "Павел"), (stranger, "Ирина"), (stranger, "Денис"))
    ]
    product = await ProductRepository(session).get_by_code(code="relationship_report", bot_id=seeded_bot.id)
    await session.commit()
    app = create_app()

    async def fixture_session():
        """Подключает тестовую базу без вызова платёжного API Telegram."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    base = f"/miniapp/{seeded_bot.id}"
    checkout = f"{base}/checkout/{product.id}"
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    foreign = {"X-Telegram-Init-Data": signed_init_data(67890)}
    pair = {"birth_profile_id": first.id, "partner_profile_id": second.id}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        preview = (await client.post(f"{base}/report-trial/{product.id}", headers=auth, json=pair)).raise_for_status().json()
        saved = (await client.post(f"{base}/saved-trials", headers=auth, json={
            "token": preview["save_token"], "text": "Проверим общую задачу.",
        })).raise_for_status().json()
        source_id = saved["id"]
        payload = {**pair, "source_trial_id": source_id}
        assert (await client.post(checkout, headers=auth, json={**payload, "partner_profile_id": None})).status_code == 409
        assert (await client.post(checkout, headers=foreign, json={
            "birth_profile_id": other_first.id, "partner_profile_id": other_second.id, "source_trial_id": source_id,
        })).status_code == 409
        invoice.assert_not_awaited()
        for _ in range(2):
            assert (await client.post(checkout, headers=auth, json=payload)).status_code == 200
        first_invoice, repeat = invoice.await_args_list
        assert first_invoice.kwargs["payload"] == repeat.kwargs["payload"]
        original = await session.get(SavedReportTrial, source_id)
        sibling = SavedReportTrial(
            user_id=user.id, product_id=product.id, profile_id=first.id, partner_id=second.id,
            fingerprint="c2" * 32, snapshot=original.snapshot, text="Другая проба", revision="f2" * 16,
        )
        session.add(sibling)
        await session.commit()
        assert (await client.post(checkout, headers=auth, json={**payload, "source_trial_id": sibling.id})).status_code == 200
        assert invoice.await_args.kwargs["payload"] != first_invoice.kwargs["payload"]
    orders = (await session.scalars(select(Order).where(
        Order.bot_id == seeded_bot.id, Order.user_id == user.id, Order.product_id == product.id,
    ).order_by(Order.id))).all()
    assert [order.source_trial_id for order in orders] == [source_id, sibling.id]
    assert all(order.finance_trial is None for order in orders)


async def test_vip_goal_trial_follows_purchase_while_earlier_trial_keeps_week_three(session, seeded_bot, tmp_path, monkeypatch):
    """Сверяет общий лист VIP, настройки соляра, прежнюю пробу и одну выдачу PDF."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    delivery = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_document", delivery)
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    owner = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    profile = await flow.create_birth_profile(seeded_bot.id, owner.id, BirthProfileInput(
        "Анна", "14.08.1992", "08:45", "Новосибирск",
    ))
    product = await ProductRepository(session).get_by_code(code="vip_all_reports", bot_id=seeded_bot.id)
    await session.commit()
    year = date.today().year + 1
    options = resolve_solar_options(profile, SolarSelection(year, "Лиссабон"))
    context = {**birth_profile_context(profile), "solar_options": options}
    astro = natal_ephemeris(context, product_code=product.code, include_yearly_calendar=False)
    steps = report_snapshot(astro, context, product_code=product.code)["practice_plan"]
    app = create_app()

    async def fixture_session():
        """Даёт витрине доступ к тестовой анкете и выбранному циклу соляра."""
        yield session

    app.dependency_overrides[get_session] = fixture_session
    auth = {"X-Telegram-Init-Data": signed_init_data()}
    base = f"/miniapp/{seeded_bot.id}"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        query = {"birth_profile_id": profile.id, "year": year, "city": "Лиссабон"}
        trial = (await client.post(f"{base}/report-trial/{product.id}", headers=auth, json=query)).raise_for_status().json()
        token = trial.pop("save_token")
        assert trial["step"] == steps[3] and trial["worksheet"]["title"] == "План одной цели"
        assert [label for label, _ in trial["worksheet"]["fields"]] == [
            "Шаг к годовой цели", "Время и бюджет", "Договорённость", "Дата и признак результата",
        ]
        legacy = issue_trial_save_token(owner, product_id=product.id, title=product.title, selection=query,
                                       trial={**trial, "step": steps[2], "worksheet": None})
        old_note = "Запланировала первый шаг к годовому приоритету."
        (await client.post(f"{base}/saved-trials", headers=auth, json={"token": legacy, "text": old_note})).raise_for_status()
        note = trial["worksheet"]["note_template"].replace(
            "Шаг к годовой цели —", "Шаг к годовой цели — Согласовать срок.",
        )
        saved = (await client.post(
            f"{base}/saved-trials", headers=auth, json={"token": token, "text": note},
        )).raise_for_status().json()
        different = (await client.post(f"{base}/report-trial/{product.id}", headers=auth, json={
            **query, "year": year + 1,
        })).raise_for_status().json()
        (await client.post(f"{base}/saved-trials", headers=auth, json={
            "token": different["save_token"], "text": "Другой год соляра.",
        })).raise_for_status()
        assert await session.scalar(select(func.count()).select_from(Order)) == 0
        order = await OrderRepository(session).create(
            bot_id=seeded_bot.id, user_id=owner.id, product_id=product.id, birth_profile_id=profile.id,
            amount=product.price, currency=product.currency, solar_options=options,
        )
        payment = Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock", provider_payment_id="vip-goal-payment",
                          status="pending")
        session.add(payment)
        await session.flush()
        service = PaymentProcessingService(session)
        paid = await service.succeed_mock_payment(payment_id=payment.id)
        repeat = await service.succeed_mock_payment(payment_id=payment.id)
        assert repeat.already_succeeded and paid.report.id == repeat.report.id
        delivery.assert_awaited_once()
        practice_url = f"{base}/reports/{paid.report.id}/practice"
        plan = (await client.get(practice_url, headers=auth)).raise_for_status().json()
        assert plan["vip_start"]["goal"]["fields"] == trial["worksheet"]["fields"]
        assert plan["trial_note"]["week"] == 4 and plan["trial_note"]["text"] == note
        assert plan["trial_note"]["worksheet_marker"] == trial["worksheet"]["note_marker"]
        assert plan["trial_note"]["exercise_transfer"] == {
            "exercise": "vipgoal", "values": ["Согласовать срок.", "", "", ""],
            "note_template": trial["worksheet"]["note_template"], "revision": saved["revision"],
        }
        assert {item["week"]: item["text"] for item in plan["trial_notes"]} == {3: old_note, 4: note}
        previous_week = await matching_trial_notes(session, paid.report, paid.report.chart_data["practice_plan"], week=3)
        assert len(previous_week) == 1 and previous_week[0]["text"] == old_note
        target = SimpleNamespace(chat=SimpleNamespace(type="private"), from_user=SimpleNamespace(id=12345), answer=AsyncMock())
        await send_linked_report_plan(target, state=SimpleNamespace(get_state=AsyncMock(return_value=None)),
                                      session=session, bot_id=seeded_bot.id, locator=f"plan_{paid.report.id}_vipgoal")
        response = target.answer.await_args
        assert response.args[0].startswith("План одной цели") and response.kwargs["protect_content"]
        assert response.kwargs["reply_markup"].inline_keyboard[0][0].callback_data.endswith(":vipgoal:start")
        assert response.kwargs["reply_markup"].inline_keyboard[1][0].callback_data.endswith(":vipgoal:transfer")
        entry = await session.get(SavedReportTrial, saved["id"])
        entry.created_at = paid.order.paid_at + timedelta(seconds=1)
        await session.commit()
        previous = (await client.get(practice_url, headers=auth)).raise_for_status().json()["trial_note"]
        assert previous["week"] == 3 and previous["text"] == old_note
