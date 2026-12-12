"""Тестовая сеть Crypto Pay с монетами JET."""

from app.config import settings as app_settings
from app.services.payments.cryptopay import CryptoPayProvider

TESTNET_URL = "https://testnet-pay.crypt.bot"


class CryptoPayTestnetProvider(CryptoPayProvider):
    """Проводит проверку на отдельном тестовом сервере Crypto Pay."""

    provider_name = "crypto_pay_testnet"
    api_url = TESTNET_URL
    test_mode = True
    accepted_assets = ("JET",)
    label = "Crypto Pay Testnet"

    def enabled(self, config: dict) -> bool:
        """Разрешает только тестовый ключ и тестовую инфраструктуру."""
        return bool(
            app_settings.crypto_pay_testnet_calls and app_settings.is_dev_mode and not app_settings.is_production
            and config.get("test_mode", True) is True and config.get("secret_key")
        )
