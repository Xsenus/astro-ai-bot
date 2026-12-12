"""Русский комментарий: дополнительные тесты Telegram handler paths без live Telegram API.

Тесты используют простые fake Message/CallbackQuery объекты и проверяют, что
FSM, меню отчётов, создание оплат, resend и support fallback работают локально.
"""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from aiogram import Bot as TelegramBot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import SendDocument

from app.bot.handlers import my_reports as my_reports_handlers
from app.bot.handlers import payments as payment_handlers
from app.bot.handlers import profile as profile_handlers
from app.bot.handlers import reports as report_handlers
from app.bot.handlers import start as start_handlers
from app.bot.handlers import support as support_handlers
from app.bot.keyboards.main import BTN_MINI, BTN_MY_REPORTS, BTN_PRODUCTS, BTN_SUPPORT
from app.config import settings
from app.models.admin_log import AdminLog
from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import Report
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.services.payments.manager import PaymentProviderManager
from app.services.bots.token_crypto import TokenCrypto
from app.services.telegram.dry_run import DryRunTelegramSession


class FakeMessage:
    """Русский комментарий: минимальный fake Telegram Message с answer-историей."""

    def __init__(self, text: str = "", telegram_id: int = 950001, *, has_user: bool = True):
        """Русский комментарий: сохраняет текст и from_user для handler-ов."""
        self.text = text
        self.from_user = (
            SimpleNamespace(id=telegram_id, username=f"user_{telegram_id}", first_name="Test", last_name="User")
            if has_user
            else None
        )
        self.answers: list[tuple[str, dict]] = []

    async def answer(self, text: str, **kwargs):
        """Русский комментарий: вместо Telegram API сохраняет ответ локально."""
        self.answers.append((text, kwargs))
        return None


class FakeCallback:
    """Русский комментарий: минимальный fake CallbackQuery для callback handlers."""

    def __init__(self, data: str, message: FakeMessage, telegram_id: int = 950001):
        """Русский комментарий: хранит callback data, fake message и fake from_user."""
        self.data = data
        self.message = message
        self.from_user = SimpleNamespace(id=telegram_id, username=f"user_{telegram_id}", first_name="Test", last_name="User")
        self.answer_count = 0

    async def answer(self, *args, **kwargs):
        """Русский комментарий: отмечает подтверждение callback без Telegram API."""
        self.answer_count += 1
        return None


async def _user_profile_order_payment(session, seeded_bot, telegram_id: int = 950001):
    """Русский комментарий: готовит пользователя, профиль, заказ и mock payment для handler-тестов."""
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=seeded_bot.id,
        telegram_id=telegram_id,
        username=f"handler_{telegram_id}",
        first_name="Handler",
        last_name="Tester",
    )
    profile = await BirthProfileRepository(session).create(
        bot_id=seeded_bot.id,
        user_id=user.id,
        name="Handler Tester",
        birth_date=date(1992, 8, 14),
        birth_time=time(8, 45),
        birth_city="Москва",
        timezone="Europe/Moscow",
    )
    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    order = Order(
        bot_id=seeded_bot.id,
        user_id=user.id,
        birth_profile_id=profile.id,
        product_id=product.id,
        amount=Decimal(product.price),
        currency=product.currency,
        status="awaiting_payment",
    )
    session.add(order)
    await session.flush()
    payment = await PaymentProviderManager(session).create_payment(
        bot_id=seeded_bot.id,
        order_id=order.id,
        amount=Decimal(product.price),
        currency=product.currency,
        description="handler payment",
    )
    await session.commit()
    return SimpleNamespace(user=user, profile=profile, product=product, order=order, payment=payment)


@pytest.mark.parametrize("photo_available", [True, False])
async def test_welcome_image_and_text_fallback(session, seeded_bot, photo_available):
    """После приветствия анкета открывается и при недоступной отправке фото."""
    chat_id = 951000
    msg = FakeMessage("/start", telegram_id=chat_id)
    photos = []

    async def answer_photo(photo, **kwargs):
        """Имитирует отправку картинки без обращения к Telegram."""
        if not photo_available:
            raise OSError("test image upload failed")
        rows = kwargs["reply_markup"].inline_keyboard
        assert [button.callback_data for button in rows[0]] == ["welcome:products", "welcome:reports"]
        photos.append(kwargs["caption"])

    msg.answer_photo = answer_photo
    key = StorageKey(bot_id=seeded_bot.id, chat_id=chat_id, user_id=chat_id)
    state = FSMContext(storage=MemoryStorage(), key=key)
    await start_handlers.start(msg, state, seeded_bot.id, session)
    if photo_available:
        assert photos == [seeded_bot.welcome_text]
    else:
        assert msg.answers[0][0] == seeded_bot.welcome_text
    assert "Шаг 1 из 4" in msg.answers[-1][0]
    assert msg.answers[-1][1]["reply_markup"].keyboard


@pytest.mark.parametrize("route", ["products", "reports"])
async def test_welcome_shortcut_exits_profile_and_uses_tapping_user(session, seeded_bot, route):
    """Быстрые кнопки выходят из анкеты и показывают личные PDF нажавшего пользователя."""
    key = StorageKey(bot_id=seeded_bot.id, chat_id=61, user_id=61)
    state = FSMContext(storage=MemoryStorage(), key=key)
    await state.update_data(name="Анна")
    user = await UserRepository(session).get_or_create_telegram_user(
        bot_id=seeded_bot.id, telegram_id=61, username="reader", first_name="Reader", last_name=None
    )
    callback = FakeCallback("welcome:" + route, FakeMessage(telegram_id=99), user.telegram_id)
    await start_handlers.welcome_shortcut(callback, state, seeded_bot.id, session)
    assert callback.answer_count == 1 and await state.get_data() == {}
    assert ("У тебя пока" if route == "reports" else "Выбери полный") in callback.message.answers[0][0]


async def test_returning_start_suggests_month_and_allows_an_explicit_new_profile(session, seeded_bot):
    """Возвращает владельца анкеты в меню и открывает ввод имени по кнопке."""
    fixture = await _user_profile_order_payment(session, seeded_bot)
    chat_id = fixture.user.telegram_id
    msg = FakeMessage("/start", telegram_id=chat_id)
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=seeded_bot.id, chat_id=chat_id, user_id=chat_id))
    await start_handlers.start(msg, state, seeded_bot.id, session)
    assert await state.get_state() is None
    text, options = msg.answers[-1]
    assert text == "С возвращением! Анкета сохранена." and options["protect_content"]
    actions = [item.callback_data for row in options["reply_markup"].inline_keyboard for item in row]
    assert {"pmonth:home", "welcome:profile", "welcome:reports", "sky:now"} <= set(actions)
    await start_handlers.welcome_shortcut(FakeCallback("welcome:profile", msg, chat_id), state, seeded_bot.id, session)
    assert await state.get_state() == profile_handlers.BirthProfileStates.name.state
    assert "Чьё имя указать в новой анкете" in msg.answers[-1][0]
    assert (await session.scalars(select(BirthProfile.id))).all() == [fixture.profile.id]


async def test_menu_and_commands_are_never_profile_values():
    """Команда и кнопка не могут стать именем или городом, выход очищает анкету."""
    for text in ("/start", "/cancel", "/reports", "/unknown", BTN_MINI, BTN_MY_REPORTS, BTN_PRODUCTS, BTN_SUPPORT):
        assert not profile_handlers.is_profile_reply(FakeMessage(text))
    assert profile_handlers.is_profile_reply(FakeMessage("Новосибирск"))
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=3, user_id=3))
    await state.update_data(name="Анна")
    await profile_handlers.cancel_profile(FakeMessage("/cancel"), state)
    assert await state.get_data() == {}


async def test_profile_fsm_validation_and_happy_path(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: покрывает FSM profile handler: ошибки и успешный мини-отчёт."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=seeded_bot.id, chat_id=951001, user_id=951001))
    start_msg = FakeMessage("/profile", telegram_id=951001)
    await profile_handlers.start_profile_collection(start_msg, state)
    assert start_msg.answers and "Как тебя зовут" in start_msg.answers[-1][0]

    bad_name = FakeMessage("x", telegram_id=951001)
    await profile_handlers.birth_name(bad_name, state)
    assert bad_name.answers

    good_name = FakeMessage("Анна", telegram_id=951001)
    await profile_handlers.birth_name(good_name, state)
    bad_date = FakeMessage("31.02.2020", telegram_id=951001)
    await profile_handlers.birth_date(bad_date, state)
    assert bad_date.answers
    good_date = FakeMessage("\ufeffД. Р.: 14.08.1992 г. р.\u200e", telegram_id=951001)
    await profile_handlers.birth_date(good_date, state)
    first_unknown = good_date.answers[-1][1]["reply_markup"].inline_keyboard[0][0]
    assert first_unknown.text == "Не знаю время"
    interval = FakeMessage("8–9 утра", telegram_id=951001)
    await profile_handlers.birth_time(interval, state)
    assert "интервал времени" in interval.answers[-1][0] and "Не знаю время" in interval.answers[-1][0]
    assert "birth_time" not in await state.get_data()
    estimate = FakeMessage("около 8:40", telegram_id=951001)
    await profile_handlers.birth_time(estimate, state)
    current_unknown = estimate.answers[-1][1]["reply_markup"].inline_keyboard[0][0]
    assert current_unknown.text == "Не знаю время"
    monkeypatch.setattr(profile_handlers, "Message", FakeMessage)
    await profile_handlers.birth_input_selected(FakeCallback(first_unknown.callback_data, estimate, 951001), state, session, seeded_bot.id)
    assert "birth_time" not in await state.get_data()
    await profile_handlers.birth_input_selected(FakeCallback(current_unknown.callback_data, estimate, 951001), state, session, seeded_bot.id)
    assert (await state.get_data())["birth_time"] is None and "Шаг 4 из 4" in estimate.answers[-1][0]
    await profile_handlers.birth_time(FakeMessage("08:45", telegram_id=951001), state)

    no_user = FakeMessage("Москва", telegram_id=951001, has_user=False)
    await profile_handlers.birth_city(no_user, state, session=session, bot_id=seeded_bot.id)
    assert "Telegram-пользователя" in no_user.answers[-1][0]

    # Повторяем state после ветки no_user, потому что handler очищает FSM.
    await state.update_data(name="Анна", birth_date="14.08.1992", birth_time="08:45")
    happy = FakeMessage("Москва", telegram_id=951001)
    await profile_handlers.birth_city(happy, state, session=session, bot_id=seeded_bot.id)
    assert any("Спасибо" in text for text, _ in happy.answers)
    assert not any("Выбери полный" in text for text, _ in happy.answers)
    assert any(button.callback_data == "welcome:products"
               for row in happy.answers[-1][1]["reply_markup"].inline_keyboard for button in row)
    report = await session.scalar(select(Report).where(Report.product_code == "free_mini_report"))
    buttons = [button for _, kwargs in happy.answers if kwargs.get("reply_markup")
               for row in getattr(kwargs["reply_markup"], "inline_keyboard", ()) for button in row]
    link, = [button.web_app.url for button in buttons if button.text == "Разобрать карту"]
    assert link == f"https://miniapp.example/miniapp/{seeded_bot.id}?view=profile&mini_chart={report.id}"
    profile_id = await session.scalar(select(Order.birth_profile_id).where(Order.id == report.order_id))
    compare, = [button.web_app.url for button in buttons if button.text == "Сравнить полные отчёты"]
    assert compare == f"https://miniapp.example/miniapp/{seeded_bot.id}?view=choose-report&profile={profile_id}"


async def test_profile_date_choice_keeps_time_pasted_with_the_date(session, seeded_bot, monkeypatch):
    """Выбранная дата сохраняет часы из сообщения и сразу открывает ввод города."""
    monkeypatch.setattr(profile_handlers, "Message", FakeMessage)
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=seeded_bot.id, chat_id=951001, user_id=951001))
    await state.set_state(profile_handlers.BirthProfileStates.birth_date)
    pasted = FakeMessage("03/08/1992 8:45 PM", telegram_id=951001)
    await profile_handlers.birth_date(pasted, state)
    options = pasted.answers[-1][1]["reply_markup"].inline_keyboard[0]
    assert [button.text for button in options] == ["03.08.1992", "08.03.1992"]
    await profile_handlers.birth_input_selected(FakeCallback(options[1].callback_data, pasted, 951001), state, session, seeded_bot.id)
    assert await state.get_state() == profile_handlers.BirthProfileStates.birth_city.state
    details = await state.get_data()
    assert details["birth_date"] == "08.03.1992" and details["birth_time"] == "20:45"
    assert details["combined_birth_time"] is None
    assert "08.03.1992" in pasted.answers[-1][0] and "20:45" in pasted.answers[-1][0]

    await state.set_state(profile_handlers.BirthProfileStates.birth_date)
    exact = FakeMessage("1992-08-14T08:45", telegram_id=951001)
    await profile_handlers.birth_date(exact, state)
    assert await state.get_state() == profile_handlers.BirthProfileStates.birth_city.state
    assert len(exact.answers) == 1 and "Шаг 4 из 4" in exact.answers[0][0]
    assert (await state.get_data())["birth_time"] == "08:45"


async def test_profile_keeps_pasted_city_through_date_time_and_place_choices(session, seeded_bot, monkeypatch):
    """Проверяет путь от одной строки до сохранения после трёх последовательных уточнений."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(profile_handlers, "Message", FakeMessage)
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=seeded_bot.id, chat_id=951001, user_id=951001))
    await state.set_state(profile_handlers.BirthProfileStates.birth_date)
    await state.update_data(name="Анна")
    conflict = FakeMessage("Место рождения: Киров\nРождение: 03/08/1992\nГород: Москва", telegram_id=951001)
    await profile_handlers.birth_date(conflict, state, session, seeded_bot.id)
    assert "два значения" in conflict.answers[-1][0] and await session.scalar(select(BirthProfile.id)) is None
    assert await state.get_state() == profile_handlers.BirthProfileStates.birth_date.state
    pasted = FakeMessage("Место рождения: Киров\nВремя рождения: полдевятого\nДата рождения: 03/08/1992", telegram_id=951001)
    await profile_handlers.birth_date(pasted, state, session, seeded_bot.id)
    dates = pasted.answers[-1][1]["reply_markup"].inline_keyboard[0]
    assert [button.text for button in dates] == ["03.08.1992", "08.03.1992"]
    await profile_handlers.birth_input_selected(FakeCallback(dates[0].callback_data, pasted, 951001), state, session, seeded_bot.id)
    clocks = pasted.answers[-1][1]["reply_markup"].inline_keyboard[0]
    assert [button.text for button in clocks] == ["08:30", "20:30"]
    await profile_handlers.birth_input_selected(FakeCallback(clocks[1].callback_data, pasted, 951001), state, session, seeded_bot.id)
    assert await session.scalar(select(BirthProfile.id)) is None
    choices = pasted.answers[-1][1]["reply_markup"].inline_keyboard
    location = next(button for row in choices for button in row if "Кировская область" in button.text)
    await profile_handlers.birth_city_selected(FakeCallback(location.callback_data, pasted, 951001), state, session, seeded_bot.id)
    profile = (await session.scalars(select(BirthProfile))).one()
    assert (profile.birth_date, profile.birth_time, profile.timezone) == (date(1992, 8, 3), time(20, 30), "Europe/Kirov")
    assert any("03.08.1992 · 20:30 · Киров" in message for message, _ in pasted.answers)
    assert await state.get_state() is None


async def test_profile_keeps_pasted_city_when_only_part_of_day_is_known(session, seeded_bot, monkeypatch):
    """Сохраняет место из строки и для разбора по дате просит явное подтверждение."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(profile_handlers, "Message", FakeMessage)
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=seeded_bot.id, chat_id=951001, user_id=951001))
    await state.set_state(profile_handlers.BirthProfileStates.birth_date)
    await state.update_data(name="Анна")
    pasted = FakeMessage("14.08.1992, днём, Искитим", telegram_id=951001)
    await profile_handlers.birth_date(pasted, state, session, seeded_bot.id)
    assert await state.get_state() == profile_handlers.BirthProfileStates.birth_time.state
    prompt, kwargs = pasted.answers[-1]
    assert "период суток" in prompt and "14.08.1992" in prompt and "Искитим" in prompt
    button = kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.text == "Не знаю время"
    assert await session.scalar(select(BirthProfile.id)) is None
    await profile_handlers.birth_input_selected(FakeCallback(button.callback_data, pasted, 951001), state, session, seeded_bot.id)
    profile = (await session.scalars(select(BirthProfile))).one()
    assert profile.birth_date == date(1992, 8, 14) and profile.birth_time is None
    assert profile.birth_city.startswith("Искитим")
    assert any("Карта по дате рождения" in text for text, _ in pasted.answers)
    assert await state.get_state() is None


async def test_profile_pasted_time_with_dst_asks_for_the_local_offset(session, seeded_bot, monkeypatch):
    """Сохраняет местное время после выбора UTC-смещения даже при вводе всех данных сразу."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(profile_handlers, "Message", FakeMessage)
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=seeded_bot.id, chat_id=951001, user_id=951001))
    await state.set_state(profile_handlers.BirthProfileStates.birth_date)
    await state.update_data(name="Анна")
    pasted = FakeMessage("27.10.2024\n02 30\nАмстердам", telegram_id=951001)
    await profile_handlers.birth_date(pasted, state, session, seeded_bot.id)
    assert await state.get_state() == profile_handlers.BirthProfileStates.birth_offset.state
    assert await session.scalar(select(BirthProfile.id)) is None
    rows = pasted.answers[-1][1]["reply_markup"].inline_keyboard
    offset = next(row[0] for row in rows if "UTC+01:00" in row[0].text)
    await profile_handlers.birth_offset_selected(FakeCallback(offset.callback_data, pasted, 951001), state, session, seeded_bot.id)
    profile = (await session.scalars(select(BirthProfile))).one()
    assert profile.birth_time == time(2, 30) and profile.birth_utc_offset_seconds == 3600
    assert any("27.10.2024 · 02:30 (UTC+01:00) · Амстердам" in message for message, _ in pasted.answers)


@pytest.mark.parametrize("typed_offset", ("+01:00", "+03:00"))
async def test_profile_checks_pasted_offset_against_the_city(session, seeded_bot, monkeypatch, typed_offset):
    """Принимает совпавшее смещение и позволяет исправить ошибочное без повторного ввода анкеты."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    monkeypatch.setattr(profile_handlers, "Message", FakeMessage)
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=seeded_bot.id, chat_id=951001, user_id=951001))
    await state.set_state(profile_handlers.BirthProfileStates.birth_date)
    await state.update_data(name="Анна")
    pasted = FakeMessage(f"2024-10-27T02:30{typed_offset}, Амстердам", telegram_id=951001)
    await profile_handlers.birth_date(pasted, state, session, seeded_bot.id)
    if typed_offset == "+03:00":
        assert await state.get_state() == profile_handlers.BirthProfileStates.birth_offset.state
        assert await session.scalar(select(BirthProfile.id)) is None
        rows = pasted.answers[-1][1]["reply_markup"].inline_keyboard
        option = next(row[0] for row in rows if row[0].text.startswith("UTC+01:00"))
        callback = FakeCallback(option.callback_data, pasted, 951001)
        await profile_handlers.birth_offset_selected(callback, state, session, seeded_bot.id)
    profile = (await session.scalars(select(BirthProfile))).one()
    assert (profile.birth_time, profile.birth_utc_offset_seconds) == (time(2, 30), 3600)
    assert any("27.10.2024 · 02:30 (UTC+01:00) · Амстердам" in message for message, _ in pasted.answers)
    assert await state.get_state() is None


async def test_report_menu_and_my_reports_paths(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: покрывает меню отчётов, список отчётов и resend callback."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    no_paid_bot = seeded_bot
    for product in await ProductRepository(session).list_for_bot(no_paid_bot.id):
        if product.code != "free_mini_report":
            product.is_active = False
    empty_message = FakeMessage("/reports")
    await report_handlers.send_products_menu(empty_message, session=session, bot_id=no_paid_bot.id)
    assert "Пока нет" in empty_message.answers[-1][0]

    for product in await ProductRepository(session).list_for_bot(no_paid_bot.id, only_active=False):
        product.is_active = True
    menu_message = FakeMessage("/reports")
    await report_handlers.choose_report(menu_message, bot_id=seeded_bot.id, session=session)
    assert "Выбери полный" in menu_message.answers[-1][0]

    unknown = FakeMessage("/my_reports", telegram_id=952001)
    await my_reports_handlers.send_my_reports(unknown, session=session, bot_id=seeded_bot.id, telegram_id=952001)
    assert "не вижу" in unknown.answers[-1][0]

    fixture = await _user_profile_order_payment(session, seeded_bot, telegram_id=952002)
    no_reports = FakeMessage("/my_reports", telegram_id=952002)
    await my_reports_handlers.my_reports(no_reports, session=session, bot_id=seeded_bot.id)
    assert "пока нет" in no_reports.answers[-1][0]

    pdf = tmp_path / "ready.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF")
    report = Report(
        bot_id=seeded_bot.id,
        order_id=fixture.order.id,
        user_id=fixture.user.id,
        product_code="finance_report",
        title="Готовый отчёт",
        status="ready",
        content_text="Текст отчёта",
        pdf_file_path=str(pdf),
    )
    session.add(report)
    await session.commit()

    with_reports = FakeMessage("/my_reports", telegram_id=952002)
    await my_reports_handlers.send_my_reports(with_reports, session=session, bot_id=seeded_bot.id, telegram_id=952002)
    assert "Твои готовые" in with_reports.answers[-1][0]

    bad_callback = FakeCallback("resend_report:not-int", FakeMessage(telegram_id=952002), telegram_id=952002)
    await my_reports_handlers.resend_report(bad_callback, session=session, bot_id=seeded_bot.id)
    assert "Не получилось" in bad_callback.message.answers[-1][0]

    good_callback = FakeCallback(f"resend_report:{report.id}", FakeMessage(telegram_id=952002), telegram_id=952002)
    await my_reports_handlers.resend_report(good_callback, session=session, bot_id=seeded_bot.id)
    assert "симулирована" in good_callback.message.answers[-1][0] or "повторно" in good_callback.message.answers[-1][0]

    monkeypatch.setattr(settings, "miniapp_public_url", "https://astro.example")
    pdf.unlink()
    missing_callback = FakeCallback(f"resend_report:{report.id}", FakeMessage(telegram_id=952002), telegram_id=952002)
    await my_reports_handlers.resend_report(missing_callback, session=session, bot_id=seeded_bot.id)
    message, options = missing_callback.message.answers[-1]
    assert "PDF сейчас недоступен" in message
    order_button = options["reply_markup"].inline_keyboard[0][0]
    assert order_button.text == "Открыть заказ"
    assert order_button.web_app.url.endswith(f"?view=orders&order={fixture.order.id}")


async def test_payment_handlers_error_and_success_paths(session, seeded_bot, tmp_path, monkeypatch):
    """Русский комментарий: покрывает callback-ветки создания и подтверждения mock-платежа."""
    from app.config import settings

    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    bad_callback = FakeCallback("product:not-int", FakeMessage())
    await payment_handlers.create_payment(bad_callback, bot_id=seeded_bot.id, session=session)
    assert "Не получилось" in bad_callback.message.answers[-1][0]

    free_product = await ProductRepository(session).get_by_code(code="free_mini_report", bot_id=seeded_bot.id)
    free_callback = FakeCallback(f"product:{free_product.id}", FakeMessage())
    await payment_handlers.create_payment(free_callback, bot_id=seeded_bot.id, session=session)
    assert "недоступен" in free_callback.message.answers[-1][0]

    product = await ProductRepository(session).get_by_code(code="finance_report", bot_id=seeded_bot.id)
    no_profile_callback = FakeCallback(f"product:{product.id}", FakeMessage(telegram_id=953001), telegram_id=953001)
    await payment_handlers.create_payment(no_profile_callback, bot_id=seeded_bot.id, session=session)
    assert "Сначала нужно" in no_profile_callback.message.answers[-1][0]

    fixture = await _user_profile_order_payment(session, seeded_bot, telegram_id=953002)
    group = FakeMessage(telegram_id=953002)
    group.chat = SimpleNamespace(type="supergroup")
    group_callback = FakeCallback(f"product:{fixture.product.id}", group, telegram_id=953002)
    await payment_handlers.create_payment(group_callback, bot_id=seeded_bot.id, session=session)
    assert group_callback.answer_count == 1 and not group.answers
    await my_reports_handlers.send_my_reports(group, session=session, bot_id=seeded_bot.id, telegram_id=953002)
    assert "личном чате" in group.answers[-1][0]

    create_callback = FakeCallback(f"product:{fixture.product.id}", FakeMessage(telegram_id=953002), telegram_id=953002)
    await payment_handlers.create_payment(create_callback, bot_id=seeded_bot.id, session=session)
    assert any("Заказ #" in text for text, _ in create_callback.message.answers)

    bad_paid = FakeCallback("mock_paid:not-int", FakeMessage(telegram_id=953002), telegram_id=953002)
    await payment_handlers.mock_payment_paid(bad_paid, bot_id=seeded_bot.id, session=session)
    assert "Не получилось" in bad_paid.message.answers[-1][0]

    missing_paid = FakeCallback("mock_paid:999999", FakeMessage(telegram_id=953002), telegram_id=953002)
    await payment_handlers.mock_payment_paid(missing_paid, bot_id=seeded_bot.id, session=session)
    assert "не найден" in missing_paid.message.answers[-1][0]

    ok_paid = FakeCallback(f"mock_paid:{fixture.payment.id}", FakeMessage(telegram_id=953002), telegram_id=953002)
    await payment_handlers.mock_payment_paid(ok_paid, bot_id=seeded_bot.id, session=session)
    assert any("Оплата получена" in text for text, _ in ok_paid.message.answers)
    assert any("Готово" in text for text, _ in ok_paid.message.answers)
    assert (await session.get(Payment, fixture.payment.id)).status == "succeeded"

    repeated_paid = FakeCallback(f"mock_paid:{fixture.payment.id}", FakeMessage(telegram_id=953002), telegram_id=953002)
    await payment_handlers.mock_payment_paid(repeated_paid, bot_id=seeded_bot.id, session=session)
    assert "уже подтверждён" in repeated_paid.message.answers[-1][0]
    deliveries = await session.scalars(
        select(AdminLog).where(AdminLog.action == "telegram_delivery_simulated")
    )
    assert sum(log.payload["type"] == "document" for log in deliveries) == 1


async def test_two_mock_confirmations_deliver_one_document_with_its_plan(session, seeded_bot, tmp_path, monkeypatch):
    """Проверяет кнопки в одном PDF после двух подтверждений через транспорт без сети."""
    fixture = await _user_profile_order_payment(session, seeded_bot, telegram_id=953003)
    token = "123456:" + "a" * 34
    seeded_bot.telegram_token_encrypted = TokenCrypto().encrypt(token)
    await session.commit()
    monkeypatch.setattr(settings, "reports_storage_path", tmp_path)
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    monkeypatch.setattr(settings, "allow_live_telegram_calls", True)
    documents = []

    class Recorder(DryRunTelegramSession):
        """Читает фактическую клавиатуру запроса SendDocument."""

        async def make_request(self, bot, method, timeout=None):
            """Запоминает документ в дополнение к журналу симуляции."""
            if isinstance(method, SendDocument):
                documents.append(method)
            return await super().make_request(bot, method, timeout)

    async with TelegramBot(token, session=Recorder()).context() as bot:
        for _ in range(2):
            pressed = FakeCallback(f"mock_paid:{fixture.payment.id}", FakeMessage(telegram_id=953003), telegram_id=953003)
            pressed.bot = bot
            await payment_handlers.mock_payment_paid(pressed, bot_id=seeded_bot.id, session=session)
    assert "уже подтверждён" in pressed.message.answers[-1][0]
    order_button = pressed.message.answers[-1][1]["reply_markup"].inline_keyboard[0][0]
    assert order_button.text == "Открыть заказ"
    assert order_button.web_app.url == f"https://miniapp.example/miniapp/{seeded_bot.id}?view=orders&order={fixture.order.id}"
    report = await session.scalar(select(Report).where(Report.order_id == fixture.order.id))
    assert report is not None and report.status == "ready" and report.telegram_pdf_delivery == "sent"
    sent, = documents
    expected = f"rplan:{report.id}"
    assert sent.chat_id == 953003 and sent.reply_markup.inline_keyboard[0][0].callback_data == expected
    menu = FakeMessage("/my_reports", telegram_id=953003)
    await my_reports_handlers.my_reports(menu, session=session, bot_id=seeded_bot.id)
    pdf, plan = menu.answers[-1][1]["reply_markup"].inline_keyboard[0]
    assert pdf.callback_data == f"resend_report:{report.id}" and plan.callback_data == expected


async def test_support_handlers_and_local_fallback(session, seeded_bot):
    """Русский комментарий: покрывает support/delete/fallback handler-ы без OpenAI."""
    seeded_bot.support_url = "https://support.test"
    support_msg = FakeMessage("/support", telegram_id=954001)
    await support_handlers.support(support_msg, current_bot=seeded_bot)
    assert "https://support.test" in support_msg.answers[-1][0]

    delete_msg = FakeMessage("/delete_my_data", telegram_id=954001)
    await support_handlers.delete_my_data(delete_msg, current_bot=seeded_bot)
    assert "Запрос на удаление" in delete_msg.answers[-1][0]
    assert "954001" in delete_msg.answers[-1][0]

    fallback_msg = FakeMessage("оплатил два раза", telegram_id=954001)
    await support_handlers.local_intent_fallback(fallback_msg, bot_id=seeded_bot.id)
    assert "двой" in fallback_msg.answers[-1][0].lower() or "поддерж" in fallback_msg.answers[-1][0].lower()


async def test_order_link_question_opens_buyer_history_instead_of_restore_runbook(monkeypatch):
    """Проверяет личную историю заказов, ответ в группе и защиту от выдачи внутренних инструкций."""
    monkeypatch.setattr(settings, "miniapp_public_url", "https://miniapp.example")
    buyer = FakeMessage("Как восстановить ссылку на мой заказ?")
    buyer.chat = SimpleNamespace(type="private")
    await support_handlers.local_intent_fallback(buyer, bot_id=7)
    text, options = buyer.answers[-1]
    button = options["reply_markup"].inline_keyboard[0][0]
    assert button.text == "Мои заказы"
    assert button.web_app.url == "https://miniapp.example/miniapp/7?view=orders"
    assert "/support" in text and "restore" not in text

    group = FakeMessage("Потеряла ссылку\nна оплату")
    group.chat = SimpleNamespace(type="group")
    await support_handlers.local_intent_fallback(group, bot_id=7)
    assert "личный чат" in group.answers[-1][0] and not group.answers[-1][1]

    monkeypatch.setattr(settings, "miniapp_public_url", "")
    standalone = FakeMessage("Где ссылка на заказ?")
    await support_handlers.local_intent_fallback(standalone, bot_id=7)
    assert "/paysupport" in standalone.answers[-1][0] and not standalone.answers[-1][1]

    technical = FakeMessage("docker compose build ошибка зависимости")
    await support_handlers.local_intent_fallback(technical, bot_id=7)
    assert "docker compose build" not in technical.answers[-1][0].lower()
    assert "/support" in technical.answers[-1][0]


async def test_private_erasure_request_has_one_owner_and_one_record(session, seeded_bot):
    """Проверяет закрытый чат, подтверждение владельцем и дедупликацию обращений."""
    from app.models.admin_log import AdminLog

    account = (await _user_profile_order_payment(session, seeded_bot)).user
    message = FakeMessage("/delete_my_data")
    message.chat = SimpleNamespace(type="supergroup")
    await support_handlers.delete_my_data(message, seeded_bot, session)
    assert "личный чат" in message.answers[-1][0] and "950001" not in message.answers[-1][0]
    message.chat.type = "private"
    await support_handlers.delete_my_data(message, seeded_bot, session)
    text, extra = message.answers[-1]
    assert "зарегистрирован" not in text and "MVP" not in text
    button = extra["reply_markup"].inline_keyboard[0][0]
    assert button.callback_data == f"erase_request:{account.id}"
    query = select(AdminLog).where(AdminLog.action == "request_erasure")
    other = FakeCallback(button.callback_data, message, telegram_id=950099)
    await support_handlers.confirm_erasure(other, session, seeded_bot.id)
    own = FakeCallback(button.callback_data, message)
    message.chat.type = "group"
    await support_handlers.confirm_erasure(own, session, seeded_bot.id)
    assert await session.scalar(query) is None
    message.chat.type = "private"
    for _ in range(2):
        await support_handlers.confirm_erasure(own, session, seeded_bot.id)
    ticket = (await session.scalars(query)).one()
    assert ticket.entity_id == str(account.id) and ticket.bot_id == seeded_bot.id
    assert not ticket.payload and account.telegram_id == 950001


async def test_help_without_unsafe_urls(seeded_bot):
    """Проверяет кнопки поддержки, подсказки и фильтрацию плохих адресов."""
    seeded_bot.support_url = "javascript:alert(1)"
    seeded_bot.privacy_url = "https://example.org/privacy"
    message = FakeMessage("/support")
    await support_handlers.support(message, seeded_bot)
    text, extra = message.answers[-1]
    assert "javascript" not in text and "MVP" not in text and "/paysupport" in text
    assert text.splitlines()[0] == "Чем помочь?"
    rows = extra["reply_markup"].inline_keyboard
    assert [b.url for row in rows for b in row if b.url] == [seeded_bot.privacy_url]


@pytest.mark.parametrize(("question", "answer"), [
    ("Что вы делаете с моими данными?", "/terms"), ("Я не знаю время рождения", "не знаю"),
    ("Мой город не находится", "название"), ("Списали два раза", "/paysupport"),
    ("Оплатил, а отчёт не пришёл", "/my_reports"), ("Как оплатить Юмани?", "звёздами"),
    ("Не могу скачать пдф", "/my_reports"), ("Покажите примеры", "/samples"),
    ("Дайте контакт оператора", "/support"), ("Как исправить дату?", "/profile"),
    ("Удалите мои данные", "/delete_my_data"), ("12.12.1986", "/profile"),
    ("Можете спрогнозировать доход?", "не предсказывает"),
])
async def test_customer_answers_have_clear_next_step(question, answer, monkeypatch):
    """Не показывает внутренние инструкции и даёт покупателю подходящий следующий шаг."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    msg = FakeMessage(question)
    await support_handlers.local_intent_fallback(msg, bot_id=1)
    assert answer in msg.answers[-1][0]
    assert not any(word in msg.answers[-1][0] for word in ("MVP", "fail-closed", "mock", "quality gate"))


async def test_question_or_date_is_not_recorded_as_profile_name():
    """Оставляет шаг имени открытым при вопросе о покупке и вводе даты вместо имени."""
    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=2, chat_id=51, user_id=51))
    await profile_handlers.start_profile_collection(FakeMessage("/profile"), state)
    for question in ("Хочу купить", "Где примеры?", "12.08.1991"):
        await profile_handlers.birth_name(FakeMessage(question), state)
        assert "name" not in await state.get_data()
        assert await state.get_state() == profile_handlers.BirthProfileStates.name.state
    await profile_handlers.birth_name(FakeMessage("Лена"), state)
    assert (await state.get_data())["name"] == "Лена"
