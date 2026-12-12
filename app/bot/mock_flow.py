"""Русский комментарий: модуль `app/bot/mock_flow.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.payment import Payment
from app.models.report import Report
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.users import UserRepository
from app.services.ai.report_generator import ReportGenerator
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.processing import PaymentProcessingService


@dataclass(frozen=True)
class MockOrderPaymentResult:
    """Русский комментарий: класс `MockOrderPaymentResult` в `app/bot/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    order: Order
    payment: Payment


class MockTelegramFlow:
    """Русский комментарий: класс `MockTelegramFlow` в `app/bot/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Business-flow helper for development/tests without real Telegram API calls."""

    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/bot/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session

    async def start(self, *, bot_id: int, telegram_id: int, username: str | None = None, first_name: str | None = None) -> User:
        """Русский комментарий: функция `start` в `app/bot/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        user = await UserRepository(self.session).get_or_create_telegram_user(
            bot_id=bot_id,
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
        )
        await self.session.flush()
        return user

    async def create_birth_profile(
        self,
        *,
        bot_id: int,
        user_id: int,
        name: str,
        birth_date: date,
        birth_time: time | None,
        birth_city: str,
    ) -> BirthProfile:
        """Русский комментарий: функция `create_birth_profile` в `app/bot/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return await BirthProfileRepository(self.session).create(
            bot_id=bot_id,
            user_id=user_id,
            name=name,
            birth_date=birth_date,
            birth_time=birth_time,
            birth_city=birth_city,
            timezone="UTC",
        )

    async def generate_free_mini_report(self, *, bot_id: int, profile: BirthProfile) -> str:
        """Русский комментарий: функция `generate_free_mini_report` в `app/bot/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        response = await ReportGenerator(self.session).generate(
            bot_id=bot_id,
            product_code="free_mini_report",
            language="ru",
            profile={
                "name": profile.name,
                "birth_date": profile.birth_date,
                "birth_time": profile.birth_time.strftime("%H:%M") if profile.birth_time else "не указано",
                "birth_city": profile.birth_city,
                "timezone": profile.timezone,
            },
        )
        return response.text

    async def create_order_and_payment(self, *, bot_id: int, user_id: int, product_code: str) -> MockOrderPaymentResult:
        """Русский комментарий: функция `create_order_and_payment` в `app/bot/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        product = await ProductRepository(self.session).get_by_code(code=product_code, bot_id=bot_id)
        if not product:
            raise ValueError("Product not found")
        profile = await BirthProfileRepository(self.session).get_latest_for_user(bot_id=bot_id, user_id=user_id)
        order = await OrderRepository(self.session).create(
            bot_id=bot_id,
            user_id=user_id,
            birth_profile_id=profile.id if profile else None,
            product_id=product.id,
            amount=Decimal(product.price),
            currency=product.currency,
            status="awaiting_payment",
        )
        payment = await PaymentProviderManager(self.session).create_payment(
            bot_id=bot_id,
            order_id=order.id,
            amount=Decimal(product.price),
            currency=product.currency,
            description=f"{product.title} · order #{order.id}",
        )
        return MockOrderPaymentResult(order=order, payment=payment)

    async def pay(self, payment_id: int) -> Report:
        """Русский комментарий: функция `pay` в `app/bot/mock_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await PaymentProcessingService(self.session).succeed_mock_payment(payment_id=payment_id, send_to_telegram=False)
        return result.report
