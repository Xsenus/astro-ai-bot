"""Русский комментарий: Stage 7.9 проверяет конфигурационные edge cases и production fail-closed.

Эти тесты не включают live API. Они создают временные env-наборы и проверяют,
что Settings нормализует URL, запрещает мусорные значения и принимает только
явно заданную production-конфигурацию без placeholder-секретов.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.config import Settings


_REQUIRED_PRODUCTION_ENV = {
    "APP_ENV": "production",
    "DEBUG": "false",
    "BASE_URL": "https://astro.example",
    "LOG_LEVEL": "INFO",
    "DATABASE_URL": "postgresql+asyncpg://astro:strong-password@postgres:5432/astro_ai_bot",
    "REDIS_URL": "redis://redis:6379/0",
    "SECRET_KEY": "stage79-secret-key-value-with-more-than-32-chars",
    "ADMIN_USERNAME": "owner_astro",
    "ADMIN_PASSWORD": "StrongAdminPassword123!",
    "ADMIN_SESSION_SECRET": "stage79-session-secret-value-with-more-than-32-chars",
    "BOT_POLLING_ENABLED": "false",
    "BOT_WEBHOOK_ENABLED": "false",
    "ALLOW_LIVE_TELEGRAM_CALLS": "false",
    "TELEGRAM_WEBHOOK_BASE_URL": "https://astro.example",
    "TELEGRAM_WEBHOOK_SECRET": "stage79-telegram-webhook-secret-32-plus",
    "TELEGRAM_DELIVERY_ENABLED": "true",
    "AI_PROVIDER": "mock",
    "OPENAI_MODEL": "gpt-4o-mini",
    "OPENAI_TIMEOUT_SECONDS": "60",
    "ALLOW_LIVE_AI_CALLS": "false",
    "AI_MAX_INPUT_TOKENS": "12000",
    "AI_MAX_OUTPUT_TOKENS": "6000",
    "AI_REPORT_TEMPERATURE": "0.7",
    "AI_COST_TRACKING_ENABLED": "true",
    "AI_CALL_POLICY": "hybrid",
    "AI_EXTERNAL_PRODUCT_CODES": "vip_all_reports,finance_report",
    "AI_CACHE_ENABLED": "true",
    "AI_CACHE_TTL_DAYS": "365",
    "AI_FALLBACK_CACHE_TTL_HOURS": "6",
    "AI_MAX_RETRIES": "0",
    "AI_STORE_PROMPT_PAYLOADS": "false",
    "DEFAULT_PAYMENT_PROVIDER": "yookassa",
    "FILE_STORAGE_PATH": "storage",
    "SEED_DEMO_DATA": "false",
    "ALLOW_LIVE_PAYMENT_CALLS": "false",
    "PAYMENT_WEBHOOK_BASE_URL": "https://astro.example",
}


def _apply_production_env(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> None:
    """Русский комментарий: выставляет полный безопасный набор production env для Settings."""

    for key, value in {**_REQUIRED_PRODUCTION_ENV, **overrides}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())


def test_stage79_settings_normalize_urls_and_db_aliases(monkeypatch, tmp_path: Path) -> None:
    """Русский комментарий: проверяет нормализацию URL, префиксов, путей и DB aliases."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FILE_STORAGE_PATH", "custom_storage")
    for key in ("STORAGE_PATH", "REPORTS_STORAGE_PATH", "LOGOS_STORAGE_PATH"):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(
        api_prefix="api/",
        base_url="https://astro.example/",
        payment_webhook_base_url="https://pay.example/",
        telegram_webhook_base_url="https://tg.example/",
        openai_base_url="https://openai.example/v1/",
        database_url="postgresql://user:pass@db:5432/name",
        log_level="warning",
        ai_external_product_codes="vip_all_reports, finance_report,",
    )
    assert settings.api_prefix == "/api"
    assert settings.base_url == "https://astro.example"
    assert settings.payment_webhook_base_url == "https://pay.example"
    assert settings.telegram_webhook_base_url == "https://tg.example"
    assert settings.openai_base_url == "https://openai.example/v1"
    assert settings.log_level == "WARNING"
    assert settings.storage_path == Path("custom_storage")
    assert settings.reports_storage_path == Path("custom_storage/reports")
    assert settings.logos_storage_path == Path("custom_storage/logos")
    assert settings.async_database_url == "postgresql+asyncpg://user:pass@db:5432/name"
    assert settings.sync_database_url == "postgresql://user:pass@db:5432/name"
    assert settings.ai_external_product_code_set == {"vip_all_reports", "finance_report"}
    assert settings.session_cookie_secure is True


def test_stage79_settings_reject_invalid_enums() -> None:
    """Русский комментарий: проверяет fail-fast для неправильных provider/policy/log values."""

    with pytest.raises(ValidationError):
        Settings(log_level="verbose")
    with pytest.raises(ValidationError):
        Settings(ai_call_policy="always_live")
    with pytest.raises(ValidationError):
        Settings(ai_provider="unknown_ai")
    with pytest.raises(ValidationError):
        Settings(default_payment_provider="unknown_pay")


def test_stage79_production_runtime_accepts_complete_safe_env(monkeypatch, tmp_path: Path) -> None:
    """Русский комментарий: production validate_runtime проходит только с полным safe env."""

    monkeypatch.chdir(tmp_path)
    _apply_production_env(monkeypatch)
    settings = Settings()
    settings.validate_runtime()
    assert settings.is_production is True
    assert settings.is_dev_mode is False


def test_stage79_production_runtime_rejects_specific_dangerous_switches(monkeypatch, tmp_path: Path) -> None:
    """Русский комментарий: production validate_runtime отклоняет DEBUG, demo seed и mock provider."""

    monkeypatch.chdir(tmp_path)
    _apply_production_env(monkeypatch, DEBUG="true")
    with pytest.raises(RuntimeError, match="DEBUG"):
        Settings().validate_runtime()

    _apply_production_env(monkeypatch, DEBUG="false", SEED_DEMO_DATA="true")
    with pytest.raises(RuntimeError, match="SEED_DEMO_DATA"):
        Settings().validate_runtime()

    _apply_production_env(monkeypatch, SEED_DEMO_DATA="false", DEFAULT_PAYMENT_PROVIDER="mock")
    with pytest.raises(RuntimeError, match="DEFAULT_PAYMENT_PROVIDER"):
        Settings().validate_runtime()


def test_stage79_configured_env_keys_reads_dotenv(monkeypatch, tmp_path: Path) -> None:
    """Русский комментарий: `_configured_env_keys` учитывает .env без чтения секретных значений в лог."""

    monkeypatch.chdir(tmp_path)
    Path(".env").write_text("\n# comment\nSTAGE79_FROM_FILE=value\nBROKEN_LINE\n", encoding="utf-8")
    keys = Settings._configured_env_keys()
    assert "STAGE79_FROM_FILE" in keys
    assert "BROKEN_LINE" not in keys
