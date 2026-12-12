"""Русский комментарий: модуль `tests/test_payment_manager.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from decimal import Decimal

from app.models.bot import Bot, BotPaymentSetting
from app.models.order import Order
from app.models.product import Product
from app.models.user import User
from app.repositories.payments import PaymentRepository
from app.services.payments.manager import PaymentProviderManager


async def test_selects_mock_provider_and_creates_payment_for_bot(session):
    """Русский комментарий: функция `test_selects_mock_provider_and_creates_payment_for_bot` в `tests/test_payment_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = Bot(name="Bot", slug="bot", status="active", default_language="ru", brand_name="Brand")
    session.add(bot)
    await session.flush()
    session.add(BotPaymentSetting(bot_id=bot.id, provider="mock", is_active=True))
    user = User(bot_id=bot.id, telegram_id=11)
    product = Product(code="finance_report", title="Finance", price=Decimal("990"), currency="RUB")
    session.add_all([user, product])
    await session.flush()
    order = Order(bot_id=bot.id, user_id=user.id, product_id=product.id, amount=product.price, currency="RUB")
    session.add(order)
    await session.flush()

    provider = await PaymentProviderManager(session).get_provider_for_bot(bot.id)
    payment = await PaymentProviderManager(session).create_payment(
        bot_id=bot.id,
        order_id=order.id,
        amount=Decimal("990"),
        currency="RUB",
        description="test",
    )

    assert provider.provider_name == "mock"
    assert payment.bot_id == bot.id
    assert payment.provider == "mock"
    assert payment.status == "pending"


async def test_mock_payment_webhook_idempotency(session):
    """Русский комментарий: функция `test_mock_payment_webhook_idempotency` в `tests/test_payment_manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    bot = Bot(name="Bot", slug="bot", status="active", default_language="ru", brand_name="Brand")
    session.add(bot)
    await session.flush()
    user = User(bot_id=bot.id, telegram_id=12)
    product = Product(code="finance_report", title="Finance", price=Decimal("990"), currency="RUB")
    session.add_all([user, product])
    await session.flush()
    order = Order(bot_id=bot.id, user_id=user.id, product_id=product.id, amount=product.price, currency="RUB")
    session.add(order)
    await session.flush()
    payment = await PaymentRepository(session).create(bot_id=bot.id, order_id=order.id, provider="mock", provider_payment_id="mock_1")

    await PaymentRepository(session).mark_succeeded_idempotently(payment)
    await PaymentRepository(session).mark_succeeded_idempotently(payment)

    assert payment.status == "succeeded"
    assert order.status == "paid"
