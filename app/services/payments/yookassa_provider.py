"""Русский комментарий: модуль `app/services/payments/yookassa_provider.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import logging
from decimal import Decimal
from uuid import uuid4

import httpx

from app.config import settings as app_settings
from app.services.payments.base import PaymentCreateRequest, PaymentProvider, PaymentProviderResult, PaymentWebhookEvent
from app.services.payments.security import hmac_sha256_hex, lowercase_headers, secure_compare

logger = logging.getLogger(__name__)

YOOKASSA_METHODS = ("sbp", "bank_card", "yoo_money")


def yookassa_remote_enabled(test_mode: bool) -> bool:
    """Разрешает отдельное подключение к тестовому магазину в тестовом окружении."""
    return app_settings.allow_live_payment_calls or (
        test_mode and app_settings.yookassa_test_shop_calls
        and app_settings.is_dev_mode and not app_settings.is_production
    )


class YooKassaProvider(PaymentProvider):
    """Русский комментарий: класс `YooKassaProvider` в `app/services/payments/yookassa_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider_name = "yookassa"

    async def create_payment(self, request: PaymentCreateRequest, settings: dict) -> PaymentProviderResult:
        """Русский комментарий: функция `create_payment` в `app/services/payments/yookassa_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        test_mode = bool(settings.get("test_mode", True))
        remote = yookassa_remote_enabled(test_mode)
        metadata = {
            "bot_id": str(request.bot_id),
            "order_id": str(request.order_id),
            "user_id": str(request.user_id or ""),
            "product_code": str(request.product_code or ""),
            **{str(k): str(v) for k, v in (request.metadata or {}).items()},
        }
        idempotence_key = request.idempotence_key or f"astro-yookassa-order-{request.order_id}"
        payload = {
            "amount": {"value": _money(request.amount), "currency": request.currency},
            "capture": True,
            "confirmation": {
                "type": "redirect",
                "return_url": request.return_url or settings.get("return_url") or app_settings.base_url,
            },
            "description": (request.description or f"ASTRO order #{request.order_id}")[:128],
            "metadata": metadata,
        }
        method = settings.get("payment_method")
        if method:
            if method not in YOOKASSA_METHODS:
                raise ValueError("Unsupported YooKassa payment method")
            if method == "sbp" and test_mode and remote:
                raise ValueError("Для проверки СБП через ЮKassa нужен рабочий магазин.")
            payload["payment_method_data"] = {"type": method}
        if test_mode and not remote:
            if settings.get("web_checkout") and request.return_url:
                payment_url = request.return_url
            else:
                payment_url = None
            provider_payment_id = f"yookassa_sim_{request.order_id}_{uuid4().hex[:12]}"
            payment_url = payment_url or f"{app_settings.payment_webhook_base_url}/sandbox/yookassa/{provider_payment_id}"
            logger.info("YooKassa sandbox simulation used for order_id=%s bot_id=%s", request.order_id, request.bot_id)
            return PaymentProviderResult(
                provider=self.provider_name,
                provider_payment_id=provider_payment_id,
                status="pending",
                payment_url=payment_url,
                amount=Decimal(request.amount),
                currency=request.currency,
                raw_payload={
                    "simulation": True,
                    "test_mode": True,
                    "idempotence_key": idempotence_key,
                    "request_payload": payload,
                    "confirmation": {"confirmation_url": payment_url},
                },
            )

        if not remote:
            return PaymentProviderResult(
                provider=self.provider_name,
                provider_payment_id=f"yookassa_blocked_{request.order_id}",
                status="failed",
                amount=Decimal(request.amount),
                currency=request.currency,
                raw_payload={"live_call_blocked": True, "request_payload": payload},
                error_code="live_calls_disabled",
                error_message="ALLOW_LIVE_PAYMENT_CALLS=false",
            )

        shop_id = str(settings.get("shop_id") or "")
        secret_key = str(settings.get("secret_key") or "")
        if not shop_id or not secret_key or secret_key.startswith("change-me"):
            return PaymentProviderResult(
                provider=self.provider_name,
                provider_payment_id=f"yookassa_invalid_credentials_{request.order_id}",
                status="failed",
                amount=Decimal(request.amount),
                currency=request.currency,
                raw_payload={"request_payload": payload},
                error_code="invalid_credentials",
                error_message="YooKassa credentials are missing or placeholder",
            )

        async with httpx.AsyncClient(base_url=app_settings.yookassa_api_base_url, timeout=20) as client:
            if test_mode or settings.get("web_checkout"):
                shop = await self._confirm_shop(client, (shop_id, secret_key), test_mode=test_mode)
                if method and method not in (shop.get("payment_methods") or ()):
                    raise ValueError("Выбранный способ недоступен в магазине ЮKassa.")
            response = await client.post(
                "/payments",
                auth=(shop_id, secret_key),
                headers={"Idempotence-Key": idempotence_key},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict):
            raise ValueError("ЮKassa не вернула счёт.")
        confirmation = data.get("confirmation") or {}
        if settings.get("web_checkout"):
            amount = data.get("amount") or {}
            if (
                not isinstance(amount, dict) or not isinstance(confirmation, dict)
                or not data.get("id") or _decimal_or_none(amount.get("value")) != request.amount
                or amount.get("currency") != request.currency
                or (data.get("status") == "pending" and not str(confirmation.get("confirmation_url") or "").startswith("https://"))
            ):
                raise ValueError("ЮKassa вернула некорректный счёт.")
        if (settings.get("web_checkout") or test_mode) and data.get("test") is not test_mode:
            raise ValueError("Режим платежа ЮKassa отличается от настроек кассы.")
        return PaymentProviderResult(
            provider=self.provider_name,
            provider_payment_id=str(data.get("id")),
            status=self.normalize_status(str(data.get("status") or "pending")),
            payment_url=confirmation.get("confirmation_url"),
            amount=_decimal_or_none((data.get("amount") or {}).get("value")),
            currency=(data.get("amount") or {}).get("currency"),
            # Платёжные реквизиты клиента и данные карты для выдачи отчёта не нужны.
            raw_payload={"test": data.get("test"), "status": data.get("status"), "method": method},
        )

    async def verify_webhook_signature(self, payload: dict, headers: dict[str, str], settings: dict) -> bool:
        """Русский комментарий: функция `verify_webhook_signature` в `app/services/payments/yookassa_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        secret = str(settings.get("webhook_secret") or "")
        if not secret:
            return bool(settings.get("test_mode", True)) and app_settings.is_dev_mode and not app_settings.is_production
        normalized_headers = lowercase_headers(headers)
        explicit_secret = normalized_headers.get("x-webhook-secret") or normalized_headers.get("x-yookassa-webhook-secret")
        if explicit_secret and secure_compare(explicit_secret, secret):
            return True
        received = (
            normalized_headers.get("x-yookassa-signature")
            or normalized_headers.get("x-webhook-signature")
            or normalized_headers.get("signature")
        )
        expected = hmac_sha256_hex(payload, secret)
        return secure_compare(received, expected)

    async def parse_webhook(self, payload: dict, headers: dict[str, str], settings: dict) -> PaymentWebhookEvent:
        """Русский комментарий: функция `parse_webhook` в `app/services/payments/yookassa_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        obj = payload.get("object") if isinstance(payload.get("object"), dict) else payload
        remote = yookassa_remote_enabled(bool(settings.get("test_mode", True)))
        if remote:
            obj = await self.confirm_webhook_object(payload, settings)
            verified = True
        else:
            verified = await self.verify_webhook_signature(payload, headers, settings)
        metadata = obj.get("metadata") if isinstance(obj.get("metadata"), dict) else {}
        provider_payment_id = str(obj.get("id") or payload.get("provider_payment_id") or "")
        event_name = str(payload.get("event") or obj.get("event") or obj.get("status") or "pending")
        if remote:
            # Поля входящего HTTP-запроса не должны дополнять ответ кассы.
            payload = {}
        status = "refunded" if event_name == "refund.succeeded" and remote else self.normalize_status(str(obj.get("status") or event_name))
        amount_payload = obj.get("amount") if isinstance(obj.get("amount"), dict) else {}
        payment_method = obj.get("payment_method")
        return PaymentWebhookEvent(
            provider=self.provider_name,
            provider_payment_id=provider_payment_id,
            status=status,
            raw_payload={"event": event_name, "test": obj.get("test")} if remote else payload,
            bot_id=_int_or_none(metadata.get("bot_id") or payload.get("bot_id")),
            order_id=_int_or_none(metadata.get("order_id") or payload.get("order_id")),
            user_id=_int_or_none(metadata.get("user_id") or payload.get("user_id")),
            product_code=metadata.get("product_code") or payload.get("product_code"),
            amount=_decimal_or_none(amount_payload.get("value") or payload.get("amount")),
            currency=amount_payload.get("currency") or payload.get("currency"),
            event_id=str(payload.get("id") or payload.get("event") or provider_payment_id),
            signature_verified=verified,
            payment_method=payment_method.get("type") if isinstance(payment_method, dict) else None,
            test_mode=obj.get("test") if remote else None,
        )

    async def check_connection(self, config: dict) -> None:
        """Сверяет учётные данные и режим магазина запросом без выставления счёта."""
        test_mode = bool(config.get("test_mode", True))
        if not yookassa_remote_enabled(test_mode):
            raise ValueError("Вызовы API ЮKassa выключены для этого режима.")
        shop, secret = config.get("shop_id"), config.get("secret_key")
        if not shop or not secret:
            raise ValueError("Укажи идентификатор и секретный ключ магазина ЮKassa.")
        async with httpx.AsyncClient(base_url=app_settings.yookassa_api_base_url, timeout=10) as client:
            await self._confirm_shop(client, (str(shop), str(secret)), test_mode=test_mode)

    async def _confirm_shop(self, client: httpx.AsyncClient, auth: tuple[str, str], *, test_mode: bool) -> dict:
        """Проверяет идентификатор, среду и доступность магазина по API ЮKassa."""
        try:
            response = (await client.get("/me", auth=auth)).raise_for_status().json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError("ЮKassa не подтвердила доступ к магазину. Проверь реквизиты и подключение.") from exc
        if not isinstance(response, dict) or str(response.get("account_id")) != auth[0]:
            raise ValueError("ЮKassa вернула другой идентификатор магазина.")
        if response.get("test") is not test_mode:
            raise ValueError("Режим магазина ЮKassa отличается от настроек кассы.")
        if response.get("status") != "enabled":
            raise ValueError("ЮKassa не подтвердила, что магазин подключён.")
        return response

    async def confirm_webhook_object(self, payload: dict, config: dict) -> dict:
        """Сверяет уведомление с объектом из авторизованного API магазина ЮKassa."""
        from uuid import UUID

        event_type = payload.get("event")
        source = payload.get("object")
        if event_type not in {"payment.succeeded", "payment.canceled", "payment.waiting_for_capture", "refund.succeeded"} or not isinstance(source, dict):
            raise ValueError("Unsupported YooKassa notification")
        shop, secret = config.get("shop_id"), config.get("secret_key")
        if not shop or not secret:
            raise ValueError("YooKassa credentials missing")
        resource_id = str(UUID(str(source.get("id"))))
        test_mode = bool(config.get("test_mode", True))
        try:
            async with httpx.AsyncClient(base_url=app_settings.yookassa_api_base_url, timeout=10, auth=(shop, secret)) as client:
                if test_mode:
                    await self._confirm_shop(client, (str(shop), str(secret)), test_mode=True)
                if event_type == "refund.succeeded":
                    refund = (await client.get(f"/refunds/{resource_id}")).raise_for_status().json()
                    if refund.get("id") != resource_id or refund.get("status") != "succeeded":
                        raise ValueError("YooKassa refund not yet confirmed")
                    confirmed_id = str(UUID(str(refund.get("payment_id"))))
                else:
                    confirmed_id = resource_id
                payment = (await client.get(f"/payments/{confirmed_id}")).raise_for_status().json()
        except httpx.HTTPError as exc:
            raise ValueError("Could not confirm notification with YooKassa") from exc
        if not isinstance(payment, dict) or payment.get("test") is not test_mode:
            raise ValueError("Режим платежа отличается от настроек ЮKassa.")
        if payment.get("status") not in {"pending", "waiting_for_capture", "succeeded", "canceled"}:
            raise ValueError("YooKassa payment status missing")
        if payment.get("id") != confirmed_id or not isinstance(payment.get("amount"), dict) or not isinstance(payment.get("metadata"), dict):
            raise ValueError("YooKassa payment metadata missing")
        if payment.get("status") == "succeeded" and payment.get("paid") is not True:
            raise ValueError("YooKassa payment not paid")
        if event_type == "refund.succeeded":
            refunded = refund.get("amount") or {}
            if (
                payment.get("status") != "succeeded" or not isinstance(refunded, dict)
                or refunded.get("currency") != payment["amount"].get("currency")
                or _decimal_or_none(refunded.get("value")) != _decimal_or_none(payment["amount"].get("value"))
            ):
                raise ValueError("Partial refunds require reconciliation")
        return payment

    def normalize_status(self, provider_status: str | None) -> str:
        """Русский комментарий: функция `normalize_status` в `app/services/payments/yookassa_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        status = (provider_status or "pending").lower().strip()
        if status in {"succeeded", "payment.succeeded"}:
            return "succeeded"
        if status in {"canceled", "cancelled", "payment.canceled"}:
            return "cancelled"
        if status in {"waiting_for_capture", "pending"}:
            return "pending"
        if status in {"refund.succeeded", "refunded"}:
            return "refunded"
        return super().normalize_status(status)


def _money(value: Decimal) -> str:
    """Русский комментарий: функция `_money` в `app/services/payments/yookassa_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return f"{Decimal(value):.2f}"


def _int_or_none(value: object) -> int | None:
    """Русский комментарий: функция `_int_or_none` в `app/services/payments/yookassa_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _decimal_or_none(value: object) -> Decimal | None:
    """Русский комментарий: функция `_decimal_or_none` в `app/services/payments/yookassa_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except Exception:
        return None
