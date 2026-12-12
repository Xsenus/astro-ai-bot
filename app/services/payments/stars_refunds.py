"""Подтверждённые возвраты Telegram Stars по исходной квитанции."""

from aiogram import Bot as TelegramBot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.utils.token import TokenValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.bot import Bot
from app.models.order import Order
from app.models.payment import Payment
from app.models.user import User
from app.repositories.payments import PaymentRepository
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.base import PaymentWebhookEvent
from app.services.payments.processing import PaymentProcessingService
from app.services.payments.stars_checkout import STARS, stars_api_enabled, stars_charge_id, validate_stars_receipt
from app.services.telegram.api_session import telegram_session_options


def stars_refund_available(payment: Payment) -> bool:
    """Показывает, можно ли вернуть оплату этим ботом в текущей среде."""
    return (
        payment.provider == STARS and payment.status == "succeeded"
        and bool(stars_charge_id(payment)) and stars_api_enabled(payment.bot_id)
        and ((payment.raw_payload or {}).get("test_mode") is True) == settings.telegram_api_test_environment
    )


async def _record_refund(session: AsyncSession, payment: Payment, order: Order, charge: str, source: str) -> bool:
    """Фиксирует внешний возврат один раз и сохраняет исходный идентификатор списания."""
    if payment.status == "refunded":
        return False
    payment.raw_payload = {**(payment.raw_payload or {}), "stars_charge_id": charge}
    await PaymentProcessingService(session).process_event(
        PaymentWebhookEvent(
            provider=STARS, provider_payment_id=payment.provider_payment_id, status="refunded",
            raw_payload={"telegram_payment_charge_id": charge, "refund_source": source},
            bot_id=order.bot_id, order_id=order.id, user_id=order.user_id,
            amount=order.amount, currency=order.currency, event_id=f"refund:{charge}", signature_verified=True,
        ),
        send_to_telegram=False,
    )
    return True


async def record_stars_refund_notice(
    session: AsyncSession, *, bot_id: int, telegram_id: int, invoice_payload: str,
    amount: int, currency: str, charge: str,
) -> bool:
    """Принимает сервисное сообщение только для того же плательщика, счёта и списания."""
    order, payment = await validate_stars_receipt(
        session, bot_id=bot_id, telegram_id=telegram_id, invoice_payload=invoice_payload,
        amount=amount, currency=currency,
    )
    stored_charge = stars_charge_id(payment)
    if not charge or (stored_charge and stored_charge != charge):
        raise ValueError("Идентификатор возврата не совпадает со списанием.")
    if payment.status not in {"pending", "succeeded", "refunded"}:
        raise ValueError("Платёж недоступен для возврата.")
    if payment.status != "pending" and not stored_charge:
        raise ValueError("Исходная квитанция не найдена.")
    return await _record_refund(session, payment, order, charge, "telegram_notice")


async def request_stars_refund(session: AsyncSession, payment_id: int) -> tuple[Payment, bool]:
    """Возвращает звёзды тому же покупателю и сохраняет результат только по ответу Telegram."""
    payment = await PaymentRepository(session).get(payment_id, for_update=True)
    if payment is None or payment.provider != STARS:
        raise ValueError("Платёж Stars не найден.")
    if payment.status == "refunded":
        return payment, False
    if not stars_refund_available(payment):
        raise ValueError("Возврат для этого платежа или среды Telegram недоступен.")

    order = await session.get(Order, payment.order_id)
    bot = await session.get(Bot, payment.bot_id)
    user = await session.get(User, order.user_id) if order else None
    if (
        order is None or bot is None or user is None or user.telegram_id is None
        or order.bot_id != bot.id or user.bot_id != bot.id
        or order.currency != "XTR" or not payment.provider_payment_id
    ):
        raise ValueError("Не удалось сверить исходный заказ, сумму и получателя возврата.")
    try:
        token = TokenCrypto().decrypt(bot.telegram_token_encrypted or "")
    except ValueError as exc:
        raise ValueError("Токен бота для возврата недоступен.") from exc
    if not token:
        raise ValueError("Токен бота для возврата недоступен.")

    charge = stars_charge_id(payment)
    try:
        async with TelegramBot(token, **telegram_session_options()) as telegram:
            confirmed = await telegram.refund_star_payment(user.telegram_id, charge, request_timeout=20)
    except TelegramBadRequest as exc:
        if exc.message.strip().upper().removeprefix("BAD REQUEST: ") != "CHARGE_ALREADY_REFUNDED":
            raise ValueError("Telegram отклонил возврат. Статус платежа сохранён.") from exc
        confirmed = True
    except TokenValidationError as exc:
        raise ValueError("Токен бота для возврата недоступен.") from exc
    except (TelegramAPIError, TimeoutError) as exc:
        raise ValueError("Telegram пока не подтвердил возврат. Проверь платёж перед повтором.") from exc
    if confirmed is not True:
        raise ValueError("Telegram пока не подтвердил возврат. Проверь платёж перед повтором.")
    return payment, await _record_refund(session, payment, order, charge, "admin")
