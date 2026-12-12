"""Русский комментарий: модуль `tests/test_stage7_staging_validation.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from app.config import Settings
from app.services.reports.themes import COVER_THEMES

ROOT = Path(__file__).resolve().parents[1]


def read_env_template(path: Path) -> dict[str, str]:
    """Русский комментарий: функция `read_env_template` в `tests/test_stage7_staging_validation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


@pytest.mark.parametrize(
    "relative_path",
    [
        ".env.staging.example",
        ".env.production.example",
        "scripts/staging_check.sh",
        "scripts/backup_postgres.sh",
        "scripts/restore_postgres.sh",
        "deploy/nginx/astro_ai_bot.conf.example",
        "docs/SERVER_VALIDATION.md",
        "docs/STAGING_DEPLOYMENT.md",
        "docs/PRODUCTION_READINESS_CHECKLIST.md",
        "docs/BACKUP_RESTORE.md",
        "docs/ROLLBACK.md",
        "docs/SECURITY_NOTES.md",
        "docs/PRIVACY_AND_TERMS_NOTES.md",
    ],
)
def test_stage7_required_files_exist(relative_path: str):
    """Русский комментарий: функция `test_stage7_required_files_exist` в `tests/test_stage7_staging_validation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    assert (ROOT / relative_path).exists(), relative_path


@pytest.mark.parametrize(
    "relative_path",
    [
        "scripts/staging_check.sh",
        "scripts/backup_postgres.sh",
        "scripts/restore_postgres.sh",
        "scripts/validate_docker.sh",
    ],
)
def test_stage7_scripts_are_executable(relative_path: str):
    """Русский комментарий: функция `test_stage7_scripts_are_executable` в `tests/test_stage7_staging_validation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    assert os.access(ROOT / relative_path, os.X_OK), relative_path


def test_staging_env_disables_live_calls_by_default():
    """Русский комментарий: функция `test_staging_env_disables_live_calls_by_default` в `tests/test_stage7_staging_validation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    values = read_env_template(ROOT / ".env.staging.example")
    assert values["APP_ENV"] == "staging"
    assert values["DEBUG"] == "false"
    assert values["BOT_POLLING_ENABLED"] == "false"
    assert values["BOT_WEBHOOK_ENABLED"] == "false"
    assert values["ALLOW_LIVE_TELEGRAM_CALLS"] == "false"
    assert values["ALLOW_LIVE_PAYMENT_CALLS"] == "false"
    assert values["ALLOW_LIVE_AI_CALLS"] == "false"
    assert values["AI_PROVIDER"] == "mock"
    assert values["DEFAULT_PAYMENT_PROVIDER"] == "mock"


def test_production_env_validation_rejects_defaults(monkeypatch):
    """Русский комментарий: функция `test_production_env_validation_rejects_defaults` в `tests/test_stage7_staging_validation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    production_values = {
        "APP_ENV": "production",
        "DEBUG": "false",
        "BASE_URL": "https://astro.example.com",
        "LOG_LEVEL": "INFO",
        "DATABASE_URL": "postgresql+asyncpg://astro:astro@postgres:5432/astro_ai_bot",
        "REDIS_URL": "redis://redis:6379/0",
        "SECRET_KEY": "change-me-super-secret",
        "TOKEN_ENCRYPTION_KEY": "replace-with-fernet-key",
        "ADMIN_USERNAME": "admin",
        "ADMIN_PASSWORD": "admin",
        "ADMIN_SESSION_SECRET": "change-me-admin-session-secret",
        "BOT_POLLING_ENABLED": "false",
        "BOT_WEBHOOK_ENABLED": "false",
        "ALLOW_LIVE_TELEGRAM_CALLS": "false",
        "TELEGRAM_WEBHOOK_BASE_URL": "https://astro.example.com",
        "TELEGRAM_WEBHOOK_SECRET": "change-me",
        "TELEGRAM_DELIVERY_ENABLED": "true",
        "AI_PROVIDER": "mock",
        "OPENAI_MODEL": "gpt-4o-mini",
        "OPENAI_TIMEOUT_SECONDS": "60",
        "ALLOW_LIVE_AI_CALLS": "false",
        "AI_MAX_INPUT_TOKENS": "12000",
        "AI_MAX_OUTPUT_TOKENS": "6000",
        "AI_REPORT_TEMPERATURE": "0.7",
        "AI_COST_TRACKING_ENABLED": "true",
        "DEFAULT_PAYMENT_PROVIDER": "mock",
        "FILE_STORAGE_PATH": "storage",
        "ALLOW_LIVE_PAYMENT_CALLS": "false",
        "PAYMENT_WEBHOOK_BASE_URL": "https://astro.example.com",
    }
    for key, value in production_values.items():
        monkeypatch.setenv(key, value)
    settings = Settings(_env_file=None)
    with pytest.raises(RuntimeError) as exc_info:
        settings.validate_runtime()
    message = str(exc_info.value)
    assert "Production configuration validation failed" in message
    assert "SECRET_KEY" in message
    assert "ADMIN_PASSWORD" in message
    assert "Secret values were not logged" in message


def test_production_readiness_checklist_contains_required_items():
    """Русский комментарий: функция `test_production_readiness_checklist_contains_required_items` в `tests/test_stage7_staging_validation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    text = (ROOT / "docs/PRODUCTION_READINESS_CHECKLIST.md").read_text(encoding="utf-8")
    required = [
        "Docker validation passed",
        "staging domain connected",
        "HTTPS enabled",
        "production secrets generated",
        "default admin password changed",
        "SECRET_KEY changed",
        "ADMIN_SESSION_SECRET changed",
        "database backup configured",
        "Telegram token validated",
        "YooKassa sandbox validated",
        "OpenAI live test validated",
        "backup restore tested",
        "rollback tested",
    ]
    for item in required:
        assert f"- [ ] {item}" in text


def test_nginx_config_contains_required_proxy_settings():
    """Проверяет закрытый по умолчанию шлюз и отдельный порт оператора."""
    text = (ROOT / "deploy/nginx/astro_ai_bot.conf.example").read_text(encoding="utf-8")
    for expected in [
        'map "$request_method:$uri" $astro_public_route',
        "default 0;",
        "sky(/(moon|year|stations))?",
        "if ($astro_public_route = 0) { return 404; }",
        r"~^(GET|HEAD):/miniapp/[0-9]+/calendar/(aspect-reviews|trial-reviews)\.ics$ 1;",
        r"~^(GET|HEAD):/shop/[0-9]+/trials(/(calendar\.ics|[0-9]+(/(worksheet\.pdf|review\.ics))?))?$ 1;",
        "~^POST:/shop/[0-9]+/trials/[0-9]+$ 1;",
        "listen 443 ssl;",
        "listen 127.0.0.1:8443 ssl;",
        "proxy_pass http://127.0.0.1:8000$uri$is_args$args",
        "proxy_set_header Host $server_name",
        "proxy_set_header X-Real-IP $remote_addr",
        "proxy_set_header X-Forwarded-For $remote_addr",
        "proxy_set_header X-Forwarded-Proto $scheme",
        "client_max_body_size",
        "proxy_read_timeout",
        "proxy_connect_timeout",
    ]:
        assert expected in text
    assert "listen 8443" not in text
    assert "$proxy_add_x_forwarded_for" not in text
    rule = next(line.split()[0][1:] for line in text.splitlines() if ":/webhooks/payments/" in line)
    assert re.fullmatch(rule, "POST:/webhooks/payments/yoomoney/1")
    assert not re.fullmatch(rule, "GET:/webhooks/payments/yoomoney/1")
    assert not re.fullmatch(rule, "POST:/webhooks/payments/yoomoney")


def test_nginx_proxy_allows_published_cover_images():
    """Сверяет разрешённые на прокси обложки с каталогом приложения."""
    config = (ROOT / "deploy/nginx/astro_ai_bot.conf.example").read_text(encoding="utf-8")
    rule = next(line.split()[0][1:] for line in config.splitlines() if ":/report-assets/covers/" in line)
    covers = re.compile(rule)
    for filename in (*[f"{theme}.webp" for theme in COVER_THEMES], "all-covers.jpg"):
        for verb in ("GET", "HEAD"):
            assert covers.fullmatch(f"{verb}:/report-assets/covers/{filename}"), filename
    assert not covers.fullmatch("GET:/report-assets/covers/unknown.webp")
    assert not covers.fullmatch("POST:/report-assets/covers/orbit.webp")


def test_validate_docker_fails_clearly_when_docker_missing_by_preflight_contract():
    """Русский комментарий: функция `test_validate_docker_fails_clearly_when_docker_missing_by_preflight_contract` в `tests/test_stage7_staging_validation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    preflight_text = (ROOT / "scripts/preflight.sh").read_text(encoding="utf-8")
    staging_text = (ROOT / "scripts/staging_check.sh").read_text(encoding="utf-8")
    validate_text = (ROOT / "scripts/validate_docker.sh").read_text(encoding="utf-8")
    assert "docker command not found" in preflight_text
    assert "./scripts/preflight.sh --docker" in staging_text
    assert "./scripts/staging_check.sh" in validate_text


def test_staging_check_has_required_validation_steps():
    """Русский комментарий: функция `test_staging_check_has_required_validation_steps` в `tests/test_stage7_staging_validation.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    text = (ROOT / "scripts/staging_check.sh").read_text(encoding="utf-8")
    required = [
        "docker compose config",
        "docker compose build",
        "docker compose up -d postgres redis",
        "alembic upgrade head",
        "python -m app.seed",
        "python -m compileall app migrations tests",
        "python -m pytest -q",
        'curl -f "$BASE_URL/health"',
        "./scripts/smoke_api.sh",
        "./scripts/smoke_mock_payment.sh",
        "./scripts/smoke_telegram_flow.sh",
        "./scripts/smoke_ai_report.sh",
        "docker compose logs --no-color app",
    ]
    for item in required:
        assert item in text
