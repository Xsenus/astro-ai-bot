"""Русский комментарий: модуль `tests/test_multibot_models.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from decimal import Decimal

from sqlalchemy import select

from app.models.bot import Bot, BotPaymentSetting, BotReportSetting
from app.models.order import Order
from app.models.product import Product
from app.models.user import User


async def test_create_bot_user_order_with_bot_id(session):
    """Русский комментарий: функция `test_create_bot_user_order_with_bot_id` в `tests/test_multibot_models.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = Bot(name="Bot A", slug="bot-a", status="active", default_language="ru", brand_name="Brand A")
    session.add(bot)
    await session.flush()
    session.add(BotReportSetting(bot_id=bot.id, pdf_theme="cosmic_luxury", primary_color="#111111", secondary_color="#eeeeee"))
    session.add(BotPaymentSetting(bot_id=bot.id, provider="mock", is_active=True))
    user = User(bot_id=bot.id, telegram_id=123, username="alice")
    product = Product(bot_id=None, code="finance_report", title="Finance", price=Decimal("990"), currency="RUB")
    session.add_all([user, product])
    await session.flush()
    order = Order(bot_id=bot.id, user_id=user.id, product_id=product.id, amount=product.price, currency=product.currency)
    session.add(order)
    await session.commit()

    assert user.bot_id == bot.id
    assert order.bot_id == bot.id


async def test_one_bot_does_not_see_another_bot_users(session):
    """Русский комментарий: функция `test_one_bot_does_not_see_another_bot_users` в `tests/test_multibot_models.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot_a = Bot(name="Bot A", slug="bot-a", status="active", default_language="ru", brand_name="Brand A")
    bot_b = Bot(name="Bot B", slug="bot-b", status="active", default_language="ru", brand_name="Brand B")
    session.add_all([bot_a, bot_b])
    await session.flush()
    session.add_all([User(bot_id=bot_a.id, telegram_id=1), User(bot_id=bot_b.id, telegram_id=2)])
    await session.commit()

    result = await session.execute(select(User).where(User.bot_id == bot_a.id))
    users = list(result.scalars())
    assert len(users) == 1
    assert users[0].telegram_id == 1
