"""Выставление счетов и проверка подтверждений Telegram Stars."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.bot import Bot
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.user import User
from app.repositories.orders import OrderRepository
from app.repositories.payments import PaymentRepository
from app.repositories.birth_profiles import BirthProfileRepository
from app.services.astro.solar_options import SolarSelection
from app.services.payments.checkout_terms import purchase_terms_required, purchase_terms_url, require_purchase_terms
from app.services.reports.themes import validate_cover_theme
from app.services.reports.child_observations import validate_child_focus
from app.services.reports.finance_focus import validate_finance_focus
from app.services.reports.finance_trial import checkout_trial_context
from app.services.payments.manager import PaymentProviderManager
from app.services.reports.catalog import validate_birth_input_for_product, validate_partner_input
from app.services.reports.order_history import has_successful_payment

STARS = "telegram_stars"
TELEGRAM_PURCHASE_UNAVAILABLE = "Оплата этого отчёта в Telegram пока недоступна."
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TelegramCheckoutOptions:
    """Описывает кассу, которую можно предложить покупателю в чате."""

    stars: dict[str, int]
    mock: bool = False
    terms_url: str | None = None

    def can_buy(self, product: Product) -> bool:
        """Проверяет, что для платного отчёта можно оформить текущий способ оплаты."""
        return product.is_active and product.code != "free_mini_report" and (
            product.code in self.stars or (self.mock and product.price > 0)
        )


def stars_charge_id(payment: Payment) -> str | None:
    """Читает исходный идентификатор списания, включая старые квитанции."""
    raw = payment.raw_payload or {}
    charge = raw.get("stars_charge_id")
    if not charge:
        previous = raw.get("last_webhook") or {}
        charge = previous.get("telegram_payment_charge_id") if isinstance(previous, dict) else None
    if not charge and payment.status == "succeeded":
        charge = raw.get("last_event_id")
    return charge if isinstance(charge, str) and charge else None


def stars_api_enabled(bot_id: int) -> bool:
    """Разрешает работу с выбранной средой Telegram без смешивания тестовых и боевых платежей."""
    pilot = settings.telegram_stars_live_pilot
    return (
        settings.allow_live_telegram_calls
        and not settings.bot_test_mode
        and (
            settings.telegram_api_test_environment or settings.allow_live_payment_calls
            or (pilot is not None and bot_id == pilot[0])
        )
    )


def stars_prices(config: dict) -> dict[str, int]:
    """Читает целочисленные цены в звёздах из настроек продавца."""
    prices = config.get("prices_xtr")
    if not isinstance(prices, dict):
        return {}
    return {
        code: amount for code, amount in prices.items()
        if isinstance(code, str) and type(amount) is int and 0 < amount <= 10000
    }


async def active_stars(session: AsyncSession, bot_id: int, *, telegram_id: int | None = None):
    """Возвращает настройки только разрешённой кассы Telegram Stars."""
    if not stars_api_enabled(bot_id):
        return None, {}
    pilot = settings.telegram_stars_live_pilot
    if pilot and not settings.telegram_api_test_environment and bot_id == pilot[0] and telegram_id != pilot[1]:
        return None, {}
    manager = PaymentProviderManager(session)
    setting = await manager.get_setting_for_bot(bot_id, STARS)
    if setting is None or not setting.is_active:
        return None, {}
    try:
        config = manager.decrypt_setting(setting)
    except ValueError:
        logger.warning("Unable to read Stars settings for bot %s", bot_id)
        return setting, {}
    if config.get("test_mode") is not settings.telegram_api_test_environment or not config.get("enabled", True):
        return None, {}
    return setting, stars_prices(config)


def _stars_bot_ready(bot: Bot) -> bool:
    """Проверяет реквизиты бота и публикацию условий в выбранной среде Stars."""
    terms_required = purchase_terms_required(bot.terms_url, live_payment=not settings.telegram_api_test_environment)
    return bool(bot.telegram_token_encrypted and (not terms_required or purchase_terms_url(bot.terms_url)))


async def available_star_prices(session: AsyncSession, bot: Bot) -> dict[str, int]:
    """Предлагает цены только в действующей кассе Stars."""
    if not _stars_bot_ready(bot):
        return {}
    _, prices = await active_stars(session, bot.id)
    return prices


async def telegram_checkout_options(
    session: AsyncSession, bot_id: int, *, telegram_id: int | None = None,
) -> TelegramCheckoutOptions:
    """Согласует кнопки каталога и оформление со Stars либо тестовой кассой."""
    bot = await session.get(Bot, bot_id)
    if bot is None:
        return TelegramCheckoutOptions({})
    stars_setting, prices = await active_stars(session, bot_id, telegram_id=telegram_id)
    if stars_setting is not None:
        return TelegramCheckoutOptions(
            prices if _stars_bot_ready(bot) else {}, terms_url=purchase_terms_url(bot.terms_url),
        )
    try:
        provider = await PaymentProviderManager(session).get_provider_for_bot(bot_id)
    except ValueError:
        return TelegramCheckoutOptions({})
    return TelegramCheckoutOptions({}, mock=provider.provider_name == "mock")


def saved_stars_invoice(order: Order, payment: Payment) -> dict | None:
    """Возвращает исходный счёт после сверки его суммы, валюты и идентификатора."""
    invoice = (payment.raw_payload or {}).get("invoice")
    if not isinstance(invoice, dict) or not payment.provider_payment_id:
        return None
    title, description, prices = invoice.get("title"), invoice.get("description"), invoice.get("prices")
    if (invoice.get("payload") != payment.provider_payment_id or invoice.get("currency") != order.currency
            or not isinstance(title, str) or not title or not isinstance(description, str) or not description
            or not isinstance(prices, list) or len(prices) != 1 or not isinstance(prices[0], dict)
            or type(prices[0].get("amount")) is not int or prices[0]["amount"] != order.amount
            or not isinstance(prices[0].get("label"), str)):
        return None
    return {"title": title[:32], "description": description[:255], "payload": payment.provider_payment_id,
            "currency": order.currency, "prices": prices, "provider_token": ""}


async def resumable_telegram_payments(
    session: AsyncSession, *, user: User, order_ids: list[int],
) -> dict[int, tuple[Order, Payment]]:
    """Находит текущие неоплаченные счета владельца, доступные в его среде Telegram."""
    if not order_ids or user.is_anonymized:
        return {}
    checkout = await telegram_checkout_options(session, user.bot_id, telegram_id=user.telegram_id)
    methods = []
    if checkout.stars:
        terms = and_(Order.terms_accepted_url == checkout.terms_url, Order.terms_accepted_at.is_not(None))
        methods.append(and_(
            Payment.provider == STARS, Order.currency == "XTR", Product.code.in_(checkout.stars),
            func.coalesce(Payment.raw_payload["test_mode"].as_boolean(), False).is_(settings.telegram_api_test_environment),
            terms if checkout.terms_url else True,
        ))
    if checkout.mock:
        methods.append(Payment.provider == "mock")
    if not methods:
        return {}
    latest_id = (select(Payment.id).where(Payment.bot_id == Order.bot_id, Payment.order_id == Order.id)
                 .order_by(Payment.created_at.desc(), Payment.id.desc()).limit(1).correlate(Order).scalar_subquery())
    rows = (await session.execute(
        select(Order, Payment).select_from(Order).join(Product, Product.id == Order.product_id).join(Payment, Payment.id == latest_id)
        .where(Order.bot_id == user.bot_id, Order.user_id == user.id, Order.id.in_(order_ids),
               Order.status == "awaiting_payment", Order.amount > 0, Order.birth_profile_id.is_not(None),
               Order.web_payment_method.is_(None), Order.web_request_key.is_(None), ~has_successful_payment(),
               Product.is_active.is_(True), Product.code != "free_mini_report", Payment.status == "pending", or_(*methods))
    )).all()
    return {order.id: (order, payment) for order, payment in rows
            if payment.provider != STARS or saved_stars_invoice(order, payment) is not None}


async def prepare_stars_invoice(
    session: AsyncSession, *, user: User, product: Product, birth_profile_id: int | None = None,
    solar_selection: SolarSelection | None = None,
    cover_theme: str | None = None,
    partner_profile_id: int | None = None,
    terms_accepted_url: str | None = None,
    finance_focus: str | None = None,
    finance_trial_id: int | None = None,
    source_trial_id: int | None = None,
    child_focus: str | None = None,
) -> tuple[Order, Payment]:
    """Переиспользует ожидающий счёт для той же анкеты, цены и параметров отчёта."""
    setting, prices = await active_stars(session, user.bot_id, telegram_id=user.telegram_id)
    price = prices.get(product.code)
    if not setting or not price or not product.is_active or product.code == "free_mini_report":
        raise ValueError("Оплата Stars для этого отчёта пока недоступна.")
    if product.bot_id not in (None, user.bot_id):
        raise ValueError("Отчёт относится к другому боту.")
    validate_cover_theme(cover_theme)
    validate_finance_focus(product.code, finance_focus)
    validate_child_focus(product.code, child_focus)
    await session.get(User, user.id, with_for_update=True, populate_existing=True)
    current_terms = await session.scalar(select(Bot.terms_url).where(Bot.id == user.bot_id))
    accepted_terms = require_purchase_terms(
        current_terms, terms_accepted_url, live_payment=not settings.telegram_api_test_environment,
    )
    profiles = BirthProfileRepository(session)
    profile = await profiles.resolve_for_checkout(
        bot_id=user.bot_id, user_id=user.id, profile_id=birth_profile_id,
    )
    finance_trial, source_trial_id = await checkout_trial_context(
        session, user_id=user.id, product_id=product.id, product_code=product.code, profile_id=profile.id,
        partner_id=partner_profile_id, finance_focus=finance_focus, finance_trial_id=finance_trial_id,
        source_trial_id=source_trial_id,
    )
    solar_options = await asyncio.to_thread(validate_birth_input_for_product, product.code, profile, solar_selection)
    partner = await profiles.resolve_partner(profile, partner_profile_id)
    await asyncio.to_thread(validate_partner_input, product.code, partner)
    pending_source = func.coalesce(Order.source_trial_id, Order.finance_trial["trial_id"].as_integer())
    matching_options = Order.solar_options.is_(None) if solar_options is None else Order.solar_options == solar_options
    pending = await session.execute(select(Order, Payment).join(Payment).where(
        Order.bot_id == user.bot_id, Order.user_id == user.id, Order.product_id == product.id,
        Order.birth_profile_id == profile.id, Order.amount == price, Order.currency == "XTR",
        Order.status == "awaiting_payment", Payment.provider == STARS, Payment.status == "pending",
        func.coalesce(Payment.raw_payload["test_mode"].as_boolean(), False).is_(settings.telegram_api_test_environment),
        matching_options, Order.cover_theme == cover_theme, Order.partner_profile_id == partner_profile_id,
        Order.finance_focus == finance_focus,
        Order.finance_trial["trial_id"].as_integer() == finance_trial_id if finance_trial else Order.finance_trial.is_(None),
        pending_source.is_not_distinct_from(source_trial_id),
        Order.child_focus == child_focus,
        Order.terms_accepted_url == accepted_terms,
        Order.terms_accepted_at.is_not(None) if accepted_terms else Order.terms_accepted_at.is_(None),
    ).order_by(Order.id.desc()).limit(1))
    row = pending.first()
    if row:
        return row[0], row[1]
    order = await OrderRepository(session).create(
        bot_id=user.bot_id, user_id=user.id, birth_profile_id=profile.id, product_id=product.id,
        amount=Decimal(price), currency="XTR", status="awaiting_payment",
        solar_options=solar_options,
        cover_theme=cover_theme,
        finance_focus=finance_focus,
        finance_trial=finance_trial,
        source_trial_id=source_trial_id,
        child_focus=child_focus,
        partner_profile_id=partner_profile_id,
        terms_accepted_url=accepted_terms,
    )
    payment = await PaymentProviderManager(session).create_payment_for_setting(
        setting=setting, order_id=order.id, amount=order.amount, currency="XTR", description=product.title,
    )
    return order, payment


async def validate_stars_receipt(
    session: AsyncSession, *, bot_id: int, telegram_id: int, invoice_payload: str,
    amount: int, currency: str, pre_checkout_id: str | None = None,
) -> tuple[Order, Payment]:
    """Сверяет плательщика, заказ и сумму с сохранённым счётом."""
    payments = PaymentRepository(session)
    payment = await payments.get_by_provider_payment_id(STARS, invoice_payload)
    if payment is None or payment.bot_id != bot_id:
        raise ValueError("Счёт не найден.")
    payment = await payments.get(payment.id, for_update=True)
    if payment is None:
        raise ValueError("Счёт не найден.")
    order = await session.get(Order, payment.order_id, populate_existing=True)
    user = await session.get(User, order.user_id) if order is not None else None
    if not user or user.telegram_id != telegram_id or user.bot_id != bot_id or order.bot_id != bot_id:
        raise ValueError("Этот счёт принадлежит другой анкете.")
    if currency != "XTR" or order.currency != "XTR" or Decimal(amount) != order.amount:
        raise ValueError("Сумма или валюта счёта изменилась.")
    if ((payment.raw_payload or {}).get("test_mode") is True) != settings.telegram_api_test_environment:
        raise ValueError("Этот счёт относится к другой среде Telegram.")
    if pre_checkout_id:
        if payment.status != "pending" or order.status != "awaiting_payment":
            raise ValueError("Счёт уже обработан.")
        _, prices = await active_stars(session, bot_id, telegram_id=telegram_id)
        product = await session.get(Product, order.product_id)
        if product is None or not product.is_active or product.code not in prices:
            raise ValueError(TELEGRAM_PURCHASE_UNAVAILABLE)
        current_terms = await session.scalar(select(Bot.terms_url).where(Bot.id == bot_id))
        require_purchase_terms(
            current_terms, order.terms_accepted_url if order.terms_accepted_at else None,
            live_payment=not settings.telegram_api_test_environment,
        )
        raw = dict(payment.raw_payload or {})
        previous = raw.get("checkout")
        now = datetime.now(UTC)
        if previous and previous["id"] != pre_checkout_id and now < datetime.fromisoformat(previous["expires"]):
            raise ValueError("Платёж уже подтверждается. Проверь его статус.")
        raw["checkout"] = {"id": pre_checkout_id, "expires": (now + timedelta(minutes=15)).isoformat()}
        payment.raw_payload = raw
    return order, payment
