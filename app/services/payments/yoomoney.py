"""Перевод из кошелька ЮMoney на кошелёк продавца через форму Quickpay."""

import hashlib
import hmac
import re
from decimal import Decimal
from secrets import token_urlsafe
from urllib.parse import quote, urlencode

from app.config import settings as app_settings
from app.services.payments.base import (
    PaymentCreateRequest,
    PaymentProvider,
    PaymentProviderResult,
    PaymentWebhookEvent,
)
from app.services.payments.checkout_terms import purchase_terms_url

YOOMONEY = "yoomoney"
WALLET = re.compile(r"4100[0-9]{7,16}")
LABEL = re.compile(r"ym1_([1-9a-f][0-9a-f]{0,15})_([1-9a-f][0-9a-f]{0,15})_([A-Za-z0-9_-]{24})")


def wallet_issue(config: dict) -> str | None:
    """Объясняет причину недоступности перевода без раскрытия реквизитов."""
    receiver = config.get("receiver")
    if not isinstance(receiver, str) or not WALLET.fullmatch(receiver):
        return "Проверь номер кошелька ЮMoney."
    if not config.get("webhook_secret"):
        return "Добавь секрет HTTP-уведомлений ЮMoney."
    if not app_settings.web_shop_enabled or config.get("web_checkout_enabled") is not True:
        return "Включи прямую оплату на внешней витрине."
    if not purchase_terms_url(app_settings.base_url) or not purchase_terms_url(
        app_settings.payment_webhook_base_url
    ):
        return "Укажи публичные HTTPS-адреса витрины и платёжных уведомлений."
    if not app_settings.allow_live_payment_calls or config.get("test_mode") is not False:
        return "Сервер не разрешает рабочие переводы ЮMoney."
    return None


def receiver_tag(config: dict) -> str:
    """Отличает кошельки без записи номера получателя в данные заказа."""
    return hashlib.sha256(config["receiver"].encode("ascii")).hexdigest()


def wallet_form(order, payment, config: dict, return_url: str) -> dict | None:
    """Формирует поля только для оплачиваемого заказа владельца в текущем кошельке."""
    if not (
        wallet_issue(config) is None
        and payment.status == "pending"
        and order.status == "awaiting_payment"
        and order.web_payment_method == YOOMONEY
        and order.web_payment_test is False
        and order.currency == "RUB"
        and payment.order_id == order.id
        and payment.bot_id == order.bot_id
        and payment.provider == YOOMONEY
        and (payment.raw_payload or {}).get("receiver_tag") == receiver_tag(config)
        and purchase_terms_url(return_url)
    ):
        return None
    return {
        "receiver": config["receiver"],
        "quickpay-form": "button",
        "paymentType": "PC",
        "sum": format(order.amount, ".2f"),
        "label": payment.provider_payment_id,
        "successURL": return_url,
    }


def _rubles(value: str) -> Decimal:
    """Принимает положительную конечную сумму в рублях с точностью до копейки."""
    if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", value) or Decimal(value) <= 0:
        raise ValueError("Некорректная сумма ЮMoney.")
    return Decimal(value)


class YooMoneyProvider(PaymentProvider):
    """Создаёт метку формы и принимает только подписанные уведомления о зачислении."""

    provider_name = YOOMONEY

    async def create_payment(
        self, request: PaymentCreateRequest, settings: dict
    ) -> PaymentProviderResult:
        """Выдаёт непрогнозируемую метку без персональных данных для одного веб-заказа."""
        if not (
            wallet_issue(settings) is None
            and settings.get("web_checkout") is True
            and request.currency == "RUB"
            and purchase_terms_url(request.return_url)
        ):
            raise ValueError("Прямая оплата ЮMoney сейчас недоступна.")
        amount = _rubles(str(request.amount))
        label = f"ym1_{request.bot_id:x}_{request.order_id:x}_{token_urlsafe(18)}"
        if not LABEL.fullmatch(label):
            raise ValueError("Некорректная метка заказа.")
        return PaymentProviderResult(
            provider=self.provider_name,
            provider_payment_id=label,
            status="pending",
            amount=amount,
            currency="RUB",
            raw_payload={"receiver_tag": receiver_tag(settings)},
        )

    async def verify_webhook_signature(self, payload: dict, headers: dict, settings: dict) -> bool:
        """Проверяет sign по канонической строке параметров ЮMoney, включая новые поля."""
        secret = settings.get("webhook_secret")
        if not secret or not all(
            isinstance(k, str) and re.fullmatch(r"[a-zA-Z0-9_-]+", k) and isinstance(v, str)
            for k, v in payload.items()
        ):
            return False
        signature = payload.get("sign", "")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", signature):
            return False
        data = urlencode(
            sorted((k, v) for k, v in payload.items() if k != "sign"),
            quote_via=quote,
            safe="",
        )
        expected = hmac.new(secret.encode(), data.encode("ascii"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.lower())

    async def parse_webhook(
        self, payload: dict, headers: dict, settings: dict
    ) -> PaymentWebhookEvent:
        """Сверяет вид перевода, валюту и списанную сумму. Не сохраняет данные отправителя."""
        if wallet_issue(settings) or not await self.verify_webhook_signature(
            payload, headers, settings
        ):
            raise ValueError("Не удалось подтвердить уведомление ЮMoney.")
        label = payload.get("label", "")
        match = LABEL.fullmatch(label)
        operation = payload.get("operation_id", "")
        if (
            not match
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", operation)
            or payload.get("notification_type") != "p2p-incoming"
            or payload.get("currency") != "643"
            or payload.get("codepro") != "false"
            or payload.get("unaccepted") != "false"
            or payload.get("test_notification", "false") != "false"
        ):
            raise ValueError("Нет подтверждённого перевода ЮMoney для заказа.")
        paid = _rubles(payload.get("withdraw_amount", ""))
        credited = _rubles(payload.get("amount", ""))
        if credited > paid:
            raise ValueError("Некорректное зачисление ЮMoney.")
        return PaymentWebhookEvent(
            provider=self.provider_name,
            provider_payment_id=label,
            bot_id=int(match[1], 16),
            order_id=int(match[2], 16),
            event_id=operation,
            payment_method=YOOMONEY,
            amount=paid,
            currency="RUB",
            status="succeeded",
            test_mode=False,
            signature_verified=True,
            raw_payload={"credited": str(credited), "receiver_tag": receiver_tag(settings)},
        )

    async def refund_payment(self, provider_payment_id, amount, settings):
        """Возврат перевода в личный кошелёк требует отдельной сверки."""
        raise ValueError("Автоматический возврат ЮMoney не поддерживается.")
