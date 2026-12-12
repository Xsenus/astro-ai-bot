#!/usr/bin/env python3
"""Русский комментарий: файл `scripts/static_docker_check.py` описывает часть проекта ASTRO AI.

Static Docker/compose readiness checks for environments without Docker.

This script intentionally uses only the Python standard library so it can run
before project dependencies are installed. It does not replace `docker compose
config/build/up`; it catches common Stage 2.2 regressions early in sandbox/CI.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fail(message: str) -> None:
    """Русский комментарий: функция `fail` в `scripts/static_docker_check.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    print(f"[static-docker-check] FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def require(condition: bool, message: str) -> None:
    """Русский комментарий: функция `require` в `scripts/static_docker_check.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if not condition:
        fail(message)


def contains(text: str, pattern: str) -> bool:
    """Русский комментарий: функция `contains` в `scripts/static_docker_check.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return re.search(pattern, text, re.MULTILINE | re.DOTALL) is not None


def check_dockerfile() -> None:
    """Русский комментарий: функция `check_dockerfile` в `scripts/static_docker_check.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    path = ROOT / "Dockerfile"
    require(path.exists(), "Dockerfile is missing")
    text = path.read_text(encoding="utf-8")
    require(contains(text, r"^FROM\s+python:3\.12-slim\s*$"), "Dockerfile must use python:3.12-slim")
    require("PYTHONPATH=/app" in text, "Dockerfile must set PYTHONPATH=/app")
    require(contains(text, r"^WORKDIR\s+/app\s*$"), "Dockerfile must use WORKDIR /app")
    require("apt-get install" in text and "curl" in text, "Dockerfile must install curl for healthchecks")
    require("COPY requirements.txt" in text, "Dockerfile must copy requirements.txt before installing deps")
    require(text.find("COPY requirements.txt") < text.find("pip install -r requirements.txt"), "requirements.txt must be copied before pip install")
    require("playwright install --with-deps chromium" in text, "Dockerfile must install Playwright Chromium with deps")
    require("uvicorn" in text and "app.main:app" in text, "Dockerfile must launch app.main:app via uvicorn")
    forbidden_literals = ["TELEGRAM_BOT_TOKEN=", "SECRET_KEY=", "ADMIN_PASSWORD="]
    leaked = [literal for literal in forbidden_literals if literal in text]
    require(not leaked, f"Dockerfile appears to contain secret env assignments: {', '.join(leaked)}")


def check_build_context() -> None:
    """Проверяет исключения локальных секретов, файлов заказов и окружений из сборки."""
    rules = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    required = ("**/.env", "**/.env.*", "storage", "backups", "output", ".venv", ".python-runtime")
    for pattern in required:
        require(pattern in rules, f"Missing Docker build exclusion: {pattern}")


def check_compose() -> None:
    """Русский комментарий: функция `check_compose` в `scripts/static_docker_check.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    path = ROOT / "docker-compose.yml"
    require(path.exists(), "docker-compose.yml is missing")
    text = path.read_text(encoding="utf-8")
    for service in ["app:", "postgres:", "redis:"]:
        require(service in text, f"docker-compose.yml must define service {service}")
    require("env_file:" in text and ".env" in text, "app service must load .env")
    require("postgres:5432" in text, "DATABASE_URL must use postgres hostname inside Docker")
    require("redis://redis:6379" in text, "REDIS_URL must use redis hostname inside Docker")
    require("depends_on:" in text and "condition: service_healthy" in text, "app must depend on healthy postgres/redis")
    require("./storage/reports:/app/storage/reports" in text, "reports storage volume must be mounted")
    require("./storage/logos:/app/storage/logos" in text, "logos storage volume must be mounted")
    require("curl -fsS http://localhost:8000/health" in text, "app healthcheck must call /health")
    require("pg_isready -U" in text and "POSTGRES_DB" in text, "postgres healthcheck must use pg_isready with configured env")
    require("redis-cli" in text and "ping" in text, "redis healthcheck must ping redis")
    require("restart: unless-stopped" in text, "services should have an adequate restart policy")
    require("127.0.0.1:" in text and ":8000" in text, "app port 8000 must be published on localhost")
    require("alembic upgrade head" in text and "python -m app.seed" in text, "app startup command must run migrations and seed")


def check_env_templates() -> None:
    """Русский комментарий: функция `check_env_templates` в `scripts/static_docker_check.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    required_files = [".env.example", ".env.staging.example", ".env.production.example"]
    required_keys = [
        "APP_ENV",
        "DEBUG",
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
        "ALLOW_LIVE_PAYMENT_CALLS",
        "ALLOW_LIVE_AI_CALLS",
        "DEFAULT_PAYMENT_PROVIDER",
        "AI_CALL_POLICY",
        "AI_CACHE_ENABLED",
        "AI_MAX_RETRIES",
        "AI_STORE_PROMPT_PAYLOADS",
        "SEED_DEMO_DATA",
        "FILE_STORAGE_PATH",
    ]
    for file_name in required_files:
        path = ROOT / file_name
        require(path.exists(), f"{file_name} is missing")
        text = path.read_text(encoding="utf-8")
        for key in required_keys:
            require(contains(text, rf"^{key}="), f"{file_name} must define {key}")


def check_stage7_assets() -> None:
    """Русский комментарий: функция `check_stage7_assets` в `scripts/static_docker_check.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    required_paths = [
        "scripts/staging_check.sh",
        "scripts/backup_postgres.sh",
        "scripts/restore_postgres.sh",
        "docs/SERVER_VALIDATION.md",
        "docs/STAGING_DEPLOYMENT.md",
        "docs/PRODUCTION_READINESS_CHECKLIST.md",
        "docs/BACKUP_RESTORE.md",
        "docs/ROLLBACK.md",
        "docs/SECURITY_NOTES.md",
        "docs/PRIVACY_AND_TERMS_NOTES.md",
        "deploy/nginx/astro_ai_bot.conf.example",
        "deploy/systemd/astro-ai-bot.service.example",
    ]
    for relative in required_paths:
        require((ROOT / relative).exists(), f"{relative} is missing")


def main() -> None:
    """Русский комментарий: функция `main` в `scripts/static_docker_check.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    check_dockerfile()
    check_build_context()
    check_compose()
    check_env_templates()
    check_stage7_assets()
    print("[static-docker-check] passed")


if __name__ == "__main__":
    main()
