"""Создание заказов и счетов для отдельной веб-витрины."""

import asyncio
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot, BotPaymentSetting
from app.localization import language, locale
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.user import User
from app.repositories.birth_profiles import BirthProfileRepository
from app.repositories.payments import PaymentRepository
from app.services.astro.local_birth_time import BirthTimeSelectionError
from app.services.astro.locations import PlaceSelectionError
from app.services.astro.solar_options import SolarSelection
from app.services.reports.themes import validate_cover_theme
from app.services.reports.child_observations import validate_child_focus
from app.services.reports.finance_focus import validate_finance_focus
from app.services.reports.finance_trial import finance_trial_for_order
from app.services.bot_flow import BirthProfileInput, birth_profile_fields
from app.services.payments.base import PaymentWebhookEvent
from app.services.payments.checkout_terms import purchase_terms_required, purchase_terms_url, require_purchase_terms
from app.services.payments.cryptopay import CRYPTO_PAY_PROVIDERS, CryptoPayProvider
from app.services.payments.manager import PaymentProviderManager
from app.services.payments.processing import PaymentProcessingService
from app.services.payments.yookassa_provider import YOOKASSA_METHODS, yookassa_remote_enabled
from app.services.payments.yoomoney import YOOMONEY, wallet_issue
from app.services.reports.catalog import validate_birth_input_for_product, validate_partner_input
from app.services.reports.web_trials import find_web_trial
from app.utils.dates import BirthInputError


METHODS = {
    "sbp": "СБП", "bank_card": "Банковская карта", "yoo_money": "Кошелёк ЮMoney через ЮKassa",
    YOOMONEY: "ЮMoney напрямую", "crypto_pay": "Криптовалюта · Crypto Pay",
    "crypto_pay_testnet": "Crypto Pay Testnet · JET",
}


@dataclass(frozen=True, slots=True)
class WebPaymentMethod:
    """Способ оплаты и режим, разрешённые для веб-витрины продавца."""

    key: str
    setting: BotPaymentSetting
    test_mode: bool


class WebPlaceSelection(PlaceSelectionError):
    """Указывает, для какого поля требуется уточнить населённый пункт."""

    def __init__(self, error: PlaceSelectionError, field: str):
        """Сохраняет варианты города для соответствующей строки формы."""
        super().__init__(str(error), error.choices)
        self.field = field


async def available_web_methods(session: AsyncSession, bot_id: int) -> dict[str, WebPaymentMethod]:
    """Читает включённые для сайта способы отдельно от кассы Telegram."""
    if not settings.web_shop_enabled:
        return {}
    manager = PaymentProviderManager(session)
    rows = await session.scalars(select(BotPaymentSetting).where(
        BotPaymentSetting.bot_id == bot_id,
        BotPaymentSetting.provider.in_(("yookassa", YOOMONEY, *CRYPTO_PAY_PROVIDERS)),
    ))
    methods: dict[str, WebPaymentMethod] = {}
    development = settings.is_dev_mode and not settings.is_production
    for row in rows:
        config = manager.decrypt_setting(row)
        if config.get("web_checkout_enabled") is not True:
            continue
        if row.provider == YOOMONEY:
            if wallet_issue(config) is None:
                methods[YOOMONEY] = WebPaymentMethod(YOOMONEY, row, False)
            continue
        if row.provider == "yookassa":
            test_mode = bool(config.get("test_mode", True))
            has_store = bool(config.get("shop_id") and config.get("secret_key"))
            remote_enabled = yookassa_remote_enabled(test_mode)
            simulation = development and test_mode and not remote_enabled
            remote = remote_enabled and has_store and (not settings.is_production or not test_mode)
            if simulation or remote:
                selected = config.get("web_payment_methods", ["sbp", "yoo_money"])
                # В тестовом магазине СБП недоступна. Карты включаются явно.
                supported = ("bank_card", "yoo_money") if remote and test_mode else YOOKASSA_METHODS
                for key in supported:
                    if isinstance(selected, list) and key in selected:
                        methods[key] = WebPaymentMethod(key, row, test_mode)
        else:
            provider = manager.get_provider(row.provider)
            if isinstance(provider, CryptoPayProvider) and provider.enabled(config):
                methods[row.provider] = WebPaymentMethod(row.provider, row, provider.test_mode)
    if methods:
        terms = await session.scalar(select(Bot.terms_url).where(Bot.id == bot_id))
        if not purchase_terms_url(terms):
            methods = {
                key: method for key, method in methods.items()
                if not purchase_terms_required(terms, live_payment=not method.test_mode)
            }
    return methods


async def web_customer(
    session: AsyncSession, bot_id: int, token: str, *, create: bool = False, for_update: bool = False,
) -> User | None:
    """Привязывает браузер к отдельному покупателю по хешу случайного cookie."""
    digest = hashlib.sha256(token.encode()).hexdigest()
    statement = select(User).where(User.bot_id == bot_id, User.web_session_digest == digest)
    if for_update:
        statement = statement.with_for_update(key_share=True).execution_options(populate_existing=True)
    customer = await session.scalar(statement)
    if customer is not None and not customer.is_anonymized:
        return customer
    if not create:
        return None
    try:
        async with session.begin_nested():
            if customer is not None:
                customer.web_session_digest = None
                await session.flush()
            customer = User(bot_id=bot_id, telegram_id=None, web_session_digest=digest)
            session.add(customer)
            await session.flush()
    except IntegrityError:
        customer = await session.scalar(statement)
        if customer is None or customer.is_anonymized:
            raise
    return customer


async def create_web_order(
    session: AsyncSession, *, customer: User, product: Product, request_key: str, method: WebPaymentMethod,
    birth: BirthProfileInput, solar: SolarSelection | None, cover_theme: str | None = None,
    partner_birth: BirthProfileInput | None = None,
    terms_accepted_url: str | None = None,
    finance_focus: str | None = None,
    child_focus: str | None = None,
    trial_id: int | None = None,
    continue_finance_trial: bool = False,
) -> Order:
    """Фиксирует одну анкету и сумму при повторной отправке той же формы."""
    if product.bot_id not in (None, customer.bot_id) or not product.is_active or product.price <= 0:
        raise ValueError("Этот отчёт сейчас недоступен.")
    if product.currency != "RUB":
        raise ValueError("Для покупки на сайте нужна цена в рублях.")
    if method.setting.bot_id != customer.bot_id:
        raise ValueError("Способ оплаты недоступен.")
    customer = await session.get(User, customer.id, with_for_update=True, populate_existing=True)
    if customer is None or customer.is_anonymized:
        raise ValueError("Открой витрину заново, чтобы создать заказ.")
    key = hashlib.sha256(f"{customer.id}:{request_key}".encode()).hexdigest()
    existing = await session.scalar(select(Order).where(
        Order.bot_id == customer.bot_id, Order.user_id == customer.id, Order.web_request_key == key,
    ))
    if existing is not None:
        return existing
    published = await session.scalar(select(Bot.terms_url).where(Bot.id == customer.bot_id))
    accepted_terms = require_purchase_terms(published, terms_accepted_url, live_payment=not method.test_mode)
    validate_cover_theme(cover_theme)
    validate_finance_focus(product.code, finance_focus)
    validate_child_focus(product.code, child_focus)
    async with session.begin_nested():
        trial = await find_web_trial(session, customer, trial_id) if trial_id is not None else None
        if trial is not None and trial.product_id != product.id:
            trial = None
        profile = await _create_order_profile(session, customer, birth, trial_profile_id=trial.profile_id if trial else None)
        finance_trial = None
        if continue_finance_trial:
            if trial is None:
                raise ValueError("Открой сохранённую пробу в этом браузере, чтобы её продолжить.")
            finance_trial = await finance_trial_for_order(
                session, trial_id=trial.id, user_id=customer.id, product_id=product.id, product_code=product.code,
                profile_id=profile.id, selected_focus=finance_focus,
            )
        partner = await _create_order_profile(
            session, customer, partner_birth, prefix="partner_", trial_profile_id=trial.partner_id if trial else None,
        ) if partner_birth else None
        await asyncio.to_thread(validate_partner_input, product.code, partner)
        partner_id = partner.id if partner else None
        source_trial_id = (trial.id if trial and trial.profile_id == profile.id and trial.partner_id == partner_id else None)
        try:
            options = await asyncio.to_thread(validate_birth_input_for_product, product.code, profile, solar)
        except PlaceSelectionError as exc:
            raise WebPlaceSelection(exc, "solar_geonames_id") from exc
        order = Order(
            report_language=locale(language.get()),
            bot_id=customer.bot_id, user_id=customer.id, birth_profile_id=profile.id, product_id=product.id,
            amount=product.price, currency=product.currency, status="awaiting_payment", solar_options=options,
            cover_theme=cover_theme, partner_profile_id=partner_id,
            finance_focus=finance_focus,
            finance_trial=finance_trial,
            source_trial_id=source_trial_id,
            child_focus=child_focus,
            terms_accepted_url=accepted_terms, terms_accepted_at=datetime.now(UTC) if accepted_terms else None,
            web_request_key=key, web_payment_method=method.key, web_payment_test=method.test_mode,
        )
        session.add(order)
    return order


async def _create_order_profile(
    session: AsyncSession, customer: User, birth: BirthProfileInput, *, prefix: str = "",
    trial_profile_id: int | None = None,
) -> BirthProfile:
    """Связывает ошибки места и времени с первой или второй анкетой формы."""
    try:
        fields = await birth_profile_fields(birth)
    except PlaceSelectionError as exc:
        raise WebPlaceSelection(exc, f"{prefix}geonames_id") from exc
    except BirthTimeSelectionError as exc:
        raise BirthTimeSelectionError(str(exc), choices=exc.choices, field=f"{prefix}{exc.field}") from exc
    except BirthInputError as exc:
        raise BirthInputError(str(exc), field=f"{prefix}{exc.field}", suggestions=exc.suggestions) from exc
    repo = BirthProfileRepository(session)
    if trial_profile_id is not None:
        saved = await repo.get_for_user(bot_id=customer.bot_id, user_id=customer.id, profile_id=trial_profile_id)
        if saved is not None and _same_order_profile(saved, fields):
            return saved
    return await repo.create(bot_id=customer.bot_id, user_id=customer.id, **fields)


def _same_order_profile(saved: BirthProfile, fields: dict) -> bool:
    """Сверяет анкету полностью с учётом округления координат при записи."""
    for key, value in fields.items():
        original = getattr(saved, key)
        if original == value:
            continue
        if (key in {"latitude", "longitude"} and original is not None and value is not None
                and abs(original - value) <= Decimal("0.0000005")):
            continue
        return False
    return True


async def prepare_web_invoice(
    session: AsyncSession, order: Order, method: WebPaymentMethod, *, product: Product, return_url: str,
) -> Payment:
    """Под блокировкой заказа возвращает ранее созданный счёт или создаёт один новый."""
    customer = await session.get(User, order.user_id, with_for_update=True, populate_existing=True)
    if customer is None or customer.is_anonymized:
        raise ValueError("Данные для заказа удалены.")
    await session.get(Order, order.id, with_for_update=True, populate_existing=True)
    existing = await PaymentRepository(session).get_for_order(order.id, bot_id=order.bot_id)
    if existing is not None:
        return existing
    if order.status != "awaiting_payment" or method.key != order.web_payment_method:
        raise ValueError("Для этого заказа нельзя открыть счёт.")
    if method.test_mode != order.web_payment_test:
        raise ValueError("Режим кассы изменился. Создай новый заказ.")
    published = await session.scalar(select(Bot.terms_url).where(Bot.id == order.bot_id))
    require_purchase_terms(
        published, order.terms_accepted_url if order.terms_accepted_at else None, live_payment=not method.test_mode,
    )
    payment_return = return_url
    if method.key in CRYPTO_PAY_PROVIDERS and urlsplit(return_url).scheme != "https":
        payment_return = None
    payment = await PaymentProviderManager(session).create_payment_for_setting(
        setting=method.setting, order_id=order.id, amount=order.amount, currency=order.currency,
        description=f"{product.title} · заказ №{order.id}", return_url=payment_return, web_payment_method=method.key,
    )
    if payment.provider != method.setting.provider:
        raise ValueError("Касса вернула счёт другого провайдера.")
    return payment


async def confirm_simulated_web_payment(session: AsyncSession, order: Order, payment: Payment) -> None:
    """Имитирует подтверждение только для локального тестового счёта."""
    if not (
        settings.is_dev_mode and not settings.is_production and not settings.allow_live_payment_calls
        and order.web_payment_test and payment.provider == "yookassa"
        and (payment.raw_payload or {}).get("simulation") is True
        and payment.status in {"pending", "succeeded"}
    ):
        raise ValueError("Тестовое подтверждение недоступно.")
    await PaymentProcessingService(session).process_event(PaymentWebhookEvent(
        provider=payment.provider, provider_payment_id=payment.provider_payment_id or "",
        status="succeeded", raw_payload={"simulation": True, "source": "web_checkout"},
        bot_id=order.bot_id, order_id=order.id, user_id=order.user_id, amount=order.amount,
        currency=order.currency, event_id=f"web-sim-{payment.id}", signature_verified=True,
        payment_method=order.web_payment_method, test_mode=True,
    ), send_to_telegram=False)
