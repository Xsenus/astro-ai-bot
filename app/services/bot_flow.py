"""Русский комментарий: модуль `app/services/bot_flow.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.birth_profile import BirthProfile
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.report import Report
from app.models.user import User
from app.config import settings
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.orders import OrderRepository
from app.repositories.products import ProductRepository
from app.repositories.reports import ReportRepository
from app.repositories.users import UserRepository
from app.services.astro.timezone import infer_timezone
from app.services.astro.locations import select_birth_place
from app.services.astro.local_birth_time import birth_day_utc, load_birth_zone, resolve_birth_time
from app.services.astro.solar_options import SolarSelection
from app.services.reports.child_observations import validate_child_focus
from app.services.reports.finance_focus import validate_finance_focus
from app.services.reports.finance_trial import checkout_trial_context
from app.services.reports.themes import validate_cover_theme
from app.services.payments.manager import PaymentProviderManager
from app.services.reports.catalog import validate_birth_input_for_product, validate_partner_input
from app.services.reports.generation import ReportGenerationService
from app.utils.dates import TimeParseError, parse_birth_date, parse_birth_time, parse_birth_time_with_offset, validate_city, validate_name


@dataclass(frozen=True)
class TelegramUserData:
    """Русский комментарий: класс `TelegramUserData` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    telegram_id: int
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None


UserIdentity = TelegramUserData


@dataclass(frozen=True)
class BirthProfileInput:
    """Русский комментарий: класс `BirthProfileInput` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    name: str
    birth_date: str | date
    birth_time: str | time | None
    birth_city: str
    timezone: str | None = None
    geonames_id: int | None = None
    birth_utc_offset_seconds: int | None = None


async def birth_profile_fields(payload: BirthProfileInput) -> dict:
    """Проверяет анкету и приводит место и время к параметрам записи или предпросмотра."""
    birth_date = payload.birth_date if isinstance(payload.birth_date, date) else parse_birth_date(payload.birth_date)
    supplied = payload.birth_utc_offset_seconds
    if isinstance(payload.birth_time, time):
        birth_time = payload.birth_time
    elif settings.astro_ephemeris_enabled:
        birth_time, typed_offset = parse_birth_time_with_offset(payload.birth_time or "")
        if typed_offset is not None:
            if supplied is not None and supplied != typed_offset:
                raise TimeParseError("В анкете указаны два разных смещения UTC. Оставь одно смещение у местного времени.")
            supplied = typed_offset
    else:
        birth_time = parse_birth_time(payload.birth_time or "")
    if birth_time is None and not settings.astro_ephemeris_enabled:
        raise TimeParseError("Укажи часы и минуты местного времени рождения, например «14:00».")
    name = validate_name(payload.name)
    birth_city = validate_city(payload.birth_city)
    place = None
    if settings.astro_ephemeris_enabled:
        place = await asyncio.to_thread(select_birth_place, birth_city, payload.geonames_id)
    timezone = place.timezone if place else infer_timezone(birth_city, payload.timezone)
    offset = None
    if place:
        zone = load_birth_zone(timezone)
        if birth_time is None:
            birth_day_utc(birth_date, zone)
        else:
            resolve_birth_time(birth_date, birth_time, zone, supplied)
            offset = supplied
    return {
        "name": name, "birth_date": birth_date, "birth_time": birth_time,
        "birth_city": place.label if place else birth_city, "timezone": timezone,
        "latitude": place.latitude if place else None, "longitude": place.longitude if place else None,
        "birth_utc_offset_seconds": offset,
    }


@dataclass(frozen=True)
class MiniReportResult:
    """Русский комментарий: класс `MiniReportResult` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    user: User
    profile: BirthProfile
    order: Order
    report: Report

    @property
    def birth_profile(self) -> BirthProfile:
        """Русский комментарий: функция `birth_profile` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self.profile

    @property
    def mini_report(self) -> Report:
        """Русский комментарий: функция `mini_report` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self.report


@dataclass(frozen=True)
class ProductOrderResult:
    """Русский комментарий: класс `ProductOrderResult` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    product: Product
    order: Order
    payment: Payment


OrderPaymentResult = ProductOrderResult


class BotFlowService:
    """Русский комментарий: класс `BotFlowService` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    """Telegram business flow without direct Telegram API calls."""

    def __init__(self, session: AsyncSession):
        """Русский комментарий: функция `__init__` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session
        self.users = UserRepository(session)
        self.birth_profiles = BirthProfileRepository(session)
        self.products = ProductRepository(session)
        self.orders = OrderRepository(session)
        self.reports = ReportRepository(session)

    async def upsert_user(self, bot_id: int, telegram_user: TelegramUserData | None = None, identity: TelegramUserData | None = None) -> User:
        """Русский комментарий: функция `upsert_user` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        payload = telegram_user or identity
        if payload is None:
            raise ValueError("telegram_user is required")
        return await self.users.get_or_create_telegram_user(
            bot_id=bot_id,
            telegram_id=payload.telegram_id,
            username=payload.username,
            first_name=payload.first_name,
            last_name=payload.last_name,
        )

    async def create_birth_profile(
        self,
        bot_id: int,
        user_id: int,
        payload: BirthProfileInput | dict,
    ) -> BirthProfile:
        """Русский комментарий: функция `create_birth_profile` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if isinstance(payload, dict):
            payload = BirthProfileInput(**payload)
        return await self.birth_profiles.create(
            bot_id=bot_id, user_id=user_id, **await birth_profile_fields(payload),
        )

    async def create_birth_profile_and_mini_report(
        self,
        bot_id: int,
        user: User,
        payload: BirthProfileInput | dict,
    ) -> MiniReportResult:
        """Русский комментарий: функция `create_birth_profile_and_mini_report` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        profile = await self.create_birth_profile(bot_id=bot_id, user_id=user.id, payload=payload)
        product = await self.products.get_by_code(code="free_mini_report", bot_id=bot_id)
        if not product:
            raise ValueError("Free mini report product is not configured")
        order = await self.orders.create(
            bot_id=bot_id,
            user_id=user.id,
            birth_profile_id=profile.id,
            product_id=product.id,
            amount=Decimal(product.price),
            currency=product.currency,
            status="completed",
        )
        report = await ReportGenerationService(self.session).generate_for_order(order.id, create_pdf=False)
        return MiniReportResult(user=user, profile=profile, order=order, report=report)

    async def generate_free_mini_report(self, bot_id: int, user_id: int, birth_profile_id: int) -> Report:
        """Русский комментарий: функция `generate_free_mini_report` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        product = await self.products.get_by_code(code="free_mini_report", bot_id=bot_id)
        if not product:
            raise ValueError("Free mini report product is not configured")
        order = await self.orders.create(
            bot_id=bot_id,
            user_id=user_id,
            birth_profile_id=birth_profile_id,
            product_id=product.id,
            amount=Decimal(product.price),
            currency=product.currency,
            status="completed",
        )
        return await ReportGenerationService(self.session).generate_for_order(order.id, create_pdf=False)

    async def list_paid_products(self, bot_id: int) -> list[Product]:
        """Русский комментарий: функция `list_paid_products` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        products = await self.products.list_for_bot(bot_id=bot_id, only_active=True, include_free=False)
        return [product for product in products if product.code != "free_mini_report" and Decimal(product.price) > 0]

    async def create_order_and_payment(
        self,
        bot_id: int,
        user: User | None = None,
        user_id: int | None = None,
        product_id: int | None = None,
        product_code: str | None = None,
        birth_profile_id: int | None = None,
        solar_selection: SolarSelection | None = None,
        cover_theme: str | None = None,
        partner_profile_id: int | None = None,
        finance_focus: str | None = None,
        child_focus: str | None = None,
        finance_trial_id: int | None = None,
        source_trial_id: int | None = None,
    ) -> ProductOrderResult:
        """Русский комментарий: функция `create_order_and_payment` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if user is None:
            if user_id is None:
                raise ValueError("user or user_id is required")
            user = await self.users.get(user_id)
        if user is None or user.bot_id != bot_id:
            raise ValueError("User not found for this bot")

        if product_id is not None:
            product = await self.products.get(product_id)
            if product is None:
                raise ValueError("Product not found")
            if product.bot_id is not None and product.bot_id != bot_id:
                raise ValueError("Product belongs to another bot")
        elif product_code is not None:
            product = await self.products.get_by_code(code=product_code, bot_id=bot_id)
            if product is None:
                raise ValueError("Product not found")
        else:
            raise ValueError("product_id or product_code is required")

        if not product.is_active:
            raise ValueError("Product is inactive")
        if Decimal(product.price) <= 0:
            raise ValueError("Only paid products can be ordered here")

        validate_cover_theme(cover_theme)
        validate_finance_focus(product.code, finance_focus)
        validate_child_focus(product.code, child_focus)
        if finance_trial_id is not None or source_trial_id is not None:
            owner = await self.session.get(User, user.id, with_for_update=True, populate_existing=True)
            if owner is None or owner.is_anonymized:
                raise ValueError("Сохранённая проба недоступна.")
        profile = await self.birth_profiles.resolve_for_checkout(
            bot_id=bot_id, user_id=user.id, profile_id=birth_profile_id,
        )

        solar_options = await asyncio.to_thread(validate_birth_input_for_product, product.code, profile, solar_selection)
        partner = await self.birth_profiles.resolve_partner(profile, partner_profile_id)
        await asyncio.to_thread(validate_partner_input, product.code, partner)
        finance_trial, source_trial_id = await checkout_trial_context(
            self.session, user_id=user.id, product_id=product.id, product_code=product.code, profile_id=profile.id,
            partner_id=partner_profile_id, finance_focus=finance_focus, finance_trial_id=finance_trial_id,
            source_trial_id=source_trial_id,
        )
        order = await self.orders.create(
            bot_id=bot_id,
            user_id=user.id,
            birth_profile_id=profile.id,
            product_id=product.id,
            amount=Decimal(product.price),
            currency=product.currency,
            status="awaiting_payment",
            solar_options=solar_options,
            cover_theme=cover_theme,
            finance_focus=finance_focus,
            finance_trial=finance_trial,
            source_trial_id=source_trial_id,
            child_focus=child_focus,
            partner_profile_id=partner_profile_id,
        )
        payment = await PaymentProviderManager(self.session).create_payment(
            bot_id=bot_id,
            order_id=order.id,
            amount=Decimal(product.price),
            currency=product.currency,
            description=f"{product.title} · order #{order.id}",
        )
        return ProductOrderResult(product=product, order=order, payment=payment)

    async def list_user_reports(self, bot_id: int, user: User | None = None, user_id: int | None = None) -> list[Report]:
        """Русский комментарий: функция `list_user_reports` в `app/services/bot_flow.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        resolved_user_id = user.id if user is not None else user_id
        if resolved_user_id is None:
            raise ValueError("user or user_id is required")
        return await self.reports.list_for_user(bot_id=bot_id, user_id=resolved_user_id)
