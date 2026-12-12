"""Русский комментарий: модуль `app/services/payments/manager.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as app_settings
from app.models.bot import BotPaymentSetting
from app.models.payment import Payment
from app.repositories.bots import BotRepository
from app.repositories.orders import OrderRepository
from app.repositories.payments import PaymentRepository
from app.services.bots.token_crypto import TokenCrypto
from app.services.payments.base import PaymentCreateRequest, PaymentProvider, PaymentProviderResult
from app.services.payments.cryptopay import CryptoPayProvider
from app.services.payments.cryptopay_testnet import CryptoPayTestnetProvider
from app.services.payments.mock_provider import MockPaymentProvider
from app.services.payments.prodamus_provider import ProdamusProvider
from app.services.payments.telegram_stars_provider import TelegramStarsProvider
from app.services.payments.yookassa_provider import YooKassaProvider
from app.services.payments.yoomoney import YOOMONEY, YooMoneyProvider


class PaymentProviderManager:
    """Русский комментарий: класс `PaymentProviderManager` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(self, session: AsyncSession, token_crypto: TokenCrypto | None = None):
        """Русский комментарий: функция `__init__` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.session = session
        self.token_crypto = token_crypto or TokenCrypto()
        self.providers: dict[str, PaymentProvider] = {
            "mock": MockPaymentProvider(),
            "yookassa": YooKassaProvider(),
            YOOMONEY: YooMoneyProvider(),
            "prodamus": ProdamusProvider(),
            "telegram_stars": TelegramStarsProvider(),
            "crypto_pay": CryptoPayProvider(),
            "crypto_pay_testnet": CryptoPayTestnetProvider(),
        }

    def _normalize_provider_name(self, provider_name: str | None) -> str:
        """Русский комментарий: функция `_normalize_provider_name` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return (provider_name or "").lower().strip()

    def _ensure_provider_allowed(self, provider_name: str) -> None:
        """Русский комментарий: функция `_ensure_provider_allowed` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if (
            app_settings.is_production
            and provider_name == "mock"
            and not app_settings.allow_mock_provider_in_production
        ):
            raise ValueError("Mock payment provider is disabled in production")

    def get_provider(self, provider_name: str) -> PaymentProvider:
        """Русский комментарий: функция `get_provider` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        normalized = self._normalize_provider_name(provider_name)
        provider = self.providers.get(normalized)
        if provider is None:
            raise ValueError(f"Unsupported payment provider: {provider_name}")
        self._ensure_provider_allowed(normalized)
        return provider

    async def get_provider_for_bot(self, bot_id: int) -> PaymentProvider:
        """Русский комментарий: функция `get_provider_for_bot` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        setting = await BotRepository(self.session).get_active_payment_setting(bot_id)
        provider_name = setting.provider if setting else app_settings.default_payment_provider
        return self.get_provider(provider_name)

    async def get_setting_for_bot(self, bot_id: int, provider: str | None = None) -> BotPaymentSetting | None:
        """Русский комментарий: функция `get_setting_for_bot` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if provider:
            result = await self.session.execute(
                select(BotPaymentSetting).where(
                    BotPaymentSetting.bot_id == bot_id,
                    BotPaymentSetting.provider == provider,
                )
            )
            return result.scalar_one_or_none()
        return await BotRepository(self.session).get_active_payment_setting(bot_id)

    def decrypt_setting(self, setting: BotPaymentSetting | None) -> dict[str, Any]:
        """Русский комментарий: функция `decrypt_setting` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if setting is None:
            return {"test_mode": True}
        decrypted_settings: dict[str, Any] = {}
        if setting.settings_encrypted:
            decrypted = self.token_crypto.decrypt(setting.settings_encrypted)
            try:
                decoded = json.loads(decrypted or "{}")
                decrypted_settings = decoded if isinstance(decoded, dict) else {}
            except json.JSONDecodeError:
                decrypted_settings = {}
        if setting.webhook_secret_encrypted:
            decrypted_settings["webhook_secret"] = self.token_crypto.decrypt(setting.webhook_secret_encrypted) or ""
        decrypted_settings.setdefault("test_mode", True)
        return decrypted_settings

    async def get_provider_settings(self, *, bot_id: int, provider: str | None = None) -> tuple[PaymentProvider, BotPaymentSetting | None, dict[str, Any]]:
        """Русский комментарий: функция `get_provider_settings` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        setting = await self.get_setting_for_bot(bot_id, provider=provider)
        provider_name = provider or (setting.provider if setting else app_settings.default_payment_provider)
        return self.get_provider(provider_name), setting, self.decrypt_setting(setting)

    async def create_payment(
        self,
        *,
        bot_id: int,
        order_id: int,
        amount: Decimal,
        currency: str,
        description: str,
    ) -> Payment:
        """Русский комментарий: функция `create_payment` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        existing = await PaymentRepository(self.session).get_for_order(order_id)
        if existing and existing.status in {"pending", "succeeded"}:
            return existing

        provider, setting, decrypted_settings = await self.get_provider_settings(bot_id=bot_id)
        return await self._create_payment_with_provider(
            provider=provider,
            settings=decrypted_settings,
            bot_id=bot_id,
            order_id=order_id,
            amount=amount,
            currency=currency,
            description=description,
        )

    async def create_payment_for_setting(
        self,
        *,
        setting: BotPaymentSetting,
        order_id: int,
        amount: Decimal,
        currency: str,
        description: str,
        return_url: str | None = None,
        web_payment_method: str | None = None,
    ) -> Payment:
        """Русский комментарий: функция `create_payment_for_setting` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        provider = self.get_provider(setting.provider)
        decrypted_settings = self.decrypt_setting(setting)
        if web_payment_method:
            decrypted_settings["web_checkout"] = True
            if provider.provider_name == "yookassa":
                decrypted_settings["payment_method"] = web_payment_method
        return await self._create_payment_with_provider(
            provider=provider,
            settings=decrypted_settings,
            bot_id=setting.bot_id,
            order_id=order_id,
            amount=amount,
            currency=currency,
            description=description,
            allow_existing=False,
            return_url=return_url,
        )

    async def _create_payment_with_provider(
        self,
        *,
        provider: PaymentProvider,
        settings: dict[str, Any],
        bot_id: int,
        order_id: int,
        amount: Decimal,
        currency: str,
        description: str,
        allow_existing: bool = True,
        return_url: str | None = None,
    ) -> Payment:
        """Русский комментарий: функция `_create_payment_with_provider` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if allow_existing:
            existing = await PaymentRepository(self.session).get_for_order(order_id, bot_id=bot_id, provider=provider.provider_name)
            if existing and existing.status in {"pending", "succeeded"}:
                return existing
        order = await OrderRepository(self.session).get_with_details(order_id)
        user_id = getattr(order, "user_id", None)
        product_code = getattr(getattr(order, "product", None), "code", None)
        metadata = {"bot_id": bot_id, "order_id": order_id, "user_id": user_id, "product_code": product_code}
        result = await provider.create_payment(
            PaymentCreateRequest(
                bot_id=bot_id,
                order_id=order_id,
                user_id=user_id,
                product_code=product_code,
                amount=amount,
                currency=currency,
                description=description,
                return_url=return_url,
                metadata=metadata,
                idempotence_key=f"astro-{provider.provider_name}-order-{order_id}",
            ),
            settings,
        )
        payment = await self.persist_payment(bot_id=bot_id, order_id=order_id, result=result)
        return payment

    async def persist_payment(self, *, bot_id: int, order_id: int, result: PaymentProviderResult) -> Payment:
        """Русский комментарий: функция `persist_payment` в `app/services/payments/manager.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        payment = await PaymentRepository(self.session).create(
            bot_id=bot_id,
            order_id=order_id,
            provider=result.provider,
            provider_payment_id=result.provider_payment_id,
            status=result.status,
            payment_url=result.payment_url,
            raw_payload={
                **(result.raw_payload or {}),
                "amount": str(result.amount) if result.amount is not None else None,
                "currency": result.currency,
                "error_code": result.error_code,
                "error_message": result.error_message,
            },
        )
        if payment.provider == "mock":
            payment.payment_url = f"{app_settings.base_url}/mock-payments/{payment.id}"
            payment.raw_payload = {
                **(payment.raw_payload or {}),
                "payment_id": payment.id,
                "payment_url": payment.payment_url,
            }
            await self.session.flush()
        return payment
