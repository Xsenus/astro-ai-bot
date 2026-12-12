"""Выставляет и сверяет фиатные счета Crypto Pay для веб-витрины."""

import hashlib
import hmac
import json
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import httpx

from app.config import settings as app_settings
from app.services.payments.base import PaymentCreateRequest, PaymentProvider, PaymentProviderResult, PaymentWebhookEvent

CRYPTO_PAY_PROVIDERS = frozenset({"crypto_pay", "crypto_pay_testnet"})
INVOICE_HOSTS = frozenset({"t.me", "pay.crypt.bot", "testnet-pay.crypt.bot", "app.crypt.bot"})


class CryptoPayProvider(PaymentProvider):
    """Принимает оплату через основное приложение Crypto Pay."""

    provider_name = "crypto_pay"
    api_url = "https://pay.crypt.bot"
    test_mode = False
    accepted_assets = ("USDT", "TON", "BTC", "ETH", "LTC", "BNB", "TRX", "USDC")
    label = "Crypto Pay"

    def enabled(self, config: dict) -> bool:
        """Проверяет ключ и разрешение для выбранной сети провайдера."""
        return app_settings.allow_live_payment_calls and config.get("test_mode") is False and bool(config.get("secret_key"))

    async def check_connection(self, config: dict) -> None:
        """Проверяет доступ к приложению без выставления счёта."""
        if not isinstance(await self._call("getMe", config, {}), dict):
            raise ValueError(f"{self.label} не подтвердил доступ к приложению.")

    async def create_payment(self, request: PaymentCreateRequest, settings: dict) -> PaymentProviderResult:
        """Фиксирует цену в валюте заказа и проверяет параметры полученного счёта."""
        amount = Decimal(request.amount)
        if not amount.is_finite() or amount <= 0 or request.currency not in {"RUB", "USD", "EUR"}:
            raise ValueError("Для криптосчёта нужна положительная цена в RUB, USD или EUR.")
        if not self.enabled(settings):
            return PaymentProviderResult(
                provider=self.provider_name, provider_payment_id=f"{self.provider_name}-disabled-{request.order_id}",
                status="failed", amount=amount, currency=request.currency,
                error_code="testnet_disabled" if self.test_mode else "crypto_pay_disabled",
                error_message=f"{self.label} выключен.",
            )
        if not self.test_mode and settings.get("web_checkout") is not True:
            raise ValueError(f"{self.label} недоступен для этой кассы.")
        reference = json.dumps({"bot": request.bot_id, "order": request.order_id}, separators=(",", ":"))
        invoice = await self._call("createInvoice", settings, {
            "currency_type": "fiat", "fiat": request.currency, "amount": format(amount, "f"),
            "accepted_assets": ",".join(self.accepted_assets), "description": request.description[:200],
            "allow_comments": False, "allow_anonymous": False, "expires_in": 1800, "payload": reference,
            **({"paid_btn_name": "callback", "paid_btn_url": request.return_url} if request.return_url else {}),
        })
        if not isinstance(invoice, dict):
            raise ValueError(f"{self.label} вернул неполный счёт.")
        invoice_id = invoice.get("invoice_id")
        url = invoice.get("web_app_invoice_url") or invoice.get("mini_app_invoice_url") or invoice.get("bot_invoice_url")
        if type(invoice_id) is not int or invoice_id <= 0 or not isinstance(url, str):
            raise ValueError(f"{self.label} вернул неполный счёт.")
        link = urlsplit(url)
        if link.scheme != "https" or link.hostname not in INVOICE_HOSTS or link.username is not None:
            raise ValueError(f"{self.label} вернул неизвестный адрес оплаты.")
        bot_id, order_id, quoted_amount, currency = self._invoice_details(invoice)
        if (bot_id, order_id, quoted_amount, currency) != (request.bot_id, request.order_id, amount, request.currency):
            raise ValueError(f"{self.label} вернул счёт с другими параметрами заказа.")
        return PaymentProviderResult(
            provider=self.provider_name, provider_payment_id=str(invoice_id), status="pending",
            payment_url=url, amount=amount, currency=request.currency, raw_payload={"testnet": self.test_mode},
        )

    async def parse_webhook(
        self, payload: dict, headers: dict[str, str], settings: dict, *, raw_body: bytes | None = None,
    ) -> PaymentWebhookEvent:
        """Проверяет подпись уведомления по исходному телу и запрашивает счёт в API."""
        if raw_body is None or not await self.verify_webhook_signature(payload, headers, settings, raw_body=raw_body):
            raise ValueError(f"Подпись {self.label} не подтверждена.")
        payload = json.loads(raw_body)
        if not isinstance(payload, dict):
            raise ValueError(f"Ожидается уведомление об оплате {self.label}.")
        notified = payload.get("payload")
        invoice_id = notified.get("invoice_id") if isinstance(notified, dict) else None
        if payload.get("update_type") != "invoice_paid" or type(invoice_id) is not int or invoice_id <= 0:
            raise ValueError(f"Ожидается уведомление об оплате {self.label}.")
        event = await self.check_invoice(invoice_id, settings)
        if event.status != "succeeded":
            raise ValueError(f"{self.label} пока не подтвердил оплату.")
        return event

    async def verify_webhook_signature(
        self, payload: dict, headers: dict[str, str], settings: dict, *, raw_body: bytes | None = None,
    ) -> bool:
        """Сверяет подпись по исходным байтам JSON и ключу приложения."""
        provided = headers.get("crypto-pay-api-signature", "")
        if not self.enabled(settings) or raw_body is None or not re.fullmatch(r"[0-9a-fA-F]{64}", provided):
            return False
        secret = hashlib.sha256(settings["secret_key"].encode("utf-8")).digest()
        expected = hmac.digest(secret, raw_body, "sha256").hex()
        return hmac.compare_digest(expected, provided.lower())

    async def check_invoice(self, invoice_id: int, settings: dict) -> PaymentWebhookEvent:
        """Сверяет сохранённый счёт и возвращает состояние, подтверждённое провайдером."""
        result = await self._call("getInvoices", settings, {"invoice_ids": str(invoice_id)})
        invoices = result if isinstance(result, list) else result.get("items")
        if not isinstance(invoices, list):
            raise ValueError(f"{self.label} вернул неполные данные счёта.")
        invoice = next((item for item in invoices if isinstance(item, dict) and item.get("invoice_id") == invoice_id), {})
        bot_id, order_id, amount, currency = self._invoice_details(invoice)
        provider_status = invoice.get("status")
        status = {"active": "pending", "paid": "succeeded", "expired": "cancelled"}.get(provider_status)
        paid_asset = invoice.get("paid_asset")
        if status is None or (status == "succeeded" and paid_asset not in self.accepted_assets):
            raise ValueError(f"{self.label} не подтвердил состояние счёта.")
        return PaymentWebhookEvent(
            provider=self.provider_name, provider_payment_id=str(invoice_id), status=status,
            raw_payload={"testnet": self.test_mode, "invoice_id": invoice_id, "paid_asset": paid_asset},
            bot_id=bot_id, order_id=order_id, amount=amount, currency=currency,
            event_id=f"{self.provider_name}:{invoice_id}:{provider_status}", signature_verified=True,
            payment_method=self.provider_name, test_mode=self.test_mode,
        )

    def _invoice_details(self, invoice: dict) -> tuple[int, int, Decimal, str]:
        """Извлекает покупку и исходную фиатную сумму из данных Crypto Pay."""
        try:
            reference = json.loads(invoice["payload"])
            bot_id, order_id = reference["bot"], reference["order"]
            amount, currency = Decimal(invoice["amount"]), invoice["fiat"]
            if (
                invoice.get("currency_type") != "fiat" or currency not in {"RUB", "USD", "EUR"}
                or type(bot_id) is not int or bot_id <= 0 or type(order_id) is not int or order_id <= 0
                or not amount.is_finite() or amount <= 0
            ):
                raise ValueError("Неверные данные счёта")
        except (InvalidOperation, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{self.label} вернул неполные данные заказа.") from exc
        return bot_id, order_id, amount, currency

    async def _call(self, method: str, config: dict, data: dict) -> dict | list:
        """Отправляет запрос на фиксированный адрес выбранной сети."""
        if not self.enabled(config):
            raise ValueError(f"{self.label} выключен.")
        try:
            async with httpx.AsyncClient(base_url=self.api_url, timeout=10) as client:
                response = await client.post(
                    f"/api/{method}", json=data, headers={"Crypto-Pay-API-Token": config["secret_key"]},
                )
                body = response.raise_for_status().json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError(f"Не удалось связаться с {self.label}.") from exc
        result = body.get("result") if isinstance(body, dict) and body.get("ok") is True else None
        if not isinstance(result, (dict, list)):
            raise ValueError(f"{self.label} отклонил запрос.")
        return result
