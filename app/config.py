"""Русский комментарий: модуль `app/config.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import os
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import Field, PositiveInt, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Русский комментарий: класс `Settings` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ASTRO AI Bot"
    app_env: str = "development"
    debug: bool = True
    api_prefix: str = "/api"
    base_url: str = "http://localhost:8000"
    log_level: str = "INFO"
    secret_key: str = "change-me"
    token_encryption_key: str = ""

    database_url: str = Field(default="postgresql+asyncpg://astro:astro@localhost:5432/astro_ai_bot")
    redis_url: str = "redis://localhost:6379/0"

    admin_username: str = "admin"
    admin_password: str = "admin-change-me"
    admin_session_secret: str = "change-me-admin-session-secret"

    astro_ephemeris_enabled: bool = False
    ai_provider: str = "mock"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_timeout_seconds: int = 60
    allow_live_ai_calls: bool = False
    ai_max_input_tokens: int = 12000
    ai_max_output_tokens: int = 6000
    ai_report_temperature: float = 0.7
    ai_cost_tracking_enabled: bool = True
    ai_call_policy: str = "hybrid"  # template_only | hybrid | openai_only
    ai_external_product_codes: str = "vip_all_reports"
    ai_cache_enabled: bool = True
    ai_cache_ttl_days: int = 365
    ai_fallback_cache_ttl_hours: int = 6
    ai_max_retries: int = 0
    ai_store_prompt_payloads: bool = False
    ai_strategy_version: str = "v1"
    ai_input_usd_per_million: Decimal = Decimal("0")
    ai_cached_input_usd_per_million: Decimal = Decimal("0")
    ai_output_usd_per_million: Decimal = Decimal("0")

    default_payment_provider: str = "mock"
    allow_live_payment_calls: bool = False
    payment_webhook_base_url: str = "http://localhost:8000"
    yookassa_api_base_url: str = "https://api.yookassa.ru/v3"
    yookassa_test_shop_calls: bool = False
    crypto_pay_testnet_calls: bool = False
    web_shop_enabled: bool = False
    prodamus_test_mode: bool = True
    telegram_stars_test_mode: bool = True
    # Идентификаторы витрины и покупателя для закрытой проверки в основной сети Telegram.
    telegram_stars_live_pilot: tuple[PositiveInt, PositiveInt] | None = None
    allow_mock_provider_in_production: bool = False

    # PDF rendering mode: playwright | fallback.
    # Docker/server uses Playwright by default. Tests/CI may set
    # PDF_RENDER_ENGINE=fallback for a deterministic valid-PDF fallback with no
    # browser startup.
    pdf_engine: str = "playwright"
    pdf_renderer: str = ""  # backward-compatible alias
    pdf_render_engine: str = ""  # backward-compatible alias
    pdf_generation_timeout_seconds: int = 20
    pdf_timeout_seconds: int = 20
    paid_report_recovery_enabled: bool = True

    # Local/demo Telegram token. In production every bot can have its own encrypted
    # token in the bots table; this value is only used by seed for the demo bot.
    telegram_bot_token: str = ""
    demo_telegram_token: str = ""
    bot_polling_enabled: bool = False
    bot_webhook_enabled: bool = False
    allow_live_telegram_calls: bool = False
    telegram_api_test_environment: bool = False
    telegram_runner_on_startup: bool = True
    bot_test_mode: bool = True
    telegram_webhook_base_url: str = "http://localhost:8000"
    miniapp_public_url: str = ""
    telegram_webhook_secret: str = "change-me"
    telegram_default_parse_mode: str = "HTML"
    telegram_delivery_enabled: bool = True
    practice_reminders_enabled: bool = False

    # Enables development-only smoke endpoints in staging validation. Keep false in production.
    staging_smoke_enabled: bool = False
    seed_demo_data: bool = True

    # FILE_STORAGE_PATH is the Stage 2.2 canonical env name. STORAGE_PATH is kept
    # as a backward-compatible alias used by existing code and earlier stages.
    file_storage_path: Path = Path("storage")
    storage_path: Path = Path("storage")
    reports_storage_path: Path = Path("storage/reports")
    logos_storage_path: Path = Path("storage/logos")

    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    @field_validator("api_prefix")
    @classmethod
    def normalize_api_prefix(cls, value: str) -> str:
        """Русский комментарий: функция `normalize_api_prefix` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if not value.startswith("/"):
            value = f"/{value}"
        return value.rstrip("/") or "/api"

    @field_validator("base_url")
    @classmethod
    def normalize_base_url(cls, value: str) -> str:
        """Русский комментарий: функция `normalize_base_url` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return value.rstrip("/")

    @field_validator("payment_webhook_base_url", "yookassa_api_base_url", "telegram_webhook_base_url", "openai_base_url")
    @classmethod
    def normalize_urls(cls, value: str) -> str:
        """Русский комментарий: функция `normalize_urls` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return value.rstrip("/")


    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        """Русский комментарий: функция `normalize_log_level` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        value = (value or "INFO").upper().strip()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if value not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of: {', '.join(sorted(allowed))}")
        return value

    def _is_placeholder_value(self, value: str | None) -> bool:
        """Русский комментарий: функция `_is_placeholder_value` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        value = (value or "").strip().lower()
        if not value:
            return True
        obvious = {
            "change-me",
            "change-me-super-secret",
            "change-me-super-secret-key",
            "change-me-admin-session-secret",
            "replace-with-fernet-key",
            "replace-with-generated-secret-key",
            "replace-with-generated-fernet-key",
            "replace-with-generated-session-secret",
            "replace-with-strong-production-admin-password",
            "replace-with-admin-username",
            "placeholder",
            "test",
            "test-key",
            "sk-...",
        }
        if value in obvious:
            return True
        return value.startswith("replace-") or value.startswith("replace_with_") or "placeholder" in value


    @field_validator("ai_call_policy")
    @classmethod
    def normalize_ai_call_policy(cls, value: str) -> str:
        """Русский комментарий: функция `normalize_ai_call_policy` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        value = (value or "hybrid").lower().strip()
        allowed = {"template_only", "hybrid", "openai_only"}
        if value not in allowed:
            raise ValueError(f"AI_CALL_POLICY must be one of: {', '.join(sorted(allowed))}")
        return value

    @field_validator("ai_provider")
    @classmethod
    def normalize_ai_provider(cls, value: str) -> str:
        """Русский комментарий: функция `normalize_ai_provider` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        value = (value or "mock").lower().strip()
        allowed = {"mock", "openai"}
        if value not in allowed:
            raise ValueError(f"AI_PROVIDER must be one of: {', '.join(sorted(allowed))}")
        return value

    @field_validator("default_payment_provider")
    @classmethod
    def normalize_default_payment_provider(cls, value: str) -> str:
        """Русский комментарий: функция `normalize_default_payment_provider` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        value = (value or "mock").lower().strip()
        allowed = {"mock", "yookassa", "prodamus", "telegram_stars"}
        if value not in allowed:
            raise ValueError(f"DEFAULT_PAYMENT_PROVIDER must be one of: {', '.join(sorted(allowed))}")
        return value

    @model_validator(mode="after")
    def normalize_storage_aliases(self) -> Settings:
        """Русский комментарий: функция `normalize_storage_aliases` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        env_keys = self._configured_env_keys()
        # If the new Stage 2.2 name is set and legacy STORAGE_PATH is not, make
        # existing code that reads settings.storage_path use the same root.
        if "FILE_STORAGE_PATH" in env_keys and "STORAGE_PATH" not in env_keys:
            self.storage_path = self.file_storage_path
        # When the root storage path is overridden without explicit report/logo
        # paths, keep child directories under the same root.
        if ("FILE_STORAGE_PATH" in env_keys or "STORAGE_PATH" in env_keys) and "REPORTS_STORAGE_PATH" not in env_keys:
            self.reports_storage_path = self.storage_path / "reports"
        if ("FILE_STORAGE_PATH" in env_keys or "STORAGE_PATH" in env_keys) and "LOGOS_STORAGE_PATH" not in env_keys:
            self.logos_storage_path = self.storage_path / "logos"
        return self


    @property
    def ai_external_product_code_set(self) -> set[str]:
        """Русский комментарий: функция `ai_external_product_code_set` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return {code.strip() for code in (self.ai_external_product_codes or "").split(",") if code.strip()}

    @property
    def session_cookie_secure(self) -> bool:
        """Русский комментарий: функция `session_cookie_secure` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self.is_production or self.base_url.startswith("https://")

    @property
    def sync_database_url(self) -> str:
        """Русский комментарий: функция `sync_database_url` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        """Return a synchronous SQLAlchemy URL for Alembic offline/reference use."""
        if self.database_url.startswith("postgresql+asyncpg"):
            return self.database_url.replace("postgresql+asyncpg", "postgresql+psycopg", 1)
        if self.database_url.startswith("sqlite+aiosqlite"):
            return self.database_url.replace("sqlite+aiosqlite", "sqlite", 1)
        return self.database_url

    @property
    def async_database_url(self) -> str:
        """Русский комментарий: функция `async_database_url` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        """Return an async SQLAlchemy URL for runtime/Alembic online migrations."""
        if self.database_url.startswith("postgresql+psycopg"):
            return self.database_url.replace("postgresql+psycopg", "postgresql+asyncpg", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if self.database_url.startswith("sqlite://"):
            return self.database_url.replace("sqlite://", "sqlite+aiosqlite://", 1)
        return self.database_url

    @property
    def effective_pdf_engine(self) -> str:
        # PDF_RENDER_ENGINE is the canonical variable for Stage 2.1/2.2. PDF_ENGINE
        # and PDF_RENDERER are aliases kept for earlier Stage 2 drafts.
        """Русский комментарий: функция `effective_pdf_engine` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return (self.pdf_render_engine or self.pdf_renderer or self.pdf_engine or "playwright").lower().strip()

    @property
    def is_dev_mode(self) -> bool:
        """Русский комментарий: функция `is_dev_mode` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self.debug or self.app_env.lower() in {"local", "development", "dev", "test"}

    @property
    def is_production(self) -> bool:
        """Русский комментарий: функция `is_production` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return self.app_env.lower() in {"production", "prod"}

    def validate_runtime(self) -> None:
        """Русский комментарий: функция `validate_runtime` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        """Validate startup configuration without logging secret values.

        Development/test modes keep safe defaults so local validation remains easy.
        Production requires explicit env/.env values for critical settings and
        rejects known placeholder secrets/passwords.
        """
        required_env_names = [
            "APP_ENV",
            "DEBUG",
            "BASE_URL",
            "LOG_LEVEL",
            "DATABASE_URL",
            "REDIS_URL",
            "SECRET_KEY",
            "TOKEN_ENCRYPTION_KEY",
            "ADMIN_USERNAME",
            "ADMIN_PASSWORD",
            "ADMIN_SESSION_SECRET",
            "BOT_POLLING_ENABLED",
            "BOT_WEBHOOK_ENABLED",
            "ALLOW_LIVE_TELEGRAM_CALLS",
            "TELEGRAM_WEBHOOK_BASE_URL",
            "TELEGRAM_WEBHOOK_SECRET",
            "TELEGRAM_DELIVERY_ENABLED",
            "AI_PROVIDER",
            "OPENAI_MODEL",
            "OPENAI_TIMEOUT_SECONDS",
            "ALLOW_LIVE_AI_CALLS",
            "AI_MAX_INPUT_TOKENS",
            "AI_MAX_OUTPUT_TOKENS",
            "AI_REPORT_TEMPERATURE",
            "AI_COST_TRACKING_ENABLED",
            "AI_CALL_POLICY",
            "AI_EXTERNAL_PRODUCT_CODES",
            "AI_CACHE_ENABLED",
            "AI_CACHE_TTL_DAYS",
            "AI_FALLBACK_CACHE_TTL_HOURS",
            "AI_MAX_RETRIES",
            "AI_STORE_PROMPT_PAYLOADS",
            "DEFAULT_PAYMENT_PROVIDER",
            "FILE_STORAGE_PATH",
            "SEED_DEMO_DATA",
            "ALLOW_LIVE_PAYMENT_CALLS",
            "PAYMENT_WEBHOOK_BASE_URL",
        ]
        if not self.is_production:
            return

        configured = self._configured_env_keys()
        missing = [name for name in required_env_names if name not in configured]
        placeholder_names = []
        if self._is_placeholder_value(self.secret_key):
            placeholder_names.append("SECRET_KEY")
        if self._is_placeholder_value(self.token_encryption_key):
            placeholder_names.append("TOKEN_ENCRYPTION_KEY")
        if self.admin_password in {"", "admin", "password", "admin-change-me", "change-me"} or self._is_placeholder_value(self.admin_password):
            placeholder_names.append("ADMIN_PASSWORD")
        if self.admin_session_secret in {"", "change-me-admin-session-secret", "change-me", self.secret_key} or self._is_placeholder_value(self.admin_session_secret):
            placeholder_names.append("ADMIN_SESSION_SECRET")
        if self.admin_username in {"", "admin"} or self._is_placeholder_value(self.admin_username):
            # Allowing admin in development is fine, but production should be
            # explicit and non-default.
            placeholder_names.append("ADMIN_USERNAME")

        if self.debug:
            placeholder_names.append("DEBUG")
        if self.staging_smoke_enabled:
            placeholder_names.append("STAGING_SMOKE_ENABLED")
        if self.seed_demo_data:
            placeholder_names.append("SEED_DEMO_DATA")
        if len(self.secret_key or "") < 32:
            placeholder_names.append("SECRET_KEY")
        if len(self.admin_session_secret or "") < 32:
            placeholder_names.append("ADMIN_SESSION_SECRET")
        if len(self.admin_password or "") < 16:
            placeholder_names.append("ADMIN_PASSWORD")
        try:
            from cryptography.fernet import Fernet

            Fernet((self.token_encryption_key or "").encode())
        except Exception:
            placeholder_names.append("TOKEN_ENCRYPTION_KEY")
        if self.default_payment_provider == "mock" and not self.allow_mock_provider_in_production:
            placeholder_names.append("DEFAULT_PAYMENT_PROVIDER")
        if "astro:astro@" in self.database_url or "replace-with" in self.database_url:
            placeholder_names.append("DATABASE_URL")

        if self.ai_provider == "openai":
            if not self.openai_model:
                placeholder_names.append("OPENAI_MODEL")
            if self.openai_timeout_seconds <= 0:
                placeholder_names.append("OPENAI_TIMEOUT_SECONDS")
            if self._is_placeholder_value(self.openai_api_key):
                placeholder_names.append("OPENAI_API_KEY")
            if "ALLOW_LIVE_AI_CALLS" not in configured:
                placeholder_names.append("ALLOW_LIVE_AI_CALLS")

        if self.allow_live_payment_calls:
            if not self.payment_webhook_base_url.startswith("https://"):
                placeholder_names.append("PAYMENT_WEBHOOK_BASE_URL")
            if self.default_payment_provider == "mock" and not self.allow_mock_provider_in_production:
                placeholder_names.append("DEFAULT_PAYMENT_PROVIDER")

        if self.bot_webhook_enabled:
            if not self.telegram_webhook_base_url.startswith("https://"):
                placeholder_names.append("TELEGRAM_WEBHOOK_BASE_URL")
            if (
                self._is_placeholder_value(self.telegram_webhook_secret)
                or self.telegram_webhook_secret == "change-me-webhook-secret"
                or len(self.telegram_webhook_secret or "") < 32
            ):
                placeholder_names.append("TELEGRAM_WEBHOOK_SECRET")

        if self.bot_polling_enabled and self.bot_webhook_enabled and not self.is_dev_mode:
            placeholder_names.append("BOT_POLLING_ENABLED/BOT_WEBHOOK_ENABLED")

        if self.allow_live_telegram_calls:
            if (
                self._is_placeholder_value(self.telegram_webhook_secret)
                or self.telegram_webhook_secret == "change-me-webhook-secret"
                or len(self.telegram_webhook_secret or "") < 32
            ):
                placeholder_names.append("TELEGRAM_WEBHOOK_SECRET")

        if missing or placeholder_names:
            parts = []
            if missing:
                parts.append("missing env values: " + ", ".join(missing))
            if placeholder_names:
                parts.append("placeholder values: " + ", ".join(sorted(set(placeholder_names))))
            raise RuntimeError(
                "Production configuration error: Production configuration validation failed; fix "
                + "; ".join(parts)
                + ". Secret values were not logged."
            )

    @staticmethod
    def _configured_env_keys() -> set[str]:
        """Русский комментарий: функция `_configured_env_keys` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        keys = set(os.environ)
        env_path = Path(".env")
        if env_path.exists():
            for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                keys.add(line.split("=", 1)[0].strip())
        return keys


@lru_cache
def get_settings() -> Settings:
    """Русский комментарий: функция `get_settings` в `app/config.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return Settings()


settings = get_settings()
