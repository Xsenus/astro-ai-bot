"""Оформление соляра в Telegram с несколькими анкетами, выбором места и повтором кнопок."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import User
from sqlalchemy import func, select

from app.bot.handlers import payments
from app.config import settings
from app.models.order import Order
from app.models.payment import Payment
from app.repositories.products import ProductRepository
from app.services.bot_flow import BirthProfileInput, BotFlowService, TelegramUserData


async def test_solar_profile_choice_and_preview_bind_one_invoice(session, seeded_bot, monkeypatch):
    """Проверяет владельца и страницу анкеты, смену города и однократность счёта по превью."""
    monkeypatch.setattr(settings, "astro_ephemeris_enabled", True)
    bot_id = seeded_bot.id
    flow = BotFlowService(session)
    product = await ProductRepository(session).get_by_code(code="solar_year_report", bot_id=bot_id)
    sender = User(id=80501, first_name="Проверка", is_bot=False)
    owner = await flow.upsert_user(bot_id, identity=TelegramUserData(sender.id))
    other = await flow.upsert_user(bot_id, identity=TelegramUserData(sender.id + 1))
    profiles = []
    for index in range(payments.PROFILES_PER_PAGE + 2):
        profile = await flow.create_birth_profile(
            bot_id,
            other.id if index == 0 else owner.id,
            BirthProfileInput(f"Анкета {index}", "12.04.1990", "09:30", "Москва"),
        )
        profiles.append(profile)
    await session.commit()

    state = FSMContext(
        storage=MemoryStorage(), key=StorageKey(bot_id=bot_id, chat_id=sender.id, user_id=sender.id)
    )
    msg = SimpleNamespace(
        from_user=sender, chat=SimpleNamespace(id=sender.id, type="private"), answer=AsyncMock()
    )
    cb = SimpleNamespace(
        message=msg, from_user=sender, answer=AsyncMock(), data=f"buy:{product.id}"
    )
    await payments.create_payment(cb, bot_id, session, state)
    first = await state.get_data()
    assert len(first["profile_choices"]) == payments.PROFILES_PER_PAGE
    token = first["profile_token"]
    cb.data = f"report_profile:{token}:page:1"
    await payments.select_report_profile(cb, state, session, bot_id)
    second = await state.get_data()
    assert len(second["profile_choices"]) == 1
    selected = second["profile_choices"][0]
    assert selected not in first["profile_choices"] and selected != profiles[0].id
    for refused in (profiles[0].id, first["profile_choices"][0]):
        cb.data = f"report_profile:{token}:use:{refused}"
        await payments.select_report_profile(cb, state, session, bot_id)
        assert cb.answer.call_args.kwargs["show_alert"]
        assert await state.get_data() == second
    cb.data = f"report_profile:{token}:use:{selected}"
    await payments.select_report_profile(cb, state, session, bot_id)
    assert (await state.get_data())["solar_profile_id"] == selected
    for invalid in ("202", "1990", "9999"):
        msg.text = invalid
        await payments.solar_year_entry(msg, state, session)
        assert await state.get_state() == payments.SolarCheckoutStates.year.state
    msg.text = "2027"
    await payments.solar_year_entry(msg, state, session)
    assert (await state.get_data())["solar_year"] == 2027
    msg.text = "?"
    await payments.solar_city_entry(msg, state, session, bot_id)
    assert "название города" in msg.answer.call_args.args[0]
    cb.data = "solar_city:birth"
    await payments.solar_city_choice(cb, state, session, bot_id)
    old = (await state.get_data())["solar_preview_token"]
    cb.data = f"solar_preview:city:{old}"
    await payments.solar_preview_choice(cb, state, session, bot_id)
    msg.text = "Новосибирск"
    await payments.solar_city_entry(msg, state, session, bot_id)
    preview = (await state.get_data())["solar_preview_token"]
    assert preview and preview != old
    assert "Новосибирск" in msg.answer.call_args.args[0]
    cb.data = f"solar_preview:pay:{old}"
    await payments.solar_preview_choice(cb, state, session, bot_id)
    assert cb.answer.call_args.kwargs["show_alert"]
    assert await session.scalar(select(func.count(Order.id))) == 0
    cb.data = f"solar_preview:pay:{preview}"
    await payments.solar_preview_choice(cb, state, session, bot_id)
    assert await state.get_state() is None
    sent = msg.answer.await_count
    await payments.solar_preview_choice(cb, state, session, bot_id)
    assert cb.answer.call_args.kwargs["show_alert"] and msg.answer.await_count == sent
    order = (await session.scalars(select(Order))).one()
    assert (order.user_id, order.bot_id, order.birth_profile_id) == (owner.id, bot_id, selected)
    assert order.solar_options["year"] == 2027
    assert order.solar_options["timezone"] == "Asia/Novosibirsk"
    payment = (await session.scalars(select(Payment))).one()
    assert payment.provider == "mock" and payment.order_id == order.id
