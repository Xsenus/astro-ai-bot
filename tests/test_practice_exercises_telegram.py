"""Проверяет пошаговое заполнение листов детского и обоих отчётов об отношениях."""

from dataclasses import asdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from itertools import count
from pathlib import Path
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
from app.models.payment import Payment
from app.models.product import Product
from app.models.saved_report_trial import SavedReportTrial
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.services.astro.relationship import SCENARIOS, pair_exercise_cards
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData
from app.services.bots.bot_manager import BotManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.processing import PaymentProcessingService
from app.services.reports.career import CAREER_PRODUCT, CAREER_TITLE
from app.services.reports.child_observations import child_observation_practice, child_observation_sheet
from app.services.reports.interactive_practice import interactive_practice
from app.services.reports.month_reminders import deliver_month_reminders
from app.services.reports.pair_conversation import pair_conversation
from app.services.reports.practice_exercises import (
    career_checkin, career_exercise, child_support_checkin, child_support_view, pair_agreement_finished, pair_agreement_view, pair_checkin_view,
    practice_exercises, render_exercise_note, replace_pair_checkin_day,
    support_exercise,
)
from app.services.reports.trial import build_report_trial
from app.services.reports.practice_plan import practice_plan
from app.services.telegram.dry_run import DryRunTelegramSession
from app.services.telegram_delivery import TelegramDeliveryResult, TelegramDeliveryService
from tests.test_miniapp_checkout import TOKEN, signed_init_data


@pytest.mark.parametrize(("value", "day"), [
    ("15.12.2026 · оба получили сообщение", "2026-12-15"),
    ("2026-12-15 — оба получили сообщение", "2026-12-15"),
    ("15 декабря 2026; оба получили сообщение", "2026-12-15"),
    ("31.11.2026 · оба получили сообщение", None),
    ("завтра · оба получили сообщение", None),
])
def test_pair_checkin_reads_date_from_both_note_formats(value, day):
    """Читает полный день в старой и новой записи без догадок о неполной дате."""
    conversation = pair_conversation({"questions": ["Как договориться?"]})
    note = conversation["note_template"].replace("Общий шаг —", "Общий шаг — Написать перед выездом")
    note = note.replace("Дата и признак результата —", f"Дата и признак результата — {value}")
    old_note = f"Мой взгляд\n\nВзгляд партнёра\n\nОбщий шаг\nНаписать перед выездом\n\nДата и признак результата\n{value}"
    current = pair_checkin_view(conversation, {2: {"text": note}})
    assert current == pair_checkin_view(conversation, {2: {"text": old_note}})
    assert current["step"] == "Написать перед выездом" and current["day"] == day
    assert current["criterion"] == ("оба получили сообщение" if day else value)
    for original in (note, old_note, f"{note.splitlines()[0]}\n\n{old_note}"):
        with_context = f"Свободная заметка\n\n{original}\n\nЕщё один блок."
        moved = replace_pair_checkin_day(conversation, with_context, date(2026, 12, 19), current["criterion"])
        assert moved.startswith("Свободная заметка\n\n") and moved.endswith("\n\nЕщё один блок.")
        assert pair_checkin_view(conversation, {2: {"text": moved}}) == {**current, "day": "2026-12-19"}


def test_career_checkin_keeps_a_complete_date_and_the_result_criterion():
    """Различает выбранную дату и свободную формулировку из сохранённых ответов."""
    plan = SimpleNamespace(product_code=CAREER_PRODUCT, steps=practice_plan(CAREER_PRODUCT))
    sheet = career_exercise(4, plan.steps[3])
    for timing, expected_day, criterion in (
        ("15 декабря 2026 — коллега сам начал", "2026-12-15", "коллега сам начал"),
        ("2026-12-15", "2026-12-15", ""),
        ("31.11.2026 · коллега сам начал", None, "31.11.2026 · коллега сам начал"),
        ("завтра", None, "завтра"),
    ):
        note = render_exercise_note(sheet, "", ["Роли оказались похожими.", "Повторю пробу.", timing])
        entries = {4: {"text": note, "revision": "a" * 32}}
        checkin = career_checkin(plan, entries)
        assert checkin["day"] == expected_day and checkin["criterion"] == criterion
        assert checkin["step"] == "Повторю пробу." and checkin["revision"] == "a" * 32
    assert career_checkin(plan, {4: {"text": "Была свободная запись.", "revision": "b" * 32}}) is None


def test_legacy_pair_has_agreement_without_rebuilding_pdf():
    """Восстанавливает оба упражнения из сохранённой темы старого заказа."""
    snapshot = {"comparison": {
        "questions": ["Как договориться?"], "partial": True,
        "signs": [{"body": "Солнце", "first": "Рак", "second": "Скорпион"}],
    }}
    report = SimpleNamespace(
        status="ready", pdf_file_path="existing.pdf", product_code="relationship_report", chart_data=snapshot,
    )
    plan = interactive_practice(report, None, paired=True)
    assert plan.pair_conversation["question"] == "Как договориться?"
    assert [(sheet.key, sheet.week) for sheet in practice_exercises(plan)] == [("talk", 2), ("agreement", 4)]
    old_lines = ["Отношения · Сверка договорённости", "Общий шаг —", "Каждый взгляд — Получилось вместе.",
                 "Следующая проба — Проверим в следующий выходной.", "Дата сверки —"]
    for separator in ("\n", "\n\n"):
        entries = {4: {"text": separator.join(old_lines)}}
        outcome = pair_agreement_view(plan.pair_conversation, plan.relationship_practice, entries)
        assert outcome["legacy"] == "Получилось вместе."
        assert outcome["next_step"] == "Проверим в следующий выходной."
        assert pair_agreement_finished(plan.relationship_practice, entries)
    assert set(snapshot) == {"comparison"}


def test_pair_cards_use_public_exercises_without_report_content():
    """Проверяет полный набор карточек и подстановку по названию из PDF."""
    private = "Анна, 12.01.1992, Москва, личное наблюдение"
    comparison = {"practices": [
        {"title": title, "basis": private, "situation": private, "question": private, "review_question": private}
        for title, *_ in SCENARIOS.values()
    ] + [{"title": private}]}
    cards = pair_exercise_cards(comparison)
    assert set(cards) == {title for title, *_ in SCENARIOS.values()}
    for title, _, question, _, review in SCENARIOS.values():
        text = cards[title]
        assert len(text) <= 256 and private not in text and question in text and review in text


def test_child_support_reads_partial_episodes_with_original_numbers():
    """Сравнивает заполненные эпизоды прежнего и нового шаблонов."""
    sheet = child_observation_practice(child_observation_sheet(date(2018, 4, 18), today=date(2026, 12, 1)))
    notes = sheet["note_template"].replace("Как обычно · 2 —", "Как обычно · 2 — Открыл тетрадь после подсказки.")
    notes = notes.replace("С изменением · 1 —", "С изменением · 1 — Открыл тетрадь сам.")
    notes = notes.replace("Решение на следующую неделю —", "Решение на следующую неделю — Дам время начать.")
    old_notes = "\n\n".join(notes.splitlines()[1:])
    context = child_support_view(sheet, {1: {"text": notes}})
    assert context == child_support_view(sheet, {1: {"text": old_notes}})
    assert context["groups"][0]["episodes"] == [{"number": 2, "text": "Открыл тетрадь после подсказки."}]
    assert context["groups"][1]["episodes"] == [{"number": 1, "text": "Открыл тетрадь сам."}]
    assert context["decision"] == "Дам время начать."
    assert child_support_view(sheet, {1: {"text": "Просто заметка"}}) is None


@pytest.mark.parametrize(("value", "day"), [
    ("15.12.2026", "2026-12-15"),
    ("15 декабря 2026", "2026-12-15"),
    ("31.11.2026", None),
    ("завтра", None),
])
def test_child_support_calendar_reads_both_note_formats(value, day):
    """Читает дату из сохранённых форм Mini App и Telegram."""
    observations = child_observation_practice(child_observation_sheet(date(2018, 4, 18), today=date(2026, 12, 1)))
    review = observations["support_review"]
    step = "Оставить время для самостоятельного начала."
    telegram = render_exercise_note(support_exercise(review), "", ["", "", step, value])
    web = review["activity"]["note_template"].replace("Что стоит повторить —", f"Что стоит повторить — {step}")
    web = web.replace("Дата сверки —", f"Дата сверки — {value}")
    assert child_support_checkin(observations, {4: {"text": telegram}}) == {"day": day, "step": step}
    assert child_support_checkin(observations, {4: {"text": web}}) == {"day": day, "step": step}
    assert child_support_checkin(observations, {1: {"text": telegram}}) is None


@pytest.mark.parametrize(("product_code", "sheet", "followup", "week", "title"), (
    ("child_report", "obs", "support", 1, "Лист наблюдений"),
    ("relationship_report", "talk", "agreement", 2, "Десять минут для разговора"),
    ("relationship_report", "request", "requestreview", 2, "Одна ясная просьба"),
    (CAREER_PRODUCT, "career1", None, 1, "Две роли для сравнения"),
))
async def test_paid_practice_exercise(session, seeded_bot, tmp_path, monkeypatch, product_code, sheet, followup, week, title):
    """Проверяет частичную запись, повторное заполнение, конфликт и закрытие доступа."""
    monkeypatch.setattr(settings, "miniapp_public_url", "")
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    sent = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
    monkeypatch.setattr(TelegramDeliveryService, "send_document", sent)
    seeded_bot.telegram_username = "astro_exercise_fixture_bot"
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(TOKEN)
    flow = BotFlowService(session)
    buyer = await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(12345, first_name="Анна"))
    await flow.upsert_user(seeded_bot.id, identity=TelegramUserData(67890, first_name="Другой покупатель"))
    birth_date = f"10.07.{date.today().year - 7}" if sheet == "obs" else "10.07.1992"
    profile = await flow.create_birth_profile(
        seeded_bot.id, buyer.id, BirthProfileInput("Анна", birth_date, "08:45", "Новосибирск"),
    )
    partner = await flow.create_birth_profile(
        seeded_bot.id, buyer.id, BirthProfileInput("Олег", "01.01.1991", "13:10", "Москва"),
    ) if sheet == "talk" else None
    product = await ProductRepository(session).get_by_code(code=product_code, bot_id=seeded_bot.id)
    if product_code == CAREER_PRODUCT:
        product = await ProductRepository(session).create(Product(
            bot_id=seeded_bot.id, code=CAREER_PRODUCT, title=CAREER_TITLE, price=Decimal("100"), currency="RUB",
        ))
    from_trial = "Открыла тетрадь после короткого сигнала."
    occupied_field = "Старый ответ из пробы."
    if sheet == "obs":
        for focus in (None, "rest"):
            trial = asdict(build_report_trial(product_code, profile, child_focus=focus))
            text = trial["worksheet"]["note_template"].replace("Как обычно · 1 —", f"Как обычно · 1 — {occupied_field}")
            text = text.replace("С изменением · 1 —", f"С изменением · 1 — {from_trial if focus is None else 'Другая ситуация.'}")
            session.add(SavedReportTrial(
                user_id=buyer.id, profile_id=profile.id, product_id=product.id, fingerprint=f"observations-{focus}",
                snapshot={"title": product.title, "trial": trial, "selection": {"child_focus": focus}},
                text=text, revision="trial-revision", review_text="Отдельный итог пробы.",
            ))
        await session.flush()
    order = await OrderRepository(session).create(
        bot_id=seeded_bot.id, user_id=buyer.id, product_id=product.id, birth_profile_id=profile.id,
        partner_profile_id=partner.id if partner else None, amount=product.price,
    )
    payment = Payment(bot_id=seeded_bot.id, order_id=order.id, provider="mock",
                      provider_payment_id=f"guided-practice-{sheet}", status="pending")
    session.add(payment)
    await session.flush()
    payments = PaymentProcessingService(session)
    first = await payments.succeed_mock_payment(payment_id=payment.id)
    assert first.sent_to_telegram and (await payments.succeed_mock_payment(payment_id=payment.id)).already_succeeded
    sent.assert_awaited_once()
    await session.commit()

    report_id = first.report.id
    link = f"plan_{report_id}_{sheet}"
    pdf = Path(first.report.pdf_file_path)
    html = pdf.with_suffix(".html").read_text(encoding="utf-8")
    assert f"https://t.me/astro_exercise_fixture_bot?start={link}" in html
    if followup:
        assert f"https://t.me/astro_exercise_fixture_bot?start=plan_{report_id}_{followup}" in html
    button = next(button for row in sent.await_args.kwargs["reply_markup"].inline_keyboard for button in row if button.text == title)
    assert button.callback_data == f"rexercise:{report_id}:{sheet}" and button.web_app is None

    transport = DryRunTelegramSession()
    requests = AsyncMock(wraps=transport.make_request)
    monkeypatch.setattr(transport, "make_request", requests)
    bot = Bot(token=TOKEN, session=transport)
    dispatcher = BotManager(async_sessionmaker(session.bind, expire_on_commit=False))._build_dispatcher(seeded_bot.id)
    serial = count(1)

    async def feed(value, *, callback=False, sender=12345, group=False):
        """Передаёт команды, кнопки и сообщения через настоящий диспетчер."""
        sequence = next(serial)
        actor = {"id": sender, "first_name": "Тест", "is_bot": False}
        message = {"message_id": sequence, "date": int(datetime.now(UTC).timestamp()), "from": actor,
                   "chat": {"id": -123 if group else sender, "type": "group" if group else "private"},
                   "text": "Кнопка" if callback else value}
        update = {"update_id": sequence}
        if callback:
            update["callback_query"] = {"id": str(sequence), "from": actor, "message": message,
                                        "chat_instance": "guided-practice", "data": value}
        else:
            update["message"] = message
        await dispatcher.feed_update(bot, Update.model_validate(update, context={"bot": bot}))
        return requests.await_args.args[1]

    def action(message, label):
        """Находит нативную кнопку по подписи в сообщении."""
        return next(button.callback_data for row in message.reply_markup.inline_keyboard for button in row if button.text == label)

    app = create_app()

    async def use_test_session():
        """Передаёт Mini App базу с тем же купленным отчётом."""
        yield session

    app.dependency_overrides[get_session] = use_test_session
    path = f"/miniapp/{seeded_bot.id}/reports/{report_id}/practice"
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    note_path = f"{path}/{week}/result"
    old = "Моя прежняя запись, сохранённая в Mini App."
    try:
        assert (await feed(button.callback_data, callback=True, sender=67890)).show_alert
        assert "личном чате" in (await feed(f"/start {link}", group=True)).text
        card = await feed(f"/start {link}")
        assert title in card.text and action(card, "Ответить по шагам").endswith(":start")
        if product_code == CAREER_PRODUCT:
            assert card.protect_content and "общий критерий" in card.text
        if followup:
            linked = await feed(f"/start plan_{report_id}_{followup}")
            followup_title = {
                "obs": "Сверка поддержки", "talk": "Сверка договорённости", "request": "Как сработала просьба",
            }[sheet]
            assert followup_title in linked.text
            first_question = await feed(action(linked, "Ответить по шагам"), callback=True)
            followup_count = {"obs": 4, "talk": 5, "request": 3}[sheet]
            assert f"Вопрос 1 из {followup_count}" in first_question.text
            await feed(action(first_question, "Отменить черновик"), callback=True)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local", headers=headers) as client:
            plan = (await client.get(path)).raise_for_status().json()
            (await client.put(note_path, json={"text": old, "revision": None, "plan_key": plan["plan_key"]})).raise_for_status()
            if partner:
                week_card = await feed(f"/start plan_{report_id}_w2")
                sharing = action(week_card, "Карточки для двоих")
                assert (await feed(sharing, callback=True, sender=67890)).show_alert
                assert (await feed(sharing, callback=True, group=True)).show_alert
                shared = await feed(sharing, callback=True)
                copied = [item.copy_text.text for row in shared.reply_markup.inline_keyboard for item in row
                          if item.copy_text]
                assert copied == list(plan["pair_cards"].values()) and copied
                assert all(text in shared.text for text in copied)
                assert all(value not in shared.text for value in ("Анна", "Олег", "Новосибирск", "13:10", old, "°"))
            else:
                assert not plan["pair_cards"]
            first_question = await feed(action(card, "Ответить по шагам"), callback=True)
            assert "Вопрос 1" in first_question.text and first_question.protect_content
            assert "Сократи" in (await feed("я" * 161)).text
            observation = "В понедельник стало проще начать. <личная запись> https://example.test"
            next_question = await feed(observation)
            assert "Вопрос 2" in next_question.text
            assert (await feed(action(first_question, "Пропустить"), callback=True)).show_alert
            draft = await feed(action(next_question, "К черновику"), callback=True)
            assert observation in draft.text and draft.protect_content and draft.parse_mode is None
            assert draft.link_preview_options.is_disabled
            before_save = (await client.get(path)).raise_for_status().json()
            assert before_save["weeks"][week - 1]["entry"]["text"] == old
            saved_card = await feed(action(draft, "Сохранить ответы"), callback=True)
            assert "Заполнено полей · 1 из" in saved_card.text and observation not in saved_card.text
            saved = (await client.get(path)).raise_for_status().json()
            record = saved["weeks"][week - 1]["entry"]
            assert record["text"].startswith(old) and observation in record["text"]
            assert saved["summary"]["completed"] == 0

            continued = await feed(action(saved_card, "Продолжить ответы"), callback=True)
            field = await feed(action(continued, "Поле 2"), callback=True)
            assert "Вопрос 2" in field.text
            another = "Договорились проверить похожий случай на следующей неделе."
            updated = await feed(another)
            assert another in updated.text and observation in updated.text
            fork = "Дополнение из Mini App."
            synced = (await client.put(note_path, json={"text": record["text"] + "\n\n" + fork,
                                                       "plan_key": plan["plan_key"], "revision": record["revision"]})).raise_for_status().json()
            assert fork in synced["weeks"][week - 1]["entry"]["text"]
            refused = await feed(action(updated, "Сохранить ответы"), callback=True)
            assert refused.show_alert and "в другом окне" in refused.text
            continued = await feed(action(saved_card, "Продолжить ответы"), callback=True)
            await feed(action(continued, "Поле 2"), callback=True)
            updated = await feed(another)
            recovered = await feed(action(updated, "Сохранить ответы"), callback=True)
            assert "Заполнено полей · 2 из" in recovered.text
            resumed = (await client.get(path)).raise_for_status().json()
            text = resumed["weeks"][week - 1]["entry"]["text"]
            assert text.startswith(old) and text.endswith(fork) and text.count(observation) == text.count(another) == 1
            assert resumed["starts_on"] == saved["starts_on"] and resumed["summary"]["completed"] == 0
            calendar_path = path + "-calendar.ics?period=pair"
            assert (await client.get(calendar_path)).status_code == 404
            if product_code == CAREER_PRODUCT:
                numbers = first.report.chart_data["numerology"]
                period = numbers["months"][1]["period"]
                final = career_exercise(4, first.report.chart_data["practice_plan"][3])
                compared, step, criterion = "Во второй пробе было больше интереса.", "Повторю наставничество.", "Коллега начнёт сам."
                final_note = render_exercise_note(final, "", [compared, step, f"{period}-17 · {criterion}"])
                checkin = (await client.put(f"{path}/4/result", json={
                    "plan_key": plan["plan_key"], "revision": None, "text": final_note,
                })).raise_for_status().json()
                assert checkin["career_month"]["next_review_on"] == f"{period}-17"
                week_four = await feed(f"/start plan_{report_id}_career4")
                month_button = action(week_four, "Открыть месяц сверки")
                assert (await feed(month_button, callback=True, sender=67890)).show_alert
                month_card = await feed(month_button, callback=True)
                assert month_card.protect_content and compared in month_card.text and criterion in month_card.text
                copy = action(month_card, "Сохранить шаг и дату")
                assert len(copy.encode()) <= 64
                assert (await feed(copy, callback=True, sender=67890)).show_alert
                await feed(copy, callback=True)
                assert (await feed(copy, callback=True)).show_alert
                month_path = path.removesuffix("/practice") + "/months"
                journal = (await client.get(month_path, params={"period": period})).raise_for_status().json()
                saved_month = next(month for month in journal["periods"] if month["period"] == period)
                assert saved_month["entry"]["intention"] == f"{step}\n\nПризнак результата · {criterion}"
                assert saved_month["entry"]["review_on"] == f"{period}-17" and saved_month["entry"]["text"] == ""
                assert not journal["reminders"]["enabled"]
                assert not journal["career_reference"]["can_reuse"]
                monkeypatch.setattr(settings, "practice_reminders_enabled", True)
                await client.put(month_path + "/reminders", json={"enabled": True})
                fake_send = AsyncMock(return_value=TelegramDeliveryResult(ok=True, simulated=True))
                monkeypatch.setattr(TelegramDeliveryService, "send_message", fake_send)
                factory = async_sessionmaker(session.bind, expire_on_commit=False)
                due = datetime.combine(date.fromisoformat(f"{period}-17"), time(10), ZoneInfo(numbers["timezone"]))
                assert await deliver_month_reminders(factory, now=due - timedelta(days=1)) == 0
                assert await deliver_month_reminders(factory, now=due) == 1
                assert await deliver_month_reminders(factory, now=due + timedelta(minutes=5)) == 0
                fake_send.assert_awaited_once()
                assert fake_send.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data == (
                    f"rmonth:{report_id}:{period.replace('-', '')}"
                )
                assert step not in fake_send.await_args.kwargs["text"]
            if sheet == "talk":
                agreement = "Писать до выезда, если меняется время"
                changed = text.replace("Общий шаг —", f"Общий шаг — {agreement}").replace(
                    "Дата и признак результата —",
                    "Дата и признак результата — 15.12.2026 · Оба узнали о переносе за час",
                )
                change = {"text": changed, "plan_key": plan["plan_key"],
                          "revision": resumed["weeks"][1]["entry"]["revision"]}
                recap = (await client.put(note_path, json=change)).raise_for_status().json()
                assert recap["pair_checkin"] == {
                    "day": "2026-12-15", "step": agreement, "criterion": "Оба узнали о переносе за час",
                }
                response = (await client.get(calendar_path)).raise_for_status()
                assert response.headers["cache-control"] == "private, no-store"
                assert "DTSTART;VALUE=DATE:20261215" in response.text
                assert agreement not in response.text and "Оба узнали" not in response.text
                assert f"start=plan_{report_id}_agreement" in response.text.replace("\r\n ", "")
                assert (await client.get(calendar_path, headers={"X-Telegram-Init-Data": ""})).status_code == 401
                assert (await client.get(calendar_path, headers={"X-Telegram-Init-Data":
                                                                 signed_init_data(67890)})).status_code == 404
                linked = await feed(f"/start plan_{report_id}_agreement")
                assert linked.protect_content and agreement in linked.text and "15.12.2026" in linked.text
                assert observation in linked.text and another in linked.text
                calendar_button = action(linked, "Скачать дату сверки (.ics)")
                assert (await feed(calendar_button, callback=True, sender=67890)).show_alert
                sent_calendar = await feed(calendar_button, callback=True)
                assert sent_calendar.protect_content and sent_calendar.document.filename == "astro-ai-pair-checkin.ics"
                telegram_calendar = sent_calendar.document.data.decode()
                assert telegram_calendar.split("DTSTAMP:", 1)[-1].split("\r\n", 1)[-1] == (
                    response.text.split("DTSTAMP:", 1)[-1].split("\r\n", 1)[-1]
                )
                move = action(linked, "Перенести дату сверки")
                assert (await feed(move, callback=True, sender=67890)).show_alert
                assert "Отправь полную дату" in (await feed(move, callback=True)).text
                assert "Укажи полную дату" in (await feed("31 ноября 2026")).text
                linked = await feed("19 декабря 2026")
                assert linked.protect_content and agreement in linked.text and "19.12.2026" in linked.text
                assert observation in linked.text and another in linked.text
                moved = (await client.get(calendar_path)).raise_for_status().text
                assert "DTSTART;VALUE=DATE:20261219" in moved
                assert next(line for line in moved.splitlines() if line.startswith("UID:")) in response.text
                old_sequence = next(int(line[9:]) for line in response.text.splitlines() if line.startswith("SEQUENCE:"))
                assert f"SEQUENCE:{old_sequence + 1}\r\n" in moved
                form = await feed(action(linked, "Ответить по шагам"), callback=True)
                next_question = await feed(action(form, "Пропустить"), callback=True)
                assert "Что заметил первый участник" in next_question.text
                next_question = await feed("Узнал о переносе заранее.")
                assert "Что заметил второй участник" in next_question.text
                next_question = await feed("Удобно писать перед выездом.")
                assert "Следующая проба" in next_question.text
                next_step = "Заранее сверить время в следующую субботу."
                next_question = await feed(next_step)
                draft = await feed(action(next_question, "К черновику"), callback=True)
                assert draft.protect_content and action(draft, "Поле 5")
                finished_card = await feed(action(draft, "Сохранить ответы"), callback=True)
                assert all(button.text != "Перенести дату сверки" for row in finished_card.reply_markup.inline_keyboard for button in row)
                assert (await feed(move, callback=True)).show_alert
                followup_saved = (await client.get(path)).raise_for_status().json()
                assert [row["value"] for row in followup_saved["pair_agreement"]["fields"]][1:3] == [
                    "Узнал о переносе заранее.", "Удобно писать перед выездом.",
                ]
                period = followup_saved["pair_month"]["period"]
                jump = action(finished_card, "Перенести пробу в план месяца")
                assert (await feed(jump, callback=True, sender=67890)).show_alert
                handoff = await feed(jump, callback=True)
                assert handoff.protect_content and next_step in handoff.text
                assert "Узнал о переносе" not in handoff.text and "Удобно писать" not in handoff.text
                copy = action(handoff, "Сохранить как шаг месяца")
                assert len(copy.encode()) <= 64
                assert (await feed(copy, callback=True, sender=67890)).show_alert
                await feed(copy, callback=True)
                assert (await feed(copy, callback=True)).show_alert
                month_path = f"/miniapp/{seeded_bot.id}/reports/{report_id}/months"
                months = (await client.get(month_path, params={"period": period})).raise_for_status().json()
                selected = next(month for month in months["periods"] if month["period"] == period)
                assert selected["entry"]["intention"] == next_step and selected["entry"]["text"] == ""
                assert not months["pair_reference"]["can_reuse"]
            if sheet == "obs":
                changed = text.replace("С изменением · 2 —", "С изменением · 2 — Сам выбрал картинку.")
                changed = changed.replace(
                    "Решение на следующую неделю —", "Решение на следующую неделю — Повторю выбор начала.",
                )
                change = {"text": changed, "plan_key": plan["plan_key"],
                          "revision": resumed["weeks"][0]["entry"]["revision"]}
                check = (await client.put(note_path, json=change)).raise_for_status().json()
                assert check["child_support"]["groups"][1]["episodes"] == [
                    {"number": 2, "text": "Сам выбрал картинку."},
                ]
                assert check["child_support"]["decision"] == "Повторю выбор начала."
                # Имитируем отчёт, выпущенный до добавления листа, с прежним планом и PDF.
                first.report.chart_data = {
                    key: value for key, value in first.report.chart_data.items() if key != "child_observations"
                }
                await session.commit()
                restored = (await client.get(path)).raise_for_status().json()
                assert restored["plan_key"] == check["plan_key"]
                assert restored["child_support"] == check["child_support"]
                assert restored["child_observations"]["age_band"] == check["child_observations"]["age_band"]
                linked = await feed(f"/start plan_{report_id}_support")
                assert linked.protect_content and linked.link_preview_options.is_disabled
                assert "Наблюдения первой недели" in linked.text and "2. Сам выбрал картинку." in linked.text
                assert old not in linked.text and fork not in linked.text
                calendar_path = path + "-calendar.ics?period=support"
                assert (await client.get(calendar_path)).status_code == 404
                review_path = f"{path}/4/result"
                support = restored["child_observations"]["support_review"]["activity"]["note_template"]
                step = "Повторю выбор начала по картинке."
                draft = support.replace("Что стоит повторить —", f"Что стоит повторить — {step}")
                draft = draft.replace("Дата сверки —", "Дата сверки — 15.12.2026")
                saved = (await client.put(review_path, json={
                    "plan_key": check["plan_key"], "text": draft, "revision": None,
                })).raise_for_status().json()
                assert saved["child_support_checkin"] == {"day": "2026-12-15", "step": step}
                calendar = (await client.get(calendar_path)).raise_for_status()
                assert calendar.headers["cache-control"] == "private, no-store"
                assert calendar.text.count("BEGIN:VEVENT") == 1 and "DTSTART;VALUE=DATE:20261215" in calendar.text
                assert step not in calendar.text and "Сам выбрал картинку" not in calendar.text
                assert f"start=plan_{report_id}_support" in calendar.text.replace("\r\n ", "")
                assert (await client.get(calendar_path, headers={"X-Telegram-Init-Data": ""})).status_code == 401
                assert (await client.get(calendar_path, headers={"X-Telegram-Init-Data":
                                                                 signed_init_data(67890)})).status_code == 404
                linked = await feed(f"/start plan_{report_id}_support")
                assert linked.protect_content and step in linked.text and "15.12.2026" in linked.text
                calendar_button = action(linked, "Скачать дату сверки (.ics)")
                assert (await feed(calendar_button, callback=True, sender=67890)).show_alert
                assert (await feed(calendar_button, callback=True, group=True)).show_alert
                sent = await feed(calendar_button, callback=True)
                assert sent.protect_content and sent.document.filename == "astro-ai-support-checkin.ics"
                assert b"DTSTART;VALUE=DATE:20261215" in sent.document.data
                pending = saved["child_support_outcome"]["current"]
                queue = await feed("/reviews")
                queued = f"rexercise:{report_id}:supportresult"
                assert any(button.callback_data == queued and button.text.endswith("К сверке поддержки")
                           for row in queue.reply_markup.inline_keyboard for button in row)
                assert (await feed(queued, callback=True, sender=67890)).show_alert
                assert (await feed(queued, callback=True, group=True)).show_alert
                form = await feed(queued, callback=True)
                assert form.protect_content and step in form.text
                question = await feed(action(form, "Ответить по шагам"), callback=True)
                assert "Что заметили при повторе" in question.text
                observed = "Выбрал картинку без напоминания."
                await feed(observed)
                next_step = "Предложим те же карточки на следующей неделе."
                draft = await feed(next_step)
                assert observed in draft.text and next_step in draft.text
                await feed(action(draft, "Сохранить ответы"), callback=True)
                refreshed = (await client.get(path)).raise_for_status().json()
                item = refreshed["child_support_outcome"]["current"]
                assert item["key"] == pending["key"] and item["revision"]
                assert (item["observed"], item["decision"]) == (observed, next_step)
                assert refreshed["child_support_outcome"]["next_review"] is None
                assert refreshed["weeks"] == saved["weeks"]
                period = refreshed["child_month"]["period"]
                months_path = path.removesuffix("/practice") + "/months"
                monthly = (await client.get(months_path, params={"period": period})).raise_for_status().json()
                source = monthly["child_reference"]
                assert source["observed"] == observed and source["step"] == next_step and source["can_reuse"]
                finished_card = await feed(queued, callback=True)
                carry = action(finished_card, "Продолжить в плане месяца")
                assert carry == f"rmonth:{report_id}:{period.replace('-', '')}:support"
                assert (await feed(carry, callback=True, sender=67890)).show_alert
                assert (await feed(carry, callback=True, group=True)).show_alert
                reading = await feed(carry, callback=True)
                assert reading.protect_content and reading.link_preview_options.is_disabled
                assert observed in reading.text and next_step in reading.text
                stale_copy = action(reading, "Сохранить как шаг месяца")
                assert len(stale_copy.encode()) <= 64
                assert (await feed(stale_copy, callback=True, sender=67890)).show_alert
                queue = await feed("/reviews")
                assert all(button.callback_data != queued for row in queue.reply_markup.inline_keyboard for button in row)

                outcome_path = path + "/support-outcome"
                edit = {"checkin_key": pending["key"], "observed": "Уточнённое наблюдение.",
                        "decision": next_step, "revision": None}
                assert (await client.put(outcome_path, json=edit)).status_code == 409
                assert (await client.put(outcome_path, json=edit, headers={"X-Telegram-Init-Data":
                                                                         signed_init_data(67890)})).status_code == 404
                assert (await client.put(outcome_path, json={
                    **edit, "observed": "", "revision": item["revision"],
                })).status_code == 422
                moved = (await client.put(review_path, json={
                    "plan_key": check["plan_key"], "text": saved["weeks"][3]["entry"]["text"]
                    .replace("15.12.2026", "20.12.2026"), "revision": saved["weeks"][3]["entry"]["revision"],
                })).raise_for_status().json()
                revised = moved["child_support_outcome"]
                assert "child_month" not in moved
                assert (await feed(stale_copy, callback=True)).show_alert
                assert revised["next_review"]["next_review_on"] == "2026-12-20"
                assert revised["current"]["key"] != item["key"] and revised["history"] == [item]
                assert revised["comparison"]["previous"] == {
                    "day": "2026-12-15", "observed": observed, "decision": next_step,
                }
                context_card = await feed(queued, callback=True)
                assert context_card.protect_content and "Прошлая сверка того же шага · 15.12.2026" in context_card.text
                assert observed in context_card.text and next_step in context_card.text
                assert (await client.put(outcome_path, json={**edit, "revision": item["revision"]})).status_code == 409
                repeat_observed = "Показал ту же карточку после прогулки."
                repeat_result = (await client.put(outcome_path, json={
                    "checkin_key": revised["current"]["key"], "observed": repeat_observed,
                    "decision": "Предложим карточки и перед выходом.", "revision": None,
                })).raise_for_status().json()["child_support_outcome"]
                assert repeat_result["current"]["observed"] == repeat_observed
                paired = await feed(queued, callback=True)
                assert "Текущая сверка · 20.12.2026" in paired.text and repeat_observed in paired.text
                assert paired.text.index(observed) < paired.text.index(repeat_observed)
                reading = await feed(action(paired, "Продолжить в плане месяца"), callback=True)
                selected = action(reading, "Сохранить как шаг месяца")
                assert selected != stale_copy
                await feed(selected, callback=True)
                updated = (await client.get(months_path, params={"period": period})).raise_for_status().json()
                chosen = next(month for month in updated["periods"] if month["period"] == period)
                assert chosen["entry"]["intention"] == "Предложим карточки и перед выходом." and not chosen["entry"]["text"]
                assert not updated["child_reference"]["can_reuse"]
                assert (await feed(selected, callback=True)).show_alert
                next_plan = (await client.get(path)).raise_for_status().json()
                assert next_plan["child_month"]["period"] > period
                fourth = moved["weeks"][3]["entry"]
                earlier = (await client.put(review_path, json={
                    "plan_key": check["plan_key"], "text": fourth["text"].replace("20.12.2026", "15.12.2026"),
                    "revision": fourth["revision"],
                })).raise_for_status().json()
                assert "comparison" not in earlier["child_support_outcome"]
                assert earlier["child_support_outcome"]["current"]["observed"] == observed
                changed_step = (await client.put(review_path, json={
                    "plan_key": check["plan_key"], "text": fourth["text"].replace(step, "Дать выбрать время начала"),
                    "revision": earlier["weeks"][3]["entry"]["revision"],
                })).raise_for_status().json()
                assert "comparison" not in changed_step["child_support_outcome"]
                cleared = (await client.put(review_path, json={
                    "plan_key": check["plan_key"], "text": "", "revision": changed_step["weeks"][3]["entry"]["revision"],
                })).raise_for_status().json()
                assert cleared["child_support_outcome"] == {
                    "current": None, "history": [repeat_result["current"], item], "next_review": None,
                }
                assert (await client.get(calendar_path)).status_code == 404

                before = (await client.get(path)).raise_for_status().json()
                preview = before["trial_note"]
                assert preview["observation_answers"] == [occupied_field, "", from_trial, "", ""]
                assert preview["review_text"] == "Отдельный итог пробы."
                week_card = await feed(f"/start plan_{report_id}_w1")
                saved_trial = await feed(action(week_card, "Заметка из бесплатной пробы"), callback=True)
                from_journal = action(saved_trial, "Перенести ответы из пробы")
                assert (await feed(from_journal, callback=True, sender=67890)).show_alert
                assert (await feed(from_journal, callback=True, group=True)).show_alert
                observation_card = await feed(f"/start {link}")
                draft = await feed(action(observation_card, "Продолжить ответы"), callback=True)
                await feed(action(draft, "Поле 4"), callback=True)
                manual = "Сам выбрал картинку без подсказки."
                manual_draft = await feed(manual)
                transfer = action(manual_draft, "Перенести ответы из пробы")
                combined = await feed(transfer, callback=True)
                assert combined.protect_content and all(word in combined.text for word in (manual, from_trial, observation))
                assert occupied_field not in combined.text and preview["review_text"] not in combined.text
                assert (await feed(transfer, callback=True)).show_alert
                before_save = (await client.get(path)).raise_for_status().json()
                assert before_save["weeks"][0]["entry"] == before["weeks"][0]["entry"]
                await feed(action(combined, "Сохранить ответы"), callback=True)
                final_plan = (await client.get(path)).raise_for_status().json()
                final_note = final_plan["weeks"][0]["entry"]["text"]
                assert final_note.startswith(old) and final_note.endswith(fork)
                assert final_note.count(from_trial) == 1 and occupied_field not in final_note
                assert final_plan["child_support"]["groups"][1]["episodes"] == [
                    {"number": 1, "text": from_trial}, {"number": 2, "text": manual},
                ]
                support_card = await feed(f"/start plan_{report_id}_support")
                assert from_trial in support_card.text and manual in support_card.text
                repeated = await feed(from_journal, callback=True)
                assert repeated.show_alert and "уже заполнены" in repeated.text
            if sheet == "request":
                personal_request = "Сообщи сразу, как изменится время встречи."
                response = "Предложил писать, пока ещё в офисе."
                changed = text.replace("Просьба —", f"Просьба — {personal_request}")
                changed = changed.replace("Отклик —", f"Отклик — {response}")
                updated = (await client.put(note_path, json={
                    "text": changed, "plan_key": plan["plan_key"],
                    "revision": resumed["weeks"][1]["entry"]["revision"],
                })).raise_for_status().json()
                review = updated["request_review"]
                assert review["previous"] == [
                    {"label": "Просьба", "value": personal_request}, {"label": "Отклик", "value": response},
                ]
                first.report.chart_data = {
                    key: value for key, value in first.report.chart_data.items() if key != "relationship_practice"
                }
                await session.commit()
                restored = (await client.get(path)).raise_for_status().json()
                assert restored["plan_key"] == plan["plan_key"] and restored["request_review"] == review
                assert (await client.get(path, headers={"X-Telegram-Init-Data": signed_init_data(67890)})).status_code == 404
                linked = await feed(f"/start plan_{report_id}_requestreview")
                assert linked.protect_content and linked.link_preview_options.is_disabled
                assert personal_request in linked.text and response in linked.text and observation not in linked.text
                assert review["fields"][0]["example"] in linked.text
                assert (await feed(action(linked, "Ответить по шагам"), callback=True, sender=67890)).show_alert
                first_question = await feed(action(linked, "Ответить по шагам"), callback=True)
                assert "Что получилось" in first_question.text
                new_outcome = "В следующий раз предупредил за два часа."
                next_question = await feed(new_outcome)
                draft = await feed(action(next_question, "К черновику"), callback=True)
                await feed(action(draft, "Сохранить ответы"), callback=True)
                recorded = (await client.get(path)).raise_for_status().json()
                assert new_outcome in recorded["weeks"][3]["entry"]["text"]
                assert recorded["weeks"][1]["entry"]["text"] == changed
                assert recorded["request_review"]["previous"] == review["previous"]
            order.status = "refunded"
            await session.commit()
            assert (await feed(action(recovered, "Продолжить ответы"), callback=True)).show_alert
            assert "Упражнение недоступно" in (await feed(f"/start {link}")).text
            assert (await client.get(path)).status_code == 404
            assert (await client.get(calendar_path)).status_code == 404
    finally:
        await bot.session.close()
